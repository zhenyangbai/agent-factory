from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest


def _load_dispatcher_module():
    if "google.cloud.firestore" not in sys.modules:
        google_mod = sys.modules.setdefault("google", types.ModuleType("google"))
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
