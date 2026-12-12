from agents.factory.tools import (
    authorize_dispatch,
    extract_linked_issues,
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
