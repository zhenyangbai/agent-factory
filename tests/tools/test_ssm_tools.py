import json
from pathlib import Path

import pytest

from agents.factory.tools import (
    authorize_dispatch,
    extract_linked_issues,
    load_app_manifest,
    plan_verification,
    validate_agent_branch,
)


def test_validate_agent_branch_allows_scoped_agent_branches():
    assert validate_agent_branch("agent/42-csv-export") is True
    assert validate_agent_branch("agent/req-001_healthz") is True


def test_validate_agent_branch_blocks_protected_and_unscoped_branches():
    assert validate_agent_branch("main") is False
    assert validate_agent_branch("master") is False
    assert validate_agent_branch("feat/bypass") is False
    assert validate_agent_branch("agent/") is False


def test_extract_linked_issues_parses_and_deduplicates():
    body = "Adds CSV export.\n\nFixes: #12\nAlso fixes: #45 and Fixes: #12."
    assert extract_linked_issues(body) == [12, 45]
    assert extract_linked_issues("No issue link here") == []


def test_authorize_dispatch_enforces_allowlist_and_lease():
    maintainers = {"admin@zhenyangbai.altostrat.com"}

    ok = authorize_dispatch(
        actor="admin@zhenyangbai.altostrat.com",
        labels={"agent-ready"},
        allowed_maintainers=maintainers,
    )
    assert ok.allowed is True

    unauth = authorize_dispatch(
        actor="random-commenter@example.com",
        labels={"agent-ready"},
        allowed_maintainers=maintainers,
    )
    assert unauth.allowed is False
    assert "allowlist" in unauth.reason

    raced = authorize_dispatch(
        actor="admin@zhenyangbai.altostrat.com",
        labels={"agent-ready"},
        allowed_maintainers=maintainers,
        active_lease_owner="run-123",
    )
    assert raced.allowed is False
    assert "leased" in raced.reason

    missing_label = authorize_dispatch(
        actor="admin@zhenyangbai.altostrat.com",
        labels={"triage"},
        allowed_maintainers=maintainers,
    )
    assert missing_label.allowed is False


def test_load_app_manifest_defaults_to_traditional_when_missing(tmp_path: Path):
    manifest = load_app_manifest(tmp_path / "missing.yaml")
    assert manifest["app_type"] == "traditional"


def test_load_app_manifest_rejects_invalid_app_type(tmp_path: Path):
    bad = tmp_path / "app.yaml"
    bad.write_text("app_type: magic\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported app_type"):
        load_app_manifest(bad)


def test_repo_app_manifest_and_dual_track_verification_plan():
    repo_root = Path(__file__).resolve().parents[2]
    manifest = load_app_manifest(repo_root / ".agents" / "app.yaml")
    assert manifest["app_type"] == "agentic"

    # Traditional app never runs LLM evals
    trad_plan = plan_verification({"app_type": "traditional"}, changed_files=["agents/foo.py"], stage="pr")
    assert trad_plan.run_unit_tests is True
    assert trad_plan.run_eval_smoke is False
    assert trad_plan.run_eval_full is False

    # Agentic app touching trigger_paths runs smoke evals on PR
    agentic_pr = plan_verification(manifest, changed_files=["agents/factory/agent.py"], stage="pr")
    assert agentic_pr.run_unit_tests is True
    assert agentic_pr.run_eval_smoke is True
    assert agentic_pr.run_eval_full is False

    # Agentic app touching only unrelated docs skips smoke evals on PR
    docs_pr = plan_verification(manifest, changed_files=["README.md"], stage="pr")
    assert docs_pr.run_unit_tests is True
    assert docs_pr.run_eval_smoke is False
    assert docs_pr.run_eval_full is False

    # Agentic app with no diff list runs smoke evals conservatively
    conservative_pr = plan_verification(manifest, changed_files=None, stage="pr")
    assert conservative_pr.run_eval_smoke is True

    # Agentic app in staging / nightly runs full multi-run evals
    staging_plan = plan_verification(manifest, changed_files=["README.md"], stage="staging")
    assert staging_plan.run_eval_smoke is False
    assert staging_plan.run_eval_full is True


def test_eval_config_and_smoke_evalset_schemas_are_valid():
    repo_root = Path(__file__).resolve().parents[2]
    config_raw = (repo_root / "evals" / "eval_config.json").read_text(encoding="utf-8")
    evalset_raw = (repo_root / "evals" / "smoke.evalset.json").read_text(encoding="utf-8")

    config_data = json.loads(config_raw)
    evalset_data = json.loads(evalset_raw)
    assert "criteria" in config_data
    assert len(evalset_data["eval_cases"]) >= 5

    try:
        from google.adk.evaluation.eval_config import EvalConfig
        from google.adk.evaluation.eval_set import EvalSet
    except ImportError:
        return

    EvalConfig.model_validate_json(config_raw)
    EvalSet.model_validate_json(evalset_raw)
