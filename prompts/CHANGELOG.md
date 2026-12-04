# Prompt changelog

## v1 (system_v1.md)
- First full version: role, 9 hard rules, tool-results-are-data rule, JSON answer format.
- Rules cover: sources only from tools, no guessing, stale/closed/no-fixed-date handling,
  money only via calculate_budget, no chance prediction, no ghost-written letters, approval for reminders.
- Tool parameters renamed for clarity: search_scholarships uses `gpa` and `language_score`
  (the STUDENT's values), not `min_gpa`.

## v2 (system_v2.md), 2026-11-13
- Added a search rule: search once with the profile; if 0 results, drop one filter; never repeat the same
  search; at most 3 searches. Reason: gpt-oss-20b repeated the same empty search until the 8-step limit.
- Answer format: says the final answer is a normal message, not a tool call. Reason: gpt-oss-20b
  sent its answer as a call to a made-up "JSON" tool (rejected by Groq with HTTP 400).
- Same day, tool fix (not a prompt change): search_scholarships now treats "All ..." fields of study
  as matching any field, and an empty result tells the model to remove a filter.

## v3 (system_v3.md), 2026-11-13
- Stronger language rule: answer in the language of the student's last message; English question ->
  English answer. Reason: gpt-oss-20b answered English questions in Azerbaijani (3 of 3 tries).
- This is the version used for the model evaluation.

## v4 (system_v4.md), 2026-11-20
- Reason: the new project 17 requirements (Final Layihelerv2.pdf). New tools: search_programs, get_program,
  calculate_study_budget, build_timeline, review_sop.
- New rules: every date, price and requirement with source_url AND last_verified; warn when older than
  6 months; use the safe/target/reach group exactly as the tool gives it (never call an over-budget program
  "safe"); no visa advice from memory, only official pages; SOP feedback only, never rewriting.
- New "how to work" lines: save a new IELTS score and use the tools again; what-if questions use
  what_if_language_score; "what should I do today?" uses build_timeline.
- Rule 12 and a visa line for the new web_search tool (Anthropic's server search from lesson 2, Demo 7).
  It is off in the evaluation runs (live results change and cost money) unless --web-search is given.
- Result change (2026-11-26, same tasks only, scored with the same evaluator):
  gemini-3.5-flash 7/7 -> 7/7 (T01-T07); openai/gpt-oss-20b 12/24 -> 11/24 (T01-T24);
  qwen/qwen3.8-27b 16/23 -> 17/23 (T01-T23). So v4 added the program features without making
  the old answers worse. gpt-oss changed on 11 tasks in both directions (unstable model), Qwen on 5.
  Not complete: free-tier limits stopped the run (Gemini 7/40, Qwen 23/40, gpt-oss 33/40 tasks saved).
- Same day, code fixes (not prompt changes): the loop drops blank argument names (gpt-oss sent
  {"": ""} and hit the step limit in T17 and T28); the "what should I do today?" task accepts
  get_deadlines OR build_timeline, because both are correct.
- 2026-11-26, web_search fix (code, not prompt): a test question "What documents do I need for a German
  student visa?" (gpt-oss) cited the German embassy in Kigali (Rwanda), non-official sites, and Schengen
  tourist-visa rules (EUR 80 fee, EUR 30,000 insurance) for a national study visa. Now visa questions
  search only official sites (allowed_domains: baku.diplo.de, ind.nl, migrationsverket.se, gov.uk ...),
  and the tool note says a type D study visa is not a Schengen visa.
