from agents.factory.tools import (
    authorize_dispatch,
    check_staging_readiness,
    extract_linked_issues,
    get_ssm_issue,
    list_ssm_issues,
    list_ssm_pull_requests,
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


def test_ssm_tools_reject_disallowed_repositories():
    assert "not allowed" in list_ssm_issues("evil-repo")["error"]
    assert "not allowed" in get_ssm_issue(1, "evil-repo")["error"]
    assert "not allowed" in list_ssm_pull_requests("../etc")["error"]


def test_check_staging_readiness_rejects_non_cloud_run_urls():
    assert "error" in check_staging_readiness("http://agent-factory-app.run.app")
    assert "error" in check_staging_readiness("https://example.com")
    assert "error" in check_staging_readiness("https://user@evil.run.app")
    assert "error" in check_staging_readiness("https://agent-factory-app.run.app/admin")
