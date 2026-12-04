"""Accuracy of deadlines and tuition in the database, against a SECOND hand check (target: 20 programs).

How to use:
  1. For 20 programs, open the official page again (another day, or ask a friend to do it) and write
     what it says in eval/hand_checked_programs.csv, without looking at the database values.
     official_next_deadline_date: yyyy-mm-dd, or empty if the page gives no exact date.
     official_tuition_per_year: a number (0 = tuition-free), with official_tuition_currency.
  2. Run:  python -m eval.check_data_accuracy
     Writes results/data_accuracy.md with the match rate and every difference.
"""
import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = Path(__file__).parent / "hand_checked_programs.csv"
DB = ROOT / "data" / "planner.sqlite"
OUT = ROOT / "results" / "data_accuracy.md"


def _num(v):
    v = (v or "").strip().replace(",", ".")
    return float(v) if v else None


def compare(rows, db_rows):
    """rows: dicts from the CSV; db_rows: {program_id: sqlite row}. Returns (results, summary)."""
    results = []
    for r in rows:
        pid = int(r["program_id"])
        db = db_rows.get(pid)
        if db is None:
            results.append({"program_id": pid, "deadline_ok": False, "tuition_ok": False,
                            "difference": "program is not in the database"})
            continue
        want_date = (r.get("official_next_deadline_date") or "").strip() or None
        deadline_ok = want_date == db["next_deadline_date"]
        want_fee, want_cur = _num(r.get("official_tuition_per_year")), (r.get("official_tuition_currency") or "").strip().upper()
        tuition_ok = (want_fee is None and db["tuition_per_year"] is None) or (
            want_fee is not None and db["tuition_per_year"] is not None
            and abs(want_fee - db["tuition_per_year"]) < 0.01
            and (want_fee == 0 or want_cur == (db["tuition_currency"] or "")))
        diff = []
        if not deadline_ok:
            diff.append(f"deadline: database {db['next_deadline_date']}, official {want_date}")
        if not tuition_ok:
            diff.append(f"tuition: database {db['tuition_per_year']} {db['tuition_currency']}, "
                        f"official {want_fee} {want_cur}")
        results.append({"program_id": pid, "deadline_ok": deadline_ok, "tuition_ok": tuition_ok,
                        "difference": "; ".join(diff)})
    n = len(results)
    summary = {"programs_checked": n,
               "deadline_accuracy_%": round(100 * sum(x["deadline_ok"] for x in results) / n, 1) if n else None,
               "tuition_accuracy_%": round(100 * sum(x["tuition_ok"] for x in results) / n, 1) if n else None}
    return results, summary


def main(csv_path=CSV, db_path=DB, out=OUT):
    rows = [r for r in csv.DictReader(Path(csv_path).open(encoding="utf-8-sig")) if (r.get("program_id") or "").strip()]
    if not rows:
        sys.exit(f"No rows yet in {csv_path}. Fill in your second check of 20 programs first.")
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    db_rows = {r["id"]: r for r in con.execute("SELECT * FROM programs")}
    results, summary = compare(rows, db_rows)
    lines = ["# Data accuracy (second hand check of the official pages)", "",
             f"Programs checked: {summary['programs_checked']} (target 20)", "",
             f"- Deadline accuracy: {summary['deadline_accuracy_%']}%",
             f"- Tuition accuracy: {summary['tuition_accuracy_%']}%", "",
             "| program_id | deadline | tuition | difference |", "|---|---|---|---|"]
    for x in results:
        lines.append(f"| {x['program_id']} | {'ok' if x['deadline_ok'] else 'WRONG'} | "
                     f"{'ok' if x['tuition_ok'] else 'WRONG'} | {x['difference']} |")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:7]))
    print(f"Written: {out}")
    return summary


if __name__ == "__main__":
    main()
