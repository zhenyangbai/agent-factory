"""Secure Source Manager tools & deterministic guardrails for the ADK Agent Factory."""

from __future__ import annotations

import base64
import io
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

BRANCH_PATTERN = re.compile(r"^agent/[a-z0-9][a-z0-9._-]{1,62}$")
ISSUE_LINK_PATTERN = re.compile(r"\bFixes:\s*#(\d+)\b", re.IGNORECASE)

SSM_PROJECT = os.getenv("SSM_PROJECT", "zy-af-source-ci")
SSM_REGION = os.getenv("SSM_REGION", "us-central1")
SSM_API_HOST = os.getenv("SSM_API_HOST", "securesourcemanager.googleapis.com")
SSM_GIT_HOST = os.getenv(
    "SSM_GIT_HOST",
    "agent-factory-ssm-318718856826-git.us-central1.sourcemanager.dev",
)
SSM_WEB_HOST = os.getenv(
    "SSM_WEB_HOST",
    "agent-factory-ssm-318718856826.us-central1.sourcemanager.dev",
)
ALLOWED_REPOS = {"app", "agent-factory", "sandbox"}
FORBIDDEN_FILE_SUFFIXES = (".key", ".pem", ".p12")


@dataclass(frozen=True)
class LeaseDecision:
    allowed: bool
    reason: str


def validate_agent_branch(branch_name: str) -> bool:
    """Agents may only push to scoped `agent/*` branches, never `main`."""
    if branch_name in {"main", "master"}:
        return False
    return bool(BRANCH_PATTERN.match(branch_name))


def validate_repo_relative_path(file_path: str) -> bool:
    """Ensure a repository file path is clean, relative, and never touches secrets or `.git`."""
    if not file_path or file_path.startswith("/") or "\\" in file_path:
        return False
    p = PurePosixPath(file_path)
    parts = p.parts
    if not parts or any(part in {"", ".", "..", ".git"} for part in parts):
        return False
    name = p.name.lower()
    if name == ".env" or name.startswith(".env.") or name == "credentials.json":
        return False
    if name.endswith(FORBIDDEN_FILE_SUFFIXES):
        return False
    return True


def extract_linked_issues(pr_body: str) -> list[int]:
    """Return unique issue numbers referenced via `Fixes: #N`."""
    seen: set[int] = set()
    ordered: list[int] = []
    for match in ISSUE_LINK_PATTERN.finditer(pr_body or ""):
        issue_num = int(match.group(1))
        if issue_num not in seen:
            seen.add(issue_num)
            ordered.append(issue_num)
    return ordered


def authorize_dispatch(
    actor: str,
    labels: set[str],
    allowed_maintainers: set[str],
    active_lease_owner: str | None = None,
) -> LeaseDecision:
    """Enforce maintainer allowlist and atomic lease before launching a factory run."""
    if actor not in allowed_maintainers:
        return LeaseDecision(False, f"actor '{actor}' is not in maintainer allowlist")
    if active_lease_owner is not None:
        return LeaseDecision(False, f"issue already leased by '{active_lease_owner}'")
    if "agent-ready" not in labels:
        return LeaseDecision(False, "issue missing required 'agent-ready' label")
    if "agent-in-progress" in labels or "agent-blocked" in labels:
        return LeaseDecision(False, "issue already in progress or blocked")
    return LeaseDecision(True, "lease granted")


SSM_GIT_SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
]


def _adc_token() -> str:
    import google.auth
    import google.auth.transport.requests

    creds, _ = google.auth.default(scopes=SSM_GIT_SCOPES)
    creds.refresh(google.auth.transport.requests.Request())
    return str(creds.token)


def _adc_git_token() -> str:
    """Return an OAuth2 token with both cloud-platform and userinfo.email scopes for SSM Git HTTPS."""
    import google.auth
    import google.auth.transport.requests
    import requests

    req = google.auth.transport.requests.Request()
    creds, _ = google.auth.default(scopes=SSM_GIT_SCOPES)
    creds.refresh(req)
    token = str(creds.token)

    # Check if the metadata/ADC token already carries userinfo.email; if not (common on
    # Vertex AI Agent Engine / GCE metadata servers), self-mint a scoped token via IAM Credentials.
    try:
        info = requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"access_token": token},
            timeout=5,
        ).json()
        if "userinfo.email" in info.get("scope", "") or info.get("email"):
            return token
    except Exception:
        pass

    sa_email = getattr(creds, "service_account_email", None)
    if not sa_email or sa_email == "default":
        try:
            r = requests.get(
                "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email",
                headers={"Metadata-Flavor": "Google"},
                timeout=3,
            )
            if r.status_code == 200 and "@" in r.text:
                sa_email = r.text.strip()
        except Exception:
            sa_email = None

    if sa_email and "@" in sa_email:
        from google.auth import impersonated_credentials

        scoped = impersonated_credentials.Credentials(
            source_credentials=creds,
            target_principal=sa_email,
            target_scopes=SSM_GIT_SCOPES,
            lifetime=300,
        )
        scoped.refresh(req)
        return str(scoped.token)
    return token


def _adc_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_adc_token()}"}


def _repo_base_url(repository: str) -> str:
    return (
        f"https://{SSM_API_HOST}/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}"
        f"/repositories/{repository}"
    )


def list_ssm_issues(repository: str = "app") -> dict[str, Any]:
    """Read-only list of open and closed issues in an allowed SSM repository.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    import requests

    resp = requests.get(f"{_repo_base_url(repository)}/issues", headers=_adc_headers(), timeout=15)
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:400]}
    return resp.json()


def get_ssm_issue(issue_number: int, repository: str = "app") -> dict[str, Any]:
    """Fetch full details for a single Secure Source Manager issue by number.

    Args:
        issue_number: Numeric SSM issue ID (e.g. 1).
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    import requests

    resp = requests.get(
        f"{_repo_base_url(repository)}/issues/{issue_number}",
        headers=_adc_headers(),
        timeout=15,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:400]}
    return resp.json()


def list_ssm_pull_requests(repository: str = "app") -> dict[str, Any]:
    """Read-only list of pull requests in an allowed SSM repository.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    import requests

    resp = requests.get(
        f"{_repo_base_url(repository)}/pullRequests",
        headers=_adc_headers(),
        timeout=15,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:400]}
    return resp.json()


def list_ssm_files(repository: str = "app", ref: str = "main") -> dict[str, Any]:
    """List files in an allowed Secure Source Manager repository at the given ref.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        ref: Git ref or branch name (defaults to 'main').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    import requests

    params: dict[str, str] = {"recursive": "true"}
    if ref and ref != "main":
        params["ref"] = ref
    resp = requests.get(
        f"{_repo_base_url(repository)}:fetchTree",
        headers=_adc_headers(),
        params=params,
        timeout=15,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:400]}
    entries = resp.json().get("treeEntries", [])
    files = [e["path"] for e in entries if e.get("type") == "BLOB"]
    return {"repository": repository, "ref": ref, "files": files}


def read_ssm_file(file_path: str, repository: str = "app", ref: str = "main") -> dict[str, Any]:
    """Read a UTF-8 text file from an allowed Secure Source Manager repository.

    Args:
        file_path: Clean repository-relative path (e.g. 'src/main.py').
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        ref: Git ref or branch name (defaults to 'main').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    if not validate_repo_relative_path(file_path):
        return {"error": f"File path '{file_path}' is invalid or forbidden."}
    import requests

    headers = _adc_headers()
    params: dict[str, str] = {"recursive": "true"}
    if ref and ref != "main":
        params["ref"] = ref
    tree_resp = requests.get(
        f"{_repo_base_url(repository)}:fetchTree",
        headers=headers,
        params=params,
        timeout=15,
    )
    if tree_resp.status_code >= 300:
        return {"status_code": tree_resp.status_code, "error": tree_resp.text[:400]}
    sha = None
    for entry in tree_resp.json().get("treeEntries", []):
        if entry.get("type") == "BLOB" and entry.get("path") == file_path:
            sha = entry.get("sha")
            break
    if not sha:
        return {"error": f"File '{file_path}' not found in {repository}@{ref}."}

    blob_resp = requests.get(
        f"{_repo_base_url(repository)}:fetchBlob",
        headers=headers,
        params={"sha": sha},
        timeout=15,
    )
    if blob_resp.status_code >= 300:
        return {"status_code": blob_resp.status_code, "error": blob_resp.text[:400]}
    content = base64.b64decode(blob_resp.json().get("content", "")).decode("utf-8", errors="replace")
    return {"repository": repository, "ref": ref, "path": file_path, "sha": sha, "content": content}


def push_agent_branch_commit(
    repository: str,
    branch_name: str,
    files: dict[str, str],
    commit_message: str,
) -> dict[str, Any]:
    """Create a scoped `agent/*` branch from `main`, commit file updates, and push to SSM.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        branch_name: Scoped agent branch name matching `agent/<issue>-<slug>` (never `main`).
        files: Mapping of repo-relative file paths to full UTF-8 file contents.
        commit_message: Clear Conventional Commit message.
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    if not validate_agent_branch(branch_name):
        return {"error": f"Branch '{branch_name}' violates the agent/* guardrail."}
    if not files:
        return {"error": "files mapping must include at least one file to update."}
    for rel_path in files:
        if not validate_repo_relative_path(rel_path):
            return {"error": f"File path '{rel_path}' is invalid or forbidden."}
    if not commit_message or not commit_message.strip():
        return {"error": "commit_message must be non-empty."}

    from dulwich import porcelain

    token = _adc_git_token()
    git_url = f"https://{SSM_GIT_HOST}/{SSM_PROJECT}/{repository}.git"
    with tempfile.TemporaryDirectory() as tmp:
        repo = porcelain.clone(
            git_url,
            tmp,
            depth=1,
            username="oauth2",
            password=token,
            outstream=io.BytesIO(),
            errstream=io.BytesIO(),
        )
        try:
            porcelain.branch_create(repo, branch_name.encode("utf-8"), force=True)
            porcelain.checkout(repo, branch_name.encode("utf-8"))
            written_paths: list[str] = []
            for rel_path, content in files.items():
                dest = Path(tmp) / rel_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
                written_paths.append(str(dest))
            porcelain.add(repo, paths=written_paths)
            author = b"Neon Agent Coder <agent-coder@zy-af-factory-prod.iam.gserviceaccount.com>"
            commit_sha = porcelain.commit(
                repo,
                message=commit_message.strip().encode("utf-8"),
                author=author,
                committer=author,
            ).decode("utf-8")
            refspec = f"refs/heads/{branch_name}:refs/heads/{branch_name}".encode("utf-8")
            push_res = porcelain.push(
                repo,
                git_url,
                refspecs=[refspec],
                force=True,
                username="oauth2",
                password=token,
                outstream=io.BytesIO(),
                errstream=io.BytesIO(),
            )
            if getattr(push_res, "error", None):
                return {"error": f"Git push failed: {push_res.error}"}
        finally:
            repo.close()

    return {
        "status": "pushed",
        "repository": repository,
        "branch": branch_name,
        "commit_sha": commit_sha,
        "files_updated": sorted(files.keys()),
    }


def create_ssm_pull_request(
    repository: str,
    branch_name: str,
    title: str,
    body: str,
    base_branch: str = "main",
) -> dict[str, Any]:
    """Open a Secure Source Manager Pull Request from an `agent/*` branch with `Fixes: #N`.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        branch_name: Source branch name matching `agent/<issue>-<slug>`.
        title: Pull request title.
        body: Pull request description (must include `Fixes: #<issue>`).
        base_branch: Target base branch (defaults to 'main').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    if not validate_agent_branch(branch_name):
        return {"error": f"Branch '{branch_name}' violates the agent/* guardrail."}
    linked = extract_linked_issues(body)
    if not linked:
        return {"error": "PR body must reference at least one issue via 'Fixes: #<number>'."}

    import time
    import requests

    headers = {**_adc_headers(), "Content-Type": "application/json"}
    payload = {
        "title": title.strip(),
        "body": body.strip(),
        "head": {"ref": branch_name},
        "base": {"ref": base_branch},
    }
    resp = requests.post(
        f"{_repo_base_url(repository)}/pullRequests",
        headers=headers,
        json=payload,
        timeout=30,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:500]}
    data = resp.json()
    if data.get("name", "").count("/operations/") and not data.get("done"):
        op_url = f"https://{SSM_API_HOST}/v1/{data['name']}"
        for _ in range(10):
            time.sleep(1.5)
            op_resp = requests.get(op_url, headers=_adc_headers(), timeout=15)
            if op_resp.status_code < 300:
                data = op_resp.json()
                if data.get("done"):
                    break
    pr_obj = data.get("response", data)
    pr_name = pr_obj.get("name", "")
    pr_number = pr_name.rsplit("/", 1)[-1] if "/" in pr_name else ""
    pr_url = (
        f"https://{SSM_WEB_HOST}/{SSM_PROJECT}/{repository}/pull/{pr_number}"
        if pr_number.isdigit()
        else None
    )
    return {
        "status": "created",
        "repository": repository,
        "pr_name": pr_name,
        "pr_number": int(pr_number) if pr_number.isdigit() else None,
        "pr_url": pr_url,
        "linked_issues": linked,
        "human_gate": "Awaiting human CODEOWNERS approval (Human Gate 3).",
    }


def post_ssm_pr_comment(repository: str, pr_number: int, body: str) -> dict[str, Any]:
    """Post a verification or review comment on a Secure Source Manager Pull Request.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        pr_number: Numeric SSM pull request ID.
        body: Markdown comment body.
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    if pr_number < 1:
        return {"error": "pr_number must be >= 1."}
    if not body or not body.strip():
        return {"error": "Comment body must be non-empty."}

    import requests

    resp = requests.post(
        f"{_repo_base_url(repository)}/pullRequests/{pr_number}/pullRequestComments",
        headers={**_adc_headers(), "Content-Type": "application/json"},
        json={"comment": {"body": body.strip()}},
        timeout=20,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:500]}
    return {"status": "commented", "repository": repository, "pr_number": pr_number, "response": resp.json()}


def check_staging_readiness(
    staging_url: str = "https://agent-factory-app-62gaye26jq-uc.a.run.app",
    path: str = "/readyz",
) -> dict[str, Any]:
    """Verify a Cloud Run staging or 0%-traffic preview endpoint using OIDC identity auth.

    Args:
        staging_url: Base HTTPS URL of the Cloud Run preview or staging service.
        path: Endpoint path starting with '/' (defaults to '/readyz').
    """
    base = (staging_url or "").strip().rstrip("/")
    parsed = urlparse(base)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".run.app")
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
    ):
        return {"error": "staging_url must be a valid https://*.run.app base URL"}
    if not path or not path.startswith("/") or ".." in path or any(c.isspace() for c in path):
        return {"error": "path must start with '/' and contain no traversal or whitespace"}

    import google.auth.transport.requests
    import google.oauth2.id_token
    import requests

    auth_req = google.auth.transport.requests.Request()
    # Cloud Run tagged preview URLs (https://<tag>---<svc>.run.app) validate OIDC audience
    # against the canonical base service URL (https://<svc>.run.app).
    host = parsed.hostname
    audience = f"https://{host.split('---', 1)[1]}" if "---" in host else base
    id_token = google.oauth2.id_token.fetch_id_token(auth_req, audience)
    target = f"{base}{path}"
    resp = requests.get(
        target,
        headers={"Authorization": f"Bearer {id_token}"},
        timeout=15,
    )
    return {
        "url": target,
        "status_code": resp.status_code,
        "body": resp.text[:400],
    }
