# Contributing

Thank you for helping make resume assistance free and accessible.

## Ground rules

- Do not add login, payments, or account-based storage.
- Never commit API keys or real candidate resumes.
- Keep tailoring honest: no fabricated skills or metrics.
- Preserve the ADK playground and MCP tools unless a change is required for safety.

## Setup

```bash
cp .env.example .env
make install
make frontend
make test
```

## Pull requests

1. Fork and create a branch.
2. Add or update tests for behavior changes.
3. Run `make lint`, `make typecheck`, and `make test`.
4. Describe user-facing changes and any privacy impact.

## Adding a new agent

1. Add a focused module under `app/features/` or `app/pipeline/`.
2. Keep prompts in `app/prompts.py` and bump `PROMPT_VERSION`.
3. Validate structured output with Pydantic schemas.
4. Add regression cases under `tests/eval/`.
5. If the agent needs tools, expose deterministic helpers through `app/mcp_server.py`.
6. Wire a FastAPI route in `app/api.py` and a UI entry if the feature is public.

## Reporting bugs

Open a GitHub issue with reproduction steps, expected behavior, and logs that do **not** include resume contents.
