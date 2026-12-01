# Waypoint

[![Checks](https://github.com/InfinityAbhi/waypoint-browser-agent/actions/workflows/checks.yml/badge.svg)](https://github.com/InfinityAbhi/waypoint-browser-agent/actions/workflows/checks.yml)

A goal-directed browser agent with independently checked completion. It observes a real
Chromium page, chooses an action from the current links and search forms, navigates, and
repeats until visible evidence satisfies the goal or an execution budget is exhausted.

The model cannot declare success by itself. Each goal specifies a permitted origin,
destination path and required visible evidence. The runner verifies those conditions
after navigation and records the outcome, action history, final screenshot and Playwright trace.

![Verified browser result](docs/browser-result.png)

## Run the local demonstration

Requires Python 3.12, [uv](https://docs.astral.sh/uv/) and Chromium.

```bash
uv sync --frozen
uv run playwright install chromium
uv run waypoint demo
```

On Linux, use `uv run playwright install --with-deps chromium`.
The demo starts a temporary local service desk with product pages, policies, distractions,
loops and search. It shuts down when finished. Its lexical navigation baseline needs no model key.

```bash
export LLM_BASE_URL=http://127.0.0.1:11434/v1
export LLM_MODEL=llama3.2:latest
uv run waypoint demo --planner model --output artifacts/model-demo
```

Set `LLM_API_KEY` for authenticated providers. The endpoint must support chat completions
and JSON-schema responses. Variables are documented in `.env.example`, which is not loaded automatically.

## Measured behavior

| Configuration | Completed local tasks | Scope |
|---|---:|---|
| Lexical navigation baseline | 5/5 | Deterministic control |
| Initial model JSON-object adapter | 0/5 | Output-shape failures |
| Schema-constrained model | 4/5 | One stale-element failure |
| Current-page element constraints | 5/5 | Llama 3.2, two actions per task |

[Current model results](reports/model-evaluation.json) ·
[Earlier schema run](reports/model-schema-baseline.json) ·
[JSON-object baseline](reports/model-json-object-baseline.json) ·
[Lexical results](reports/lexical-evaluation.json)

These are five authored integration tasks, not WebArena or general web reliability scores.
Prompts and schema handling were developed against these tasks. They are not a held-out
test set. Negative results are retained to make the changes inspectable.

## Navigate a public site

```bash
uv run waypoint run --planner model \
  --goal examples/python-docs.json --output artifacts/python-docs
```

That goal starts at the Python asyncio documentation and seeks the task cancellation
section. A [recorded Llama 3 run](reports/public-site.json) reached the required page in
one navigation. The [initial premature-finish attempt](reports/public-site-baseline.json)
was rejected by the verifier. This is one public-site smoke test, not a reliability estimate. For a different task, provide JSON with:

```json
{
  "instruction": "Find the published returns policy and required receipt",
  "start_url": "https://example.com",
  "allowed_origins": ["https://example.com"],
  "success_path": "/policies/returns",
  "required_text": ["30 days", "receipt"],
  "max_steps": 20,
  "deadline_seconds": 90
}
```

This is a configuration example, not a claim that example.com hosts that policy.
Success criteria must be supplied by the caller independently of the model's response.

## Execution loop

```mermaid
flowchart LR
  G[Goal and constraints] --> O[Observe current page]
  O --> V{Evidence verified?}
  V -->|Yes| S[Save successful result]
  V -->|No| P[Choose observed action]
  P --> N[Validate origin and method]
  N --> B[Bounded GET navigation]
  B --> O
  P --> F[Stop on errors or budgets]
```

Observed links resolve to GET navigations. GET search forms are encoded as URLs.
Arbitrary `onclick` handlers, POST forms, payments, account changes and file uploads are
outside the action space. The agent does not execute model-written JavaScript or selectors.
Element IDs are local to the latest page; the generation schema restricts IDs to that observation.

The network policy checks exact origins, HTTP methods and DNS/IP addresses. HTTP redirects
are rejected before Chromium can follow them; provide canonical destination URLs.
Private and metadata endpoints are blocked. Loopback is enabled only by the controlled
demo/test runner. Service workers, WebSockets and downloads are disabled. Application checks
are not a complete network sandbox: use infrastructure egress controls for untrusted sites.

## Inspect and test

```bash
uv run playwright show-trace artifacts/model-demo/task-1/browser-trace.zip
make check
make test
uv run pip-audit
```

Tests launch actual Chromium for navigation, GET search, false completion, time/step
budgets, injected links and cross-origin redirects. Protocol tests inspect structured
requests and current-page element constraints. Model calls are separate recorded integration checks.

[Experiment design](docs/experiment.md) · [Deployment limits](docs/operations.md)

The action space intentionally focuses on read-only information gathering. It does not
support CAPTCHAs, authenticated workflows, arbitrary UI widgets, shadow DOM or a complete
accessibility tree. Long pages are truncated. A verified text match establishes the configured
predicate, not semantic truth. These boundaries matter when interpreting success rates.
