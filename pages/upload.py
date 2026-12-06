import io
from pathlib import Path

import pandas as pd
import streamlit as st

from backend import csv_import, csv_reader, database, prices, queries
from backend.csv_reader import FIELDS, REQUIRED, TYPE_LABELS, format_help_table
from page_helpers import page_header, require_login, run_report_button, show_report, stat_row

require_login(owner_only=True)


def show_csv_format_help():
    with st.expander("CSV format"):
        st.write("Only check-ins are required: a member ID and a date for each visit. "
                 "Unknown columns can be matched by hand once. Email, phone and date of birth are ignored.")
        st.dataframe(format_help_table(), hide_index=True, width="stretch")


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
    stat_row([("Files", len(summary)), ("Rows Loaded", f"{int(summary['Records added'].sum()):,}"),
              ("Already Imported", f"{int(summary['Already imported'].sum()):,}"),
              ("Rows Skipped", f"{len(skipped):,}"), ("Plan Prices", saved)])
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

    table, warnings = prices.get_coverage()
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
            st.error(f"The import stopped: {error}. Nothing was saved, so check the files and try again.")
            return
        st.session_state["import_result"] = result
        bar.progress(1.0)
        box.update(label=f"Done: {len(result['summary'])} files imported, "
                         f"{int(result['summary']['Records added'].sum()):,} rows loaded", state="complete",
                   expanded=False)


# Sample gyms in tests/test_files, for demos: (button label, folder)
SAMPLES = [("ClubReady (Main build)", "01_clubready"), ("Test gym: Mindbody", "02_mindbody_style"),
           ("Test gym: Spreadsheet", "03_spreadsheet_export"), ("Bad files", "04_messy_gym")]
SAMPLE_DIR = Path(__file__).resolve().parent.parent / "tests" / "test_files"


def load_sample(label, folder):
    """Clear the member data, then import a sample gym like an owner would: plan prices, then one month at a time."""
    username = st.session_state["username"]
    for name in ["import_result", "price_results", "member_id"]:
        st.session_state.pop(name, None)
    months = sorted(path for path in (SAMPLE_DIR / folder).iterdir() if path.is_dir())
    results, needs_matching = [], []
    with st.status(f"Loading {label}...", expanded=True) as box:
        bar = st.progress(0.0)
        try:
            database.delete_all_data()
            with open(SAMPLE_DIR / folder / "plan_prices.csv", "rb") as file:
                prices_result = prices.import_plan_price_file(file, username)
            st.session_state["price_results"] = [("plan_prices.csv", prices_result)]
            for number, month in enumerate(months, start=1):
                st.write(f"Importing {month.name} ({number} of {len(months)})")
                files = []
                for path in sorted(month.glob("*.csv")):
                    with open(path, "rb") as file:
                        files.append(csv_reader.prepare_file(f"{month.name}/{path.name}", file))
                needs_matching += [file["name"] for file in files if not file["types"] and not file["error"]]
                results.append(csv_import.import_files(files, username))
                bar.progress(number / len(months))
        except Exception as error:  # never show a traceback
            box.update(label=f"Loading {label} stopped", state="error")
            st.error(f"Loading {label} stopped: {error}.")
            return
        box.update(label=f"Done: {label} loaded", state="complete", expanded=False)
    queries.log_action(username, "loaded sample gym", label)
    st.session_state["import_result"] = {
        "summary": pd.concat([r["summary"] for r in results], ignore_index=True),
        "skipped": pd.concat([r["skipped"] for r in results], ignore_index=True),
        "messages": [m for r in results for m in r["messages"]]}
    if needs_matching:
        st.warning("These files need their columns matched, so upload them by hand: " + ", ".join(needs_matching))


page_header("Upload CSVs", "Data > Upload CSVs")
st.caption("Demo data (replaces the current member data):")
picked = None
for column, (label, folder) in zip(st.columns(len(SAMPLES)), SAMPLES):
    if column.button(label, width="stretch", key=f"sample_{folder}"):
        picked = (label, folder)
if picked:
    load_sample(*picked)

uploads = st.file_uploader("Member and check-in exports (CSV)", type=["csv"], accept_multiple_files=True)
show_csv_format_help()

if uploads:
    files = [csv_reader.prepare_file(upload.name, io.BytesIO(upload.getvalue())) for upload in uploads]
    show_found_files(files)

    for number, file in enumerate(files):
        # A plan price list is read by its own code, so it never needs the members column form
        if not file["error"] and not file["types"] and file["how"] != "Plan price list":
            show_mapping_form(number, file)

    price_lists = [file for file in files if file["how"] == "Plan price list"]
    ready = [file for file in files if file["types"]] + price_lists

    if st.button("Import files", type="primary", disabled=not ready):
        run_import(files, price_lists)

# Step 2, finding at-risk members, is its own button. Its results replace the import results.
if "report_ai" in st.session_state:
    st.session_state.pop("import_result", None)
    show_report()
elif "import_result" in st.session_state:  # kept so the results stay on screen after reruns
    show_results(st.session_state["import_result"])
    st.write("Next, run the report to find at-risk members.")
    run_report_button(st.columns(4)[0])
