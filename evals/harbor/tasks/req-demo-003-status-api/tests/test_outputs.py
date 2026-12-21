"""Harbor outcome verifier for `req-demo-003-status-api`."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path


def test_status_payload_and_route():
    workspace = Path("/workspace")
    if workspace.exists() and str(workspace) not in sys.path:
        sys.path.insert(0, str(workspace))

    mod = importlib.import_module("src.main")
    assert hasattr(mod, "status_payload"), "src/main.py must define status_payload()"

    payload = mod.status_payload(uptime_seconds=12.345)
    assert payload["status"] == "ok"
    assert payload["service"] == "agent-factory-app"
    assert "version" in payload
    assert "env" in payload
    assert "build_sha" in payload
    assert payload["uptime_seconds"] == 12.35

    auto_payload = mod.status_payload()
    assert isinstance(auto_payload["uptime_seconds"], (int, float))
    assert auto_payload["uptime_seconds"] >= 0
