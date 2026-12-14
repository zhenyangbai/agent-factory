from types import SimpleNamespace

from google.adk.agents import Agent, LoopAgent, ParallelAgent, SequentialAgent

from agents.factory.agent import (
    approve_and_exit_loop,
    brd_intake_agent,
    build_verify_loop,
    egm_sdlc_pipeline,
    goldfish_design_critic,
    goldfish_readiness_auditor,
    goldfish_spec_review,
    planner_agent,
    root_agent,
    tester_agent,
)


def test_hybrid_neon_router_and_deterministic_egm_topology():
    assert isinstance(root_agent, Agent)
    assert root_agent.model.model == "gemini-4-neon"
    assert [a.name for a in root_agent.sub_agents] == [
        "brd_intake_agent",
        "egm_sdlc_pipeline",
        "factory_status_agent",
        "codemender_agent",
        "quick_planner",
        "quick_tester",
    ]

    assert brd_intake_agent.model.model == "gemini-4-neon"
    assert [t.__name__ for t in brd_intake_agent.tools] == [
        "convert_gdoc_brd_to_ssm_issues",
        "convert_brd_to_ssm_issues",
        "list_ssm_issues",
    ]

    assert isinstance(egm_sdlc_pipeline, SequentialAgent)
    assert [a.name for a in egm_sdlc_pipeline.sub_agents] == [
        "carbon_planner",
        "goldfish_spec_review",
        "plan_refiner",
        "build_verify_loop",
    ]
    assert planner_agent.model.model == "gemini-4-carbon"
    assert planner_agent.output_key == "implementation_plan"


def test_goldfish_agents_enforce_fresh_context_isolation():
    assert isinstance(goldfish_spec_review, ParallelAgent)
    assert [a.name for a in goldfish_spec_review.sub_agents] == [
        "goldfish_design_critic",
        "goldfish_readiness_auditor",
    ]
    # True Elephant-Goldfish Model: Goldfish reviewers & tester must never inherit prior chat history.
    assert goldfish_design_critic.include_contents == "none"
    assert goldfish_readiness_auditor.include_contents == "none"
    assert tester_agent.include_contents == "none"


def test_build_verify_loop_has_runtime_enforced_retry_cap_and_exit_tool():
    assert isinstance(build_verify_loop, LoopAgent)
    assert build_verify_loop.max_iterations == 3
    assert [a.name for a in build_verify_loop.sub_agents] == ["neon_coder", "hydrogen_tester"]

    fake_ctx = SimpleNamespace(actions=SimpleNamespace(escalate=False))
    res = approve_and_exit_loop("PR #5 verified", fake_ctx)
    assert fake_ctx.actions.escalate is True
    assert res["status"] == "PASSED"


def test_all_gemini_4_models_pin_global_vertex_location():
    def walk(node):
        if isinstance(node, Agent):
            assert node.model.client_kwargs["vertexai"] is True
            assert node.model.client_kwargs["location"] == "global"
        for child in getattr(node, "sub_agents", []) or []:
            walk(child)

    walk(root_agent)
