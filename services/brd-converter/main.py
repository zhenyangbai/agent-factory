"""BRD -> Secure Source Manager Issues Converter (Cloud Run)."""

from __future__ import annotations

import os
import re
from typing import Any

import google.auth
import google.auth.transport.requests
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Agent Factory BRD Converter", version="0.1.0")

SSM_PROJECT = os.getenv("SSM_PROJECT", "zy-af-source-ci")
SSM_REGION = os.getenv("SSM_REGION", "us-central1")
SSM_REPO = os.getenv("SSM_REPO", "app")
SSM_API_HOST = os.getenv(
    "SSM_API_HOST",
    "agent-factory-ssm-318718856826-api.us-central1.sourcemanager.dev",
)
REQ_HEADER_RE = re.compile(r"^##\s+(REQ-\d{3,})\s*[:\-]\s*(.+)$", re.MULTILINE)


class ConvertRequest(BaseModel):
    doc_id: str = Field(..., min_length=1)
    approval_state: str = Field(..., description="Native Google Docs Approvals API status")
    approver_email: str = Field(..., min_length=3)
    markdown_body: str = Field(..., min_length=1)
    dry_run: bool = False


def parse_req_blocks(markdown_body: str) -> list[dict[str, str]]:
    """Extract deterministic REQ-NNN blocks from approved BRD markdown."""
    matches = list(REQ_HEADER_RE.finditer(markdown_body))
    blocks: list[dict[str, str]] = []
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown_body)
        blocks.append(
            {
                "req_id": m.group(1).strip(),
                "title": f"{m.group(1).strip()}: {m.group(2).strip()}",
                "body": markdown_body[start:end].strip(),
            }
        )
    return blocks


def _adc_headers() -> dict[str, str]:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return {"Authorization": f"Bearer {creds.token}"}


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "brd-converter",
        "ssm_repo": f"{SSM_PROJECT}/{SSM_REGION}/{SSM_REPO}",
    }


@app.post("/convert")
async def convert_brd(req: ConvertRequest) -> dict[str, Any]:
    # Enforce native Google Docs Approvals gate (Human Gate 1)
    if req.approval_state.upper() != "APPROVED":
        raise HTTPException(
            status_code=403,
            detail="BRD must have native Google Docs approval_state == APPROVED",
        )

    blocks = parse_req_blocks(req.markdown_body)
    if not blocks:
        raise HTTPException(status_code=400, detail="No REQ-NNN blocks found in BRD")

    if req.dry_run:
        return {
            "doc_id": req.doc_id,
            "approved_by": req.approver_email,
            "dry_run": True,
            "requirements": [b["req_id"] for b in blocks],
        }

    base_url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{SSM_REPO}/issues"
    )
    headers = _adc_headers()
    results: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=20.0) as client:
        # Idempotency: inspect existing issues so re-approvals never create duplicate REQ issues
        existing_resp = await client.get(base_url, headers=headers)
        existing_by_req: dict[str, str] = {}
        if existing_resp.status_code == 200:
            for item in existing_resp.json().get("issues", []):
                title = item.get("title", "")
                m = re.match(r"^(REQ-\d{3,})\b", title)
                if m:
                    existing_by_req[m.group(1)] = item.get("name", "")

        for block in blocks:
            req_id = block["req_id"]
            if req_id in existing_by_req:
                results.append(
                    {"req_id": req_id, "action": "skipped_existing", "issue": existing_by_req[req_id]}
                )
                continue

            payload = {
                "title": block["title"],
                "body": (
                    f"Source BRD: `{req.doc_id}` (Approved by `{req.approver_email}`)\n\n"
                    f"{block['body']}\n\n"
                    "_Created by Agent Factory BRD Converter. Apply `agent-ready` label to authorize build._"
                ),
            }
            resp = await client.post(base_url, headers=headers, json=payload)
            if resp.status_code >= 300:
                results.append(
                    {"req_id": req_id, "action": "error", "status_code": resp.status_code, "detail": resp.text[:300]}
                )
            else:
                results.append({"req_id": req_id, "action": "created", "issue": resp.json().get("name", "")})

    return {"doc_id": req.doc_id, "approved_by": req.approver_email, "results": results}
