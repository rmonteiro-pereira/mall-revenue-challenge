"""Agent application service with optional provider and tracing."""

from __future__ import annotations

from shopping_ai.agent.contracts import AgentRequest, AgentResponse
from shopping_ai.agent.graph import build_agent_graph
from shopping_ai.agent.tools import AgentTools
from shopping_ai.observability import agent_trace, bind_request_id
from shopping_ai.providers.llm import LLMProvider


class AgentService:
    def __init__(
        self,
        tools: AgentTools | None = None,
        provider: LLMProvider | None = None,
        *,
        provider_routing: bool = False,
    ) -> None:
        self.tools = tools or AgentTools()
        self.provider = provider
        self.graph = build_agent_graph(
            self.tools,
            self.provider,
            provider_routing=provider_routing,
        )

    async def query(self, request: AgentRequest, request_id: str | None = None) -> AgentResponse:
        correlation_id = bind_request_id(request_id)
        with agent_trace(self.tools.analytics.settings.langfuse_enabled):
            result = await self.graph.ainvoke({"request": request, "request_id": correlation_id})
        return AgentResponse.model_validate(result["response"])
