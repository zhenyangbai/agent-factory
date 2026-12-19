"""Agent Factory Dispatcher (Cloud Run): 5m poll + /agent webhook with Firestore atomic leases and Vertex AI Agent Engine invocation."""

from __future__ import annotations

import datetime as dt
import json
import os
import uuid
from pathlib import Path
from typing import Any

import google.auth
import google.auth.transport.requests
import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from google.cloud import firestore
from pydantic import BaseModel, Field

app = FastAPI(title="Agent Factory Dispatcher", version="0.6.0")

SEVERITY_RANK = {"MINIMAL": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "CRITICAL": 5}

PROJECT_ID = os.getenv("GCP_PROJECT", "zy-af-factory-prod")
LEASE_TTL_SECONDS = int(os.getenv("LEASE_TTL_SECONDS", "1800"))
AGENT_ENGINE_RESOURCE = os.getenv("AGENT_ENGINE_RESOURCE", "").strip()
AGENT_ENGINE_LOCATION = os.getenv("AGENT_ENGINE_LOCATION", "us-central1").strip()
SSM_PROJECT = os.getenv("SSM_PROJECT", "zy-af-source-ci")
SSM_REGION = os.getenv("SSM_REGION", "us-central1")
SSM_API_HOST = os.getenv("SSM_API_HOST", "securesourcemanager.googleapis.com")
BRD_CONVERTER_URL = os.getenv("BRD_CONVERTER_URL", "https://brd-converter-2og4mixpkq-uc.a.run.app").rstrip("/")
ALLOWED_REPOS = {
    r.strip()
    for r in os.getenv("ALLOWED_REPOS", "app,agent-factory,sandbox").split(",")
    if r.strip()
}
ALLOWED_MAINTAINERS = {
    e.strip().lower()
    for e in os.getenv("ALLOWED_MAINTAINERS", "admin@zhenyangbai.altostrat.com").split(",")
    if e.strip()
}

_db: firestore.Client | None = None


def get_db() -> firestore.Client:
    global _db
    if _db is None:
        _db = firestore.Client(project=PROJECT_ID)
    return _db


def _adc_headers() -> dict[str, str]:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return {"Authorization": f"Bearer {creds.token}"}


class DispatchRequest(BaseModel):
    repository: str = Field(default="app", min_length=1)
    issue_number: int = Field(..., ge=1)
    actor: str = Field(..., min_length=3)
    labels: list[str] = Field(default_factory=list)
    trigger: str = Field(default="webhook", pattern="^(poll|webhook)$")
    prompt: str | None = Field(default=None)


class CodeMenderRequest(BaseModel):
    repository: str = Field(default="app", min_length=1)
    trigger: str = Field(default="cloudbuild", pattern="^(cloudbuild|schedule|manual)$")
    min_severity: str = Field(default="HIGH", pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$")
    branch_name: str | None = Field(default=None)
    dry_run: bool = False


class BrdIntakeRequest(BaseModel):
    doc_id: str = Field(..., min_length=1)
    doc_revision_id: str = Field(default="v1", min_length=1)
    approver_email: str = Field(default="admin@zhenyangbai.altostrat.com", min_length=3)
    approval_confirmed: bool = False
    markdown_body: str = Field(..., min_length=1)
    dry_run: bool = False


@firestore.transactional
def _acquire_lease_tx(
    transaction: firestore.Transaction,
    doc_ref: firestore.DocumentReference,
    run_id: str,
    actor: str,
    trigger: str,
    now: dt.datetime,
    expires_at: dt.datetime,
) -> tuple[bool, str]:
    snap = doc_ref.get(transaction=transaction)
    if snap.exists:
        data = snap.to_dict() or {}
        existing_exp = data.get("expires_at")
        if existing_exp and existing_exp > now and data.get("status") == "IN_PROGRESS":
            return False, f"active lease held by run {data.get('run_id')}"
    transaction.set(
        doc_ref,
        {
            "run_id": run_id,
            "actor": actor,
            "trigger": trigger,
            "status": "IN_PROGRESS",
            "acquired_at": now,
            "expires_at": expires_at,
            "agent_engine_resource": AGENT_ENGINE_RESOURCE or None,
        },
    )
    return True, run_id


def _iso(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, dt.datetime):
        if val.tzinfo is None:
            val = val.replace(tzinfo=dt.timezone.utc)
        return val.astimezone(dt.timezone.utc).isoformat()
    return str(val)


def _fetch_ssm_issue_titles(repository: str) -> dict[int, str]:
    """Return {issue_number: title} for a repository to enrich lease display."""
    if repository not in ALLOWED_REPOS:
        return {}
    url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repository}/issues"
    )
    titles: dict[int, str] = {}
    try:
        resp = requests.get(url, headers=_adc_headers(), timeout=10)
        if resp.status_code < 300:
            for item in resp.json().get("issues", []):
                name = str(item.get("name") or "")
                tail = name.rsplit("/", 1)[-1]
                if tail.isdigit():
                    titles[int(tail)] = str(item.get("title") or "")
    except Exception:
        pass
    return titles


def _format_tool_args(args: Any) -> str:
    if not isinstance(args, dict) or not args:
        return ""
    skip_keys = {"file_contents", "files", "content", "body", "markdown_body", "patch"}
    parts: list[str] = []
    for k, v in list(args.items())[:5]:
        if k in skip_keys:
            if isinstance(v, dict):
                parts.append(f"{k}=<{len(v)} file(s)>")
            else:
                parts.append(f"{k}=<{len(str(v))} chars>")
            continue
        s = str(v).replace("\n", " ").strip()
        if len(s) > 48:
            s = s[:45] + "..."
        parts.append(f"{k}={s!r}")
    return ", ".join(parts)


def _stream_agent_engine_events(
    raw_lines: Any,
    on_progress: Any = None,
) -> dict[str, Any]:
    agents_invoked: list[str] = []
    tools_invoked: list[str] = []
    agent_tools: dict[str, list[str]] = {}
    live_logs: list[str] = []
    text_chunks: list[str] = []
    current_agent: str | None = None
    current_action: str | None = None

    def _append_log(msg: str) -> None:
        ts = dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")
        live_logs.append(f"{ts} {msg}")
        if len(live_logs) > 60:
            del live_logs[:-60]

    for line in raw_lines:
        if isinstance(line, bytes):
            line = line.decode("utf-8", errors="replace")
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("data:"):
            stripped = stripped[5:].strip()
        if not stripped or stripped == "[DONE]":
            continue
        try:
            event = json.loads(stripped)
        except json.JSONDecodeError:
            continue

        changed = False
        author = event.get("author")
        if author:
            if author != current_agent:
                current_agent = author
                current_action = "thinking..."
                _append_log(f"[{author}] active")
                changed = True
            if author not in agents_invoked:
                agents_invoked.append(author)

        content = event.get("content") or {}
        for part in content.get("parts") or []:
            if not isinstance(part, dict):
                continue
            fc = part.get("function_call") or part.get("functionCall")
            if isinstance(fc, dict) and fc.get("name"):
                name = str(fc["name"])
                if name not in tools_invoked:
                    tools_invoked.append(name)
                if author:
                    bucket = agent_tools.setdefault(author, [])
                    if name not in bucket:
                        bucket.append(name)
                arg_str = _format_tool_args(fc.get("args"))
                current_action = f"calling {name}"
                _append_log(f"[{author or 'agent'}] → {name}({arg_str})")
                changed = True

            fr = part.get("function_response") or part.get("functionResponse")
            if isinstance(fr, dict) and fr.get("name"):
                rname = str(fr["name"])
                resp_obj = fr.get("response")
                status_hint = ""
                if isinstance(resp_obj, dict):
                    if resp_obj.get("error"):
                        status_hint = f" ERROR: {str(resp_obj['error'])[:80]}"
                    elif resp_obj.get("status"):
                        status_hint = f" ({resp_obj['status']})"
                    elif resp_obj.get("pr_number"):
                        status_hint = f" (PR #{resp_obj['pr_number']})"
                current_action = f"completed {rname}"
                _append_log(f"[{author or 'agent'}] ✓ {rname}{status_hint}")
                changed = True

            if part.get("text"):
                txt = str(part["text"]).strip()
                if txt:
                    text_chunks.append(txt)
                    snippet = txt.splitlines()[0].strip()[:140]
                    if snippet:
                        current_action = snippet[:80]
                        _append_log(f"[{author or 'agent'}] {snippet}")
                        changed = True

        if changed and callable(on_progress):
            on_progress(
                {
                    "current_agent": current_agent,
                    "current_action": current_action,
                    "agents_invoked": list(agents_invoked),
                    "tools_invoked": list(tools_invoked),
                    "agent_tools": {k: list(v) for k, v in agent_tools.items()},
                    "live_logs": list(live_logs),
                }
            )

    final_text = "\n\n".join(text_chunks[-3:]) if text_chunks else ""
    return {
        "agents_invoked": agents_invoked,
        "tools_invoked": tools_invoked,
        "agent_tools": agent_tools,
        "live_logs": live_logs,
        "summary": final_text[:3000],
    }


def _parse_agent_engine_events(raw_lines: list[str]) -> dict[str, Any]:
    return _stream_agent_engine_events(raw_lines)


def _invoke_agent_engine(
    run_id: str,
    repository: str,
    issue_number: int,
    actor: str,
    prompt_override: str | None = None,
    doc_ref: Any = None,
) -> dict[str, Any]:
    if not AGENT_ENGINE_RESOURCE:
        return {"status": "SKIPPED", "reason": "AGENT_ENGINE_RESOURCE not configured"}

    message = prompt_override or (
        f"Run ID {run_id}: Execute the Agent Factory workflow for Secure Source Manager "
        f"repository '{repository}' issue #{issue_number} (dispatched by {actor}). "
        "1) Read the issue with `get_ssm_issue`, draft a concise plan and `agent/<issue>-<slug>` branch name; "
        "2) Validate the branch name with `validate_agent_branch` and PR link format `Fixes: #<issue>` with `extract_linked_issues`; "
        "3) Verify the staging Cloud Run service with `check_staging_readiness` and report pass/fail evidence. "
        "Do not merge to `main` or promote to production."
    )

    url = (
        f"https://{AGENT_ENGINE_LOCATION}-aiplatform.googleapis.com/v1/"
        f"{AGENT_ENGINE_RESOURCE}:streamQuery?alt=sse"
    )
    payload = {
        "class_method": "async_stream_query",
        "input": {
            "user_id": actor,
            "message": message,
        },
    }
    resp = requests.post(
        url,
        headers={**_adc_headers(), "Content-Type": "application/json"},
        json=payload,
        timeout=840,
        stream=True,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Agent Engine HTTP {resp.status_code}: {resp.text[:500]}")

    last_flush = [0.0]
    last_sig = [""]

    def _flush_progress(state: dict[str, Any]) -> None:
        if doc_ref is None:
            return
        import time

        now_mono = time.monotonic()
        sig = f"{state.get('current_agent')}|{state.get('current_action')}"
        if sig == last_sig[0] and (now_mono - last_flush[0]) < 1.5:
            return
        last_flush[0] = now_mono
        last_sig[0] = sig
        try:
            doc_ref.update(
                {
                    "current_agent": state.get("current_agent"),
                    "current_action": state.get("current_action"),
                    "agents_invoked": state.get("agents_invoked", []),
                    "tools_invoked": state.get("tools_invoked", []),
                    "agent_tools": state.get("agent_tools", {}),
                    "live_logs": state.get("live_logs", []),
                    "updated_at": dt.datetime.now(dt.timezone.utc),
                }
            )
        except Exception:
            pass

    parsed = _stream_agent_engine_events(resp.iter_lines(decode_unicode=True), on_progress=_flush_progress)
    return {
        "status": "COMPLETED",
        "agent_engine_resource": AGENT_ENGINE_RESOURCE,
        **parsed,
    }


def _status_payload() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "dispatcher",
        "project": PROJECT_ID,
        "maintainers_count": len(ALLOWED_MAINTAINERS),
        "lease_ttl_seconds": LEASE_TTL_SECONDS,
        "agent_engine_configured": bool(AGENT_ENGINE_RESOURCE),
        "agent_engine_resource": AGENT_ENGINE_RESOURCE or None,
    }


@app.get("/", response_class=HTMLResponse)
def control_tower_dashboard() -> HTMLResponse:
    """Serve the IAP-protected Agent Factory Control Tower dashboard."""
    try:
        from dashboard import DASHBOARD_HTML
    except ImportError:
        from services.dispatcher.dashboard import DASHBOARD_HTML

    return HTMLResponse(
        content=DASHBOARD_HTML,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        },
    )


@app.get("/assets/agent-factory-architecture.png")
def architecture_diagram_png() -> FileResponse:
    """Serve the high-resolution Figma architecture diagram embedded in the Control Tower."""
    resolved = Path(__file__).resolve()
    candidates = [resolved.parent / "assets" / "agent-factory-architecture.png"]
    if len(resolved.parents) > 2:
        candidates.append(resolved.parents[2] / "assets" / "agent-factory-architecture.png")
    for path in candidates:
        if path.exists():
            return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})
    raise HTTPException(status_code=404, detail="Architecture diagram asset not found")


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return _status_payload()


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    return _status_payload()


@app.post("/poll")
def poll_ready_issues(repository: str = "app") -> dict[str, Any]:
    """Invoked every 5 minutes by Cloud Scheduler to sweep open SSM issues."""
    if repository not in ALLOWED_REPOS:
        raise HTTPException(status_code=400, detail=f"Repository '{repository}' is not allowed")

    url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repository}/issues"
    )
    open_issues: list[dict[str, Any]] = []
    ssm_error: str | None = None
    try:
        resp = requests.get(url, headers=_adc_headers(), timeout=15)
        if resp.status_code < 300:
            for item in resp.json().get("issues", []):
                if item.get("state") == "OPEN":
                    open_issues.append(
                        {
                            "name": item.get("name"),
                            "title": item.get("title"),
                        }
                    )
        else:
            ssm_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as exc:
        ssm_error = str(exc)

    return {
        "status": "ok",
        "trigger": "poll",
        "repository": repository,
        "open_issues_count": len(open_issues),
        "open_issues": open_issues,
        "ssm_error": ssm_error,
        "agent_engine_configured": bool(AGENT_ENGINE_RESOURCE),
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


@app.post("/webhook")
def handle_agent_trigger(req: DispatchRequest) -> dict[str, Any]:
    """Enforce maintainer allowlist, `agent-ready` label, atomic Firestore lease, and Agent Engine dispatch."""
    if req.repository not in ALLOWED_REPOS:
        raise HTTPException(status_code=400, detail=f"Repository '{req.repository}' is not allowed")

    actor = req.actor.strip().lower()
    if actor not in ALLOWED_MAINTAINERS:
        raise HTTPException(
            status_code=403,
            detail=f"Actor '{actor}' is not authorized in maintainer allowlist",
        )

    labels = set(req.labels)
    if "agent-ready" not in labels:
        raise HTTPException(status_code=409, detail="Issue missing required 'agent-ready' label")
    if "agent-in-progress" in labels or "agent-blocked" in labels:
        raise HTTPException(status_code=409, detail="Issue already in progress or blocked")

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    now = dt.datetime.now(dt.timezone.utc)
    expires_at = now + dt.timedelta(seconds=LEASE_TTL_SECONDS)
    doc_ref = get_db().collection("agent_leases").document(f"{req.repository}__{req.issue_number}")

    acquired, info = _acquire_lease_tx(
        get_db().transaction(), doc_ref, run_id, actor, req.trigger, now, expires_at
    )
    if not acquired:
        raise HTTPException(status_code=409, detail=info)

    issue_titles = _fetch_ssm_issue_titles(req.repository)
    issue_title = issue_titles.get(req.issue_number) or f"SSM Issue #{req.issue_number}"
    start_ts = now.strftime("%H:%M:%S")
    doc_ref.update(
        {
            "issue_title": issue_title,
            "current_agent": "agent_factory_orchestrator",
            "current_action": f"Dispatching {req.repository}#{req.issue_number} to Agent Engine...",
            "live_logs": [f"{start_ts} [dispatcher] Lease acquired for {req.repository}#{req.issue_number} — {issue_title}"],
            "updated_at": now,
        }
    )

    try:
        engine_result = _invoke_agent_engine(
            run_id=run_id,
            repository=req.repository,
            issue_number=req.issue_number,
            actor=actor,
            prompt_override=req.prompt,
            doc_ref=doc_ref,
        )
        final_status = engine_result.get("status", "COMPLETED")
        doc_ref.update(
            {
                "status": final_status,
                "completed_at": dt.datetime.now(dt.timezone.utc),
                "updated_at": dt.datetime.now(dt.timezone.utc),
                "current_agent": None,
                "current_action": "Completed",
                "agents_invoked": engine_result.get("agents_invoked", []),
                "tools_invoked": engine_result.get("tools_invoked", []),
                "agent_tools": engine_result.get("agent_tools", {}),
                "live_logs": engine_result.get("live_logs", []),
                "summary": engine_result.get("summary", ""),
            }
        )
    except Exception as exc:
        doc_ref.update(
            {
                "status": "FAILED",
                "completed_at": dt.datetime.now(dt.timezone.utc),
                "updated_at": dt.datetime.now(dt.timezone.utc),
                "current_agent": None,
                "current_action": f"Failed: {str(exc)[:120]}",
                "error": str(exc)[:500],
            }
        )
        raise HTTPException(status_code=502, detail=f"Agent Engine execution failed: {exc}")

    return {
        "status": "dispatched",
        "run_id": run_id,
        "repository": req.repository,
        "issue_number": req.issue_number,
        "lease_expires_at": expires_at.isoformat(),
        "agent_engine": engine_result,
    }


@app.get("/leases")
def list_leases() -> dict[str, Any]:
    docs = list(get_db().collection("agent_leases").limit(50).stream())
    repos_seen = {d.id.split("__", 1)[0] for d in docs if "__" in d.id}
    issue_titles_by_repo = {r: _fetch_ssm_issue_titles(r) for r in repos_seen if r in ALLOWED_REPOS}

    now_utc = dt.datetime.now(dt.timezone.utc)
    items = []
    for d in docs:
        data = d.to_dict() or {}
        repo_part, _, target_part = d.id.partition("__")
        inferred_title = data.get("issue_title")
        if not inferred_title:
            if target_part == "codemender":
                cve_n = data.get("fixable_cve_count")
                inferred_title = (
                    f"CodeMender Security Sweep ({cve_n} fixable CVEs)"
                    if cve_n is not None
                    else "CodeMender Security Remediation Sweep"
                )
            elif target_part.isdigit():
                inferred_title = (issue_titles_by_repo.get(repo_part) or {}).get(int(target_part))

        status = data.get("status")
        expires_at = data.get("expires_at")
        if status == "IN_PROGRESS" and isinstance(expires_at, dt.datetime):
            exp_utc = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=dt.timezone.utc)
            if exp_utc < now_utc:
                status = "TIMED_OUT"

        items.append(
            {
                "id": d.id,
                "run_id": data.get("run_id"),
                "status": status,
                "actor": data.get("actor"),
                "trigger": data.get("trigger"),
                "issue_title": inferred_title,
                "acquired_at": _iso(data.get("acquired_at")),
                "completed_at": _iso(data.get("completed_at")),
                "updated_at": _iso(data.get("updated_at")),
                "current_agent": None if status == "TIMED_OUT" else data.get("current_agent"),
                "current_action": (
                    "Lease TTL expired before dispatcher received completion"
                    if status == "TIMED_OUT"
                    else data.get("current_action")
                ),
                "agents_invoked": data.get("agents_invoked", []),
                "tools_invoked": data.get("tools_invoked", []),
                "agent_tools": data.get("agent_tools", {}),
                "live_logs": data.get("live_logs", []),
                "summary": data.get("summary", ""),
                "error": data.get("error"),
            }
        )
    items.sort(key=lambda x: x.get("acquired_at") or "", reverse=True)
    return {"leases": items}


def _find_open_security_pr(repository: str) -> dict[str, str] | None:
    """Return the first open `agent/sec-*` PR in `repository` to deduplicate CodeMender runs."""
    url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repository}/pullRequests"
    )
    resp = requests.get(url, headers=_adc_headers(), timeout=15)
    if resp.status_code >= 300:
        return None
    for pr in resp.json().get("pullRequests", []):
        if pr.get("state") != "OPEN":
            continue
        head_ref = ((pr.get("head") or {}).get("ref") or "").strip()
        if head_ref.startswith("agent/sec-"):
            return {"name": pr.get("name", ""), "head_ref": head_ref, "title": pr.get("title", "")}
    return None


def _list_fixable_cves(min_severity: str = "HIGH", max_results: int = 100) -> list[dict[str, Any]]:
    """Query Artifact Analysis for fixable CVEs at or above `min_severity`."""
    threshold = SEVERITY_RANK.get(min_severity.upper(), 4)
    url = f"https://containeranalysis.googleapis.com/v1/projects/{SSM_PROJECT}/occurrences"
    resp = requests.get(
        url,
        headers=_adc_headers(),
        params={"filter": 'kind="VULNERABILITY"', "pageSize": max(1, min(int(max_results), 100))},
        timeout=20,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Container Analysis HTTP {resp.status_code}: {resp.text[:300]}")

    fixable: list[dict[str, Any]] = []
    for occ in resp.json().get("occurrences", []):
        vuln = occ.get("vulnerability") or {}
        if not vuln.get("fixAvailable"):
            continue
        sev = (vuln.get("effectiveSeverity") or vuln.get("severity") or "UNKNOWN").upper()
        if SEVERITY_RANK.get(sev, 0) < threshold:
            continue
        pkgs = sorted(
            {p.get("affectedPackage", "") for p in vuln.get("packageIssue") or [] if p.get("affectedPackage")}
        )
        fixable.append(
            {
                "severity": sev,
                "cve": (vuln.get("shortDescription") or "")[:64],
                "packages": pkgs,
                "resource_uri": occ.get("resourceUri", ""),
            }
        )
    return fixable


@app.post("/codemender")
def trigger_codemender(req: CodeMenderRequest) -> dict[str, Any]:
    """Deduplicated, loop-safe CodeMender trigger for Cloud Build check-ins and nightly sweeps."""
    if req.repository not in ALLOWED_REPOS:
        raise HTTPException(status_code=400, detail=f"Repository '{req.repository}' is not allowed")

    branch = (req.branch_name or "").strip()
    if branch.startswith("agent/sec-"):
        return {
            "status": "skipped",
            "reason": f"skipping '{branch}' to prevent CodeMender remediation loop",
            "repository": req.repository,
            "trigger": req.trigger,
        }

    open_pr = _find_open_security_pr(req.repository)
    if open_pr is not None:
        return {
            "status": "skipped",
            "reason": "open security remediation PR already exists",
            "repository": req.repository,
            "trigger": req.trigger,
            "open_pr": open_pr,
        }

    try:
        fixable_cves = _list_fixable_cves(min_severity=req.min_severity)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Container Analysis lookup failed: {exc}")

    if not fixable_cves:
        return {
            "status": "clean",
            "repository": req.repository,
            "trigger": req.trigger,
            "min_severity": req.min_severity,
            "fixable_count": 0,
        }

    if req.dry_run:
        return {
            "status": "dry_run",
            "repository": req.repository,
            "trigger": req.trigger,
            "min_severity": req.min_severity,
            "fixable_count": len(fixable_cves),
            "sample_cves": fixable_cves[:10],
        }

    run_id = f"sec-{uuid.uuid4().hex[:12]}"
    actor = "codemender@zy-af-factory-prod.iam.gserviceaccount.com"
    now = dt.datetime.now(dt.timezone.utc)
    expires_at = now + dt.timedelta(seconds=LEASE_TTL_SECONDS)
    doc_ref = get_db().collection("agent_leases").document(f"{req.repository}__codemender")

    acquired, info = _acquire_lease_tx(
        get_db().transaction(), doc_ref, run_id, actor, req.trigger, now, expires_at
    )
    if not acquired:
        raise HTTPException(status_code=409, detail=info)

    summary_lines = "\n".join(
        f"- [{c['severity']}] {c['cve']} (packages: {', '.join(c['packages']) or 'unknown'})"
        for c in fixable_cves[:10]
    )
    prompt = (
        f"Run ID {run_id}: Transfer immediately to `codemender_agent` for repository '{req.repository}' "
        f"(trigger={req.trigger}). Artifact Analysis found {len(fixable_cves)} fixable "
        f"{req.min_severity}+ CVEs:\n{summary_lines}\n\n"
        "Inspect `Dockerfile` and `requirements.txt` via `read_ssm_file`, apply minimal base-image "
        "or dependency remediation on a validated `agent/sec-<slug>` branch via `push_agent_branch_commit`, "
        "and open a PR for Human Gate 3 review. Never push to `main` or merge."
    )

    start_ts = now.strftime("%H:%M:%S")
    doc_ref.update(
        {
            "issue_title": f"CodeMender Security Sweep ({len(fixable_cves)} fixable {req.min_severity}+ CVEs)",
            "current_agent": "codemender_agent",
            "current_action": f"Auditing {len(fixable_cves)} fixable {req.min_severity}+ CVEs...",
            "live_logs": [f"{start_ts} [dispatcher] CodeMender triggered ({req.trigger}) — {len(fixable_cves)} fixable CVEs"],
            "updated_at": now,
        }
    )

    try:
        engine_result = _invoke_agent_engine(
            run_id=run_id,
            repository=req.repository,
            issue_number=0,
            actor=actor,
            prompt_override=prompt,
            doc_ref=doc_ref,
        )
        final_status = engine_result.get("status", "COMPLETED")
        doc_ref.update(
            {
                "status": final_status,
                "completed_at": dt.datetime.now(dt.timezone.utc),
                "updated_at": dt.datetime.now(dt.timezone.utc),
                "current_agent": None,
                "current_action": "Completed",
                "agents_invoked": engine_result.get("agents_invoked", []),
                "tools_invoked": engine_result.get("tools_invoked", []),
                "agent_tools": engine_result.get("agent_tools", {}),
                "live_logs": engine_result.get("live_logs", []),
                "summary": engine_result.get("summary", ""),
                "fixable_cve_count": len(fixable_cves),
            }
        )
    except Exception as exc:
        doc_ref.update(
            {
                "status": "FAILED",
                "completed_at": dt.datetime.now(dt.timezone.utc),
                "updated_at": dt.datetime.now(dt.timezone.utc),
                "current_agent": None,
                "current_action": f"Failed: {str(exc)[:120]}",
                "error": str(exc)[:500],
            }
        )
        raise HTTPException(status_code=502, detail=f"CodeMender Agent Engine run failed: {exc}")

    return {
        "status": "dispatched",
        "run_id": run_id,
        "repository": req.repository,
        "trigger": req.trigger,
        "fixable_count": len(fixable_cves),
        "lease_expires_at": expires_at.isoformat(),
        "agent_engine": engine_result,
    }


def compute_sdlc_metrics(
    leases: list[dict[str, Any]],
    pull_requests: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute AI-native SDLC outcome KPIs from Firestore leases and SSM PRs."""
    total_runs = len(leases)
    completed = sum(1 for item in leases if item.get("status") == "COMPLETED")
    failed = sum(1 for item in leases if item.get("status") == "FAILED")
    in_progress = sum(1 for item in leases if item.get("status") == "IN_PROGRESS")

    durations: list[float] = []
    runs_by_trigger: dict[str, int] = {}
    for item in leases:
        trig = str(item.get("trigger") or "unknown")
        runs_by_trigger[trig] = runs_by_trigger.get(trig, 0) + 1
        start = item.get("acquired_at")
        end = item.get("completed_at")
        if isinstance(start, dt.datetime) and isinstance(end, dt.datetime) and end >= start:
            durations.append((end - start).total_seconds())

    total_prs = len(pull_requests)
    merged_prs = sum(1 for pr in pull_requests if pr.get("state") == "MERGED")
    open_prs = sum(1 for pr in pull_requests if pr.get("state") == "OPEN")
    agent_prs = sum(
        1
        for pr in pull_requests
        if (((pr.get("head") or {}).get("ref") or "").startswith("agent/"))
    )
    codemender_prs = sum(
        1
        for pr in pull_requests
        if (((pr.get("head") or {}).get("ref") or "").startswith("agent/sec-"))
    )

    finished = completed + failed
    return {
        "runs": {
            "total": total_runs,
            "completed": completed,
            "failed": failed,
            "in_progress": in_progress,
            "completion_rate": round(completed / finished, 4) if finished else None,
            "avg_duration_seconds": round(sum(durations) / len(durations), 2) if durations else None,
            "by_trigger": runs_by_trigger,
        },
        "pull_requests": {
            "total": total_prs,
            "merged": merged_prs,
            "open": open_prs,
            "merge_rate": round(merged_prs / total_prs, 4) if total_prs else None,
            "agent_authored": agent_prs,
            "codemender_security": codemender_prs,
        },
    }


@app.get("/metrics")
def get_sdlc_metrics(repository: str = "app") -> dict[str, Any]:
    """Return live AI-native SDLC outcome KPIs (completion rate, cycle time, PR merge rate)."""
    if repository not in ALLOWED_REPOS:
        raise HTTPException(status_code=400, detail=f"Repository '{repository}' is not allowed")

    leases: list[dict[str, Any]] = []
    prefix = f"{repository}__"
    for doc in get_db().collection("agent_leases").limit(200).stream():
        if doc.id.startswith(prefix):
            leases.append(doc.to_dict() or {})

    prs: list[dict[str, Any]] = []
    url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repository}/pullRequests"
    )
    try:
        resp = requests.get(url, headers=_adc_headers(), timeout=15)
        if resp.status_code < 300:
            prs = resp.json().get("pullRequests", [])
    except Exception:
        prs = []

    return {
        "repository": repository,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        **compute_sdlc_metrics(leases, prs),
    }


@app.post("/brd-intake")
def brd_intake_proxy(req: BrdIntakeRequest) -> dict[str, Any]:
    """IAP-authenticated Control Tower endpoint to upload a BRD and invoke brd-converter."""
    import re
    import google.oauth2.id_token

    if not req.approval_confirmed:
        raise HTTPException(
            status_code=403,
            detail="Human Gate 1 blocked: confirm BRD approval before converting to SSM issues.",
        )
    if not re.search(r"^##\s+REQ-\d{3,}\s*[:\-]\s*.+$", req.markdown_body, re.MULTILINE):
        raise HTTPException(
            status_code=400,
            detail="BRD must contain at least one `## REQ-NNN: <title>` section.",
        )

    try:
        auth_req = google.auth.transport.requests.Request()
        id_token = google.oauth2.id_token.fetch_id_token(auth_req, BRD_CONVERTER_URL)
        resp = requests.post(
            f"{BRD_CONVERTER_URL}/convert",
            headers={"Authorization": f"Bearer {id_token}", "Content-Type": "application/json"},
            json={
                "doc_id": req.doc_id.strip(),
                "doc_revision_id": req.doc_revision_id.strip(),
                "approval_state": "APPROVED",
                "approver_email": req.approver_email.strip().lower(),
                "markdown_body": req.markdown_body,
                "dry_run": req.dry_run,
            },
            timeout=30,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to invoke brd-converter: {exc}")

    if resp.status_code >= 300:
        raise HTTPException(status_code=resp.status_code, detail=resp.text[:400])

    data = resp.json()
    # Fetch open SSM issues so the UI can show direct 1-click Gate 2 Dispatch buttons
    open_issues: list[dict[str, Any]] = []
    if not req.dry_run:
        try:
            ssm_url = (
                f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
                "/repositories/app/issues"
            )
            iss_resp = requests.get(ssm_url, headers=_adc_headers(), timeout=15)
            if iss_resp.status_code < 300:
                for item in iss_resp.json().get("issues", []):
                    if item.get("state") == "OPEN":
                        name = item.get("name", "")
                        num = int(name.split("/")[-1]) if name.split("/")[-1].isdigit() else None
                        if num is not None:
                            open_issues.append({"issue_number": num, "title": item.get("title", "")})
        except Exception:
            open_issues = []

    return {**data, "open_issues": open_issues[:10]}


INCREMENTAL_FEATURE_CATALOG: list[dict[str, Any]] = [
    {
        "slug": "priority-badge",
        "match_keywords": ("priority",),
        "title": "Task Priority Badge & High-Priority Filter",
        "requirement": (
            "Allow users to tag tasks with a priority (`low`, `medium`, `high`) and highlight "
            "high-priority items visually on the Team Task Board."
        ),
        "criteria": [
            "Task cards display a clean priority pill (`low`, `medium`, `high`, defaulting to `medium`).",
            "Users can select priority in the Add Task form and filter high-priority tasks.",
            "Unit tests verify default priority handling and backward compatibility with existing tasks.",
        ],
    },
    {
        "slug": "quick-search",
        "match_keywords": ("search",),
        "title": "Live Task Search Bar",
        "requirement": (
            "Add a live search input above the Team Task Board so users can instantly filter "
            "tasks by title or description without reloading the page."
        ),
        "criteria": [
            "A search input filters visible task cards case-insensitively as the user types.",
            "Includes a clear button and displays a friendly empty-state message when no tasks match.",
            "Unit tests verify `/api/tasks` supports optional `?q=` query filtering alongside status filters.",
        ],
    },
    {
        "slug": "due-date-overdue",
        "match_keywords": ("due date", "overdue"),
        "title": "Task Due Date & Overdue Indicator",
        "requirement": (
            "Allow users to attach an optional due date (`YYYY-MM-DD`) to tasks and visually "
            "flag overdue open tasks on the board."
        ),
        "criteria": [
            "Add Task form includes an optional date picker persisted as `due_date` on the task model.",
            "Task cards display the formatted due date and highlight past-due non-done tasks in amber/red.",
            "Unit tests validate `due_date` persistence, optional null handling, and invalid date rejection (422).",
        ],
    },
    {
        "slug": "progress-bar",
        "match_keywords": ("progress bar", "completion progress"),
        "title": "Board Completion Progress Bar & Summary Counter",
        "requirement": (
            "Display a live completion progress bar at the top of the Team Task Board summarizing "
            "how many tasks are `todo`, `in_progress`, and `done`."
        ),
        "criteria": [
            "Header displays live counts (`X of Y tasks done (Z%)`) and a visual progress bar.",
            "Progress bar updates immediately whenever a task is created, updated, or deleted.",
            "Unit tests verify `/api/tasks` response and shell HTML include the progress summary container.",
        ],
    },
    {
        "slug": "assignee-filter",
        "match_keywords": ("assignee", "owner"),
        "title": "Task Assignee Tag & Owner Filter",
        "requirement": (
            "Allow users to assign an optional owner name to each task and filter the board "
            "by assignee."
        ),
        "criteria": [
            "Add Task form supports an optional `assignee` text input persisted on the task.",
            "Task cards render an assignee pill with initials and a filter selector shows all active owners.",
            "Unit tests verify creating, updating, and filtering tasks by `assignee`.",
        ],
    },
    {
        "slug": "dark-mode",
        "match_keywords": ("dark mode", "theme toggle"),
        "title": "Light / Dark Theme Toggle",
        "requirement": (
            "Add a 1-click Light / Dark mode toggle button in the Team Task Board header that "
            "persists the user's preference across reloads."
        ),
        "criteria": [
            "Header includes an accessible theme toggle button switching between light and dark CSS variables.",
            "Selected theme is saved in `localStorage` and restored on page load without layout shift.",
            "Unit tests verify the theme toggle control and dark theme CSS rules are served cleanly.",
        ],
    },
    {
        "slug": "csv-export",
        "match_keywords": ("csv", "export"),
        "title": "Export Visible Tasks to CSV",
        "requirement": (
            "Add an Export CSV button so team leads can download the current task board as a "
            "spreadsheet-ready CSV file."
        ),
        "criteria": [
            "Backend exposes `GET /api/tasks/export.csv` returning `text/csv` with proper RFC-4180 escaping.",
            "UI toolbar includes an `Export CSV` button triggering a clean file download (`team-tasks.csv`).",
            "Unit tests verify CSV header row, escaping of commas/quotes, and non-empty response.",
        ],
    },
    {
        "slug": "sort-controls",
        "match_keywords": ("sort",),
        "title": "Task Board Sorting Controls",
        "requirement": (
            "Allow users to sort tasks on the Team Task Board by newest first, oldest first, "
            "or alphabetically by title."
        ),
        "criteria": [
            "Toolbar includes a Sort dropdown (`Newest`, `Oldest`, `Title A-Z`) that reorders displayed cards.",
            "Backend `GET /api/tasks` supports optional `?sort=created_desc|created_asc|title_asc`.",
            "Unit tests verify deterministic ordering for each sort mode.",
        ],
    },
    {
        "slug": "inline-edit",
        "match_keywords": ("inline", "rename"),
        "title": "Inline Task Title Quick-Edit",
        "requirement": (
            "Allow users to quickly edit a task's title directly on its card without deleting "
            "and recreating the task."
        ),
        "criteria": [
            "Each task card has a compact Edit button that turns the title into an inline input with Save/Cancel.",
            "Saving sends `PATCH /api/tasks/{id}` and updates the card in place with validation for empty titles.",
            "Unit tests verify `PATCH /api/tasks/{id}` updates the title and rejects blank titles with 422.",
        ],
    },
    {
        "slug": "category-tags",
        "match_keywords": ("tag", "label"),
        "title": "Task Category Tags & Click-to-Filter",
        "requirement": (
            "Support optional short category tags (e.g., `ui`, `api`, `ops`) on tasks so teams "
            "can group and filter related work."
        ),
        "criteria": [
            "Task model accepts an optional `tags` list (defaulting to `[]`) and renders each tag as a chip.",
            "Clicking a tag chip filters the board to tasks carrying that tag, with a clear-filter option.",
            "Unit tests verify tag normalization, persistence, and backward compatibility.",
        ],
    },
]


def build_next_brd_sample(existing_issues: list[dict[str, Any]], offset: int = 0) -> dict[str, Any]:
    """Generate the next incremental REQ-NNN BRD based on existing SSM issues."""
    import re

    max_req = 4
    existing_text_parts: list[str] = []
    for item in existing_issues:
        title = str(item.get("title") or "")
        body = str(item.get("body") or "")
        existing_text_parts.append(title.lower())
        for m in re.findall(r"\bREQ-(\d{3,})\b", f"{title}\n{body}", flags=re.IGNORECASE):
            max_req = max(max_req, int(m))

    next_num = max_req + 1
    existing_blob = "\n".join(existing_text_parts)

    remaining = [
        feat
        for feat in INCREMENTAL_FEATURE_CATALOG
        if not any(kw in existing_blob for kw in feat["match_keywords"])
    ]
    pool = remaining if remaining else INCREMENTAL_FEATURE_CATALOG
    chosen = pool[offset % len(pool)]

    req_id = f"REQ-{next_num:03d}"
    doc_id = f"BRD-WEBAPP-{next_num:03d}"
    criteria_lines = "\n".join(f"- {c}" for c in chosen["criteria"])
    markdown_body = (
        f"# Business Requirements Document (BRD): Team Task Board Incremental Feature\n\n"
        f"## {req_id}: {chosen['title']}\n\n"
        f"### Business Requirement\n"
        f"{chosen['requirement']}\n\n"
        f"### Acceptance Criteria\n"
        f"{criteria_lines}\n"
    )
    return {
        "req_id": req_id,
        "doc_id": doc_id,
        "doc_revision_id": "v1",
        "title": chosen["title"],
        "remaining_catalog_count": len(remaining),
        "markdown_body": markdown_body,
    }


@app.get("/next-brd-sample")
def get_next_brd_sample(repository: str = "app", offset: int = 0) -> dict[str, Any]:
    """Dynamically synthesize the next incremental REQ-NNN BRD from live SSM issue history."""
    if repository not in ALLOWED_REPOS:
        raise HTTPException(status_code=400, detail=f"Repository '{repository}' is not allowed")

    issues: list[dict[str, Any]] = []
    ssm_url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repository}/issues"
    )
    try:
        resp = requests.get(ssm_url, headers=_adc_headers(), timeout=15)
        if resp.status_code < 300:
            issues = resp.json().get("issues", [])
    except Exception:
        issues = []

    return {
        "repository": repository,
        **build_next_brd_sample(issues, offset=max(0, int(offset))),
    }
