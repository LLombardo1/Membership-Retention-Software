"""Gemini explanations (backend/explain.py) with a fake requests.post. The real API is never called."""

import json
import os
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

from backend import csv_import, csv_reader, explain, flags, patterns, prices
from backend.database import execute, fetch_one, fetch_value, get_connection, get_db_path, run_query

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLUBREADY = Path(ROOT) / "tests" / "test_files" / "01_clubready"
FAKE_KEY = "AIzaTESTKEY"
GOOD = "Visits dropped from about 3 to 0.7 a week over the last 3 weeks. They were a steady regular, so a " \
       "quick hello could help."


def set_key(monkeypatch, key=FAKE_KEY):
    monkeypatch.setattr(st, "secrets", {"GEMINI_API_KEY": key, "LLM_MODEL": "gemini-test"})


def fake_gemini(monkeypatch, reply):
    """
    Replace requests.post. reply(items) returns the text Gemini would send, an int (an HTTP error code like 429),
    or raises (like a timeout). Returns the list of calls.
    """
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        items = __import__("json").loads(json["contents"][0]["parts"][0]["text"])["items"]
        calls.append({"url": url, "body": json, "headers": headers, "timeout": timeout, "items": items})
        text = reply(items)
        if isinstance(text, int):
            return SimpleNamespace(status_code=text, json=lambda: {"error": {"message": f"bad key {FAKE_KEY}"}})
        return SimpleNamespace(status_code=200,
                               json=lambda: {"candidates": [{"content": {"parts": [{"text": text}]}}]})
    monkeypatch.setattr(explain.requests, "post", post)
    return calls


def answer(explanation=GOOD, step="Call this week"):
    """A reply that gives every item the same answer."""
    return lambda items: json.dumps({"items": [{"n": item["n"], "explanation": explanation, "suggested_step": step}
                                               for item in items]})


def make_flag(member_id="M1", name="Ana Ruiz", severity="High", status="New", assigned_to="staff", recent=0.7):
    execute("INSERT INTO members (member_id, barcode, name, plan, monthly_price) VALUES (?, ?, ?, 'Basic', 29)",
            (member_id, f"BC-{member_id}", name))
    evidence = {"declining_regular": {"text": f"Went from about 3 to {recent} visits a week.",
                                      "baseline": 3.0, "recent": recent}}
    execute("INSERT INTO flags (member_id, flag_type, severity, flag_evidence, reason, revenue_at_risk, status, "
            "assigned_to, explanation_source) VALUES (?, 'declining_regular', ?, ?, ?, 348, ?, ?, 'template')",
            (member_id, severity, json.dumps(evidence), flags.template_reason(evidence), status, assigned_to))
    return fetch_value("SELECT MAX(id) FROM flags")


def flag(flag_id):
    return fetch_one("SELECT * FROM flags WHERE id = ?", (flag_id,))


def audit(action):
    return list(run_query("SELECT details FROM audit_log WHERE action = ?", (action,))["details"])


def key_is_nowhere(app=None):
    """The fake key isn't in the activity log, or anywhere on the page."""
    log = run_query("SELECT * FROM audit_log").astype(str)
    assert not log.apply(lambda column: column.str.contains(FAKE_KEY)).any().any()
    if app:
        shown = [e.value for kind in ["markdown", "caption", "success", "info", "warning", "error", "text",
                                      "title", "subheader"] for e in getattr(app, kind)]
        assert shown and not any(FAKE_KEY in str(value) for value in shown)


# ---------- success ----------

def test_success_saves_two_sentences_and_the_card_uses_them(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["template"]) == (1, 0)

    saved = flag(flag_id)
    assert saved["explanation_source"] == "ai"
    assert saved["explanation"] == GOOD
    assert saved["suggested_step"] == "Call this week"
    assert saved["talking_points"] is None  # no talking points any more
    assert saved["explained_evidence"] == explain.evidence_hash(saved["flag_evidence"])
    assert saved["reason"].startswith("Went from about 3")  # the template is kept as the fallback
    assert audit("AI explanations: 1 written, 0 used template (0 rejected by checker, 0 policy overrides, "
                 "0 failed calls)") == [""]

    # The request: the REST endpoint, the key in a header (never in the body), JSON answers, 20 s timeout
    call = calls[0]
    assert call["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent"
    assert call["headers"]["x-goog-api-key"] == FAKE_KEY and call["timeout"] == 20
    assert call["body"]["generationConfig"] == {"temperature": 0.2, "responseMimeType": "application/json"}
    assert FAKE_KEY not in json.dumps(call["body"])
    assert "exactly 2 short sentences" in call["body"]["systemInstruction"]["parts"][0]["text"]

    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert not app.exception
    assert GOOD in [m.value for m in app.markdown]
    captions = [c.value for c in app.caption]
    assert "Source: AI" in captions and "Suggested next step: Call this week" in captions
    assert not app.expander  # no "Follow-up helper" any more
    key_is_nowhere(app)

    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.session_state["member_id"] = "M1"
    app.run()
    assert not app.exception
    assert [c.value for c in app.caption].count("Source: AI") == 1


def test_default_model_is_gemini_flash_latest(monkeypatch):
    monkeypatch.setattr(st, "secrets", {"GEMINI_API_KEY": FAKE_KEY})
    assert explain.get_ai_settings() == (FAKE_KEY, "gemini-flash-latest")


def test_template_card_has_two_sentences_too(empty_db):
    make_flag()
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    captions = [c.value for c in app.caption]
    assert "Source: Template" in captions and "Suggested next step: Call this week" in captions
    reason = ("Went from about 3 to 0.7 visits a week. They were a steady regular, so a quick hello could catch "
              "a problem early.")
    assert reason in [m.value for m in app.markdown]


@pytest.mark.parametrize("rule", list(flags.RULES))
def test_every_template_is_two_short_sentences(rule):
    reason = flags.template_reason({rule: {"text": "Something changed in the last 3 weeks."}})
    sentences = explain.split_sentences(reason)
    assert len(sentences) == 2 and all(len(s.split()) <= explain.MAX_WORDS for s in sentences)
    assert flags.template_step(rule) in explain.STEPS


# ---------- failures keep the templates ----------

@pytest.mark.parametrize("problem, logged", [
    (lambda items: 429, "HTTP 429"),  # over the free limit
    (lambda items: 500, "HTTP 500"),
    (lambda items: (_ for _ in ()).throw(requests.Timeout(f"timed out, key={FAKE_KEY}")), "Timeout"),
    (lambda items: (_ for _ in ()).throw(requests.ConnectionError(f"no internet {FAKE_KEY}")), "ConnectionError"),
    (lambda items: "Sure! Here are the explanations: ...", "JSONDecodeError"),
])
def test_errors_stop_the_run_keep_templates_and_retry_next_run(empty_db, monkeypatch, problem, logged):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, problem)
    ids = [make_flag(f"M{i}", f"Person Number{i}") for i in range(23)]  # 3 batches
    counts = explain.explain_open_flags("owner")
    assert len(calls) == 1  # stopped calling after the first failure
    assert (counts["failed"], counts["template"], counts["written"]) == (1, 23, 0)
    assert all(flag(i)["explanation_source"] == "template" and flag(i)["explained_evidence"] is None for i in ids)
    assert audit("AI call failed") == [logged]  # the status code or the type, never the message
    key_is_nowhere()

    # Next run: tried again, and this time it works
    calls = fake_gemini(monkeypatch, answer())
    counts = explain.explain_open_flags("owner")
    assert len(calls) == 3 and counts["written"] == 23


def test_api_failure_never_stops_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda items: 429)
    result = flags.run_all("owner")
    assert result["new"] == 1 and result["counts"]["Medium"] == 1
    assert (result["ai"]["failed"], result["ai"]["template"], result["ai"]["written"]) == (1, 1, 0)
    assert explain.summary(result["ai"]).endswith("(0 rejected by checker, 0 policy overrides, 1 failed calls)")


def test_explain_crashing_never_breaks_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)

    def broken(username, progress=None):
        raise RuntimeError("something odd")
    monkeypatch.setattr(explain, "explain_open_flags", broken)
    result = flags.run_all("owner")
    assert result["new"] == 1 and result["ai"] is None
    assert audit("AI explanations failed") == ["RuntimeError"]


def test_missing_item_uses_template(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda items: json.dumps({"items": [{"n": 1, "explanation": GOOD,
                                                                  "suggested_step": "Call this week"}]}))
    first, second = make_flag("M1"), make_flag("M2", "Ben Ode")
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["template"]) == (1, 1)
    assert (flag(first)["explanation_source"], flag(second)["explanation_source"]) == ("ai", "template")


# ---------- the checker ----------

@pytest.mark.parametrize("explanation, failed", [
    ("Visits dropped from about 3 to 0.7 a week over the last 3 weeks.", "two sentences"),
    (GOOD + " Call them soon.", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week. They were a regular", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week " + "and " * 20 + "more. Say hello.", "too long"),
    ("Visits dropped from 3 to 0.7 a week over 5 weeks. A quick hello could help.", "invented number"),
    ("Visits dropped from ten to 0.7 a week. A quick hello could help.", "invented number"),
    ("Visits dropped from 3 to 0.7 a week. Call them at 555-123-4567.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Email ana@example.com today.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Check the site at example.com soon.", "personal info"),
    ("Ana went from 3 to 0.7 visits a week. A quick hello could help.", "personal info"),
    ("Visits dropped from 3 to 0.7 a week. Offer a free session to win them back.", "promise"),
    ("Visits dropped from 3 to 0.7 a week. We guarantee they will love it.", "promise"),
])
def test_checker_rejects(empty_db, monkeypatch, explanation, failed):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer(explanation))
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["rejected"], counts["template"], counts["written"]) == (1, 1, 0)
    saved = flag(flag_id)
    assert (saved["explanation_source"], saved["explanation"]) == ("template", None)
    assert saved["explained_evidence"] == explain.evidence_hash(saved["flag_evidence"])  # not asked again
    assert audit("AI explanation rejected") == [f"flag {flag_id}: {failed}"]  # which check, never the text


@pytest.mark.parametrize("explanation", [
    GOOD,
    "Visits dropped from about 4 to 1 a week over the last three weeks. A quick hello could catch a problem.",
    "They used to come 5-7 AM but now visit about 1 time a week. Ask how their mornings are going.",
    "Down from 3.62 to 0.67 visits a week lately! A friendly check-in could help.",
])
def test_checker_accepts(explanation):
    facts = {"baseline_visits_per_week": 3.62, "recent_visits_per_week": 0.67, "recent_weeks": 3,
             "usual_time_window": "5-7 AM"}
    assert explain.check({"explanation": explanation}, facts, "Ana Ruiz") is None


def test_about_4_is_fine_for_3_62_but_5_is_not():
    facts = {"baseline_visits_per_week": 3.62, "recent_visits_per_week": 1.0}
    ok = "Visits fell from about 4 to 1 a week. A quick hello could help."
    assert explain.check({"explanation": ok}, facts, "") is None
    assert explain.check({"explanation": ok.replace("4", "5")}, facts, "") == "invented number"
    assert explain.check({"explanation": ok.replace("4", "two")}, facts, "") == "invented number"


# ---------- the policy rule ----------

def test_policy_moves_discounts_and_freezes_to_the_owner(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer(step="Offer a discount"))
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["policy"]) == (1, 1)
    assert flag(flag_id)["suggested_step"] == "Needs owner"
    assert audit("policy override") == [f"flag {flag_id}: next step set to Needs owner"]


def test_policy_also_reads_the_sentences():
    item = {"explanation": "Visits fell. A freeze might suit them.", "suggested_step": "Call this week"}
    assert explain.apply_policy(item) == ("Needs owner", True)


def test_unknown_step_becomes_call_this_week():
    assert explain.apply_policy({"suggested_step": "Send flowers"}) == ("Call this week", False)
    assert explain.apply_policy({"suggested_step": "say hello at their usual time"})[0] == "Say hello at their usual time"


def test_needs_owner_step_shows_the_note(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer(step="Needs owner"))
    make_flag()
    explain.explain_open_flags("owner")
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert ("Suggested next step: Needs owner (use Escalate: discounts and freezes are the owner's call)"
            in [c.value for c in app.caption])


# ---------- no key: no request ----------

@pytest.mark.parametrize("secrets", [{}, {"GEMINI_API_KEY": ""}, {"GEMINI_API_KEY": "PASTE_KEY_HERE"},
                                     {"GEMINI_API_KEY": "paste-your-key-here"}])
def test_no_request_without_a_key(empty_db, monkeypatch, secrets):
    monkeypatch.setattr(st, "secrets", secrets)
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    seen = []
    counts = explain.explain_open_flags("owner", lambda step, text: seen.append((step, text)))
    assert calls == [] and counts["enabled"] is False
    assert flag(flag_id)["explanation_source"] == "template"
    assert seen == [(5, "Using templates (no AI key)")]
    assert explain.summary(counts) == "AI explanations: using templates (no key set)."
    assert audit("AI explanations: using templates (no key set).") == [""]  # every run is logged


def test_secrets_that_cant_be_read_mean_no_key(monkeypatch):
    class Broken:
        def __getitem__(self, name):
            raise FileNotFoundError("no secrets.toml")

        def get(self, *args):
            raise FileNotFoundError("no secrets.toml")
    monkeypatch.setattr(st, "secrets", Broken())
    assert explain.get_ai_settings() == (None, None)


def test_no_switch_any_more(empty_db, monkeypatch):
    """AI is always on: there's no toggle, no setting, and only the key decides."""
    app = AppTest.from_file(os.path.join(ROOT, "pages/settings.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    assert not app.exception
    assert not app.toggle
    assert "AI explanations: using templates (no key set)" in [c.value for c in app.caption]
    assert fetch_value("SELECT COUNT(*) FROM app_settings WHERE key = 'ai_explanations'") == 0

    app = AppTest.from_file(os.path.join(ROOT, "pages/settings.py"), default_timeout=30)
    app.secrets["GEMINI_API_KEY"] = FAKE_KEY
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    assert "AI explanations: on" in [c.value for c in app.caption]
    key_is_nowhere(app)


def test_old_switch_setting_is_removed(empty_db):
    from backend import database
    execute("INSERT INTO app_settings (key, value) VALUES ('ai_explanations', 'off')")
    database.create_tables()
    assert fetch_value("SELECT COUNT(*) FROM app_settings WHERE key = 'ai_explanations'") == 0


# ---------- caching and batching ----------

def test_no_recall_unless_the_evidence_changed(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    explain.explain_open_flags("owner")
    explain.explain_open_flags("owner")
    assert len(calls) == 1
    evidence = json.loads(flag(flag_id)["flag_evidence"])
    evidence["declining_regular"]["recent"] = 0.3
    execute("UPDATE flags SET flag_evidence = ? WHERE id = ?", (json.dumps(evidence), flag_id))
    explain.explain_open_flags("owner")
    assert len(calls) == 2


def test_only_open_high_and_medium_in_batches_of_10(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    for i in range(23):
        make_flag(f"M{i}", f"Person Number{i}", severity="High" if i % 2 else "Medium")
    low = make_flag("L1", "Low Person", severity="Low")
    dismissed = make_flag("D1", "Gone Person", status="Dismissed")
    seen = []
    explain.explain_open_flags("owner", lambda step, text: seen.append(text))
    assert [len(call["items"]) for call in calls] == [10, 10, 3]
    assert [item["n"] for item in calls[0]["items"]] == list(range(1, 11))  # local numbers, never flag IDs
    assert flag(low)["explanation_source"] == flag(dismissed)["explanation_source"] == "template"
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 23
    assert "Writing AI explanations (batch 3 of 3)" in seen


# ---------- privacy ----------

def test_facts_never_contain_personal_details(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("SECRET-ID-77", price=59)
    execute("UPDATE members SET name = 'Zelda Quixote', barcode = 'BAR-555' WHERE member_id = 'SECRET-ID-77'")
    add_weeks("SECRET-ID-77", DECLINING)
    flags.run_all("owner")
    execute("UPDATE flags SET assigned_to = 'staff'")
    conn = get_connection()
    row = conn.execute("SELECT * FROM flags").fetchone()
    profile = patterns.get_profile(conn, "SECRET-ID-77")
    conn.close()

    facts = explain.facts_for(row, profile)
    text = json.dumps(facts).lower()
    for private in ["zelda", "quixote", "secret-id-77", "bar-555", "staff", "@", "phone", "email", "price",
                    "revenue", "708", "59", "plan", "member_id", "note"]:
        assert private not in text, private
    assert '"text"' not in text
    assert facts["baseline_visits_per_week"] == 3.0 and facts["signals"] == ["declining regular"]

    # And the whole request sent to Gemini has none of it either
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    explain.explain_open_flags("owner")
    sent = json.dumps(calls[0]["body"]).lower()
    for private in ["zelda", "quixote", "secret-id-77", "bar-555", "revenue", "member_id", FAKE_KEY.lower()]:
        assert private not in sent, private


def test_key_never_appears_in_the_log_or_on_screen(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    fake_gemini(monkeypatch, lambda items: 400)  # the fake error body repeats the key

    app = AppTest.from_file(os.path.join(ROOT, "pages/settings.py"), default_timeout=30)
    app.secrets["GEMINI_API_KEY"] = FAKE_KEY
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    [b for b in app.button if b.label == "Re-run flagging"][0].click().run()
    assert not app.exception
    assert any("1 failed calls" in caption.value for caption in app.caption)
    assert audit("AI call failed") == ["HTTP 400"]
    key_is_nowhere(app)


# ---------- the Upload page's progress screen ----------

def import_clubready(progress=None):
    with open(CLUBREADY / "plan_prices.csv", "rb") as file:
        prices.import_plan_price_file(file, "owner")
    files = []
    for path in sorted((CLUBREADY / "2026-11").glob("*.csv")):
        with open(path, "rb") as file:
            files.append(csv_reader.prepare_file(path.name, file))
    return csv_import.import_files(files, "owner", progress)


def test_progress_is_called_for_each_step(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer())
    seen = []

    def progress(step, text):
        seen.append((step, text))
    result = import_clubready(progress)
    flags.run_all("owner", progress)

    assert sorted({step for step, _ in seen}) == [1, 2, 3, 4, 5]
    assert [step for step, _ in seen] == sorted(step for step, _ in seen)  # in order
    texts = [text for _, text in seen]
    assert "Reading files (file 4 of 4)" in texts
    assert any(t.startswith("Importing rows (") and "check-ins" in t for t in texts)
    assert "Building member profiles" in texts
    assert any(t.startswith("Finding at-risk members (") and " high, " in t for t in texts)
    assert any(t.startswith("Writing AI explanations (batch 1 of") for t in texts)
    assert result["added"]["checkins"] > 0


@pytest.mark.parametrize("with_key", [False, True])
def test_upload_page_shows_the_progress_screen(empty_db, monkeypatch, with_key):
    """The Upload page end to end: drop the ClubReady files, click Import, watch the 5 steps, then Done."""
    if with_key:  # no numbers, so it passes the checker for every member
        fake_gemini(monkeypatch, answer("Their visits have dropped lately. A quick hello could catch a problem early."))
    app = AppTest.from_file(os.path.join(ROOT, "pages/upload.py"), default_timeout=120)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    if with_key:
        app.secrets["GEMINI_API_KEY"] = FAKE_KEY
    app.run()
    assert not app.status  # nothing until Import is clicked
    paths = [CLUBREADY / "plan_prices.csv"] + sorted((CLUBREADY / "2026-11").glob("*.csv"))
    app.file_uploader[0].set_value([(path.name, path.read_bytes(), "text/csv") for path in paths]).run()
    [b for b in app.button if b.label.startswith("Import ")][0].click().run()
    assert not app.exception and not app.error

    box = app.status[0]
    assert (box.label, box.state) == ("Done", "complete")
    lines = [m.value for m in box.markdown]
    assert [line.split(".")[0] for line in lines] == ["1", "2", "3", "4", "5"]
    assert lines[0] == "1. Reading files (file 5 of 5)"
    assert lines[3].startswith("4. Finding at-risk members (") and " flagged: " in lines[3]
    if with_key:
        assert lines[4].startswith("5. Writing AI explanations (batch ") and lines[4].endswith(")")
    else:
        assert lines[4] == "5. Using templates (no AI key)"
    assert app.progress[0].value == 100

    cards = {m.label: m.value for m in app.metric}
    assert list(cards) == ["Files", "Rows Loaded", "Rows Skipped", "Members Flagged", "AI Explanations"]
    assert int(cards["Members Flagged"]) > 0
    assert (int(cards["AI Explanations"]) > 0) == with_key
    if with_key:
        key_is_nowhere(app)


def test_upload_page_error_screen(empty_db, monkeypatch):
    """If checking members breaks, the box turns red and says the rows that were imported are kept."""
    def broken(username, progress=None):
        raise RuntimeError("disk full")
    monkeypatch.setattr(flags, "run_all", broken)
    app = AppTest.from_file(os.path.join(ROOT, "pages/upload.py"), default_timeout=60)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    path = sorted((CLUBREADY / "2026-11").glob("*.csv"))[0]
    app.file_uploader[0].set_value([(path.name, path.read_bytes(), "text/csv")]).run()
    [b for b in app.button if b.label.startswith("Import ")][0].click().run()
    assert not app.exception
    assert (app.status[0].label, app.status[0].state) == ("Checking members stopped", "error")
    assert "are saved), but checking members stopped: disk full" in app.error[0].value


# ---------- "database is locked" ----------

def test_import_flag_and_explain_twice_without_a_lock(empty_db, monkeypatch):
    """The whole upload flow twice in a row. While Gemini is "thinking", another connection must be able to
    write right away (timeout=0), which fails with "database is locked" if anything holds a write open."""
    set_key(monkeypatch)
    writes = []

    def slow_gemini(items):
        other = sqlite3.connect(get_db_path(), timeout=0)
        other.execute("INSERT INTO audit_log (username, action) VALUES ('staff', 'clicked something')")
        other.commit()
        other.close()
        writes.append(1)
        return answer()(items)
    fake_gemini(monkeypatch, slow_gemini)

    for _ in range(2):
        import_clubready()
        result = flags.run_all("owner")
        assert result["ai"]["failed"] == 0
    assert writes  # Gemini was asked, and the other write went through each time
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'clicked something'") == len(writes)
    assert fetch_value("PRAGMA journal_mode") == "wal"
