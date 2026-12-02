"""Web research with citations (Gemini + Google Search grounding). Reused from Quest 1."""
from __future__ import annotations

import os
import re

MODEL = "gemini-2.5-flash"

# Global source list, so [n] markers stay unique across several searches in one run.
_SOURCES: list[tuple[str, str]] = []

# Tokens used by the inner grounded-search calls (so evaluation can count them in the cost).
USAGE = {"in": 0, "out": 0, "calls": 0}


def reset_usage() -> None:
    USAGE.update({"in": 0, "out": 0, "calls": 0})


def reset() -> None:
    """Start a fresh run: clear the source list and token usage."""
    _SOURCES.clear()
    reset_usage()


def sources() -> list[tuple[str, str]]:
    return list(_SOURCES)


def _register(title: str, uri: str) -> int:
    for i, (_, known_uri) in enumerate(_SOURCES, 1):
        if known_uri == uri:
            return i
    _SOURCES.append((title, uri))
    return len(_SOURCES)


def insert_citations(text: str, supports, mapping: list[int]) -> str:
    """Insert [n] markers after each supported segment (indices are UTF-8 byte offsets)."""
    data = text.encode("utf-8")
    for support in sorted(supports, key=lambda s: s.segment.end_index, reverse=True):
        if not support.grounding_chunk_indices:
            continue
        marker = "".join(f"[{mapping[i]}]" for i in support.grounding_chunk_indices)
        end = support.segment.end_index
        data = data[:end] + (" " + marker).encode("utf-8") + data[end:]
    return data.decode("utf-8")


def search_web_grounded(query: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=MODEL,
        contents=(
            "Search the web and report concise, factual findings about: "
            f"{query}\nOnly state facts found in search results. "
            "If something cannot be confirmed, say so."
        ),
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.2,
        ),
    )
    usage = response.usage_metadata
    if usage:
        USAGE["in"] += usage.prompt_token_count or 0
        USAGE["out"] += (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    USAGE["calls"] += 1
    text = response.text or "No results."
    meta = getattr(response.candidates[0], "grounding_metadata", None)
    if not meta or not meta.grounding_chunks:
        return text + "\n\n(No sources returned. Treat this as unverified.)"

    mapping = [_register(c.web.title or "source", c.web.uri) for c in meta.grounding_chunks]
    text = insert_citations(text, meta.grounding_supports or [], mapping)
    lines = [f"[{n}] {_SOURCES[n - 1][0]} - {_SOURCES[n - 1][1]}" for n in sorted(set(mapping))]
    return text + "\n\nSources:\n" + "\n".join(lines)


def flag_unsourced(text: str) -> str:
    """Add a warning to factual bullets that have no [n] citation."""
    skip_sections = ("3 growth ideas", "unverified", "sources")
    section = ""
    out = []
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
        elif (
            line.lstrip().startswith("- ")
            and not section.startswith(skip_sections)
            and not re.search(r"\[\d+\]", line)
        ):
            line += "  ⚠️ *unverified: no source found*"
        out.append(line)
    return "\n".join(out)
