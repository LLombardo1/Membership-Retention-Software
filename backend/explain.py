"""
C5 Explanation Generator + C6 Explanation Checker.

After each flagging run, Gemini writes 2 sentences (what changed + why check in now) and a suggested
next step for every open High or Medium flag. Each answer is checked (C6) and the policy rule is applied
before it is saved. Only numbers and signal names are sent: never names, IDs, contact details, prices,
revenue or notes. If anything goes wrong the template reason (flags.reason) is used.
Nothing else in the app talks to Gemini.

No database connection is open while Gemini is answering: the flags are read first and the connection is
closed, then each batch's answers are saved with a new, short connection.
"""

import hashlib
import json
import math
import re
from contextlib import closing

import requests
import streamlit as st

from backend import patterns
from backend.database import get_connection

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-flash-latest"
BATCH_SIZE = 10
MAX_WORDS = 30  # per sentence
PROMPT_VERSION = "2-longer-sentences"  # part of the saved hash, so answers from an older prompt are written again
STEPS = ["Call this week", "Say hello at their usual time", "Send a check-in text from staff phone", "Needs owner"]

PROMPT = f"""You help front-desk staff at an independent gym understand why a member was flagged as possibly
drifting away. You get numbered items, each with facts about one member (numbers and signal names only).
For each numbered member write exactly 2 sentences, about 20 to {MAX_WORDS} words each (never more than {MAX_WORDS}).
Sentence 1: what changed, using only the numbers given, and how it compares with their usual habit
(e.g. 'Visits dropped from about 4 a week to just 1 over the last 3 weeks, and they have not come in for 9 days.').
Sentence 2: why staff should check in now and what a friendly check-in could ask about
(e.g. 'They were a steady regular, so a quick hello asking about their schedule could catch a problem early.').
Plain words, no names, no promises, no discounts. Never invent numbers.
Also pick "suggested_step": exactly one of: {", ".join(f'"{step}"' for step in STEPS)}.
Answer with JSON only: {{"items": [{{"n": 1, "explanation": "Sentence one. Sentence two.", "suggested_step": "..."}}]}}"""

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
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
PROMISE = re.compile(r"\bguarantee|\bpromise|\bfree\b|\brefund|\bwaive|%\s*off|money back", re.IGNORECASE)
POLICY = re.compile(r"discount|freeze|pause|cancel(lation)? fee|\bprice|\bdeal\b", re.IGNORECASE)
URL = re.compile(r"https?://|www\.|\.(com|net|org|io)\b", re.IGNORECASE)


class GeminiError(Exception):
    """A non-200 answer. The message is only the status code, so it's safe to log."""


# ---------- settings ----------

def get_ai_settings():
    """(key, model) from Streamlit secrets, or (None, None). The key is never printed or logged."""
    try:
        key = st.secrets["GEMINI_API_KEY"]
        model = st.secrets.get("LLM_MODEL", DEFAULT_MODEL)
    except Exception:  # no secrets.toml, or no key in it
        return None, None
    if not key or key.lower().startswith("paste"):
        return None, None
    return key, model or DEFAULT_MODEL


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
    return hashlib.sha256((PROMPT_VERSION + (evidence or "")).encode("utf-8")).hexdigest()[:16]


# ---------- C6: the checker ----------

def numbers_in(text):
    """Every number in a piece of text, rounded to 1 decimal. Words "one" to "twelve" count too."""
    text = re.sub(r"(\d),(\d)", r"\1\2", text)  # 1,234 -> 1234
    found = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)]
    found += [WORD_NUMBERS[word] for word in re.findall(r"[a-z]+", text.lower()) if word in WORD_NUMBERS]
    return {round(n, 1) for n in found}


def allowed_numbers(facts):
    """Every number in the facts (also inside text like "5-7 AM"), plus each one rounded to a whole number,
    so "about 4" is fine for 3.62."""
    allowed = set()
    for value in facts.values():
        for part in value if isinstance(value, list) else [value]:
            if isinstance(part, bool):
                continue
            if isinstance(part, (int, float)):
                found = {float(part)}
            elif isinstance(part, str):
                found = numbers_in(part)
            else:
                continue
            for n in found:
                allowed |= {round(n, 1), float(math.floor(n + 0.5))}
    return allowed


def split_sentences(text):
    """'Went from 3.5 to 1. Say hi.' -> ['Went from 3.5 to 1.', 'Say hi.'] (a decimal point doesn't end one)."""
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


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
    text = item.get("explanation") if isinstance(item.get("explanation"), str) else ""
    sentences = split_sentences(text)
    if len(sentences) != 2 or not sentences[-1][-1] in ".!?":
        return "two sentences"
    if any(len(sentence.split()) > MAX_WORDS for sentence in sentences):
        return "too long"
    if has_personal_info(text, name):
        return "personal info"
    if PROMISE.search(text):
        return "promise"
    if not numbers_in(text) <= allowed_numbers(facts):
        return "invented number"
    return None


def apply_policy(item):
    """
    Discounts, freezes and prices are the owner's call: if the step or the explanation is about them,
    the step becomes "Needs owner". Returns (step, overridden).
    """
    step = str(item.get("suggested_step") or "").strip()
    if POLICY.search(step) or POLICY.search(item.get("explanation") or ""):
        return "Needs owner", True
    return next((s for s in STEPS if s.lower() == step.lower()), "Call this week"), False


# ---------- C5: asking Gemini ----------

def ask(key, model, facts_list):
    """One request for up to 10 flags, numbered 1, 2, 3... Returns {number: answer}. Raises on any problem."""
    items = [{"n": n, "facts": facts} for n, facts in enumerate(facts_list, start=1)]
    body = {
        "systemInstruction": {"parts": [{"text": PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps({"items": items})}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    response = requests.post(GEMINI_URL.format(model=model), json=body, timeout=20,
                             headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    if response.status_code != 200:
        raise GeminiError(f"HTTP {response.status_code}")  # 429 = over the free limit
    text = response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    text = re.sub(r"^```(json)?|```$", "", text).strip()  # some models wrap JSON in a code block
    answers = {}
    for answer in json.loads(text)["items"]:
        if isinstance(answer, dict) and str(answer.get("n", "")).isdigit():
            answers[int(answer["n"])] = answer
    return answers


# ---------- saving ----------

def log(conn, username, action, details=""):
    """Activity log on the same connection, so it's saved with the flags (never the key or the AI text)."""
    conn.execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details))


def save_template(conn, flag_id, evidence=None):
    """Back to the template reason. evidence = the hash when it was checked and rejected (so it isn't re-asked)."""
    conn.execute("UPDATE flags SET explanation = NULL, talking_points = NULL, suggested_step = NULL, "
                 "explanation_source = 'template', explained_evidence = ?, explained_at = datetime('now', 'localtime') "
                 "WHERE id = ?", (evidence, flag_id))


def save_ai(conn, flag_id, explanation, step, evidence):
    conn.execute("UPDATE flags SET explanation = ?, talking_points = NULL, suggested_step = ?, "
                 "explanation_source = 'ai', explained_evidence = ?, explained_at = datetime('now', 'localtime') "
                 "WHERE id = ?", (explanation, step, evidence, flag_id))


def read_todo():
    """The open High/Medium flags whose numbers changed since they were last explained, with their facts.
    The connection is closed before any call to Gemini."""
    with closing(get_connection()) as conn:
        rows = conn.execute("""
            SELECT f.id, f.member_id, f.severity, f.flag_evidence, f.explained_evidence, m.name
            FROM flags f JOIN members m ON m.member_id = f.member_id
            WHERE f.outcome = 'Open' AND f.status != 'Dismissed' AND f.severity IN ('High', 'Medium')
            ORDER BY f.id
        """).fetchall()
        return [{"id": row["id"], "name": row["name"], "evidence": evidence_hash(row["flag_evidence"]),
                 "facts": facts_for(row, patterns.get_profile(conn, row["member_id"]))}
                for row in rows if row["explained_evidence"] != evidence_hash(row["flag_evidence"])]


def explain_open_flags(username, progress=None):
    """
    Explain every open High/Medium flag whose numbers changed since it was last explained.
    progress(step, text) is called with step 5 (the Upload page's progress screen), if given.
    Returns {"enabled", "written", "template", "rejected", "policy", "failed"}.
    """
    counts = {"enabled": False, "written": 0, "template": 0, "rejected": 0, "policy": 0, "failed": 0}
    key, model = get_ai_settings()
    if not key:  # no key: no request is made, the templates are used
        if progress:
            progress(5, "Using templates (no AI key)")
        with closing(get_connection()) as conn, conn:
            log(conn, username, summary(counts))  # every run is in the activity log
        return counts
    counts["enabled"] = True

    todo = read_todo()
    batches = [todo[start:start + BATCH_SIZE] for start in range(0, len(todo), BATCH_SIZE)]
    if progress:
        progress(5, f"Writing AI explanations ({len(todo)} to write)" if todo else "AI explanations are up to date")
    stopped = False  # after one failed call, the rest of this run uses templates (tried again next run)

    for number, batch in enumerate(batches, start=1):
        if progress:
            progress(5, f"Writing AI explanations (batch {number} of {len(batches)})")
        answers, problem = {}, None
        if not stopped:
            try:
                answers = ask(key, model, [flag["facts"] for flag in batch])  # no connection open here
            except GeminiError as error:
                problem = str(error)
            except Exception as error:  # timeout, no internet, bad JSON. Only the type: never the key
                problem = type(error).__name__
        if problem:
            stopped = True
            counts["failed"] += 1

        with closing(get_connection()) as conn, conn:  # a new, short connection just to save this batch
            if problem:
                log(conn, username, "AI call failed", problem)
            for n, flag in enumerate(batch, start=1):
                answer = answers.get(n)
                if answer is None:  # failed or skipped call, or a missing item: template, try again next run
                    save_template(conn, flag["id"])
                    counts["template"] += 1
                    continue
                failed_check = check(answer, flag["facts"], flag["name"])
                if failed_check:
                    log(conn, username, "AI explanation rejected", f"flag {flag['id']}: {failed_check}")
                    save_template(conn, flag["id"], flag["evidence"])
                    counts["rejected"] += 1
                    counts["template"] += 1
                    continue
                step, overridden = apply_policy(answer)
                if overridden:
                    log(conn, username, "policy override", f"flag {flag['id']}: next step set to Needs owner")
                    counts["policy"] += 1
                save_ai(conn, flag["id"], " ".join(split_sentences(answer["explanation"])), step, flag["evidence"])
                counts["written"] += 1

    with closing(get_connection()) as conn, conn:
        log(conn, username, summary(counts))
    return counts


def summary(counts):
    """The one line for the activity log and the Upload and Settings pages."""
    if not counts or not counts["enabled"]:
        return "AI explanations: using templates (no key set)."
    return (f"AI explanations: {counts['written']} written, {counts['template']} used template "
            f"({counts['rejected']} rejected by checker, {counts['policy']} policy overrides, "
            f"{counts['failed']} failed calls)")
