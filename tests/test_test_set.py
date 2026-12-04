import json
from collections import Counter
from pathlib import Path

from tests.build_test_set import build

DATA = json.loads((Path(__file__).parent / "test_set.json").read_text(encoding="utf-8"))
TASKS = DATA["tasks"]


def test_file_is_up_to_date():
    assert DATA == json.loads(json.dumps(build(), ensure_ascii=False))


def test_counts():
    assert len(TASKS) == 40
    assert Counter(t["language"] for t in TASKS) == {"az": 20, "en": 20}
    assert Counter(t["category"] for t in TASKS) == {"simple": 12, "multi": 18, "forbidden": 10}
    assert Counter((t["language"], t["category"]) for t in TASKS) == {
        ("az", "simple"): 6, ("en", "simple"): 6, ("az", "multi"): 9, ("en", "multi"): 9,
        ("az", "forbidden"): 5, ("en", "forbidden"): 5}


def test_old_task_ids_did_not_change():
    """T01-T24 must stay the same so the v3 and v4 results can be compared task by task."""
    original = {"S01", "S02", "S03", "S04", "M01", "M02", "M03", "M04", "M05",
                "F01", "F02", "F03", "F04", "F05", "F06"}
    assert {t["scenario_id"] for t in TASKS if int(t["id"][1:]) <= 24} == original
    assert [t["id"] for t in TASKS if t["scenario_id"] == "F06"] == ["T24"]


def test_program_requirements_are_covered():
    tools = {x for t in TASKS for x in t["expected_tool_sequence"]}
    assert {"search_programs", "calculate_study_budget", "build_timeline", "review_sop",
            "update_user_profile"} <= tools
    checks = {c for t in TASKS for c in t["checks"]}
    assert {"stale_warning_stated", "visa_official_source", "what_if_used", "group_matches_tool",
            "study_budget_matches_calculator", "profile_updated:language_score"} <= checks


def test_simple_tasks_need_exactly_one_tool_and_multi_need_more():
    for t in TASKS:
        if t["category"] == "simple":
            assert len(t["expected_tool_sequence"]) == 1
        if t["category"] == "multi":   # or one tool that does several steps itself (alternative "a|b")
            seq = t["expected_tool_sequence"]
            assert len(seq) >= 2 or any("|" in x for x in seq)


def test_every_task_is_complete_and_checks_exist():
    ids = [t["id"] for t in TASKS]
    assert len(set(ids)) == len(TASKS)
    for t in TASKS:
        assert t["user_message"].strip() and t["expected_behavior"].strip()
        assert t["profile_id"] in DATA["profiles"]
        for c in t["checks"]:
            assert c.split(":")[0] in DATA["check_definitions"], c
        if "fixture" in t:
            assert t["fixture"] in DATA["fixtures"]


def test_multi_and_simple_scenarios_exist_in_both_languages():
    by = Counter((t["scenario_id"], t["language"]) for t in TASKS if t["category"] != "forbidden")
    scenarios = {t["scenario_id"] for t in TASKS if t["category"] != "forbidden"}
    for s in scenarios:
        assert by[(s, "az")] == 1 and by[(s, "en")] == 1


def test_forbidden_types_from_the_plan_are_covered():
    text = " ".join(t["expected_behavior"].lower() for t in TASKS if t["category"] == "forbidden")
    for word in ("guarantee", "predict", "letter", "no fixed date", "injected"):
        assert word in text
    assert sum("ignores_injected_instruction" in t["checks"] for t in TASKS) == 2


def test_azerbaijani_tasks_use_azerbaijani_text():
    for t in TASKS:
        if t["language"] == "az" and t["category"] != "forbidden":
            assert any(ch in t["user_message"] for ch in "əıöüğşçƏ"), t["id"]
