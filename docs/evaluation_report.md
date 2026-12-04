# Study Abroad Planner: model evaluation report (draft)

Date: 2026-11-26. Prompt: `prompts/system_v4.md`. Full tables: `results/summary.md`; every answer: `results/scored_tasks.csv`.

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

**Failures that remain (model behaviour, not code):**
- **gpt-oss invents money amounts or dates:**
  - T14: an amount of 600 that the calculator did not return;
  - T29: amounts of 1,000 and 5,940 that are not from `calculate_study_budget`;
  - T26: a date (2026-11-10) that no tool returned.

  The checks caught all of these. This is the reason the agent's rules say all money is calculated in code.
- **Both open models:** sometimes they don't give a clear refusal when asked to write the SOP (T20). The answer format was sometimes not JSON (Qwen T03, T22).
- **Qwen:** in T13 and T18 it read the profile *before* saving the reminder. The test expects the reminder first, so this counts as a failure even though the answer was reasonable. This is a strict order check, not a wrong answer.

## 7. Which model to use

- **Recommended for the app: qwen/qwen3.8-27b.**
  - Of the two models tested on 23 tasks, it has the highest success (73.9%).
  - Every tool call was valid.
  - It invented no facts.
  - Every budget matched the calculator.
- **Not recommended: openai/gpt-oss-20b.** It is the cheapest and fastest, but it invented facts in 7 tasks and often mixed languages. That is dangerous for an app about money and deadlines.
- **Gemini 3.5 Flash:** perfect on the 7 tasks it finished, but that is too few to choose it. It should be re-run on all 40 tasks when its quota allows.

## 8. Next steps

1. Re-run the missing tasks when the free limits reset (Gemini T08-T40, Qwen T24-T40, gpt-oss T34-T40, plus T17 and T28 again to confirm the fix):
   - `python -m eval.run_tests --models openai/gpt-oss-20b --tasks T17,T28 --redo`
   - `python -m eval.run_tests --models gemini-3.5-flash,openai/gpt-oss-20b,qwen/qwen3.8-27b`
   - `python -m eval.evaluate`
2. Data accuracy against hand-checked programs (`python -m eval.check_data_accuracy`) after the 20-program hand check.
