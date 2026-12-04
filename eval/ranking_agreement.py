"""How well the program ranking agrees with an education advisor's ranking (project 17 metric).

How to use:
  1. Load the real programs (python data/load_sheet.py).
  2. In tests/test_profiles.json, fill advisor_ranking for each test profile: the program ids in the
     order an education advisor (or your teacher) would recommend them, best first (at least 3).
  3. Run:  python -m eval.ranking_agreement
     Writes results/ranking_agreement.md.

The agent's ranking is the order search_programs returns (safe, then target, then reach; within a
group the closest deadline first). The test profiles are written into a TEMPORARY copy of the
database, so your real profile is not touched.

Two numbers per profile:
  * top-3 overlap: how many of the advisor's first 3 programs are also in the agent's first 3 (0-100%)
  * pair agreement: for every pair of programs that both lists contain, does the agent put them in
    the same order as the advisor? (0-100%, 50% = no better than chance)
"""
import json
import shutil
import sys
import tempfile
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.profile import update_user_profile      # noqa: E402
from tools.programs import search_programs         # noqa: E402

PROFILES = ROOT / "tests" / "test_profiles.json"
DB = ROOT / "data" / "planner.sqlite"
OUT = ROOT / "results" / "ranking_agreement.md"
PROFILE_KEYS = ("field_of_study", "gpa", "language_score", "study_budget_azn", "savings_azn",
                "monthly_saving_azn", "target_countries")


def top3_overlap(agent, advisor):
    a, b = set(agent[:3]), set(advisor[:3])
    return round(100 * len(a & b) / min(3, len(b)), 1) if b else None


def pair_agreement(agent, advisor):
    pos_a = {p: i for i, p in enumerate(agent)}
    pos_b = {p: i for i, p in enumerate(advisor)}
    common = [p for p in advisor if p in pos_a]
    pairs = list(combinations(common, 2))
    if not pairs:
        return None
    same = sum((pos_a[x] < pos_a[y]) == (pos_b[x] < pos_b[y]) for x, y in pairs)
    return round(100 * same / len(pairs), 1)


def main(profiles_path=PROFILES, db_path=DB, rates_path=None, out=OUT, today=None):
    doc = json.loads(Path(profiles_path).read_text(encoding="utf-8"))
    todo = [p for p in doc["profiles"] if p.get("advisor_ranking")]
    if not todo:
        sys.exit("No advisor_ranking filled in tests/test_profiles.json yet.")
    tmp = Path(tempfile.mkdtemp(prefix="sap_rank_"))
    try:
        db = tmp / "copy.sqlite"
        shutil.copy(db_path, db)
        rows = []
        for p in todo:
            uid = f"ranking_{p['id']}"
            update_user_profile(uid, {k: p[k] for k in PROFILE_KEYS if p.get(k) is not None}, db_path=db)
            res = search_programs(user_id=uid, db_path=db, rates_path=rates_path, today=today)
            agent = [c["id"] for c in res["results"]]
            rows.append({"profile": f"{p['id']} ({p['description']})", "agent": agent,
                         "advisor": p["advisor_ranking"],
                         "top3": top3_overlap(agent, p["advisor_ranking"]),
                         "pairs": pair_agreement(agent, p["advisor_ranking"])})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    vals = lambda k: [r[k] for r in rows if r[k] is not None]
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    lines = ["# Ranking agreement with the advisor", "",
             f"Profiles: {len(rows)}. Average top-3 overlap: {avg(vals('top3'))}%. "
             f"Average pair agreement: {avg(vals('pairs'))}%.", "",
             "| profile | agent ranking | advisor ranking | top-3 overlap % | pair agreement % |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['profile']} | {r['agent']} | {r['advisor']} | {r['top3']} | {r['pairs']} |")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:3]))
    print(f"Written: {out}")
    return rows


if __name__ == "__main__":
    main()
