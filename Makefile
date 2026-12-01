.PHONY: install check test demo
install:
	uv sync --frozen
check:
	uv run ruff check src tests
	uv run ruff format --check src tests
test:
	uv run pytest --cov=waypoint --cov-report=term-missing
demo:
	uv run playwright install chromium
	uv run waypoint demo
