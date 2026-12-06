"""The kinds of data the app imports, and the column names it understands for each."""

import pandas as pd

TYPE_LABELS = {
    "members": "Members",
    "checkins": "Check-ins",
    "class_bookings": "Class bookings",
    "purchases": "Purchases",
}

FIELDS = {
    "members": ["member_id", "name", "first_name", "last_name", "email",
                "join_date", "plan", "monthly_price", "status"],
    "checkins": ["member_id", "checkin_time"],
    "class_bookings": ["member_id", "class_name", "class_time", "attended"],
    "purchases": ["member_id", "item", "amount", "purchase_date"],
}

# A file must have these to count as that kind of data.
# For members, first_name + last_name also works instead of name.
REQUIRED = {
    "members": ["member_id", "name"],
    "checkins": ["member_id", "checkin_time"],
    "class_bookings": ["member_id", "class_name", "class_time"],
    "purchases": ["member_id", "item", "amount", "purchase_date"],
}

# Header names accepted for each field, best match first
ALIASES = {
    "member_id": ["member_id", "id", "member", "member_number", "client_id"],
    "name": ["name", "full_name", "member_name"],
    "first_name": ["first_name", "first"],
    "last_name": ["last_name", "last", "surname"],
    "email": ["email", "email_address"],
    "join_date": ["join_date", "joined", "start_date"],
    "plan": ["plan", "membership", "plan_name"],
    "monthly_price": ["monthly_price", "price", "monthly_fee", "fee", "dues"],
    "status": ["status"],
    "checkin_time": ["checkin_time", "check_in_time", "checkin", "check_in",
                     "timestamp", "visit_time", "visit_date", "date"],
    "class_name": ["class_name", "class"],
    "class_time": ["class_time", "class_date", "date"],
    "attended": ["attended"],
    "item": ["item", "product", "description"],
    "amount": ["amount", "price", "total"],
    "purchase_date": ["purchase_date", "date"],
}

ACTIVITY_TYPES = ["checkins", "class_bookings", "purchases"]


def format_help_table():
    """The table shown in the "CSV format" box on the Upload page."""
    rows = []
    for record_type, label in TYPE_LABELS.items():
        required = REQUIRED[record_type]
        optional = [f for f in FIELDS[record_type] if f not in required]
        if record_type == "members":
            required = ["member_id", "name (or first_name + last_name)"]
            optional = [f for f in optional if f not in ("first_name", "last_name")]

        other_names = []
        for field in FIELDS[record_type]:
            others = [alias for alias in ALIASES[field] if alias != field]
            if others:
                other_names.append(f"{field}: {', '.join(others)}")

        rows.append({
            "Data": label + (" (required)" if record_type == "checkins" else " (optional)"),
            "Required columns": ", ".join(required),
            "Optional columns": ", ".join(optional) or "-",
            "Other accepted names": "; ".join(other_names),
        })
    return pd.DataFrame(rows)
