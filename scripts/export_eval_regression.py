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


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a sanitized regression EvalCase to ADK EvalSet.")
    parser.add_argument("--evalset", default="evals/regressions.evalset.json")
    parser.add_argument("--eval-id", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--expected", required=True)
    parser.add_argument("--rubric", required=True)
    args = parser.parse_args()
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
