"""Program tools: search_programs, get_program, calculate_study_budget, build_timeline, review_sop.

Everything that is a number or a decision rule is computed here, in code:
  * the full study budget (tuition, living, insurance, visa, fees, minus scholarship) in AZN
  * the safe / target / reach group (əlçatan / real / ambisiyalı)
  * the weekly plan counting back from deadlines
  * the measurable parts of the SOP review (word count, paragraphs, program mentions)
The model only explains these results.
"""
import json
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from tools.budget import MissingRateError, _d, _money, to_azn
from tools.db import (DEFAULT_RATES, ToolError, connect, deadline_status, is_stale,
                      parse_iso, today_or)

STALE_TEXT = ("Older than 6 months: check the official site before you rely on it. / "
              "6 aydan köhnədir: rəsmi saytda yoxlayın.")

# Grouping rule (a planning rule, not an official one; change the margins here if needed)
GPA_MARGIN = 0.3         # this much above the minimum = comfortable
LANGUAGE_MARGIN = 0.5    # IELTS bands above the minimum = comfortable
GPA_SCALE_MAX = 5.0      # a min_gpa above this is on another scale (e.g. 100) and is not compared
GROUP_LABELS = {"safe": "əlçatan", "target": "real", "reach": "ambisiyalı",
                "not_eligible": "uyğun deyil"}

PROGRAM_FIELDS = {"tuition_per_year": "tuition", "duration_months": "duration",
                  "deadline_text": "deadline", "min_gpa_text": "minimum GPA",
                  "language_requirements": "language requirements",
                  "required_documents": "required documents", "application_fee": "application fee",
                  "city": "city"}


# ---------------- helpers ----------------
def _load_rates(rates_path):
    f = Path(rates_path or DEFAULT_RATES)
    if not f.exists():
        raise ToolError("Exchange rates file is missing. Fill the Rates tab and run load_sheet.py.")
    return json.loads(f.read_text(encoding="utf-8"))


def _profile(con, user_id):
    if not user_id:
        return {}
    p = con.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
    return dict(p) if p else {}


def _card(row, today):
    status, days = deadline_status(row["next_deadline_date"], today)
    stale = is_stale(row["last_verified"], today)
    card = {
        "id": row["id"], "name": f"{row['program_name']}, {row['university']}",
        "university": row["university"], "program_name": row["program_name"],
        "country": row["country"], "city": row["city"], "field": row["field"], "degree": row["degree"],
        "min_gpa": row["min_gpa"], "min_language_score": row["min_language_score"],
        "language_requirements": row["language_requirements"],
        "tuition_per_year": row["tuition_per_year"], "tuition_currency": row["tuition_currency"],
        "duration_months": row["duration_months"],
        "deadline_text": row["deadline_text"], "next_deadline_date": row["next_deadline_date"],
        "deadline_status": status, "days_left": days,
        "source_url": row["source_url"], "last_verified": row["last_verified"],
        "stale_warning": stale,
        "not_stated_in_database": [label for col, label in PROGRAM_FIELDS.items()
                                   if row[col] in (None, "")],
    }
    if stale:
        card["stale_warning_text"] = STALE_TEXT
    return card


def _compare(student, minimum, margin, scale_max=None):
    if minimum is None or (scale_max is not None and minimum > scale_max):
        return "unknown"
    if student is None:
        return "no_score_yet"
    if student >= minimum + margin:
        return "comfortably_above"
    if student >= minimum:
        return "meets"
    if student >= minimum - margin:
        return "slightly_below"
    return "below"


def classify(gpa, language_score, min_gpa, min_language_score, budget_status):
    """safe / target / reach / not_eligible, with reasons. Pure function.

    * any requirement clearly below        -> not_eligible
    * slightly below, or no language score -> reach
    * both comfortably above               -> safe
    * otherwise                            -> target
    A program can only be safe if both requirements are known AND it fits the budget.
    """
    g = _compare(gpa, min_gpa, GPA_MARGIN, GPA_SCALE_MAX) if gpa is not None else (
        "unknown" if min_gpa is None else "no_score_yet")
    lang = _compare(language_score, min_language_score, LANGUAGE_MARGIN)
    reasons = [f"GPA: {g}", f"language: {lang}", f"budget: {budget_status}"]
    if "below" in (g, lang):
        group = "not_eligible"
    elif "slightly_below" in (g, lang) or "no_score_yet" in (g, lang):
        group = "reach"
    elif g == "comfortably_above" and lang == "comfortably_above":
        group = "safe"
    else:
        group = "target"
    if group == "safe" and budget_status != "within_budget":
        group = "target"
        reasons.append("not called safe: over budget or the budget could not be checked")
    if "unknown" in (g, lang):
        reasons.append("a requirement is not stated in the database: check source_url")
    return {"group": group, "group_az": GROUP_LABELS[group], "reasons": reasons}


# ---------------- full study budget ----------------
def study_cost_items(con, program, months, include_language_test):
    """Cost lines in their original currency, plus what is missing. Never guesses."""
    items, missing = [], []
    src, ver = program["source_url"], program["last_verified"]
    if program["tuition_per_year"] is None or (program["tuition_per_year"] and not program["tuition_currency"]):
        missing.append("tuition (not stated in the database)")
    elif program["tuition_per_year"] == 0:
        pass
    else:
        years = _d(months) / _d(12)
        items.append({"kind": "tuition", "label": f"Tuition ({months} months)",
                      "amount": float(_d(program["tuition_per_year"]) * years),
                      "currency": program["tuition_currency"], "source_url": src, "last_verified": ver})
    if program["application_fee"] not in (None, 0) and program["fee_currency"]:
        items.append({"kind": "application_fee", "label": "Application fee",
                      "amount": program["application_fee"], "currency": program["fee_currency"],
                      "source_url": src, "last_verified": ver})
    city = program["city"]
    living = con.execute("SELECT * FROM living_costs WHERE lower(city) = lower(?)", (city or "",)).fetchone()
    if living is None:
        missing.append(f"living cost for {city or 'this city'} (add it to the Living_Costs tab)")
    else:
        items.append({"kind": "living", "label": f"Living costs in {city} ({months} months)",
                      "amount": float(_d(living["monthly_cost"]) * _d(months)), "currency": living["currency"],
                      "source_url": living["source_url"], "last_verified": living["last_verified"]})
    rows = con.execute("SELECT * FROM country_costs WHERE lower(country) = lower(?)",
                       (program["country"],)).fetchall()
    kinds = {r["kind"] for r in rows}
    for r in rows:
        amount = _d(r["amount"]) * (_d(months) if r["kind"] == "health_insurance_monthly" else 1)
        label = r["label"] + (f" ({months} months)" if r["kind"] == "health_insurance_monthly" else "")
        items.append({"kind": r["kind"], "label": label, "amount": float(amount), "currency": r["currency"],
                      "source_url": r["source_url"], "last_verified": r["last_verified"]})
    for k, text in (("visa_fee", "visa fee"), ("health_insurance_monthly", "health insurance")):
        if k not in kinds:
            missing.append(f"{text} for {program['country']} (add it to the Country_Costs tab)")
    if include_language_test:
        test = con.execute("SELECT * FROM cost_items WHERE kind = 'ielts' AND application_id IS NULL").fetchone()
        if test is None:
            missing.append("IELTS fee (add a shared ielts row to Cost_Items)")
        else:
            items.append({"kind": "ielts", "label": test["label"], "amount": test["amount"],
                          "currency": test["currency"], "source_url": test["source_url"],
                          "last_verified": test["last_verified"]})
    return items, missing


def compute_study_budget(items, rates, today, covered_by_scholarship=(), scholarship_amount=None,
                         scholarship_currency=None, available_azn=None):
    """Pure function: converts to AZN, subtracts the scholarship, compares with the student's budget."""
    breakdown, total, covered = [], Decimal(0), Decimal(0)
    covered_kinds = {k.lower() for k in covered_by_scholarship or ()}
    for it in items:
        azn = to_azn(it["amount"], it["currency"], rates)
        total += azn
        if it["kind"] in covered_kinds:
            covered += azn
        breakdown.append({**{k: it[k] for k in ("kind", "label", "currency", "source_url", "last_verified")},
                          "original_amount": round(float(it["amount"]), 2), "amount_azn": _money(azn),
                          "covered_by_scholarship": it["kind"] in covered_kinds,
                          "stale_warning": is_stale(it.get("last_verified"), today)})
    reduction = covered
    if scholarship_amount:
        if not scholarship_currency:
            raise ToolError("scholarship_currency is needed with scholarship_amount.")
        reduction += to_azn(scholarship_amount, scholarship_currency.upper(), rates)
    reduction = min(reduction, total)
    after = total - reduction
    result = {"total_azn": _money(total), "scholarship_reduction_azn": _money(reduction),
              "total_after_scholarship_azn": _money(after), "breakdown": breakdown,
              "rates_used": {c: rates[c] for c in {b["currency"] for b in breakdown} if c != "AZN"}}
    if available_azn is None:
        result["budget_status"] = "unknown_student_budget"
    else:
        gap = after - _d(available_azn)
        result.update({"student_budget_azn": _money(_d(available_azn)),
                       "budget_status": "within_budget" if gap <= 0 else "over_budget",
                       "shortfall_azn": _money(max(Decimal(0), gap))})
    return result


def _student_budget(profile):
    return profile.get("study_budget_azn")


def _budget_for(con, program, profile, rates_json, today, months=None, **scholarship):
    months = int(months or program["duration_months"] or 0)
    if months <= 0:
        return {"budget_status": "unknown_cost", "missing_costs": ["program duration (duration_months)"]}
    items, missing = study_cost_items(con, program, months,
                                      include_language_test=profile.get("language_score") is None and bool(profile))
    try:
        res = compute_study_budget(items, rates_json["rates"], today,
                                   available_azn=_student_budget(profile), **scholarship)
    except MissingRateError as e:
        raise ToolError(f"{e}. Add this currency to the Rates tab.") from e
    res.update({"months": months, "missing_costs": missing, "complete": not missing,
                "exchange_rate_date": rates_json.get("date")})
    if missing and res["budget_status"] == "within_budget":
        res["budget_status"] = "unknown_cost"     # cannot say "fits" while costs are missing
    return res


# ---------------- tools ----------------
def search_programs(user_id=None, country=None, field=None, city=None, degree=None, query=None,
                    what_if_gpa=None, what_if_language_score=None, include_not_eligible=False,
                    db_path=None, rates_path=None, today=None, embedder=None):
    """Find programs and group them safe / target / reach for this student, in code."""
    today = today_or(today)
    con = connect(db_path)
    profile = _profile(con, user_id)
    gpa = float(what_if_gpa) if what_if_gpa is not None else profile.get("gpa")
    lang = float(what_if_language_score) if what_if_language_score is not None else profile.get("language_score")
    what_if = what_if_gpa is not None or what_if_language_score is not None
    budget_profile = dict(profile, language_score=lang) if profile else {}
    rates = _load_rates(rates_path)
    rows = con.execute("SELECT * FROM programs").fetchall()
    out = []
    for r in rows:
        if country and country.lower() not in (r["country"] or "").lower():
            continue
        if city and city.lower() not in (r["city"] or "").lower():
            continue
        if field and field.lower() not in (r["field"] or "").lower() \
                and field.lower() not in (r["program_name"] or "").lower():
            continue
        if degree and degree.lower() not in (r["degree"] or "").lower():
            continue
        card = _card(r, today)
        try:
            budget = _budget_for(con, r, budget_profile, rates, today)
        except ToolError as e:                # e.g. a missing exchange rate: report, do not hide the program
            budget = {"budget_status": "unknown_cost", "missing_costs": [str(e)]}
        card["estimated_total_azn"] = budget.get("total_azn")
        card["budget_status"] = budget["budget_status"]
        card["missing_costs"] = budget.get("missing_costs", [])
        card.update(classify(gpa, lang, r["min_gpa"], r["min_language_score"], budget["budget_status"]))
        if card["group"] == "not_eligible" and not include_not_eligible:
            continue
        out.append(card)
    if query and out:
        out = _rank(query, out, embedder)
    order = {"safe": 0, "target": 1, "reach": 2, "not_eligible": 3}
    if not query:
        out.sort(key=lambda c: (order[c["group"]], c["next_deadline_date"] or "9999"))
    groups = {g: [c["id"] for c in out if c["group"] == g] for g in order}
    note = ("Groups are computed in code from GPA, language score and budget. A program over the "
            "student's budget is never 'safe'. Show source_url and last_verified with every fact.")
    if what_if:
        note = (f"WHAT-IF: computed with gpa={gpa}, language_score={lang}. The profile was NOT changed. " + note)
    if not out:
        note = "No program matches these filters. Remove one filter or say nothing matched. " + note
    return {"count": len(out), "student_values_used": {"gpa": gpa, "language_score": lang,
            "study_budget_azn": _student_budget(profile)}, "groups": groups, "results": out, "note": note}


def _rank(query, cards, embedder=None):
    """Rank by meaning (multilingual embeddings); falls back to word overlap if no model is available."""
    texts = [" ".join(str(c[k] or "") for k in ("program_name", "field", "university", "city", "country"))
             for c in cards]
    try:
        if embedder is None:
            from tools.guidance import E5Embedder
            embedder = E5Embedder()
        docs = embedder.embed_documents(texts)
        q = embedder.embed_query(query)
        scores = [sum(a * b for a, b in zip(q, d)) for d in docs]
    except Exception:
        words = set(re.findall(r"\w+", query.lower()))
        scores = [len(words & set(re.findall(r"\w+", t.lower()))) for t in texts]
    for c, s in zip(cards, scores):
        c["relevance"] = round(float(s), 3)
    return sorted(cards, key=lambda c: -c["relevance"])


def get_program(program_id, db_path=None, today=None):
    today = today_or(today)
    try:
        pid = int(program_id)
    except (TypeError, ValueError):
        raise ToolError("program_id must be a whole number.")
    con = connect(db_path)
    r = con.execute("SELECT * FROM programs WHERE id = ?", (pid,)).fetchone()
    if r is None:
        raise ToolError(f"Program id {pid} is not in the database. Use search_programs to find valid ids.")
    card = _card(r, today)
    card.update({"min_gpa_text": r["min_gpa_text"], "required_documents": r["required_documents"],
                 "application_fee": r["application_fee"], "fee_currency": r["fee_currency"],
                 "notes": r["notes"],
                 "advice": "Missing values: tell the student and point to source_url. Never guess them."})
    return card


def calculate_study_budget(program_id, user_id=None, months=None, covered_by_scholarship=None,
                           scholarship_amount=None, scholarship_currency=None,
                           db_path=None, rates_path=None, today=None):
    """Full cost of studying in one program, in AZN, computed in code."""
    today = today_or(today)
    con = connect(db_path)
    try:
        pid = int(program_id)
    except (TypeError, ValueError):
        raise ToolError("program_id must be a whole number.")
    r = con.execute("SELECT * FROM programs WHERE id = ?", (pid,)).fetchone()
    if r is None:
        raise ToolError(f"Program id {pid} is not in the database.")
    allowed = {"tuition", "living", "health_insurance_monthly", "visa_fee", "residence_permit_fee",
               "application_fee", "other_one_time"}
    bad = [k for k in (covered_by_scholarship or []) if k not in allowed]
    if bad:
        raise ToolError(f"Unknown cost kind(s) {bad}. Allowed: {sorted(allowed)}.")
    profile = _profile(con, user_id)
    res = _budget_for(con, r, profile, _load_rates(rates_path), today, months=months,
                      covered_by_scholarship=covered_by_scholarship or (),
                      scholarship_amount=scholarship_amount, scholarship_currency=scholarship_currency)
    res.update({"program_id": pid, "program": f"{r['program_name']}, {r['university']}",
                "note": ("All numbers are computed in code. Only mark costs as covered by a scholarship "
                         "if the scholarship's own record says so. If missing_costs is not empty, the "
                         "total is incomplete: say so.")})
    return res


# weeks before the deadline -> task (a general planning template, not an official rule)
TIMELINE_TEMPLATE = [
    (16, "language_test", "Book and take the IELTS/TOEFL test (no score in your profile yet)"),
    (12, "references", "Ask two referees for recommendation letters"),
    (10, "sop_draft", "Write the first draft of your motivation letter (SOP)"),
    (8, "translations", "Order translation and notarisation of your diploma and transcript"),
    (6, "sop_review", "Get feedback on your SOP and revise it"),
    (4, "documents", "Collect all required documents"),
    (2, "submit", "Submit the application (two weeks before the deadline, as a safety margin)"),
    (0, "deadline", "Official deadline"),
]


def build_timeline(user_id, db_path=None, today=None):
    """Weekly plan counting back from every exact upcoming deadline of chosen programs and scholarships."""
    today = today_or(today)
    con = connect(db_path)
    profile = _profile(con, user_id)
    if not profile:
        raise ToolError("No profile found for this student yet. Ask for their details first.")
    targets = []
    for r in con.execute("SELECT p.* FROM chosen_programs c JOIN programs p ON p.id = c.program_id "
                         "WHERE c.user_id = ?", (user_id,)):
        targets.append(("program", r["id"], f"{r['program_name']} ({r['university']})", r))
    for r in con.execute("SELECT s.* FROM chosen_applications c JOIN scholarships s ON s.id = c.scholarship_id "
                         "WHERE c.user_id = ?", (user_id,)):
        targets.append(("scholarship", r["id"], r["name"], r))
    done = {t["task"].lower() for t in con.execute("SELECT task FROM completed_tasks WHERE user_id = ?", (user_id,))}
    tasks, without_date, closed = [], [], []
    for kind, tid, name, r in targets:
        status, _ = deadline_status(r["next_deadline_date"], today)
        if status == "no_fixed_date":
            without_date.append({"type": kind, "id": tid, "name": name, "deadline_text": r["deadline_text"],
                                 "source_url": r["source_url"]})
            continue
        if status == "closed":
            closed.append({"type": kind, "id": tid, "name": name, "deadline": r["next_deadline_date"]})
            continue
        deadline = parse_iso(r["next_deadline_date"])
        for weeks, key, text in TIMELINE_TEMPLATE:
            if key == "language_test" and profile.get("language_score") is not None:
                continue
            if key == "documents" and r["required_documents"]:
                text = f"Collect all required documents: {r['required_documents']}"
            due = deadline - timedelta(weeks=weeks)
            if text.lower() in done:
                continue
            tasks.append({"due": due.isoformat(), "late": due < today, "for": name, "type": kind, "id": tid,
                          "task": text, "deadline": deadline.isoformat(), "source_url": r["source_url"]})
    tasks.sort(key=lambda t: (t["due"], t["for"]))
    week_end = today + timedelta(days=6)
    this_week = [t for t in tasks if t["late"] or parse_iso(t["due"]) <= week_end]
    weeks = {}
    for t in tasks:
        d = max(parse_iso(t["due"]), today)
        monday = d - timedelta(days=d.weekday())
        weeks.setdefault(monday.isoformat(), []).append(t)
    return {"today": today.isoformat(), "do_this_week": this_week,
            "weekly_plan": [{"week_starting": w, "tasks": ts} for w, ts in sorted(weeks.items())],
            "no_fixed_date": without_date, "closed": closed,
            "note": ("Task dates are a general planning template counted back from the real deadline; "
                     "only the deadline itself comes from the database. 'late' = the planned date has "
                     "passed, so do it now.")}


GENERIC_PHRASES = ["since childhood", "since i was a child", "passionate", "dream", "always wanted",
                   "uşaqlıqdan", "xəyal", "arzum"]


def review_sop(text, program_id=None, word_limit=None, db_path=None):
    """Measurable SOP checks in code. The model adds feedback; it never rewrites the letter."""
    if not text or len(text.split()) < 30:
        raise ToolError("Paste the full draft of the motivation letter (at least 30 words).")
    words = re.findall(r"\w+", text)
    paragraphs = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    lower = text.lower()
    checks = {"word_count": len(words), "paragraphs": len(paragraphs)}
    scores = {}
    scores["structure"] = 2 if len(paragraphs) >= 4 else 1 if len(paragraphs) >= 2 else 0
    numbers = len(re.findall(r"\d", text))
    generic = [g for g in GENERIC_PHRASES if g in lower]
    checks.update({"digits_found": numbers, "generic_phrases_found": generic})
    scores["specificity"] = max(0, min(2, (1 if numbers >= 2 else 0) + (1 if not generic else 0)))
    if word_limit:
        limit = int(word_limit)
        checks["word_limit"] = limit
        checks["within_word_limit"] = len(words) <= limit
        scores["word_limit"] = 2 if len(words) <= limit else 0
    else:
        checks["within_word_limit"] = None
        scores["word_limit"] = None
    if program_id is not None:
        con = connect(db_path)
        r = con.execute("SELECT university, program_name, field FROM programs WHERE id = ?",
                        (int(program_id),)).fetchone()
        if r is None:
            raise ToolError(f"Program id {program_id} is not in the database.")
        mentions = {k: bool(r[k]) and r[k].lower() in lower for k in ("university", "program_name")}
        checks["mentions"] = mentions
        scores["program_fit"] = sum(mentions.values())
    else:
        scores["program_fit"] = None
    known = [s for s in scores.values() if s is not None]
    return {"checks": checks, "scores_0_to_2": scores,
            "score_total": f"{sum(known)}/{2 * len(known)}",
            "instructions": ("Give feedback per criterion (structure, specificity, program fit, word limit), "
                             "quoting the student's own sentences. Suggest what to improve. NEVER write new "
                             "sentences or paragraphs for the student to submit.")}
