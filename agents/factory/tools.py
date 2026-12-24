"""Secure Source Manager, Cloud Build CI, Status, and CodeMender tools for the ADK Agent Factory."""

from __future__ import annotations

import base64
import io
import os
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

BRANCH_PATTERN = re.compile(r"^agent/[a-z0-9][a-z0-9._-]{1,62}$")
ISSUE_LINK_PATTERN = re.compile(r"\bFixes:\s*#(\d+)\b", re.IGNORECASE)
REQ_BLOCK_PATTERN = re.compile(r"^##\s+REQ-\d{3,}\s*[:\-]\s*.+$", re.MULTILINE)
GDOC_URL_PATTERN = re.compile(r"/document/d/([a-zA-Z0-9_-]{10,})")
GDOC_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{10,128}$")

FACTORY_PROJECT = os.getenv("GCP_PROJECT", "zy-af-factory-prod")
BRD_CONVERTER_URL = os.getenv(
    "BRD_CONVERTER_URL",
    "https://brd-converter-2og4mixpkq-uc.a.run.app",
).rstrip("/")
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
CB_WORKER_POOL = os.getenv(
    "CB_WORKER_POOL",
    "projects/318718856826/locations/us-central1/workerPools/agent-factory-pool",
)
CB_SERVICE_ACCOUNT = os.getenv(
    "CB_SERVICE_ACCOUNT",
    "projects/zy-af-source-ci/serviceAccounts/ci-ai-reviewer@zy-af-source-ci.iam.gserviceaccount.com",
)
STAGING_PROJECT = os.getenv("STAGING_PROJECT", "zy-af-app-staging")
STAGING_SERVICE = os.getenv("STAGING_SERVICE", "agent-factory-app")
ARTIFACT_REPO = os.getenv(
    "ARTIFACT_REPO",
    "us-central1-docker.pkg.dev/zy-af-source-ci/app-images",
)
KMS_KEY_VERSION = os.getenv(
    "KMS_KEY_VERSION",
    "projects/zy-af-source-ci/locations/us-central1/keyRings/binauthz-ring/cryptoKeys/build-attestor-key/cryptoKeyVersions/1",
)
BINAUTHZ_ATTESTOR = os.getenv(
    "BINAUTHZ_ATTESTOR",
    "projects/zy-af-source-ci/attestors/build-attestor",
)
ALLOWED_REPOS = {"app", "agent-factory", "sandbox"}
FORBIDDEN_FILE_SUFFIXES = (".key", ".pem", ".p12")

SSM_GIT_SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
]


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


def is_test_file_path(file_path: str) -> bool:
    """Return True if a path belongs to the test suite (`tests/**`, `test_*.py`, `*_test.py`)."""
    p = PurePosixPath(file_path)
    if p.parts and p.parts[0] in {"tests", "test"}:
        return True
    name = p.name.lower()
    return name.startswith("test_") or name.endswith("_test.py")


def validate_path_scope(file_path: str, scope: str) -> bool:
    """Enforce role separation to prevent assertion softening ('grading your own homework').

    - `src`: production/config files only (blocks `tests/**`, `test_*.py`, `*_test.py`).
    - `tests`: test files only (blocks editing production `src/**`).
    - `all`: any valid repo-relative non-secret path.
    """
    if not validate_repo_relative_path(file_path):
        return False
    if scope == "src":
        return not is_test_file_path(file_path)
    if scope == "tests":
        return is_test_file_path(file_path)
    if scope == "all":
        return True
    return False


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


def _push_scoped_branch_commit(
    *,
    repository: str,
    branch_name: str,
    files: dict[str, str],
    commit_message: str,
    scope: str,
    author: bytes,
) -> dict[str, Any]:
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    if not validate_agent_branch(branch_name):
        return {"error": f"Branch '{branch_name}' violates the agent/* guardrail."}
    if not files:
        return {"error": "files mapping must include at least one file to update."}
    for rel_path in files:
        if not validate_repo_relative_path(rel_path):
            return {"error": f"File path '{rel_path}' is invalid or forbidden."}
        if not validate_path_scope(rel_path, scope):
            if scope == "src":
                return {
                    "error": (
                        f"Assertion-softening guardrail: Neon cannot edit test file '{rel_path}'. "
                        "Independent tests under tests/** are owned by Goldfish helium_tester."
                    )
                }
            if scope == "tests":
                return {
                    "error": (
                        f"Role-separation guardrail: Goldfish helium_tester may only edit test files "
                        f"under tests/**, not '{rel_path}'."
                    )
                }
            return {"error": f"File path '{rel_path}' is outside allowed scope '{scope}'."}
    if not commit_message or not commit_message.strip():
        return {"error": "commit_message must be non-empty."}

    from dulwich import porcelain

    token = _adc_git_token()
    git_url = f"https://{SSM_GIT_HOST}/{SSM_PROJECT}/{repository}.git"
    with tempfile.TemporaryDirectory() as tmp:
        # Clone existing agent/* branch if present (preserves prior commits across self-heal iterations),
        # otherwise clone default branch `main` into a fresh subdirectory so any partial `.git` directory
        # initialized by dulwich on the failed first clone never triggers FileExistsError.
        existing_dir = Path(tmp) / "existing"
        main_dir = Path(tmp) / "main"
        worktree = existing_dir
        cloned_existing_branch = False
        try:
            repo = porcelain.clone(
                git_url,
                str(existing_dir),
                branch=branch_name.encode("utf-8"),
                depth=1,
                username="oauth2",
                password=token,
                outstream=io.BytesIO(),
                errstream=io.BytesIO(),
            )
            cloned_existing_branch = True
        except Exception:
            worktree = main_dir
            repo = porcelain.clone(
                git_url,
                str(main_dir),
                depth=1,
                username="oauth2",
                password=token,
                outstream=io.BytesIO(),
                errstream=io.BytesIO(),
            )
        try:
            if not cloned_existing_branch:
                porcelain.branch_create(repo, branch_name.encode("utf-8"), force=True)
                porcelain.checkout(repo, branch_name.encode("utf-8"))
            written_paths: list[str] = []
            for rel_path, content in files.items():
                dest = worktree / rel_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
                written_paths.append(str(dest))
            porcelain.add(repo, paths=written_paths)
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
                force=not cloned_existing_branch,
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
        "scope": scope,
        "files_updated": sorted(files.keys()),
    }


def push_agent_branch_commit(
    repository: str,
    branch_name: str,
    files: dict[str, str],
    commit_message: str,
) -> dict[str, Any]:
    """Commit production/config file updates (never `tests/**`) to a scoped `agent/*` branch.

    Enforces role separation: Neon implements production code while Goldfish Helium authors
    independent spec-driven tests so Neon can never soften assertions during self-heal retries.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        branch_name: Scoped agent branch name matching `agent/<issue>-<slug>` (never `main`).
        files: Mapping of repo-relative non-test file paths to full UTF-8 file contents.
        commit_message: Clear Conventional Commit message.
    """
    return _push_scoped_branch_commit(
        repository=repository,
        branch_name=branch_name,
        files=files,
        commit_message=commit_message,
        scope="src",
        author=b"Neon Agent Coder <agent-coder@zy-af-factory-prod.iam.gserviceaccount.com>",
    )


def push_goldfish_test_commit(
    repository: str,
    branch_name: str,
    files: dict[str, str],
    commit_message: str,
) -> dict[str, Any]:
    """Commit independent black-box unit tests (`tests/**` ONLY) onto an `agent/*` branch.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
        branch_name: Scoped agent branch name matching `agent/<issue>-<slug>`.
        files: Mapping of repo-relative test paths (`tests/...`) to full UTF-8 contents.
        commit_message: Clear Conventional Commit message.
    """
    return _push_scoped_branch_commit(
        repository=repository,
        branch_name=branch_name,
        files=files,
        commit_message=commit_message,
        scope="tests",
        author=b"Helium Goldfish Tester <agent-tester@zy-af-factory-prod.iam.gserviceaccount.com>",
    )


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


def trigger_pr_verification(
    pr_number: int,
    repository: str = "app",
    verify_path: str = "/readyz",
    wait_seconds: int = 180,
) -> dict[str, Any]:
    """Run the private-pool Cloud Build PR verification (`unittest`, AI review, KMS 0%-traffic preview).

    Enables real execution feedback inside `build_verify_loop`: returns pass/fail status and
    recent Cloud Build failure logs so `neon_coder` can self-heal failing tests.

    Args:
        pr_number: Numeric SSM pull request ID to verify.
        repository: Target SSM repository name ('app' or 'sandbox').
        verify_path: HTTP endpoint path on the 0%-traffic preview to probe (defaults to '/readyz').
        wait_seconds: Max seconds to wait for Cloud Build completion (default 180).
    """
    if repository not in {"app", "sandbox"}:
        return {"error": f"Repository '{repository}' is not supported for PR preview verification."}
    if pr_number < 1:
        return {"error": "pr_number must be >= 1."}
    if not verify_path.startswith("/") or ".." in verify_path or any(c.isspace() for c in verify_path):
        return {"error": "verify_path must start with '/' and contain no traversal or whitespace."}

    import requests

    build_body = {
        "serviceAccount": CB_SERVICE_ACCOUNT,
        "options": {
            "logging": "CLOUD_LOGGING_ONLY",
            "pool": {"name": CB_WORKER_POOL},
        },
        "steps": [
            {
                "id": "fetch-and-verify-pr",
                "name": "gcr.io/cloud-builders/gcloud",
                "entrypoint": "bash",
                "args": [
                    "-euo",
                    "pipefail",
                    "-c",
                    (
                        f'TOKEN=$(gcloud auth print-access-token)\n'
                        f'python3 - "$TOKEN" "{SSM_PROJECT}" "{SSM_REGION}" "{repository}" "{pr_number}" <<\'PY\'\n'
                        'import json, re, sys, urllib.request\n'
                        'token, proj, reg, repo, pr_num = sys.argv[1:6]\n'
                        'url = f"https://securesourcemanager.googleapis.com/v1/projects/{proj}/locations/{reg}/repositories/{repo}/pullRequests/{pr_num}"\n'
                        'req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})\n'
                        'with urllib.request.urlopen(req, timeout=20) as resp:\n'
                        '    pr = json.loads(resp.read().decode())\n'
                        'head_ref = pr.get("head", {}).get("ref", "")\n'
                        'body = pr.get("body", "")\n'
                        'if not re.match(r"^(agent|feat)/[a-z0-9][a-z0-9._-]{1,62}$", head_ref):\n'
                        '    sys.exit(f"FAIL: invalid head branch {head_ref}")\n'
                        'if not re.search(r"\\bFixes:\\s*#\\d+\\b", body, re.IGNORECASE):\n'
                        '    sys.exit("FAIL: PR body missing Fixes: #<issue>")\n'
                        'open("/workspace/head_ref.txt", "w").write(head_ref)\n'
                        'print("PASS: guardrails verified for", head_ref)\n'
                        'PY\n'
                        'HEAD_REF=$(cat /workspace/head_ref.txt)\n'
                        'GIT_TOKEN=$(gcloud auth print-access-token --impersonate-service-account=ci-ai-reviewer@zy-af-source-ci.iam.gserviceaccount.com 2>/dev/null || echo "$TOKEN")\n'
                        'git -c credential.helper= -c "credential.helper=!f() { echo username=oauth2; echo password=$GIT_TOKEN; }; f" '
                        f'clone --branch "$HEAD_REF" "https://{SSM_GIT_HOST}/{SSM_PROJECT}/{repository}.git" /workspace/pr-src\n'
                        'cd /workspace/pr-src && git rev-parse --short HEAD > /workspace/head_sha.txt'
                    ),
                ],
            },
            {
                "id": "run-unit-tests",
                "name": "python:3.12-slim",
                "dir": "/workspace/pr-src",
                "entrypoint": "bash",
                "args": [
                    "-euo",
                    "pipefail",
                    "-c",
                    "pip install --no-cache-dir -q -r requirements.txt && python -m unittest discover -s tests -v",
                ],
            },
            {
                "id": "build-attest-and-preview",
                "name": "gcr.io/cloud-builders/docker",
                "dir": "/workspace/pr-src",
                "entrypoint": "bash",
                "args": [
                    "-euo",
                    "pipefail",
                    "-c",
                    (
                        f'HEAD_SHA=$(cat /workspace/head_sha.txt)\n'
                        f'TAG="{ARTIFACT_REPO}/app:pr-{pr_number}-$HEAD_SHA"\n'
                        'echo "$TAG" > /workspace/preview_tag.txt\n'
                        'docker build -t "$TAG" . && docker push "$TAG"'
                    ),
                ],
            },
            {
                "id": "attest-and-probe-preview",
                "name": "gcr.io/cloud-builders/gcloud",
                "entrypoint": "bash",
                "args": [
                    "-euo",
                    "pipefail",
                    "-c",
                    (
                        'TAG=$(cat /workspace/preview_tag.txt)\n'
                        'HEAD_SHA=$(cat /workspace/head_sha.txt)\n'
                        f'DIGEST=$(gcloud artifacts docker images describe "$TAG" --project="{SSM_PROJECT}" --format="value(image_summary.digest)")\n'
                        f'IMAGE_DIGEST="{ARTIFACT_REPO}/app@$DIGEST"\n'
                        f'gcloud beta container binauthz attestations sign-and-create --project="{SSM_PROJECT}" --artifact-url="$IMAGE_DIGEST" --attestor="{BINAUTHZ_ATTESTOR}" --keyversion="{KMS_KEY_VERSION}"\n'
                        f'PREVIEW_TAG="pr-{pr_number}"\n'
                        f'gcloud run deploy "{STAGING_SERVICE}" --project="{STAGING_PROJECT}" --region="{SSM_REGION}" --image="$IMAGE_DIGEST" --no-traffic --tag="$PREVIEW_TAG" --set-env-vars="APP_ENV=preview-$PREVIEW_TAG,BUILD_SHA=$HEAD_SHA" --quiet\n'
                        f'BASE_URL=$(gcloud run services describe "{STAGING_SERVICE}" --project="{STAGING_PROJECT}" --region="{SSM_REGION}" --format="value(status.url)")\n'
                        f'PREVIEW_URL="https://$PREVIEW_TAG---${{BASE_URL#https://}}"\n'
                        'ID_TOKEN=$(gcloud auth print-identity-token --audiences="$BASE_URL")\n'
                        f'python3 - "$ID_TOKEN" "$PREVIEW_URL" "{verify_path}" <<\'PY\'\n'
                        'import sys, urllib.request\n'
                        'tok, purl, vpath = sys.argv[1:4]\n'
                        'for p in ("/readyz", vpath):\n'
                        '    req = urllib.request.Request(f"{purl}{p}", headers={"Authorization": f"Bearer {tok}"})\n'
                        '    with urllib.request.urlopen(req, timeout=20) as r:\n'
                        '        print("PROBE_OK", p, r.status, r.read().decode().strip())\n'
                        'PY'
                    ),
                ],
            },
        ],
    }

    create_url = f"https://cloudbuild.googleapis.com/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}/builds"
    resp = requests.post(
        create_url,
        headers={**_adc_headers(), "Content-Type": "application/json"},
        json=build_body,
        timeout=30,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:500]}

    op = resp.json()
    build_meta = op.get("metadata", {}).get("build", {})
    build_id = build_meta.get("id", "")
    log_url = build_meta.get("logUrl", "")
    if not build_id:
        return {"status": "SUBMITTED", "operation": op.get("name"), "log_url": log_url}

    poll_url = f"https://cloudbuild.googleapis.com/v1/projects/{SSM_PROJECT}/locations/{SSM_REGION}/builds/{build_id}"
    deadline = time.time() + max(30, min(wait_seconds, 240))
    status = "WORKING"
    while time.time() < deadline:
        time.sleep(5)
        b_resp = requests.get(poll_url, headers=_adc_headers(), timeout=15)
        if b_resp.status_code < 300:
            b_data = b_resp.json()
            status = b_data.get("status", status)
            if status in {"SUCCESS", "FAILURE", "INTERNAL_ERROR", "TIMEOUT", "CANCELLED"}:
                break

    log_tail = ""
    if status != "SUCCESS":
        try:
            log_resp = requests.post(
                "https://logging.googleapis.com/v2/entries:list",
                headers={**_adc_headers(), "Content-Type": "application/json"},
                json={
                    "resourceNames": [f"projects/{SSM_PROJECT}"],
                    "filter": f'resource.type="build" AND resource.labels.build_id="{build_id}"',
                    "orderBy": "timestamp desc",
                    "pageSize": 25,
                },
                timeout=15,
            )
            if log_resp.status_code < 300:
                entries = log_resp.json().get("entries", [])
                lines = [e.get("textPayload", "").strip() for e in reversed(entries) if e.get("textPayload")]
                log_tail = "\n".join(lines)[-2000:]
        except Exception:
            pass

    return {
        "status": status,
        "build_id": build_id,
        "log_url": log_url,
        "pr_number": pr_number,
        "repository": repository,
        "verify_path": verify_path,
        "failure_log_tail": log_tail if status != "SUCCESS" else None,
    }


def _fs_str(fields: dict[str, Any], key: str) -> str | None:
    val = fields.get(key) or {}
    return val.get("stringValue")


def get_factory_status(repository: str = "app") -> dict[str, Any]:
    """Read-only snapshot of Agent Factory queue depth, active/recent Firestore leases, and blocked runs.

    Args:
        repository: Target SSM repository name ('app', 'sandbox', or 'agent-factory').
    """
    if repository not in ALLOWED_REPOS:
        return {"error": f"Repository '{repository}' is not allowed."}
    import requests

    headers = _adc_headers()
    issues_data = list_ssm_issues(repository)
    prs_data = list_ssm_pull_requests(repository)
    open_issues = [
        {"name": i.get("name"), "title": i.get("title")}
        for i in issues_data.get("issues", [])
        if i.get("state") == "OPEN"
    ]
    open_prs = [
        {"name": p.get("name"), "title": p.get("title"), "head": (p.get("head") or {}).get("ref")}
        for p in prs_data.get("pullRequests", [])
        if p.get("state") == "OPEN"
    ]

    leases: list[dict[str, Any]] = []
    lease_err: str | None = None
    try:
        fs_url = (
            f"https://firestore.googleapis.com/v1/projects/{FACTORY_PROJECT}"
            "/databases/(default)/documents/agent_leases?pageSize=25"
        )
        fs_resp = requests.get(fs_url, headers=headers, timeout=15)
        if fs_resp.status_code < 300:
            for doc in fs_resp.json().get("documents", []):
                fields = doc.get("fields", {})
                leases.append(
                    {
                        "id": doc.get("name", "").rsplit("/", 1)[-1],
                        "run_id": _fs_str(fields, "run_id"),
                        "status": _fs_str(fields, "status"),
                        "actor": _fs_str(fields, "actor"),
                        "trigger": _fs_str(fields, "trigger"),
                    }
                )
        else:
            lease_err = f"HTTP {fs_resp.status_code}: {fs_resp.text[:200]}"
    except Exception as exc:
        lease_err = str(exc)

    return {
        "repository": repository,
        "open_issues_count": len(open_issues),
        "open_issues": open_issues,
        "open_prs_count": len(open_prs),
        "open_prs": open_prs,
        "active_leases": [l for l in leases if l.get("status") == "IN_PROGRESS"],
        "failed_or_blocked_leases": [l for l in leases if l.get("status") in {"FAILED", "BLOCKED"}],
        "recent_leases": leases,
        "firestore_error": lease_err,
    }


def list_container_vulnerabilities(max_results: int = 20) -> dict[str, Any]:
    """Read-only Artifact Analysis / Container Analysis CVE scan summary for `zy-af-source-ci`.

    Used by CodeMender to identify fixable vulnerabilities and plan scoped `agent/sec-*` fix PRs.

    Args:
        max_results: Maximum vulnerability occurrences to inspect (1..50).
    """
    import requests

    limit = max(1, min(int(max_results), 50))
    url = f"https://containeranalysis.googleapis.com/v1/projects/{SSM_PROJECT}/occurrences"
    resp = requests.get(
        url,
        headers=_adc_headers(),
        params={"filter": 'kind="VULNERABILITY"', "pageSize": limit},
        timeout=20,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:400]}

    occurrences = resp.json().get("occurrences", [])
    severity_counts: dict[str, int] = {}
    findings: list[dict[str, Any]] = []
    for occ in occurrences:
        vuln = occ.get("vulnerability") or {}
        sev = vuln.get("effectiveSeverity") or vuln.get("severity") or "UNKNOWN"
        severity_counts[sev] = severity_counts.get(sev, 0) + 1
        findings.append(
            {
                "resource_uri": occ.get("resourceUri"),
                "severity": sev,
                "cvss_score": vuln.get("cvssScore"),
                "fix_available": vuln.get("fixAvailable"),
                "short_description": (vuln.get("shortDescription") or "")[:160],
            }
        )
    return {
        "project": SSM_PROJECT,
        "total_scanned_occurrences": len(occurrences),
        "severity_counts": severity_counts,
        "findings": findings[:15],
    }


def extract_gdoc_id(doc_id_or_url: str) -> str | None:
    """Extract a Google Doc ID from either a docs.google.com URL or a bare document ID."""
    raw = (doc_id_or_url or "").strip()
    if not raw:
        return None
    m = GDOC_URL_PATTERN.search(raw)
    if m:
        return m.group(1)
    if GDOC_ID_PATTERN.match(raw):
        return raw
    return None


def convert_brd_to_ssm_issues(
    doc_id: str,
    markdown_body: str,
    approver_email: str,
    doc_revision_id: str = "v1",
    approval_confirmed: bool = False,
    dry_run: bool = False,
    app_name: str | None = None,
    app_mode: str = "update",
) -> dict[str, Any]:
    """Call Cloud Run `brd-converter` (`/convert`) to idempotently upsert `REQ-NNN` SSM issues.

    Enforces Human Gate 1 (requires `approval_confirmed=True` from the user) and valid `## REQ-NNN:`
    Markdown blocks so SHA-256 fingerprinting and state-aware upsert rules are always applied.

    Args:
        doc_id: Short document identifier/slug (e.g. 'brd-demo-003').
        markdown_body: Markdown containing one or more `## REQ-NNN: <Summary>` sections.
        approver_email: Email of the human authorizing BRD conversion.
        doc_revision_id: Revision tag (e.g. 'v1', 'v2').
        approval_confirmed: Must be True only after explicit user confirmation (Human Gate 1).
        dry_run: When True, previews SHA-256 hashes & actions without writing to SSM.
        app_name: Optional kebab-case app slug served at `https://zy-af-app-staging.cloud.run/<app_name>`.
        app_mode: Either `'update'` (modify existing app) or `'create'` (scaffold a new app).
    """
    if not approval_confirmed:
        return {
            "error": (
                "Human Gate 1 blocked: explicit user approval confirmation (`approval_confirmed=True`) "
                "is required before converting an uploaded BRD into SSM issues."
            )
        }
    if not doc_id or not doc_id.strip():
        return {"error": "doc_id must be non-empty."}
    if not approver_email or "@" not in approver_email:
        return {"error": "approver_email must be a valid email address."}
    if app_mode not in {"create", "update"}:
        return {"error": "app_mode must be 'create' or 'update'."}
    if not REQ_BLOCK_PATTERN.search(markdown_body or ""):
        return {
            "error": (
                "markdown_body must contain at least one requirement block headed with "
                "'## REQ-NNN: <Summary>' (e.g. '## REQ-003: Add /info endpoint')."
            )
        }

    import google.auth.transport.requests
    import google.oauth2.id_token
    import requests

    payload: dict[str, Any] = {
        "doc_id": doc_id.strip(),
        "doc_revision_id": (doc_revision_id or "v1").strip(),
        "approval_state": "APPROVED",
        "approver_email": approver_email.strip(),
        "markdown_body": markdown_body,
        "app_mode": app_mode,
        "dry_run": bool(dry_run),
    }
    if app_name and app_name.strip():
        payload["app_name"] = app_name.strip().lower()

    auth_req = google.auth.transport.requests.Request()
    id_token = google.oauth2.id_token.fetch_id_token(auth_req, BRD_CONVERTER_URL)
    resp = requests.post(
        f"{BRD_CONVERTER_URL}/convert",
        headers={"Authorization": f"Bearer {id_token}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:500]}
    return {
        **resp.json(),
        "human_gate_2": "Review created SSM issue(s) and authorize before running egm_sdlc_pipeline.",
    }


def convert_gdoc_brd_to_ssm_issues(
    doc_id_or_url: str,
    dry_run: bool = False,
    app_name: str | None = None,
    app_mode: str = "update",
) -> dict[str, Any]:
    """Call Cloud Run `brd-converter` (`/convert-gdoc`) to verify native Google Docs Approvals & upsert SSM issues.

    Strictly enforces Human Gate 1 via the Google Drive v3 Approvals API (fails closed with HTTP 412
    if the Google Doc does not have native `APPROVED` status).

    Args:
        doc_id_or_url: Google Docs URL (`https://docs.google.com/document/d/<ID>/edit`) or bare Doc ID.
        dry_run: When True, verifies native approval and previews upserts without writing to SSM.
        app_name: Optional kebab-case app slug served at `https://zy-af-app-staging.cloud.run/<app_name>`.
        app_mode: Either `'update'` (modify existing app) or `'create'` (scaffold a new app).
    """
    doc_id = extract_gdoc_id(doc_id_or_url)
    if not doc_id:
        return {"error": f"Invalid Google Doc ID or URL: '{doc_id_or_url}'"}
    if app_mode not in {"create", "update"}:
        return {"error": "app_mode must be 'create' or 'update'."}

    import google.auth.transport.requests
    import google.oauth2.id_token
    import requests

    payload: dict[str, Any] = {"doc_id": doc_id, "app_mode": app_mode, "dry_run": bool(dry_run)}
    if app_name and app_name.strip():
        payload["app_name"] = app_name.strip().lower()

    auth_req = google.auth.transport.requests.Request()
    id_token = google.oauth2.id_token.fetch_id_token(auth_req, BRD_CONVERTER_URL)
    resp = requests.post(
        f"{BRD_CONVERTER_URL}/convert-gdoc",
        headers={"Authorization": f"Bearer {id_token}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    if resp.status_code >= 300:
        return {"status_code": resp.status_code, "error": resp.text[:500]}
    return {
        **resp.json(),
        "human_gate_2": "Review created SSM issue(s) and authorize before running egm_sdlc_pipeline.",
    }


VALID_APP_TYPES = {"traditional", "agentic"}


@dataclass(frozen=True)
class AppVerificationPlan:
    app_type: str
    run_unit_tests: bool
    run_eval_smoke: bool
    run_eval_full: bool
    reason: str
    targets: tuple[str, ...] = ()


def load_app_manifest(manifest_path: str | Path) -> dict[str, Any]:
    """Load `.agents/app.yaml` (defaults to `traditional` when absent)."""
    import yaml

    path = Path(manifest_path)
    if not path.exists():
        return {"app_type": "traditional", "targets": {"test": "make test"}}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid app manifest at {path}: expected mapping")
    app_type = str(data.get("app_type", "traditional")).strip().lower()
    if app_type not in VALID_APP_TYPES:
        raise ValueError(
            f"Unsupported app_type {app_type!r} in {path}; expected one of {sorted(VALID_APP_TYPES)}"
        )
    data["app_type"] = app_type
    return data


def _matches_any_pattern(file_path: str, patterns: list[str]) -> bool:
    import fnmatch

    normalized = file_path.lstrip("./")
    for pattern in patterns:
        pat = pattern.lstrip("./")
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if normalized == prefix or normalized.startswith(prefix + "/"):
                return True
        if fnmatch.fnmatch(normalized, pat):
            return True
    return False


def plan_verification(
    manifest: dict[str, Any],
    changed_files: list[str] | None = None,
    stage: str = "pr",
) -> AppVerificationPlan:
    """Decide deterministic tests and agentic eval targets for a repository stage."""
    app_type = str(manifest.get("app_type", "traditional")).strip().lower()
    if app_type not in VALID_APP_TYPES:
        raise ValueError(f"Unsupported app_type {app_type!r}")

    targets_cfg = manifest.get("targets") or {}
    test_target = str(targets_cfg.get("test", "make test"))

    if app_type == "traditional":
        return AppVerificationPlan(
            app_type="traditional",
            run_unit_tests=True,
            run_eval_smoke=False,
            run_eval_full=False,
            reason="traditional app: deterministic unit/E2E tests only",
            targets=(test_target,),
        )

    evals_cfg = manifest.get("evals") or {}
    smoke_target = str(evals_cfg.get("smoke_target", "make eval-smoke"))
    full_target = str(evals_cfg.get("full_target", "make eval-full"))
    trigger_paths = list(evals_cfg.get("trigger_paths") or ["agents/**", "evals/**"])

    if stage in {"staging", "nightly"}:
        return AppVerificationPlan(
            app_type="agentic",
            run_unit_tests=True,
            run_eval_smoke=False,
            run_eval_full=True,
            reason=f"agentic app ({stage}): full multi-run eval suite required",
            targets=(test_target, full_target),
        )

    if changed_files is None:
        return AppVerificationPlan(
            app_type="agentic",
            run_unit_tests=True,
            run_eval_smoke=True,
            run_eval_full=False,
            reason="agentic app (pr): no diff list provided, running smoke evals conservatively",
            targets=(test_target, smoke_target),
        )

    if any(_matches_any_pattern(path, trigger_paths) for path in changed_files):
        return AppVerificationPlan(
            app_type="agentic",
            run_unit_tests=True,
            run_eval_smoke=True,
            run_eval_full=False,
            reason="agentic app (pr): changes match eval trigger_paths",
            targets=(test_target, smoke_target),
        )

    return AppVerificationPlan(
        app_type="agentic",
        run_unit_tests=True,
        run_eval_smoke=False,
        run_eval_full=False,
        reason="agentic app (pr): no agent/prompt/tool/eval files changed; skipping smoke evals",
        targets=(test_target,),
    )
