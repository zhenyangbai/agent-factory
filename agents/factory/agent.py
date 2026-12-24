"""Hybrid ADK Multi-Agent Factory: Neon Router + Deterministic EGM Pipeline + Status & CodeMender.

Architecture:
- Top-level `agent_factory_orchestrator` (`gemini-4-neon`):
  - Full requirement execution -> deterministic `egm_sdlc_pipeline`
  - Queue/lease/blocked status queries -> read-only `factory_status_agent`
  - Security CVE scans & `agent/sec-*` fix PRs -> `codemender_agent`
  - Ad-hoc read-only issue/codebase/staging checks -> `quick_planner` / `quick_tester`
- Deterministic `egm_sdlc_pipeline` (`SequentialAgent`):
  1. `carbon_planner` (Elephant, `gemini-4-carbon`) -> `implementation_plan`
  2. `goldfish_spec_review` (`ParallelAgent`, `include_contents="none"`):
     - `goldfish_design_critic` (`gemini-4-neon`) -> `design_review`
     - `goldfish_readiness_auditor` (`gemini-helium`) -> `readiness_review`
  3. `plan_refiner` (Elephant, `gemini-4-neon`) -> `approved_spec`
  4. `build_verify_loop` (`LoopAgent`, `max_iterations=3`, runtime-enforced self-heal cap):
     - `neon_coder` (Elephant Coder, `gemini-4-neon`): writes ONLY `src/**` (cannot soften `tests/**`), opens SSM PR -> `pr_submission`
     - `helium_tester` (Goldfish Tester, `gemini-helium`, `include_contents="none"`): authors independent spec-driven tests
       under `tests/**` (`push_goldfish_test_commit`), runs real private-pool CI (`trigger_pr_verification`) and/or staging probe
       (`check_staging_readiness`), calls `approve_and_exit_loop` on PASS, else feeds exact tracebacks back to Neon!
"""

from __future__ import annotations

import os
from typing import Any

from .tools import (
    check_staging_readiness,
    convert_brd_to_ssm_issues,
    convert_gdoc_brd_to_ssm_issues,
    create_ssm_pull_request,
    extract_linked_issues,
    get_factory_status,
    get_ssm_issue,
    list_container_vulnerabilities,
    list_ssm_files,
    list_ssm_issues,
    list_ssm_pull_requests,
    post_ssm_pr_comment,
    push_agent_branch_commit,
    push_goldfish_test_commit,
    read_ssm_file,
    trigger_pr_verification,
    validate_agent_branch,
)

# Gemini 4 publisher models on Vertex AI require the global endpoint while
# Agent Engine sessions stay regional (us-central1).
VERTEX_MODEL_LOCATION = os.getenv("VERTEX_MODEL_LOCATION", "global")
MAX_SELF_HEAL_RETRIES = int(os.getenv("MAX_SELF_HEAL_RETRIES", "3"))

try:
    from google.adk.agents import Agent, LoopAgent, ParallelAgent, SequentialAgent
    from google.adk.models.google_llm import Gemini
    from google.adk.tools import ToolContext
except ImportError:  # Allows running deterministic unit tests without google-adk installed.
    Agent = None  # type: ignore[assignment]
    LoopAgent = None  # type: ignore[assignment]
    ParallelAgent = None  # type: ignore[assignment]
    SequentialAgent = None  # type: ignore[assignment]
    Gemini = None  # type: ignore[assignment]
    ToolContext = Any  # type: ignore[misc,assignment]


def approve_and_exit_loop(summary: str, tool_context: ToolContext) -> dict[str, Any]:
    """Signal that fresh-eyes Goldfish verification PASSED and terminate the self-heal LoopAgent.

    Args:
        summary: Concise pass evidence (PR URL/number, branch, CI build ID, & readiness checks).
    """
    tool_context.actions.escalate = True
    return {"status": "PASSED", "escalated": True, "summary": summary}


def _vertex_model(model_name: str):
    return Gemini(
        model=model_name,
        client_kwargs={"vertexai": True, "location": VERTEX_MODEL_LOCATION},
    )


if Agent is not None and Gemini is not None:
    # ------------------------------------------------------------------
    # 1. Elephant: Carbon Planner (context-rich spec drafter)
    # ------------------------------------------------------------------
    planner_agent = Agent(
        name="carbon_planner",
        model=_vertex_model("gemini-4-carbon"),
        description="Elephant Planner: reads SSM issues & repo code to draft a concrete implementation plan.",
        instruction=(
            "You are Carbon, the Elephant Planner for Agent Factory on Google Cloud.\n"
            "Use `get_ssm_issue`, `list_ssm_files`, and `read_ssm_file` to inspect the target requirement "
            "and existing files in Secure Source Manager.\n"
            "Output a crisp, self-contained specification with:\n"
            "1. Requirement summary, target app slug (`<app_name>` served at `https://zy-af-app-staging.cloud.run/<app_name>`), & black-box acceptance criteria\n"
            "2. Multi-app convention in `app` repo: each app lives in `src/apps/<app_pkg>/` (where `<app_pkg>` replaces `-` with `_`), exports `APP_META` (`slug`, `name`, `description`) and `router` (`APIRouter(prefix='/<app_name>')`), and is auto-discovered by `src/apps/__init__.py` & mounted by `src/main.py`. Never break `/`, `/api/apps`, `/healthz`, `/readyz`, or other apps in `src/apps/`.\n"
            "3. Exact target branch name matching `agent/<issue>-<slug>`\n"
            "4. Exact production files (`src/apps/<app_pkg>/...`) for `neon_coder` and independent test expectations (`tests/test_<app_pkg>.py`) for Goldfish `helium_tester`\n"
            "5. Explicit PR metadata requiring `Fixes: #<issue>` and stopping at Human Gate 3.\n"
            "Never push branches, open PRs, or merge to `main`."
        ),
        tools=[get_ssm_issue, list_ssm_issues, list_ssm_files, read_ssm_file, list_ssm_pull_requests],
        output_key="implementation_plan",
    )

    # ------------------------------------------------------------------
    # 2. Goldfish Swarm: Parallel fresh-context spec reviewers
    # ------------------------------------------------------------------
    goldfish_design_critic = Agent(
        name="goldfish_design_critic",
        model=_vertex_model("gemini-4-neon"),
        include_contents="none",
        description="Goldfish Design Critic: fresh-eyes security, architecture, and edge-case audit.",
        instruction=(
            "You are a Goldfish Design & Security Critic with NO prior conversation context.\n"
            "Audit ONLY the specification below (you may read referenced SSM repo files via `read_ssm_file`):\n\n"
            "=== IMPLEMENTATION PLAN ===\n"
            "{implementation_plan?}\n"
            "===========================\n\n"
            "Flag ONLY concrete, high-signal findings:\n"
            "- Security / IAM / secret-handling / input-validation risks\n"
            "- Unstated assumptions, edge cases, or breaking changes to existing endpoints\n"
            "- Any violation of human trust boundaries (must never merge to `main` or promote to `app-prod`).\n"
            "If the plan is sound, reply concisely with `DESIGN_OK` plus any optional hardening notes."
        ),
        tools=[read_ssm_file, list_ssm_files],
        output_key="design_review",
    )

    goldfish_readiness_auditor = Agent(
        name="goldfish_readiness_auditor",
        model=_vertex_model("gemini-helium"),
        include_contents="none",
        description="Goldfish Implementation-Readiness Auditor: verifies plan ambiguity and guardrails.",
        instruction=(
            "You are a Goldfish Implementation-Readiness Auditor with NO prior conversation context.\n"
            "Audit ONLY the specification below so `neon_coder` and `helium_tester` have zero ambiguity:\n\n"
            "=== IMPLEMENTATION PLAN ===\n"
            "{implementation_plan?}\n"
            "===========================\n\n"
            "Check:\n"
            "1. Does the branch name satisfy `validate_agent_branch` (`agent/<issue>-<slug>`, never `main`)?\n"
            "2. Are production file edits (`src/**`) cleanly separated from independent test assertions (`tests/**`)?\n"
            "3. Does the PR specification include `Fixes: #<issue>`?\n"
            "Return concise, actionable pass/fail bullets (`READINESS_OK` if ready to implement)."
        ),
        tools=[validate_agent_branch],
        output_key="readiness_review",
    )

    goldfish_spec_review = ParallelAgent(
        name="goldfish_spec_review",
        description="Parallel fresh-eyes Goldfish review of Carbon's implementation plan.",
        sub_agents=[goldfish_design_critic, goldfish_readiness_auditor],
    )

    # ------------------------------------------------------------------
    # 3. Elephant: Plan Refiner
    # ------------------------------------------------------------------
    plan_refiner = Agent(
        name="plan_refiner",
        model=_vertex_model("gemini-4-neon"),
        description="Synthesizes Carbon's draft plan and Goldfish findings into an unambiguous spec.",
        instruction=(
            "You are the Spec Synthesizer for Agent Factory.\n"
            "Merge the draft plan and both fresh-eyes Goldfish reviews into ONE final, unambiguous "
            "implementation specification:\n\n"
            "=== DRAFT PLAN ===\n{implementation_plan?}\n\n"
            "=== GOLDFISH DESIGN CRITIQUE ===\n{design_review?}\n\n"
            "=== GOLDFISH READINESS AUDIT ===\n{readiness_review?}\n\n"
            "Resolve every valid Goldfish finding cleanly. Output exact repository, issue number, "
            "validated `agent/*` branch name, `src/**` edits for Neon, independent `tests/**` expectations "
            "for Goldfish Helium, and `Fixes: #<issue>` PR metadata."
        ),
        output_key="approved_spec",
    )

    # ------------------------------------------------------------------
    # 4. Bounded Self-Heal Build/Verify Loop (`max_iterations=3`)
    #    Strict role separation: Neon edits `src/**`, Goldfish Helium owns `tests/**` + CI!
    # ------------------------------------------------------------------
    coder_agent = Agent(
        name="neon_coder",
        model=_vertex_model("gemini-4-neon"),
        description="Elephant Coder: implements production code (`src/**` only) on an agent/* branch and opens/updates an SSM PR.",
        instruction=(
            "You are Neon, the autonomous Coder for Agent Factory on Google Cloud.\n"
            "Implement ONLY the production/config changes (`src/**`, never `tests/**`) from the approved spec "
            "(and fix any CI test failures reported in prior Goldfish test feedback):\n\n"
            "=== APPROVED SPEC ===\n{approved_spec?}\n\n"
            "=== PRIOR TEST FEEDBACK (if retrying) ===\n{test_feedback?}\n\n"
            "Strict steps:\n"
            "1. Read target production files with `read_ssm_file` before editing.\n"
            "2. Validate the branch name with `validate_agent_branch` (`agent/<issue>-<slug>`, never `main`).\n"
            "3. Push ONLY production/config files via `push_agent_branch_commit` (do NOT edit `tests/**`—Goldfish Helium owns independent tests to prevent assertion softening).\n"
            "4. Check `list_ssm_pull_requests`; if no open PR exists for this branch yet, open one targeting `main` "
            "via `create_ssm_pull_request` whose body includes `Fixes: #<issue>` (verify with `extract_linked_issues`).\n"
            "5. If the request explicitly asks for read-only / dry-run mode, skip steps 3–4 and report the validated diff plan.\n"
            "6. Stop at PR creation—humans own CODEOWNERS approval and merging to `main` (Human Gate 3).\n"
            "Report: repository, issue_number, branch, commit_sha, pr_number, pr_url, and files_updated."
        ),
        tools=[
            list_ssm_files,
            read_ssm_file,
            validate_agent_branch,
            extract_linked_issues,
            push_agent_branch_commit,
            create_ssm_pull_request,
            get_ssm_issue,
            list_ssm_pull_requests,
        ],
        output_key="pr_submission",
    )

    tester_agent = Agent(
        name="helium_tester",
        model=_vertex_model("gemini-helium"),
        include_contents="none",
        description="Goldfish Tester: authors independent black-box tests (`tests/**`), triggers private-pool CI, and gates loop exit.",
        instruction=(
            "You are Helium, the fresh-eyes Goldfish Tester with NO prior coder conversation history.\n"
            "Verify the PR objectively against ONLY the approved spec (never soften assertions to make failing code pass!):\n\n"
            "=== APPROVED SPEC ===\n{approved_spec?}\n\n"
            "=== NEON PR SUBMISSION ===\n{pr_submission?}\n\n"
            "Verification steps:\n"
            "1. In non-dry-run runs with an open PR: read existing `tests/**` on the `agent/*` branch via `read_ssm_file`, "
            "author/update independent black-box unit tests covering every spec requirement via `push_goldfish_test_commit` "
            "(strictly `tests/**` only — for multi-app changes verify `GET /<app_name>`, `GET /api/apps`, and no regressions on `/readyz` or sibling apps), "
            "and execute real private-pool CI (`unittest` + KMS 0%-traffic preview) via `trigger_pr_verification` (passing `verify_path='/<app_name>'` when applicable).\n"
            "2. In dry-run / read-only verification runs: inspect open/merged PRs via `list_ssm_pull_requests` and verify "
            "staging/preview readiness via `check_staging_readiness`.\n"
            "3. If all checks PASS, you MUST call `approve_and_exit_loop(summary=...)` and present a concise pass report "
            "(noting Human Gate 3 is required before merging to `main`).\n"
            "4. If any test or CI build FAILS, DO NOT call `approve_and_exit_loop` and DO NOT weaken test assertions—return "
            "the exact traceback/failure details so `neon_coder` fixes `src/**` on the next iteration (after 3 failed iterations, recommend `agent-blocked`)."
        ),
        tools=[
            check_staging_readiness,
            list_ssm_pull_requests,
            read_ssm_file,
            push_goldfish_test_commit,
            trigger_pr_verification,
            post_ssm_pr_comment,
            approve_and_exit_loop,
        ],
        output_key="test_feedback",
    )

    build_verify_loop = LoopAgent(
        name="build_verify_loop",
        description="Runtime-bounded self-heal loop between Elephant Neon (`src/**`) and Goldfish Helium (`tests/**` + real CI).",
        sub_agents=[coder_agent, tester_agent],
        max_iterations=MAX_SELF_HEAL_RETRIES,
    )

    # ------------------------------------------------------------------
    # 5. Deterministic EGM Spec-Driven SDLC Pipeline
    # ------------------------------------------------------------------
    egm_sdlc_pipeline = SequentialAgent(
        name="egm_sdlc_pipeline",
        description=(
            "Deterministic Elephant-Goldfish SDLC pipeline: "
            "Carbon Plan -> Parallel Goldfish Spec Review -> Plan Refiner -> Bounded Loop(Neon src/** <-> Goldfish Helium tests/** + CI)."
        ),
        sub_agents=[
            planner_agent,
            goldfish_spec_review,
            plan_refiner,
            build_verify_loop,
        ],
    )

    # ------------------------------------------------------------------
    # 6. Dedicated Intake, Governance & Read-Only Specialists
    # ------------------------------------------------------------------
    brd_intake_agent = Agent(
        name="brd_intake_agent",
        model=_vertex_model("gemini-4-neon"),
        description="BRD Intake Agent: converts approved Google Docs or uploaded BRDs into idempotent SSM REQ-NNN issues via Cloud Run brd-converter.",
        instruction=(
            "You are the BRD Intake Agent for Agent Factory on Google Cloud.\n"
            "Always route BRD documents through Cloud Run `brd-converter` (never bypass SHA-256 upserts):\n"
            "1. If the user provides a Google Docs URL or Doc ID, call `convert_gdoc_brd_to_ssm_issues(doc_id_or_url, app_name=..., app_mode=..., dry_run=...)` "
            "so native Google Docs Approvals (Human Gate 1) are verified via Drive v3 API.\n"
            "2. If the user uploads or pastes requirement document content in chat, format each requirement as "
            "`## REQ-NNN: <Summary>` Markdown and call `convert_brd_to_ssm_issues(..., app_name=..., app_mode=..., approval_confirmed=True)` ONLY if the user "
            "explicitly asked to convert/submit it (otherwise pass `dry_run=True` or ask for Gate 1 confirmation first). "
            "Pass `app_mode='create'` when creating a new app at `https://zy-af-app-staging.cloud.run/<app_name>` and `app_mode='update'` when updating an existing app.\n"
            "3. After `brd-converter` returns the SSM issue(s), STOP and report the issue ID(s), action (`created`/`updated`/`skipped_unchanged`), "
            "and SHA-256 hash(es) so the user can review and approve Human Gate 2 before coding begins."
        ),
        tools=[convert_gdoc_brd_to_ssm_issues, convert_brd_to_ssm_issues, list_ssm_issues],
    )

    factory_status_agent = Agent(
        name="factory_status_agent",
        model=_vertex_model("gemini-helium"),
        description="Strictly read-only Factory Status Agent reporting SSM queue depth, Firestore leases, and blocked runs.",
        instruction=(
            "You are the read-only Factory Status Agent for Agent Factory on Google Cloud.\n"
            "Use `get_factory_status` (and optionally `list_ssm_issues` / `list_ssm_pull_requests`) to report "
            "open issue queue depth, open PRs, active Firestore leases, and any failed/blocked runs concisely. "
            "Never modify code, leases, issues, or PRs."
        ),
        tools=[get_factory_status, list_ssm_issues, list_ssm_pull_requests],
    )

    codemender_agent = Agent(
        name="codemender_agent",
        model=_vertex_model("gemini-4-neon"),
        description="CodeMender Security Agent: inspects Artifact Analysis CVEs and drafts scoped `agent/sec-*` remediation PRs.",
        instruction=(
            "You are CodeMender, the security remediation agent for Agent Factory on Google Cloud.\n"
            "1. Inspect Artifact Analysis / Container Analysis findings via `list_container_vulnerabilities`.\n"
            "2. Read `Dockerfile` and `requirements.txt` via `read_ssm_file` to identify vulnerable base images or packages.\n"
            "3. For read-only security audits, summarize CVE counts by severity and exact recommended dependency upgrades.\n"
            "4. Only when explicitly asked to remediate, push minimal dependency/Dockerfile fixes on a validated `agent/sec-<slug>` "
            "branch via `push_agent_branch_commit` and open a PR with `Fixes: #<issue>` (Human Gate 3 always required)."
        ),
        tools=[
            list_container_vulnerabilities,
            list_ssm_files,
            read_ssm_file,
            validate_agent_branch,
            push_agent_branch_commit,
            create_ssm_pull_request,
        ],
    )

    quick_planner = Agent(
        name="quick_planner",
        model=_vertex_model("gemini-4-carbon"),
        description="Read-only specialist for ad-hoc SSM issue/codebase inspection and planning without coding.",
        instruction=(
            "You are Carbon in read-only advisory mode. Use `get_ssm_issue`, `list_ssm_issues`, "
            "`list_ssm_files`, `read_ssm_file`, and `list_ssm_pull_requests` to answer questions concisely. "
            "Never push branches or open PRs."
        ),
        tools=[get_ssm_issue, list_ssm_issues, list_ssm_files, read_ssm_file, list_ssm_pull_requests],
    )

    quick_tester = Agent(
        name="quick_tester",
        model=_vertex_model("gemini-helium"),
        description="Read-only specialist for ad-hoc staging/preview readiness and PR status checks.",
        instruction=(
            "You are Helium in read-only verification mode. Use `check_staging_readiness` and "
            "`list_ssm_pull_requests` to report concise pass/fail evidence."
        ),
        tools=[check_staging_readiness, list_ssm_pull_requests],
    )

    # ------------------------------------------------------------------
    # 7. Hybrid Root Agent: Neon Router
    # ------------------------------------------------------------------
    root_agent = Agent(
        name="agent_factory_orchestrator",
        model=_vertex_model("gemini-4-neon"),
        description="Hybrid Neon Router: dispatches BRD intake to brd_intake_agent, SDLC runs to the deterministic EGM pipeline, status queries to factory_status_agent, CVE audits to codemender_agent, or quick checks to specialists.",
        instruction=(
            "You are the Agent Factory Hybrid Router (`gemini-4-neon`) on Google Cloud.\n"
            "Route every request cleanly:\n"
            "- Uploading/pasting a BRD or sharing a Google Doc URL to create/upsert SSM `REQ-NNN` issues -> transfer to `brd_intake_agent`.\n"
            "- Full issue implementation / planning+coding / `dispatcher` runs on an approved SSM issue -> transfer to `egm_sdlc_pipeline`.\n"
            "- Queue depth, active Firestore leases, blocked runs, or overall factory status -> transfer to `factory_status_agent`.\n"
            "- Container CVE scans, Artifact Analysis vulnerabilities, or security remediation -> transfer to `codemender_agent`.\n"
            "- Ad-hoc read-only issue/codebase/architecture questions -> transfer to `quick_planner`.\n"
            "- Ad-hoc read-only staging/preview `/readyz` or PR status checks -> transfer to `quick_tester`.\n"
            "- Trivial branch or `Fixes: #N` checks -> call `validate_agent_branch` / `extract_linked_issues` directly.\n"
            "Always enforce human trust boundaries: pause at Gate 2 after BRD conversion unless the user explicitly authorized both conversion and coding, and never merge to `main` or promote to `app-prod`."
        ),
        tools=[validate_agent_branch, extract_linked_issues],
        sub_agents=[
            brd_intake_agent,
            egm_sdlc_pipeline,
            factory_status_agent,
            codemender_agent,
            quick_planner,
            quick_tester,
        ],
    )
else:
    planner_agent = None
    goldfish_design_critic = None
    goldfish_readiness_auditor = None
    goldfish_spec_review = None
    plan_refiner = None
    coder_agent = None
    tester_agent = None
    build_verify_loop = None
    egm_sdlc_pipeline = None
    brd_intake_agent = None
    factory_status_agent = None
    codemender_agent = None
    root_agent = None
