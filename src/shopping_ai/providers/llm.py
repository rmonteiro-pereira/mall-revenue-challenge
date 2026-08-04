"""Interchangeable LLM provider boundary."""

from __future__ import annotations

import json
from typing import Any, Protocol

import httpx


class LLMProvider(Protocol):
    async def select_tool(
        self,
        query: str,
        tools: list[str],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, dict[str, Any]]: ...

    async def compose(
        self,
        query: str,
        tool_name: str,
        payload: dict[str, Any],
        history: list[dict[str, str]] | None = None,
    ) -> str: ...


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, model: str, api_key: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    async def _complete(self, messages: list[dict[str, str]]) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={"model": self.model, "messages": messages, "temperature": 0},
            )
            response.raise_for_status()
            return str(response.json()["choices"][0]["message"]["content"])

    async def select_tool(
        self,
        query: str,
        tools: list[str],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        content = await self._complete(
            [
                {
                    "role": "system",
                    "content": (
                        "Choose exactly one allowed tool. Return JSON with name and arguments. "
                        "Allowed: " + ", ".join(tools)
                    ),
                },
                *(history or []),
                {"role": "user", "content": query},
            ]
        )
        parsed = json.loads(content)
        if parsed.get("name") not in tools:
            raise ValueError("Provider selected a tool outside the allowlist.")
        return parsed["name"], parsed.get("arguments", {})

    async def compose(
        self,
        query: str,
        tool_name: str,
        payload: dict[str, Any],
        history: list[dict[str, str]] | None = None,
    ) -> str:
        return await self._complete(
            [
                {
                    "role": "system",
                    "content": (
                        "Answer naturally in Portuguese using only the supplied JSON. "
                        "Use the conversation only to understand references and tone. "
                        "Do not repeat old numbers unless they also occur in the supplied JSON. "
                        "Do not add calculations or causal claims. Write one to three complete "
                        "sentences, without snake_case or implementation jargon. Format monetary "
                        "values as Brazilian reais, use comma as the decimal separator, show at "
                        "most two decimal places and include /m² when the metric is per square "
                        "meter."
                    ),
                },
                *(history or []),
                {
                    "role": "user",
                    "content": (
                        f"Question: {query}\nTool: {tool_name}\n"
                        f"JSON: {json.dumps(payload, ensure_ascii=False)}"
                    ),
                },
            ]
        )
