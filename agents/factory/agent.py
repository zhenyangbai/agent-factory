"""Hybrid ADK Multi-Agent Factory: Neon Router + Deterministic Elephant-Goldfish (EGM) Pipeline.

Architecture:
- Top-level `agent_factory_orchestrator` (`gemini-4-neon`): handles ad-hoc/interactive requests,
  delegating read-only queries to `quick_planner` / `quick_tester` and full requirement execution
  to the deterministic `egm_sdlc_pipeline`.
- Deterministic `egm_sdlc_pipeline` (`SequentialAgent`):
  1. `carbon_planner` (Elephant, `gemini-4-carbon`): reads SSM issue & repo files -> `implementation_plan`
  2. `goldfish_spec_review` (`ParallelAgent`, `include_contents="none"` fresh-eyes Goldfish reviewers):
     - `goldfish_design_critic` (`gemini-4-neon`): security, edge cases, architecture -> `design_review`
     - `goldfish_readiness_auditor` (`gemini-4-hydrogen`): file paths, branch, `Fixes: #N`, tests -> `readiness_review`
  3. `plan_refiner` (Elephant, `gemini-4-neon`): synthesizes plan + Goldfish findings -> `approved_spec`
  4. `build_verify_loop` (`LoopAgent`, `max_iterations=3`, runtime-enforced self-heal cap):
     - `neon_coder` (Elephant Coder, `gemini-4-neon`): implements `approved_spec` on `agent/*`, opens SSM PR -> `pr_submission`
     - `hydrogen_tester` (Goldfish Tester, `gemini-4-hydrogen`, `include_contents="none"`): fresh-eyes verification against
       `approved_spec` + live SSM PR / staging readiness -> calls `approve_and_exit_loop` on PASS, else writes `test_feedback`.
"""

from __future__ import annotations

import os
from typing import Any

from .tools import (
    check_staging_readiness,
    create_ssm_pull_request,
    extract_linked_issues,
    get_ssm_issue,
    list_ssm_files,
    list_ssm_issues,
    list_ssm_pull_requests,
    post_ssm_pr_comment,
    push_agent_branch_commit,
    read_ssm_file,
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
        summary: Concise pass evidence (PR URL/number, branch, test & readiness checks).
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
            "1. Requirement summary & acceptance criteria\n"
            "2. Exact target branch name matching `agent/<issue>-<slug>`\n"
            "3. Exact repository-relative files to edit, function signatures, and expected unit tests\n"
            "4. Explicit PR metadata requiring `Fixes: #<issue>` and stopping at Human Gate 3.\n"
            "Never push branches, open PRs, or merge to `main`."
        ),
        tools=[get_ssm_issue, list_ssm_issues, list_ssm_files, read_ssm_file, list_ssm_pull_requests],
        output_key="implementation_plan",
    )

    # ------------------------------------------------------------------
    # 2. Goldfish Swarm: Parallel fresh-context spec reviewers
    #    (`include_contents="none"` ensures ZERO prior conversation bias)
    # ------------------------------------------------------------------
    goldfish_design_critic = Agent(
        name="goldfish_design_critic",
        model=_vertex_model("gemini-4-neon"),
        include_contents="none",
        description="Goldfish Design Critic: fresh-eyes security, architecture, and edge-case audit.",
        instruction=(
            "You are a Goldfish Design & Security Critic with NO prior conversation context.\n"
            "Audit ONLY the specification below (you may read referenced SSM repo files via `read_ssm_file` "
            "to verify claims against real code):\n\n"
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
        model=_vertex_model("gemini-4-hydrogen"),
        include_contents="none",
        description="Goldfish Implementation-Readiness Auditor: verifies plan ambiguity and guardrails.",
        instruction=(
            "You are a Goldfish Implementation-Readiness Auditor with NO prior conversation context.\n"
            "Audit ONLY the specification below so `neon_coder` has zero ambiguity:\n\n"
            "=== IMPLEMENTATION PLAN ===\n"
            "{implementation_plan?}\n"
            "===========================\n\n"
            "Check:\n"
            "1. Does the branch name satisfy `validate_agent_branch` (`agent/<issue>-<slug>`, never `main`)?\n"
            "2. Are exact file paths, function/endpoint signatures, and unit test assertions named unambiguously?\n"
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
    # 3. Elephant: Plan Refiner (merges draft + Goldfish critiques -> approved_spec)
    # ------------------------------------------------------------------
    plan_refiner = Agent(
        name="plan_refiner",
        model=_vertex_model("gemini-4-neon"),
        description="Synthesizes Carbon's draft plan and Goldfish findings into an unambiguous spec.",
        instruction=(
            "You are the Spec Synthesizer for Agent Factory.\n"
            "Merge the draft plan and both fresh-eyes Goldfish reviews into ONE final, unambiguous "
            "implementation specification for `neon_coder`:\n\n"
            "=== DRAFT PLAN ===\n{implementation_plan?}\n\n"
            "=== GOLDFISH DESIGN CRITIQUE ===\n{design_review?}\n\n"
            "=== GOLDFISH READINESS AUDIT ===\n{readiness_review?}\n\n"
            "Resolve every valid Goldfish finding cleanly. Output the final spec with exact repository, "
            "issue number, validated `agent/*` branch name, exact file edits, unit tests, and `Fixes: #<issue>` PR body."
        ),
        output_key="approved_spec",
    )

    # ------------------------------------------------------------------
    # 4. Bounded Self-Heal Build/Verify Loop (`max_iterations=3`)
    #    Elephant Coder (`neon_coder`) <-> Goldfish Tester (`hydrogen_tester`)
    # ------------------------------------------------------------------
    coder_agent = Agent(
        name="neon_coder",
        model=_vertex_model("gemini-4-neon"),
        description="Elephant Coder: implements the approved spec on an agent/* branch and opens/updates an SSM PR.",
        instruction=(
            "You are Neon, the autonomous Coder for Agent Factory on Google Cloud.\n"
            "Implement the approved specification below (and address any Goldfish test feedback from a prior iteration):\n\n"
            "=== APPROVED SPEC ===\n{approved_spec?}\n\n"
            "=== PRIOR TEST FEEDBACK (if retrying) ===\n{test_feedback?}\n\n"
            "Strict steps:\n"
            "1. Read target files with `read_ssm_file` before editing.\n"
            "2. Validate the branch name with `validate_agent_branch` (must match `agent/<issue>-<slug>`, never `main`).\n"
            "3. Push clean code + unit test updates onto the `agent/*` branch via `push_agent_branch_commit`.\n"
            "4. Check `list_ssm_pull_requests`; if no open PR exists for this branch yet, open one targeting `main` "
            "via `create_ssm_pull_request` whose body includes `Fixes: #<issue>` (verify with `extract_linked_issues`).\n"
            "5. If the request was read-only / dry-run (explicitly asking NOT to push or open a PR), skip steps 3–4 "
            "and clearly report the validated diff plan.\n"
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
        name="hydrogen_tester",
        model=_vertex_model("gemini-4-hydrogen"),
        include_contents="none",
        description="Goldfish Tester: fresh-eyes verification of Neon's PR submission and staging/preview readiness.",
        instruction=(
            "You are Hydrogen, the fresh-eyes Goldfish Tester with NO prior coder conversation history.\n"
            "Verify ONLY the artifacts below against the approved spec:\n\n"
            "=== APPROVED SPEC ===\n{approved_spec?}\n\n"
            "=== NEON PR SUBMISSION ===\n{pr_submission?}\n\n"
            "Verification steps:\n"
            "1. Inspect open PRs via `list_ssm_pull_requests` (and read changed files on the `agent/*` branch "
            "if needed) to confirm branch naming, `Fixes: #<issue>`, and spec coverage.\n"
            "2. Verify staging or preview Cloud Run readiness via `check_staging_readiness`.\n"
            "3. If all checks PASS (or if this was a dry-run/read-only validation that satisfied every spec check), "
            "you MUST call `approve_and_exit_loop(summary=...)` and then present a concise final pass report "
            "(noting Human Gate 3 is required before merging to `main`).\n"
            "4. If any check FAILS, DO NOT call `approve_and_exit_loop`—return specific, actionable failure details "
            "so `neon_coder` can fix them on the next iteration (after 3 failed iterations, recommend `agent-blocked`)."
        ),
        tools=[
            check_staging_readiness,
            list_ssm_pull_requests,
            read_ssm_file,
            post_ssm_pr_comment,
            approve_and_exit_loop,
        ],
        output_key="test_feedback",
    )

    build_verify_loop = LoopAgent(
        name="build_verify_loop",
        description="Runtime-bounded self-heal loop between Neon (coder) and fresh-eyes Hydrogen (Goldfish tester).",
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
            "Carbon Plan -> Parallel Goldfish Spec Review -> Plan Refiner -> Bounded Loop(Neon Code <-> Goldfish Hydrogen Test)."
        ),
        sub_agents=[
            planner_agent,
            goldfish_spec_review,
            plan_refiner,
            build_verify_loop,
        ],
    )

    # ------------------------------------------------------------------
    # 6. Fast Read-Only Ad-Hoc Specialists (for interactive/status queries)
    # ------------------------------------------------------------------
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
        model=_vertex_model("gemini-4-hydrogen"),
        description="Read-only specialist for ad-hoc staging/preview readiness and PR status checks.",
        instruction=(
            "You are Hydrogen in read-only verification mode. Use `check_staging_readiness` and "
            "`list_ssm_pull_requests` to report concise pass/fail evidence."
        ),
        tools=[check_staging_readiness, list_ssm_pull_requests],
    )

    # ------------------------------------------------------------------
    # 7. Hybrid Root Agent: Neon Router -> Deterministic EGM Pipeline or Quick Read-Only
    # ------------------------------------------------------------------
    root_agent = Agent(
        name="agent_factory_orchestrator",
        model=_vertex_model("gemini-4-neon"),
        description="Hybrid Neon Router: dispatches full issue runs to the deterministic EGM SDLC pipeline or quick read-only checks to specialists.",
        instruction=(
            "You are the Agent Factory Hybrid Router (`gemini-4-neon`) on Google Cloud.\n"
            "Route every request cleanly:\n"
            "- For implementing, planning+coding, or executing an SSM issue/requirement end-to-end "
            "(including `dispatcher` runs), immediately transfer to `egm_sdlc_pipeline`.\n"
            "- For read-only issue/codebase/architecture questions only, transfer to `quick_planner`.\n"
            "- For read-only staging/preview health or PR status checks only, transfer to `quick_tester`.\n"
            "- You may call `validate_agent_branch` or `extract_linked_issues` directly for trivial guardrail checks.\n"
            "Always enforce the human trust boundary: never merge to `main` and never promote to `app-prod`."
        ),
        tools=[validate_agent_branch, extract_linked_issues],
        sub_agents=[egm_sdlc_pipeline, quick_planner, quick_tester],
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
    root_agent = None
