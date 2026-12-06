"""The kinds of data the app imports, and the column names it understands for each."""

import pandas as pd

TYPE_LABELS = {
    "members": "Members",
    "checkins": "Check-ins",
    "class_bookings": "Class bookings",
    "purchases": "Purchases",
}

FIELDS = {
    "members": ["member_id", "barcode", "name", "first_name", "last_name",
                "join_date", "plan", "monthly_price", "status"],
    "checkins": ["member_id", "barcode", "checkin_date", "checkin_time", "denied"],
    "class_bookings": ["member_id", "barcode", "class_name", "class_date", "class_time", "attended"],
    "purchases": ["member_id", "barcode", "item", "amount", "purchase_date", "payment_status"],
}

# A file must have these to count as that kind of data
REQUIRED = {
    "members": ["member_id", "name"],
    "checkins": ["member_id", "checkin_time"],
    "class_bookings": ["member_id", "class_name", "class_time"],
    "purchases": ["member_id", "item", "amount", "purchase_date"],
}

# Other columns that can stand in for a required field
ALTERNATIVES = {
    "member_id": ["barcode"],
    "name": ["first_name", "last_name"],
    "checkin_time": ["checkin_date"],
    "class_time": ["class_date"],
}

# Header names accepted for each field, best match first
ALIASES = {
    "member_id": ["member_id", "id", "member", "member_number", "member_no", "client_id",
                  "user_id", "clubready_member_id"],
    "barcode": ["barcode"],
    "name": ["name", "full_name", "member_name", "client_name"],
    "first_name": ["first_name", "first", "member_first_name"],
    "last_name": ["last_name", "last", "surname", "member_last_name"],
    "join_date": ["join_date", "joined", "start_date", "member_since"],
    "plan": ["plan", "membership", "plan_name", "plan_type", "package", "membership_type"],
    "monthly_price": ["monthly_price", "price", "monthly_fee", "fee", "dues"],
    "status": ["status", "active"],
    "checkin_date": ["checkin_date", "check_in_date", "visit_date"],
    "checkin_time": ["checkin_time", "check_in_time", "checkin", "check_in",
                     "timestamp", "visit_time", "date"],
    "denied": ["denied_checkin", "denied"],
    "class_name": ["class_name", "class"],
    "class_date": ["class_date"],
    "class_time": ["class_time", "date"],
    "attended": ["attended", "status"],
    "item": ["item", "product", "description"],
    "amount": ["amount", "price", "total"],
    "purchase_date": ["purchase_date", "transaction_date", "date"],
    "payment_status": ["payment_status", "status"],
}

# Looser guesses, only used to pre-fill the column-matching form (never to import on their own)
WEAK_ALIASES = {
    "member_id": ["ref", "reference", "no", "number", "card", "card_no", "customer", "client", "account"],
    "name": ["who", "person", "customer_name", "full_name"],
    "plan": ["tier", "level", "type", "plan_level"],
    "checkin_time": ["when", "time", "visited", "dt", "visit_dt", "datetime", "day"],
}

# Fields every kind of data can share. All other columns belong to one kind only.
SHARED_FIELDS = ["member_id", "barcode"]

ACTIVITY_TYPES = ["checkins", "class_bookings", "purchases"]


def describe_required(field):
    """'checkin_time' -> 'checkin_time (or checkin_date)'"""
    if field in ALTERNATIVES:
        return f"{field} (or {' + '.join(ALTERNATIVES[field])})"
    return field


def format_help_table():
    """The table shown in the "CSV format" box on the Upload page."""
    rows = []
    for record_type, label in TYPE_LABELS.items():
        required = REQUIRED[record_type]
        alternatives = [alt for field in required for alt in ALTERNATIVES.get(field, [])]
        optional = [f for f in FIELDS[record_type] if f not in required and f not in alternatives]

        other_names = []
        for field in FIELDS[record_type]:
            others = [alias for alias in ALIASES[field] if alias != field]
            if others:
                other_names.append(f"{field}: {', '.join(others)}")

        rows.append({
            "Data": label + (" (required)" if record_type == "checkins" else " (optional)"),
            "Required columns": ", ".join(describe_required(field) for field in required),
            "Optional columns": ", ".join(optional) or "-",
            "Other accepted names": "; ".join(other_names),
        })
    return pd.DataFrame(rows)
