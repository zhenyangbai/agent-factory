"""Deterministic unit tests for versioned BRD diffing in services/brd-converter."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

_CONVERTER_PATH = Path(__file__).resolve().parents[2] / "services" / "brd-converter" / "main.py"
_SPEC = importlib.util.spec_from_file_location("brd_converter_main", _CONVERTER_PATH)
assert _SPEC and _SPEC.loader
brd_converter = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(brd_converter)


class FakeSSMServer:
    """In-memory fake of the Secure Source Manager v1 Issues REST API."""

    def __init__(self) -> None:
        self.issues: dict[str, dict[str, Any]] = {}
        self.comments: dict[str, list[str]] = {}
        self.counter = 0
        self.calls: list[tuple[str, str]] = []
        self.page_size_override: int | None = None

    def _base_prefix(self) -> str:
        return (
            f"/v1/projects/{brd_converter.SSM_PROJECT}/locations/{brd_converter.SSM_REGION}"
            f"/repositories/{brd_converter.SSM_REPO}/issues"
        )

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        self.calls.append((method, path))
        prefix = self._base_prefix()

        # GET /issues (with optional pagination)
        if method == "GET" and path == prefix:
            all_items = list(self.issues.values())
            page_size = self.page_size_override or int(request.url.params.get("pageSize", "100"))
            start = int(request.url.params.get("pageToken", "0"))
            chunk = all_items[start : start + page_size]
            payload: dict[str, Any] = {"issues": chunk}
            if start + page_size < len(all_items):
                payload["nextPageToken"] = str(start + page_size)
            return httpx.Response(200, json=payload)

        # POST /issues (create)
        if method == "POST" and path == prefix:
            self.counter += 1
            body = request.read()
            import json

            data = json.loads(body)
            name = (
                f"projects/{brd_converter.SSM_PROJECT}/locations/{brd_converter.SSM_REGION}"
                f"/repositories/{brd_converter.SSM_REPO}/issues/{self.counter}"
            )
            issue = {
                "name": name,
                "title": data["title"],
                "body": data["body"],
                "state": "OPEN",
                "etag": f"etag-{self.counter}",
                "createTime": f"2026-12-13T00:00:{self.counter:02d}Z",
            }
            self.issues[name] = issue
            return httpx.Response(200, json=issue)

        # POST /issues/{id}/issueComments
        if method == "POST" and path.startswith(prefix + "/") and path.endswith("/issueComments"):
            import json

            issue_name = path[len("/v1/") : -len("/issueComments")]
            data = json.loads(request.read())
            self.comments.setdefault(issue_name, []).append(data["body"])
            return httpx.Response(200, json={"name": f"{issue_name}/issueComments/1", "body": data["body"]})

        # POST /issues/{id}:close
        if method == "POST" and path.startswith(prefix + "/") and path.endswith(":close"):
            issue_name = path[len("/v1/") : -len(":close")]
            self.issues[issue_name]["state"] = "CLOSED"
            return httpx.Response(200, json=self.issues[issue_name])

        # PATCH /issues/{id}
        if method == "PATCH" and path.startswith(prefix + "/"):
            import json

            issue_name = path[len("/v1/") :]
            data = json.loads(request.read())
            self.issues[issue_name]["title"] = data["title"]
            self.issues[issue_name]["body"] = data["body"]
            return httpx.Response(200, json=self.issues[issue_name])

        return httpx.Response(404, text=f"Unhandled {method} {path}")


@pytest.fixture
def ssm_env(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, FakeSSMServer]:
    fake = FakeSSMServer()
    monkeypatch.setattr(brd_converter, "_adc_headers", lambda: {"Authorization": "Bearer fake-token"})

    real_async_client = httpx.AsyncClient

    def _patched_async_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(fake.handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(brd_converter.httpx, "AsyncClient", _patched_async_client)
    return TestClient(brd_converter.app), fake


def test_health_endpoints_return_ok(ssm_env: tuple[TestClient, FakeSSMServer]):
    client, _ = ssm_env
    for path in ("/health", "/healthz"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


def test_rejects_unapproved_brd(ssm_env: tuple[TestClient, FakeSSMServer]):
    client, _ = ssm_env
    resp = client.post(
        "/convert",
        json={
            "doc_id": "brd-payments",
            "doc_revision_id": "rev-1",
            "approval_state": "PENDING",
            "approver_email": "owner@example.com",
            "markdown_body": "## REQ-001: Export CSV\nSupport UTF-8 CSV export.",
        },
    )
    assert resp.status_code == 403


def test_dry_run_returns_hashes_and_git_snapshot_without_ssm_calls(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, fake = ssm_env
    resp = client.post(
        "/convert",
        json={
            "doc_id": "brd-payments",
            "doc_revision_id": "rev-1",
            "approval_state": "APPROVED",
            "approver_email": "owner@example.com",
            "markdown_body": (
                "## REQ-001: Export CSV\nSupport UTF-8 CSV export.\n\n"
                "## REQ-002: [DESCOPED] Fax alerts\nLegacy fax integration."
            ),
            "dry_run": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert fake.calls == []
    assert data["requirements"][0]["req_id"] == "REQ-001"
    assert data["requirements"][0]["descoped"] is False
    assert len(data["requirements"][0]["hash"]) == 64
    assert data["requirements"][1]["descoped"] is True
    assert data["git_snapshot"]["path"] == "docs/brd/brd-payments.md"


def test_create_idempotent_rerun_and_open_scope_change(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, fake = ssm_env
    v1_payload = {
        "doc_id": "brd-export",
        "doc_revision_id": "rev-1",
        "approval_state": "APPROVED",
        "approver_email": "pm@example.com",
        "markdown_body": (
            "## REQ-001: Export CSV\nExport up to 10k rows.\n\n"
            "## REQ-002: [DESCOPED] Legacy XML\nNot needed."
        ),
    }

    # Initial approval creates REQ-001 and skips already-descoped REQ-002
    r1 = client.post("/convert", json=v1_payload)
    assert r1.status_code == 200
    actions1 = {item["req_id"]: item["action"] for item in r1.json()["results"]}
    assert actions1 == {"REQ-001": "created", "REQ-002": "skipped_descoped_new"}
    assert len(fake.issues) == 1

    # Re-running identical BRD is a zero-op
    r2 = client.post("/convert", json=v1_payload)
    assert r2.status_code == 200
    assert r2.json()["results"][0]["action"] == "skipped_unchanged"
    assert len(fake.issues) == 1

    # Modifying REQ-001 while OPEN patches the issue and posts a unified diff comment
    v2_payload = {
        **v1_payload,
        "doc_revision_id": "rev-2",
        "markdown_body": "## REQ-001: Export CSV\nExport up to 100k rows with gzip compression.",
    }
    r3 = client.post("/convert", json=v2_payload)
    assert r3.status_code == 200
    res3 = r3.json()["results"][0]
    assert res3["action"] == "updated_open_scope_changed"
    assert res3["previous_rev"] == "rev-1"
    issue_name = res3["issue"]
    assert "SCOPE CHANGED (`rev-1` → `rev-2`)" in fake.issues[issue_name]["body"]
    assert len(fake.comments[issue_name]) == 1
    assert "-Export up to 10k rows." in fake.comments[issue_name][0]
    assert "+Export up to 100k rows with gzip compression." in fake.comments[issue_name][0]


def test_closed_issue_creates_change_request_and_removal_request_without_mutating_history(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, fake = ssm_env
    r1 = client.post(
        "/convert",
        json={
            "doc_id": "brd-billing",
            "doc_revision_id": "rev-1",
            "approval_state": "APPROVED",
            "approver_email": "pm@example.com",
            "markdown_body": (
                "## REQ-001: Invoice PDF\nGenerate English PDF.\n\n"
                "## REQ-002: SMS receipts\nSend SMS receipt on payment."
            ),
        },
    )
    assert r1.status_code == 200
    issue1 = r1.json()["results"][0]["issue"]
    issue2 = r1.json()["results"][1]["issue"]
    orig_body1 = fake.issues[issue1]["body"]

    # Simulate both requirements shipping to main (issues closed)
    fake.issues[issue1]["state"] = "CLOSED"
    fake.issues[issue2]["state"] = "CLOSED"

    # BRD v2 modifies shipped REQ-001 and descopes shipped REQ-002
    r2 = client.post(
        "/convert",
        json={
            "doc_id": "brd-billing",
            "doc_revision_id": "rev-2",
            "approval_state": "APPROVED",
            "approver_email": "pm@example.com",
            "markdown_body": (
                "## REQ-001: Invoice PDF\nGenerate English and Japanese PDFs.\n\n"
                "## REQ-002: [DESCOPED] SMS receipts\nRemove SMS receipts due to cost."
            ),
        },
    )
    assert r2.status_code == 200
    by_req = {item["req_id"]: item for item in r2.json()["results"]}
    assert by_req["REQ-001"]["action"] == "created_change_request"
    assert by_req["REQ-001"]["supersedes"] == issue1
    assert by_req["REQ-002"]["action"] == "created_removal_request"
    assert by_req["REQ-002"]["supersedes"] == issue2

    # Original closed issue must remain untouched
    assert fake.issues[issue1]["body"] == orig_body1
    assert fake.issues[issue1]["state"] == "CLOSED"

    # New Change Request & Removal Request issues exist and are OPEN
    cr_issue = fake.issues[by_req["REQ-001"]["issue"]]
    rm_issue = fake.issues[by_req["REQ-002"]["issue"]]
    assert cr_issue["title"] == "REQ-001 (rev rev-2): Invoice PDF"
    assert issue1 in cr_issue["body"]
    assert "+Generate English and Japanese PDFs." in cr_issue["body"]
    assert rm_issue["title"] == "REQ-002 [REMOVE rev rev-2]: SMS receipts"
    assert issue2 in rm_issue["body"]


def test_descoping_open_issue_closes_and_is_idempotent_on_rerun(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, fake = ssm_env
    r1 = client.post(
        "/convert",
        json={
            "doc_id": "brd-cut",
            "doc_revision_id": "rev-1",
            "approval_state": "APPROVED",
            "approver_email": "pm@example.com",
            "markdown_body": "## REQ-003: Dark mode\nAdd dark theme toggle.",
        },
    )
    issue_name = r1.json()["results"][0]["issue"]

    descope_payload = {
        "doc_id": "brd-cut",
        "doc_revision_id": "rev-2",
        "approval_state": "APPROVED",
        "approver_email": "pm@example.com",
        "markdown_body": "## REQ-003: [DESCOPED] Dark mode\nDeferred to Q3.",
    }
    r2 = client.post("/convert", json=descope_payload)
    assert r2.status_code == 200
    assert r2.json()["results"][0]["action"] == "closed_descoped"
    assert fake.issues[issue_name]["state"] == "CLOSED"
    assert len(fake.comments[issue_name]) == 1

    # Re-running the same BRD must NOT create a spurious removal request
    r3 = client.post("/convert", json=descope_payload)
    assert r3.status_code == 200
    assert r3.json()["results"][0]["action"] == "skipped_unchanged"
    assert len(fake.issues) == 1


def test_pagination_finds_existing_issues_across_pages(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, fake = ssm_env
    fake.page_size_override = 1
    payload = {
        "doc_id": "brd-paged",
        "doc_revision_id": "rev-1",
        "approval_state": "APPROVED",
        "approver_email": "pm@example.com",
        "markdown_body": (
            "## REQ-001: First\nAlpha.\n\n"
            "## REQ-002: Second\nBeta.\n\n"
            "## REQ-003: Third\nGamma."
        ),
    }
    r1 = client.post("/convert", json=payload)
    assert [x["action"] for x in r1.json()["results"]] == ["created", "created", "created"]

    r2 = client.post("/convert", json=payload)
    assert [x["action"] for x in r2.json()["results"]] == [
        "skipped_unchanged",
        "skipped_unchanged",
        "skipped_unchanged",
    ]


def test_multi_app_scoping_prevents_req_id_collisions(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, fake = ssm_env
    r1 = client.post(
        "/convert",
        json={
            "doc_id": "brd-task-board-001",
            "doc_revision_id": "v1",
            "approval_state": "APPROVED",
            "approver_email": "pm@example.com",
            "app_name": "task-board",
            "app_mode": "update",
            "markdown_body": "## REQ-001: Priority badges\nShow task priority.",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["app_name"] == "task-board"
    assert d1["staging_url"] == "https://zy-af-app-staging.cloud.run/task-board"
    assert d1["git_snapshot"]["path"] == "docs/brd/task-board/brd-task-board-001.md"
    assert d1["results"][0]["action"] == "created"

    # A brand new app can also use REQ-001 without colliding with task-board's REQ-001
    r2 = client.post(
        "/convert",
        json={
            "doc_id": "brd-expense-tracker-001",
            "doc_revision_id": "v1",
            "approval_state": "APPROVED",
            "approver_email": "pm@example.com",
            "app_name": "expense-tracker",
            "app_mode": "create",
            "markdown_body": "## REQ-001: Create Expense Tracker\nTrack team expenses.",
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["app_name"] == "expense-tracker"
    assert d2["app_mode"] == "create"
    assert d2["results"][0]["action"] == "created"
    assert len(fake.issues) == 2

    expense_issue = fake.issues[d2["results"][0]["issue"]]
    assert expense_issue["title"] == "[expense-tracker] REQ-001: Create Expense Tracker"
    assert "https://zy-af-app-staging.cloud.run/expense-tracker" in expense_issue["body"]
    assert "app=expense-tracker;mode=create" in expense_issue["body"]


def test_multi_app_rejects_invalid_or_reserved_slugs(
    ssm_env: tuple[TestClient, FakeSSMServer],
):
    client, _ = ssm_env
    for bad_slug in ("api", "healthz", "My App!", "-bad", "bad-", "a--b"):
        resp = client.post(
            "/convert",
            json={
                "doc_id": "brd-bad",
                "doc_revision_id": "v1",
                "approval_state": "APPROVED",
                "approver_email": "pm@example.com",
                "app_name": bad_slug,
                "markdown_body": "## REQ-001: Test\nBody.",
            },
        )
        assert resp.status_code == 400, f"Expected 400 for {bad_slug!r}, got {resp.status_code}"
