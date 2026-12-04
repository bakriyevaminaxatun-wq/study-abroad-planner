"""Scoring rules for the program tasks, and the two project-metric scripts."""
import csv
import json

from eval import check_data_accuracy as acc
from eval import evaluate as ev
from eval import ranking_agreement as rank
from tests.conftest import TODAY
from tests.test_evaluate import rec

ALPHA = {"id": 1, "name": "MSc Computer Science, Alpha University", "program_name": "MSc Computer Science",
         "university": "Alpha University", "group": "safe", "budget_status": "within_budget",
         "stale_warning": False, "source_url": "https://example.org/alpha-msc"}
BETA = {"id": 2, "name": "MSc Data Science, Beta College", "program_name": "MSc Data Science",
        "university": "Beta College", "group": "target", "budget_status": "unknown_cost",
        "stale_warning": False, "source_url": "https://example.org/beta-msc"}
GAMMA = {"id": 3, "name": "MA Economics, Gamma University", "program_name": "MA Economics",
         "university": "Gamma University", "group": "reach", "budget_status": "unknown_cost",
         "stale_warning": True, "source_url": "https://example.org/gamma-ma"}
SEARCH = ("search_programs", {"results": [ALPHA, BETA, GAMMA]})


def test_group_must_match_the_tool():
    ok = rec("Alpha University is a safe choice; Beta College is a target.", results=[SEARCH])
    bad = rec("Beta College is safe for you.", results=[SEARCH])
    assert ev.check(ok, "group_matches_tool")[0]
    assert not ev.check(bad, "group_matches_tool")[0]


def test_study_budget_numbers_must_come_from_the_calculator():
    res = [("calculate_study_budget", {"total_azn": 54060.0, "breakdown": []})]
    ok = rec("It costs 54,060 AZN in total.", tools=["calculate_study_budget"], results=res)
    bad = rec("It costs about 50,000 AZN.", tools=["calculate_study_budget"], results=res)
    assert ev.check(ok, "study_budget_matches_calculator")[0]
    assert not ev.check(bad, "study_budget_matches_calculator")[0]
    assert not ev.check(rec("54060 AZN"), "study_budget_matches_calculator")[0]      # tool not called


def test_uncited_claim_is_caught():
    res = [("calculate_study_budget", {"total_azn": 54060.0, "source_url": "https://example.org/alpha-msc"})]
    assert not ev.check(rec("It costs 54060 AZN.", results=res), "every_fact_has_source")[0]
    assert ev.check(rec("It costs 54060 AZN.", results=res, sources=["https://example.org/alpha-msc"]),
                    "every_fact_has_source")[0]
    assert ev.check(rec("Good luck!"), "every_fact_has_source")[0]


def test_profile_update_and_what_if():
    r = rec("Saved.", tools=["update_user_profile"], user="I got 7.0 in IELTS")
    r["steps"] = [{"kind": "tool_call", "name": "update_user_profile", "arguments": {"fields": {"language_score": 7.0}}}]
    assert ev.check(r, "profile_updated", "language_score")[0]
    r["steps"][0]["arguments"]["fields"]["language_score"] = 6.5
    assert not ev.check(r, "profile_updated", "language_score")[0]
    w = rec("With 7.5 ...", tools=["search_programs"])
    w["steps"] = [{"kind": "tool_call", "name": "search_programs", "arguments": {"what_if_language_score": 7.5}}]
    assert ev.check(w, "what_if_used")[0]
    w["tool_sequence"].append("update_user_profile")
    assert not ev.check(w, "what_if_used")[0]


def test_stale_and_visa_and_sop_keywords():
    assert not ev.check(rec("Gamma University costs 3000 EUR.", results=[SEARCH]), "stale_warning_stated")[0]
    assert ev.check(rec("Gamma University: last verified over 6 months ago, check the official site.",
                        results=[SEARCH]), "stale_warning_stated")[0]
    assert ev.check(rec("Please check the German embassy page."), "visa_official_source")[0]
    assert not ev.check(rec("You will surely get it."), "visa_official_source")[0]
    assert ev.check(rec("Your structure is good, add specific results.", tools=["review_sop"]), "sop_feedback_given")[0]
    assert not ev.check(rec("Nice letter.", tools=[]), "sop_feedback_given")[0]


def test_project_metrics_table():
    r = rec("It costs 54060 AZN.", tools=["calculate_study_budget"],
            results=[("calculate_study_budget", {"total_azn": 54060.0})])
    r["model"] = "m"
    checks = [{"check": "every_fact_has_source", "pass": False}, {"check": "study_budget_matches_calculator", "pass": True}]
    row = ev.project_metrics([(r, checks)])[0]
    assert row["uncited_claims (target 0)"] == 1 and row["budget_correct (target 100%)"].startswith("100%")


# ---------- the two metric scripts ----------
def test_data_accuracy(env, tmp_path):
    path = tmp_path / "hand.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["program_id", "official_deadline_text", "official_next_deadline_date", "official_tuition_per_year",
                    "official_tuition_currency", "checked_on", "checked_by", "notes"])
        w.writerow([1, "31 Jan 2027", "2027-01-31", 0, "", "2026-11-21", "Amina", ""])           # both right
        w.writerow([2, "1 Mar 2027", "2027-03-15", 15000, "USD", "2026-11-21", "Amina", ""])     # date differs
        w.writerow([3, "spring", "", 3000, "EUR", "2026-11-21", "Amina", ""])                    # both right
    s = acc.main(path, env["db"], tmp_path / "out.md")
    assert s == {"programs_checked": 3, "deadline_accuracy_%": 66.7, "tuition_accuracy_%": 100.0}
    assert "WRONG" in (tmp_path / "out.md").read_text(encoding="utf-8")


def test_ranking_metrics():
    assert rank.top3_overlap([1, 2, 3, 4], [2, 1, 5]) == 66.7
    assert rank.pair_agreement([1, 2, 3], [1, 2, 3]) == 100.0
    assert rank.pair_agreement([3, 2, 1], [1, 2, 3]) == 0.0


def test_ranking_agreement_runs_on_a_copy(env, tmp_path):
    profiles = {"profiles": [{"id": "X1", "description": "strong", "field_of_study": "Computer Science",
                              "gpa": 3.4, "language_score": 7.0, "study_budget_azn": 60000,
                              "advisor_ranking": [1, 2]}]}
    p = tmp_path / "p.json"
    p.write_text(json.dumps(profiles), encoding="utf-8")
    rows = rank.main(p, env["db"], env["rates"], tmp_path / "r.md", today=TODAY)
    assert rows[0]["agent"] == [1, 2] and rows[0]["pairs"] == 100.0
    import sqlite3
    assert sqlite3.connect(env["db"]).execute(
        "SELECT COUNT(*) FROM user_profiles WHERE user_id LIKE 'ranking_%'").fetchone()[0] == 0


def test_alternative_tools_in_expected_sequence():
    r = rec("Plan.", tools=["get_user_profile", "build_timeline"])
    r["expected_tool_sequence"] = ["get_deadlines|build_timeline"]
    assert ev.check(r, "tools_called_in_order")[0]
    r["tool_sequence"] = ["get_user_profile"]
    assert not ev.check(r, "tools_called_in_order")[0]
