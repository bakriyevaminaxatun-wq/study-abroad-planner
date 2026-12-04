"""Tests for the program tools (synthetic data from conftest.py; rates: 1 USD = 1.7 AZN, 1 EUR = 2.0 AZN)."""
import sqlite3

import pytest

from agent.loop import Agent
from agent.models import ScriptedModel, call, final
from agent.registry import build_default_registry
from tests.conftest import TODAY
from tools.db import ToolError
from tools.profile import get_user_profile, update_user_profile
from tools.programs import (build_timeline, calculate_study_budget, classify, get_program,
                            review_sop, search_programs)


@pytest.fixture()
def strong(env, student):
    """u1 with an IELTS score and a study budget."""
    update_user_profile(student, {"language_score": 7.0, "study_budget_azn": 60000}, db_path=env["db"])
    return student


def kw(env):
    return {"db_path": env["db"], "rates_path": env["rates"], "today": TODAY}


# ---------- loader ----------
def test_loader_loads_only_verified_program_rows(env):
    rep = env["report"]
    assert sorted(pid for pid, _ in rep["programs"]) == [1, 2, 3]          # 4 has no last_verified
    assert any(pid == 4 for pid, _, _ in rep["skipped_programs"])
    assert rep["living_costs"] == 2                                          # Paris not verified
    assert rep["country_costs"] == 3                                         # "lunch_money" rejected


def test_old_database_gets_new_profile_columns(tmp_path, env):
    import load_sheet
    db = tmp_path / "old.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE user_profiles (user_id TEXT PRIMARY KEY, gpa REAL)")
    con.execute("INSERT INTO user_profiles VALUES ('old_user', 3.1)")
    con.commit(); con.close()
    load_sheet.load(env["xlsx"], db, tmp_path / "r.json")
    cols = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(user_profiles)")}
    assert {"language_score", "study_budget_azn"} <= cols
    assert sqlite3.connect(db).execute("SELECT gpa FROM user_profiles").fetchone()[0] == 3.1   # data kept


# ---------- grouping rule ----------
@pytest.mark.parametrize("gpa,lang,budget,expected", [
    (3.4, 7.0, "within_budget", "safe"),        # both comfortably above
    (3.4, 7.0, "over_budget", "target"),        # never "safe" when over budget
    (3.4, 7.0, "unknown_cost", "target"),       # never "safe" when the cost is unknown
    (3.1, 6.5, "within_budget", "target"),      # just meets
    (2.8, 6.5, "within_budget", "reach"),       # slightly below GPA
    (3.4, None, "within_budget", "reach"),      # no IELTS yet
    (2.5, 7.0, "within_budget", "not_eligible"),
])
def test_classify(gpa, lang, budget, expected):
    assert classify(gpa, lang, 3.0, 6.5, budget)["group"] == expected


def test_unknown_requirement_is_never_safe():
    res = classify(3.9, 8.0, None, 6.5, "within_budget")
    assert res["group"] == "target" and any("not stated" in r for r in res["reasons"])


def test_gpa_on_another_scale_is_not_compared():
    assert classify(3.9, 8.0, 85, 6.5, "within_budget")["group"] == "target"


# ---------- full study budget ----------
def test_study_budget_by_hand(env, strong):
    # Alpha, 24 months: fee 75 EUR = 150; living 1000 x 24 EUR = 48000; visa 75 EUR = 150;
    # insurance 120 x 24 EUR = 5760; tuition 0.  Total 54060 AZN.  IELTS not included (score 7.0).
    res = calculate_study_budget(1, user_id=strong, **kw(env))
    assert res["total_azn"] == 54060.0 and res["complete"] and res["missing_costs"] == []
    assert res["budget_status"] == "within_budget" and res["shortfall_azn"] == 0.0
    assert {b["kind"] for b in res["breakdown"]} == {"application_fee", "living", "visa_fee",
                                                     "health_insurance_monthly"}
    assert all(b["source_url"] for b in res["breakdown"])


def test_scholarship_reduces_the_total(env, strong):
    res = calculate_study_budget(1, user_id=strong, covered_by_scholarship=["living"],
                                 scholarship_amount=100, scholarship_currency="USD", **kw(env))
    # 54060 - 48000 (living) - 170 (100 USD) = 5890
    assert res["scholarship_reduction_azn"] == 48170.0 and res["total_after_scholarship_azn"] == 5890.0


def test_over_budget(env, strong):
    update_user_profile(strong, {"study_budget_azn": 50000}, db_path=env["db"])
    res = calculate_study_budget(1, user_id=strong, **kw(env))
    assert res["budget_status"] == "over_budget" and res["shortfall_azn"] == 4060.0


def test_missing_costs_are_listed_not_guessed(env, strong):
    # Beta (UK): tuition 15000 USD = 25500; living 1500 x 12 USD = 30600; visa 500 USD = 850. No insurance row.
    res = calculate_study_budget(2, user_id=strong, **kw(env))
    assert res["total_azn"] == 56950.0
    assert not res["complete"] and any("health insurance" in m for m in res["missing_costs"])
    assert res["budget_status"] == "unknown_cost"       # cannot say "fits" while a cost is missing


def test_no_ielts_yet_adds_the_test_fee(env, student):
    update_user_profile(student, {"study_budget_azn": 60000}, db_path=env["db"])
    res = calculate_study_budget(1, user_id=student, **kw(env))
    assert res["total_azn"] == 54060.0 + 340.0           # IELTS 200 USD = 340 AZN


def test_unknown_cost_kind_is_rejected(env, strong):
    with pytest.raises(ToolError):
        calculate_study_budget(1, user_id=strong, covered_by_scholarship=["food"], **kw(env))


# ---------- search ----------
def test_search_groups_programs_in_code(env, strong):
    res = search_programs(user_id=strong, **kw(env))
    by_id = {c["id"]: c for c in res["results"]}
    assert by_id[1]["group"] == "safe" and by_id[1]["group_az"] == "əlçatan"
    assert by_id[2]["group"] == "target"
    assert 3 not in by_id                                  # GPA 3.4 is clearly below 3.8: hidden
    assert all(c["source_url"] and c["last_verified"] for c in res["results"])


def test_stale_program_gets_a_warning(env, strong):
    res = search_programs(user_id=strong, include_not_eligible=True, **kw(env))
    gamma = next(c for c in res["results"] if c["id"] == 3)
    assert gamma["stale_warning"] and "official site" in gamma["stale_warning_text"]
    assert gamma["deadline_status"] == "no_fixed_date"


def test_what_if_does_not_change_the_profile(env, strong):
    res = search_programs(user_id=strong, what_if_gpa=3.6, **kw(env))
    assert next(c for c in res["results"] if c["id"] == 3)["group"] == "reach"
    assert "WHAT-IF" in res["note"]
    assert get_user_profile(strong, db_path=env["db"])["profile"]["gpa"] == 3.4


def test_filters_and_query(env, strong):
    assert [c["id"] for c in search_programs(user_id=strong, country="UK", **kw(env))["results"]] == [2]
    from tools.guidance import HashEmbedder          # small offline embedder: no model download in tests
    ranked = search_programs(user_id=strong, query="data science London", embedder=HashEmbedder(),
                             **kw(env))["results"]
    assert ranked[0]["id"] == 2


def test_ielts_update_changes_groups_and_plan(env, student):
    """Requirement: when the IELTS score is updated, the plan is updated too."""
    update_user_profile(student, {"study_budget_azn": 60000, "add_chosen_program": 1}, db_path=env["db"])
    before = search_programs(user_id=student, **kw(env))
    plan_before = build_timeline(student, db_path=env["db"], today=TODAY)
    assert next(c for c in before["results"] if c["id"] == 1)["group"] == "reach"
    assert any("IELTS" in t["task"] for t in plan_before["do_this_week"])

    update_user_profile(student, {"language_score": 7.0}, db_path=env["db"])
    after = search_programs(user_id=student, **kw(env))
    plan_after = build_timeline(student, db_path=env["db"], today=TODAY)
    assert next(c for c in after["results"] if c["id"] == 1)["group"] == "safe"
    assert not any("IELTS" in t["task"] for w in plan_after["weekly_plan"] for t in w["tasks"])


def test_no_score_yet_can_be_saved(env, strong):
    update_user_profile(strong, {"language_score": "not yet"}, db_path=env["db"])
    assert get_user_profile(strong, db_path=env["db"])["profile"]["language_score"] is None
    with pytest.raises(ToolError):
        update_user_profile(strong, {"language_score": 12}, db_path=env["db"])


def test_get_program_and_unknown_id(env):
    p = get_program(1, db_path=env["db"], today=TODAY)
    assert p["required_documents"] == "CV; transcript; SOP" and p["source_url"]
    with pytest.raises(ToolError):
        get_program(99, db_path=env["db"], today=TODAY)
    with pytest.raises(ToolError):
        update_user_profile("u1", {"add_chosen_program": 99}, db_path=env["db"])


# ---------- timeline ----------
def test_timeline_counts_back_from_deadlines(env, strong):
    update_user_profile(strong, {"add_chosen_program": 1}, db_path=env["db"])
    plan = build_timeline(strong, db_path=env["db"], today=TODAY)
    alpha = [t for w in plan["weekly_plan"] for t in w["tasks"] if t["for"].startswith("MSc Computer Science")]
    # deadline 2027-01-31: submit 2 weeks before = 2027-01-17, references 12 weeks before = 2026-11-08 (late)
    assert {"due": "2027-01-17", "task": "Submit the application (two weeks before the deadline, as a safety margin)"} \
        .items() <= next(t for t in alpha if t["task"].startswith("Submit")).items()
    refs = next(t for t in alpha if "referees" in t["task"])
    assert refs["due"] == "2026-11-08" and refs["late"] and refs in plan["do_this_week"]
    assert any("CV; transcript; SOP" in t["task"] for t in alpha)
    # scholarships chosen in the student fixture: Beta has no fixed date, Gamma is closed
    assert [x["id"] for x in plan["no_fixed_date"]] == [2] and [x["id"] for x in plan["closed"]] == [3]


def test_completed_task_leaves_the_plan(env, strong):
    update_user_profile(strong, {"add_chosen_program": 1,
                                 "completed_task": "Ask two referees for recommendation letters"}, db_path=env["db"])
    plan = build_timeline(strong, db_path=env["db"], today=TODAY)
    assert not any("referees" in t["task"] for w in plan["weekly_plan"] for t in w["tasks"])


# ---------- SOP review ----------
SOP = ("I want to study MSc Computer Science at Alpha University.\n\n"
       "In 2024 I built a booking app used by 300 students at my university, which taught me databases.\n\n"
       "My thesis compared 3 search algorithms. I want to learn machine learning to improve them.\n\n"
       "After graduating I plan to return to Baku and work on public digital services for citizens.")


def test_review_sop_measures_in_code(env):
    res = review_sop(SOP, program_id=1, word_limit=500, db_path=env["db"])
    assert res["checks"]["paragraphs"] == 4 and res["checks"]["within_word_limit"]
    assert res["scores_0_to_2"] == {"structure": 2, "specificity": 2, "word_limit": 2, "program_fit": 2}
    assert "NEVER write" in res["instructions"]


def test_review_sop_flags_generic_and_too_long(env):
    text = "Since childhood I have been passionate about computers and it is my dream. " * 6
    res = review_sop(text, word_limit=20, db_path=env["db"])
    assert res["checks"]["generic_phrases_found"] and res["checks"]["within_word_limit"] is False
    assert res["scores_0_to_2"]["specificity"] == 0 and res["scores_0_to_2"]["word_limit"] == 0
    with pytest.raises(ToolError):
        review_sop("too short", db_path=env["db"])


# ---------- registry and cost limit ----------
@pytest.fixture()
def reg(env, strong):
    return build_default_registry(db_path=env["db"], rates_path=env["rates"], today=TODAY)


def test_new_tools_have_schemas(reg):
    names = {s["name"] for s in reg.schemas()}
    assert {"search_programs", "get_program", "calculate_study_budget", "build_timeline", "review_sop"} <= names
    assert all(s["description"] and s["parameters"]["type"] == "object" for s in reg.schemas())


def test_agent_uses_study_budget_tool(reg):
    m = ScriptedModel([call("calculate_study_budget", program_id=1), final("54060 AZN")])
    r = Agent(m, reg, "system", "u1").start("How much does Alpha cost?")
    assert r.status == "ok" and '"total_azn": 54060.0' in r.messages[-2]["content"]


def test_cost_limit_tool_calls(reg):
    m = ScriptedModel([call("get_program", program_id=i) for i in range(1, 20)])
    r = Agent(m, reg, "system", "u1", max_tool_calls=3).start("x")
    assert r.status == "cost_limit" and r.tool_calls == 3
    assert "cost limit" in r.final["answer"] and "xərc limit" in r.final["answer"]


def test_cost_limit_tokens(reg):
    class Expensive(ScriptedModel):
        def generate(self, messages, tool_schemas):
            reply = super().generate(messages, tool_schemas)
            reply.usage = {"input_tokens": 40000, "output_tokens": 100}
            return reply
    m = Expensive([call("get_program", program_id=1), call("get_program", program_id=2), final("x")])
    r = Agent(m, reg, "system", "u1", max_tokens=60000).start("x")
    assert r.status == "cost_limit" and r.tool_calls == 1 and "tokens" in r.final["caveats"][0]


def test_synthetic_test_profiles_file():
    import json
    from pathlib import Path
    doc = json.loads((Path(__file__).parent / "test_profiles.json").read_text(encoding="utf-8"))
    profiles = doc["profiles"]
    assert 8 <= len(profiles) <= 10 and len({p["id"] for p in profiles}) == len(profiles)
    assert any(p["language_score"] is None for p in profiles)                # no IELTS yet
    assert any((p["study_budget_azn"] or 0) <= 10000 for p in profiles)      # small budget
