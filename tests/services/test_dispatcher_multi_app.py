"""Unit tests for multi-app discovery, slug validation, and BRD sample generation in dispatcher."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest
from fastapi import HTTPException

from services.dispatcher.dashboard import DASHBOARD_HTML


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
    spec = importlib.util.spec_from_file_location("dispatcher_main_multi_app", mod_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_normalize_app_name_valid_and_invalid():
    dispatcher = _load_dispatcher_module()
    assert dispatcher.normalize_app_name("Expense-Tracker") == "expense-tracker"
    assert dispatcher.normalize_app_name("  ") == "task-board"
    for bad in ("api", "readyz", "static", "bad_name", "123abc", "foo--bar", "foo-"):
        with pytest.raises(HTTPException) as exc_info:
            dispatcher.normalize_app_name(bad)
        assert exc_info.value.status_code == 400


def test_discover_apps_merges_live_and_ssm_issues():
    dispatcher = _load_dispatcher_module()
    live = [
        {"slug": "task-board", "name": "Team Task Board", "description": "Kanban"},
        {"slug": "expense-tracker", "name": "Team Expense Tracker", "description": "Expenses"},
    ]
    issues = [
        {
            "title": "[meeting-notes] REQ-001: Create Notes App",
            "body": "<!-- brd-meta:doc_id=d1;rev=v1;req_id=REQ-001;hash=abc;descoped=false;app=meeting-notes;mode=create -->",
        },
        {
            "title": "REQ-002: Legacy issue without app tag",
            "body": "Legacy body",
        },
        {
            "title": "[platform] Multi-app subpath routing (/task-board, App Directory /, and /api/apps)",
            "body": "Infra tracking issue, not a user app.",
        },
    ]
    apps = dispatcher.discover_apps(live_apps=live, ssm_issues=issues)
    slugs = [a["slug"] for a in apps]
    assert slugs == ["task-board", "expense-tracker", "meeting-notes"]
    assert "platform" not in slugs
    assert apps[1]["staging_url"] == "https://zy-af-app-staging.cloud.run/expense-tracker"
    assert apps[2]["prod_url"] == "https://zy-af-app-prod.cloud.run/meeting-notes"


def test_build_next_brd_sample_create_and_update():
    dispatcher = _load_dispatcher_module()
    created = dispatcher.build_next_brd_sample([], offset=0, app_name="inventory-hub", app_mode="create")
    assert created["app_name"] == "inventory-hub"
    assert created["app_mode"] == "create"
    assert created["req_id"] == "REQ-001"
    assert "https://zy-af-app-staging.cloud.run/inventory-hub" in created["markdown_body"]
    assert "src/apps/inventory_hub/" in created["markdown_body"]

    # Update mode scopes REQ numbering per app
    issues = [
        {"title": "[task-board] REQ-009: Something", "body": ""},
        {"title": "[inventory-hub] REQ-001: Create Inventory Hub", "body": ""},
    ]
    updated = dispatcher.build_next_brd_sample(issues, offset=0, app_name="inventory-hub", app_mode="update")
    assert updated["app_name"] == "inventory-hub"
    assert updated["req_id"] == "REQ-002"
    assert "https://zy-af-app-staging.cloud.run/inventory-hub" in updated["markdown_body"]


def test_dashboard_html_contains_app_selector_controls():
    assert 'id="brd-app-select"' in DASHBOARD_HTML
    assert 'id="brd-new-app-name"' in DASHBOARD_HTML
    assert 'id="brd-app-url-preview"' in DASHBOARD_HTML
    assert "/apps?repository=" in DASHBOARD_HTML
