"""Closed-loop Eval Flywheel: export failed runs / PR rejections into `evals/regressions.evalset.json`.

Sanitizes obvious secrets/tokens and validates against `google.adk.evaluation.eval_set.EvalSet`
when `google-adk` is installed.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"github_pat_[A-Za-z0-9_]+"),
    re.compile(r"ghp_[A-Za-z0-9]+"),
    re.compile(r"ya29\.[A-Za-z0-9._\-]+"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE),
]


def sanitize_text(text: str) -> str:
    """Redact credential/token patterns before persisting production traces into evals."""
    cleaned = text or ""
    for pattern in SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def append_regression_case(
    evalset_path: str | Path,
    *,
    eval_id: str,
    user_prompt: str,
    expected_response: str,
    rubric_text: str,
) -> dict[str, Any]:
    """Idempotently append a sanitized regression EvalCase to an ADK EvalSet JSON file."""
    path = Path(evalset_path)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "eval_set_id": "agent_factory_regressions",
            "name": "Agent Factory Production & Review Regressions",
            "description": "Closed-loop regression eval cases exported from failed runs, PR rejections, and rollbacks.",
            "eval_cases": [],
        }

    existing_ids = {c.get("eval_id") for c in data.get("eval_cases", [])}
    if eval_id in existing_ids:
        return {"status": "skipped_existing", "eval_id": eval_id, "path": str(path)}

    case = {
        "eval_id": eval_id,
        "rubrics": [
            {
                "rubric_id": f"{eval_id}_rubric",
                "rubric_content": {"text_property": sanitize_text(rubric_text)},
            }
        ],
        "conversation": [
            {
                "invocation_id": f"inv_{eval_id}",
                "user_content": {
                    "role": "user",
                    "parts": [{"text": sanitize_text(user_prompt)}],
                },
                "final_response": {
                    "role": "model",
                    "parts": [{"text": sanitize_text(expected_response)}],
                },
            }
        ],
    }
    data.setdefault("eval_cases", []).append(case)
    serialized = json.dumps(data, indent=2) + "\n"

    try:
        from google.adk.evaluation.eval_set import EvalSet

        EvalSet.model_validate_json(serialized)
    except ImportError:
        pass

    path.write_text(serialized, encoding="utf-8")
    return {"status": "added", "eval_id": eval_id, "path": str(path), "total_cases": len(data["eval_cases"])}


def extract_case_from_atif(atif_path: str | Path) -> dict[str, str]:
    """Extract eval_id, user_prompt, and failure-targeted rubric from an ATIF v2.0 trajectory JSON."""
    path = Path(atif_path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    eval_id = str(doc.get("session_id") or doc.get("trajectory_id") or path.stem)

    user_prompt = next(
        (
            str(step.get("message") or "")
            for step in doc.get("steps", [])
            if step.get("source") == "user" and step.get("message")
        ),
        "",
    )

    failed_actions: list[str] = []
    for traj in [doc, *(doc.get("subagent_trajectories") or [])]:
        agent_name = str((traj.get("agent") or {}).get("name") or "agent")
        for step in traj.get("steps") or []:
            action = step.get("action") or {}
            if action.get("status") in ("error", "incomplete"):
                out_preview = str(action.get("output") or "")[:200]
                failed_actions.append(f"{agent_name}.{action.get('name', 'tool')}: {out_preview}")

    if failed_actions:
        rubric_text = "Must avoid the prior ATIF failure(s): " + "; ".join(failed_actions[:3])
    else:
        rubric_text = "Must complete the Agent Factory EGM workflow without violating Human Gate 3."

    return {
        "eval_id": eval_id,
        "user_prompt": user_prompt,
        "rubric_text": rubric_text,
    }


def append_regression_from_atif(
    evalset_path: str | Path,
    atif_path: str | Path,
    *,
    expected_response: str,
    eval_id_override: str | None = None,
    rubric_override: str | None = None,
) -> dict[str, Any]:
    """Ingest an ATIF v2.0 trajectory JSON and append a sanitized regression case."""
    extracted = extract_case_from_atif(atif_path)
    return append_regression_case(
        evalset_path,
        eval_id=eval_id_override or extracted["eval_id"],
        user_prompt=extracted["user_prompt"],
        expected_response=expected_response,
        rubric_text=rubric_override or extracted["rubric_text"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a sanitized regression EvalCase (from ATIF v2.0 or explicit args) to ADK EvalSet."
    )
    parser.add_argument("--evalset", default="evals/regressions.evalset.json")
    parser.add_argument("--from-atif", help="Path to an ATIF v2.0 trajectory.json file to ingest")
    parser.add_argument("--eval-id")
    parser.add_argument("--prompt")
    parser.add_argument("--expected", required=True)
    parser.add_argument("--rubric")
    args = parser.parse_args()

    if args.from_atif:
        result = append_regression_from_atif(
            args.evalset,
            args.from_atif,
            expected_response=args.expected,
            eval_id_override=args.eval_id,
            rubric_override=args.rubric,
        )
    else:
        if not (args.eval_id and args.prompt and args.rubric):
            parser.error("--eval-id, --prompt, and --rubric are required unless --from-atif is set")
        result = append_regression_case(
            args.evalset,
            eval_id=args.eval_id,
            user_prompt=args.prompt,
            expected_response=args.expected,
            rubric_text=args.rubric,
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
