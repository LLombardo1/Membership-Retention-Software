"""Gemini explanations with a fake requests.post."""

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
NOVEMBER = [CLUBREADY / "plan_prices.csv"] + sorted((CLUBREADY / "2026-11").glob("*.csv"))
FAKE_KEY = "AIzaTESTKEY"
GOOD = "Visits dropped from about 3 to 0.7 a week over the last 3 weeks. They were a steady regular, so a " \
       "quick hello could help."
NO_NUMBERS = "Their visits have dropped lately. A quick hello could catch a problem early."
LINE = "id=1; rule=declining_regular; weekly_avg_before=3.0; weekly_avg_now=0.7; days_since_last_visit=9"
FACTS = {"rule": "declining_regular", "weekly_avg_before": 3.0, "weekly_avg_now": 0.7, "days_since_last_visit": 9}


def set_key(model=None):
    st.secrets["GEMINI_API_KEY"] = FAKE_KEY
    if model:
        st.secrets["LLM_MODEL"] = model


def fake_gemini(monkeypatch, reply):
    """reply(model, ids) returns the answer text, an HTTP error code, or a whole body (dict)."""
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        model = url.split("/models/")[1].split(":")[0]
        lines = [line for line in json["contents"][0]["parts"][0]["text"].splitlines() if line.startswith("id=")]
        calls.append({"model": model, "body": json, "headers": headers, "lines": lines})
        result = reply(model, [int(line.split(";")[0][3:]) for line in lines])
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
    return lambda model, ids: json.dumps([{"id": n, "text": text} for n in ids])


def make_flag(member_id="M1", name="Ana Ruiz", severity="High", recent=0.7):
    """Visits went from 3 a week to `recent`, last visit 9 days ago."""
    execute("INSERT INTO members (member_id, barcode, name, plan, monthly_price) VALUES (?, ?, ?, 'Basic', 29)",
            (member_id, f"BC-{member_id}", name))
    execute("INSERT INTO member_profiles (member_id, baseline_visits_per_week, recent_visits_per_week, "
            "days_since_last_visit, weekly_counts) VALUES (?, 3.0, ?, 9, '[]')", (member_id, recent))
    evidence = {"declining_regular": {"text": f"Went from about 3 to {recent} visits a week."}}
    execute("INSERT INTO flags (member_id, flag_type, severity, flag_evidence, reason, revenue_at_risk, status, "
            "assigned_to) VALUES (?, 'declining_regular', ?, ?, ?, 348, 'New', 'staff')",
            (member_id, severity, json.dumps(evidence), flags.template_reason(evidence)))
    return fetch_value("SELECT MAX(id) FROM flags")


def make_flags(n, **kwargs):
    return [make_flag(f"M{i:02}", f"Person Number{i}", **kwargs) for i in range(n)]


def flag(flag_id):
    return fetch_one("SELECT * FROM flags WHERE id = ?", (flag_id,))


def audit(action):
    return list(run_query("SELECT details FROM audit_log WHERE action = ? ORDER BY id", (action,))["details"])


def key_is_nowhere(app=None):
    assert FAKE_KEY not in run_query("SELECT * FROM audit_log").to_string()
    if app:
        shown = [e.value for kind in ["markdown", "caption", "info", "error", "title"] for e in getattr(app, kind)]
        assert shown and not any(FAKE_KEY in str(value) for value in shown)


def test_success_saves_and_logs_tokens(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    assert explain.explain_open_flags("owner")["written"] == 1
    assert (flag(flag_id)["explanation"], flag(flag_id)["explanation_source"]) == (GOOD, "ai")
    assert audit("AI request") == ["gemini-3.5-flash-lite, 1 members: 120 tokens in, 45 out"]
    assert calls[0]["headers"]["x-goog-api-key"] == FAKE_KEY and FAKE_KEY not in json.dumps(calls[0]["body"])
    assert calls[0]["body"]["generationConfig"] == {"maxOutputTokens": 2000, "temperature": 0.2,
                                                    "responseMimeType": "application/json"}
    assert calls[0]["lines"] == [LINE]
    assert len(explain.PROMPT.splitlines()) < 10


def test_staff_card_shows_ai_sentences(empty_db, monkeypatch):
    set_key()
    fake_gemini(monkeypatch, answer())
    make_flag()
    explain.explain_open_flags("owner")
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert GOOD in [m.value for m in app.markdown]
    assert "Next step: Call this week | Source: AI" in [c.value for c in app.caption]
    key_is_nowhere(app)


def test_gemma_has_no_thinking_config_and_batches_of_10(empty_db, monkeypatch):
    set_key("gemma-4-31b-it")
    calls = fake_gemini(monkeypatch, answer())
    make_flags(12)
    explain.explain_open_flags("owner")
    assert [len(call["lines"]) for call in calls] == [10, 2]
    assert calls[0]["body"]["generationConfig"] == {"maxOutputTokens": 2000, "temperature": 0.2}


def test_llm_model_is_tried_first(monkeypatch):
    set_key("gemini-3.1-flash-lite")
    assert explain.get_ai_settings()[1] == ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemma-4-31b-it"]


@pytest.mark.parametrize("reply", [
    lambda model, ids: "Here you go:\n```json\n" + answer()(model, ids) + "\n```",
    lambda model, ids: {"candidates": [{"content": {"parts": [{"text": "Hmm", "thought": True},
                                                               {"text": answer()(model, ids)}]}}]},
])
def test_wrapped_json_and_thoughts_are_read(empty_db, monkeypatch, reply):
    set_key()
    fake_gemini(monkeypatch, reply)
    flag_id = make_flag()
    explain.explain_open_flags("owner")
    assert flag(flag_id)["explanation"] == GOOD


def test_429_moves_to_the_next_model(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, lambda model, ids: 429 if model == "gemini-3.5-flash-lite" else answer()(model, ids))
    make_flags(30)
    counts = explain.explain_open_flags("owner")
    assert [(call["model"], len(call["lines"])) for call in calls] == [
        ("gemini-3.5-flash-lite", 25), ("gemini-3.1-flash-lite", 25), ("gemini-3.1-flash-lite", 5)]
    assert (counts["written"], counts["failed"]) == (30, 1)
    assert audit("AI request")[0] == "gemini-3.5-flash-lite, 25 members: HTTP 429"


def test_bad_json_moves_to_the_next_model(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, lambda model, ids: "[not json" if model == "gemini-3.5-flash-lite"
                        else answer()(model, ids))
    make_flag()
    assert explain.explain_open_flags("owner")["written"] == 1
    assert [call["model"] for call in calls] == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert audit("AI request")[0] == "gemini-3.5-flash-lite, 1 members: ValueError"


def test_every_model_limited_keeps_templates(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, lambda model, ids: 429)
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert [call["model"] for call in calls] == explain.MODELS
    assert (counts["left"], counts["error"]) == (1, "HTTP 429")
    assert flag(flag_id)["explained_evidence"] is None
    assert "Every model is busy or out of quota (HTTP 429)" in explain.summary(counts)
    key_is_nowhere()


def test_high_first_in_batches_five_seconds_apart(empty_db, monkeypatch, never_call_gemini):
    set_key()
    calls = fake_gemini(monkeypatch, answer())
    for severity in ["Low", "Medium", "High"]:
        for i in range(20):
            make_flag(f"{severity}{i:02}", f"Person Number{i}", severity=severity)
    explain.explain_open_flags("owner")
    assert [len(call["lines"]) for call in calls] == [25, 25, 10]
    assert never_call_gemini == [5, 5]
    assert {flag(i)["severity"] for i in range(41, 61)} == {"High"}  # in the first request


def test_same_numbers_are_not_sent_twice(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, answer())
    make_flag()
    explain.explain_open_flags("owner")
    explain.explain_open_flags("owner")
    assert len(calls) == 1
    execute("UPDATE member_profiles SET recent_visits_per_week = 0.3")
    explain.explain_open_flags("owner")
    assert len(calls) == 2


def test_daily_cap_stops_calls(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, answer())
    for _ in range(explain.MAX_REQUESTS_PER_DAY - 1):
        execute("INSERT INTO audit_log (username, action) VALUES ('owner', 'AI request')")
    make_flags(30)
    counts = explain.explain_open_flags("owner")
    assert len(calls) == 1
    assert "Daily limit of 50 requests reached; 5 use template sentences" in explain.summary(counts)


@pytest.mark.parametrize("secrets", [{}, {"GEMINI_API_KEY": ""}, {"GEMINI_API_KEY": "PASTE_KEY_HERE"}])
def test_no_request_without_a_key(empty_db, monkeypatch, secrets):
    st.secrets.update(secrets)
    calls = fake_gemini(monkeypatch, answer())
    make_flag()
    assert explain.explain_open_flags("owner")["enabled"] is False and calls == []


def test_nothing_personal_is_sent(empty_db, monkeypatch):
    set_key()
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag("SECRET-ID-77", "Zelda Quixote")
    execute("INSERT INTO flag_history (flag_id, username, note) VALUES (?, 'staff', encrypt('Her knee hurts'))",
            (flag_id,))
    explain.explain_open_flags("owner")
    sent = json.dumps(calls[0]["body"]).lower()
    for private in ["zelda", "quixote", "secret-id-77", "bc-secret", "348", "29", "assigned", "knee", "basic",
                    FAKE_KEY.lower()]:
        assert private not in sent, private


@pytest.mark.parametrize("text, failed", [
    ("Visits dropped from about 3 to 0.7 a week over the last 3 weeks.", "two sentences"),
    (GOOD + " Call them soon.", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week " + "and " * 30 + "more. Say hello.", "too long"),
    ("Visits dropped from 3 to 0.7 a week over 5 weeks. A quick hello could help.", "invented number"),
    ("Visits dropped from ten to 0.7 a week. A quick hello could help.", "invented number"),
    ("Visits dropped from 3 to 0.7 a week. Call them at 555-123-4567.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Email ana@example.com today.", "personal info"),
    ("Ana went from 3 to 0.7 visits a week. A quick hello could help.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Offer a free session to win them back.", "promise"),
    ("Visits dropped from 3 to 0.7 a week. Offering a discount could win them back.", "owner topic"),
])
def test_checker_rejects(text, failed):
    assert explain.check(text, FACTS, "Ana Ruiz") == failed


@pytest.mark.parametrize("text", [
    GOOD,
    "Visits dropped from about 3 to 1 a week over the last three weeks. A quick hello could catch a problem.",
    "They usually come 5-7 a.m. but stopped 9 days ago. A quick hello could help.",
])
def test_checker_accepts(text):
    assert explain.check(text, {**FACTS, "usual_time": "5-7 AM"}, "Ana Ruiz") is None


def test_rejected_answer_keeps_the_template(empty_db, monkeypatch):
    set_key()
    fake_gemini(monkeypatch, answer("Visits dropped from 3 to 0.7. Offer a free session."))
    flag_id = make_flag()
    assert explain.explain_open_flags("owner")["template"] == 1
    assert flag(flag_id)["explanation_source"] == "template"
    assert audit("AI explanation rejected") == [f"flag {flag_id}: promise"]


@pytest.mark.parametrize("rule", list(flags.RULES))
def test_templates_are_two_short_sentences(rule):
    sentences = explain.split_sentences(flags.template_reason({rule: {"text": "Something changed lately."}}))
    assert len(sentences) == 2 and all(len(s.split()) <= explain.MAX_WORDS for s in sentences)


def test_member_missing_from_answer_is_tried_again(empty_db, monkeypatch):
    set_key()
    fake_gemini(monkeypatch, lambda model, ids: json.dumps([{"id": 1, "text": GOOD}]))
    make_flag()
    other = make_flag("M2", "Ben Cho")
    assert explain.explain_open_flags("owner")["left"] == 1
    assert flag(other)["explained_evidence"] is None


def test_explain_crashing_never_breaks_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    set_key()
    monkeypatch.setattr(explain, "explain_open_flags", lambda *args: 1 / 0)
    assert sum(flags.run_all("owner")["counts"].values()) == 1
    assert audit("AI explanations failed") == ["ZeroDivisionError"]


def import_clubready(progress=None):
    prices.save_price_table(open(NOVEMBER[0], "rb"), "owner")
    files = [csv_reader.prepare_file(path.name, open(path, "rb")) for path in NOVEMBER[1:]]
    return csv_import.import_files(files, "owner", progress)


def upload_page(key=None):
    app = AppTest.from_file(os.path.join(ROOT, "pages/upload.py"), default_timeout=120)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    if key:
        app.secrets.update(st.secrets, GEMINI_API_KEY=key)
    app.run()
    app.file_uploader[0].set_value([(path.name, path.read_bytes(), "text/csv") for path in NOVEMBER]).run()
    [b for b in app.button if b.label == "Import files"][0].click().run()
    app.button(key="run_report").click().run()
    return app


def click_run(app):
    [b for b in app.button if b.label == "Run"][0].click().run()
    return app


def test_progress_has_each_step(empty_db, monkeypatch):
    set_key()
    fake_gemini(monkeypatch, answer(NO_NUMBERS))
    imported, report = [], []
    import_clubready(lambda step, text: imported.append(step))
    flags.run_all("owner", True, lambda step, text: report.append(step))
    assert (sorted(set(imported)), sorted(set(report))) == ([1, 2], [1, 2, 3])


def test_import_alone_creates_no_flags(empty_db):
    app = upload_page()
    assert len(app.session_state["import_result"]["summary"]) == 5
    assert fetch_value("SELECT COUNT(*) FROM flags") == 0


def test_no_key_means_the_toggle_is_off(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = upload_page()
    assert (app.toggle[0].value, app.toggle[0].disabled) == (False, True)
    assert not click_run(app).exception and calls == []


def test_report_with_ai_off(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = upload_page(FAKE_KEY)
    app.toggle[0].set_value(False)
    click_run(app)
    assert calls == [] and audit("Report run (AI off) by owner") == [""]
    assert [m.value for m in app.status[-1].markdown][-1] == "3. Using template sentences (AI off)"


def test_report_with_ai_on(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = click_run(upload_page(FAKE_KEY))
    flagged = fetch_value("SELECT COUNT(*) FROM flags WHERE outcome = 'Open'")
    assert sum(len(call["lines"]) for call in calls) == flagged
    assert int({m.label: m.value for m in app.metric}["AI Explanations"]) == flagged
    key_is_nowhere(app)


def test_report_error_screen(empty_db, monkeypatch):
    monkeypatch.setattr(flags, "run_all", lambda *args: 1 / 0)
    app = click_run(upload_page())
    assert (app.status[-1].label, app.status[-1].state) == ("The report stopped", "error")


def test_no_database_lock_while_gemini_answers(empty_db, monkeypatch):
    set_key()
    writes = []

    def slow_gemini(model, ids):
        other = sqlite3.connect(get_db_path(), timeout=0)  # fails at once if anything holds a lock
        other.execute("INSERT INTO audit_log (username, action) VALUES ('staff', 'clicked something')")
        other.commit()
        other.close()
        writes.append(1)
        return answer(NO_NUMBERS)(model, ids)
    fake_gemini(monkeypatch, slow_gemini)
    import_clubready()
    assert flags.run_all("owner")["ai"]["failed"] == 0
    assert writes and fetch_value("PRAGMA journal_mode") == "wal"
