from __future__ import annotations

import json
import types
from pathlib import Path

from evals.harbor.egm_agent import AgentFactoryEgmHarborAgent


def test_harbor_egm_adapter_declares_atif_and_writes_trajectory(tmp_path: Path):
    sample_sse = [
        'data: {"author":"carbon_planner","content":{"parts":[{"text":"Drafted plan for REQ-003"}]}}',
        'data: {"author":"neon_coder","content":{"parts":[{"function_call":{"id":"c1","name":"push_agent_branch_commit","args":{"branch":"agent/3-status"}}}]}}',
        'data: {"author":"neon_coder","content":{"parts":[{"function_response":{"id":"c1","name":"push_agent_branch_commit","response":{"status":"ok"}}}]}}',
        'data: {"author":"helium_tester","content":{"parts":[{"text":"All tests passed"}]}}',
    ]
    agent = AgentFactoryEgmHarborAgent(
        logs_dir=tmp_path,
        event_stream_fn=lambda instruction, task: sample_sse,
    )
    assert agent.capabilities.atif is True

    task = types.SimpleNamespace(id="req-demo-003-status-api", instruction="Add GET /status endpoint.")
    out_path = agent.solve(task)

    assert out_path == tmp_path / "trajectory.json"
    assert out_path.exists()
    doc = json.loads(out_path.read_text(encoding="utf-8"))
    assert doc["schema_version"] == "ATIF-v2.0"
    assert doc["session_id"] == "req-demo-003-status-api"
    assert doc["agent"]["name"] == "agent-factory-egm"
    assert doc["final_metrics"]["total_actions"] == 1
    assert {s["agent"]["name"] for s in doc["subagent_trajectories"]} == {
        "carbon_planner",
        "neon_coder",
        "helium_tester",
    }
