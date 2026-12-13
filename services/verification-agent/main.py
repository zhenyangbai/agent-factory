"""Read-Only Staging Verification Agent (Cloud Run in `zy-af-app-staging`).

Inspects Cloud Run staging probes, Cloud Logging errors, Cloud Monitoring SLO metrics,
and Cloud Deploy release state, then uses Gemini 4 Carbon (`locations/global`) to produce
an advisory Promote / Rollback recommendation ahead of Human Gate 4.

Strict fail-closed guarantee:
- Holds ZERO roles in `zy-af-app-prod` and CANNOT approve or promote releases.
- Any probe failure, telemetry error, or model timeout fails closed to `MANUAL_REVIEW_REQUIRED`.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any

import google.auth
import google.auth.transport.requests
import google.oauth2.id_token
import requests
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Agent Factory Staging Verification Agent", version="0.1.0")

STAGING_PROJECT = os.getenv("STAGING_PROJECT", "zy-af-app-staging")
STAGING_REGION = os.getenv("STAGING_REGION", "us-central1")
STAGING_SERVICE = os.getenv("STAGING_SERVICE", "agent-factory-app")
STAGING_URL = os.getenv("STAGING_URL", "https://agent-factory-app-62gaye26jq-uc.a.run.app").rstrip("/")
DEPLOY_PIPELINE = os.getenv("DEPLOY_PIPELINE", "app-release-pipeline")
VERTEX_MODEL = os.getenv("VERTEX_MODEL", "gemini-4-carbon")


class VerifyRequest(BaseModel):
    lookback_minutes: int = Field(default=30, ge=5, le=1440)
    extra_probe_path: str = Field(default="/version")


def _adc_headers() -> dict[str, str]:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return {"Authorization": f"Bearer {creds.token}"}


def _probe_staging(path: str) -> dict[str, Any]:
    if not path.startswith("/") or ".." in path or any(c.isspace() for c in path):
        return {"path": path, "ok": False, "error": "invalid probe path"}
    try:
        auth_req = google.auth.transport.requests.Request()
        id_token = google.oauth2.id_token.fetch_id_token(auth_req, STAGING_URL)
        resp = requests.get(
            f"{STAGING_URL}{path}",
            headers={"Authorization": f"Bearer {id_token}"},
            timeout=15,
        )
        return {
            "url": f"{STAGING_URL}{path}",
            "status_code": resp.status_code,
            "ok": resp.status_code == 200,
            "body": resp.text[:300],
        }
    except Exception as exc:
        return {"url": f"{STAGING_URL}{path}", "ok": False, "error": str(exc)[:300]}


def _query_recent_errors(headers: dict[str, str], lookback_minutes: int) -> dict[str, Any]:
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=lookback_minutes)).isoformat()
    try:
        resp = requests.post(
            "https://logging.googleapis.com/v2/entries:list",
            headers={**headers, "Content-Type": "application/json"},
            json={
                "resourceNames": [f"projects/{STAGING_PROJECT}"],
                "filter": (
                    f'resource.type="cloud_run_revision" '
                    f'AND resource.labels.service_name="{STAGING_SERVICE}" '
                    f'AND severity>=ERROR AND timestamp>="{since}"'
                ),
                "orderBy": "timestamp desc",
                "pageSize": 15,
            },
            timeout=15,
        )
        if resp.status_code >= 300:
            return {"ok": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        entries = resp.json().get("entries", [])
        samples = [
            {
                "timestamp": e.get("timestamp"),
                "severity": e.get("severity"),
                "message": (e.get("textPayload") or str(e.get("jsonPayload") or ""))[:200],
            }
            for e in entries[:5]
        ]
        return {"ok": True, "error_count": len(entries), "samples": samples}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def _query_monitoring_requests(headers: dict[str, str], lookback_minutes: int) -> dict[str, Any]:
    now = dt.datetime.now(dt.timezone.utc)
    start = now - dt.timedelta(minutes=lookback_minutes)
    try:
        resp = requests.get(
            f"https://monitoring.googleapis.com/v3/projects/{STAGING_PROJECT}/timeSeries",
            headers=headers,
            params={
                "filter": (
                    'metric.type="run.googleapis.com/request_count" '
                    f'AND resource.labels.service_name="{STAGING_SERVICE}"'
                ),
                "interval.startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "interval.endTime": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            timeout=15,
        )
        if resp.status_code >= 300:
            return {"ok": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        series = resp.json().get("timeSeries", [])
        by_code_class: dict[str, int] = {}
        for ts in series:
            code_class = (ts.get("metric", {}).get("labels") or {}).get("response_code_class", "unknown")
            total = sum(int(p.get("value", {}).get("int64Value", 0)) for p in ts.get("points", []))
            by_code_class[code_class] = by_code_class.get(code_class, 0) + total
        return {"ok": True, "requests_by_code_class": by_code_class}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def _query_latest_release(headers: dict[str, str]) -> dict[str, Any]:
    try:
        url = (
            f"https://clouddeploy.googleapis.com/v1/projects/{STAGING_PROJECT}/locations/{STAGING_REGION}"
            f"/deliveryPipelines/{DEPLOY_PIPELINE}/releases"
        )
        resp = requests.get(url, headers=headers, params={"pageSize": 3}, timeout=15)
        if resp.status_code >= 300:
            return {"ok": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        releases = resp.json().get("releases", [])
        latest = releases[0] if releases else None
        return {
            "ok": True,
            "latest_release": latest.get("name").rsplit("/", 1)[-1] if latest else None,
            "create_time": latest.get("createTime") if latest else None,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def _llm_recommendation(headers: dict[str, str], evidence: dict[str, Any]) -> dict[str, Any]:
    prompt = (
        "You are the Read-Only Staging Verification Agent for Agent Factory on Google Cloud.\n"
        "Analyze the live staging telemetry below and return ONLY valid JSON with keys:\n"
        '{"recommendation": "PROMOTE" | "ROLLBACK" | "MANUAL_REVIEW_REQUIRED", '
        '"confidence": "HIGH" | "MEDIUM" | "LOW", '
        '"rationale": "<2 concise sentences referencing exact probe/log/metric values>"}\n'
        "Rules: If any probe failed, if error_count > 0, or if telemetry failed to load, "
        'you MUST return "ROLLBACK" or "MANUAL_REVIEW_REQUIRED" (never "PROMOTE").\n\n'
        f"Telemetry JSON:\n{json.dumps(evidence, indent=2)}"
    )
    url = (
        f"https://aiplatform.googleapis.com/v1/projects/{STAGING_PROJECT}"
        f"/locations/global/publishers/google/models/{VERTEX_MODEL}:generateContent"
    )
    resp = requests.post(
        url,
        headers={**headers, "Content-Type": "application/json"},
        json={
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout=60,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Vertex AI HTTP {resp.status_code}: {resp.text[:300]}")
    parts = resp.json()["candidates"][0]["content"]["parts"]
    raw_text = "".join(p.get("text", "") for p in parts if p.get("text")).strip()
    parsed = json.loads(raw_text)
    rec = parsed.get("recommendation", "MANUAL_REVIEW_REQUIRED")
    if rec not in {"PROMOTE", "ROLLBACK", "MANUAL_REVIEW_REQUIRED"}:
        rec = "MANUAL_REVIEW_REQUIRED"
    return {
        "recommendation": rec,
        "confidence": parsed.get("confidence", "LOW"),
        "rationale": parsed.get("rationale", ""),
    }


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "verification-agent",
        "project": STAGING_PROJECT,
        "target_service": STAGING_SERVICE,
        "can_approve_prod": False,
        "fail_closed": True,
    }


@app.post("/verify")
def verify_staging(req: VerifyRequest | None = None) -> dict[str, Any]:
    req = req or VerifyRequest()
    headers = _adc_headers()
    readyz_probe = _probe_staging("/readyz")
    extra_probe = _probe_staging(req.extra_probe_path)
    errors = _query_recent_errors(headers, req.lookback_minutes)
    metrics = _query_monitoring_requests(headers, req.lookback_minutes)
    release = _query_latest_release(headers)

    evidence = {
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "staging_service": STAGING_SERVICE,
        "lookback_minutes": req.lookback_minutes,
        "probes": {"readyz": readyz_probe, "extra": extra_probe},
        "logging": errors,
        "monitoring": metrics,
        "cloud_deploy": release,
    }

    # Hard fail-closed deterministic check before even consulting the LLM
    hard_fail = not readyz_probe.get("ok") or not errors.get("ok") or not metrics.get("ok")
    if hard_fail:
        verdict = {
            "recommendation": "MANUAL_REVIEW_REQUIRED",
            "confidence": "HIGH",
            "rationale": "Fail-closed: staging readiness probe or telemetry collection failed.",
        }
    else:
        try:
            verdict = _llm_recommendation(headers, evidence)
            if errors.get("error_count", 0) > 0 and verdict["recommendation"] == "PROMOTE":
                verdict["recommendation"] = "MANUAL_REVIEW_REQUIRED"
        except Exception as exc:
            verdict = {
                "recommendation": "MANUAL_REVIEW_REQUIRED",
                "confidence": "LOW",
                "rationale": f"Fail-closed due to Vertex AI analysis error: {str(exc)[:200]}",
            }

    return {
        **verdict,
        "advisory_only": True,
        "human_gate_4_required": True,
        "evidence": evidence,
    }
