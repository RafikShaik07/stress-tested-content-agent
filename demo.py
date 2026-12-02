"""
Offline demo (no API key, no internet): a SCRIPTED model plays all four roles so you can see the
pipeline, the tool-call log and the reviewer catching unsourced claims.

!! The text in demo_output/ is scripted test data, NOT a real content pack. !!
For the real pack run:  python main.py --brand "Your Brand"

    python demo.py
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import research
from agent import LLMReply
from pipeline import Config, run_pipeline


class ScriptedLLM:
    def __init__(self, steps):
        self.steps, self.i = steps, 0

    def __call__(self, messages):
        step = self.steps[self.i]
        self.i += 1
        return LLMReply(text=step.get("text", ""), tool_calls=step.get("tools", []),
                        tokens_in=1500, tokens_out=400)


def fake_search(query: str) -> str:
    n = research._register(f"Demo source for: {query[:40]}", f"https://example.com/{abs(hash(query)) % 1000}")
    return f"Findings about '{query}' [{n}].\n\nSources:\n[{n}] Demo source - https://example.com"


PLAN = json.dumps({
    "theme": "Fresh beans, fair farms",
    "key_messages": ["Direct sourcing", "Roasted weekly", "Community"],
    "research_questions": ["Where does Sunrise Roasters buy its beans?", "What are specialty coffee trends?"],
    "blog_outline": ["Intro", "Sourcing", "Trends"],
    "social_angles": ["Freshness", "Origin", "Community"],
    "newsletter_angle": "A behind-the-scenes look at this week's roast.",
})

FACTS = """- FACT: Sunrise Roasters says it buys beans directly from small farms. [1]
- FACT: Interest in specialty coffee has kept growing in recent years. [2]
- UNVERIFIED: Exact customer satisfaction figures and the year the company was founded."""

DRAFT_1 = """# BLOG POST
Title: Why your morning cup matters
Sunrise Roasters buys its beans from small farms [1]. Over 90% of customers say it is the best coffee they have tried. Specialty coffee grew 12% last year [7].

# SOCIAL POST 1
Fresh beans, roasted every week [1]. #Coffee

# SOCIAL POST 2
We have been roasting since 2015! #Coffee

# SOCIAL POST 3
Try our new blend today and tell us what you think. #Coffee

# NEWSLETTER
Subject: This week at Sunrise
Hello! Our farms use less water than the industry average [2]. Thanks for reading."""

REVIEW_1 = json.dumps({"verdict": "revise", "issues": [{
    "section": "NEWSLETTER", "claim": "Our farms use less water than the industry average [2].",
    "problem": "not_supported",
    "fix": "Source [2] only says specialty coffee interest is growing. It says nothing about water use."}]})

DRAFT_2 = """# BLOG POST
Title: Why your morning cup matters
Sunrise Roasters says it buys beans directly from small farms [1]. Interest in specialty coffee keeps growing [2]. What will you brew this week?

# SOCIAL POST 1
Fresh beans, roasted every week [1]. #Coffee

# SOCIAL POST 2
Every cup starts on a small farm [1]. #Coffee

# SOCIAL POST 3
Try our new blend today and tell us what you think. #Coffee

# NEWSLETTER
Subject: This week at Sunrise
Hello! Specialty coffee keeps growing [2], and we love sharing the journey with you. Thanks for reading."""

REVIEW_2 = json.dumps({"verdict": "approve", "issues": []})

SCRIPTS = {
    "planner": [[{"text": PLAN}]],
    "researcher": [[
        {"tools": [("search_web", {"query": "Where does Sunrise Roasters buy its beans?"}),
                   ("search_web", {"query": "What are specialty coffee trends?"})]},
        {"text": FACTS},
    ]],
    "writer": [[{"text": DRAFT_1}], [{"text": DRAFT_2}]],
    "reviewer": [
        [{"tools": [("get_fact", {"source_number": 1}), ("get_fact", {"source_number": 2})]}, {"text": REVIEW_1}],
        [{"text": REVIEW_2}],
    ],
}


def check(label: str, ok: bool) -> None:
    print(f"  CHECK {'PASS' if ok else 'FAIL'}: {label}")
    assert ok, label


def main() -> None:
    shutil.rmtree("demo_output", ignore_errors=True)
    queues = {role: list(v) for role, v in SCRIPTS.items()}

    def factory(role, system_prompt, tool_functions):
        return ScriptedLLM(queues[role].pop(0))

    summary = run_pipeline(Config(brand="Sunrise Roasters (demo)"), factory, fake_search, "demo_output")
    out = Path(summary["output_dir"])

    print("\n" + "=" * 70 + "\nREVIEWER REPORT (scripted demo data)\n" + "=" * 70)
    print((out / "reviewer_report.md").read_text())
    print("=" * 70 + "\nTOOL CALL LOG (scripted demo data)\n" + "=" * 70)
    print((out / "tool_log.md").read_text())

    print("=" * 70 + "\nCHECKS\n" + "=" * 70)
    check("final pack approved after revision", summary["status"] == "approved")
    check("round 1 caught 4 issues (3 by source scan, 1 by reviewer)", summary["issues_caught_per_round"] == [4, 0])
    report = (out / "reviewer_report.md").read_text()
    check("caught a claim with no source", "no_source" in report)
    check("caught a citation to a source that does not exist", "invalid_citation" in report)
    check("caught a claim its source does not support", "not_supported" in report)
    check("every tool call was logged (2 searches + 2 fact lookups)", summary["tool_calls"] == 4)
    check("tool_calls.jsonl exists", (out / "tool_calls.jsonl").read_text().count("\n") == 4)
    check("content_pack.md written", (out / "content_pack.md").exists())
    print("\nALL CHECKS PASSED. Real pack: python main.py --brand \"Your Brand\"")


if __name__ == "__main__":
    main()
