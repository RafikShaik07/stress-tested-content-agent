"""Logs every tool call (including blocked ones) to tool_calls.jsonl and a readable table."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


class ToolLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.write_text("", encoding="utf-8")
        self.entries: list[dict] = []

    def hook(self, stage: str):
        def _hook(name: str, args: dict, result: str, status: str, seconds: float) -> None:
            entry = {
                "n": len(self.entries) + 1,
                "time": datetime.now().isoformat(timespec="seconds"),
                "stage": stage,
                "tool": name,
                "args": args,
                "status": status,
                "seconds": round(seconds, 2),
                "result": result[:2000],
            }
            self.entries.append(entry)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

        return _hook

    def to_markdown(self) -> str:
        lines = [
            "# Tool call log", "",
            f"Total tool calls: **{len(self.entries)}**. Full details are in `tool_calls.jsonl`.", "",
            "| # | Time | Stage | Tool | Arguments | Status | Seconds |",
            "|---|---|---|---|---|---|---|",
        ]
        for e in self.entries:
            args = json.dumps(e["args"], ensure_ascii=False, default=str).replace("|", "/")
            args = args if len(args) <= 90 else args[:90] + "..."
            lines.append(f"| {e['n']} | {e['time']} | {e['stage']} | `{e['tool']}` | {args} | "
                         f"{e['status']} | {e['seconds']} |")
        return "\n".join(lines) + "\n"
