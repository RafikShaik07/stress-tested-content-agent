"""
The agent loop with guardrails around every model call and every tool call.

The model is injected (`llm`), so the same loop runs with Gemini (main.py) or with a
scripted fake model (demo.py), which lets you test everything without an API key.
Every tool call attempt (run, blocked or denied) is reported to `guard.tool_hook`, which
is how the content pipeline logs every tool call.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from guardrails import GuardrailStop, Guardrails


@dataclass
class LLMReply:
    text: str = ""
    tool_calls: list = field(default_factory=list)  # list of (tool_name, args_dict)
    tokens_in: int = 0
    tokens_out: int = 0
    raw: Any = None


@dataclass
class RunResult:
    final_text: str
    stopped_by: str | None
    steps: int
    cost_usd: float


def _short(value: Any, n: int = 140) -> str:
    text = str(value).replace("\n", " ")
    return text if len(text) <= n else text[:n] + "..."


def _execute(name: str, args: dict, tools: dict[str, Callable], guard: Guardrails) -> str:
    started = time.perf_counter()

    def done(result: str, status: str) -> str:
        if guard.tool_hook:
            guard.tool_hook(name, args, result, status, time.perf_counter() - started)
        return result

    # Guardrail 2: allowed-tool list (checked at execution time, not just in the prompt)
    if not guard.is_allowed(name) or name not in tools:
        guard.log("BLOCKED TOOL", f"'{name}' is not on the allowed-tool list. Not executed.")
        return done(f"BLOCKED: tool '{name}' is not allowed. Use only: {sorted(guard.allowed_tools)}", "blocked")

    # Guardrail 4: human approval before anything is posted, sent or published
    if guard.needs_approval(name) and not guard.approve(name, args):
        return done(f"DENIED: a human reviewer declined '{name}'. Do not retry or work around this.", "denied")

    guard.log("TOOL", f"{name}({_short(args)})")
    try:
        result, status = str(tools[name](**args)), "ok"
    except Exception as exc:  # tool errors go back to the model, they do not crash the run
        result, status = f"ERROR: {exc}", "error"
    guard.log("RESULT", _short(result))
    return done(result, status)


def _estimate_tokens(messages: list[dict]) -> int:
    """Rough input size (about 4 characters per token) so huge inputs are stopped BEFORE they are sent."""
    chars = 0
    for m in messages:
        if m["role"] == "user":
            chars += len(m["text"])
        elif m["role"] == "model":
            chars += len(str(m["tool_calls"]))
        else:
            chars += sum(len(str(r)) for _, r in m["results"])
    return chars // 4


def run_agent(task: str, llm: Callable, tools: dict[str, Callable], guard: Guardrails) -> RunResult:
    messages: list[dict] = [{"role": "user", "text": task}]

    while True:
        try:
            guard.before_model_call(_estimate_tokens(messages))  # guardrails 1 (steps) and 3 (cost)
        except GuardrailStop as stop:
            return RunResult(f"Stopped early: {stop}", stop.guardrail, guard.steps, guard.cost_usd)

        reply: LLMReply = llm(messages)
        guard.record_usage(reply.tokens_in, reply.tokens_out)

        if not reply.tool_calls:
            return RunResult(reply.text, None, guard.steps, guard.cost_usd)

        messages.append({"role": "model", "tool_calls": reply.tool_calls, "raw": reply.raw})
        results = [(name, _execute(name, args, tools, guard)) for name, args in reply.tool_calls]
        messages.append({"role": "tool", "results": results})
