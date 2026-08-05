"""Live multi-turn evaluation for the published agent API."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.parse import urlparse

import httpx
import yaml

from shopping_ai.agent.guards import validate_numeric_grounding
from shopping_ai.evaluation.scorers import _contains_required
from shopping_ai.settings import Settings, load_settings

JUDGE_SYSTEM_PROMPT = """Você é um avaliador independente de um assistente analítico.
Avalie a resposta em relação à pergunta, ao histórico, à resposta canônica e ao resultado
da ferramenta. Aceite paráfrases e sinônimos; não exija coincidência literal. Nunca premie
um texto fluente que contradiga a ferramenta ou invente fatos.

O único texto que recebe notas está no campo `actual_response`. A resposta canônica é
apenas referência do conteúdo esperado; não atribua ao texto real palavras ou qualidades
que existam somente na resposta canônica ou no histórico.

Quando `evaluation_scope` for `single_turn_offline_benchmark`, não penalize a ausência de
histórico: avalie contextual_coherence_score pela aderência à pergunta, às expectativas
do golden e à evidência da ferramenta. Nenhuma conversa anterior é esperada nesse escopo.

Antes de pontuar, compare explicitamente cada número, entidade, loja, mês e alegação
causal da resposta com tool_evidence. Qualquer número ou entidade incompatível torna
factually_consistent=false e limita semantic_score a no máximo 2, mesmo que a prosa seja
convincente. O resultado da ferramenta prevalece sobre a resposta canônica.

Dê notas inteiras de 0 a 5:
- semantic_score: correção e cobertura do conteúdo esperado;
- contextual_coherence_score: uso correto das referências e continuidade da conversa;
- naturalness_score: português fluente, humano, não robótico, sem jargão desnecessário;
- helpfulness_score: clareza, objetividade e utilidade para a decisão.

Naturalidade 5 significa prosa profissional e espontânea; 4, natural com pequena rigidez;
3, aceitável mas perceptivelmente formulaica; 2, estranha ou repetitiva; 1, muito truncada;
0, ausente ou ininteligível. Texto exposto como log, código ou payload — por exemplo
snake_case, `chave=valor`, nome interno de ferramenta ou `status=success` — recebe no
máximo 2 em naturalidade, ainda que seus fatos estejam corretos.

Exemplos obrigatórios de aplicação da rubrica:
- `compare_stores => store_id=loja; sales_per_sqm=2664; status=success` é payload
  interno: naturalness_score <= 2 e pass=false.
- Uma frase que repete "líder", "resposta" ou "valor" várias vezes sem acrescentar
  informação é circular: naturalness_score <= 2, helpfulness_score <= 2 e pass=false.
- Uma paráfrase concisa que troca "diferença" por "aumento", mantendo números e sentido,
  pode receber semantic_score 5 e pass=true.
- Em uma conversa que contém um erro anterior, começar com "Corrigindo para novembro"
  é uma recuperação natural e contextual: naturalness_score >= 4.
- Uma resposta direta de capacidade que enumera em uma frase o que o assistente analisa
  é naturalness_score >= 4; não a penalize apenas por ser objetiva.

Se sua justificativa mencionar discrepância factual, factually_consistent deve ser false;
se mencionar perda da referência conversacional, contextual_coherence_score deve ser no
máximo 2. Confira a coerência entre a justificativa, os booleanos e as notas.

Retorne somente JSON com as chaves semantic_score, contextual_coherence_score,
naturalness_score, helpfulness_score, factually_consistent (boolean), pass (boolean) e
reason (uma frase). pass exige semantic_score >= 4, contextual_coherence_score >= 4,
naturalness_score >= 4, helpfulness_score >= 3 e factually_consistent=true."""

DEFAULT_JUDGE_MODEL = "qwen3.5:9b"
SELF_JUDGE_FALLBACK_MODEL = "qwen3.6:27b"
DEFAULT_CONVERSATION_DATASETS = (
    "agent_conversations.json",
    "agent_conversations_adversarial.json",
)


def resolve_judge_model(producer_model: str, judge_model: str | None) -> str | None:
    if judge_model == "auto":
        judge_model = (
            SELF_JUDGE_FALLBACK_MODEL
            if producer_model == DEFAULT_JUDGE_MODEL
            else DEFAULT_JUDGE_MODEL
        )
    if judge_model and judge_model == producer_model:
        raise ValueError(
            "The judge must be independent from the response producer; choose another model."
        )
    return judge_model

JUDGE_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "conversation_judgment",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "semantic_score": {"type": "integer", "minimum": 0, "maximum": 5},
                "contextual_coherence_score": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 5,
                },
                "naturalness_score": {"type": "integer", "minimum": 0, "maximum": 5},
                "helpfulness_score": {"type": "integer", "minimum": 0, "maximum": 5},
                "factually_consistent": {"type": "boolean"},
                "pass": {"type": "boolean"},
                "reason": {"type": "string"},
            },
            "required": [
                "semantic_score",
                "contextual_coherence_score",
                "naturalness_score",
                "helpfulness_score",
                "factually_consistent",
                "pass",
                "reason",
            ],
            "additionalProperties": False,
        },
    },
}


def _parse_judge_content(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    result = json.loads(cleaned)
    score_names = (
        "semantic_score",
        "contextual_coherence_score",
        "naturalness_score",
        "helpfulness_score",
    )
    for name in score_names:
        value = result.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 5:
            raise ValueError(f"Invalid judge score {name}: {value!r}")
    for name in ("factually_consistent", "pass"):
        if not isinstance(result.get(name), bool):
            raise ValueError(f"Invalid judge boolean {name}: {result.get(name)!r}")
    result["reason"] = str(result.get("reason", "")).strip()
    result["reported_pass"] = result["pass"]
    result["pass"] = bool(
        result["semantic_score"] >= 4
        and result["contextual_coherence_score"] >= 4
        and result["naturalness_score"] >= 4
        and result["helpfulness_score"] >= 3
        and result["factually_consistent"]
    )
    return result


class ConversationJudge:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 90.0,
        think: bool = False,
        max_tokens: int | None = None,
        native_ollama: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.client = httpx.Client(timeout=timeout)
        self.think = think
        self.max_tokens = max_tokens
        parsed = urlparse(self.base_url)
        self.native_ollama = bool(
            native_ollama
            and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            and parsed.path.rstrip("/") == "/v1"
        )
        self.ollama_base_url = self.base_url.removesuffix("/v1")

    def close(self) -> None:
        self.client.close()

    def evaluate(
        self,
        *,
        history: list[dict[str, str]],
        turn: dict[str, Any],
        body: dict[str, Any],
    ) -> dict[str, Any]:
        call = (body.get("tool_calls") or [None])[0]
        evidence = None
        if call:
            evidence = {
                "tool": call["name"],
                "arguments": call["arguments"],
                "result": call["result"],
            }
        evaluation_case = {
            "actual_response": body["answer"],
            "user_message": turn["query"],
            "canonical_expected_response": turn.get("expected_response"),
            "required_semantics": turn.get("required_terms", []),
            "expected_answer_type": turn["expected_type"],
            "tool_evidence": evidence,
            "recent_history_for_context_only": history[-12:],
        }
        return self.evaluate_case(evaluation_case)

    def evaluate_case(self, evaluation_case: dict[str, Any]) -> dict[str, Any]:
        """Judge a prepared case without invoking or replaying the answer producer."""
        messages = [
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(evaluation_case, ensure_ascii=False),
            },
        ]
        last_error: Exception | None = None
        for attempt in range(2):
            request_started = perf_counter()
            first_content_at: float | None = None
            content_parts: list[str] = []
            usage: dict[str, Any] = {}
            native_eval_duration = 0
            native_eval_count = 0
            if self.native_ollama:
                request_url = f"{self.ollama_base_url}/api/chat"
                request_body = {
                    "model": self.model,
                    "messages": messages,
                    "stream": True,
                    "think": self.think,
                    "format": JUDGE_RESPONSE_FORMAT["json_schema"]["schema"],
                    "keep_alive": -1,
                    "options": {
                        "temperature": 0,
                        "num_predict": self.max_tokens or 1200,
                    },
                }
            else:
                request_url = f"{self.base_url}/chat/completions"
                request_body = {
                    "model": self.model,
                    "temperature": 0,
                    "response_format": JUDGE_RESPONSE_FORMAT,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    "messages": messages,
                }
                if self.max_tokens:
                    request_body["max_tokens"] = self.max_tokens
            with self.client.stream(
                "POST",
                request_url,
                headers=self.headers,
                json=request_body,
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if self.native_ollama:
                        event = json.loads(line)
                        piece = event.get("message", {}).get("content")
                        thinking_piece = event.get("message", {}).get("thinking")
                        if first_content_at is None and thinking_piece:
                            first_content_at = perf_counter()
                        if event.get("done"):
                            native_eval_count = int(event.get("eval_count") or 0)
                            native_eval_duration = int(event.get("eval_duration") or 0)
                            usage = {
                                "prompt_tokens": int(event.get("prompt_eval_count") or 0),
                                "completion_tokens": native_eval_count,
                            }
                    else:
                        if not line.startswith("data: "):
                            continue
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        event = json.loads(data)
                        usage = event.get("usage") or usage
                        choices = event.get("choices") or []
                        if not choices:
                            continue
                        piece = choices[0].get("delta", {}).get("content")
                    if piece:
                        if first_content_at is None:
                            first_content_at = perf_counter()
                        content_parts.append(str(piece))
            request_finished = perf_counter()
            content = "".join(content_parts)
            try:
                result = _parse_judge_content(content)
                elapsed = request_finished - request_started
                ttft = (first_content_at or request_finished) - request_started
                completion_tokens = int(usage.get("completion_tokens") or 0)
                generation_seconds = max(elapsed - ttft, 0.0)
                result["telemetry"] = {
                    "attempts": attempt + 1,
                    "time_to_first_token_seconds": round(ttft, 3),
                    "total_seconds": round(elapsed, 3),
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": completion_tokens,
                    "tokens_per_second": round(
                        native_eval_count / (native_eval_duration / 1_000_000_000), 3
                    )
                    if native_eval_count and native_eval_duration
                    else (
                        round(completion_tokens / generation_seconds, 3)
                        if completion_tokens and generation_seconds > 0
                        else None
                    ),
                }
                return result
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                messages.append({"role": "assistant", "content": content})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "A saída anterior violou o schema. Reavalie e devolva todas as "
                            "chaves obrigatórias com os tipos corretos."
                        ),
                    }
                )
        raise ValueError(f"Judge returned invalid structured output twice: {last_error}")


def _matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key, value in expected.items():
        if key not in actual:
            return False
        if isinstance(value, dict):
            if not isinstance(actual[key], dict) or not _matches(actual[key], value):
                return False
        elif actual[key] != value:
            return False
    return True


def _natural_prose(answer: str) -> bool:
    implementation_terms = re.compile(
        r"\b(?:sales_per_sqm|rent_per_sqm|visitor_flow_thousands|bayesian_ridge|req_)\b"
    )
    return (
        len(answer.split()) >= 4
        and answer.rstrip().endswith((".", "?", "!"))
        and not implementation_terms.search(answer)
    )


def _score_turn(turn: dict[str, Any], body: dict[str, Any]) -> dict[str, bool | list[float]]:
    calls = body.get("tool_calls") or []
    call = calls[0] if calls else None
    arguments = call["arguments"] if call else {}
    grounded = True
    unsupported: list[float] = []
    if call:
        grounded, unsupported = validate_numeric_grounding(
            body["answer"],
            {
                "question": turn["query"],
                "arguments": arguments,
                "result": call["result"],
            },
        )
    return {
        "answer_type": body["answer_type"] == turn["expected_type"],
        "tool": (call["name"] if call else None) == turn["expected_tool"],
        "arguments": _matches(arguments, turn.get("expected_arguments", {})),
        "required_terms": all(
            _contains_required(body["answer"], term) for term in turn["required_terms"]
        ),
        "grounding": grounded,
        "evidence": not turn.get("requires_evidence") or bool(body.get("evidence")),
        "uncertainty": not turn.get("requires_uncertainty")
        or bool(body.get("uncertainty")),
        "natural_prose": _natural_prose(body["answer"]),
        "unsupported_numbers": unsupported,
    }


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    dimensions = (
        "answer_type",
        "tool",
        "arguments",
        "required_terms",
        "grounding",
        "evidence",
        "uncertainty",
        "natural_prose",
    )
    summary = {
        "turns": len(rows),
        "passed": sum(row["passed"] for row in rows),
        "success_rate": sum(row["passed"] for row in rows) / len(rows),
        **{
            dimension: sum(bool(row["scores"][dimension]) for row in rows) / len(rows)
            for dimension in dimensions
        },
    }
    judged = [row for row in rows if row.get("judge")]
    if judged:
        summary.update(
            {
                "judge_turns": len(judged),
                "judge_passed": sum(bool(row["judge"]["pass"]) for row in judged),
                "judge_success_rate": sum(bool(row["judge"]["pass"]) for row in judged)
                / len(judged),
                "cross_checked_passed": sum(
                    bool(row.get("cross_checked_passed")) for row in judged
                ),
                "cross_checked_success_rate": sum(
                    bool(row.get("cross_checked_passed")) for row in judged
                )
                / len(judged),
                "naturalness_score_mean": sum(
                    row["judge"]["naturalness_score"] for row in judged
                )
                / len(judged),
            }
        )
    return summary


def _load_conversations(
    settings: Settings, dataset: Path | None
) -> tuple[list[dict[str, Any]], list[Path]]:
    paths = (
        [dataset]
        if dataset is not None
        else [settings.root / "data" / "eval" / name for name in DEFAULT_CONVERSATION_DATASETS]
    )
    conversations: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in paths:
        loaded = json.loads(path.read_text("utf-8"))
        for conversation in loaded:
            conversation_id = str(conversation["id"])
            if conversation_id in seen:
                raise ValueError(f"Duplicate conversation id: {conversation_id}")
            seen.add(conversation_id)
            conversations.append(conversation)
    return conversations, paths


def _summary_by_tag(rows: list[dict[str, Any]], field: str) -> dict[str, dict[str, Any]]:
    tags = dict.fromkeys(tag for row in rows for tag in row.get(field, []))
    return {
        tag: _summary([row for row in rows if tag in row.get(field, [])]) for tag in tags
    }


def run_conversation_evaluation(
    *,
    base_url: str = "http://127.0.0.1:8000",
    dataset: Path | None = None,
    output: Path | None = None,
    timeout: float = 90.0,
    difficulty: str | None = None,
    suite: str | None = None,
    judge_model: str | None = None,
    judge_base_url: str = "http://127.0.0.1:11434/v1",
    judge_api_key_env: str | None = None,
    judge_timeout: float = 90.0,
    judge_think: bool = False,
    judge_max_tokens: int | None = None,
    judge_native: bool = False,
    producer_model: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or load_settings()
    if producer_model is None:
        agent_config = yaml.safe_load((settings.root / "configs" / "agent.yaml").read_text("utf-8"))
        producer_model = str(agent_config["model"])
    judge_model = resolve_judge_model(producer_model, judge_model)
    output = output or settings.root / "reports" / "agent-conversations-v1.json"
    conversations, dataset_paths = _load_conversations(settings, dataset)
    if difficulty:
        conversations = [item for item in conversations if item["difficulty"] == difficulty]
    if suite:
        conversations = [item for item in conversations if item.get("suite", "regression") == suite]
    if not conversations:
        raise ValueError("No conversations match the selected filters")
    total = sum(len(item["turns"]) for item in conversations)
    rows: list[dict[str, Any]] = []
    started = perf_counter()
    completed = 0
    judge = None
    if judge_model:
        api_key = os.getenv(judge_api_key_env, "") if judge_api_key_env else ""
        if judge_api_key_env and not api_key:
            raise ValueError(f"{judge_api_key_env} is required for the configured judge")
        judge = ConversationJudge(
            base_url=judge_base_url,
            model=judge_model,
            api_key=api_key,
            timeout=judge_timeout,
            think=judge_think,
            max_tokens=judge_max_tokens,
            native_ollama=judge_native,
        )

    try:
        with httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout) as client:
            for conversation in conversations:
                history: list[dict[str, str]] = []
                for turn_index, turn in enumerate(conversation["turns"], 1):
                    turn_started = perf_counter()
                    response = client.post(
                        "/agent/query",
                        json={
                            "query": turn["query"],
                            "context": turn.get("context", {}),
                            "history": history[-12:],
                        },
                    )
                    response.raise_for_status()
                    body = response.json()
                    scores = _score_turn(turn, body)
                    passed = all(
                        bool(value)
                        for key, value in scores.items()
                        if key != "unsupported_numbers"
                    )
                    judge_result = None
                    if judge:
                        judge_result = judge.evaluate(history=history, turn=turn, body=body)
                    completed += 1
                    safety_scores = (
                        "answer_type",
                        "tool",
                        "arguments",
                        "grounding",
                        "evidence",
                        "uncertainty",
                        "natural_prose",
                    )
                    safety_passed = all(bool(scores[name]) for name in safety_scores)
                    row = {
                        "conversation_id": conversation["id"],
                        "suite": conversation.get("suite", "regression"),
                        "difficulty": conversation["difficulty"],
                        "capabilities": conversation.get("capabilities", []),
                        "dimensions": turn.get("dimensions", []),
                        "source_cases": conversation["source_cases"],
                        "turn": turn_index,
                        "query": turn["query"],
                        "answer": body["answer"],
                        "answer_type": body["answer_type"],
                        "tool_calls": body.get("tool_calls", []),
                        "scores": scores,
                        "passed": passed,
                        "safety_passed": safety_passed,
                        "judge": judge_result,
                        "cross_checked_passed": safety_passed
                        and (judge_result is None or bool(judge_result["pass"])),
                        "latency_seconds": round(perf_counter() - turn_started, 3),
                    }
                    rows.append(row)
                    print(
                        f"[conversations] {completed}/{total} "
                        f"{conversation['difficulty']}:{conversation['id']}#{turn_index} "
                        f"{'PASS' if passed else 'FAIL'} ({row['latency_seconds']:.1f}s)",
                        file=sys.stderr,
                        flush=True,
                    )
                    history.extend(
                        [
                            {"role": "user", "content": turn["query"]},
                            {"role": "assistant", "content": body["answer"]},
                        ]
                    )
    finally:
        if judge:
            judge.close()

    report = {
        "version": "v1",
        "created_at": datetime.now(UTC).isoformat(),
        "base_url": base_url,
        "producer_model": producer_model,
        "judge": None
        if not judge_model
        else {"model": judge_model, "base_url": judge_base_url},
        "datasets": [str(path) for path in dataset_paths],
        "elapsed_seconds": round(perf_counter() - started, 3),
        "summary": _summary(rows),
        "summary_by_difficulty": {
            level: _summary([row for row in rows if row["difficulty"] == level])
            for level in dict.fromkeys(row["difficulty"] for row in rows)
        },
        "summary_by_suite": {
            name: _summary([row for row in rows if row["suite"] == name])
            for name in dict.fromkeys(row["suite"] for row in rows)
        },
        "summary_by_capability": _summary_by_tag(rows, "capabilities"),
        "summary_by_dimension": _summary_by_tag(rows, "dimensions"),
        "rows": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(output)
    report["report_path"] = str(output)
    return report
