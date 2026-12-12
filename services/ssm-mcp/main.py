"""Secure Source Manager Streamable-HTTP MCP Server (Cloud Run)."""

from __future__ import annotations

import os
import re
from typing import Any

import google.auth
import google.auth.transport.requests
import httpx
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Agent Factory SSM MCP Server", version="0.1.0")

SSM_PROJECT = os.getenv("SSM_PROJECT", "zy-af-source-ci")
SSM_REGION = os.getenv("SSM_REGION", "us-central1")
SSM_API_HOST = os.getenv(
    "SSM_API_HOST",
    "agent-factory-ssm-318718856826-api.us-central1.sourcemanager.dev",
)
ALLOWED_REPOS = {
    r.strip() for r in os.getenv("ALLOWED_REPOS", "app,agent-factory,sandbox").split(",") if r.strip()
}
AGENT_BRANCH_RE = re.compile(r"^agent/[a-z0-9][a-z0-9._-]{1,62}$")

TOOLS = [
    {
        "name": "list_issues",
        "description": "Read-only list of issues in an allowed Secure Source Manager repository.",
        "inputSchema": {
            "type": "object",
            "properties": {"repository": {"type": "string", "enum": sorted(ALLOWED_REPOS)}},
            "required": ["repository"],
        },
    },
    {
        "name": "list_pull_requests",
        "description": "Read-only list of pull requests in an allowed Secure Source Manager repository.",
        "inputSchema": {
            "type": "object",
            "properties": {"repository": {"type": "string", "enum": sorted(ALLOWED_REPOS)}},
            "required": ["repository"],
        },
    },
    {
        "name": "validate_agent_branch",
        "description": "Check whether a branch name satisfies the Agent Factory agent/* guardrail.",
        "inputSchema": {
            "type": "object",
            "properties": {"branch_name": {"type": "string"}},
            "required": ["branch_name"],
        },
    },
]


class JsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Any = None
    method: str
    params: dict[str, Any] = {}


def _adc_headers() -> dict[str, str]:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return {"Authorization": f"Bearer {creds.token}"}


async def _ssm_get(repo: str, resource: str) -> dict[str, Any]:
    if repo not in ALLOWED_REPOS:
        return {"error": f"Repository '{repo}' is not in ALLOWED_REPOS"}
    url = (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repo}/{resource}"
    )
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, headers=_adc_headers())
        if resp.status_code >= 300:
            return {"status_code": resp.status_code, "error": resp.text[:400]}
        return resp.json()


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "ssm-mcp",
        "ssm_project": SSM_PROJECT,
        "allowed_repos": sorted(ALLOWED_REPOS),
    }


@app.post("/mcp")
async def mcp_endpoint(req: JsonRpcRequest) -> dict[str, Any]:
    if req.method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req.id,
            "result": {
                "protocolVersion": "2025-03-26",
                "serverInfo": {"name": "agent-factory-ssm-mcp", "version": "0.1.0"},
                "capabilities": {"tools": {}},
            },
        }
    if req.method == "tools/list":
        return {"jsonrpc": "2.0", "id": req.id, "result": {"tools": TOOLS}}

    if req.method == "tools/call":
        name = req.params.get("name")
        args = req.params.get("arguments") or {}
        if name == "validate_agent_branch":
            branch = str(args.get("branch_name", ""))
            valid = branch not in {"main", "master"} and bool(AGENT_BRANCH_RE.match(branch))
            return {
                "jsonrpc": "2.0",
                "id": req.id,
                "result": {"content": [{"type": "text", "text": f"valid={valid} branch={branch}"}]},
            }
        if name == "list_issues":
            data = await _ssm_get(str(args.get("repository", "")), "issues")
            return {"jsonrpc": "2.0", "id": req.id, "result": {"content": [{"type": "text", "text": str(data)}]}}
        if name == "list_pull_requests":
            data = await _ssm_get(str(args.get("repository", "")), "pullRequests")
            return {"jsonrpc": "2.0", "id": req.id, "result": {"content": [{"type": "text", "text": str(data)}]}}

        return {"jsonrpc": "2.0", "id": req.id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}

    return {"jsonrpc": "2.0", "id": req.id, "error": {"code": -32601, "message": f"Unsupported method: {req.method}"}}
