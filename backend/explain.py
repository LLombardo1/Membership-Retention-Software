"""
C5 Explanation Generator + C6 Explanation Checker.

After each flagging run, Gemini writes one plain sentence, 1-2 talking points and a suggested next step for
every open High or Medium flag. Each answer is checked (C6) and the policy rule is applied before it is saved.
Only numbers and signal names are sent: never names, IDs, contact details, prices, revenue or notes.
If anything goes wrong the template reason (flags.reason) is used. Nothing else in the app talks to Gemini.
"""

import hashlib
import json
import re

import streamlit as st

from backend import patterns, queries
from backend.database import get_connection

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
BATCH_SIZE = 10
STEPS = ["Call this week", "Say hello at their usual time", "Send a check-in text from staff phone", "Needs owner"]

PROMPT = f"""You help front-desk staff at an independent gym understand why a member was flagged as possibly
drifting away. You get numbered items, each with facts about one member's visits (numbers and signal names only).
For each item write:
- "sentence": one plain sentence (max 30 words) explaining what changed, using only the numbers given.
- "talking_points": at most 2 short ideas (max 12 words each) for a friendly check-in.
- "suggested_step": exactly one of: {", ".join(f'"{step}"' for step in STEPS)}.
Never invent numbers. Never promise anything (no discounts, freezes, refunds or free sessions).
Never mention names or contact details.
Answer with JSON only: {{"items": [{{"n": 1, "sentence": "...", "talking_points": ["..."], "suggested_step": "..."}}]}}"""

# The only facts ever sent. A whitelist, so a new evidence field can't leak by accident.
# Evidence key -> the name Gemini sees
EVIDENCE_FACTS = {
    "baseline": "baseline_visits_per_week", "recent": "recent_visits_per_week",
    "days_since_last_visit": "days_since_last_visit", "tenure_days": "tenure_days",
    "visits_first_14_days": "visits_first_14_days", "last_weeks": "visits_last_4_weeks",
    "usual_days": "usual_days", "usual_time": "usual_time_window", "usual_day_hits": "usual_day_visits_last_3_weeks",
    "usual_day_hits_before": "usual_day_visits_normal_3_weeks", "regular_class": "regular_class",
    "no_shows": "no_shows_last_3_weeks", "late_cancels": "late_cancels_last_3_weeks",
    "declined_payments_30d": "declined_payments_last_30_days", "recurring_purchase": "recurring_purchase",
    "days_since_purchase": "days_since_purchase", "spend_baseline": "spend_per_month_before",
    "spend_recent": "spend_per_month_recently",
}
PROFILE_FACTS = ["baseline_visits_per_week", "recent_visits_per_week", "days_since_last_visit",
                 "usual_days", "usual_time_window"]

WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10}
PROMISE = re.compile(r"\bguarantee|\bpromise|\bfree\b|\brefund|\bwaive|%\s*off|money back", re.IGNORECASE)
POLICY = re.compile(r"discount|freeze|pause|cancel(lation)? fee|\bprice|\bdeal\b", re.IGNORECASE)
URL = re.compile(r"https?://|www\.|\.(com|net|org|io)\b", re.IGNORECASE)


# ---------- settings and the client ----------

def get_ai_settings():
    """(key, model) from Streamlit secrets, or (None, None). The key is never printed or logged."""
    try:
        key = st.secrets.get("GEMINI_API_KEY")
        model = st.secrets.get("LLM_MODEL", "gemini-2.5-flash")
    except Exception:
        return None, None
    if not key or key.startswith("PASTE") or key.startswith("paste"):
        return None, None
    return key, model


def ai_enabled():
    """The owner's switch under Settings > Flagging rules (off until they turn it on)."""
    return queries.get_setting("ai_explanations", "off") == "on"


def make_client(key):
    """The OpenAI client pointed at Gemini. Tests replace this function, so they never call the real API."""
    from openai import OpenAI
    return OpenAI(api_key=key, base_url=GEMINI_URL, timeout=20, max_retries=1)


# ---------- what is sent ----------

def facts_for(flag, profile):
    """Severity, signal names and the numbers the rules used. Never names, IDs, contact details, prices or notes."""
    evidence = json.loads(flag["flag_evidence"] or "{}")
    facts = {"severity": flag["severity"], "signals": [name.replace("_", " ") for name in evidence],
             "recent_weeks": 3, "baseline_weeks": 8}
    for numbers in evidence.values():
        for key, name in EVIDENCE_FACTS.items():  # every "text" key is dropped here
            if numbers.get(key) is not None:
                facts[name] = numbers[key]
    for key in PROFILE_FACTS:
        if profile and profile.get(key) is not None:
            facts.setdefault(key, profile[key])
    # The rule windows, so "in their first 14 days" or "in 30 days" aren't invented numbers
    if "visits_first_14_days" in facts:
        facts["first_days"] = 14
    if "declined_payments_last_30_days" in facts:
        facts["declined_window_days"] = 30
    for key in ["spend_per_month_before", "spend_per_month_recently"]:
        if key in facts:
            facts[key] = round(facts[key])
    return facts


def evidence_hash(evidence):
    return hashlib.sha256((evidence or "").encode("utf-8")).hexdigest()[:16]


# ---------- C6: the checker ----------

def numbers_in(text):
    """Every number in a piece of text, rounded to 1 decimal. Words "one" to "ten" count too."""
    text = re.sub(r"(\d),(\d)", r"\1\2", text)  # 1,234 -> 1234
    found = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)]
    found += [WORD_NUMBERS[word] for word in re.findall(r"[a-z]+", text.lower()) if word in WORD_NUMBERS]
    return {round(n, 1) for n in found}


def allowed_numbers(facts):
    """Every number that appears anywhere in the facts (also inside text like "6-8 AM")."""
    allowed = set()
    for value in facts.values():
        for part in value if isinstance(value, list) else [value]:
            if isinstance(part, (int, float)):
                allowed.add(round(float(part), 1))
            elif isinstance(part, str):
                allowed |= numbers_in(part)
    return allowed


def has_personal_info(text, name):
    if "@" in text or URL.search(text):
        return True
    for match in re.findall(r"[\d\s\-()+.]{7,}", text):  # 7+ digits with spaces, dashes or brackets
        if sum(c.isdigit() for c in match) >= 7:
            return True
    parts = [part for part in re.split(r"[\s,]+", name or "") if len(part) >= 2]
    return any(re.search(rf"\b{re.escape(part)}\b", text, re.IGNORECASE) for part in parts)


def check(item, facts, name):
    """C6: None if the answer is safe to show, otherwise the name of the check that failed."""
    sentence = item.get("sentence") if isinstance(item.get("sentence"), str) else ""
    points = item.get("talking_points") or []
    if not isinstance(points, list) or not all(isinstance(p, str) for p in points):
        return "talking points"
    plain = re.sub(r"\d\.\d", "00", sentence.strip())  # a decimal point isn't the end of a sentence
    marks = re.findall(r"[.!?]", plain)
    if not plain or len(marks) > 1 or (marks and not plain.endswith(marks[0])) or len(plain.split()) > 30:
        return "one sentence"
    if len(points) > 2 or any(len(p.split()) > 12 for p in points):
        return "talking points"
    text = " ".join([sentence] + points)
    if has_personal_info(text, name):
        return "personal info"
    if PROMISE.search(text):
        return "promise"
    if not numbers_in(text) <= allowed_numbers(facts):
        return "invented number"
    return None


def apply_policy(item):
    """
    Discounts, freezes and prices are the owner's call: a step or talking point about them becomes
    "Needs owner" and the talking point is removed. Returns (step, talking points, overridden).
    """
    step = str(item.get("suggested_step") or "").strip()
    points = [p.strip() for p in item.get("talking_points") or []]
    kept = [p for p in points if not POLICY.search(p)]
    if POLICY.search(step) or len(kept) < len(points):
        return "Needs owner", kept, True
    step = next((s for s in STEPS if s.lower() == step.lower()), "Call this week")
    return step, kept, False


# ---------- C5: asking Gemini and saving ----------

def ask(client, model, facts_list):
    """One request for up to 10 flags, numbered 1, 2, 3... Returns {number: answer}. Raises on any problem."""
    items = [{"n": n, "facts": facts} for n, facts in enumerate(facts_list, start=1)]
    response = client.chat.completions.create(
        model=model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": json.dumps({"items": items})}],
    )
    text = (response.choices[0].message.content or "").strip()
    text = re.sub(r"^```(json)?|```$", "", text).strip()  # some models wrap JSON in a code block
    answers = {}
    for answer in json.loads(text)["items"]:
        if isinstance(answer, dict) and str(answer.get("n", "")).isdigit():
            answers[int(answer["n"])] = answer
    return answers


def log(conn, username, action, details=""):
    """Activity log on the same connection, so it's saved with the flags (never the key or the AI text)."""
    conn.execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details))


def save_template(conn, flag_id, evidence=None):
    """Back to the template reason. evidence = the hash when it was checked and rejected (so it isn't re-asked)."""
    conn.execute("UPDATE flags SET explanation = NULL, talking_points = NULL, suggested_step = NULL, "
                 "explanation_source = 'template', explained_evidence = ?, explained_at = datetime('now', 'localtime') "
                 "WHERE id = ?", (evidence, flag_id))


def clear_ai_explanations():
    """Every flag back to its template (used when the owner turns AI off, or the key is gone)."""
    conn = get_connection()
    with conn:
        conn.execute("UPDATE flags SET explanation = NULL, talking_points = NULL, suggested_step = NULL, "
                     "explanation_source = 'template', explained_evidence = NULL, explained_at = NULL "
                     "WHERE explanation_source = 'ai' OR explained_evidence IS NOT NULL")
    conn.close()


def explain_open_flags(username):
    """
    Explain every open High/Medium flag whose evidence changed since it was last explained.
    Returns {"enabled", "written", "template", "rejected", "policy", "failed"}.
    """
    counts = {"enabled": False, "written": 0, "template": 0, "rejected": 0, "policy": 0, "failed": 0}
    key, model = get_ai_settings()
    if not key or not model or not ai_enabled():
        clear_ai_explanations()  # no client is created: the templates are used
        conn = get_connection()
        log(conn, username, summary(counts))  # every run is in the activity log, even when AI is off
        conn.commit()
        conn.close()
        return counts
    counts["enabled"] = True

    conn = get_connection()
    try:
        rows = conn.execute("""
            SELECT f.id, f.member_id, f.severity, f.flag_evidence, f.explained_evidence, m.name
            FROM flags f JOIN members m ON m.member_id = f.member_id
            WHERE f.outcome = 'Open' AND f.status != 'Dismissed' AND f.severity IN ('High', 'Medium')
            ORDER BY f.id
        """).fetchall()
        todo = [row for row in rows if row["explained_evidence"] != evidence_hash(row["flag_evidence"])]
        client = make_client(key) if todo else None

        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start:start + BATCH_SIZE]
            facts = [facts_for(row, patterns.get_profile(conn, row["member_id"])) for row in batch]
            try:
                answers = ask(client, model, facts)
            except Exception as error:  # timeout, API error, bad JSON: retry these next run
                counts["failed"] += 1
                log(conn, username, "AI call failed", type(error).__name__)
                answers = {}

            for n, (row, flag_facts) in enumerate(zip(batch, facts), start=1):
                evidence = evidence_hash(row["flag_evidence"])
                answer = answers.get(n)
                if answer is None:  # failed call or missing item: template, and try again next run
                    save_template(conn, row["id"])
                    counts["template"] += 1
                    continue
                problem = check(answer, flag_facts, row["name"])
                if problem:
                    log(conn, username, "AI explanation rejected", f"flag {row['id']}: {problem}")
                    save_template(conn, row["id"], evidence)
                    counts["rejected"] += 1
                    counts["template"] += 1
                    continue
                step, points, overridden = apply_policy(answer)
                if overridden:
                    log(conn, username, "policy override", f"flag {row['id']}: next step set to Needs owner")
                    counts["policy"] += 1
                conn.execute("UPDATE flags SET explanation = ?, talking_points = ?, suggested_step = ?, "
                             "explanation_source = 'ai', explained_evidence = ?, "
                             "explained_at = datetime('now', 'localtime') WHERE id = ?",
                             (answer["sentence"].strip(), json.dumps(points), step, evidence, row["id"]))
                counts["written"] += 1

        log(conn, username, summary(counts))
        conn.commit()
    finally:
        conn.close()
    return counts


def summary(counts):
    """The one line for the activity log and the Upload and Settings pages."""
    if not counts or not counts["enabled"]:
        return "AI explanations are off: template reasons are used."
    return (f"AI explanations: {counts['written']} written, {counts['template']} used template "
            f"({counts['rejected']} rejected by checker, {counts['policy']} policy overrides, "
            f"{counts['failed']} failed calls)")
