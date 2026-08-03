from shopping_ai.cli import build_parser


def test_cli_includes_pipeline_quality_and_api() -> None:
    parser = build_parser()
    for command in (
        "pipeline",
        "quality",
        "analytics",
        "train",
        "evaluate",
        "benchmark",
        "bench",
        "powerbi",
        "web",
        "all",
        "serve",
    ):
        args = parser.parse_args([command])
        assert callable(args.handler)
