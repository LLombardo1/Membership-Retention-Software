import io

import streamlit as st

from backend import coverage, csv_import, csv_reader, prices
from backend.csv_columns import FIELDS, REQUIRED, TYPE_LABELS, format_help_table
from page_helpers import require_login

require_login()


def show_csv_format_help():
    with st.expander("CSV format"):
        st.write("Only **check-ins** are required (a member ID and a date/time for each visit). "
                 "Everything else is optional but unlocks more checks.")
        st.dataframe(format_help_table(), hide_index=True, width="stretch")
        st.write("- Headers are matched ignoring capitals, spaces and dashes (`Visit-Date` = `visit_date`).")
        st.write("- One file can hold several kinds of data, like member details "
                 "**and** a check-in time on each row.")
        st.write("- Dates can look like 2026-11-30, 11/30/2026 or 11/30/26, with or without a time. "
                 "Separate date and time columns are joined.")
        st.write("- Names written \"Last, First\" are stored as \"First Last\". "
                 "Email, phone and date of birth columns are ignored.")
        st.write("- Prices can include $ and commas, like $1,234.50.")
        st.write("- If a file's columns aren't recognized, you match them once and the app remembers.")


def show_message(entry, filename):
    """An error, warning or info box that says what's wrong and how to fix it."""
    text = f"**{filename}**: {entry['text']}"
    if entry["level"] == "error":
        text = f"**{filename}** couldn't be read: {entry['text']}"
    if entry.get("fix"):
        text += f"\n\nHow to fix: {entry['fix']}"
    {"error": st.error, "warning": st.warning, "info": st.info}[entry["level"]](text)


def show_found_files(files):
    st.subheader("What we found")
    rows = []
    for file in files:
        rows.append({
            "File": file["name"],
            "Contains": ", ".join(TYPE_LABELS[t] for t in file["types"]) or "-",
            "Rows": 0 if file["df"] is None else len(file["df"]),
            "How": file["how"],
        })
    st.dataframe(rows, hide_index=True, width="stretch")
    for file in files:
        for entry in file["messages"]:
            show_message(entry, file["name"])


def show_mapping_form(number, file):
    """Let the user match the columns of a file we couldn't recognize."""
    st.subheader(f"Match the columns in {file['name']}")
    st.write("Here are the first 5 rows. Our best guesses are filled in below.")
    st.dataframe(file["df"].head(5), hide_index=True)

    types = list(TYPE_LABELS)
    record_type = st.selectbox("What is in this file?", types, format_func=TYPE_LABELS.get,
                               index=types.index(csv_reader.guess_record_type(file["df"])), key=f"type_{number}")
    columns = list(file["df"].columns)
    options = [csv_reader.NOT_IN_FILE] + columns
    guess = csv_reader.guess_mapping(record_type, file["df"])

    with st.form(f"mapping_{number}"):
        mapping = {}
        for field in FIELDS[record_type]:
            label = field + (" (required)" if field in REQUIRED[record_type] else "")
            default = options.index(guess[field]) if guess[field] else 0
            mapping[field] = st.selectbox(label, options, index=default, key=f"map_{number}_{record_type}_{field}")
        saved = st.form_submit_button("Save mapping")

    if saved:
        chosen = {field: column for field, column in mapping.items() if column != csv_reader.NOT_IN_FILE}
        if csv_reader.has_required(record_type, chosen):
            csv_reader.save_mapping(file["signature"], record_type, chosen, st.session_state["username"])
            st.rerun()
        else:
            st.error("Please pick a column for every required field.")


def show_results(result):
    st.subheader("Import results")
    st.success("Import finished.")
    for name, outcome in st.session_state.get("price_results", []):
        st.write(f"**{name}**: {outcome['saved']} plan price(s) saved.")
        for problem in outcome["problems"]:
            st.warning(f"**{name}**: {problem}")
    st.dataframe(result["summary"], hide_index=True, width="stretch")
    for entry in result["messages"]:
        show_message(entry, entry["File"])

    skipped = result["skipped"]
    if skipped.empty:
        st.write("No rows were skipped.")
    else:
        with st.expander(f"Skipped rows ({len(skipped)})"):
            st.dataframe(skipped, hide_index=True, width="stretch")
        st.download_button("Download skipped rows", csv_import.spreadsheet_safe(skipped).to_csv(index=False),
                           file_name="skipped_rows.csv", mime="text/csv")

    st.subheader("Data coverage")
    table, warnings = coverage.get_coverage()
    st.dataframe(table, hide_index=True, width="stretch")
    for warning in warnings:
        st.warning(warning)

    col1, col2 = st.columns(2)
    if col1.button("Go to Members page"):
        st.switch_page("pages/members.py")
    if col2.button("Go to At-Risk Members"):
        st.switch_page("pages/at_risk.py")


st.title("Upload CSVs")
st.write("Upload your member and check-in exports from your gym software. "
         "You can drop several files at once, and file names don't matter.")
show_csv_format_help()

uploads = st.file_uploader("Choose CSV files", type=["csv"], accept_multiple_files=True)

if uploads:
    files = [csv_reader.prepare_file(upload.name, io.BytesIO(upload.getvalue())) for upload in uploads]
    show_found_files(files)

    for number, file in enumerate(files):
        if not file["error"] and not file["types"]:
            show_mapping_form(number, file)

    price_lists = [file for file in files if file["how"] == "Plan price list"]
    ready = [file for file in files if file["types"]] + price_lists
    if len(ready) < len(files):
        st.warning(f"{len(files) - len(ready)} file(s) can't be imported yet (see above). The others can.")

    if st.button(f"Import {len(ready)} file(s)", type="primary", disabled=not ready):
        try:
            with st.spinner("Importing..."):
                st.session_state["price_results"] = [
                    (file["name"], prices.save_price_table(file["df"], st.session_state["username"]))
                    for file in price_lists]
                st.session_state["import_result"] = csv_import.import_files(files, st.session_state["username"])
        except Exception as error:  # never show a traceback to the owner
            st.error(f"The import stopped: {error}.\n\nHow to fix: check the files and upload them again. "
                     "Rows that were already saved won't be added twice.")

# Kept in session_state so the results stay on screen after reruns (like downloading)
if "import_result" in st.session_state:
    show_results(st.session_state["import_result"])

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
if col2.button("Which files do I need?"):
    st.switch_page("pages/help.py")
