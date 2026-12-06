# 2_Upload_CSVs.py
# Upload CSV exports from the gym software and import them into the database.

import io

import streamlit as st

import importer
from common import require_login

st.set_page_config(page_title="Upload CSVs", page_icon="📁")
require_login()

st.title("Upload CSVs")
st.write("Upload your member and check-in exports from your gym software. "
         "You can drop several files at once, and file names don't matter.")

with st.expander("CSV format"):
    st.write("Only **check-ins** are required (a member ID and a date/time for each visit). "
             "Everything else is optional but unlocks more checks.")
    st.dataframe(importer.format_help_table(), hide_index=True, width="stretch")
    st.write("- Headers are matched ignoring capitals, spaces and dashes (`Visit-Date` = `visit_date`).")
    st.write("- One file can hold several kinds of data (e.g. member details **and** check-in time on each row).")
    st.write("- Dates can be like 2026-11-30, 11/30/2026 or 11/30/26, with or without a time.")
    st.write("- Prices can include $ and commas, like $1,234.50.")
    st.write("- If we can't recognize a file's columns, you'll be asked to match them once. "
             "The app remembers your choice for files with the same headers.")

files = st.file_uploader("Choose CSV files", type=["csv"], accept_multiple_files=True)

if files:
    # Read every file and work out what's in it
    prepared = [importer.prepare_file(f.name, io.BytesIO(f.getvalue())) for f in files]

    st.subheader("What we found")
    st.dataframe(
        [{"File": p["name"],
          "Contains": ", ".join(importer.TYPE_LABELS[t] for t in p["types"]) or "-",
          "Rows": 0 if p["df"] is None else len(p["df"]),
          "How": p["how"]} for p in prepared],
        hide_index=True,
        width="stretch",
    )
    for p in prepared:
        if p["error"]:
            st.error(f"{p['name']}: {p['error']}")

    # Ask the user to match columns for any file we couldn't recognize
    for i, p in enumerate(prepared):
        if p["error"] or p["types"]:
            continue
        st.subheader(f"Match the columns in {p['name']}")
        st.write("We couldn't tell what's in this file. Here are the first 5 rows:")
        st.dataframe(p["df"].head(5), hide_index=True)

        record_type = st.selectbox("What is in this file?", list(importer.TYPE_LABELS),
                                   format_func=importer.TYPE_LABELS.get, key=f"type_{i}")
        columns = list(p["df"].columns)
        options = [importer.NOT_IN_FILE] + columns
        guess = importer.guess_mapping(record_type, columns)

        with st.form(f"mapping_{i}"):
            mapping = {}
            for field in importer.FIELDS[record_type]:
                required = field in importer.REQUIRED[record_type]
                label = field + (" (required)" if required else "")
                default = options.index(guess[field]) if guess[field] else 0
                mapping[field] = st.selectbox(label, options, index=default,
                                              key=f"map_{i}_{record_type}_{field}")
            save = st.form_submit_button("Save mapping")

        if save:
            picked = {f: c for f, c in mapping.items() if c != importer.NOT_IN_FILE}
            if importer.has_required(record_type, picked):
                importer.save_mapping(p["signature"], record_type, picked, st.session_state["username"])
                st.rerun()
            else:
                st.error("Please pick a column for every required field.")

    ready = [p for p in prepared if p["types"]]
    waiting = len(prepared) - len(ready)
    if waiting:
        st.warning(f"{waiting} file(s) can't be imported yet (see above). The others can.")

    if st.button(f"Import {len(ready)} file(s)", type="primary", disabled=not ready):
        with st.spinner("Importing..."):
            result = importer.import_files(prepared, st.session_state["username"])
        st.session_state["import_result"] = result

# Results of the last import (kept so they survive reruns, e.g. after downloading)
result = st.session_state.get("import_result")
if result:
    st.subheader("Import results")
    st.success("Import finished.")
    st.dataframe(result["summary"], hide_index=True, width="stretch")

    skipped = result["skipped"]
    if skipped.empty:
        st.write("No rows were skipped.")
    else:
        with st.expander(f"Skipped rows ({len(skipped)})"):
            st.dataframe(skipped, hide_index=True, width="stretch")
        st.download_button("Download skipped rows", skipped.to_csv(index=False),
                           file_name="skipped_rows.csv", mime="text/csv")

    # Data coverage advisory: what we have and what's missing
    st.subheader("Data coverage")
    coverage, warnings = importer.get_coverage()
    st.dataframe(coverage, hide_index=True, width="stretch")
    for message in warnings:
        st.warning(message)

    c1, c2 = st.columns(2)
    if c1.button("Go to Members page"):
        st.switch_page("pages/6_Members.py")
    if c2.button("Go to At-Risk Members"):
        st.switch_page("pages/3_At_Risk_Members.py")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("Which files do I need?"):
    st.switch_page("pages/8_Help.py")
