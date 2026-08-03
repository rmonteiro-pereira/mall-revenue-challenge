.PHONY: setup all test api web

setup:
	uv sync --all-extras
	cd apps/web && npm ci

all:
	uv run --no-sync shopping all

test:
	uv run --no-sync pytest -q
	cd apps/web && npm run typecheck && npm run build

api:
	uv run --no-sync shopping serve

web:
	cd apps/web && npm run dev

