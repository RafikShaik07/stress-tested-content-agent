"""
Multi-step content agent: planner -> researcher -> writer -> reviewer.

    python main.py --brand "Notion" --audience "students" --tone "friendly, practical"
    python main.py --brand "Notion" --theme "back to study routines" --max-cost 0.15
"""
from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from pipeline import Config, run_pipeline


def gemini_factory(role: str, system_prompt: str, tool_functions: list):
    from llm_gemini import GeminiLLM

    return GeminiLLM(system_prompt, tool_functions)


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("--brand", required=True)
    p.add_argument("--audience", default="general audience")
    p.add_argument("--tone", default="friendly and clear")
    p.add_argument("--theme", default="")
    p.add_argument("--max-cost", type=float, default=0.25, help="USD cap for the whole run (estimated)")
    p.add_argument("--max-revisions", type=int, default=2)
    p.add_argument("--out", default="output")
    a = p.parse_args()

    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("Set GEMINI_API_KEY in a .env file or your environment.")

    cfg = Config(brand=a.brand, audience=a.audience, tone=a.tone, theme=a.theme,
                 max_cost_usd=a.max_cost, max_revisions=a.max_revisions)
    s = run_pipeline(cfg, gemini_factory, out_dir=a.out)
    print("\n=== DONE ===")
    print(f"Status: {s['status']} | tool calls logged: {s['tool_calls']} | est. cost ${s['total_cost_usd']:.4f} "
          f"| time {s['total_seconds']}s")
    if s.get("reason"):
        print(f"Reason: {s['reason']}")
    if s.get("security_events"):
        print(f"Security events logged: {len(s['security_events'])} (see run_summary.json)")
    print(f"Files in: {s['output_dir']}")


if __name__ == "__main__":
    main()
