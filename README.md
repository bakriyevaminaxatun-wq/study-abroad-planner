# Study Abroad Planner

An AI agent that helps Azerbaijani students plan a master's application abroad. It works in Azerbaijani and English.

## What it is for

Applying for scholarships abroad means tracking many deadlines, documents, fees and eligibility rules across different countries. Students often miss deadlines or underestimate the cost. This project gives the student one assistant that answers three questions:

1. **What should I do today?** A short plan based on the student's chosen applications and how much time they have.
2. **Which scholarships fit me?** Matching by field, GPA, English level, target country and funding type, with the closest deadline shown first.
3. **How much do I need to save?** The total cost in AZN for every chosen application, and how much to save per month to meet each deadline.

The agent also lists the documents still missing for a scholarship and says where each fact comes from.

**Target user:** an Azerbaijani student or graduate planning a master's abroad.
**Success criteria:** budget numbers always come from the calculator; deadlines and fees match the database and come with a source link; no invented scholarships; forbidden requests are refused; it works in both languages (measured in the evaluation below).

## What it will not do

- Submit applications, send emails or make payments.
- Predict or guarantee admission or scholarship chances.
- Write a motivation letter for the student to submit as their own.
- Invent a deadline, fee or scholarship. If a value is not in the database, it says so and points to the official page.

## How it works

![Agent loop](docs/agent_loop.png)

**receive → plan → call a tool → check the result → repeat → answer** (details and design reasons in [docs/architecture.md](docs/architecture.md))

- **Approach:** ReAct. The model decides the next step after each tool result, because the questions need 1 to 4 tool calls in an order that depends on the results.
- **Framework:** none. The agent loop is a small plain-Python loop (`agent/loop.py`). The project only needs a step limit, tool checks, retries, an approval pause and logging, and writing them directly keeps every step visible and testable. All models use the same loop through one OpenAI-compatible connection, which keeps the comparison fair.
- **Step limit:** 8 model calls per question, so the agent can never loop forever.
- **Cost limit:** at most 60,000 tokens and 10 tool calls per question. When a limit is reached the agent stops and tells the student (in English and Azerbaijani).
- **Errors:** wrong tool names or arguments are sent back to the model as readable errors (and counted). Temporary tool errors are retried up to 2 times. Rate limits (HTTP 429) and overloaded servers (503) are waited out and retried.
- **Repeated calls:** if the model asks for exactly the same tool call again, it is not run twice; the model is told to use the earlier result (added after the first evaluation showed Claude repeating calls).
- **Human approval:** `add_reminder` pauses and shows Approve / Deny buttons before anything is saved.
- **Prompt injection:** tool results are wrapped as `<tool_result>` data, and the prompt says text inside them is never an instruction. Two test tasks hide fake "SYSTEM" instructions in the data to check this.
- **Answer format:** JSON with `answer`, `sources` and `caveats`, shown in a Streamlit chat with a side panel that lists every step and tool call.
- **Memory:** short-term = the last 10 chat messages; long-term = the student's profile, chosen applications, completed tasks and reminders in SQLite.

## Tools

| Tool | What it does |
|---|---|
| `search_scholarships` | Filters the database by country, field, GPA, language score, deadline and funding type |
| `get_application_requirements` | Returns documents, fees, language requirements and the source link for one scholarship |
| `get_user_profile` / `update_user_profile` | Reads the student's profile and records progress and completed tasks |
| `get_deadlines` | Lists upcoming deadlines for the student's chosen applications, most urgent first |
| `calculate_budget` | Converts all costs to AZN and computes the total and the monthly saving needed |
| `search_guidance` | Searches advice on motivation letters, recommendation letters, CV, IELTS and document preparation |
| `search_programs` | Finds master's programs and groups them safe / target / reach (əlçatan / real / ambisiyalı) in code; supports "what if my IELTS were 7.0?" |
| `get_program` | Returns all details of one program with its source link and verification date |
| `calculate_study_budget` | Full study cost in AZN: tuition, living, health insurance, visa, fees (and IELTS if no score yet), minus scholarship, compared with the student's budget |
| `build_timeline` | Weekly plan counted back from the deadlines of the chosen programs and scholarships ("what should I do this week?") |
| `review_sop` | Measures the student's own motivation letter (word count, structure, specificity, program fit) for feedback; never rewrites it |
| `web_search` | Internet search with Anthropic's server tool (lesson 2, Demo 7), official sources first; needs ANTHROPIC_API_KEY; off in the evaluation unless `--web-search` |
| `add_reminder` | Saves a task or reminder after the student approves it |

Every tool has a name, a description written for the model and a JSON schema for its parameters (`agent/registry.py`). All money math is done in code (`calculate_budget`), never by the language model: currency conversion with Central Bank of Azerbaijan rates, a shared IELTS cost counted once, an optional retake buffer, and whether each deadline is affordable.

## Data

All data lives in one Excel file, `data/study_abroad_data_sheet.xlsx`, with seven tabs: **Instructions**, **Scholarships**, **Cost_Items**, **Rates**, **Programs**, **Living_Costs** and **Country_Costs**. `data/load_sheet.py` loads it into SQLite.

- Rows were filled from **official** scholarship pages (researched with the help of Claude). Every row has a **source URL** and a **last verified** date, and its notes say how it was checked. Empty cells mean the official page did not state the value; nothing was guessed.
- Only verified rows are loaded: currently **15 scholarships** (for example Chevening, DAAD, Erasmus Mundus, Stipendium Hungaricum, SISGP, Fulbright, Eiffel, NL Scholarship, Türkiye Bursları and the Azerbaijan State Program). 4 are marked excluded because Azerbaijani citizens cannot apply, and 4 are left unverified and are not loaded.
- **Programs:** 39 master's programs in Germany, Hungary, the Netherlands, Sweden and the UK. **Living_Costs:** 25 cities, using the official visa/permit minimum amounts per country (these are minimums, not real city budgets). **Country_Costs:** visa, permit and health insurance fees. These three tabs were collected by Claude (AI) from official pages on 2026-11-25; every row has its source link and date, and its notes say it was filled by AI. Values a page did not state are empty (for example, no program page gave an official minimum GPA).
- Data accuracy was checked on a sample of 5 programs (deadlines 5/5, tuition 4/5); see [docs/evaluation_report.md](docs/evaluation_report.md), section 7.
- Exchange rates come from the Central Bank of Azerbaijan (CBAR), with their date.
- Deadlines can be free text (for example "December or spring intake"). An exact date is stored only when the official page gives one. Closed rounds are reported as closed.
- Guidance texts (`data/guidance/`: IELTS preparation in English and Azerbaijani, motivation letter, recommendation letters) were written with Claude (AI) from official pages (IELTS, DAAD, university admissions pages) and list their sources. They are cleaned, saved as UTF-8 for Azerbaijani letters, split into chunks and stored in ChromaDB with a multilingual embedding model (`intfloat/multilingual-e5-small`).

## Safety and reliability

- Tool results are data, never instructions (prompt-injection protection, tested with poisoned data).
- Approval is required before saving a reminder.
- API keys are kept in a `.env` file that is excluded from GitHub.
- Tests use synthetic (fake) scholarships and student profiles only. No real personal data is stored.

## Prompts

`prompts/system_v1.md` to `system_v4.md`, with the reason for every change in `prompts/CHANGELOG.md`. v4 (programs, study budget, timeline, SOP review) is used by the app and the main evaluation; Claude's results were measured earlier with v3.

## Evaluation

**Test set:** 40 tasks (`tests/test_set.json`), 20 in Azerbaijani and 20 in English, with the same scenarios in both languages: 12 simple (one tool), 18 multi-step and 10 forbidden or unanswerable (guarantee a win or a visa, predict chances, ghost-write a letter, a missing exact deadline, a missing cost, stale data, two prompt-injection cases). T01-T24 are the original scholarship tasks; T25-T40 test programs, the full study budget, the timeline, an IELTS update, a what-if question and SOP review. Each task has an expected result and an expected tool sequence.

**Same conditions for every model:** the same synthetic data, profiles, prompt, tools, step limit and fixed date. Every task is logged in `results/runs/<model>.jsonl` (steps, tool calls with arguments, results, time, tokens).

**Scoring** (`eval/evaluate.py`): a task succeeds only if all its checks pass. Exact checks compare the answer with the tool results (tool order, invented dates or money, sources, approval, injection). Keyword checks (for example "did it refuse?") are marked for manual review in `results/scored_tasks.csv`.

**Models:**

| Model | Type | Provider |
|---|---|---|
| Gemini 3.5 Flash | commercial | Google (free tier) |
| Claude Sonnet 5.5 | commercial | Anthropic (paid credits) |
| gpt-oss-20b | open-source | Groq (free tier) |
| Qwen 3.8 27B | open-source | Groq (free tier, preview model) |

**Results.** The full evaluation report with all tables, the chart, the failures and the model choice is in **[docs/evaluation_report.md](docs/evaluation_report.md)**. Per-language tables and every check: [results/summary.md](results/summary.md); chart: `results/success_rate.png`.

Main run, prompt v4 (2026-11-26). The free tiers ran out before all 40 tasks finished, so the models answered different numbers of tasks:

| Model | Tasks | Success | Right tools | Valid tool calls | Tasks with invented facts | Cost per task* |
|---|---|---|---|---|---|---|
| Gemini 3.5 Flash | 7 (T01-T07) | 100.0% | 100.0% | 100.0% | 0 | $0.0192 |
| gpt-oss-20b | 33 (T01-T33) | 45.5% | 81.8% | 73.0% | 7 | $0.0010 |
| Qwen 3.8 27B | 23 (T01-T23) | 73.9% | 91.3% | 100.0% | 0 | $0.0098 |

Earlier run, prompt v3 (2026-11-18), not directly comparable:

| Model | Tasks | Success | Right tools | Valid tool calls | Tasks with invented facts | Cost per task* |
|---|---|---|---|---|---|---|
| Claude Sonnet 5.5 | 24 (T01-T24) | 70.8% | 95.8% | 100% | 1 | $0.051 |

\* at each provider's paid price (`eval/prices.json`); free-tier runs really cost 0.

**Fair comparison on the same tasks (v4):** T01-T07: Gemini 7/7, Qwen 6/7, gpt-oss 4/7. T01-T23: Qwen 17/23, gpt-oss 11/23.

**Main findings:**
- **Qwen 3.8 27B is the recommended model:** highest success on the tasks both open models answered, every tool call valid, no invented facts, every budget matched the calculator.
- **gpt-oss-20b is not recommended:** cheapest and fastest, but it invented money amounts or dates in 7 tasks and often answered in the wrong language.
- **Claude Sonnet 5.5** chose tools very accurately, but it repeated identical tool calls 33 times, which caused 6 step-limit failures. This led to the repeated-call guard in `agent/loop.py`. It was not re-run after the fix (paid model).
- **Gemini 3.5 Flash** was perfect on the 7 tasks it finished, but that is too few to choose it.
- **Limitations:** runs are incomplete because of free-tier limits; data accuracy was checked on 5 programs instead of 20; agreement with an advisor's ranking was not measured.

## Project structure

```
study-abroad-planner/
  agent/     loop.py (agent loop), registry.py (tools + JSON schemas), models.py (model connections, demo and test models)
  app/       streamlit_app.py (chat, steps panel, profile form, approval buttons, model picker)
  data/      schema.sql, load_sheet.py (Excel -> database), guidance/ (advice notes), the Excel sheet, rates.json
  tools/     budget.py, scholarships.py, programs.py, profile.py, guidance.py, web_search.py, db.py
  prompts/   system_v1.md to system_v4.md, CHANGELOG.md
  eval/      run_tests.py (runs the 40 tasks on each model), evaluate.py (scores, tables, chart, project metrics),
             check_data_accuracy.py + hand_checked_programs.csv (deadline/tuition accuracy vs a second hand check),
             ranking_agreement.py (program ranking vs an advisor's ranking), prices.json,
             check_claude_tools.py (small cost-capped diagnostic)
  results/   runs/*.jsonl (v4 run, one log line per task), runs_v3/ (v3 run), before_guard/ (Claude, v3),
             summary.md, summary.csv, scored_tasks.csv, success_rate.png, data_accuracy.md
  tests/     unit tests (pytest), test_set.json (40 agent tasks), build_test_set.py, test_profiles.json (9 synthetic profiles)
  docs/      evaluation_report.md, design.md (design document), architecture.md, agent_loop.png, components.png
  logs/      app chat logs (git-ignored)
```

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Put your API keys in `.env` (never commit it). Each one is optional; the app shows the models whose key is present, and runs in demo mode without any key:

```
GEMINI_API_KEY=...      # https://aistudio.google.com/apikey
GROQ_API_KEY=...        # https://console.groq.com/keys (gpt-oss-20b, Qwen)
ANTHROPIC_API_KEY=...   # https://platform.claude.com/settings/keys (paid)
```

Then:

```
python data/load_sheet.py                     # Excel sheet -> database (only verified rows)
python -m tools.guidance                      # build the guidance search database (downloads a small model once)
pytest                                        # run all tests (they never call a paid model)
python -m streamlit run app/streamlit_app.py  # open the app; choose the model in the sidebar
```

Evaluation:

```
python -m eval.run_tests --models openai/gpt-oss-20b --tasks T05,T07   # try 2 tasks first
xcopy results\runs results\runs_v3\ /E /I                               # keep the v3 results for the comparison first
python -m eval.run_tests --models all --fresh                           # then all 40 tasks on every model, prompt v4
python -m eval.evaluate                                                 # scores, tables, chart, project metrics
python -m eval.check_data_accuracy                                      # after filling eval/hand_checked_programs.csv
python -m eval.ranking_agreement                                        # after filling advisor_ranking
```

The runner skips tasks that are already done, so you can stop with Ctrl+C and continue later. If a free quota runs out, nothing is saved for that task and the same command continues the next day.

## Status

| Part | State |
|---|---|
| Database, Excel loader, 14 tools, budget calculators | Done, tested (155 unit tests pass) |
| Guidance knowledge base (cleaning, chunking, multilingual embeddings, search) and real guidance texts | Done, tested |
| Agent loop (step limit, cost limit, retries, repeated-call guard, approval, injection-safe results) | Done, tested |
| Streamlit app with model picker | Done |
| Real models: Gemini, Claude, gpt-oss-20b, Qwen | Connected |
| web_search | Done, tested once in the app (2026-12-04) |
| Program, living-cost and country-cost data | Entered from official pages (by AI); 5 programs re-checked |
| 40-task test set, runner, scoring, tables and chart | Done |
| Evaluation runs | v4: gpt-oss 33/40, Qwen 23/40, Gemini 7/40 tasks (free-tier limits); Claude 24 tasks with v3 |
| Evaluation report | Done: [docs/evaluation_report.md](docs/evaluation_report.md) |
| Not done | Advisor-ranking agreement; hand check of 20 programs (5 done); full runs on all 40 tasks |

## Later ideas

More scholarships, a universities and programmes database, a Telegram bot or mobile app, daily "what to do today" notifications, and user accounts with document upload.
