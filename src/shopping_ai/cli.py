"""Command-line interface for Shopping Intelligence."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from shopping_ai.observability import configure_logging
from shopping_ai.settings import load_settings


def _pipeline(args: argparse.Namespace) -> int:
    from shopping_ai.data.pipeline import run_pipeline

    result = run_pipeline(source=args.source)
    print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0


def _quality(_: argparse.Namespace) -> int:
    settings = load_settings()
    report = settings.artifacts_dir / "dq" / "dq_report.json"
    if not report.exists():
        print("Quality report not found. Run `shopping pipeline` first.", file=sys.stderr)
        return 1
    payload = json.loads(report.read_text(encoding="utf-8"))
    failures = [
        check
        for check in payload["checks"]
        if check["severity"] == "critical" and not check["passed"]
    ]
    warnings = [
        check
        for check in payload["checks"]
        if check["severity"] == "warning" and not check["passed"]
    ]
    print(f"Data quality: {len(failures)} critical failures, {len(warnings)} warnings")
    for check in failures + warnings:
        print(f"- {check['severity']}: {check['name']} — {check['detail']}")
    return 1 if failures else 0


def _analytics(_: argparse.Namespace) -> int:
    from shopping_ai.analytics.eda import run_eda
    from shopping_ai.analytics.pca import run_pca

    paths = {"eda": run_eda(), "pca": run_pca()}
    print(
        json.dumps(
            {
                key: {name: str(path) for name, path in value.items()}
                for key, value in paths.items()
            },
            indent=2,
        )
    )
    return 0


def _train(_: argparse.Namespace) -> int:
    from shopping_ai.modeling.training import train_models

    result = train_models()
    print(json.dumps({key: str(value) for key, value in result.items()}, indent=2))
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    from shopping_ai.evaluation.harness import run_harness

    result = run_harness(track=args.track)
    print(json.dumps({key: value for key, value in result.items() if key != "results"}, indent=2))
    return 0 if all(value == 1.0 for value in result["metrics"].values()) else 1


def _benchmark(args: argparse.Namespace) -> int:
    from shopping_ai.evaluation.benchmark import list_benchmark_models, run_benchmark

    if args.list:
        print(
            json.dumps(
                list_benchmark_models(config_path=args.config, timeout=args.timeout), indent=2
            )
        )
        return 0
    result = run_benchmark(
        models=args.models,
        modes=args.modes,
        repetitions=args.repetitions,
        case_limit=args.case_limit,
        output=args.output,
        execute=args.execute,
        timeout=args.timeout,
        config_path=args.config,
    )
    printable = {key: value for key, value in result.items() if key != "results"}
    if "results" in result:
        printable["models"] = [
            {
                "model": item["model"],
                "error": item.get("error"),
                "summary": item.get("summary"),
                "summary_by_mode": item.get("summary_by_mode"),
                "grammar_vs_native_delta": item.get("grammar_vs_native_delta"),
            }
            for item in result["results"]
        ]
    print(json.dumps(printable, ensure_ascii=False, indent=2))
    return 0


def _conversations(args: argparse.Namespace) -> int:
    from shopping_ai.evaluation.conversations import run_conversation_evaluation

    result = run_conversation_evaluation(
        base_url=args.base_url,
        dataset=args.dataset,
        output=args.output,
        timeout=args.timeout,
        difficulty=args.difficulty,
        suite=args.suite,
        judge_model=args.judge_model,
        judge_base_url=args.judge_base_url,
        judge_api_key_env=args.judge_api_key_env,
        judge_timeout=args.judge_timeout,
        judge_think=args.judge_think,
        judge_max_tokens=args.judge_max_tokens,
        judge_native=args.judge_native,
        producer_model=args.producer_model,
    )
    print(
        json.dumps(
            {
                "summary": result["summary"],
                "summary_by_difficulty": result["summary_by_difficulty"],
                "summary_by_suite": result["summary_by_suite"],
                "summary_by_capability": result["summary_by_capability"],
                "elapsed_seconds": result["elapsed_seconds"],
                "report_path": result["report_path"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result["summary"]["success_rate"] == 1.0 else 1


def _judge_calibration(args: argparse.Namespace) -> int:
    from shopping_ai.evaluation.judge_calibration import run_judge_calibration

    result = run_judge_calibration(
        model=args.model,
        base_url=args.base_url,
        api_key_env=args.api_key_env,
        dataset=args.dataset,
        output=args.output,
        timeout=args.timeout,
        repetitions=args.repetitions,
        think=args.think,
        max_tokens=args.max_tokens,
        native_ollama=args.native,
        case_id=args.case_id,
    )
    print(
        json.dumps(
            {
                "summary": result["summary"],
                "elapsed_seconds": result["elapsed_seconds"],
                "report_path": result["report_path"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result["summary"]["success_rate"] == 1.0 else 1


def _benchmark_judge(args: argparse.Namespace) -> int:
    from shopping_ai.evaluation.benchmark_judge import run_offline_benchmark_judge

    result = run_offline_benchmark_judge(
        source=args.input,
        output=args.output,
        judge_model=args.judge_model,
        judge_base_url=args.judge_base_url,
        judge_api_key_env=args.judge_api_key_env,
        timeout=args.timeout,
        think=args.think,
        max_tokens=args.max_tokens,
        native_ollama=args.native,
        model=args.model,
        mode=args.mode,
        case_limit=args.case_limit,
    )
    print(
        json.dumps(
            {
                "summary": result["summary"],
                "summary_by_producer_mode": result["summary_by_producer_mode"],
                "progress": result["progress"],
                "report_path": result["report_path"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result["progress"]["status"] == "complete" else 1


def _powerbi(args: argparse.Namespace) -> int:
    from shopping_ai.powerbi import build_powerbi, export_support_data, verify_powerbi

    action = getattr(args, "action", "verify")
    if action == "export":
        result: dict = export_support_data()
    elif action == "build":
        result = {**build_powerbi(), **verify_powerbi()}
    else:
        result = verify_powerbi()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _web(args: argparse.Namespace) -> int:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("Node.js and npm are required for the web application.")
    command = "build" if args.build else "dev"
    return subprocess.call([npm, "run", command], cwd=load_settings().root / "apps" / "web")


def _all(args: argparse.Namespace) -> int:
    if _pipeline(args):
        return 1
    if _analytics(args):
        return 1
    if _train(args):
        return 1
    return _evaluate(argparse.Namespace(track=False))


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("shopping_ai.api.main:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shopping",
        description="Pipeline, analytics, models, API and controlled AI agent.",
    )
    parser.add_argument("--log-level", default=None)
    subcommands = parser.add_subparsers(dest="command", required=True)

    pipeline = subcommands.add_parser("pipeline", help="Run Bronze, quality, Silver and Gold.")
    pipeline.add_argument(
        "--source", type=Path, default=None, help="Source CSV; defaults to data/raw."
    )
    pipeline.set_defaults(handler=_pipeline)

    quality = subcommands.add_parser("quality", help="Summarize the latest data-quality report.")
    quality.set_defaults(handler=_quality)

    analytics = subcommands.add_parser("analytics", help="Publish EDA and PCA artifacts.")
    analytics.set_defaults(handler=_analytics)

    train = subcommands.add_parser(
        "train", help="Validate candidates and publish the champion model."
    )
    train.set_defaults(handler=_train)

    evaluate = subcommands.add_parser("evaluate", help="Run deterministic agent evaluation cases.")
    evaluate.add_argument(
        "--track", action="store_true", help="Record aggregate metrics in local MLflow."
    )
    evaluate.set_defaults(handler=_evaluate)

    conversations = subcommands.add_parser(
        "conversations", help="Evaluate live multi-turn agent conversations."
    )
    conversations.add_argument("--base-url", default="http://127.0.0.1:8000")
    conversations.add_argument("--dataset", type=Path, default=None)
    conversations.add_argument("--output", type=Path, default=None)
    conversations.add_argument("--timeout", type=float, default=90.0)
    conversations.add_argument(
        "--difficulty",
        choices=["easy", "medium", "hard", "challenging", "showcase"],
        default=None,
    )
    conversations.add_argument(
        "--suite",
        choices=["regression", "adversarial"],
        default=None,
        help="Run only the stable regression suite or the adversarial challenge suite.",
    )
    conversations.add_argument(
        "--judge-model",
        default=None,
        help="Independent judge model, or 'auto' to avoid self-judging.",
    )
    conversations.add_argument(
        "--producer-model",
        default=None,
        help="Model that produced the answers; defaults to configs/agent.yaml.",
    )
    conversations.add_argument(
        "--judge-base-url", default="http://127.0.0.1:11434/v1"
    )
    conversations.add_argument("--judge-api-key-env", default=None)
    conversations.add_argument("--judge-timeout", type=float, default=90.0)
    conversations.add_argument("--judge-think", action="store_true")
    conversations.add_argument("--judge-max-tokens", type=int, default=None)
    conversations.add_argument(
        "--judge-native",
        action="store_true",
        help="Use native Ollama streaming for judge telemetry experiments.",
    )
    conversations.set_defaults(handler=_conversations)

    judge = subcommands.add_parser(
        "judge-calibration",
        help="Calibrate an LLM judge against labeled adversarial response cases.",
    )
    judge.add_argument("--model", required=True)
    judge.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    judge.add_argument("--api-key-env", default=None)
    judge.add_argument("--dataset", type=Path, default=None)
    judge.add_argument("--output", type=Path, default=None)
    judge.add_argument("--timeout", type=float, default=90.0)
    judge.add_argument("--repetitions", type=int, default=1)
    judge.add_argument("--think", action="store_true")
    judge.add_argument("--max-tokens", type=int, default=None)
    judge.add_argument("--native", action="store_true")
    judge.add_argument("--case-id", default=None)
    judge.set_defaults(handler=_judge_calibration)

    benchmark_judge = subcommands.add_parser(
        "benchmark-judge",
        help="Judge persisted benchmark answers offline without replaying producer models.",
    )
    benchmark_judge.add_argument("--input", type=Path, required=True)
    benchmark_judge.add_argument("--output", type=Path, default=None)
    benchmark_judge.add_argument("--judge-model", default="auto")
    benchmark_judge.add_argument(
        "--judge-base-url", default="http://127.0.0.1:11434/v1"
    )
    benchmark_judge.add_argument("--judge-api-key-env", default=None)
    benchmark_judge.add_argument("--timeout", type=float, default=90.0)
    benchmark_judge.add_argument("--think", action="store_true")
    benchmark_judge.add_argument("--max-tokens", type=int, default=None)
    benchmark_judge.add_argument("--native", action="store_true")
    benchmark_judge.add_argument("--model", default=None)
    benchmark_judge.add_argument(
        "--mode", choices=["grammar", "native"], default=None
    )
    benchmark_judge.add_argument("--case-limit", type=int, default=None)
    benchmark_judge.set_defaults(handler=_benchmark_judge)

    for command in ("benchmark", "bench"):
        benchmark = subcommands.add_parser(
            command,
            help="Run the opt-in multi-LLM Ollama benchmark."
            if command == "benchmark"
            else argparse.SUPPRESS,
        )
        benchmark.add_argument("--models", nargs="+", default=None)
        benchmark.add_argument(
            "--config", type=Path, default=None, help="Benchmark provider YAML configuration."
        )
        benchmark.add_argument(
            "--modes", nargs="+", choices=["grammar", "gramatica", "native"], default=None
        )
        benchmark.add_argument("--repetitions", type=int, default=None)
        benchmark.add_argument("--case-limit", type=int, default=None)
        benchmark.add_argument("--output", type=Path, default=None)
        benchmark.add_argument("--timeout", type=float, default=300.0)
        benchmark.add_argument(
            "--list", action="store_true", help="List locally installed Ollama models."
        )
        benchmark.add_argument(
            "--execute", action="store_true", help="Execute the planned GPU workload."
        )
        benchmark.set_defaults(handler=_benchmark)

    powerbi = subcommands.add_parser(
        "powerbi", help="Build, verify or export support data for the Power BI project."
    )
    powerbi.add_argument(
        "action",
        nargs="?",
        choices=["verify", "build", "export"],
        default="verify",
        help="verify: schema and cross-reference gates; build: regenerate powerbi/ from the "
        "emitters and verify; export: refresh powerbi/dados_apoio/ with the published model.",
    )
    powerbi.set_defaults(handler=_powerbi)

    web = subcommands.add_parser("web", help="Start or build the Next.js application.")
    web.add_argument("--build", action="store_true")
    web.set_defaults(handler=_web)

    all_steps = subcommands.add_parser("all", help="Run pipeline, analytics and model training.")
    all_steps.add_argument(
        "--source", type=Path, default=None, help="Source CSV; defaults to data/raw."
    )
    all_steps.set_defaults(handler=_all)

    serve = subcommands.add_parser("serve", help="Start the FastAPI application.")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", default=8000, type=int)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(handler=_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()
    configure_logging(args.log_level or settings.log_level, settings.log_format)
    try:
        return int(args.handler(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
