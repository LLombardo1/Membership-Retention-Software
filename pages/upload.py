import io
import os

import streamlit as st

from backend import csv_import, csv_reader, prices
from backend.csv_reader import FIELDS, REQUIRED, TYPE_LABELS
from page_helpers import page_header, progress_box, require_login, run_report_button, show_report, stat_row

require_login(owner_only=True)

CSV_FORMAT = """
| Data | Required columns | Optional columns |
|---|---|---|
| Members | member_id (or barcode), name (or first_name + last_name) | join_date, plan, monthly_price, status |
| Check-ins (required) | member_id (or barcode), checkin_time (or checkin_date) | denied |
| Class bookings | member_id, class_name, class_time (or class_date) | attended |
| Purchases | member_id, item, amount, purchase_date | payment_status |
"""

# (button label, folder in tests/test_files)
SAMPLES = [("ClubReady (Main build)", "01_clubready"), ("Test gym: Mindbody", "02_mindbody_style"),
           ("Test gym: Spreadsheet", "03_spreadsheet_export"), ("Bad files", "04_messy_gym")]


def bullet(entry, filename):
    text = f"- **{filename}**: {entry['text']}"
    return text + (f" *How to fix: {entry['fix']}*" if entry.get("fix") else "")


def show_mapping_form(number, file):
    """For a file we couldn't recognize."""
    st.subheader(f"Match the columns in {file['name']}")
    st.dataframe(file["df"].head(5), hide_index=True)
    types = list(TYPE_LABELS)
    record_type = st.selectbox("What is in this file?", types, format_func=TYPE_LABELS.get,
                               index=types.index("checkins"), key=f"type_{number}")
    options = [csv_reader.NOT_IN_FILE] + list(file["df"].columns)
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
    summary, skipped = result["summary"], result["skipped"]
    price_results = st.session_state.get("price_results", [])
    stat_row([("Files", len(summary)), ("Rows Loaded", f"{int(summary['Records added'].sum()):,}"),
              ("Already Imported", f"{int(summary['Already imported'].sum()):,}"),
              ("Rows Skipped", f"{len(skipped):,}"), ("Plan Prices", sum(r["saved"] for _, r in price_results))])
    st.dataframe(summary, hide_index=True, width="stretch")

    notes = [bullet(entry, entry["File"]) for entry in result["messages"]]
    notes += [f"- **{name}**: {problem}" for name, r in price_results for problem in r["problems"]]
    if notes:
        with st.expander(f"Skipped rows ({len(skipped):,})"):
            st.markdown("\n".join(notes))
            if not skipped.empty:
                st.dataframe(skipped, hide_index=True, width="stretch")
                st.download_button("Download skipped rows", csv_import.spreadsheet_safe(skipped).to_csv(index=False),
                                   file_name="skipped_rows.csv", mime="text/csv")

    table, warnings = csv_import.get_coverage()
    with st.expander("Data coverage" + (f" ({len(warnings)} gaps)" if warnings else "")):
        st.dataframe(table, hide_index=True, width="stretch")
        st.markdown("\n".join(f"- {warning}" for warning in warnings))


def run_import(files, price_lists):
    """Only saves rows: finding at-risk members is the Run report button."""
    username = st.session_state["username"]
    for name in ["import_result", "price_results"]:
        st.session_state.pop(name, None)
    box, progress = progress_box("Importing your files...", 2)
    try:
        st.session_state["price_results"] = [(file["name"], prices.save_price_table(file["df"], username))
                                             for file in price_lists]
        result = csv_import.import_files(files, username, progress)
    except Exception as error:
        box.update(label="The import stopped", state="error")
        st.error(f"The import stopped: {error}. Nothing was saved, so check the files and try again.")
        return
    st.session_state["import_result"] = result
    box.update(label=f"Done: {len(result['summary'])} files imported, "
                     f"{int(result['summary']['Records added'].sum()):,} rows loaded", state="complete", expanded=False)


def load_sample(label, folder):
    for name in ["import_result", "price_results", "member_id"]:
        st.session_state.pop(name, None)
    months = len([name for name in os.listdir(os.path.join(csv_import.SAMPLE_DIR, folder)) if "." not in name])
    box, progress = progress_box(f"Loading {label}...", months)
    try:
        result = csv_import.load_sample_gym(folder, st.session_state["username"], progress)
    except Exception as error:
        box.update(label=f"Loading {label} stopped", state="error")
        st.error(f"Loading {label} stopped: {error}.")
        return
    box.update(label=f"Done: {label} loaded", state="complete", expanded=False)
    st.session_state["import_result"] = result
    st.session_state["price_results"] = [("plan_prices.csv", result["prices"])]
    if result["needs_matching"]:
        st.warning("These files need their columns matched, so upload them by hand: "
                   + ", ".join(result["needs_matching"]))


page_header("Upload CSVs")
st.caption("Demo data (replaces the current member data)")
picked = None
for column, (label, folder) in zip(st.columns(len(SAMPLES)), SAMPLES):
    if column.button(label, width="stretch", key=f"sample_{folder}"):
        picked = (label, folder)
if picked:
    load_sample(*picked)

uploads = st.file_uploader("Member and check-in exports (CSV)", type=["csv"], accept_multiple_files=True)
with st.expander("CSV format"):
    st.write("Only check-ins are required. Unknown columns can be matched by hand once. "
             "Email, phone and date of birth are ignored.")
    st.markdown(CSV_FORMAT)

if uploads:
    files = [csv_reader.prepare_file(upload.name, io.BytesIO(upload.getvalue())) for upload in uploads]
    st.dataframe([{"File": file["name"], "Contains": ", ".join(TYPE_LABELS[t] for t in file["types"]) or file["how"],
                   "Rows": 0 if file["df"] is None else len(file["df"])} for file in files],
                 hide_index=True, width="stretch")
    for file in files:
        if file["error"]:
            st.error(f"**{file['name']}** couldn't be read: {file['error']}")
    notes = [bullet(entry, file["name"]) for file in files for entry in file["messages"] if entry["level"] != "error"]
    if notes:
        with st.expander(f"Notes about these files ({len(notes)})"):
            st.markdown("\n".join(notes))

    for number, file in enumerate(files):
        if not file["error"] and not file["types"] and file["how"] != "Plan price list":
            show_mapping_form(number, file)
    price_lists = [file for file in files if file["how"] == "Plan price list"]
    ready = [file for file in files if file["types"]] + price_lists
    if st.button("Import files", type="primary", disabled=not ready):
        run_import(files, price_lists)

# The report's results replace the import results
if "report_ai" in st.session_state:
    st.session_state.pop("import_result", None)
    show_report()
elif "import_result" in st.session_state:
    show_results(st.session_state["import_result"])
    st.write("Next, run the report to find at-risk members.")
    run_report_button(st.columns(4)[0])
