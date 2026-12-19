from agents.factory.tools import (
    authorize_dispatch,
    check_staging_readiness,
    convert_brd_to_ssm_issues,
    convert_gdoc_brd_to_ssm_issues,
    create_ssm_pull_request,
    extract_gdoc_id,
    extract_linked_issues,
    get_factory_status,
    get_ssm_issue,
    is_test_file_path,
    list_ssm_files,
    list_ssm_issues,
    list_ssm_pull_requests,
    post_ssm_pr_comment,
    push_agent_branch_commit,
    push_goldfish_test_commit,
    read_ssm_file,
    trigger_pr_verification,
    validate_agent_branch,
    validate_path_scope,
    validate_repo_relative_path,
)


def test_validate_agent_branch_allows_scoped_agent_branches():
    assert validate_agent_branch("agent/42-csv-export") is True
    assert validate_agent_branch("agent/req-001_healthz") is True


def test_validate_agent_branch_blocks_protected_and_unscoped_branches():
    assert validate_agent_branch("main") is False
    assert validate_agent_branch("master") is False
    assert validate_agent_branch("feat/bypass") is False
    assert validate_agent_branch("agent/") is False


def test_validate_repo_relative_path_blocks_traversal_and_secrets():
    assert validate_repo_relative_path("src/main.py") is True
    assert validate_repo_relative_path("tests/test_smoke.py") is True
    assert validate_repo_relative_path("/etc/passwd") is False
    assert validate_repo_relative_path("../secrets.txt") is False
    assert validate_repo_relative_path(".git/config") is False
    assert validate_repo_relative_path(".env") is False
    assert validate_repo_relative_path(".env.production") is False
    assert validate_repo_relative_path("keys/sa.pem") is False
    assert validate_repo_relative_path("credentials.json") is False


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


def test_ssm_tools_reject_disallowed_repositories():
    assert "not allowed" in list_ssm_issues("evil-repo")["error"]
    assert "not allowed" in get_ssm_issue(1, "evil-repo")["error"]
    assert "not allowed" in list_ssm_pull_requests("../etc")["error"]
    assert "not allowed" in list_ssm_files("evil-repo")["error"]
    assert "not allowed" in read_ssm_file("src/main.py", "evil-repo")["error"]
    assert "invalid or forbidden" in read_ssm_file(".env", "app")["error"]


def test_push_and_pr_guardrails_block_unsafe_operations():
    assert "guardrail" in push_agent_branch_commit("app", "main", {"src/main.py": "x"}, "msg")["error"]
    assert "not allowed" in push_agent_branch_commit("evil", "agent/2-x", {"src/main.py": "x"}, "msg")["error"]
    assert "forbidden" in push_agent_branch_commit("app", "agent/2-x", {".env": "SECRET=1"}, "msg")["error"]
    assert "forbidden" in push_agent_branch_commit("app", "agent/2-x", {"../escape.py": "x"}, "msg")["error"]

    assert "guardrail" in create_ssm_pull_request("app", "main", "t", "Fixes: #2")["error"]
    assert "Fixes: #" in create_ssm_pull_request("app", "agent/2-x", "t", "No issue link")["error"]
    assert "pr_number" in post_ssm_pr_comment("app", 0, "hello")["error"]


def test_check_staging_readiness_rejects_non_cloud_run_urls_and_bad_paths():
    assert "error" in check_staging_readiness("http://agent-factory-app.run.app")
    assert "error" in check_staging_readiness("https://example.com")
    assert "error" in check_staging_readiness("https://user@evil.run.app")
    assert "error" in check_staging_readiness("https://agent-factory-app.run.app/admin")
    assert "error" in check_staging_readiness("https://agent-factory-app.run.app", "readyz")
    assert "error" in check_staging_readiness("https://agent-factory-app.run.app", "/../etc/passwd")


def test_role_separation_blocks_assertion_softening():
    assert is_test_file_path("tests/test_smoke.py") is True
    assert is_test_file_path("test_barista.py") is True
    assert is_test_file_path("src/main.py") is False

    assert validate_path_scope("src/main.py", "src") is True
    assert validate_path_scope("tests/test_smoke.py", "src") is False
    assert validate_path_scope("tests/test_smoke.py", "tests") is True
    assert validate_path_scope("src/main.py", "tests") is False

    # Neon MUST be blocked from modifying or softening tests/**
    neon_res = push_agent_branch_commit("app", "agent/9-fix", {"tests/test_smoke.py": "pass"}, "try soften")
    assert "Assertion-softening guardrail" in neon_res["error"]

    # Goldfish Hydrogen MUST be blocked from editing production src/**
    hydro_res = push_goldfish_test_commit("app", "agent/9-fix", {"src/main.py": "pass"}, "bad edit")
    assert "Role-separation guardrail" in hydro_res["error"]


def test_trigger_pr_verification_and_status_validate_inputs():
    assert "error" in trigger_pr_verification(0, "app")
    assert "error" in trigger_pr_verification(5, "agent-factory")
    assert "error" in trigger_pr_verification(5, "app", "bad-path")
    assert "error" in get_factory_status("evil-repo")


def test_brd_intake_tools_enforce_gate1_and_input_validation():
    assert extract_gdoc_id("https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789/edit?tab=t.0") == (
        "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    )
    assert extract_gdoc_id("1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789") == "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    assert extract_gdoc_id("not a doc url!") is None
    assert extract_gdoc_id("") is None

    # Human Gate 1 must fail closed if approval_confirmed is False
    gate1_err = convert_brd_to_ssm_issues(
        doc_id="brd-003",
        markdown_body="## REQ-003: Add /info endpoint\nReturn build info.",
        approver_email="admin@zhenyangbai.altostrat.com",
        approval_confirmed=False,
    )
    assert "Human Gate 1 blocked" in gate1_err["error"]

    # Missing ## REQ-NNN: block must be rejected before calling brd-converter
    req_err = convert_brd_to_ssm_issues(
        doc_id="brd-003",
        markdown_body="# Some prose without requirement IDs",
        approver_email="admin@zhenyangbai.altostrat.com",
        approval_confirmed=True,
    )
    assert "REQ-NNN" in req_err["error"]

    # Invalid email and empty doc_id must be rejected
    email_err = convert_brd_to_ssm_issues(
        doc_id="brd-003",
        markdown_body="## REQ-003: Add /info endpoint",
        approver_email="not-an-email",
        approval_confirmed=True,
    )
    assert "approver_email" in email_err["error"]

    doc_err = convert_brd_to_ssm_issues(
        doc_id="   ",
        markdown_body="## REQ-003: Add /info endpoint",
        approver_email="admin@zhenyangbai.altostrat.com",
        approval_confirmed=True,
    )
    assert "doc_id" in doc_err["error"]

    # Invalid Google Doc URL/ID must be rejected
    gdoc_err = convert_gdoc_brd_to_ssm_issues("https://example.com/not-a-gdoc")
    assert "Invalid Google Doc ID or URL" in gdoc_err["error"]


def test_push_scoped_branch_commit_fallback_uses_clean_directory(monkeypatch):
    from pathlib import Path
    import types
    import agents.factory.tools as tools

    clone_targets: list[Path] = []

    class DummyRepo:
        def close(self) -> None:
            pass

    def fake_clone(source, target, **kwargs):
        target_path = Path(target)
        clone_targets.append(target_path)
        git_dir = target_path / ".git"
        if git_dir.exists():
            raise FileExistsError(f"File exists: {git_dir}")
        git_dir.mkdir(parents=True)
        if kwargs.get("branch"):
            raise ValueError(f"{kwargs['branch']!r} is not a valid branch or tag")
        return DummyRepo()

    fake_porcelain = types.SimpleNamespace(
        clone=fake_clone,
        branch_create=lambda repo, name, force=True: None,
        checkout=lambda repo, name: None,
        add=lambda repo, paths: None,
        commit=lambda repo, message, author, committer: b"deadbeef1234",
        push=lambda repo, remote, refspecs, force, username, password, outstream, errstream: types.SimpleNamespace(
            error=None
        ),
    )

    import sys

    monkeypatch.setattr(tools, "_adc_git_token", lambda: "fake-token")
    monkeypatch.setitem(sys.modules, "dulwich", types.SimpleNamespace(porcelain=fake_porcelain))
    monkeypatch.setitem(sys.modules, "dulwich.porcelain", fake_porcelain)

    result = tools._push_scoped_branch_commit(
        repository="app",
        branch_name="agent/6-healthz-app-shell",
        files={"src/main.py": "print('ok')\n"},
        commit_message="feat: add healthz",
        scope="src",
        author=b"Neon <agent-coder@zy-af-factory-prod.iam.gserviceaccount.com>",
    )

    assert result["status"] == "pushed"
    assert result["commit_sha"] == "deadbeef1234"
    assert len(clone_targets) == 2
    assert clone_targets[0] != clone_targets[1]
    assert clone_targets[0].name == "existing"
    assert clone_targets[1].name == "main"


def test_dual_track_app_manifest_and_eval_schemas(tmp_path):
    import json
    from pathlib import Path
    import pytest
    from agents.factory.tools import load_app_manifest, plan_verification

    assert load_app_manifest(tmp_path / "missing.yaml")["app_type"] == "traditional"

    bad = tmp_path / "bad.yaml"
    bad.write_text("app_type: invalid\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported app_type"):
        load_app_manifest(bad)

    repo_root = Path(__file__).resolve().parents[2]
    manifest = load_app_manifest(repo_root / ".agents" / "app.yaml")
    assert manifest["app_type"] == "agentic"
    assert plan_verification({"app_type": "traditional"}, ["agents/a.py"], "pr").run_eval_smoke is False
    assert plan_verification(manifest, ["agents/factory/agent.py"], "pr").run_eval_smoke is True
    assert plan_verification(manifest, ["README.md"], "pr").run_eval_smoke is False
    assert plan_verification(manifest, ["README.md"], "staging").run_eval_full is True

    config_raw = (repo_root / "evals" / "eval_config.json").read_text(encoding="utf-8")
    evalset_raw = (repo_root / "evals" / "smoke.evalset.json").read_text(encoding="utf-8")
    assert "criteria" in json.loads(config_raw)
    assert len(json.loads(evalset_raw)["eval_cases"]) >= 5
    try:
        from google.adk.evaluation.eval_config import EvalConfig
        from google.adk.evaluation.eval_set import EvalSet
        EvalConfig.model_validate_json(config_raw)
        EvalSet.model_validate_json(evalset_raw)
    except ImportError:
        pass
