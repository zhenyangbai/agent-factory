"""BRD -> Secure Source Manager Issues Converter (Cloud Run).

Supports versioned BRD re-approvals with state-aware upsert semantics:
- Unchanged REQ-NNN (matching SHA-256 content hash) -> skipped_unchanged
- Modified REQ-NNN while existing issue is OPEN -> patches issue body + posts diff comment
- Modified REQ-NNN after prior issue is CLOSED -> creates a new Change Request issue (never mutates closed history)
- [DESCOPED] / [DEPRECATED] REQ-NNN -> closes OPEN issues or creates a removal request for CLOSED issues
- Produces a deterministic docs/brd/<doc_id>.md snapshot payload for Git spec versioning
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
from typing import Any

import google.auth
import google.auth.transport.requests
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Agent Factory BRD Converter", version="0.2.0")

SSM_PROJECT = os.getenv("SSM_PROJECT", "zy-af-source-ci")
SSM_REGION = os.getenv("SSM_REGION", "us-central1")
SSM_REPO = os.getenv("SSM_REPO", "app")
SSM_API_HOST = os.getenv("SSM_API_HOST", "securesourcemanager.googleapis.com")

REQ_HEADER_RE = re.compile(r"^##\s+(REQ-\d{3,})\s*[:\-]\s*(.+)$", re.MULTILINE)
DESCOPED_RE = re.compile(r"\[(DESCOPED|DEPRECATED)\]", re.IGNORECASE)
TITLE_REQ_RE = re.compile(r"^(?:\[([a-z][a-z0-9-]{1,30})\]\s+)?(REQ-\d{3,})\b")
BRD_META_RE = re.compile(r"<!--\s*brd-meta:([^>]+?)\s*-->")
APP_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
RESERVED_APP_NAMES = frozenset(
    {"api", "static", "health", "healthz", "readyz", "docs", "redoc", "openapi", "metrics", "admin"}
)
DEFAULT_APP_NAME = "task-board"
STAGING_BASE_URL = os.getenv("APP_STAGING_BASE_URL", "https://zy-af-app-staging.cloud.run").rstrip("/")
PROD_BASE_URL = os.getenv("APP_PROD_BASE_URL", "https://zy-af-app-prod.cloud.run").rstrip("/")
SPEC_START_MARKER = "<!-- brd-spec:start -->"
SPEC_END_MARKER = "<!-- brd-spec:end -->"


def normalize_app_name(app_name: str | None) -> str | None:
    """Validate and normalize an optional app slug (kebab-case) for subpath routing."""
    if app_name is None:
        return None
    slug = app_name.strip().lower()
    if not slug:
        return None
    if not APP_NAME_RE.match(slug) or "--" in slug or slug.endswith("-"):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid app_name '{app_name}': must be 2-31 lowercase letters, digits, or hyphens, "
                "starting with a letter and not ending with a hyphen (e.g., 'expense-tracker')."
            ),
        )
    if slug in RESERVED_APP_NAMES:
        raise HTTPException(
            status_code=400,
            detail=f"app_name '{slug}' is reserved; choose a different app slug.",
        )
    return slug


class ConvertRequest(BaseModel):
    doc_id: str = Field(..., min_length=1)
    doc_revision_id: str = Field(
        default="v1",
        min_length=1,
        description="Google Docs revision ID or semantic version tag for this approved BRD",
    )
    approval_state: str = Field(..., description="Native Google Docs Approvals API status")
    approver_email: str = Field(..., min_length=3)
    markdown_body: str = Field(..., min_length=1)
    app_name: str | None = Field(
        default=None,
        description="Target app slug served at https://zy-af-app-staging.cloud.run/<app_name>",
    )
    app_mode: str = Field(
        default="update",
        pattern="^(create|update)$",
        description="Whether this BRD creates a new app or updates an existing app",
    )
    dry_run: bool = False


def compute_req_hash(summary: str, body: str, descoped: bool) -> str:
    """Deterministic SHA-256 fingerprint of a requirement's normalized content."""
    normalized = "\n".join(line.rstrip() for line in body.strip().splitlines())
    canonical = f"summary={summary.strip()}\ndescaped={str(descoped).lower()}\nbody={normalized}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_req_blocks(markdown_body: str) -> list[dict[str, Any]]:
    """Extract deterministic REQ-NNN blocks with content hashes and descope flags."""
    matches = list(REQ_HEADER_RE.finditer(markdown_body))
    blocks: list[dict[str, Any]] = []
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown_body)
        req_id = m.group(1).strip()
        raw_summary = m.group(2).strip()
        body = markdown_body[start:end].strip()
        descoped = bool(DESCOPED_RE.search(raw_summary))
        clean_summary = DESCOPED_RE.sub("", raw_summary).strip(" -:")
        req_hash = compute_req_hash(clean_summary, body, descoped)
        blocks.append(
            {
                "req_id": req_id,
                "summary": clean_summary or raw_summary,
                "title": f"{req_id}: {raw_summary}",
                "body": body,
                "descoped": descoped,
                "hash": req_hash,
            }
        )
    return blocks


def format_brd_meta(
    *,
    doc_id: str,
    doc_revision_id: str,
    req_id: str,
    req_hash: str,
    descoped: bool,
    app_name: str | None = None,
    app_mode: str = "update",
) -> str:
    app_part = f";app={app_name};mode={app_mode}" if app_name else ""
    return (
        f"<!-- brd-meta:doc_id={doc_id};rev={doc_revision_id};req_id={req_id};"
        f"hash={req_hash};descoped={str(descoped).lower()}{app_part} -->"
    )


def parse_brd_meta(issue_body: str) -> dict[str, str]:
    match = BRD_META_RE.search(issue_body or "")
    if not match:
        return {}
    meta: dict[str, str] = {}
    for pair in match.group(1).split(";"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta


def extract_spec_body(issue_body: str) -> str:
    """Recover the embedded requirement body from an existing SSM issue for diffing."""
    if not issue_body:
        return ""
    if SPEC_START_MARKER in issue_body and SPEC_END_MARKER in issue_body:
        between = issue_body.split(SPEC_START_MARKER, 1)[1].split(SPEC_END_MARKER, 1)[0]
        return between.strip()
    return issue_body.strip()


def build_unified_diff(old_body: str, new_body: str, req_id: str, old_rev: str, new_rev: str) -> str:
    diff_lines = list(
        difflib.unified_diff(
            old_body.splitlines(),
            new_body.splitlines(),
            fromfile=f"{req_id} ({old_rev})",
            tofile=f"{req_id} ({new_rev})",
            lineterm="",
        )
    )
    if not diff_lines:
        return "(title/metadata changed; requirement body unchanged)"
    return "\n".join(diff_lines)


def _format_issue_title(raw_title: str, app_name: str | None) -> str:
    if app_name:
        return f"[{app_name}] {raw_title}"
    return raw_title


def render_issue_body(
    *,
    req: ConvertRequest,
    block: dict[str, Any],
    app_name: str | None = None,
    banner: str | None = None,
    supersedes_issue: str | None = None,
    diff_text: str | None = None,
) -> str:
    parts: list[str] = []
    if banner:
        parts.append(banner)
    parts.append(
        f"Source BRD: `{req.doc_id}` · Revision: `{req.doc_revision_id}` "
        f"(Approved by `{req.approver_email}`)"
    )
    if app_name:
        app_pkg = app_name.replace("-", "_")
        action_label = "Create New App" if req.app_mode == "create" else "Update Existing App"
        parts.append(
            f"**Target App:** `{app_name}` ({action_label})  \n"
            f"- **Staging URL:** `{STAGING_BASE_URL}/{app_name}`  \n"
            f"- **Prod URL:** `{PROD_BASE_URL}/{app_name}`  \n"
            f"- **Package Path:** `src/apps/{app_pkg}/` · **Tests:** `tests/test_{app_pkg}.py`"
        )
    if supersedes_issue:
        parts.append(f"Supersedes / updates closed issue: `{supersedes_issue}`")
    parts.append(f"{SPEC_START_MARKER}\n{block['body']}\n{SPEC_END_MARKER}")
    if diff_text:
        parts.append(f"### Spec Diff\n```diff\n{diff_text}\n```")
    parts.append(
        "_Managed by Agent Factory BRD Converter. Apply `agent-ready` label to authorize build._"
    )
    parts.append(
        format_brd_meta(
            doc_id=req.doc_id,
            doc_revision_id=req.doc_revision_id,
            req_id=block["req_id"],
            req_hash=block["hash"],
            descoped=block["descoped"],
            app_name=app_name,
            app_mode=req.app_mode,
        )
    )
    return "\n\n".join(parts)


def build_git_snapshot(
    req: ConvertRequest, blocks: list[dict[str, Any]], app_name: str | None = None
) -> dict[str, Any]:
    """Build a deterministic markdown snapshot for committing to docs/brd/[<app_name>/]<doc_id>.md."""
    safe_doc_id = re.sub(r"[^a-zA-Z0-9._-]+", "-", req.doc_id.strip()).strip("-") or "brd"
    req_ids = ", ".join(b["req_id"] for b in blocks)
    app_header = (
        f"app_name: {app_name}\n"
        f"app_mode: {req.app_mode}\n"
        f"staging_url: {STAGING_BASE_URL}/{app_name}\n"
        if app_name
        else ""
    )
    snapshot_md = (
        "---\n"
        f"doc_id: {req.doc_id}\n"
        f"doc_revision_id: {req.doc_revision_id}\n"
        f"approval_state: {req.approval_state.upper()}\n"
        f"approver_email: {req.approver_email}\n"
        f"{app_header}"
        f"requirements: [{req_ids}]\n"
        "---\n\n"
        f"{req.markdown_body.strip()}\n"
    )
    path = f"docs/brd/{app_name}/{safe_doc_id}.md" if app_name else f"docs/brd/{safe_doc_id}.md"
    return {
        "path": path,
        "doc_revision_id": req.doc_revision_id,
        "content_sha256": hashlib.sha256(snapshot_md.encode("utf-8")).hexdigest(),
        "markdown": snapshot_md,
    }


def _issue_sort_key(issue: dict[str, Any]) -> tuple[str, int, str]:
    name = str(issue.get("name", ""))
    tail = name.rsplit("/", 1)[-1]
    num = int(tail) if tail.isdigit() else 0
    return (str(issue.get("createTime", "")), num, name)


def _select_latest_issue(issues: list[dict[str, Any]]) -> dict[str, Any]:
    """Prefer the most recent OPEN issue for a REQ-NNN; otherwise the most recent CLOSED one."""
    open_issues = [i for i in issues if i.get("state", "OPEN").upper() != "CLOSED"]
    pool = open_issues if open_issues else issues
    return sorted(pool, key=_issue_sort_key)[-1]


def _index_existing_issues(
    issues: list[dict[str, Any]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Index issues by (app_name, req_id) so independent apps never collide on REQ-NNN."""
    indexed: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in issues:
        meta = parse_brd_meta(item.get("body", ""))
        req_id = meta.get("req_id")
        issue_app = (meta.get("app") or "").strip().lower()
        m = TITLE_REQ_RE.match(item.get("title", ""))
        if m:
            if not issue_app and m.group(1):
                issue_app = m.group(1).strip().lower()
            if not req_id:
                req_id = m.group(2)
        if req_id:
            indexed.setdefault((issue_app or DEFAULT_APP_NAME, req_id), []).append(item)
    return indexed


async def _list_all_issues(
    client: httpx.AsyncClient, base_url: str, headers: dict[str, str]
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    page_token: str | None = None
    for _ in range(25):
        params: dict[str, Any] = {"pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        resp = await client.get(base_url, headers=headers, params=params)
        if resp.status_code != 200:
            break
        data = resp.json()
        issues.extend(data.get("issues", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return issues


def _adc_headers() -> dict[str, str]:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return {"Authorization": f"Bearer {creds.token}"}


@app.get("/health")
@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "brd-converter",
        "version": app.version,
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

    app_name = normalize_app_name(req.app_name)
    effective_app = app_name or DEFAULT_APP_NAME

    blocks = parse_req_blocks(req.markdown_body)
    if not blocks:
        raise HTTPException(status_code=400, detail="No REQ-NNN blocks found in BRD")

    snapshot = build_git_snapshot(req, blocks, app_name=app_name)

    if req.dry_run:
        resp_body: dict[str, Any] = {
            "doc_id": req.doc_id,
            "doc_revision_id": req.doc_revision_id,
            "approved_by": req.approver_email,
            "dry_run": True,
            "requirements": [
                {"req_id": b["req_id"], "hash": b["hash"], "descoped": b["descoped"]}
                for b in blocks
            ],
            "git_snapshot": {
                "path": snapshot["path"],
                "doc_revision_id": snapshot["doc_revision_id"],
                "content_sha256": snapshot["content_sha256"],
            },
        }
        if app_name:
            resp_body["app_name"] = app_name
            resp_body["app_mode"] = req.app_mode
            resp_body["staging_url"] = f"{STAGING_BASE_URL}/{app_name}"
        return resp_body

    api_root = f"https://{SSM_API_HOST}/v1"
    issues_url = (
        f"{api_root}/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{SSM_REPO}/issues"
    )
    headers = _adc_headers()
    results: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=20.0) as client:
        existing_issues = await _list_all_issues(client, issues_url, headers)
        existing_by_req = _index_existing_issues(existing_issues)

        for block in blocks:
            req_id = block["req_id"]
            existing_list = existing_by_req.get((effective_app, req_id), [])

            # Case A: Brand new requirement
            if not existing_list:
                if block["descoped"]:
                    results.append(
                        {"req_id": req_id, "action": "skipped_descoped_new", "hash": block["hash"]}
                    )
                    continue

                payload = {
                    "title": _format_issue_title(block["title"], app_name),
                    "body": render_issue_body(req=req, block=block, app_name=app_name),
                }
                resp = await client.post(issues_url, headers=headers, json=payload)
                if resp.status_code >= 300:
                    results.append(
                        {
                            "req_id": req_id,
                            "action": "error",
                            "status_code": resp.status_code,
                            "detail": resp.text[:300],
                        }
                    )
                else:
                    results.append(
                        {
                            "req_id": req_id,
                            "action": "created",
                            "issue": resp.json().get("name", ""),
                            "hash": block["hash"],
                        }
                    )
                continue

            # Existing issue(s) found for this REQ-NNN
            latest = _select_latest_issue(existing_list)
            issue_name = latest.get("name", "")
            issue_state = str(latest.get("state", "OPEN")).upper()
            prev_meta = parse_brd_meta(latest.get("body", ""))
            prev_hash = prev_meta.get("hash")
            prev_rev = prev_meta.get("rev", "prior")

            # Case B: Unchanged content hash (idempotent no-op)
            if prev_hash and prev_hash == block["hash"]:
                results.append(
                    {
                        "req_id": req_id,
                        "action": "skipped_unchanged",
                        "issue": issue_name,
                        "hash": block["hash"],
                    }
                )
                continue

            # Case C: Existing OPEN issue was descoped -> stamp descoped metadata, comment, and close
            if issue_state != "CLOSED" and block["descoped"]:
                descope_banner = (
                    f"> **DESCOPED (BRD rev `{req.doc_revision_id}`):** "
                    f"Closed before merge by `{req.approver_email}`."
                )
                patch_payload: dict[str, Any] = {
                    "title": _format_issue_title(block["title"], app_name),
                    "body": render_issue_body(
                        req=req, block=block, app_name=app_name, banner=descope_banner
                    ),
                }
                if latest.get("etag"):
                    patch_payload["etag"] = latest["etag"]
                await client.patch(
                    f"{api_root}/{issue_name}",
                    headers=headers,
                    params={"updateMask": "title,body"},
                    json=patch_payload,
                )
                comment_body = (
                    f"Requirement `{req_id}` marked `[DESCOPED]` in BRD `{req.doc_id}` "
                    f"revision `{req.doc_revision_id}` (approved by `{req.approver_email}`). "
                    "Closing open issue; any in-flight `agent/*` PR should be closed."
                )
                await client.post(
                    f"{api_root}/{issue_name}/issueComments",
                    headers=headers,
                    json={"body": comment_body},
                )
                close_resp = await client.post(f"{api_root}/{issue_name}:close", headers=headers)
                if close_resp.status_code >= 300:
                    results.append(
                        {
                            "req_id": req_id,
                            "action": "error",
                            "issue": issue_name,
                            "status_code": close_resp.status_code,
                            "detail": close_resp.text[:300],
                        }
                    )
                else:
                    results.append(
                        {
                            "req_id": req_id,
                            "action": "closed_descoped",
                            "issue": issue_name,
                            "hash": block["hash"],
                        }
                    )
                continue

            prev_spec_body = extract_spec_body(latest.get("body", ""))
            diff_text = build_unified_diff(
                prev_spec_body, block["body"], req_id, prev_rev, req.doc_revision_id
            )

            # Case D: Existing OPEN issue modified -> PATCH body + post diff comment
            if issue_state != "CLOSED":
                banner = (
                    f"> **SCOPE CHANGED (`{prev_rev}` → `{req.doc_revision_id}`):** "
                    "Human review required before applying or re-applying `agent-ready` (Gate 2)."
                )
                patch_payload: dict[str, Any] = {
                    "title": _format_issue_title(block["title"], app_name),
                    "body": render_issue_body(
                        req=req, block=block, app_name=app_name, banner=banner
                    ),
                }
                if latest.get("etag"):
                    patch_payload["etag"] = latest["etag"]

                patch_resp = await client.patch(
                    f"{api_root}/{issue_name}",
                    headers=headers,
                    params={"updateMask": "title,body"},
                    json=patch_payload,
                )
                if patch_resp.status_code >= 300:
                    results.append(
                        {
                            "req_id": req_id,
                            "action": "error",
                            "issue": issue_name,
                            "status_code": patch_resp.status_code,
                            "detail": patch_resp.text[:300],
                        }
                    )
                    continue

                comment_body = (
                    f"### BRD Scope Change (`{prev_rev}` → `{req.doc_revision_id}`)\n"
                    f"Approved by `{req.approver_email}` in `{req.doc_id}`.\n\n"
                    f"```diff\n{diff_text}\n```\n\n"
                    "_Pause in-flight agent runs and re-confirm `agent-ready` before re-dispatching._"
                )
                await client.post(
                    f"{api_root}/{issue_name}/issueComments",
                    headers=headers,
                    json={"body": comment_body},
                )
                results.append(
                    {
                        "req_id": req_id,
                        "action": "updated_open_scope_changed",
                        "issue": issue_name,
                        "previous_rev": prev_rev,
                        "hash": block["hash"],
                    }
                )
                continue

            # Case E: Existing issue is CLOSED -> never mutate/reopen; open a Change/Removal Request
            if block["descoped"]:
                cr_title = _format_issue_title(
                    f"{req_id} [REMOVE rev {req.doc_revision_id}]: {block['summary']}", app_name
                )
                action_name = "created_removal_request"
                banner = (
                    f"> **REMOVAL REQUEST (BRD rev `{req.doc_revision_id}`):** "
                    f"Previously shipped `{req_id}` (`{issue_name}`) was descoped. "
                    "Remove/revert via normal PR + CI + Gate 3."
                )
            else:
                cr_title = _format_issue_title(
                    f"{req_id} (rev {req.doc_revision_id}): {block['summary']}", app_name
                )
                action_name = "created_change_request"
                banner = (
                    f"> **CHANGE REQUEST (`{prev_rev}` → `{req.doc_revision_id}`):** "
                    f"Appends a new tracked issue without mutating closed `{issue_name}`."
                )

            cr_payload = {
                "title": cr_title,
                "body": render_issue_body(
                    req=req,
                    block=block,
                    app_name=app_name,
                    banner=banner,
                    supersedes_issue=issue_name,
                    diff_text=diff_text,
                ),
            }
            cr_resp = await client.post(issues_url, headers=headers, json=cr_payload)
            if cr_resp.status_code >= 300:
                results.append(
                    {
                        "req_id": req_id,
                        "action": "error",
                        "status_code": cr_resp.status_code,
                        "detail": cr_resp.text[:300],
                    }
                )
            else:
                results.append(
                    {
                        "req_id": req_id,
                        "action": action_name,
                        "issue": cr_resp.json().get("name", ""),
                        "supersedes": issue_name,
                        "hash": block["hash"],
                    }
                )

    response_data: dict[str, Any] = {
        "doc_id": req.doc_id,
        "doc_revision_id": req.doc_revision_id,
        "approved_by": req.approver_email,
        "results": results,
        "git_snapshot": snapshot,
    }
    if app_name:
        response_data["app_name"] = app_name
        response_data["app_mode"] = req.app_mode
        response_data["staging_url"] = f"{STAGING_BASE_URL}/{app_name}"
    return response_data


class ConvertGDocRequest(BaseModel):
    doc_id: str = Field(..., min_length=5, description="Google Docs file ID (from docs.google.com/document/d/<ID>)")
    app_name: str | None = Field(
        default=None,
        description="Target app slug served at https://zy-af-app-staging.cloud.run/<app_name>",
    )
    app_mode: str = Field(default="update", pattern="^(create|update)$")
    dry_run: bool = False


@app.post("/convert-gdoc")
async def convert_google_doc(req: ConvertGDocRequest) -> dict[str, Any]:
    """Verify native Google Docs Approvals via Drive v3 API, export Markdown, and upsert SSM issues.

    Enforces Human Gate 1 directly against Google Workspace (never trusts free-text markers).
    Share the Google Doc read-only with `brd-converter@zy-af-factory-prod.iam.gserviceaccount.com`.
    """
    creds, _ = google.auth.default(
        scopes=[
            "https://www.googleapis.com/auth/cloud-platform",
            "https://www.googleapis.com/auth/drive.readonly",
        ]
    )
    creds.refresh(google.auth.transport.requests.Request())
    drive_headers = {"Authorization": f"Bearer {creds.token}"}

    async with httpx.AsyncClient(timeout=20.0) as client:
        # 1. Verify native Google Docs Approvals via Drive v3 API
        approvals_url = f"https://www.googleapis.com/drive/v3/files/{req.doc_id}/approvals"
        app_resp = await client.get(approvals_url, headers=drive_headers)
        if app_resp.status_code >= 300:
            raise HTTPException(
                status_code=502,
                detail=f"Failed to query Google Drive Approvals API (HTTP {app_resp.status_code}): {app_resp.text[:250]}",
            )
        approvals = app_resp.json().get("items", [])
        approved_items = [a for a in approvals if str(a.get("status", "")).upper() == "APPROVED"]
        if not approved_items:
            raise HTTPException(
                status_code=412,
                detail="Human Gate 1 blocked: Google Doc has no native APPROVED status in Drive Approvals API.",
            )
        latest_approval = approved_items[-1]
        approver_email = (
            (latest_approval.get("reviewerResponses") or [{}])[0]
            .get("reviewer", {})
            .get("emailAddress")
            or (latest_approval.get("initiator") or {}).get("emailAddress")
            or "verified-gdoc-approver"
        )

        # 2. Fetch revision ID + export doc as Markdown
        meta_resp = await client.get(
            f"https://www.googleapis.com/drive/v3/files/{req.doc_id}",
            headers=drive_headers,
            params={"fields": "id,name,headRevisionId,version"},
        )
        rev_id = "v1"
        if meta_resp.status_code < 300:
            meta = meta_resp.json()
            rev_id = str(meta.get("headRevisionId") or meta.get("version") or "v1")

        exp_resp = await client.get(
            f"https://www.googleapis.com/drive/v3/files/{req.doc_id}/export",
            headers=drive_headers,
            params={"mimeType": "text/markdown"},
        )
        if exp_resp.status_code >= 300:
            raise HTTPException(
                status_code=502,
                detail=f"Failed to export Google Doc as Markdown (HTTP {exp_resp.status_code}): {exp_resp.text[:250]}",
            )
        markdown_body = exp_resp.text

    return await convert_brd(
        ConvertRequest(
            doc_id=req.doc_id,
            doc_revision_id=rev_id,
            approval_state="APPROVED",
            approver_email=approver_email,
            markdown_body=markdown_body,
            app_name=req.app_name,
            app_mode=req.app_mode,
            dry_run=req.dry_run,
        )
    )
