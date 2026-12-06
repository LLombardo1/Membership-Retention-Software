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
    st.secrets.update({"GEMINI_API_KEY": key, "LLM_MODEL": "gemini-test"})


def fake_gemini(monkeypatch, reply):
    """
    Replace requests.post. reply(items) returns the text Gemini would send, an int (an HTTP error code like 429),
    a dict (the whole answer body, for odd shapes), a tuple (status, error body, headers), or raises (like a
    timeout). Returns the list of calls.
    """
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        items = __import__("json").loads(json["contents"][0]["parts"][0]["text"])["items"]
        calls.append({"url": url, "body": json, "headers": headers, "timeout": timeout, "items": items})
        text = reply(items)
        if isinstance(text, int):
            return SimpleNamespace(status_code=text, json=lambda: {"error": {"message": f"bad key {FAKE_KEY}"}})
        if isinstance(text, dict):
            return SimpleNamespace(status_code=200, json=lambda: text)
        if isinstance(text, tuple):
            status, body, headers = text
            return SimpleNamespace(status_code=status, json=lambda: body, headers=headers)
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
    assert saved["explained_evidence"] == explain.evidence_hash(saved["flag_evidence"])
    assert saved["reason"].startswith("Went from about 3")  # the template is kept as the fallback
    assert audit("AI explanations: 1 written, 0 used template (0 rejected by checker, 0 policy overrides).") \
        == [""]

    # The request: the REST endpoint, the key in a header (never in the body), JSON answers, 180 s timeout
    call = calls[0]
    assert call["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent"
    assert call["headers"]["x-goog-api-key"] == FAKE_KEY and call["timeout"] == 180
    assert call["body"]["generationConfig"] == {"temperature": 0.2, "responseMimeType": "application/json"}
    assert FAKE_KEY not in json.dumps(call["body"])
    assert "exactly 2 sentences" in call["body"]["systemInstruction"]["parts"][0]["text"]

    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert not app.exception
    assert GOOD in [m.value for m in app.markdown]
    captions = [c.value for c in app.caption]
    assert "Next step: Call this week | Source: AI" in captions
    assert not app.expander  # no "Follow-up helper" any more
    key_is_nowhere(app)

    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.session_state["member_id"] = "M1"
    app.run()
    assert not app.exception
    assert [c.value for c in app.caption].count("Next step: Call this week | Source: AI") == 1


def test_default_model_is_gemini_flash_latest(monkeypatch):
    st.secrets.update({"GEMINI_API_KEY": FAKE_KEY})
    assert explain.get_ai_settings() == (FAKE_KEY, "gemini-flash-latest")


def test_template_card_has_two_sentences_too(empty_db):
    make_flag()
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    captions = [c.value for c in app.caption]
    assert "Next step: Call this week | Source: Template" in captions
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

@pytest.mark.parametrize("problem, logged, tries, waits", [
    (lambda items: 429, "HTTP 429", 1, []),  # over the limit with no "retry in": stop
    (lambda items: 500, "HTTP 500", 2, [5]),  # busy: retried once after 5 seconds
    (lambda items: (_ for _ in ()).throw(requests.Timeout(f"timed out, key={FAKE_KEY}")), "Timeout", 2, [5]),
    (lambda items: (_ for _ in ()).throw(requests.ConnectionError(f"no internet {FAKE_KEY}")), "ConnectionError",
     1, []),
    (lambda items: "Sure! Here are the explanations: ...", "JSONDecodeError", 1, []),
])
def test_errors_stop_the_run_keep_templates_and_retry_next_run(empty_db, monkeypatch, never_call_gemini, problem,
                                                               logged, tries, waits):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, problem)
    ids = [make_flag(f"M{i}", f"Person Number{i}") for i in range(23)]  # 2 requests (20 + 3)
    counts = explain.explain_open_flags("owner")
    assert len(calls) == tries  # stopped calling after the first failure (and its one retry, if any)
    assert never_call_gemini == waits
    assert (counts["failed"], counts["left"], counts["written"], counts["stopped"]) == (1, 23, 0, True)
    assert all(flag(i)["explanation_source"] == "template" and flag(i)["explained_evidence"] is None for i in ids)
    assert audit("AI call failed") == [logged]  # the status code or the type, never the message
    key_is_nowhere()

    # Next run: tried again, and this time it works
    calls = fake_gemini(monkeypatch, answer())
    counts = explain.explain_open_flags("owner")
    assert len(calls) == 2 and counts["written"] == 23


def test_api_failure_never_stops_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda items: 429)
    result = flags.run_all("owner")
    assert result["new"] == 1 and result["counts"]["Medium"] == 1
    assert (result["ai"]["failed"], result["ai"]["left"], result["ai"]["written"]) == (1, 1, 0)
    assert explain.summary(result["ai"]) == ("AI limit reached: 0 written, 1 will be written next run. "
                                             "Over the free per-minute limit (HTTP 429).")


@pytest.mark.parametrize("problem, reason", [
    ("HTTP 503", "Gemini was busy"), ("ReadTimeout", "Gemini took too long to answer"),
    ("HTTP 400", "Gemini refused the key or the model name"), ("ConnectionError", "The call to Gemini failed"),
    ("HTTP 429 (daily quota)", "The daily AI quota is used up"),
])
def test_summary_says_why_it_failed(problem, reason):
    counts = {"enabled": True, "written": 3, "template": 0, "left": 5, "rejected": 0, "policy": 0, "failed": 1,
              "stopped": True, "error": problem}
    assert explain.summary(counts).startswith("AI limit reached: 3 written, 5 will be written next run.")
    assert reason in explain.summary(counts) and f"({problem})" in explain.summary(counts)


def test_explain_crashing_never_breaks_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)

    set_key(monkeypatch)  # with no key explain isn't called at all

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
    assert (counts["written"], counts["left"]) == (1, 1)  # the missing one is tried again next run
    assert (flag(first)["explanation_source"], flag(second)["explanation_source"]) == ("ai", "template")


# ---------- the checker ----------

@pytest.mark.parametrize("explanation, failed", [
    ("Visits dropped from about 3 to 0.7 a week over the last 3 weeks.", "two sentences"),
    (GOOD + " Call them soon.", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week. They were a regular", "two sentences"),
    ("Visits dropped from about 3 to 0.7 a week " + "and " * 30 + "more. Say hello.", "too long"),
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


def test_sentences_about_discounts_are_rejected():
    """Staff never see the AI suggest a discount or freeze: the template is used instead."""
    facts = {"baseline_visits_per_week": 3.62, "recent_visits_per_week": 0}
    item = {"explanation": "Visits fell from about 4 to 0 a week. Offering a discount could win them back."}
    assert explain.check(item, facts, "") == "owner topic"
    assert explain.check({"explanation": "Visits fell from about 4 to 0 a week. A freeze might suit them."},
                         facts, "") == "owner topic"
    # apply_policy only looks at the step now
    assert explain.apply_policy({"explanation": "A freeze might suit them.", "suggested_step": "Call this week"}) \
        == ("Call this week", False)


def test_new_member_two_weeks_is_accepted():
    row = {"severity": "Medium", "flag_evidence": json.dumps(
        {"new_no_routine": {"text": "x", "tenure_days": 30, "visits_first_14_days": 1}})}
    facts = explain.facts_for(row, None)
    item = {"explanation": "They only came 1 time in their first two weeks. New members who don't build a habit "
                           "early often stop coming."}
    assert explain.check(item, facts, "Ana Ruiz") is None


def test_am_and_pm_are_not_sentence_ends():
    facts = {"usual_time_window": "5-7 AM", "days_since_last_visit": 22}
    text = "They usually come 5-7 a.m. but stopped 22 days ago. A quick hello could help."
    assert explain.check({"explanation": text}, facts, "") is None
    assert explain.split_sentences(text) == ["They usually come 5-7 AM but stopped 22 days ago.",
                                             "A quick hello could help."]
    assert explain.plain_times("from 5 P.M. on") == "from 5 PM on"
    # a.m. that also ends the sentence keeps one dot
    assert explain.plain_times("They came at 7 a.m. Say hi.") == "They came at 7 AM. Say hi."
    assert explain.plain_times("Say hi. They came at 7 a.m.") == "Say hi. They came at 7 AM."


def test_rounded_to_whole_numbers_is_accepted():
    facts = {"baseline_visits_per_week": 3.62, "recent_visits_per_week": 0}
    item = {"explanation": "Visits dropped from about 4 to 0 a week. They were a steady regular, so a quick hello "
                           "could help."}
    assert explain.check(item, facts, "") is None


def test_am_pm_answer_is_saved_with_am_and_pm(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer("They went from about 3 to 0.7 visits, usually 5-7 a.m. A quick hello could help."))
    flag_id = make_flag()
    execute("UPDATE flags SET flag_evidence = ? WHERE id = ?", (json.dumps({"routine_break": {
        "text": "x", "usual_time": "5-7 AM", "baseline": 3.0, "recent": 0.7}}), flag_id))
    explain.explain_open_flags("owner")
    assert flag(flag_id)["explanation"] == "They went from about 3 to 0.7 visits, usually 5-7 AM. A quick hello could help."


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
    assert "Next step: Needs owner (Escalate it) | Source: AI" in [c.value for c in app.caption]


# ---------- no key: no request ----------

@pytest.mark.parametrize("secrets", [{}, {"GEMINI_API_KEY": ""}, {"GEMINI_API_KEY": "PASTE_KEY_HERE"},
                                     {"GEMINI_API_KEY": "paste-your-key-here"}])
def test_no_request_without_a_key(empty_db, monkeypatch, secrets):
    st.secrets.update(secrets)
    calls = fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    seen = []
    counts = explain.explain_open_flags("owner", lambda step, text: seen.append((step, text)))
    assert calls == [] and counts["enabled"] is False
    assert flag(flag_id)["explanation_source"] == "template"
    assert seen == [(3, "Using templates (no AI key)")]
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
    app = AppTest.from_file(os.path.join(ROOT, "pages/gym_setup.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    assert not app.exception
    assert not app.toggle
    assert "AI explanations: off (no key set)" in [c.value for c in app.caption]

    app = AppTest.from_file(os.path.join(ROOT, "pages/gym_setup.py"), default_timeout=30)
    app.secrets.update(st.secrets, GEMINI_API_KEY=FAKE_KEY)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    assert any(c.value.startswith("AI explanations: on") for c in app.caption)
    key_is_nowhere(app)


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


def test_only_open_high_and_medium_in_batches_of_20(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    for i in range(23):
        make_flag(f"M{i}", f"Person Number{i}", severity="High" if i % 2 else "Medium")
    low = make_flag("L1", "Low Person", severity="Low")
    dismissed = make_flag("D1", "Gone Person", status="Dismissed")
    seen = []
    explain.explain_open_flags("owner", lambda step, text: seen.append(text))
    assert [len(call["items"]) for call in calls] == [20, 3]
    assert [item["n"] for item in calls[0]["items"]] == list(range(1, 21))  # local numbers, never flag IDs
    assert flag(low)["explanation_source"] == flag(dismissed)["explanation_source"] == "template"
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 23
    assert ("Writing AI explanations: request 2 of 2 (waiting a few seconds between requests to respect the free "
            "limit)") in seen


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

    app = report_page("pages/at_risk.py", key=FAKE_KEY)
    run_report(app, use_ai=True)
    assert not app.exception
    assert any(caption.value.startswith("AI limit reached: 0 written, 1 will be written next run.")
               for caption in app.caption)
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


NOVEMBER = [CLUBREADY / "plan_prices.csv"] + sorted((CLUBREADY / "2026-11").glob("*.csv"))
NO_NUMBERS = "Their visits have dropped lately. A quick hello could catch a problem early."  # passes for everyone


def import_all_months():
    """Every month of the ClubReady files, saved straight to the database (no page)."""
    with open(CLUBREADY / "plan_prices.csv", "rb") as file:
        prices.import_plan_price_file(file, "owner")
    for month in sorted(d for d in CLUBREADY.iterdir() if d.is_dir()):
        files = []
        for path in sorted(month.glob("*.csv")):
            with open(path, "rb") as file:
                files.append(csv_reader.prepare_file(path.name, file))
        csv_import.import_files(files, "owner")


def open_counts():
    return {level: fetch_value("SELECT COUNT(*) FROM flags WHERE outcome = 'Open' AND severity = ?", (level,))
            for level in ["High", "Medium", "Low"]}


def test_progress_is_called_for_each_step(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, answer())
    imported, report = [], []
    result = import_clubready(lambda step, text: imported.append((step, text)))
    flags.run_all("owner", True, lambda step, text: report.append((step, text)))

    assert sorted({step for step, _ in imported}) == [1, 2]  # import: reading, importing
    assert sorted({step for step, _ in report}) == [1, 2, 3]  # report: profiles, at-risk, AI
    assert [step for step, _ in report] == sorted(step for step, _ in report)  # in order
    texts = [text for _, text in imported + report]
    assert "Reading files (file 4 of 4)" in texts
    assert any(t.startswith("Importing rows (") and "check-ins" in t for t in texts)
    assert "Building member profiles" in texts
    assert any(t.startswith("Finding at-risk members (") and " high, " in t for t in texts)
    assert any(t.startswith("Writing AI explanations: request 1 of") for t in texts)
    assert result["added"]["checkins"] > 0


def test_import_alone_creates_no_flags(empty_db):
    """Import files only saves rows. Finding at-risk members is the Run report button."""
    app = upload(report_page("pages/upload.py"), NOVEMBER)
    assert not app.exception and not app.error
    box = app.status[0]
    assert box.state == "complete"
    assert box.label.startswith("Done: 5 files imported, ") and box.label.endswith(" rows loaded")
    assert [m.value for m in box.markdown][0] == "1. Reading files (file 5 of 5)"
    assert fetch_value("SELECT COUNT(*) FROM flags") == 0
    assert fetch_value("SELECT COUNT(*) FROM member_profiles") == 0
    assert [m.label for m in app.metric] == ["Files", "Rows Loaded", "Already Imported", "Rows Skipped", "Plan Prices"]
    assert "Next, run the report to find at-risk members." in [m.value for m in app.markdown]
    assert app.button(key="run_report").label == "Run report"


def test_run_report_with_ai_off(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = run_report(upload(report_page("pages/upload.py", key=FAKE_KEY), NOVEMBER), use_ai=False)
    assert not app.exception and not app.error
    assert calls == []  # Gemini never called
    assert fetch_value("SELECT COUNT(*) FROM flags") > 0
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 0
    lines = [m.value for m in app.status[-1].markdown]
    assert lines == [lines[0], lines[1], "3. Using template sentences (AI off)"]
    cards = {m.label: m.value for m in app.metric}
    assert list(cards) == ["Flagged", "High", "Medium", "Low", "AI Explanations"]
    assert cards["AI Explanations"] == "0"
    assert audit("Report run (AI off) by owner") == [""]
    key_is_nowhere(app)


def test_run_report_with_ai_on_only_sends_high_and_medium(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = upload(report_page("pages/upload.py", key=FAKE_KEY), NOVEMBER)
    assert app.button(key="run_report")  # nothing run yet
    app = run_report(app)  # the toggle starts on when there's a key
    assert not app.exception and not app.error
    counts = open_counts()
    assert counts["High"] + counts["Medium"] > 0 and counts["Low"] > 0
    assert sum(len(call["items"]) for call in calls) == counts["High"] + counts["Medium"]
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE severity = 'Low' AND explanation_source = 'ai'") == 0
    cards = {m.label: m.value for m in app.metric}
    assert int(cards["AI Explanations"]) == counts["High"] + counts["Medium"]
    assert [m.value for m in app.status[-1].markdown][-1].startswith("3. Writing AI explanations: request ")
    assert audit("Report run (AI on) by owner") == [""]
    key_is_nowhere(app)

    # Re-run from At-Risk Members: the same numbers are already explained, so Gemini isn't asked again
    app = run_report(report_page("pages/at_risk.py", key=FAKE_KEY))
    assert not app.exception
    assert sum(len(call["items"]) for call in calls) == counts["High"] + counts["Medium"]
    assert {m.label: m.value for m in app.metric}["AI Explanations"] == "0"


def test_daily_limit_mid_run_finishes_with_templates(empty_db, monkeypatch):
    replies = []

    def first_batch_then_limit(items):
        replies.append(1)
        return answer(NO_NUMBERS)(items) if len(replies) == 1 else 429
    calls = fake_gemini(monkeypatch, first_batch_then_limit)
    import_all_months()  # enough High/Medium flags for several batches
    app = run_report(report_page("pages/at_risk.py", key=FAKE_KEY))
    assert not app.exception and not app.error
    assert len(calls) == 2  # stopped calling after the 429
    counts = open_counts()
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 20
    assert {m.label: m.value for m in app.metric}["AI Explanations"] == "20"
    assert counts["High"] + counts["Medium"] > 20  # the rest are left for the next run
    assert [i.value for i in app.info] == [
        "Daily AI limit reached, so template sentences were used for the rest. They'll be AI-written next time "
        "you run the report."]
    assert audit("AI call failed") == ["HTTP 429"]
    key_is_nowhere(app)


def test_no_key_toggle_is_off_and_disabled(empty_db, monkeypatch):
    calls = fake_gemini(monkeypatch, answer(NO_NUMBERS))
    app = upload(report_page("pages/upload.py"), NOVEMBER)
    app.button(key="run_report").click().run()
    toggle = app.toggle[0]
    assert (toggle.label, toggle.value, toggle.disabled) == ("Write explanations with AI", False, True)
    assert "No AI key set, so template sentences are used." in [c.value for c in app.caption]
    [b for b in app.button if b.label == "Run"][0].click().run()
    assert not app.exception and calls == []
    assert [m.value for m in app.status[-1].markdown][-1] == "3. Using template sentences (AI off)"
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 0


def test_with_a_key_the_toggle_starts_on(empty_db):
    app = report_page("pages/at_risk.py", key=FAKE_KEY)
    app.button(key="run_report").click().run()
    toggle = app.toggle[0]
    assert (toggle.value, toggle.disabled) == (True, False)
    assert "Only numbers are sent to the AI, never names." in [c.value for c in app.caption]
    assert not app.status  # nothing runs until Run is clicked


def test_run_all_with_ai_off_never_calls_gemini(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    import_clubready()
    seen = []
    result = flags.run_all("owner", False, lambda step, text: seen.append(text))
    assert calls == [] and result["ai"] is None and sum(result["counts"].values()) > 0
    assert seen[-1] == "Using template sentences (AI off)"


def test_upload_page_error_screen(empty_db, monkeypatch):
    """If the report breaks, its box turns red and says the imported data is safe."""
    def broken(username, use_ai=True, progress=None):
        raise RuntimeError("disk full")
    monkeypatch.setattr(flags, "run_all", broken)
    app = run_report(upload(report_page("pages/upload.py"), NOVEMBER[1:2]))
    assert not app.exception
    assert (app.status[-1].label, app.status[-1].state) == ("The report stopped", "error")
    assert "The report stopped: disk full" in app.error[0].value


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


# ---------- odd answer shapes ----------

def test_thought_part_first_is_skipped(empty_db, monkeypatch):
    set_key(monkeypatch)
    text = answer()([{"n": 1}])
    fake_gemini(monkeypatch, lambda items: {"candidates": [{"content": {"parts": [
        {"text": "Let me think about the numbers first...", "thought": True}, {"text": text}]}}]})
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert counts["written"] == 1 and flag(flag_id)["explanation"] == GOOD


def test_empty_or_blocked_answer_uses_the_template(empty_db, monkeypatch):
    set_key(monkeypatch)
    fake_gemini(monkeypatch, lambda items: {"candidates": []})
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["failed"], counts["left"], counts["written"]) == (1, 1, 0)
    assert flag(flag_id)["explanation_source"] == "template"
    assert flag(flag_id)["explained_evidence"] is None  # tried again next run
    assert audit("AI call failed") == ["empty answer"]
    assert "empty or blocked answer" in explain.summary(counts)


# ---------- pacing: fewer requests, one at a time, never all at once ----------

def paced_gemini(monkeypatch, reply):
    """fake_gemini, plus one list of everything in order: ("request", members) and ("sleep", seconds)."""
    events = []
    calls = fake_gemini(monkeypatch, lambda items: events.append(("request", len(items))) or reply(items))
    monkeypatch.setattr(explain, "time", SimpleNamespace(sleep=lambda seconds: events.append(("sleep", seconds))))
    return calls, events


def test_45_members_are_3_requests_one_at_a_time(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls, events = paced_gemini(monkeypatch, answer())
    for i in range(45):
        make_flag(f"M{i}", f"Person Number{i}", severity="High" if i % 2 else "Medium")
    counts = explain.explain_open_flags("owner")
    assert events == [("request", 20), ("sleep", 6), ("request", 20), ("sleep", 6), ("request", 5)]
    assert (counts["written"], counts["left"], counts["stopped"]) == (45, 0, False)


def test_150_members_only_5_requests_the_rest_next_run(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls, events = paced_gemini(monkeypatch, answer())
    ids = [make_flag(f"M{i}", f"Person Number{i}") for i in range(150)]
    counts = explain.explain_open_flags("owner")
    assert len(calls) == explain.MAX_REQUESTS_PER_RUN == 5
    assert (counts["written"], counts["left"], counts["stopped"]) == (100, 50, True)
    assert sum(flag(i)["explanation_source"] == "template" for i in ids) == 50
    assert explain.summary(counts) == "AI limit reached: 100 written, 50 will be written next run."

    counts = explain.explain_open_flags("owner")  # next run: only the 50 that are left
    assert [len(call["items"]) for call in calls[5:]] == [20, 20, 10]
    assert (counts["written"], counts["left"]) == (50, 0)
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 150


def test_429_with_retry_after_waits_and_retries_once(empty_db, monkeypatch):
    set_key(monkeypatch)
    tries = []

    def limit_then_ok(items):
        tries.append(1)
        if len(tries) == 1:
            return 429, {"error": {"message": "Resource has been exhausted (e.g. check quota)."}}, {"Retry-After": "10"}
        return answer()(items)
    calls, events = paced_gemini(monkeypatch, limit_then_ok)
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert events == [("request", 1), ("sleep", 10.0), ("request", 1)]
    assert counts["written"] == 1 and counts["failed"] == 0 and flag(flag_id)["explanation_source"] == "ai"


@pytest.mark.parametrize("error, wait", [
    ({"message": "Quota exceeded for metric generate_content_free_tier_requests. Please retry in 12.5s."}, 12.5),
    ({"message": "Quota exceeded.", "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                                 "retryDelay": "8s"}]}, 8.0),
])
def test_429_wait_can_be_in_the_error_text(empty_db, monkeypatch, error, wait):
    set_key(monkeypatch)
    tries = []

    def limit_then_ok(items):
        tries.append(1)
        return (429, {"error": error}, {}) if len(tries) == 1 else answer()(items)
    calls, events = paced_gemini(monkeypatch, limit_then_ok)
    make_flag()
    assert explain.explain_open_flags("owner")["written"] == 1
    assert ("sleep", wait) in events


def test_429_asking_for_a_long_wait_stops(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls, events = paced_gemini(monkeypatch, lambda items: (429, {"error": {"message": "x"}}, {"Retry-After": "45"}))
    make_flag()
    counts = explain.explain_open_flags("owner")
    assert events == [("request", 1)]  # no 45-second wait, no retry
    assert counts["stopped"] and counts["left"] == 1


def test_daily_quota_stops_at_once(empty_db, monkeypatch):
    set_key(monkeypatch)
    daily = {"error": {"message": "Quota exceeded for metric: generate_content_free_tier_requests, limit: 50. "
                                  "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier. Please retry in 5s."}}
    calls, events = paced_gemini(monkeypatch, lambda items: (429, daily, {}))
    ids = [make_flag(f"M{i}", f"Person Number{i}") for i in range(45)]
    counts = explain.explain_open_flags("owner")
    assert events == [("request", 20)]  # no retry and no waiting, even though it says "retry in 5s"
    assert (counts["written"], counts["left"], counts["error"]) == (0, 45, "HTTP 429 (daily quota)")
    assert all(flag(i)["explanation_source"] == "template" for i in ids)
    assert audit("AI call failed") == ["HTTP 429 (daily quota)"]
    assert explain.summary(counts) == ("AI limit reached: 0 written, 45 will be written next run. "
                                       "The daily AI quota is used up (HTTP 429 (daily quota)).")
    key_is_nowhere()


def test_high_members_are_sent_before_medium(empty_db, monkeypatch):
    set_key(monkeypatch)
    calls, _ = paced_gemini(monkeypatch, answer())
    for i in range(25):
        make_flag(f"M{i}", f"Medium Person{i}", severity="Medium")
    high = [make_flag(f"H{i}", f"High Person{i}", severity="High") for i in range(5)]
    execute("UPDATE flags SET revenue_at_risk = 1200 WHERE id = ?", (high[3],))  # the biggest High goes first
    order = [flag["id"] for flag in explain.read_todo()]
    assert order[0] == high[3] and set(order[:5]) == set(high)

    explain.explain_open_flags("owner")
    severities = [item["facts"]["severity"] for item in calls[0]["items"]]
    assert severities == ["High"] * 5 + ["Medium"] * 15
