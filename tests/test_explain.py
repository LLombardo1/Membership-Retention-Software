"""Gemini explanations (backend/explain.py) with a fake requests.post. The real API is never called."""

import csv
import json
import os
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from backend import csv_import, csv_reader, explain, flags, prices
from backend.database import execute, fetch_one, fetch_value, get_db_path, run_query

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLUBREADY = Path(ROOT) / "tests" / "test_files" / "01_clubready"
FAKE_KEY = "AIzaTESTKEY"
GOOD = "Visits dropped from about 3 to 0.7 a week over the last 3 weeks. They were a steady regular, so a " \
       "quick hello could help."
LINE = "id=1; rule=declining_regular; weekly_avg_before=3.0; weekly_avg_now=0.7; days_since_last_visit=9; plan=Basic"


def set_key(monkeypatch, model=None):
    st.secrets.update({"GEMINI_API_KEY": FAKE_KEY})
    if model:
        st.secrets["LLM_MODEL"] = model


def fake_gemini(monkeypatch, reply):
    """
    Replace requests.post. reply(model, ids) returns the text Gemini would send, an int (an HTTP error like 429)
    or a dict (the whole answer body). Returns the list of calls.
    """
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        model = url.split("/models/")[1].split(":")[0]
        text = json["contents"][0]["parts"][0]["text"]
        lines = [line for line in text.splitlines() if line.startswith("id=")]
        ids = [int(line.split(";")[0][3:]) for line in lines]
        calls.append({"model": model, "body": json, "headers": headers, "timeout": timeout, "lines": lines})
        result = reply(model, ids)
        if isinstance(result, int):
            return SimpleNamespace(status_code=result, json=lambda: {"error": {"message": f"bad key {FAKE_KEY}"}})
        if isinstance(result, dict):
            return SimpleNamespace(status_code=200, json=lambda: result)
        return SimpleNamespace(status_code=200, json=lambda: {
            "candidates": [{"content": {"parts": [{"text": result}]}}],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 45}})
    monkeypatch.setattr(explain.requests, "post", post)
    return calls


def answer(text=GOOD):
    """A reply that gives every member the same 2 sentences."""
    return lambda model, ids: json.dumps([{"id": n, "text": text} for n in ids])


def make_flag(member_id="M1", name="Ana Ruiz", severity="High", recent=0.7, revenue=348):
    """A member with a profile (3 visits a week before, `recent` now, last visit 9 days ago) and one open flag."""
    execute("INSERT INTO members (member_id, barcode, name, plan, monthly_price) VALUES (?, ?, ?, 'Basic', 29)",
            (member_id, f"BC-{member_id}", name))
    execute("INSERT INTO member_profiles (member_id, baseline_visits_per_week, recent_visits_per_week, "
            "days_since_last_visit, weekly_counts) VALUES (?, 3.0, ?, 9, '[]')", (member_id, recent))
    evidence = {"declining_regular": {"text": f"Went from about 3 to {recent} visits a week.",
                                      "baseline": 3.0, "recent": recent}}
    execute("INSERT INTO flags (member_id, flag_type, severity, flag_evidence, reason, revenue_at_risk, status, "
            "assigned_to, explanation_source) VALUES (?, 'declining_regular', ?, ?, ?, ?, 'New', 'staff', 'template')",
            (member_id, severity, json.dumps(evidence), flags.template_reason(evidence), revenue))
    return fetch_value("SELECT MAX(id) FROM flags")


def flag(flag_id):
    return fetch_one("SELECT * FROM flags WHERE id = ?", (flag_id,))


def audit(action):
    return list(run_query("SELECT details FROM audit_log WHERE action = ? ORDER BY id", (action,))["details"])


def key_is_nowhere(app=None):
    """The fake key isn't in the activity log, or anywhere on the page."""
    log = run_query("SELECT * FROM audit_log").astype(str)
    assert not log.apply(lambda column: column.str.contains(FAKE_KEY)).any().any()
    if app:
        shown = [e.value for kind in ["markdown", "caption", "success", "info", "warning", "error", "text",
                                      "title", "subheader"] for e in getattr(app, kind)]
        assert shown and not any(FAKE_KEY in str(value) for value in shown)


# ---------- one request: short lines, few tokens ----------

def test_success_saves_two_sentences_and_logs_the_tokens(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["requests"], counts["stopped"]) == (1, 1, False)
    saved = flag(flag_id)
    assert (saved["explanation"], saved["explanation_source"]) == (GOOD, "ai")
    assert audit("AI request") == ["gemini-3.5-flash-lite, 1 members: 120 tokens in, 45 out"]

    call = calls[0]
    assert call["model"] == "gemini-3.5-flash-lite"
    assert call["headers"]["x-goog-api-key"] == FAKE_KEY and FAKE_KEY not in json.dumps(call["body"])
    assert call["body"]["generationConfig"] == {"maxOutputTokens": 2000, "temperature": 0.2,
                                                "thinkingConfig": {"thinkingBudget": 0},
                                                "responseMimeType": "application/json"}
    assert call["lines"] == [LINE]  # one short line, only these numbers
    assert len(explain.PROMPT.splitlines()) < 10

    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert GOOD in [m.value for m in app.markdown]
    assert "Next step: Call this week | Source: AI" in [c.value for c in app.caption]
    key_is_nowhere(app)


def test_gemma_has_no_thinking_config_and_smaller_batches(empty_db, monkeypatch):
    set_key(monkeypatch, model="gemma-4-31b-it")
    calls = fake_gemini(monkeypatch, answer())
    for i in range(12):
        make_flag(f"M{i}", f"Person Number{i}")
    explain.explain_open_flags("owner")
    assert [(call["model"], len(call["lines"])) for call in calls] == [("gemma-4-31b-it", 10), ("gemma-4-31b-it", 2)]
    assert calls[0]["body"]["generationConfig"] == {"maxOutputTokens": 2000, "temperature": 0.2}


def test_llm_model_in_secrets_is_tried_first(monkeypatch):
    set_key(monkeypatch, model="gemini-3.1-flash-lite")
    assert explain.get_ai_settings() == (FAKE_KEY, ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite",
                                                    "gemma-4-31b-it"])
    st.secrets.pop("LLM_MODEL")
    assert explain.get_ai_settings() == (FAKE_KEY, explain.MODELS)


def test_gemma_answer_wrapped_in_text_is_read(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda model, ids: "Here you go:\n```json\n" + answer()(model, ids) + "\n```")
    flag_id = make_flag()
    assert explain.explain_open_flags("owner")["written"] == 1 and flag(flag_id)["explanation"] == GOOD


def test_thought_part_first_is_skipped(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda model, ids: {"candidates": [{"content": {"parts": [
        {"text": "Let me think...", "thought": True}, {"text": answer()(model, ids)}]}}]})
    flag_id = make_flag()
    assert explain.explain_open_flags("owner")["written"] == 1 and flag(flag_id)["explanation"] == GOOD


# ---------- fallback: the next model on a 429 ----------

def test_429_moves_to_the_next_model_and_remembers_it(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, lambda model, ids: 429 if model == "gemini-3.5-flash-lite"
                        else answer()(model, ids))
    for i in range(30):
        make_flag(f"M{i}", f"Person Number{i}")
    counts = explain.explain_open_flags("owner")
    # The first model is limited: the same 25 go to the next one, which is kept for the rest of the run
    assert [(call["model"], len(call["lines"])) for call in calls] == [
        ("gemini-3.5-flash-lite", 25), ("gemini-3.1-flash-lite", 25), ("gemini-3.1-flash-lite", 5)]
    assert (counts["written"], counts["failed"], counts["left"]) == (30, 1, 0)
    assert audit("AI request") == ["gemini-3.5-flash-lite, 25 members: HTTP 429",
                                   "gemini-3.1-flash-lite, 25 members: 120 tokens in, 45 out",
                                   "gemini-3.1-flash-lite, 5 members: 120 tokens in, 45 out"]


def test_every_model_limited_stops_and_keeps_templates(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, lambda model, ids: 429)
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert [call["model"] for call in calls] == explain.MODELS
    assert (counts["written"], counts["left"], counts["stopped"], counts["error"]) == (0, 1, True, "HTTP 429")
    assert flag(flag_id)["explanation_source"] == "template"
    assert flag(flag_id)["explained_evidence"] is None  # tried again next run
    assert "Every model is busy or out of quota (HTTP 429)" in explain.summary(counts)
    key_is_nowhere()  # the fake error body repeats the key: it's never logged


def test_bad_json_also_tries_the_next_model(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, lambda model, ids: "[not json" if model == "gemini-3.5-flash-lite"
                        else answer()(model, ids))
    make_flag()
    assert explain.explain_open_flags("owner")["written"] == 1
    assert [call["model"] for call in calls] == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert audit("AI request")[0] == "gemini-3.5-flash-lite, 1 members: JSONDecodeError"


# ---------- fewer requests ----------

def test_order_is_high_medium_low_in_batches_of_25_five_seconds_apart(empty_db, monkeypatch, never_call_gemini):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    for i, severity in enumerate(["Low"] * 20 + ["Medium"] * 20 + ["High"] * 20):
        make_flag(f"M{i:02}", f"Person Number{i}", severity=severity)
    counts = explain.explain_open_flags("owner")
    assert [len(call["lines"]) for call in calls] == [25, 25, 10]
    assert never_call_gemini == [5, 5]  # one at a time, 5 seconds between requests
    assert counts["written"] == 60  # Low members are explained too
    # The first request held the 20 High members, then 5 Medium
    first = sorted(fetch_value("SELECT severity FROM flags WHERE id = ?", (number,)) for number in range(41, 61))
    assert set(first) == {"High"}


def test_same_rule_and_numbers_are_never_sent_twice(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    make_flag()
    explain.explain_open_flags("owner")
    explain.explain_open_flags("owner")
    assert len(calls) == 1
    execute("UPDATE member_profiles SET recent_visits_per_week = 0.3")  # the numbers changed: asked again
    explain.explain_open_flags("owner")
    assert len(calls) == 2 and "weekly_avg_now=0.3" in calls[1]["lines"][0]


def test_daily_cap_stops_calls(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    for _ in range(explain.MAX_REQUESTS_PER_DAY - 1):  # 49 requests already today, from any model
        execute("INSERT INTO audit_log (username, action, details) VALUES ('owner', 'AI request', 'earlier')")
    for i in range(30):
        make_flag(f"M{i}", f"Person Number{i}")
    counts = explain.explain_open_flags("owner")
    assert len(calls) == 1  # the 50th, then it stops
    assert (counts["written"], counts["left"], counts["error"]) == (25, 5, "daily request cap")
    assert ("Daily limit of 50 requests reached; 5 use template sentences until the next run."
            in explain.summary(counts))

    counts = explain.explain_open_flags("owner")
    assert len(calls) == 1 and counts["requests"] == 0  # still capped today


# ---------- saved sentences ----------

def test_saved_sentences_are_used_with_no_call(empty_db, monkeypatch, tmp_path):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    saved_text = "Visits fell from 3 to 0.7 a week. A quick hello at the desk could help."
    path = tmp_path / "saved_explanations.csv"
    with open(path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["member_id", "rule", "numbers", "text"])
        writer.writerow(["M1", "declining_regular", LINE.split("rule=declining_regular; ")[1], saved_text])
    monkeypatch.setattr(explain, "SAVED_FILE", str(path))
    flag_id = make_flag()
    other = make_flag("M2", "Ben Cho", recent=0.3)  # different numbers: not in the file
    counts = explain.explain_open_flags("owner")
    assert (counts["saved"], counts["written"]) == (1, 1)
    assert (flag(flag_id)["explanation"], flag(flag_id)["explanation_source"]) == (saved_text, "ai")
    assert len(calls) == 1 and len(calls[0]["lines"]) == 1  # only Ben was sent
    assert flag(other)["explanation"] == GOOD


def test_only_saved_sentences_means_no_call_at_all(empty_db, monkeypatch, tmp_path):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    path = tmp_path / "saved_explanations.csv"
    path.write_text("member_id,rule,numbers,text\nM1,declining_regular,"
                    f"\"{LINE.split('rule=declining_regular; ')[1]}\",{GOOD}\n")
    monkeypatch.setattr(explain, "SAVED_FILE", str(path))
    make_flag()
    counts = explain.explain_open_flags("owner")
    assert calls == [] and (counts["saved"], counts["requests"]) == (1, 0)


# ---------- no key, no request ----------

@pytest.mark.parametrize("secrets", [{}, {"GEMINI_API_KEY": ""}, {"GEMINI_API_KEY": "PASTE_KEY_HERE"}])
def test_no_request_without_a_key(empty_db, monkeypatch, secrets):
    st.secrets.update(secrets)
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    seen = []
    counts = explain.explain_open_flags("owner", lambda step, text: seen.append((step, text)))
    assert calls == [] and counts["enabled"] is False
    assert flag(flag_id)["explanation_source"] == "template"
    assert seen == [(3, "Using templates (no AI key)")]
    assert audit("AI explanations: using templates (no key set).") == [""]


def test_secrets_that_cant_be_read_mean_no_key(monkeypatch):
    class Broken:
        def __getitem__(self, name):
            raise FileNotFoundError("no secrets.toml")

        def get(self, *args):
            raise FileNotFoundError("no secrets.toml")
    monkeypatch.setattr(st, "secrets", Broken())
    assert explain.get_ai_settings() == (None, None)


# ---------- privacy ----------

def test_nothing_personal_is_sent(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    make_flag("SECRET-ID-77", "Zelda Quixote")
    explain.explain_open_flags("owner")
    sent = json.dumps(calls[0]["body"]).lower()
    for private in ["zelda", "quixote", "secret-id-77", "bc-secret", "348", "29", "staff", "revenue", "note",
                    FAKE_KEY.lower()]:
        assert private not in sent, private


# ---------- the checker ----------

FACTS = {"rule": "declining_regular", "weekly_avg_before": 3.0, "weekly_avg_now": 0.7, "days_since_last_visit": 9,
         "plan": "Basic"}


@pytest.mark.parametrize("text, failed", [
    ("Visits dropped from about 3 to 0.7 a week over the last 3 weeks.", "two sentences"),
    (GOOD + " Call them soon.", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week. They were a regular", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week " + "and " * 30 + "more. Say hello.", "too long"),
    ("Visits dropped from 3 to 0.7 a week over 5 weeks. A quick hello could help.", "invented number"),
    ("Visits dropped from ten to 0.7 a week. A quick hello could help.", "invented number"),
    ("Visits dropped from 3 to 0.7 a week. Call them at 555-123-4567.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Email ana@example.com today.", "personal info"),
    ("Ana went from 3 to 0.7 visits a week. A quick hello could help.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Offer a free session to win them back.", "promise"),
    ("Visits dropped from 3 to 0.7 a week. Offering a discount could win them back.", "owner topic"),
    ("Visits dropped from 3 to 0.7 a week. A freeze might suit them.", "owner topic"),
])
def test_checker_rejects(empty_db, monkeypatch, text, failed):
    assert explain.check(text, FACTS, "Ana Ruiz") == failed
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer(text))
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["template"], counts["written"]) == (1, 0)
    assert (flag(flag_id)["explanation_source"], flag(flag_id)["explanation"]) == ("template", None)
    assert flag(flag_id)["explained_evidence"] is not None  # not asked again with the same numbers
    assert audit("AI explanation rejected") == [f"flag {flag_id}: {failed}"]  # which check, never the text


@pytest.mark.parametrize("text", [
    GOOD,
    "Visits dropped from about 3 to 1 a week over the last three weeks. A quick hello could catch a problem.",
    "Down from 3 to 0.7 visits a week, last seen 9 days ago! A friendly check-in could help.",
    "They came about 3 times a week in their normal 8 weeks. Now it's 0.7, so say hello soon.",
])
def test_checker_accepts(text):
    assert explain.check(text, FACTS, "Ana Ruiz") is None


def test_am_and_pm_are_not_sentence_ends():
    text = "They usually come 5-7 a.m. but stopped 22 days ago. A quick hello could help."
    assert explain.split_sentences(text) == ["They usually come 5-7 AM but stopped 22 days ago.",
                                             "A quick hello could help."]
    assert explain.plain_times("They came at 7 a.m. Say hi.") == "They came at 7 AM. Say hi."


@pytest.mark.parametrize("rule", list(flags.RULES))
def test_every_template_is_two_short_sentences(rule):
    reason = flags.template_reason({rule: {"text": "Something changed in the last 3 weeks."}})
    sentences = explain.split_sentences(reason)
    assert len(sentences) == 2 and all(len(s.split()) <= explain.MAX_WORDS for s in sentences)


def test_missing_member_in_the_answer_uses_the_template(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda model, ids: json.dumps([{"id": 1, "text": GOOD}]))
    make_flag()
    other = make_flag("M2", "Ben Cho")
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["left"]) == (1, 1)
    assert flag(other)["explained_evidence"] is None  # tried again next run


def test_explain_crashing_never_breaks_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    set_key(monkeypatch)

    def broken(username, progress=None):
        raise RuntimeError("bug")
    monkeypatch.setattr(explain, "explain_open_flags", broken)
    result = flags.run_all("owner")
    assert sum(result["counts"].values()) == 1 and result["ai"] is None
    assert audit("AI explanations failed") == ["RuntimeError"]


# ---------- the report pop-up and progress screen ----------

NOVEMBER = [CLUBREADY / "plan_prices.csv"] + sorted((CLUBREADY / "2026-11").glob("*.csv"))
NO_NUMBERS = "Their visits have dropped lately. A quick hello could catch a problem early."  # passes for everyone


def import_clubready(progress=None):
    with open(CLUBREADY / "plan_prices.csv", "rb") as file:
        prices.import_plan_price_file(file, "owner")
    files = []
    for path in sorted((CLUBREADY / "2026-11").glob("*.csv")):
        with open(path, "rb") as file:
            files.append(csv_reader.prepare_file(path.name, file))
    return csv_import.import_files(files, "owner", progress)


def report_page(path, key=None):
    """An owner page, with the fake key in its secrets if given."""
    app = AppTest.from_file(os.path.join(ROOT, path), default_timeout=120)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    if key:
        app.secrets.update(st.secrets, GEMINI_API_KEY=key)
    return app.run()


def run_report(app, use_ai=None):
    """Click Run report, set the AI toggle (None = leave it), then Run."""
    app.button(key="run_report").click().run()
    if use_ai is not None:
        app.toggle[0].set_value(use_ai)
    [b for b in app.button if b.label == "Run"][0].click().run()
    return app


def upload(app, paths):
    app.file_uploader[0].set_value([(path.name, path.read_bytes(), "text/csv") for path in paths]).run()
    [b for b in app.button if b.label == "Import files"][0].click().run()
    return app


def test_progress_is_called_for_each_step(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer(NO_NUMBERS))
    imported, report = [], []
    import_clubready(lambda step, text: imported.append((step, text)))
    flags.run_all("owner", True, lambda step, text: report.append((step, text)))
    assert sorted({step for step, _ in imported}) == [1, 2]
    assert sorted({step for step, _ in report}) == [1, 2, 3]
    texts = [text for _, text in report]
    assert "Building member profiles" in texts
    assert any(t.startswith("Writing AI explanations: request 1 with gemini-3.5-flash-lite") for t in texts)


def test_import_alone_creates_no_flags(empty_db):
    app = upload(report_page("pages/upload.py"), NOVEMBER)
    assert not app.exception and not app.error
    assert app.status[0].label.startswith("Done: 5 files imported, ")
    assert fetch_value("SELECT COUNT(*) FROM flags") == 0
    assert app.button(key="run_report").label == "Run report"


def test_run_report_with_ai_off(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = run_report(upload(report_page("pages/upload.py", key=FAKE_KEY), NOVEMBER), use_ai=False)
    assert not app.exception and not app.error
    assert calls == []
    assert [m.value for m in app.status[-1].markdown][-1] == "3. Using template sentences (AI off)"
    assert {m.label: m.value for m in app.metric}["AI Explanations"] == "0"
    assert audit("Report run (AI off) by owner") == [""]


def test_run_report_with_ai_on_and_again_from_at_risk(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = run_report(upload(report_page("pages/upload.py", key=FAKE_KEY), NOVEMBER))  # the toggle starts on
    assert not app.exception and not app.error
    flagged = fetch_value("SELECT COUNT(*) FROM flags WHERE outcome = 'Open' AND status != 'Dismissed'")
    assert sum(len(call["lines"]) for call in calls) == flagged  # High, Medium and Low
    assert int({m.label: m.value for m in app.metric}["AI Explanations"]) == flagged
    key_is_nowhere(app)

    # Again from At-Risk Members: nothing changed, so nothing is sent
    app = run_report(report_page("pages/at_risk.py", key=FAKE_KEY))
    assert not app.exception
    assert sum(len(call["lines"]) for call in calls) == flagged


def test_every_model_limited_shows_one_line(empty_db, monkeypatch):
    fake_gemini(monkeypatch, lambda model, ids: 429)
    app = run_report(upload(report_page("pages/upload.py", key=FAKE_KEY), NOVEMBER))
    assert not app.exception and not app.error
    assert "Every model is busy or out of quota (HTTP 429)" in app.info[0].value
    key_is_nowhere(app)


def test_no_key_toggle_is_off_and_disabled(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = upload(report_page("pages/upload.py"), NOVEMBER)
    app.button(key="run_report").click().run()
    assert (app.toggle[0].value, app.toggle[0].disabled) == (False, True)
    [b for b in app.button if b.label == "Run"][0].click().run()
    assert not app.exception and calls == []


def test_upload_page_error_screen(empty_db, monkeypatch):
    def broken(username, use_ai=True, progress=None):
        raise RuntimeError("disk full")
    monkeypatch.setattr(flags, "run_all", broken)
    app = run_report(upload(report_page("pages/upload.py"), NOVEMBER[1:2]))
    assert not app.exception
    assert (app.status[-1].label, app.status[-1].state) == ("The report stopped", "error")


def test_gym_setup_says_if_ai_is_on(empty_db):
    app = report_page("pages/gym_setup.py")
    assert "AI explanations: off (no key set)" in [c.value for c in app.caption]
    app = report_page("pages/gym_setup.py", key=FAKE_KEY)
    assert "AI explanations: on" in [c.value for c in app.caption]
    key_is_nowhere(app)


# ---------- "database is locked" ----------

def test_import_flag_and_explain_twice_without_a_lock(empty_db, monkeypatch):
    """While Gemini is "thinking", another connection must be able to write right away (timeout=0)."""
    set_key(monkeypatch)
    writes = []

    def slow_gemini(model, ids):
        other = sqlite3.connect(get_db_path(), timeout=0)
        other.execute("INSERT INTO audit_log (username, action) VALUES ('staff', 'clicked something')")
        other.commit()
        other.close()
        writes.append(1)
        return answer(NO_NUMBERS)(model, ids)
    fake_gemini(monkeypatch, slow_gemini)
    for _ in range(2):
        import_clubready()
        assert flags.run_all("owner")["ai"]["failed"] == 0
    assert writes and fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'clicked something'") == len(writes)
    assert fetch_value("PRAGMA journal_mode") == "wal"
