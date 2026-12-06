"""Gemini explanations (backend/explain.py) with a fake client. The real API is never called."""

import json
import os
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from backend import explain, flags, patterns, queries
from backend.database import execute, fetch_one, fetch_value, get_connection, run_query

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE_KEY = "AIzaTESTKEY"


def turn_ai_on(monkeypatch, key=FAKE_KEY, toggle="on"):
    monkeypatch.setattr(st, "secrets", {"GEMINI_API_KEY": key, "LLM_MODEL": "gemini-test"})
    queries.set_setting("ai_explanations", toggle, "owner")


def fake_gemini(monkeypatch, reply):
    """Replace the client. reply(items) returns the text Gemini would send, or raises. Returns the list of calls."""
    calls = []

    def create(**request):
        items = json.loads(request["messages"][1]["content"])["items"]
        calls.append({"request": request, "items": items})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply(items)))])

    def make_client(key):
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(explain, "make_client", make_client)
    return calls


def answer(sentence="Visits fell from 3 to 0.7 a week over the last 3 weeks.",
           points=("Ask how their schedule is going",), step="Call this week"):
    """A reply that gives every item the same answer."""
    return lambda items: json.dumps({"items": [{"n": item["n"], "sentence": sentence, "talking_points": list(points),
                                                "suggested_step": step} for item in items]})


def make_flag(member_id="M1", name="Ana Ruiz", severity="High", status="New", assigned_to="staff", recent=0.7):
    execute("INSERT INTO members (member_id, barcode, name, plan, monthly_price) VALUES (?, ?, ?, 'Basic', 29)",
            (member_id, f"BC-{member_id}", name))
    evidence = {"declining_regular": {"text": f"Went from about 3 to {recent} visits a week.",
                                      "baseline": 3.0, "recent": recent}}
    execute("INSERT INTO flags (member_id, flag_type, severity, flag_evidence, reason, revenue_at_risk, status, "
            "assigned_to, explanation_source) VALUES (?, 'declining_regular', ?, ?, ?, 348, ?, ?, 'template')",
            (member_id, severity, json.dumps(evidence), evidence["declining_regular"]["text"], status, assigned_to))
    return fetch_value("SELECT MAX(id) FROM flags")


def flag(flag_id):
    return fetch_one("SELECT * FROM flags WHERE id = ?", (flag_id,))


def audit(action):
    return list(run_query("SELECT details FROM audit_log WHERE action = ?", (action,))["details"])


# ---------- success ----------

def test_success_saves_ai_and_the_card_uses_it(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
    fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["template"]) == (1, 0)

    saved = flag(flag_id)
    assert saved["explanation_source"] == "ai"
    assert saved["explanation"] == "Visits fell from 3 to 0.7 a week over the last 3 weeks."
    assert json.loads(saved["talking_points"]) == ["Ask how their schedule is going"]
    assert saved["suggested_step"] == "Call this week"
    assert saved["explained_evidence"] == explain.evidence_hash(saved["flag_evidence"])
    assert saved["reason"].startswith("Went from about 3")  # the template is kept as the fallback
    assert audit("AI explanations: 1 written, 0 used template (0 rejected by checker, 0 policy overrides, "
                 "0 failed calls)") == [""]

    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert not app.exception
    texts = [m.value for m in app.markdown]
    assert "Visits fell from 3 to 0.7 a week over the last 3 weeks." in texts
    assert "Source: AI (checked)" in [c.value for c in app.caption]
    assert app.expander[0].label == "Follow-up helper"
    assert "- Ask how their schedule is going" in texts
    assert "Suggested next step: Call this week" in texts

    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.session_state["member_id"] = "M1"
    app.run()
    assert not app.exception
    assert [c.value for c in app.caption].count("Source: AI (checked)") == 1


def test_template_card_says_so(empty_db):
    make_flag()
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert "Source: Template" in [c.value for c in app.caption]
    assert "Went from about 3 to 0.7 visits a week." in [m.value for m in app.markdown]
    assert not app.expander


# ---------- failures keep the templates ----------

def test_api_failure_keeps_templates_and_flagging_still_works(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    turn_ai_on(monkeypatch)

    def timeout(items):
        raise TimeoutError("took too long")
    fake_gemini(monkeypatch, timeout)

    result = flags.run_all("owner")
    assert result["new"] == 1 and result["counts"]["Medium"] == 1
    assert (result["ai"]["failed"], result["ai"]["template"], result["ai"]["written"]) == (1, 1, 0)
    saved = fetch_one("SELECT * FROM flags WHERE member_id = 'DOWN'")
    assert (saved["explanation_source"], saved["explanation"], saved["explained_evidence"]) == ("template", None, None)
    assert audit("AI call failed") == ["TimeoutError"]  # the type only, never the message
    assert explain.summary(result["ai"]).endswith("(0 rejected by checker, 0 policy overrides, 1 failed calls)")


def test_explain_crashing_never_breaks_flagging(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)

    def broken(username):
        raise RuntimeError("something odd")
    monkeypatch.setattr(explain, "explain_open_flags", broken)
    result = flags.run_all("owner")
    assert result["new"] == 1 and result["ai"] is None
    assert audit("AI explanations failed") == ["RuntimeError"]


def test_bad_json_uses_template_and_retries(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
    calls = fake_gemini(monkeypatch, lambda items: "Sure! Here are the explanations: ...")
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["failed"], counts["template"]) == (1, 1)
    assert flag(flag_id)["explanation_source"] == "template"
    assert flag(flag_id)["explained_evidence"] is None  # tried again next run
    explain.explain_open_flags("owner")
    assert len(calls) == 2


def test_missing_item_uses_template(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
    fake_gemini(monkeypatch, lambda items: json.dumps({"items": [{"n": 1, "sentence": "Visits fell from 3 to 0.7 a week.",
                                                                  "talking_points": [], "suggested_step": "Call this week"}]}))
    first, second = make_flag("M1"), make_flag("M2", "Ben Ode")
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["template"]) == (1, 1)
    assert (flag(first)["explanation_source"], flag(second)["explanation_source"]) == ("ai", "template")


# ---------- the checker ----------

@pytest.mark.parametrize("sentence, points, failed", [
    ("Visits fell from 3 to 0.7 a week over 5 weeks.", [], "invented number"),
    ("Visits fell from 3 to 0.7 a week. They seem busy.", [], "one sentence"),
    ("Visits fell from 3 to 0.7 a week, call 555-123-4567.", [], "personal info"),
    ("Visits fell from 3 to 0.7 a week.", ["Email them at ana@example.com"], "personal info"),
    ("Ana went from 3 to 0.7 visits a week.", [], "personal info"),
    ("Visits fell from 3 to 0.7 a week.", ["Offer a free session to win them back"], "promise"),
    ("Visits fell from 3 to 0.7 a week.", ["Say hi", "Ask about work", "Mention classes"], "talking points"),
    ("Visits fell from 3 to 0.7 a week.", ["Ask how things are going at home and at work these days lately"],
     "talking points"),
    ("Visits fell from three to 0.7 a week " + "and " * 30 + "more.", [], "one sentence"),
    ("Visits fell from ten to 0.7 a week.", [], "invented number"),
])
def test_checker_rejects(empty_db, monkeypatch, sentence, points, failed):
    turn_ai_on(monkeypatch)
    fake_gemini(monkeypatch, answer(sentence, points))
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["rejected"], counts["template"], counts["written"]) == (1, 1, 0)
    saved = flag(flag_id)
    assert (saved["explanation_source"], saved["explanation"]) == ("template", None)
    assert saved["explained_evidence"] == explain.evidence_hash(saved["flag_evidence"])  # not asked again
    assert audit("AI explanation rejected") == [f"flag {flag_id}: {failed}"]  # which check, never the text


def test_checker_accepts_rounded_and_word_numbers():
    facts = {"baseline_visits_per_week": 3.0, "recent_visits_per_week": 0.67, "recent_weeks": 3,
             "usual_time_window": "6-8 AM"}
    item = {"sentence": "Down from three visits to 0.7 a week, usually 6 to 8 AM.", "talking_points": []}
    assert explain.check(item, facts, "Ana Ruiz") is None
    assert explain.check({"sentence": "Down from 3.0 to 0.67 a week.", "talking_points": []}, facts, "") is None


# ---------- the policy rule ----------

def test_policy_moves_discounts_and_freezes_to_the_owner(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
    fake_gemini(monkeypatch, answer(points=["Ask about their schedule", "Mention a freeze option"],
                                    step="Offer a discount"))
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert (counts["written"], counts["policy"]) == (1, 1)
    saved = flag(flag_id)
    assert saved["suggested_step"] == "Needs owner"
    assert json.loads(saved["talking_points"]) == ["Ask about their schedule"]
    assert audit("policy override") == [f"flag {flag_id}: next step set to Needs owner"]


def test_unknown_step_becomes_call_this_week():
    assert explain.apply_policy({"suggested_step": "Send flowers", "talking_points": []}) == ("Call this week", [], False)
    assert explain.apply_policy({"suggested_step": "say hello at their usual time"})[0] == "Say hello at their usual time"


def test_needs_owner_step_shows_the_note(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
    fake_gemini(monkeypatch, answer(step="Needs owner"))
    make_flag()
    explain.explain_open_flags("owner")
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert ("Suggested next step: Needs owner (use Escalate: discounts and freezes are the owner's call)"
            in [m.value for m in app.markdown])


# ---------- no key, placeholder key, switch off ----------

@pytest.mark.parametrize("secrets, toggle", [
    ({}, "on"),
    ({"GEMINI_API_KEY": "PASTE_KEY_HERE"}, "on"),
    ({"GEMINI_API_KEY": "paste-your-key-here"}, "on"),
    ({"GEMINI_API_KEY": FAKE_KEY}, "off"),
])
def test_no_client_without_a_key_or_with_the_switch_off(empty_db, monkeypatch, secrets, toggle):
    monkeypatch.setattr(st, "secrets", secrets)
    queries.set_setting("ai_explanations", toggle, "owner")
    created = []
    monkeypatch.setattr(explain, "make_client", lambda key: created.append(key))
    flag_id = make_flag()
    counts = explain.explain_open_flags("owner")
    assert created == [] and counts["enabled"] is False
    assert flag(flag_id)["explanation_source"] == "template"
    assert explain.summary(counts) == "AI explanations are off: template reasons are used."
    assert audit("AI explanations are off: template reasons are used.") == [""]  # every run is logged


def test_secrets_that_cant_be_read_mean_no_key(monkeypatch):
    class Broken:
        def get(self, *args):
            raise FileNotFoundError("no secrets.toml")
    monkeypatch.setattr(st, "secrets", Broken())
    assert explain.get_ai_settings() == (None, None)


def test_switch_off_puts_templates_back(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
    fake_gemini(monkeypatch, answer())
    flag_id = make_flag()
    explain.explain_open_flags("owner")
    queries.set_setting("ai_explanations", "off", "owner")
    explain.explain_open_flags("owner")
    assert (flag(flag_id)["explanation_source"], flag(flag_id)["explanation"]) == ("template", None)


# ---------- caching and batching ----------

def test_no_recall_unless_the_evidence_changed(empty_db, monkeypatch):
    turn_ai_on(monkeypatch)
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
    turn_ai_on(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    for i in range(23):
        make_flag(f"M{i}", f"Person Number{i}", severity="High" if i % 2 else "Medium")
    low = make_flag("L1", "Low Person", severity="Low")
    dismissed = make_flag("D1", "Gone Person", status="Dismissed")
    explain.explain_open_flags("owner")
    assert [len(call["items"]) for call in calls] == [10, 10, 3]
    assert [item["n"] for item in calls[0]["items"]] == list(range(1, 11))  # local numbers, never flag IDs
    assert flag(low)["explanation_source"] == flag(dismissed)["explanation_source"] == "template"
    assert fetch_value("SELECT COUNT(*) FROM flags WHERE explanation_source = 'ai'") == 23
    assert calls[0]["request"]["temperature"] == 0.2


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
    turn_ai_on(monkeypatch)
    calls = fake_gemini(monkeypatch, answer())
    explain.explain_open_flags("owner")
    sent = json.dumps(calls[0]["request"]["messages"]).lower()
    for private in ["zelda", "quixote", "secret-id-77", "bar-555", "revenue", "member_id"]:
        assert private not in sent, private


def test_key_never_appears_in_the_log_or_on_screen(empty_db, monkeypatch):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)

    def leaky_error(items):
        raise PermissionError(f"API key {FAKE_KEY} not valid")  # some SDK errors repeat the key
    fake_gemini(monkeypatch, leaky_error)
    queries.set_setting("ai_explanations", "on", "owner")

    app = AppTest.from_file(os.path.join(ROOT, "pages/settings.py"), default_timeout=30)
    app.secrets["GEMINI_API_KEY"] = FAKE_KEY
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    assert any(c.value.startswith("AI key found.") for c in app.caption)
    [b for b in app.button if b.label == "Re-run flagging"][0].click().run()
    assert not app.exception
    assert any("1 failed calls" in caption.value for caption in app.caption)

    shown = [e.value for kind in ["markdown", "caption", "success", "info", "warning", "error", "text", "title",
                                  "subheader"] for e in getattr(app, kind)]
    assert shown and not any(FAKE_KEY in str(value) for value in shown)
    log = run_query("SELECT * FROM audit_log").astype(str)
    assert not log.apply(lambda column: column.str.contains(FAKE_KEY)).any().any()
    assert audit("AI call failed") == ["PermissionError"]


def test_settings_switch_saves_and_logs(empty_db):
    app = AppTest.from_file(os.path.join(ROOT, "pages/settings.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    assert any("No AI key: templates are used." in c.value for c in app.caption)
    app.toggle[0].set_value(True)
    [b for b in app.button if b.label == "Save"][0].click().run()  # the AI box's Save comes before the Gym one
    assert not app.exception
    assert queries.get_setting("ai_explanations") == "on"
    assert audit("changed setting") == ["ai_explanations: on"]
