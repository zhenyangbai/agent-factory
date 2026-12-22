from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest


def _load_dispatcher_module():
    import google.auth  # Ensure real `google` namespace package is loaded before stubbing firestore.

    if "google.cloud.firestore" not in sys.modules:
        google_mod = sys.modules["google"]
        cloud_mod = sys.modules.setdefault("google.cloud", types.ModuleType("google.cloud"))
        firestore_mod = types.ModuleType("google.cloud.firestore")
        firestore_mod.Client = object
        firestore_mod.Transaction = object
        firestore_mod.DocumentReference = object
        firestore_mod.transactional = lambda fn: fn
        cloud_mod.firestore = firestore_mod
        google_mod.cloud = cloud_mod
        sys.modules["google.cloud.firestore"] = firestore_mod

    mod_path = Path(__file__).resolve().parents[2] / "services" / "dispatcher" / "main.py"
    spec = importlib.util.spec_from_file_location("dispatcher_main_under_test", mod_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_codemender_skips_security_branches_to_prevent_loop():
    dispatcher = _load_dispatcher_module()
    req = dispatcher.CodeMenderRequest(
        repository="app",
        trigger="cloudbuild",
        branch_name="agent/sec-openssl-bump",
    )
    res = dispatcher.trigger_codemender(req)
    assert res["status"] == "skipped"
    assert "remediation loop" in res["reason"]


def test_codemender_deduplicates_when_open_security_pr_exists(monkeypatch):
    dispatcher = _load_dispatcher_module()
    monkeypatch.setattr(
        dispatcher,
        "_find_open_security_pr",
        lambda repo: {"name": "pullRequests/99", "head_ref": "agent/sec-openssl", "title": "fix(sec)"},
    )
    req = dispatcher.CodeMenderRequest(repository="app", trigger="schedule")
    res = dispatcher.trigger_codemender(req)
    assert res["status"] == "skipped"
    assert res["open_pr"]["head_ref"] == "agent/sec-openssl"


def test_codemender_returns_clean_when_no_fixable_high_cves(monkeypatch):
    dispatcher = _load_dispatcher_module()
    monkeypatch.setattr(dispatcher, "_find_open_security_pr", lambda repo: None)
    monkeypatch.setattr(dispatcher, "_list_fixable_cves", lambda min_severity="HIGH": [])
    req = dispatcher.CodeMenderRequest(repository="app", trigger="cloudbuild", min_severity="HIGH")
    res = dispatcher.trigger_codemender(req)
    assert res["status"] == "clean"
    assert res["fixable_count"] == 0


def test_codemender_dry_run_surfaces_fixable_cves_without_dispatch(monkeypatch):
    dispatcher = _load_dispatcher_module()
    monkeypatch.setattr(dispatcher, "_find_open_security_pr", lambda repo: None)
    monkeypatch.setattr(
        dispatcher,
        "_list_fixable_cves",
        lambda min_severity="HIGH": [
            {"severity": "HIGH", "cve": "CVE-2026-107493", "packages": ["openssl"], "resource_uri": "app@sha256:abc"}
        ],
    )
    req = dispatcher.CodeMenderRequest(repository="app", trigger="manual", dry_run=True)
    res = dispatcher.trigger_codemender(req)
    assert res["status"] == "dry_run"
    assert res["fixable_count"] == 1
    assert res["sample_cves"][0]["cve"] == "CVE-2026-107493"


def test_codemender_rejects_disallowed_repository():
    dispatcher = _load_dispatcher_module()
    req = dispatcher.CodeMenderRequest(repository="evil-repo", trigger="manual")
    with pytest.raises(dispatcher.HTTPException) as exc:
        dispatcher.trigger_codemender(req)
    assert exc.value.status_code == 400


def test_compute_sdlc_metrics_aggregates_runs_and_prs():
    import datetime as dt

    dispatcher = _load_dispatcher_module()
    t0 = dt.datetime(2026, 12, 19, 1, 0, 0, tzinfo=dt.timezone.utc)
    leases = [
        {"status": "COMPLETED", "trigger": "webhook", "acquired_at": t0, "completed_at": t0 + dt.timedelta(seconds=120)},
        {"status": "COMPLETED", "trigger": "cloudbuild", "acquired_at": t0, "completed_at": t0 + dt.timedelta(seconds=180)},
        {"status": "FAILED", "trigger": "webhook"},
    ]
    prs = [
        {"state": "MERGED", "head": {"ref": "agent/6-shell"}},
        {"state": "MERGED", "head": {"ref": "agent/sec-openssl"}},
        {"state": "OPEN", "head": {"ref": "feat/docs"}},
    ]
    m = dispatcher.compute_sdlc_metrics(leases, prs)
    assert m["runs"]["total"] == 3
    assert m["runs"]["completed"] == 2
    assert m["runs"]["failed"] == 1
    assert m["runs"]["completion_rate"] == round(2 / 3, 4)
    assert m["runs"]["avg_duration_seconds"] == 150.0
    assert m["pull_requests"]["merged"] == 2
    assert m["pull_requests"]["agent_authored"] == 2
    assert m["pull_requests"]["codemender_security"] == 1


def test_eval_flywheel_sanitizes_secrets_and_is_idempotent(tmp_path: Path):
    from scripts.export_eval_regression import append_regression_case, sanitize_text

    assert "[REDACTED]" in sanitize_text("token github_pat_1234567890abcdef leaked")
    assert "[REDACTED]" in sanitize_text("Authorization: Bearer ya29.secret-token")

    evalset = tmp_path / "regressions.evalset.json"
    r1 = append_regression_case(
        evalset,
        eval_id="reg_001_static_disconnect",
        user_prompt="Run with Bearer ya29.abc123",
        expected_response="Return 200 with non-empty CSS.",
        rubric_text="Must wait for more_body=False before disconnect.",
    )
    assert r1["status"] == "added"
    assert "[REDACTED]" in evalset.read_text(encoding="utf-8")
    assert "ya29.abc123" not in evalset.read_text(encoding="utf-8")

    r2 = append_regression_case(
        evalset,
        eval_id="reg_001_static_disconnect",
        user_prompt="dup",
        expected_response="dup",
        rubric_text="dup",
    )
    assert r2["status"] == "skipped_existing"


def test_control_tower_dashboard_renders_safely_with_security_headers():
    dispatcher = _load_dispatcher_module()
    resp = dispatcher.control_tower_dashboard()
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    body = resp.body.decode("utf-8")
    assert "Agent Factory on Google Cloud" in body
    assert "/assets/agent-factory-architecture.png" in body
    for project_id in (
        "zy-af-factory-prod",
        "zy-af-source-ci",
        "zy-af-app-staging",
        "zy-af-app-prod",
        "zy-af-factory-dev",
        "zysobi",
    ):
        assert project_id in body
    assert "/metrics?repository=" in body
    assert "brd-file-input" in body
    assert "Meet the Agents &amp; MCP Servers" in body
    assert "innerHTML" not in body
    asset_resp = dispatcher.architecture_diagram_png()
    assert asset_resp.media_type == "image/png"


def test_brd_intake_enforces_gate1_and_req_blocks():
    dispatcher = _load_dispatcher_module()
    with pytest.raises(dispatcher.HTTPException) as exc1:
        dispatcher.brd_intake_proxy(
            dispatcher.BrdIntakeRequest(
                doc_id="BRD-1",
                approval_confirmed=False,
                markdown_body="## REQ-001: Test",
            )
        )
    assert exc1.value.status_code == 403

    with pytest.raises(dispatcher.HTTPException) as exc2:
        dispatcher.brd_intake_proxy(
            dispatcher.BrdIntakeRequest(
                doc_id="BRD-1",
                approval_confirmed=True,
                markdown_body="# No REQ blocks here",
            )
        )
    assert exc2.value.status_code == 400


def test_build_next_brd_sample_increments_req_and_skips_built_features():
    dispatcher = _load_dispatcher_module()
    existing = [
        {"title": "[REQ-004] Clear Filters Button", "body": ""},
        {"title": "[REQ-005] Task Priority Badge & High-Priority Filter", "body": ""},
    ]
    sample0 = dispatcher.build_next_brd_sample(existing, offset=0)
    sample1 = dispatcher.build_next_brd_sample(existing, offset=1)

    assert sample0["req_id"] == "REQ-006"
    assert sample0["doc_id"] == "BRD-WEBAPP-006"
    assert "## REQ-006:" in sample0["markdown_body"]
    assert "Priority" not in sample0["title"]
    assert sample1["req_id"] == "REQ-006"
    assert sample1["title"] != sample0["title"]


def test_stream_agent_engine_events_emits_atif_v2_with_subagents_and_blob_offload(tmp_path: Path):
    import json

    dispatcher = _load_dispatcher_module()
    big_payload = "x" * 20_000  # Exceeds 16 KiB ATIF v2.0 inline threshold
    raw = [
        'data: {"author":"carbon_planner","content":{"parts":[{"function_call":{"id":"c1","name":"get_ssm_issue","args":{"repository":"app","issue_number":24}}}]}}',
        'data: {"author":"carbon_planner","content":{"parts":[{"function_response":{"id":"c1","name":"get_ssm_issue","response":{"status":"ok"}}}]}}',
        'data: {"author":"neon_coder","content":{"parts":[{"function_call":{"id":"c2","name":"push_agent_branch_commit","args":{"branch":"agent/24-priority","file_contents":{"a.py":"' + big_payload + '"}}}}]}}',
        'data: {"author":"neon_coder","content":{"parts":[{"function_response":{"id":"c2","name":"push_agent_branch_commit","response":{"error":"branch rejected"}}}]}}',
        'data: {"author":"helium_tester","content":{"parts":[{"text":"Verified PR #24"}]},"usage_metadata":{"prompt_token_count":120,"candidates_token_count":45}}',
    ]
    progress_updates = []
    blob_dir = tmp_path / "blobs"
    parsed = dispatcher._stream_agent_engine_events(
        raw,
        on_progress=progress_updates.append,
        run_id="run-atif-001",
        user_prompt="Implement issue #24 with Bearer ya29.secret-abc",
        blob_dir=blob_dir,
    )
    assert parsed["agents_invoked"] == ["carbon_planner", "neon_coder", "helium_tester"]
    assert len(progress_updates) >= 4

    traj = parsed["trajectory"]
    assert traj["schema_version"] == "ATIF-v2.0"
    assert traj["session_id"] == "run-atif-001"
    assert traj["final_metrics"]["total_actions"] == 2
    assert traj["final_metrics"]["failed_actions"] == 1
    assert traj["final_metrics"]["prompt_tokens"] == 120
    assert traj["final_metrics"]["completion_tokens"] == 45

    sub_by_name = {s["agent"]["name"]: s for s in traj["subagent_trajectories"]}
    assert set(sub_by_name) == {"carbon_planner", "neon_coder", "helium_tester"}
    neon_action = sub_by_name["neon_coder"]["steps"][0]["action"]
    assert neon_action["status"] == "error"
    assert "blob_ref" in neon_action["arguments"]
    sha = neon_action["arguments"]["blob_ref"]["sha256"]
    assert (blob_dir / f"{sha}.json").exists()

    # Verify trajectory persistence, HTTP endpoint, and ATIF -> ADK EvalSet ingestion.
    dispatcher.ATIF_TRAJECTORY_DIR = tmp_path
    uri = dispatcher.persist_trajectory("run-atif-001", traj, local_dir=tmp_path, gcs_bucket="")
    assert Path(uri).exists()
    resp = dispatcher.get_lease_trajectory("run-atif-001")
    assert resp.status_code == 200
    assert json.loads(resp.body.decode("utf-8"))["schema_version"] == "ATIF-v2.0"

    from scripts.export_eval_regression import append_regression_from_atif

    evalset = tmp_path / "regressions.evalset.json"
    res = append_regression_from_atif(
        evalset,
        uri,
        expected_response="Resolves #24 on agent/24-priority with passing Goldfish tests.",
    )
    assert res["status"] == "added"
    saved = evalset.read_text(encoding="utf-8")
    assert "neon_coder.push_agent_branch_commit" in saved
    assert "[REDACTED]" in saved
    assert "ya29.secret-abc" not in saved


def test_persist_trajectory_retries_gcs_with_fresh_auth_headers(tmp_path: Path, monkeypatch):
    from services.dispatcher import atif_recorder

    tokens = iter(["expired-token", "fresh-token"])
    seen_auth: list[str] = []

    class _FakeResp:
        def __init__(self, status_code: int, text: str = ""):
            self.status_code = status_code
            self.text = text

    def _fake_post(url, headers=None, data=None, timeout=None):
        auth = (headers or {}).get("Authorization", "")
        seen_auth.append(auth)
        return _FakeResp(401, "expired") if "expired-token" in auth else _FakeResp(200, "{}")

    monkeypatch.setattr(atif_recorder.requests, "post", _fake_post)
    uri = atif_recorder.persist_trajectory(
        "run-retry-001",
        {"schema_version": "ATIF-v2.0", "steps": []},
        local_dir=tmp_path,
        gcs_bucket="zy-af-factory-prod-atif",
        auth_headers_fn=lambda: {"Authorization": f"Bearer {next(tokens)}"},
    )
    assert uri == "gs://zy-af-factory-prod-atif/trajectories/run-retry-001/trajectory.json"
    assert seen_auth == ["Bearer expired-token", "Bearer fresh-token"]
