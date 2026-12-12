"""ADK multi-agent factory scaffold (Carbon planner, Neon coder, Hydrogen tester)."""

from __future__ import annotations

from agents.factory.tools import extract_linked_issues, validate_agent_branch

try:
    from google.adk.agents import Agent
except ImportError:  # Allows running deterministic unit tests without google-adk installed.
    Agent = None  # type: ignore[assignment]


if Agent is not None:
    planner_agent = Agent(
        name="carbon_planner",
        model="gemini-4-carbon",
        description="Read-only architecture and task planner for agent-ready SSM issues.",
        instruction=(
            "Analyze the assigned SSM issue and repository context. Produce a concise, "
            "verifiable implementation plan and acceptance checklist. Never push branches "
            "or open pull requests directly."
        ),
    )

    coder_agent = Agent(
        name="neon_coder",
        model="gemini-4-neon",
        description="Implements planned changes on scoped agent/* branches and opens PRs.",
        instruction=(
            "Implement the approved plan on a valid `agent/<issue>-<slug>` branch and open "
            "a PR with `Fixes: #N` in the body. Never push to `main` or approve PRs."
        ),
        tools=[validate_agent_branch, extract_linked_issues],
    )

    tester_agent = Agent(
        name="hydrogen_tester",
        model="gemini-4-hydrogen",
        description="Runs unit and preview E2E verification against PR deployments.",
        instruction=(
            "Run the repository test and E2E targets against the 0%-traffic preview revision. "
            "Report structured pass/fail evidence. If retries exceed the budget, recommend "
            "labelling the issue `agent-blocked` for human triage."
        ),
    )

    root_agent = Agent(
        name="agent_factory_orchestrator",
        model="gemini-4-carbon",
        description="Coordinates Carbon (plan), Neon (code), and Hydrogen (test) for SSM issues.",
        instruction=(
            "Coordinate requirement execution strictly in order: Carbon plans, Neon implements "
            "on an `agent/*` branch, and Hydrogen verifies. Stop at PR creation—humans own "
            "merge and production promotion."
        ),
        sub_agents=[planner_agent, coder_agent, tester_agent],
    )
else:
    root_agent = None
