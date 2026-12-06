"""
C5 Explanation Generator + C6 Explanation Checker.

The report asks Gemini for 2 sentences (what changed + why check in now) for each open flag, High first.
To use as little of the free quota as possible:
- a saved sentence (data/saved_explanations.csv) with the same rule and numbers is used with no call at all,
- members already explained with the same rule and numbers are skipped,
- each member is one short line of numbers (never names, IDs, contact details, prices or notes),
- 25 members a request (10 for Gemma), one request at a time, 5 seconds apart, at most 50 a day,
- on a 429 (or any failed call) the next model in MODELS is tried; if all fail, templates are used.
Every answer is checked (C6) before it's saved. No database connection is open while Gemini answers.
"""

import csv
import hashlib
import json
import math
import os
import re
import time
from contextlib import closing

import requests
import streamlit as st

from backend import patterns
from backend.database import PROJECT_DIR, get_connection

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-31b-it"]  # tried in this order
BATCH_SIZE = 25  # members per request for Gemini models
GEMMA_BATCH_SIZE = 10
MAX_REQUESTS_PER_DAY = 50  # counted in the activity log, across all models
SECONDS_BETWEEN_REQUESTS = 5
TIMEOUT = 180  # seconds
MAX_WORDS = 30  # per sentence
SAVED_FILE = os.path.join(PROJECT_DIR, "data", "saved_explanations.csv")
PROMPT_VERSION = "3-short-lines"  # part of the saved hash, so answers from an older prompt are written again
WINDOWS = {3.0, 8.0}  # "the last 3 weeks" and "the 8 weeks before": in the prompt, so not invented numbers

PROMPT = f"""You write notes for gym front-desk staff about members who may be drifting away.
Each line below is one member: id, rule, weekly visits in their normal 8 weeks (before) and in the last 3 weeks
(now), days since their last visit, and their plan.
For each member write exactly 2 short sentences, about 15 words each, never more than {MAX_WORDS}:
1) what changed, using only the numbers given; 2) why a friendly check-in now could help.
No names, no promises, no discounts, freezes or prices. Never invent numbers.
Answer with compact JSON only: [{{"id": 1, "text": "Sentence one. Sentence two."}}]"""

WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
PROMISE = re.compile(r"\bguarantee|\bpromise|\bfree\b|\brefund|\bwaive|%\s*off|money back", re.IGNORECASE)
POLICY = re.compile(r"discount|freeze|pause|cancel(lation)? fee|\bprice|\bdeal\b", re.IGNORECASE)
URL = re.compile(r"https?://|www\.|\.(com|net|org|io)\b", re.IGNORECASE)


# ---------- settings ----------

def get_ai_settings():
    """(key, the models to try in order) from Streamlit secrets, or (None, None). The key is never shown or logged.
    LLM_MODEL in secrets, if set, is tried first."""
    try:
        key = st.secrets["GEMINI_API_KEY"]
        first = st.secrets.get("LLM_MODEL")
    except Exception:  # no secrets.toml, or no key in it
        return None, None
    if not key or key.lower().startswith("paste"):
        return None, None
    return key, ([first] if first else []) + [model for model in MODELS if model != first]


def batch_size(model):
    return GEMMA_BATCH_SIZE if model.startswith("gemma") else BATCH_SIZE


# ---------- what is sent: one short line per member ----------

def facts_for(flag, profile, plan):
    """The rule and the few numbers the sentences need. Never names, IDs, contact details, prices or notes."""
    p = profile or {}
    facts = {"rule": flag["flag_type"]}
    for name, key in [("weekly_avg_before", "baseline_visits_per_week"), ("weekly_avg_now", "recent_visits_per_week"),
                      ("days_since_last_visit", "days_since_last_visit")]:
        if p.get(key) is not None:
            facts[name] = round(p[key], 1)
    facts["plan"] = plan or "unknown"
    return facts


def numbers_line(facts):
    """'weekly_avg_before=3.2; weekly_avg_now=0.7; days_since_last_visit=9; plan=Basic Monthly'"""
    return "; ".join(f"{name}={value}" for name, value in facts.items() if name != "rule")


def member_line(number, facts):
    return f"id={number}; rule={facts['rule']}; {numbers_line(facts)}"


def evidence_hash(facts):
    """Same rule and numbers = same hash, so a member isn't sent again until something changes."""
    text = PROMPT_VERSION + facts["rule"] + numbers_line(facts)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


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


def check(text, facts, name):
    """C6: None if the 2 sentences are safe to show, otherwise the name of the check that failed."""
    text = plain_times(text if isinstance(text, str) else "")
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
    if not numbers_in(text) <= allowed_numbers(facts) | WINDOWS:
        return "invented number"
    return None



# ---------- C5: asking Gemini ----------

def ask(key, model, facts_list):
    """One request. Returns (answers {id: text}, usageMetadata, problem). problem is None, or safe to log
    (just "HTTP 429" or "empty answer": never the body, which could repeat the key)."""
    lines = "\n".join(member_line(number, facts) for number, facts in enumerate(facts_list, start=1))
    config = {"maxOutputTokens": 2000, "temperature": 0.2}
    if not model.startswith("gemma"):  # Gemma doesn't take these two
        config.update({"thinkingConfig": {"thinkingBudget": 0}, "responseMimeType": "application/json"})
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT + "\n\n" + lines}]}], "generationConfig": config}
    response = requests.post(GEMINI_URL.format(model=model), json=body, timeout=TIMEOUT,
                             headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    if response.status_code != 200:
        return None, {}, f"HTTP {response.status_code}"
    data = response.json()
    usage = data.get("usageMetadata") or {}
    candidates = data.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    text = "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
    if "[" not in text:
        return None, usage, "empty answer"
    items = json.loads(text[text.index("["):text.rindex("]") + 1])  # Gemma can wrap the JSON in other text
    answers = {}
    for item in items:
        if isinstance(item, dict) and str(item.get("id", "")).isdigit():
            answers[int(item["id"])] = item.get("text")
    return answers, usage, None


# ---------- saving ----------

def log(conn, username, action, details=""):
    """Activity log on the same connection (never the key or the AI text)."""
    conn.execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details))


def save_template(conn, flag_id, evidence=None):
    """Back to the template reason. evidence = the hash when it was checked and rejected (so it isn't re-asked)."""
    conn.execute("UPDATE flags SET explanation = NULL, suggested_step = NULL, explanation_source = 'template', "
                 "explained_evidence = ?, explained_at = datetime('now', 'localtime') WHERE id = ?", (evidence, flag_id))


def save_ai(conn, flag_id, explanation, evidence):
    conn.execute("UPDATE flags SET explanation = ?, suggested_step = NULL, explanation_source = 'ai', "
                 "explained_evidence = ?, explained_at = datetime('now', 'localtime') WHERE id = ?",
                 (explanation, evidence, flag_id))


def requests_today(conn):
    return conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'AI request' "
                        "AND date(created_at) = date('now', 'localtime')").fetchone()[0]


def load_saved():
    """{(rule, numbers line): the 2 sentences} from data/saved_explanations.csv, or {} if there's no file."""
    if not os.path.exists(SAVED_FILE):
        return {}
    with open(SAVED_FILE, newline="", encoding="utf-8") as file:
        return {(row["rule"], row["numbers"]): row["text"] for row in csv.DictReader(file)}


def open_flags(conn):
    """Every open flag with its facts: High, then Medium, then Low (biggest revenue at risk first)."""
    rows = conn.execute("""
        SELECT f.id, f.member_id, f.flag_type, f.explained_evidence, f.explanation, f.explanation_source, m.plan,
               decrypt(m.name) AS name  -- only so the checker can reject a sentence that names them
        FROM flags f JOIN members m ON m.member_id = f.member_id
        WHERE f.outcome = 'Open' AND f.status != 'Dismissed'
        ORDER BY CASE f.severity WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
                 f.revenue_at_risk IS NULL, f.revenue_at_risk DESC, f.id
    """).fetchall()
    flags = []
    for row in rows:
        facts = facts_for(row, patterns.get_profile(conn, row["member_id"]), row["plan"])
        flags.append({**dict(row), "facts": facts, "evidence": evidence_hash(facts)})
    return flags


def explain_open_flags(username, progress=None):
    """
    Explain the open flags whose rule or numbers changed since they were last explained.
    progress(step, text) is called with step 3 of the report's progress screen, if given.
    Returns {"enabled", "written", "saved", "template", "left", "requests", "failed", "stopped", "error"}:
    saved = from saved_explanations.csv, template = rejected by the checker, left = tried next run.
    """
    counts = {"enabled": False, "written": 0, "saved": 0, "template": 0, "left": 0, "requests": 0, "failed": 0,
              "stopped": False, "error": None}
    key, models = get_ai_settings()
    if not key:  # no key: no request is made, the templates are used
        if progress:
            progress(3, "Using templates (no AI key)")
        with closing(get_connection()) as conn, conn:
            log(conn, username, summary(counts))
        return counts
    counts["enabled"] = True

    # 1. Saved sentences first: no call at all
    saved = load_saved()
    queue = []
    with closing(get_connection()) as conn, conn:
        for flag in open_flags(conn):
            if flag["explained_evidence"] == flag["evidence"]:
                continue  # already explained with the same rule and numbers
            text = saved.get((flag["facts"]["rule"], numbers_line(flag["facts"])))
            if text:
                save_ai(conn, flag["id"], text, flag["evidence"])
                counts["saved"] += 1
            else:
                queue.append(flag)
    if progress and not queue:
        progress(3, "AI explanations are up to date")

    # 2. The rest from Gemini, one request at a time, moving to the next model when one is limited
    model_number = 0
    while queue:
        with closing(get_connection()) as conn:
            if requests_today(conn) >= MAX_REQUESTS_PER_DAY:
                counts["error"] = "daily request cap"
                break
        model = models[model_number]
        batch = queue[:batch_size(model)]
        if counts["requests"]:
            time.sleep(SECONDS_BETWEEN_REQUESTS)
        counts["requests"] += 1
        if progress:
            progress(3, f"Writing AI explanations: request {counts['requests']} with {model} "
                        f"({len(queue)} members left, a few seconds apart to respect the free limit)")
        try:
            answers, usage, problem = ask(key, model, [flag["facts"] for flag in batch])  # no connection open
        except Exception as error:  # timeout, no internet, bad JSON. Only the type: never the key
            answers, usage, problem = None, {}, type(error).__name__
        with closing(get_connection()) as conn, conn:
            log(conn, username, "AI request", f"{model}, {len(batch)} members: " + (problem or (
                f"{usage.get('promptTokenCount', 0)} tokens in, {usage.get('candidatesTokenCount', 0)} out")))
        if problem:
            counts["failed"] += 1
            model_number += 1
            if model_number == len(models):  # every model is limited or failing: templates until next run
                counts["error"] = problem
                break
            continue

        with closing(get_connection()) as conn, conn:  # a new, short connection just to save this batch
            for number, flag in enumerate(batch, start=1):
                text = answers.get(number)
                if text is None:  # missing from the answer: template for now, tried again next run
                    counts["left"] += 1
                    continue
                failed_check = check(text, flag["facts"], flag["name"])
                if failed_check:
                    log(conn, username, "AI explanation rejected", f"flag {flag['id']}: {failed_check}")
                    save_template(conn, flag["id"], flag["evidence"])
                    counts["template"] += 1
                else:
                    save_ai(conn, flag["id"], " ".join(split_sentences(text)), flag["evidence"])
                    counts["written"] += 1
        queue = queue[len(batch):]

    counts["left"] += len(queue)
    counts["stopped"] = bool(queue)
    with closing(get_connection()) as conn, conn:
        log(conn, username, summary(counts))
    return counts


def summary(counts):
    """The one line for the activity log and the report."""
    if not counts or not counts["enabled"]:
        return "AI explanations: using templates (no key set)."
    text = (f"AI explanations: {counts['written']} written, {counts['saved']} from saved, "
            f"{counts['template']} rejected by the checker, {counts['requests']} requests")
    if counts["error"] == "daily request cap":
        text += f". Daily limit of {MAX_REQUESTS_PER_DAY} requests reached"
    elif counts["error"]:
        text += f". Every model is busy or out of quota ({counts['error']})"
    if counts["left"]:
        text += f"; {counts['left']} use template sentences until the next run"
    return text + "."
