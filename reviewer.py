"""
Pack parsing and the deterministic part of the reviewer.

scan_pack() always runs (it does not depend on the model behaving), and finds:
  - no_source          : a claim-like sentence (number, %, year, 'largest', '#1', 'study'...) with no [n]
  - invalid_citation   : a [n] that does not exist in the source list
  - missing_section    : a required section is missing or empty
The LLM reviewer then adds 'not_supported' issues (a [n] that does not back up the claim).
"""
from __future__ import annotations

import re

SECTION_ORDER = ["BLOG POST", "SOCIAL POST 1", "SOCIAL POST 2", "SOCIAL POST 3", "NEWSLETTER"]

# Accepts "# BLOG POST", "## Blog Post:", "**BLOG POST**", "Social Post #1", etc.
HEADER_RE = re.compile(
    r"(?im)^[ \t]*(?:#{1,3}[ \t]*)?(?:\*\*|__)?[ \t]*"
    r"(BLOG POST|SOCIAL POST[ \t]*#?[ \t]*([123])|NEWSLETTER)"
    r"[ \t]*:?[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*$"
)
# One citation group: [1], [1, 2] or [1; 2]
CITE_GROUP = r"\[\d+(?:\s*[,;]\s*\d+)*\]"
CITE_RE = re.compile(CITE_GROUP)
ONLY_CITES_RE = re.compile(rf"^({CITE_GROUP})+[.!?]?$")
CLAIM_RE = re.compile(
    r"\d+(\.\d+)?\s?%|[$₹€£]\s?\d|\b(19|20)\d{2}\b|\b\d{2,}(,\d{3})*(\.\d+)?\b"
    r"|(?<!\w)#\s?1\b|\bno\.?\s?1\b|\bnumber\s?(one|1)\b"
    r"|\b(first\s+(to|ever|company|platform|brand)|largest|biggest|leading|leader|most\s+popular|"
    r"most\s+trusted|world'?s\s+(best|largest|first|leading)|top[- ]rated|industry[- ]leading|"
    r"market\s+leader|best-selling|fastest|millions?|billions?|thousands?|study|studies|survey|"
    r"according\s+to|research\s+(shows|found)|proven|guarantee[sd]?|award-winning|trusted\s+by)\b",
    re.I,
)
BAD_PROBLEMS = {"no_source", "invalid_citation", "not_supported", "overclaim", "missing_section"}


def cite_ids(text: str) -> list[int]:
    """All source numbers cited in the text, including grouped citations like [1, 2]."""
    return [int(n) for group in CITE_RE.findall(text) for n in re.findall(r"\d+", group)]


def parse_pack(md: str) -> dict[str, str]:
    md = re.sub(r"(?m)^```(?:markdown|md)?\s*$", "", md)
    matches = list(HEADER_RE.finditer(md))
    sections: dict[str, str] = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        name = f"SOCIAL POST {m.group(2)}" if m.group(2) else m.group(1).upper()
        sections[name] = md[m.end():end].strip()
    return sections


def render_sections(sections: dict[str, str]) -> str:
    return "\n\n".join(f"# {name}\n\n{sections[name]}" for name in SECTION_ORDER if name in sections) + "\n"


def split_sentences(text: str) -> list[str]:
    pieces = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text) if p.strip()]
    merged: list[str] = []
    for p in pieces:  # a lone "[1]." belongs to the sentence before it
        if merged and ONLY_CITES_RE.match(p):
            merged[-1] += " " + p
        else:
            merged.append(p)
    return merged


def scan_pack(sections: dict[str, str], valid_ids: set[int]) -> list[dict]:
    issues: list[dict] = []
    for name in SECTION_ORDER:
        text = sections.get(name, "").strip()
        if not text:
            issues.append({"section": name, "claim": "", "problem": "missing_section", "source": "scan",
                           "fix": f"Write the '{name}' section."})
            continue
        for sentence in split_sentences(text):
            cites = cite_ids(sentence)
            bad = [c for c in cites if c not in valid_ids]
            if bad:
                issues.append({"section": name, "claim": sentence, "problem": "invalid_citation",
                               "source": "scan",
                               "fix": f"Source {bad} does not exist. Use a valid source number or remove the claim."})
            elif not cites and CLAIM_RE.search(sentence):
                issues.append({"section": name, "claim": sentence, "problem": "no_source", "source": "scan",
                               "fix": "Add a [n] citation from the fact sheet, or remove or soften the claim."})
    return issues


def _key(issue: dict) -> tuple:
    return issue["section"], issue["claim"].strip().lower()[:60]


def merge_issues(*groups: list[dict]) -> list[dict]:
    seen, merged = set(), []
    for group in groups:
        for issue in group:
            if _key(issue) not in seen:
                seen.add(_key(issue))
                merged.append(issue)
    return merged


def flag_remaining(sections: dict[str, str], issues: list[dict]) -> dict[str, str]:
    """Mark claims that are still unsourced after the last review, so nothing slips through silently."""
    flagged = dict(sections)
    for issue in issues:
        claim, name = issue.get("claim", ""), issue["section"]
        if claim and name in flagged and issue["problem"] in BAD_PROBLEMS:
            flagged[name] = flagged[name].replace(
                claim, f"{claim} ⚠️ [REVIEWER: {issue['problem']}]", 1
            )
    return flagged
