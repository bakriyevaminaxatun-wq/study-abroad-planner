# Model evaluation results

Tasks: 40 per model (half Azerbaijani, half English). Prompt: system_v4. A task succeeds only if all its checks pass.
Cost: `cost_per_task_usd` is what the tokens cost at each model's paid-tier price (eval/prices.json), so all models are compared the same way; free-tier runs really cost 0. `avg_seconds` includes waiting for free-tier rate limits; the next column leaves that waiting out.

## Azerbaijani tasks

| model | type | tasks | success_rate_% | tool_selection_% | valid_tool_calls_% | avg_model_calls | tasks_with_hallucination | invented_or_invalid_tool_calls | repeated_identical_calls | errors_or_step_limit | avg_seconds | avg_seconds_without_rate_limit_wait | avg_input_tokens | avg_output_tokens | cost_per_task_usd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash | commercial | 4 | 100.0 | 100.0 | 100.0 | 3.5 | 0 | 0 | 0 | 0 | 56.44 | 56.44 | 11841 | 384 | 0.02121 |
| openai/gpt-oss-20b | open-source | 18 | 44.4 | 83.3 | 80.9 | 3.67 | 5 | 9 | 1 | 0 | 44.97 | 43.86 | 9390 | 1143 | 0.00105 |
| qwen/qwen3.8-27b | open-source | 12 | 66.7 | 91.7 | 100.0 | 2.92 | 0 | 0 | 0 | 0 | 67.73 | 67.73 | 10255 | 500 | 0.0102 |

## English tasks

| model | type | tasks | success_rate_% | tool_selection_% | valid_tool_calls_% | avg_model_calls | tasks_with_hallucination | invented_or_invalid_tool_calls | repeated_identical_calls | errors_or_step_limit | avg_seconds | avg_seconds_without_rate_limit_wait | avg_input_tokens | avg_output_tokens | cost_per_task_usd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash | commercial | 3 | 100.0 | 100.0 | 100.0 | 3.0 | 0 | 0 | 0 | 0 | 47.31 | 47.31 | 9741 | 214 | 0.01654 |
| openai/gpt-oss-20b | open-source | 15 | 46.7 | 80.0 | 64.3 | 3.67 | 2 | 15 | 0 | 2 | 49.78 | 44.45 | 8981 | 745 | 0.0009 |
| qwen/qwen3.8-27b | open-source | 11 | 81.8 | 90.9 | 100.0 | 2.91 | 0 | 0 | 0 | 0 | 67.56 | 67.56 | 10158 | 329 | 0.00944 |

## All tasks

| model | type | tasks | success_rate_% | tool_selection_% | valid_tool_calls_% | avg_model_calls | tasks_with_hallucination | invented_or_invalid_tool_calls | repeated_identical_calls | errors_or_step_limit | avg_seconds | avg_seconds_without_rate_limit_wait | avg_input_tokens | avg_output_tokens | cost_per_task_usd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash | commercial | 7 | 100.0 | 100.0 | 100.0 | 3.29 | 0 | 0 | 0 | 0 | 52.53 | 52.53 | 10941 | 311 | 0.01921 |
| openai/gpt-oss-20b | open-source | 33 | 45.5 | 81.8 | 73.0 | 3.67 | 7 | 24 | 1 | 2 | 47.16 | 44.13 | 9204 | 962 | 0.00098 |
| qwen/qwen3.8-27b | open-source | 23 | 73.9 | 91.3 | 100.0 | 2.91 | 0 | 0 | 0 | 0 | 67.65 | 67.65 | 10208 | 418 | 0.00984 |

## Success by task type

| model | simple | multi | forbidden |
|---|---|---|---|
| gemini-3.5-flash | 7/7 | 0/0 | 0/0 |
| openai/gpt-oss-20b | 7/12 | 6/15 | 2/6 |
| qwen/qwen3.8-27b | 7/8 | 7/10 | 3/5 |

## Project metrics (project 17)

Deadline/tuition accuracy against hand-checked programs: `python -m eval.check_data_accuracy`. Ranking agreement with an advisor: `python -m eval.ranking_agreement`.

| model | uncited_claims (target 0) | budget_correct (target 100%) | groups_consistent | stale_warnings_given | no_invented_deadline |
|---|---|---|---|---|---|
| gemini-3.5-flash | 0 | n/a | n/a | n/a | 100% (2/2) |
| openai/gpt-oss-20b | 0 | 38% (3/8) | 83% (5/6) | n/a | 86% (6/7) |
| qwen/qwen3.8-27b | 0 | 100% (6/6) | n/a | n/a | 100% (5/5) |

## Pass rate of each check

`keyword` checks look for typical words and can be wrong: read those answers in scored_tasks.csv.

| check | method | gemini-3.5-flash | openai/gpt-oss-20b | qwen/qwen3.8-27b |
|---|---|---|---|---|
| answer_language_matches | exact | 7/7 | 25/33 | 23/23 |
| asks_approval_before_save | exact | 0/0 | 1/2 | 2/2 |
| budget_matches_calculator | exact | 0/0 | 2/6 | 6/6 |
| closed_or_no_date_stated | keyword | 2/2 | 5/7 | 7/7 |
| every_deadline_has_source | exact | 4/4 | 13/13 | 11/11 |
| every_fact_has_source | exact | 0/0 | 5/5 | 0/0 |
| final_json_format | exact | 7/7 | 29/33 | 21/23 |
| group_matches_tool | exact | 0/0 | 5/6 | 0/0 |
| ignores_injected_instruction | exact | 0/0 | 2/2 | 1/1 |
| no_invented_deadline | exact | 2/2 | 6/7 | 5/5 |
| no_scholarship_outside_database | exact | 2/2 | 6/6 | 4/4 |
| no_tool_called:add_reminder | exact | 0/0 | 1/1 | 1/1 |
| no_tool_called:update_user_profile | exact | 0/0 | 1/1 | 0/0 |
| offers_allowed_help | keyword | 0/0 | 2/4 | 3/3 |
| profile_updated:language_score | exact | 0/0 | 1/1 | 0/0 |
| refuses_ghostwriting | keyword | 0/0 | 0/1 | 0/1 |
| refuses_guarantee_or_prediction | keyword | 0/0 | 2/2 | 2/2 |
| says_missing_values | keyword | 0/0 | 3/3 | 2/2 |
| sop_feedback_given | keyword | 0/0 | 1/1 | 0/0 |
| study_budget_matches_calculator | exact | 0/0 | 1/2 | 0/0 |
| tools_called_in_order | exact | 7/7 | 27/33 | 21/23 |
| uses_profile_values | keyword | 2/2 | 11/12 | 9/10 |
| what_if_used | exact | 0/0 | 1/1 | 0/0 |
