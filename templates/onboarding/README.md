# Onboarding a New Repository to Agent Factory

Use this starter template to onboard any new `traditional` or `agentic` repository into the unified Agent Factory SDLC (Four Human Gates, SSM triggers, dual-track evals, Cloud Deploy, and CodeMender).

## 5-Minute Onboarding Checklist

1. **Copy starter files** into the target repository:
   - `.agents/app.yaml` (set `app_type: traditional` or `app_type: agentic`)
   - `.cloudbuild/triggers.yaml` (uses the verified scalar regex `includedGitRefs: ^(refs/heads/)?main$`)
2. **Protect `main` in Secure Source Manager (`zy-af-source-ci`)**:
   - Require PR + 1 human review & approval + linear history.
   - Grant `repoPullRequestApprover` to human CODEOWNERS only; grant `repoWriter` to `agent-coder`, `brd-converter`, `dispatcher`, `codemender`, and `repoReader` to `agent-planner`, `agent-tester`, `ci-ai-reviewer`.
3. **Register the repository name** in `ALLOWED_REPOS` env var on `dispatcher` and `ssm-mcp` in `zy-af-factory-prod` (no code changes required).
4. **Add a `Makefile`** implementing `make test` and `make e2e BASE_URL=...` (plus `make eval-smoke` and `make eval-full` if `app_type: agentic`).
5. **Verify KPIs** via `GET https://dispatcher-2og4mixpkq-uc.a.run.app/metrics?repository=<repo-name>`.
