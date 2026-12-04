"""The agent loop (ReAct): model decides -> tool runs -> result goes back -> repeat -> final answer.

Safety built in:
  * max_steps stops endless loops
  * tool errors are returned to the model as readable text; temporary errors retry up to 2 times
  * sensitive tools (add_reminder) PAUSE for the student's approval
  * tool results are wrapped as DATA, so text inside them cannot act as instructions
  * unknown tool names / bad arguments are counted as invalid tool calls
  * repeated identical tool calls are not run again: the model is told to use the earlier result
  * cost limit per question: max tokens and max tool calls; when reached the agent stops safely
    and tells the student
"""
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from tools.db import ToolError, TransientToolError

MAX_RETRIES = 2
STATE_CHANGING_TOOLS = {"update_user_profile", "add_reminder"}
HISTORY_LIMIT = 10      # short-term memory: last N chat messages
MAX_TOKENS_PER_TASK = 60000   # input + output tokens for one question
MAX_TOOL_CALLS_PER_TASK = 10
COST_LIMIT_ANSWER = ("I stopped because this question reached its cost limit ({what}). Please ask a "
                     "shorter or more specific question. / Bu sual xərc limitinə çatdığı üçün dayandım "
                     "({what}). Zəhmət olmasa, daha qısa və ya dəqiq sual verin.")


LIMIT_WORDS = ("429", "rate limit", "quota", "resource_exhausted")


def model_error_message(e):
    """A clear message for the student. Free-tier limits are the most common reason (Groq, Gemini)."""
    text = str(e)
    if any(w in text.lower() for w in LIMIT_WORDS):
        wait = re.search(r"try again in ([0-9hms.]+?)(?:\d*s)?[.\s]", text, re.I)
        h = m_ = None
        if wait:
            m = re.match(r"(?:(\d+)h)?(?:(\d+)m)?", wait.group(1))
            h, m_ = (m.group(1), m.group(2)) if m else (None, None)
        when_en = " ".join(x for x in [f"{h} h" if h else "", f"{m_} min" if m_ else ""] if x)
        when_az = " ".join(x for x in [f"{h} saat" if h else "", f"{m_} dəqiqə" if m_ else ""] if x)
        en = ("This model has reached its free usage limit. "
              + (f"Try again in about {when_en}" if when_en else "Try again later") + ", or choose another model in the menu.")
        az = ("Bu modelin pulsuz istifadə limiti bitib. "
              + (f"Təxminən {when_az} sonra yenidən yoxlayın" if when_az else "Bir az sonra yenidən yoxlayın")
              + " və ya menyudan başqa model seçin.")
        return f"{en}\n\n{az}"
    return "The model could not be reached. Please try again.\n\nModelə qoşulmaq mümkün olmadı. Yenidən yoxlayın."


@dataclass
class Step:
    n: int
    kind: str                 # tool_call | tool_result | tool_error | invalid_tool_call | approval | final
    name: str = None
    arguments: dict = None
    result: object = None
    seconds: float = 0.0


@dataclass
class AgentResult:
    status: str               # ok | awaiting_approval | step_limit | cost_limit | model_error
    final: dict = None        # {"answer","sources","caveats"}
    steps: list = field(default_factory=list)
    messages: list = field(default_factory=list)
    pending: dict = None      # {"name","arguments"} when awaiting approval
    model_calls: int = 0
    tool_calls: int = 0               # tool calls the model asked for (valid or not)
    blank_arguments_dropped: int = 0  # calls where an argument with an empty name was ignored
    invalid_tool_calls: int = 0
    repeated_tool_calls: int = 0      # identical calls that were blocked (the result was already given)
    seen_calls: set = field(default_factory=set)
    format_ok: bool = True
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    seconds: float = 0.0

    @property
    def tool_sequence(self):
        return [s.name for s in self.steps if s.kind == "tool_call"]


def wrap_tool_result(name, payload):
    """Mark tool output as data. Closing tags inside the text are neutralised."""
    body = json.dumps(payload, ensure_ascii=False, default=str).replace("</tool_result>", "<\\/tool_result>")
    return f'<tool_result name="{name}">\n{body}\n</tool_result>'


def parse_final(content):
    """Expect {"answer","sources","caveats"}. Falls back to plain text and flags it."""
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict) and "answer" in data:
            return {"answer": str(data["answer"]), "sources": list(data.get("sources") or []),
                    "caveats": list(data.get("caveats") or [])}, True
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return {"answer": content or "", "sources": [],
            "caveats": ["The model did not use the required JSON answer format."]}, False


class Agent:
    def __init__(self, model, registry, system_prompt, user_id, max_steps=8,
                 approval_mode="ask", log_path=None, max_tokens=MAX_TOKENS_PER_TASK,
                 max_tool_calls=MAX_TOOL_CALLS_PER_TASK):
        """approval_mode: 'ask' = pause and return awaiting_approval; 'auto_yes' / 'auto_no' for tests."""
        self.model, self.registry, self.system_prompt = model, registry, system_prompt
        self.user_id, self.max_steps = user_id, max_steps
        self.max_tokens, self.max_tool_calls = max_tokens, max_tool_calls
        self.approval_mode, self.log_path = approval_mode, log_path

    # ---------- public ----------
    def start(self, user_message, history=None):
        msgs = [{"role": "system", "content": self.system_prompt}]
        msgs += [m for m in (history or []) if m["role"] in ("user", "assistant")][-HISTORY_LIMIT:]
        msgs.append({"role": "user", "content": user_message})
        return self._loop(AgentResult(status="ok", messages=msgs), user_message)

    def resume(self, result, approved):
        """Continue after the student answered an approval request."""
        if result.status != "awaiting_approval" or not result.pending:
            raise ValueError("Nothing is waiting for approval.")
        pending, result.pending, result.status = result.pending, None, "ok"
        self._execute(result, pending["name"], pending["arguments"], approved=bool(approved))
        return self._loop(result, None)

    # ---------- internals ----------
    def _loop(self, r, user_message):
        t0 = time.time()
        schemas = self.registry.schemas()
        while True:
            if r.model_calls >= self.max_steps:
                r.status = "step_limit"
                r.final = {"answer": "I could not finish this within the allowed number of steps.",
                           "sources": [], "caveats": ["step limit reached"]}
                break
            try:
                reply = self.model.generate(r.messages, schemas)
            except Exception as e:                      # model/API failure
                r.status = "model_error"
                r.final = {"answer": model_error_message(e), "sources": [],
                           "caveats": [f"model error: {str(e)[:300]}"]}   # short; the full error is not needed
                break
            r.model_calls += 1
            for k in ("input_tokens", "output_tokens"):
                r.usage[k] += int((reply.usage or {}).get(k, 0))
            bad = (reply.usage or {}).get("rejected_tool_call")
            if bad:                     # model wrapped its answer in a made-up tool call
                r.invalid_tool_calls += 1
                r.steps.append(Step(len(r.steps) + 1, "invalid_tool_call", bad, None,
                                    "Answer was sent as a call to a tool that does not exist; answer kept."))
            if reply.kind == "final":
                r.final, r.format_ok = parse_final(reply.content)
                if r.usage["input_tokens"] + r.usage["output_tokens"] > self.max_tokens:
                    r.final["caveats"].append("cost limit (tokens) reached on this answer")
                r.steps.append(Step(len(r.steps) + 1, "final", result=r.final))
                r.messages.append({"role": "assistant", "content": reply.content})
                r.status = "ok"
                break
            used = r.usage["input_tokens"] + r.usage["output_tokens"]
            if used > self.max_tokens or r.tool_calls >= self.max_tool_calls:
                what = (f"{used} tokens, limit {self.max_tokens}" if used > self.max_tokens
                        else f"{r.tool_calls} tool calls, limit {self.max_tool_calls}")
                r.status = "cost_limit"
                r.final = {"answer": COST_LIMIT_ANSWER.format(what=what), "sources": [],
                           "caveats": [f"cost limit reached: {what}"]}
                r.steps.append(Step(len(r.steps) + 1, "cost_limit", reply.name, reply.arguments, what))
                break
            r.tool_calls += 1
            r.messages.append({"role": "assistant", "tool_call": {"name": reply.name, "arguments": reply.arguments},
                               "raw": getattr(reply, "raw", None)})
            self._execute(r, reply.name, reply.arguments)
            if r.status == "awaiting_approval":
                break
        r.seconds += time.time() - t0
        self._log(r, user_message)
        return r

    def _execute(self, r, name, args, approved=None):
        args = dict(args or {}) if isinstance(args, dict) or args is None else args
        if isinstance(args, dict) and any(not str(k).strip() for k in args):
            # Some open models (gpt-oss) send {"": ""} to tools that take no arguments. A blank
            # argument name can never be meaningful, so it is dropped instead of rejecting the call
            # (before this fix the model repeated the same call until the step limit).
            args = {k: v for k, v in args.items() if str(k).strip()}
            r.blank_arguments_dropped += 1
        tool = self.registry.get(name)
        if tool is None:
            r.invalid_tool_calls += 1
            msg = f"Unknown tool '{name}'. Available tools: {sorted(self.registry.tools)}."
            r.steps.append(Step(len(r.steps) + 1, "invalid_tool_call", name, args, msg))
            r.messages.append({"role": "tool", "name": name or "unknown", "content": wrap_tool_result(name, {"error": msg})})
            return
        problem = self.registry.validate(tool, args)
        if problem:
            r.invalid_tool_calls += 1
            r.steps.append(Step(len(r.steps) + 1, "invalid_tool_call", name, args, problem))
            r.messages.append({"role": "tool", "name": name, "content": wrap_tool_result(name, {"error": problem})})
            return
        key = (name, json.dumps({k: v for k, v in args.items() if k != "user_id"}, sort_keys=True, default=str))
        if approved is None and key in r.seen_calls:
            # same tool with the same arguments again: running it would only repeat the same result
            r.repeated_tool_calls += 1
            msg = (f"You already called {name} with exactly these arguments and the result is earlier in this "
                   "conversation. Do not call it again: use that result to answer, or call a different tool.")
            r.steps.append(Step(len(r.steps) + 1, "repeated_tool_call", name, args, msg))
            r.messages.append({"role": "tool", "name": name, "content": wrap_tool_result(name, {"note": msg})})
            return
        if approved is None:                        # not a resume after approval
            r.steps.append(Step(len(r.steps) + 1, "tool_call", name, args))
            r.seen_calls.add(key)
        if name in STATE_CHANGING_TOOLS:            # data changed, so earlier results may be out of date
            r.seen_calls = {key}
        if tool.needs_approval:
            decision = approved
            if decision is None:
                decision = {"auto_yes": True, "auto_no": False}.get(self.approval_mode)
            if decision is None:
                r.status, r.pending = "awaiting_approval", {"name": name, "arguments": args}
                r.steps.append(Step(len(r.steps) + 1, "approval", name, args, "waiting for the student"))
                return
            r.steps.append(Step(len(r.steps) + 1, "approval", name, args, "approved" if decision else "denied"))
            if not decision:
                r.messages.append({"role": "tool", "name": name, "content": wrap_tool_result(
                    name, {"error": "The student did NOT approve this action. Nothing was saved. Tell the student."})})
                return
        if tool.needs_user_id:
            args["user_id"] = self.user_id          # the model can never act for another student
        t0, attempt, payload, kind = time.time(), 0, None, "tool_result"
        while True:
            try:
                payload = tool.func(**args)
                break
            except TransientToolError as e:
                attempt += 1
                if attempt > MAX_RETRIES:
                    payload, kind = {"error": f"Temporary failure after retries: {e}"}, "tool_error"
                    break
            except ToolError as e:
                payload, kind = {"error": str(e)}, "tool_error"
                break
            except Exception as e:                  # never crash the loop on a tool bug
                payload, kind = {"error": f"Tool failed unexpectedly: {type(e).__name__}: {e}"}, "tool_error"
                break
        r.steps.append(Step(len(r.steps) + 1, kind, name, None, payload, time.time() - t0))
        r.messages.append({"role": "tool", "name": name, "content": wrap_tool_result(name, payload)})

    def _log(self, r, user_message):
        if not self.log_path:
            return
        entry = {"time": datetime.now().isoformat(timespec="seconds"),
                 "model": getattr(self.model, "name", type(self.model).__name__),
                 "user_message": user_message, "status": r.status, "model_calls": r.model_calls,
                 "tool_calls": r.tool_calls, "blank_arguments_dropped": r.blank_arguments_dropped,
                 "invalid_tool_calls": r.invalid_tool_calls, "repeated_tool_calls": r.repeated_tool_calls,
                 "usage": r.usage,
                 "seconds": round(r.seconds, 3), "format_ok": r.format_ok,
                 "steps": [{"n": s.n, "kind": s.kind, "name": s.name, "arguments": s.arguments,
                            "seconds": round(s.seconds, 3)} for s in r.steps],
                 "final": r.final}
        p = Path(self.log_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_system_prompt(path=None):
    path = Path(path or Path(__file__).resolve().parent.parent / "prompts" / "system_v4.md")
    return path.read_text(encoding="utf-8")
