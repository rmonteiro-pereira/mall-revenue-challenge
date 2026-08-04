"""FastAPI application factory and middleware."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from time import perf_counter

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from shopping_ai.agent.service import AgentService
from shopping_ai.agent.tools import AgentTools
from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.api.routes import router
from shopping_ai.modeling.service import PredictionService
from shopping_ai.observability import bind_request_id, configure_logging, get_logger
from shopping_ai.providers.llm import OpenAICompatibleProvider
from shopping_ai.settings import load_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    load_dotenv(settings.root / ".env", override=False)
    configure_logging(settings.log_level, settings.log_format)
    analytics = AnalyticsService(settings)
    predictions = PredictionService(settings)
    app.state.analytics = analytics
    app.state.predictions = predictions
    agent_config = yaml.safe_load(
        (settings.root / "configs" / "agent.yaml").read_text(encoding="utf-8")
    )
    provider = None
    if agent_config.get("provider") != "deterministic":
        provider = OpenAICompatibleProvider(
            base_url=str(agent_config["base_url"]),
            model=str(agent_config["model"]),
            api_key=os.getenv(str(agent_config.get("api_key_env", "")), ""),
            max_tokens=int(agent_config.get("max_tokens", 350)),
            timeout_seconds=float(agent_config.get("timeout_seconds", 30)),
        )
    app.state.agent = AgentService(
        AgentTools(analytics, predictions),
        provider=provider,
        provider_routing=agent_config.get("routing") == "provider",
    )
    yield


app = FastAPI(title="Shopping Intelligence API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(router)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = bind_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = request_id
    started = perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    get_logger("shopping_ai.api").info(
        "request_completed",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round((perf_counter() - started) * 1000, 2),
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", bind_request_id())
    get_logger("shopping_ai.api").exception("request_failed", error_type=type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "error": "operation_unavailable",
            "message": "A operação não pôde ser concluída.",
            "request_id": request_id,
        },
    )
