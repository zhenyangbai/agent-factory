"""Agent Factory Dispatcher (Cloud Run): 5m poll + /agent webhook with Firestore atomic leases."""

from __future__ import annotations

import datetime as dt
import os
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from google.cloud import firestore
from pydantic import BaseModel, Field

app = FastAPI(title="Agent Factory Dispatcher", version="0.1.0")

PROJECT_ID = os.getenv("GCP_PROJECT", "zy-af-factory-prod")
LEASE_TTL_SECONDS = int(os.getenv("LEASE_TTL_SECONDS", "1800"))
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


class DispatchRequest(BaseModel):
    repository: str = Field(default="app", min_length=1)
    issue_number: int = Field(..., ge=1)
    actor: str = Field(..., min_length=3)
    labels: list[str] = Field(default_factory=list)
    trigger: str = Field(default="webhook", pattern="^(poll|webhook)$")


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
        },
    )
    return True, run_id


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "dispatcher",
        "project": PROJECT_ID,
        "maintainers_count": len(ALLOWED_MAINTAINERS),
        "lease_ttl_seconds": LEASE_TTL_SECONDS,
    }


@app.post("/poll")
def poll_ready_issues() -> dict[str, Any]:
    """Invoked every 5 minutes by Cloud Scheduler to sweep `agent-ready` issues."""
    return {
        "status": "ok",
        "trigger": "poll",
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


@app.post("/webhook")
def handle_agent_trigger(req: DispatchRequest) -> dict[str, Any]:
    """Enforce maintainer allowlist, `agent-ready` label, and atomic Firestore lease."""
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

    return {
        "status": "dispatched",
        "run_id": run_id,
        "repository": req.repository,
        "issue_number": req.issue_number,
        "lease_expires_at": expires_at.isoformat(),
    }


@app.get("/leases")
def list_leases() -> dict[str, Any]:
    docs = get_db().collection("agent_leases").limit(50).stream()
    items = []
    for d in docs:
        data = d.to_dict() or {}
        items.append(
            {
                "id": d.id,
                "run_id": data.get("run_id"),
                "status": data.get("status"),
                "actor": data.get("actor"),
                "trigger": data.get("trigger"),
            }
        )
    return {"leases": items}
