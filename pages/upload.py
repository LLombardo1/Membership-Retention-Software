import io

import streamlit as st

from backend import coverage, csv_import, csv_reader, prices
from backend.csv_columns import FIELDS, REQUIRED, TYPE_LABELS, format_help_table
from page_helpers import page_header, require_login, stat_row
from report import run_report_button, show_report

require_login(owner_only=True)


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


def bullet(entry, filename):
    """One note as a line of text, with its how-to-fix tip."""
    text = f"- **{filename}**: {entry['text']}"
    if entry.get("fix"):
        text += f" *How to fix: {entry['fix']}*"
    return text


def show_found_files(files):
    st.dataframe([{"File": file["name"],
                   "Contains": ", ".join(TYPE_LABELS[t] for t in file["types"]) or file["how"],
                   "Rows": 0 if file["df"] is None else len(file["df"])} for file in files],
                 hide_index=True, width="stretch")
    for file in files:
        if file["error"]:
            st.error(f"**{file['name']}** couldn't be read: {file['error']}")
    notes = [bullet(entry, file["name"]) for file in files for entry in file["messages"]
             if entry["level"] != "error"]
    if notes:
        with st.expander(f"Notes about these files ({len(notes)})"):
            st.markdown("\n".join(notes))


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
    summary = result["summary"]
    skipped = result["skipped"]
    saved = sum(outcome["saved"] for _, outcome in st.session_state.get("price_results", []))
    stat_row([("Files", len(summary), f"{saved} plan prices saved" if saved else "imported"),
              ("Rows Loaded", f"{int(summary['Records added'].sum()):,}",
               f"{int(summary['Already imported'].sum()):,} already imported"),
              ("Rows Skipped", f"{len(skipped):,}", "see Skipped rows below")])

    with st.container(border=True):
        st.subheader("Import summary")
        st.dataframe(summary, hide_index=True, width="stretch")

    notes = [bullet(entry, entry["File"]) for entry in result["messages"]]
    notes += [f"- **{name}**: {problem}" for name, outcome in st.session_state.get("price_results", [])
              for problem in outcome["problems"]]
    if notes:
        with st.expander(f"Skipped rows ({len(skipped):,})"):
            st.markdown("\n".join(notes))
            if not skipped.empty:
                st.dataframe(skipped, hide_index=True, width="stretch")
                st.download_button("Download skipped rows",
                                   csv_import.spreadsheet_safe(skipped).to_csv(index=False),
                                   file_name="skipped_rows.csv", mime="text/csv")

    table, warnings = coverage.get_coverage()
    with st.expander("Data coverage" + (f" ({len(warnings)} gaps)" if warnings else "")):
        st.dataframe(table, hide_index=True, width="stretch")
        for warning in warnings:
            st.markdown(f"- {warning}")


STEPS = 2  # reading files, importing rows (the report is its own step: the Run report button)


def run_import(files, price_lists):
    """The progress screen for importing: a bar and one line per step. The results are kept in session_state.
    It only saves rows: finding at-risk members is the Run report button."""
    username = st.session_state["username"]
    for name in ["import_result", "price_results"]:
        st.session_state.pop(name, None)

    with st.status("Importing your files...", expanded=True) as box:
        bar = st.progress(0.0)
        lines = {}

        def progress(step, text):
            """Called by the backend at each step. A step's line is updated in place."""
            if step not in lines:
                lines[step] = st.empty()
            lines[step].write(f"{step}. {text}")
            bar.progress((step - 1) / STEPS)

        try:
            st.session_state["price_results"] = [(file["name"], prices.save_price_table(file["df"], username))
                                                 for file in price_lists]
            result = csv_import.import_files(files, username, progress)
        except Exception as error:  # never show a traceback to the owner
            box.update(label="The import stopped", state="error")
            st.error(f"The import stopped: {error}.\n\nNo rows from these files were saved. How to fix: check "
                     "the files and upload them again.")
            return
        st.session_state["import_result"] = result
        bar.progress(1.0)
        box.update(label=f"Done: {len(result['summary'])} files imported, "
                         f"{int(result['summary']['Records added'].sum()):,} rows loaded", state="complete")


page_header("Upload CSVs", "Data > Upload CSVs", ("At-Risk Members", "pages/at_risk.py"))

with st.container(border=True):
    st.subheader("Drop your CSV files here")
    st.caption("Member and check-in exports from your gym software. You can drop several files at once, "
               "and file names don't matter.")
    uploads = st.file_uploader("Choose CSV files", type=["csv"], accept_multiple_files=True,
                               label_visibility="collapsed")
    show_csv_format_help()

if uploads:
    files = [csv_reader.prepare_file(upload.name, io.BytesIO(upload.getvalue())) for upload in uploads]
    with st.container(border=True):
        st.subheader("What we found")
        show_found_files(files)

    for number, file in enumerate(files):
        # A plan price list is read by its own code, so it never needs the members column form
        if not file["error"] and not file["types"] and file["how"] != "Plan price list":
            with st.container(border=True):
                show_mapping_form(number, file)

    price_lists = [file for file in files if file["how"] == "Plan price list"]
    ready = [file for file in files if file["types"]] + price_lists

    if st.button("Import files", type="primary", disabled=not ready):
        run_import(files, price_lists)

# Kept in session_state so the results stay on screen after reruns (like downloading)
if "import_result" in st.session_state:
    show_results(st.session_state["import_result"])
    # Step 2: the report (flagging, and AI if the owner wants it) is its own button
    with st.container(border=True):
        text, button = st.columns([3, 1], vertical_alignment="center")
        text.write("Files imported. Click Run report to find at-risk members.")
        run_report_button(button)
    show_report()
