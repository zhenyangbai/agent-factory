"""Pure-Python SSM guardrail & tool helpers (deterministic, testable without model calls)."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

BRANCH_PATTERN = re.compile(r"^agent/[a-z0-9][a-z0-9._-]{1,62}$")
ISSUE_LINK_PATTERN = re.compile(r"\bFixes:\s*#(\d+)\b", re.IGNORECASE)
VALID_APP_TYPES = {"traditional", "agentic"}


@dataclass(frozen=True)
class LeaseDecision:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class AppVerificationPlan:
    app_type: str
    run_unit_tests: bool
    run_eval_smoke: bool
    run_eval_full: bool
    reason: str
    targets: tuple[str, ...] = field(default_factory=tuple)


def validate_agent_branch(branch_name: str) -> bool:
    """Agents may only push to scoped `agent/*` branches, never `main`."""
    if branch_name in {"main", "master"}:
        return False
    return bool(BRANCH_PATTERN.match(branch_name))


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


def load_app_manifest(manifest_path: str | Path) -> dict[str, Any]:
    """Load `.agents/app.yaml` (defaults to `traditional` when absent)."""
    path = Path(manifest_path)
    if not path.exists():
        return {"app_type": "traditional", "targets": {"test": "make test"}}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid app manifest at {path}: expected mapping")
    app_type = str(data.get("app_type", "traditional")).strip().lower()
    if app_type not in VALID_APP_TYPES:
        raise ValueError(
            f"Unsupported app_type '{app_type}' in {path}; expected one of {sorted(VALID_APP_TYPES)}"
        )
    data["app_type"] = app_type
    return data


def _matches_any_pattern(file_path: str, patterns: list[str]) -> bool:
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
    """Decide deterministic tests and agentic eval targets for a repository stage.

    - `traditional` apps run deterministic unit/E2E tests only (no LLM evals).
    - `agentic` apps run unit tests plus:
      - at `pr`: `eval-smoke` when `changed_files` is omitted or touches `evals.trigger_paths`
      - at `staging` / `nightly`: `eval-full`
    """
    app_type = str(manifest.get("app_type", "traditional")).strip().lower()
    if app_type not in VALID_APP_TYPES:
        raise ValueError(f"Unsupported app_type '{app_type}'")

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
