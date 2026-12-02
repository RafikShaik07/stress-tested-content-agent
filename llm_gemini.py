"""Gemini adapter: turns our neutral message list into Gemini function-calling requests."""
from __future__ import annotations

import os

from google import genai
from google.genai import types

from agent import LLMReply

MODEL = "gemini-2.5-flash"


class GeminiLLM:
    def __init__(self, system_prompt: str, tool_functions: list, model: str = MODEL):
        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        self.model = model
        self.config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=tool_functions or None,  # only the allowed tools are ever shown to the model
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.2,
        )

    @staticmethod
    def _to_contents(messages: list[dict]) -> list:
        contents = []
        for m in messages:
            if m["role"] == "user":
                contents.append(types.Content(role="user", parts=[types.Part.from_text(text=m["text"])]))
            elif m["role"] == "model":
                contents.append(
                    m["raw"]
                    or types.Content(
                        role="model",
                        parts=[types.Part.from_function_call(name=n, args=a) for n, a in m["tool_calls"]],
                    )
                )
            else:  # tool results
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(name=n, response={"result": r})
                            for n, r in m["results"]
                        ],
                    )
                )
        return contents

    def __call__(self, messages: list[dict]) -> LLMReply:
        response = self.client.models.generate_content(
            model=self.model, contents=self._to_contents(messages), config=self.config
        )
        content = response.candidates[0].content
        parts = (content.parts if content else None) or []
        text = "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False))
        calls = [(c.name, dict(c.args or {})) for c in (response.function_calls or [])]

        usage = response.usage_metadata
        tokens_in = (usage.prompt_token_count or 0) if usage else 0
        tokens_out = ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else 0
        return LLMReply(text=text, tool_calls=calls, tokens_in=tokens_in, tokens_out=tokens_out, raw=content)
