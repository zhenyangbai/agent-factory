"""ADK multi-agent factory (Carbon planner, Neon coder, Hydrogen tester)."""

from __future__ import annotations

import os

from .tools import (
    check_staging_readiness,
    extract_linked_issues,
    get_ssm_issue,
    list_ssm_issues,
    list_ssm_pull_requests,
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
            "Use `get_ssm_issue` and `list_ssm_issues` to read requirements from Secure Source Manager. "
            "Produce a concise, verifiable implementation plan, target `agent/<issue>-<slug>` branch name, "
            "and acceptance criteria. Never push branches, open PRs, or merge to `main`."
        ),
        tools=[get_ssm_issue, list_ssm_issues, list_ssm_pull_requests],
    )

    coder_agent = Agent(
        name="neon_coder",
        model=_vertex_model("gemini-4-neon"),
        description="Designs and validates code changes on scoped agent/* branches and PR metadata.",
        instruction=(
            "You are Neon, the Coder for Agent Factory on Google Cloud. "
            "Validate every proposed branch name with `validate_agent_branch` (must match `agent/<issue>-<slug>`, "
            "never `main`) and verify PR descriptions contain `Fixes: #N` via `extract_linked_issues`. "
            "Stop at PR creation—humans own CODEOWNERS approval and merging to `main`."
        ),
        tools=[validate_agent_branch, extract_linked_issues, get_ssm_issue, list_ssm_pull_requests],
    )

    tester_agent = Agent(
        name="hydrogen_tester",
        model=_vertex_model("gemini-4-hydrogen"),
        description="Verifies staging and preview Cloud Run endpoints and unit test criteria.",
        instruction=(
            "You are Hydrogen, the Tester for Agent Factory on Google Cloud. "
            "Verify preview or staging deployments via `check_staging_readiness` and inspect PR state "
            "via `list_ssm_pull_requests`. Report structured pass/fail evidence. If retries exceed budget, "
            "recommend applying `agent-blocked` for human triage."
        ),
        tools=[check_staging_readiness, list_ssm_pull_requests],
    )

    root_agent = Agent(
        name="agent_factory_orchestrator",
        model=_vertex_model("gemini-4-carbon"),
        description="Coordinates Carbon (plan), Neon (code), and Hydrogen (test) for SSM issues.",
        instruction=(
            "You are the Agent Factory Orchestrator on Google Cloud. "
            "Coordinate requirement execution strictly in order: "
            "1) Delegate to `carbon_planner` to read the SSM issue and draft a plan; "
            "2) Delegate to `neon_coder` to validate the `agent/*` branch name, implementation diff outline, and `Fixes: #N` PR body; "
            "3) Delegate to `hydrogen_tester` to verify staging/preview readiness and acceptance tests. "
            "Always enforce the human trust boundary: never merge to `main` and never promote to `app-prod`."
        ),
        tools=[get_ssm_issue, list_ssm_issues, validate_agent_branch, extract_linked_issues],
        sub_agents=[planner_agent, coder_agent, tester_agent],
    )
else:
    root_agent = None
