# Agent Factory on Google Cloud — BRD to Production

**From approved Google Doc BRDs to verified production releases — planned, coded, tested, and reviewed by an AI Agent Factory with strict human gates.**

This repository showcases the end-to-end agentic SDLC architecture, security boundaries, developer workflows, and Google Cloud GitOps setup behind **Agent Factory on Google Cloud**. Agents can create issues, branches, pull requests, and preview deployments; every step after that—merging to `main` and promoting to production—requires a person.

---

## System Architecture

Agent Factory runs as a multi-project **Autonomous SDLC** powered by **Antigravity 2.0** and **Gemini 4** (`Carbon` planner · `Neon` coder & reviewer · `Hydrogen` tester) on **Vertex AI Agent Engine**, backed by **Secure Source Manager**, **Cloud Build Private Pools**, **Binary Authorization**, and **Cloud Deploy**.

![Agent Factory on Google Cloud Architecture](./assets/agent-factory-architecture.png)

> Editable Figma sources: [Architecture (Figma Design)](https://www.figma.com/design/VfdH7i0efnnXjcWte58S5n?node-id=3-2) · [Flowchart (FigJam)](https://www.figma.com/board/b4bvcRI9L39s6v2cpbtznW) · Local exports: [`agent-factory-architecture.png`](./assets/agent-factory-architecture.png) (`3840×2520`) · [`agent-factory-architecture.svg`](./assets/agent-factory-architecture.svg)

See [`agent-factory-architecture.md`](./agent-factory-architecture.md) for the full technical design document, trust boundaries, Antigravity 2.0 & ADK command reference, headless CI review setup, and Mermaid fallback diagram.

---

## Four Human Gates

| Gate | Where | What a Person Decides | Enforcement |
|---|---|---|---|
| **1. BRD Approval** | Google Doc | Requirements are ready to become engineering work | Native Google Docs Approvals API verification in converter |
| **2. `agent-ready` Label** | Secure Source Manager | Which issues agents are authorized to build | SSM repo permissions + dispatcher actor allowlist (`/agent`) |
| **3. PR Merge** | Secure Source Manager | Whether agent or human code enters `main` | Branch protection: `CODEOWNERS` approval + required Cloud Build checks |
| **4. Production Promotion** | Cloud Deploy | Whether a verified release reaches production | Cloud Deploy manual approval gate + Binary Authorization policy |

---

## GCP Project Topology & GitOps Mirroring

| Project | Role | Key Services |
|---|---|---|
| **`zysobi`** | Gemini Enterprise & Agents | **Gemini Enterprise** (`global-gemini-enterprise`, Discovery Engine + Vertex AI) hosting the user-facing Gemini agents (Gemini BRD Assistant, BRD-to-Issues Agent, Factory Status interface) |
| **`zy-af-factory-prod`** | Production Agent Factory | BRD → Issues Converter (Cloud Run), Dispatcher (5m poll + `/agent` webhook, atomic leases), Vertex AI Agent Engine (`Carbon`, `Neon`, `Hydrogen`, Status Agent), SSM MCP Server, CodeMender |
| **`zy-af-factory-dev`** | Isolated Developer Sandbox | Cloud Workstations (SSH via IAP tunnel + Antigravity 2.0), `adk web` personal sandbox repos, `factory-dev-coder` SA |
| **`zy-af-source-ci`** | Source & Private CI | Secure Source Manager (`agent-factory-ssm`), Cloud Build Private Pool (tests, trusted-base `agy -p` AI review, `Fixes: #N`), Artifact Registry, Binary Authorization |
| **`zy-af-app-staging`** | Pre-Production Verification | 0%-traffic ephemeral PR preview revisions, staging canary + synthetic load suite, read-only Verification Agent |
| **`zy-af-app-prod`** | Production Runtime | Manual Cloud Deploy promotion gate, Binary Authorization admission, production canary → 100% |

### GitHub → Secure Source Manager Sync

Commits pushed to `main` on GitHub automatically fast-forward mirror to **Secure Source Manager** (`agent-factory-ssm` in `zy-af-source-ci`) via GitHub Actions and keyless **Workload Identity Federation** (`.github/workflows/mirror-to-ssm.yml`).

---

## Design Principles

- **Agents build, humans merge and promote:** Agents operate on scoped `agent/*` and `security/*` branches with capped retries and token budgets, never bypassing `CODEOWNERS` review or Cloud Deploy production approval.
- **Trusted-base AI code review:** Cloud Build loads `.agents/AGENTS.md`, `.agents/review.schema.json`, `.agents/hooks.json`, and `Makefile` strictly from `origin/main`—treating PR diffs strictly as untrusted data.
- **Per-agent least privilege:** `Carbon` (read-only planner), `Neon` (branch writer), `Hydrogen` (test runner), `Factory Status Agent` (read-only), and `Verification Agent` (read-only metrics/logs, fail-closed) each run with scoped identities.
- **Same developer and CI inner loop:** Engineers connect Antigravity 2.0 over IAP SSH to Cloud Workstations and run the exact same `make test`, `make e2e`, `make check`, and `adk eval` gates enforced in CI.
