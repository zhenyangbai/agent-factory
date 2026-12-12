# Agent Factory Repository Rules

## Branch & PR Conventions
- Feature and agent branches use `agent/<issue-id>-<short-slug>` or `feat/<short-slug>`.
- Every PR description must include `Fixes: #<issue-number>` (unless opened by the scoped `codemender` security identity).
- Never commit secrets, service account keys, or `.env` files. Use Workload Identity Federation or service account impersonation (`AGY_ADC_AUTH=true`).

## Verification Before Pushing
- Run `pytest tests/tools` for fast deterministic tool checks (zero model calls).
- Run `adk eval agents/factory evals/smoke.evalset.json` before opening a PR that modifies prompts, tools, or agent routing.
- Keep `config/local.yaml` pointed at `zy-af-factory-dev` and the `sandbox` SSM repo—never `zy-af-factory-prod` or `app`.
