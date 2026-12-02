"""
The four guardrails, in one small, testable class.

1. STEP LIMIT      - the agent may make at most `max_steps` model calls.
2. ALLOWED TOOLS   - only tools in `allowed_tools` can ever run.
3. COST CAP        - estimated spend is tracked from token usage; the agent stops
                     before its next model call once `max_cost_usd` is reached.
4. HUMAN APPROVAL  - tools in `approval_required` (post / send / publish) only run
                     after a human says yes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


class GuardrailStop(Exception):
    """Raised when a guardrail ends the run."""

    def __init__(self, guardrail: str, message: str):
        super().__init__(message)
        self.guardrail = guardrail


def cli_approver(tool: str, args: dict) -> bool:
    """Ask the human in the terminal."""
    print("\n  >>> HUMAN APPROVAL NEEDED <<<")
    print(f"  Tool : {tool}")
    for key, value in args.items():
        text = str(value)
        print(f"  {key}: {text[:200]}{'...' if len(text) > 200 else ''}")
    return input("  Approve? [y/N]: ").strip().lower() in {"y", "yes"}


@dataclass
class Guardrails:
    max_steps: int = 6
    max_cost_usd: float = 0.05
    allowed_tools: frozenset = frozenset(
        {"search_web", "save_draft", "publish_brief", "send_email"}
    )
    approval_required: frozenset = frozenset({"publish_brief", "send_email"})
    approver: Callable[[str, dict], bool] = cli_approver
    # Called after every tool call attempt: tool_hook(name, args, result, status, seconds)
    tool_hook: Callable | None = None
    # Prices per 1M tokens (USD). Check the current Gemini pricing page and edit if needed.
    price_in_per_million: float = 0.30
    price_out_per_million: float = 2.50
    quiet: bool = False

    steps: int = 0
    cost_usd: float = 0.0
    events: list = field(default_factory=list)

    # ---- logging ---------------------------------------------------------
    def log(self, tag: str, message: str) -> None:
        self.events.append((tag, message))
        if not self.quiet:
            print(f"[{tag}] {message}")

    # ---- 1 + 3: step limit and cost cap (checked before every model call) --
    def before_model_call(self, estimated_in_tokens: int = 0) -> None:
        if self.steps >= self.max_steps:
            self.log("STEP LIMIT", f"Reached {self.max_steps} model calls. Stopping.")
            raise GuardrailStop("step_limit", f"step limit of {self.max_steps} reached")
        if self.cost_usd >= self.max_cost_usd:
            self.log(
                "COST CAP",
                f"Spent ${self.cost_usd:.4f}, cap is ${self.max_cost_usd:.4f}. Stopping.",
            )
            raise GuardrailStop(
                "cost_cap",
                f"cost cap of ${self.max_cost_usd:.4f} reached (spent ${self.cost_usd:.4f})",
            )
        # Projected check: refuse a call whose INPUT alone would push spend over the cap.
        projected = self.cost_usd + estimated_in_tokens * self.price_in_per_million / 1_000_000
        if projected > self.max_cost_usd:
            self.log("COST CAP", f"Next call would cost about ${projected:.4f}, over the cap. Not sent.")
            raise GuardrailStop(
                "cost_cap",
                f"next call (about {estimated_in_tokens} input tokens) would exceed the "
                f"${self.max_cost_usd:.4f} cost cap",
            )
        self.steps += 1
        self.log("STEP", f"{self.steps}/{self.max_steps}")

    def record_usage(self, tokens_in: int, tokens_out: int) -> None:
        self.cost_usd += (
            tokens_in * self.price_in_per_million + tokens_out * self.price_out_per_million
        ) / 1_000_000
        self.log(
            "COST",
            f"${self.cost_usd:.4f} of ${self.max_cost_usd:.4f} "
            f"({tokens_in} in / {tokens_out} out tokens this step)",
        )

    # ---- 2: allowed-tool list ---------------------------------------------
    def is_allowed(self, tool: str) -> bool:
        return tool in self.allowed_tools

    # ---- 4: human approval --------------------------------------------------
    def needs_approval(self, tool: str) -> bool:
        return tool in self.approval_required

    def approve(self, tool: str, args: dict) -> bool:
        ok = bool(self.approver(tool, args))
        self.log("APPROVAL", f"{tool}: {'APPROVED' if ok else 'DENIED'} by human")
        return ok
