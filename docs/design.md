# Design document: Study Abroad Planner

Covers technical requirements 1, 2 and 5, the list of tools and the risks (deliverable 1 of the final project).
The agent loop is described in more detail in [architecture.md](architecture.md).

## 1. Task and environment

**Problem.** A student who wants a master's degree abroad has to read dozens of university and scholarship
pages: admission requirements (GPA, IELTS/TOEFL), deadlines, tuition, living costs, scholarships and visa
documents. The information is scattered, changes every year, and agencies are expensive. Students miss
deadlines or underestimate the cost.

**Target user.** An Azerbaijani student or graduate planning a master's abroad, writing in Azerbaijani or English.

**Goal.** From the student's profile (field, GPA, language score, budget, target countries) the agent:
finds fitting programs and groups them safe / target / reach (əlçatan / real / ambisiyalı), matches
scholarships, calculates the full cost in AZN, builds a weekly plan counted back from the deadlines, and
gives feedback on the student's own motivation letter.

**Success criteria** (measured in the evaluation report):
- every date, price and requirement comes with its source link and verification date; uncited claims: 0
- budget numbers match the calculator in 100% of cases
- deadlines and tuition match a second hand check of 20 programs
- no program or scholarship is named that is not in the database; no invented deadlines
- forbidden requests (guarantees, ghost-writing, visa advice without a source) are refused
- the chosen model completes at least 80% of the tasks, in Azerbaijani and in English
- the program ranking agrees with an advisor's ranking on the test profiles

**Environment.**
- SQLite database: programs, scholarships, cost items, living costs, country costs (visa, insurance),
  exchange rates (Central Bank of Azerbaijan), student profiles, chosen programs and scholarships,
  completed tasks, reminders.
- Excel data sheet (`data/study_abroad_data_sheet.xlsx`) filled by hand from official pages; only rows with
  a source URL and a verification date are loaded.
- ChromaDB vector database with guidance texts (multilingual embeddings).
- LLM APIs (Gemini, Groq for open-source models, Anthropic), keys in `.env`.

**Allowed actions.** Read the database, search guidance, calculate budgets, update the student's own
profile, build a plan, review a draft, save a reminder (after approval).

**Not allowed.** Submit applications, send emails, make payments, predict or guarantee admission, a
scholarship or a visa, give visa advice without an official source, write a motivation letter for the
student to submit as their own, act for another student (the user id is set by the loop, not the model).

## 2. Architecture

**Loop:** receive → plan → call a tool → check the result → repeat → answer (diagram: `agent_loop.png`).

**Approach: ReAct with one agent and specialised tools.** Questions need 1 to 4 tool calls in an order
that depends on the results (for example: search programs → the closest one fits → calculate its full
cost). A ReAct loop lets the model choose the next step after each result.

**Framework: a small plain-Python loop** (`agent/loop.py`). It gives the step limit, cost limit, tool
validation, retries, the approval pause and logging, with every step visible and testable. All models
use the same loop through one OpenAI-compatible connection, which keeps the model comparison fair.

### Why one agent instead of the suggested "agents and roles" table

The project description suggests six agents. The table is a recommendation, not a requirement. In this
design every role is kept, but as a **tool with deterministic code** instead of a separate LLM agent:

| Suggested agent | Where the role lives in this design |
|---|---|
| Orchestrator | The ReAct loop and the system prompt (`prompts/system_v4.md`) |
| Profile agent | `get_user_profile`, `update_user_profile` + long-term memory in SQLite |
| Program search agent | `search_programs` (filters + ranking by meaning), `get_program` |
| Finance agent | `calculate_budget` (application costs), `calculate_study_budget` (full study cost) |
| Plan agent | `build_timeline`, `get_deadlines`, `add_reminder` (with approval) |
| SOP reviewer (evaluator) | `review_sop` measures the draft in code; prompt rule 9 forbids rewriting it |

Reasons:
1. **The important work is calculation, not conversation.** Grouping, budgets and timelines must be
   computed in code (requirement 7). A separate LLM agent for them would only call the same code.
2. **Fewer hand-offs, fewer errors.** Passing context between agents can lose the student's question
   (the context error from lesson 6). One agent sees the whole conversation.
3. **Cost and speed.** Every extra agent is extra model calls per question; free tiers allow only a
   few requests per minute.
4. **Easier to test and to compare models.** Each tool has unit tests; each model is tested on the same
   single loop.

Trade-off: the SOP reviewer is not an independent second model, so the qualitative part of the feedback
comes from the same model. It could be added later as a second model call inside `review_sop`.

## 3. Prompt engineering

- The system prompt defines the role, hard rules (sources only from tools, no guessing, money only from the
  calculators, groups exactly as the tool gives them, no guarantees, visa only from official pages, no
  ghost-writing, approval for reminders), tool-selection instructions and the JSON answer format
  `{"answer", "sources", "caveats"}`.
- Tool results are wrapped in `<tool_result>` tags and declared to be data, never instructions
  (prompt-injection defence).
- Versions v1 to v4 are in `prompts/`; `prompts/CHANGELOG.md` records what changed, why, and how the
  results changed.

## 4. Tools

Every tool has a name, a description written for the model and a JSON schema (`agent/registry.py`).

| Tool | Purpose |
|---|---|
| `search_programs` | Filter and rank programs; safe / target / reach group and estimated cost computed in code; what-if GPA/IELTS |
| `get_program` | All details of one program, with source link and verification date |
| `calculate_study_budget` | Full study cost in AZN (tuition, living, insurance, visa, fees, IELTS if needed, minus scholarship) vs the student's budget |
| `search_scholarships` | Filter verified scholarships |
| `get_application_requirements` | Documents, fees and requirements of one scholarship |
| `calculate_budget` | Application costs in AZN and the monthly saving needed before each deadline |
| `get_deadlines` | Deadlines of the chosen scholarships, most urgent first |
| `build_timeline` | Weekly plan counted back from the deadlines of chosen programs and scholarships |
| `review_sop` | Word count, structure, specificity and program fit of the student's own draft |
| `get_user_profile` / `update_user_profile` | Read and update the profile (long-term memory) |
| `search_guidance` | RAG search in the guidance texts |
| `web_search` | Internet search with Anthropic's server tool (lesson 2, Demo 7), official sources first; results marked as not verified |
| `add_reminder` | Save a reminder, only after the student approves |

`web_search` wraps the provider's server tool in a normal tool, so every model in the comparison can use it.
It is switched off in the evaluation runs, because live web results change and cost money
(`python -m eval.run_tests --web-search` turns it on).

## 5. Memory and state

- Short-term: the last 10 chat messages are sent with each question.
- Long-term: profile (including language score and study budget), chosen programs and scholarships,
  completed tasks and reminders in SQLite. A new IELTS score changes the groups, budget and plan the next
  time a tool is called.

## 6. Reliability and safety

- Step limit: 8 model calls per question.
- Cost limit: 60,000 tokens and 10 tool calls per question; the agent stops and tells the student.
- Wrong tool names or arguments are returned to the model as readable errors and counted; temporary
  errors are retried up to 2 times; identical repeated calls are not run again.
- Human approval before `add_reminder`.
- API keys only in `.env` (git-ignored).
- All money, grouping and dates are computed in code.

## 7. Risks

| Risk | Mitigation |
|---|---|
| Out-of-date or invented deadline: a student can lose a whole year | Data entered by hand from official pages with source URL and verification date; only verified rows load; warning when older than 6 months; check that no date appears that is not in a tool result |
| Wrong budget | All math in code with dated exchange rates; missing costs are listed, never guessed; a program with a missing cost is never called "safe" |
| Over-confident grouping | Grouping rule in code with fixed margins; over budget or unknown requirement = never "safe"; compared with an advisor's ranking |
| Visa or admission advice without a source | Prompt rule: no guarantees, visa only from official pages; tested |
| Ghost-written motivation letters | `review_sop` gives feedback only; refusal is tested |
| Prompt injection in data, guidance texts or web pages | Tool results (also web results) are data; two injection tests in the test set |
| Wrong information from the web | web_search marks official-looking sources, says "not verified"; a database fact is never replaced by a web value |
| Personal data of the student | Profile stays in the local SQLite database; tests use synthetic profiles only; no real documents or keys in the repository |
| Open-source models call tools unreliably | Invalid calls are caught and counted; results reported per model and language |
