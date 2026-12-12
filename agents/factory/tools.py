"""Pure-Python SSM guardrail & tool helpers (deterministic, testable without model calls)."""

from __future__ import annotations

import re
from dataclasses import dataclass

BRANCH_PATTERN = re.compile(r"^agent/[a-z0-9][a-z0-9._-]{1,62}$")
ISSUE_LINK_PATTERN = re.compile(r"\bFixes:\s*#(\d+)\b", re.IGNORECASE)


@dataclass(frozen=True)
class LeaseDecision:
    allowed: bool
    reason: str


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
