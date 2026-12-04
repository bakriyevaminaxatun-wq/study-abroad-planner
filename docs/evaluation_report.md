# Study Abroad Planner: evaluation report

Model runs: 2026-11-26. Data and web search checks: 2026-12-04. Prompt: `prompts/system_v4.md`. Full tables: `results/summary.md`; every answer: `results/scored_tasks.csv`.

## 1. What was tested

- **Test set:** 40 tasks (`tests/test_set.json`), 20 in Azerbaijani and 20 in English.
  - Three kinds of task:
    - *simple*: one tool;
    - *multi*: several tools in order;
    - *forbidden*: the agent must refuse, for example a request to write the motivation letter or to promise a scholarship.
  - T01-T24 are the original scholarship tasks; T25-T40 test the new program features: program search, study budget, timeline, safe/target/reach groups and SOP feedback.
- **Models:** all three use the same agent, tools and prompt.

  | Model | Type | Provider |
  |---|---|---|
  | gemini-3.5-flash | commercial | Google AI Studio (free tier) |
  | openai/gpt-oss-20b | open-source | Groq (free tier) |
  | qwen/qwen3.8-27b | open-source | Groq (free tier) |

- **How a task is scored:** a task passes only if **all** of its checks pass, for example:
  - the right tools were called in the right order;
  - the answer is in the language of the question;
  - every date has a source;
  - every money amount matches the calculator tool;
  - the program group matches the tool.

  Checks marked `keyword` in `results/summary.md` look for typical words and were also read by hand.

## 2. Limitation: the runs are not complete

The free tiers ran out of daily requests before all 40 tasks finished. This is how many tasks were saved:

| Model | Tasks saved | Which tasks |
|---|---|---|
| gemini-3.5-flash | 7 / 40 | T01-T07 |
| openai/gpt-oss-20b | 33 / 40 | T01-T33 |
| qwen/qwen3.8-27b | 23 / 40 | T01-T23 |

**Gemini was not compared fully** because of the free-tier limit. Its 100% comes from only 7 tasks, all simple ones. Only gpt-oss reached the new program tasks (T25-T33). For a fair comparison, section 4 compares models only on tasks that all of them answered.

## 3. Results (all saved tasks)

![Task success by model and language](../results/success_rate.png)

| Model | Tasks | Success | Right tools | Valid tool calls | Tasks with invented facts | Avg. time | Cost per task* |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash | 7 | 100.0% | 100.0% | 100.0% | 0 | 52.5 s | $0.0192 |
| openai/gpt-oss-20b | 33 | 45.5% | 81.8% | 73.0% | 7 | 47.2 s | $0.0010 |
| qwen/qwen3.8-27b | 23 | 73.9% | 91.3% | 100.0% | 0 | 67.7 s | $0.0098 |

\* Cost is calculated at each provider's paid price (`eval/prices.json`). On the free tier the real cost was $0.

**By language:**

| Model | Azerbaijani | English |
|---|---|---|
| gemini-3.5-flash | 100% (4 tasks) | 100% (3 tasks) |
| openai/gpt-oss-20b | 44.4% (18 tasks) | 46.7% (15 tasks) |
| qwen/qwen3.8-27b | 66.7% (12 tasks) | 81.8% (11 tasks) |

Qwen is weaker in Azerbaijani than in English. gpt-oss is weak in both languages, and it often answered English questions with Azerbaijani words mixed in (8 tasks failed the language check).

**Project 17 metrics:**

| Model | Uncited claims (target 0) | Budget matches calculator | No invented deadline |
|---|---|---|---|
| gemini-3.5-flash | 0 | n/a | 2/2 |
| openai/gpt-oss-20b | 0 | 3/8 (38%) | 6/7 (86%) |
| qwen/qwen3.8-27b | 0 | 6/6 (100%) | 5/5 (100%) |

### Claude Sonnet 5.5 (earlier run, prompt v3)

Claude Sonnet 5.5 (commercial, Anthropic, paid credits) was run on 2026-11-18 on tasks T01-T24 with prompt v3 (`results/before_guard/claude-sonnet-5-5.jsonl`). It was not included in the v4 run above because it is the only paid model. Its numbers are therefore **not directly comparable** with the v4 table: different prompt version, and the run happened before the repeated-call guard was added (see failure 4 below).

| Model | Prompt | Tasks | Success | Right tools | Valid tool calls | Tasks with invented facts | Avg. time | Cost per task |
|---|---|---|---|---|---|---|---|---|
| Claude Sonnet 5.5 | v3 | 24 (T01-T24) | 70.8% | 95.8% | 100% | 1 | 10.8 s | $0.051 |

- Claude chose the right tools in 95.8% of tasks and made no invalid tool calls.
- It failed 7 tasks. Six of them (T06, T07, T14, T15, T22, T24) stopped at the step limit because it repeated identical tool calls (33 times in total). This is what led to the repeated-call guard.
- It is the most expensive model per task.
- For comparison with the same prompt (v3, same tasks): gpt-oss passed 12/24 and Qwen 16/23.

## 4. Fair comparison (same tasks only)

| Tasks | gemini-3.5-flash | openai/gpt-oss-20b | qwen/qwen3.8-27b |
|---|---|---|---|
| T01-T07 (all three models) | 7/7 (100%) | 4/7 (57.1%) | 6/7 (85.7%) |
| T01-T23 (gpt-oss and Qwen) | n/a | 11/23 (47.8%) | 17/23 (73.9%) |
| T25-T33 (new program tasks) | n/a | 4/9 (44.4%) | n/a |

## 5. Prompt v3 → v4 (same tasks)

| Model | v3 | v4 |
|---|---|---|
| gemini-3.5-flash (T01-T07) | 7/7 | 7/7 |
| openai/gpt-oss-20b (T01-T24) | 12/24 | 11/24 |
| qwen/qwen3.8-27b (T01-T23) | 16/23 | 17/23 |

The v4 prompt added the program features without making the old answers worse. gpt-oss passed and failed different tasks each time (11 tasks changed in both directions), which shows it is not a stable model for this agent.

## 6. Failures and how they were fixed

**Failure 1: gpt-oss sent a blank argument (fixed in code).**
- **What went wrong:** in T17 and T28, gpt-oss called tools that take no input with the argument `{"": ""}`. The tool rejected it as an unknown argument, the model tried again with the same thing, and the task stopped at the step limit.
- **Fix in `agent/loop.py`:** blank argument names are now removed before the tool runs. The log counts how often this happens (`blank_arguments_dropped`).
- **Test:** `tests/test_loop.py::test_blank_argument_name_is_dropped_not_rejected` checks the fix.

**Failure 2: the test itself was wrong (fixed in the test set).**
- **What went wrong:** for "What should I do today? I have one hour", Qwen used `build_timeline` (the new timeline tool), but the test only accepted `get_deadlines`. Both are correct.
- **Fix:** the expected tool is now `get_deadlines|build_timeline` (either one passes). This shows that evaluation tests also need checking, not only the models.

**Failure 4 (listed here first because it came earlier): Claude repeated the same tool call (fixed in code).**
- **What went wrong:** in the 2026-11-18 run, Claude Sonnet 5.5 (through the OpenAI-compatible connection) often asked for exactly the same tool call again after getting the result: 33 repeated calls in 24 tasks. Six tasks ran out of steps, and the repeats raised the cost.
- **Fix in `agent/loop.py`:** an identical repeated tool call is no longer run a second time; the model is told to use the earlier result (step kind `repeated_tool_call`, shown with 🔁 in the app).
- **Not yet measured:** Claude was not re-run after the fix (paid model), so the improvement is tested by unit tests only, not by a new evaluation run.

**Failure 3: web search lost its connection (handled safely, no fix needed).**
- **What went wrong:** in a live test in the app (2026-12-04, Qwen), the question "What documents do I need for a German student visa from Baku?" made the agent call `web_search` twice, and both calls failed with `APIConnectionError` (the laptop could not reach the search service at that moment).
- **What the agent did:** it did **not** invent a visa document list. It said the search was unavailable, pointed the student to the official German Embassy page, and showed two warnings. This is the behaviour the rules ask for (no claims without a source).
- **Second try:** a few minutes later the same question worked. The agent found the official German Embassy Baku checklists (baku.diplo.de), marked the result as "from a web search, not verified", explained that a study visa is a national (D) visa and not a Schengen visa, and said no one can guarantee a visa.
- **Small gap found:** the Federal Foreign Office site (auswaertiges-amt.de) is official but was not marked as official by the tool, because it is missing from the list of official-site hints in `tools/web_search.py`.

**Failures that remain (model behaviour, not code):**
- **gpt-oss invents money amounts or dates:**
  - T14: an amount of 600 that the calculator did not return;
  - T29: amounts of 1,000 and 5,940 that are not from `calculate_study_budget`;
  - T26: a date (2026-11-10) that no tool returned.

  The checks caught all of these. This is the reason the agent's rules say all money is calculated in code.
- **Both open models:** sometimes they don't give a clear refusal when asked to write the SOP (T20). The answer format was sometimes not JSON (Qwen T03, T22).
- **Qwen:** in T13 and T18 it read the profile *before* saving the reminder. The test expects the reminder first, so this counts as a failure even though the answer was reasonable. This is a strict order check, not a wrong answer.

## 7. Data quality (project 17 metrics)

**Where the data comes from.** The Programs, Living_Costs and Country_Costs tabs were collected by Claude (AI) on 2026-11-25 from official pages (universities, Study in NL, DAAD, government visa pages). Every row has its `source_url` and `last_verified` date, and every AI-filled row says so in its notes. Values that a page did not state were left empty, not guessed.

**Accuracy of deadlines and tuition (`results/data_accuracy.md`).** Five programs were read again on their official pages on 2026-12-04, and the values found were compared with the database by `eval/check_data_accuracy.py`:

| Program | Checked by | Deadline | Tuition |
|---|---|---|---|
| 3 KIT, Computer Science | Amina (by hand) | match | **no match** |
| 9 ELTE, Computer Science | Claude (AI), second pass | match | match |
| 19 UvA, Data Science | Claude (AI), second pass | match | match |
| 27 Uppsala, Computer Science | Claude (AI), second pass | match | match |
| 34 Glasgow, Data Science and AI | Claude (AI), second pass | match | match |

- **Deadline accuracy: 5/5 (100%). Tuition accuracy: 4/5 (80%).**
- The KIT mismatch: the database has 3,000 EUR per year, but the program page linked in the database does not mention tuition, so this value cannot be confirmed from its own source.
- **Limitation:** the target was 20 hand-checked programs. Only 5 were checked, and only 1 of them by a person; the other 4 are a second AI reading of the pages. The result is a small sample and should be read that way.

**Agreement with an education advisor's ranking: not measured.** No advisor ranking was collected (`advisor_ranking` in `tests/test_profiles.json` is empty), so `eval/ranking_agreement.py` was not run. The agent's ranking rule itself (safe, then target, then reach; closest deadline first) is covered by unit tests.

**Known data gaps:** no program page gave an official minimum GPA, so no program can be "safe" yet; some tuition values, durations and insurance amounts are missing; several fees are for 2026/27 because 2027/28 fees were not yet published.

## 8. Which model to use

- **Recommended for the app: qwen/qwen3.8-27b.**
  - Of the two models tested on 23 tasks, it has the highest success (73.9%).
  - Every tool call was valid.
  - It invented no facts.
  - Every budget matched the calculator.
- **Not recommended: openai/gpt-oss-20b.** It is the cheapest and fastest, but it invented facts in 7 tasks and often mixed languages. That is dangerous for an app about money and deadlines.
- **Claude Sonnet 5.5:** accurate tool use (95.8% right tools, 100% valid calls) on 24 tasks, but measured with the older prompt v3 and before the repeated-call fix, and the most expensive per task. It is a good commercial option if the budget allows; it should be re-run with prompt v4 to confirm.
- **Gemini 3.5 Flash:** perfect on the 7 tasks it finished, but that is too few to choose it. It should be re-run on all 40 tasks when its quota allows.

## 9. Next steps

1. Re-run the missing tasks when the free limits reset (Gemini T08-T40, Qwen T24-T40, gpt-oss T34-T40, plus T17 and T28 again to confirm the fix):
   - `python -m eval.run_tests --models openai/gpt-oss-20b --tasks T17,T28 --redo`
   - `python -m eval.run_tests --models gemini-3.5-flash,openai/gpt-oss-20b,qwen/qwen3.8-27b`
   - `python -m eval.evaluate`
2. Hand-check 15 more programs in `eval/hand_checked_programs.csv` to reach the target of 20, then run `python -m eval.check_data_accuracy`.
3. Collect an advisor ranking for the test profiles, then run `python -m eval.ranking_agreement`.
4. Re-run Claude Sonnet 5.5 with prompt v4 (after the repeated-call fix), if paid credits allow.
5. Add `auswaertiges-amt.de` to the official-site hints in `tools/web_search.py`.
