"""
C5 Explanation Generator + C6 Explanation Checker.

After each flagging run, Gemini writes 2 sentences (what changed + why check in now) and a suggested
next step for every open High or Medium flag. Each answer is checked (C6) and the policy rule is applied
before it is saved. Only numbers and signal names are sent: never names, IDs, contact details, prices,
revenue or notes. If anything goes wrong the template reason (flags.reason) is used.
Nothing else in the app talks to Gemini.

No database connection is open while Gemini is answering: the flags are read first and the connection is
closed, then each batch's answers are saved with a new, short connection.

Requests are paced for the free tier: one at a time (never in parallel), 20 members each, at most 5 a run,
6 seconds apart. High members go first. Whoever doesn't fit keeps the template and is sent next run.
"""

import hashlib
import json
import math
import re
import time
from contextlib import closing

import requests
import streamlit as st

from backend import patterns
from backend.database import get_connection

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-flash-latest"
BATCH_SIZE = 20  # members per request: fewer, bigger requests use less of the free limit
MAX_REQUESTS_PER_RUN = 5  # so at most 100 members a run; the rest keep the template and go next run
SECONDS_BETWEEN_REQUESTS = 6  # the free tier allows about 10 requests a minute, so stay well under it
MAX_RETRY_WAIT = 30  # if Gemini asks us to wait longer than this (seconds), stop instead of waiting
TIMEOUT = 180  # seconds. Gemini can take about a minute for 10 members, so 20 need more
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
    """A non-200 or empty answer. The message is only the status code or "empty answer", so it's safe to log.
    wait: the seconds Gemini asked us to wait (or None). daily: the daily quota is used up."""

    def __init__(self, message, status=None, wait=None, daily=False):
        super().__init__(message)
        self.status, self.wait, self.daily = status, wait, daily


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
        facts["first_weeks"] = 2  # Gemini likes to say "their first two weeks"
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


def plain_times(text):
    """'5-7 a.m.' -> '5-7 AM', so the dots in a.m. / p.m. don't look like the end of a sentence.
    When a.m. ends the sentence too ('...at 7 a.m. They...' or the very end), one dot is kept: '7 AM.'"""
    text = re.sub(r"\b([aApP])\.[mM]\.(?=\s+[A-Z]|\s*$)", lambda m: m.group(1).upper() + "M.", text)
    return re.sub(r"\b([aApP])\.[mM]\.", lambda m: m.group(1).upper() + "M", text)


def split_sentences(text):
    """'Went from 3.5 to 1. Say hi.' -> ['Went from 3.5 to 1.', 'Say hi.'] (a decimal point doesn't end one)."""
    text = plain_times(text)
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
    text = plain_times(text)
    sentences = split_sentences(text)
    if len(sentences) != 2 or sentences[-1][-1] not in ".!?":
        return "two sentences"
    if any(len(sentence.split()) > MAX_WORDS for sentence in sentences):
        return "too long"
    if has_personal_info(text, name):
        return "personal info"
    if PROMISE.search(text):
        return "promise"
    if POLICY.search(text):  # discounts, freezes, prices: staff shouldn't see the AI suggest them
        return "owner topic"
    if not numbers_in(text) <= allowed_numbers(facts):
        return "invented number"
    return None


def apply_policy(item):
    """
    Discounts, freezes and prices are the owner's call: a step about them becomes "Needs owner".
    (Sentences about them never get here: the checker rejects them.) Returns (step, overridden).
    """
    step = str(item.get("suggested_step") or "").strip()
    if POLICY.search(step):
        return "Needs owner", True
    return next((s for s in STEPS if s.lower() == step.lower()), "Call this week"), False


# ---------- C5: asking Gemini ----------

def limit_details(response):
    """For a 429: (seconds to wait or None, is the daily quota used up). Reads the Retry-After header,
    or "retry in 12s" / "retryDelay": "12s" in the error. Never logs the body (it could repeat the key)."""
    text = getattr(response, "text", None)
    body = text if isinstance(text, str) else json.dumps(response.json())
    daily = bool(re.search(r"per ?day|daily", body, re.IGNORECASE))
    wait = (getattr(response, "headers", None) or {}).get("Retry-After")
    if wait is None:
        found = re.search(r"retry in ([\d.]+) ?s|\"retryDelay\":\s*\"([\d.]+)s\"", body, re.IGNORECASE)
        wait = (found.group(1) or found.group(2)) if found else None
    try:
        wait = float(wait) if wait is not None else None
    except ValueError:  # Retry-After can also be a date: treat it as too long to wait
        wait = None
    return wait, daily


def ask(key, model, facts_list):
    """One request for up to 20 flags, numbered 1, 2, 3... Returns {number: answer}. Raises on any problem."""
    items = [{"n": n, "facts": facts} for n, facts in enumerate(facts_list, start=1)]
    body = {
        "systemInstruction": {"parts": [{"text": PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps({"items": items})}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    response = requests.post(GEMINI_URL.format(model=model), json=body, timeout=TIMEOUT,
                             headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    if response.status_code == 429:  # over the free limit: per minute (wait a bit) or per day (stop)
        wait, daily = limit_details(response)
        raise GeminiError("HTTP 429 (daily quota)" if daily else "HTTP 429", 429, wait, daily)
    if response.status_code != 200:
        raise GeminiError(f"HTTP {response.status_code}", response.status_code)
    # Every text part: newer models can put a "thought" part first, and a blocked answer has no content at all
    candidates = response.json().get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    text = "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
    if not text:
        raise GeminiError("empty answer")  # blocked or empty: template, tried again next run
    text = re.sub(r"^```(json)?|```$", "", text).strip()  # some models wrap JSON in a code block
    answers = {}
    for answer in json.loads(text)["items"]:
        if isinstance(answer, dict) and str(answer.get("n", "")).isdigit():
            answers[int(answer["n"])] = answer
    return answers


def ask_with_one_retry(key, model, facts_list):
    """ask(), tried once more only when waiting can help: a 429 asking for a short wait (30 s or less),
    or a timeout / 5xx after 5 seconds. A used-up daily quota is never retried."""
    try:
        return ask(key, model, facts_list)
    except GeminiError as error:
        if error.status == 429 and not error.daily and error.wait is not None and error.wait <= MAX_RETRY_WAIT:
            time.sleep(error.wait)
        elif error.status and error.status >= 500:
            time.sleep(5)
        else:
            raise
    except requests.Timeout:
        time.sleep(5)
    return ask(key, model, facts_list)  # the one retry: if this fails too, the run stops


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
    High first (biggest revenue at risk first), then Medium. The connection is closed before any call to Gemini."""
    with closing(get_connection()) as conn:
        rows = conn.execute("""
            SELECT f.id, f.member_id, f.severity, f.flag_evidence, f.explained_evidence, m.name
            FROM flags f JOIN members m ON m.member_id = f.member_id
            WHERE f.outcome = 'Open' AND f.status != 'Dismissed' AND f.severity IN ('High', 'Medium')
            ORDER BY f.severity = 'Medium', f.revenue_at_risk IS NULL, f.revenue_at_risk DESC, f.id
        """).fetchall()
        return [{"id": row["id"], "name": row["name"], "evidence": evidence_hash(row["flag_evidence"]),
                 "facts": facts_for(row, patterns.get_profile(conn, row["member_id"]))}
                for row in rows if row["explained_evidence"] != evidence_hash(row["flag_evidence"])]


def explain_open_flags(username, progress=None):
    """
    Explain the open High/Medium flags whose numbers changed since they were last explained, paced for the
    free limit (see the numbers at the top). progress(step, text) is called with step 3 of the report's
    progress screen, if given.
    Returns {"enabled", "written", "template", "left", "rejected", "policy", "failed", "stopped", "error"}:
    template = rejected by the checker (kept as template), left = not written this run (tried next run).
    """
    counts = {"enabled": False, "written": 0, "template": 0, "left": 0, "rejected": 0, "policy": 0,
              "failed": 0, "stopped": False, "error": None}
    key, model = get_ai_settings()
    if not key:  # no key: no request is made, the templates are used
        if progress:
            progress(3, "Using templates (no AI key)")
        with closing(get_connection()) as conn, conn:
            log(conn, username, summary(counts))  # every run is in the activity log
        return counts
    counts["enabled"] = True

    todo = read_todo()
    batches = [todo[start:start + BATCH_SIZE] for start in range(0, len(todo), BATCH_SIZE)]
    to_send = batches[:MAX_REQUESTS_PER_RUN]
    counts["left"] = len(todo) - sum(len(batch) for batch in to_send)  # didn't fit this run
    counts["stopped"] = counts["left"] > 0
    if progress and not todo:
        progress(3, "AI explanations are up to date")

    for number, batch in enumerate(to_send, start=1):
        if counts["error"]:  # we stopped: everyone after this keeps the template until next run
            counts["left"] += len(batch)
            continue
        if progress:
            progress(3, f"Writing AI explanations: request {number} of {len(to_send)} (waiting a few seconds "
                        "between requests to respect the free limit)")
        if number > 1:
            time.sleep(SECONDS_BETWEEN_REQUESTS)  # one at a time, never all at once
        try:
            answers = ask_with_one_retry(key, model, [flag["facts"] for flag in batch])  # no connection open
        except GeminiError as error:
            counts["error"] = str(error)
        except Exception as error:  # timeout, no internet, bad JSON. Only the type: never the key
            counts["error"] = type(error).__name__
        if counts["error"]:
            counts["failed"] += 1
            counts["stopped"] = True
            counts["left"] += len(batch)
            with closing(get_connection()) as conn, conn:
                log(conn, username, "AI call failed", counts["error"])
            continue

        with closing(get_connection()) as conn, conn:  # a new, short connection just to save this batch
            for n, flag in enumerate(batch, start=1):
                answer = answers.get(n)
                if answer is None:  # missing from the answer: template for now, tried again next run
                    counts["left"] += 1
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
    """The one line for the activity log and the report."""
    if not counts or not counts["enabled"]:
        return "AI explanations: using templates (no key set)."
    if counts["stopped"]:
        return (f"AI limit reached: {counts['written']} written, {counts['left']} will be written next run."
                + why_failed(counts["error"]))
    text = (f"AI explanations: {counts['written']} written, {counts['template']} used template "
            f"({counts['rejected']} rejected by checker, {counts['policy']} policy overrides)")
    return text + (f", {counts['left']} left for next run." if counts["left"] else ".")


def why_failed(problem):
    """A plain reason after the summary when a call failed, like ' Gemini was busy (HTTP 503).'"""
    if not problem:
        return ""
    if problem == "HTTP 429 (daily quota)":
        reason = "The daily AI quota is used up"
    elif problem == "HTTP 429":
        reason = "Over the free per-minute limit"
    elif problem in ("HTTP 500", "HTTP 503"):
        reason = "Gemini was busy"
    elif "Timeout" in problem:
        reason = "Gemini took too long to answer"
    elif problem == "empty answer":
        reason = "Gemini sent back an empty or blocked answer"
    elif problem in ("HTTP 400", "HTTP 401", "HTTP 403"):
        reason = "Gemini refused the key or the model name in secrets.toml"
    else:
        reason = "The call to Gemini failed"
    return f" {reason} ({problem})."
