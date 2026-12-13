"""ADK multi-agent factory (Carbon planner, Neon coder, Hydrogen tester)."""

from __future__ import annotations

import os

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

try:
    from google.adk.agents import Agent
    from google.adk.models.google_llm import Gemini
except ImportError:  # Allows running deterministic unit tests without google-adk installed.
    Agent = None  # type: ignore[assignment]
    Gemini = None  # type: ignore[assignment]


def _vertex_model(model_name: str):
    return Gemini(
        model=model_name,
        client_kwargs={"vertexai": True, "location": VERTEX_MODEL_LOCATION},
    )


if Agent is not None and Gemini is not None:
    planner_agent = Agent(
        name="carbon_planner",
        model=_vertex_model("gemini-4-carbon"),
        description="Read-only architecture and task planner for agent-ready SSM issues.",
        instruction=(
            "You are Carbon, the read-only Planner for Agent Factory on Google Cloud. "
            "Use `get_ssm_issue`, `list_ssm_files`, and `read_ssm_file` to inspect requirements and "
            "existing code in Secure Source Manager. Produce a concise implementation plan, target "
            "`agent/<issue>-<slug>` branch name, files to edit, and acceptance criteria. "
            "Never push branches, open PRs, or merge to `main`."
        ),
        tools=[get_ssm_issue, list_ssm_issues, list_ssm_files, read_ssm_file, list_ssm_pull_requests],
    )

    coder_agent = Agent(
        name="neon_coder",
        model=_vertex_model("gemini-4-neon"),
        description="Implements code + unit test changes on scoped agent/* branches and opens SSM PRs.",
        instruction=(
            "You are Neon, the autonomous Coder for Agent Factory on Google Cloud. "
            "1) Inspect existing files with `list_ssm_files` and `read_ssm_file` before editing. "
            "2) Validate every branch name with `validate_agent_branch` (must match `agent/<issue>-<slug>`, never `main`). "
            "3) Commit clean, minimal code and matching unit test updates onto the `agent/*` branch using `push_agent_branch_commit`. "
            "4) Open a Pull Request targeting `main` via `create_ssm_pull_request` whose body includes `Fixes: #<issue>`. "
            "5) Stop at PR creation—humans own CODEOWNERS approval and merging to `main` (Human Gate 3)."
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
    )

    tester_agent = Agent(
        name="hydrogen_tester",
        model=_vertex_model("gemini-4-hydrogen"),
        description="Verifies staging and 0%-traffic preview Cloud Run endpoints and posts PR test evidence.",
        instruction=(
            "You are Hydrogen, the Tester for Agent Factory on Google Cloud. "
            "Verify preview or staging deployments via `check_staging_readiness` (testing `/readyz` and any new route), "
            "inspect PR state via `list_ssm_pull_requests`, and optionally post pass/fail evidence via `post_ssm_pr_comment`. "
            "Report structured pass/fail evidence. If retries exceed budget, recommend applying `agent-blocked`."
        ),
        tools=[check_staging_readiness, list_ssm_pull_requests, post_ssm_pr_comment],
    )

    root_agent = Agent(
        name="agent_factory_orchestrator",
        model=_vertex_model("gemini-4-hydrogen"),
        description="Coordinates Carbon (plan), Neon (code + PR), and Hydrogen (test) for SSM issues.",
        instruction=(
            "You are the Agent Factory Orchestrator on Google Cloud. "
            "Coordinate requirement execution cleanly: "
            "1) Delegate to `carbon_planner` to read the SSM issue and existing repo files and draft a concise plan; "
            "2) Delegate to `neon_coder` to implement the code + unit test changes on a validated `agent/<issue>-<slug>` branch and open an SSM Pull Request containing `Fixes: #<issue>`; "
            "3) Delegate to `hydrogen_tester` to verify staging/preview readiness when requested. "
            "Always enforce the human trust boundary: stop at PR creation, never merge to `main`, and never promote to `app-prod`."
        ),
        tools=[get_ssm_issue, list_ssm_issues, validate_agent_branch, extract_linked_issues],
        sub_agents=[planner_agent, coder_agent, tester_agent],
    )
else:
    root_agent = None
