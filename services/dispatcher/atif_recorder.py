"""ATIF v2.0 (Agent Trajectory Interchange Format) recorder for Vertex AI Agent Engine SSE streams.

Replaces bespoke `live_logs` / `agent_tools` tracking in the Dispatcher with portable,
Apache-2.0 ATIF v2.0 trajectory documents (with nested `subagent_trajectories` and
SHA-256 content-addressed offloading for payloads >16 KiB).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Any, Callable

import requests

logger = logging.getLogger(__name__)

SCHEMA_VERSION = "ATIF-v2.0"
INLINE_PREVIEW_BYTES = 16 * 1024  # 16 KiB inline preview per ATIF v2.0 spec


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class AtifRecorder:
    """Incrementally records Agent Engine SSE events into an ATIF v2.0 trajectory."""

    def __init__(
        self,
        run_id: str,
        agent_name: str = "agent_factory_orchestrator",
        model_name: str = "gemini-4-neon",
        blob_dir: Path | None = None,
    ) -> None:
        self.run_id = run_id
        self.agent_name = agent_name
        self.blob_dir = blob_dir
        self._step_counter = 0
        self._pending_calls: dict[str, dict[str, Any]] = {}
        self.agents_invoked: list[str] = []
        self.current_agent: str | None = None
        self._text_chunks: list[str] = []
        self._subagents: dict[str, dict[str, Any]] = {}
        self.doc: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "session_id": run_id,
            "trajectory_id": run_id,
            "agent": {
                "name": agent_name,
                "version": "1.0.0",
                "model_name": model_name,
            },
            "steps": [],
            "final_metrics": {
                "total_steps": 0,
                "total_actions": 0,
                "failed_actions": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
            },
        }

    def _maybe_offload(self, payload: Any) -> Any:
        """Keep payloads <=16 KiB inline; offload larger payloads via SHA-256 blob_ref."""
        raw = json.dumps(payload, default=str, ensure_ascii=False).encode("utf-8")
        if len(raw) <= INLINE_PREVIEW_BYTES:
            return payload
        digest = hashlib.sha256(raw).hexdigest()
        if self.blob_dir is not None:
            self.blob_dir.mkdir(parents=True, exist_ok=True)
            (self.blob_dir / f"{digest}.json").write_bytes(raw)
        return {
            "preview": raw[:INLINE_PREVIEW_BYTES].decode("utf-8", errors="replace"),
            "blob_ref": {
                "sha256": digest,
                "bytes": len(raw),
                "content_type": "application/json",
            },
        }

    def _target_steps(self, author: str | None) -> list[dict[str, Any]]:
        if not author or author == self.agent_name:
            return self.doc["steps"]
        sub = self._subagents.get(author)
        if sub is None:
            sub = {
                "schema_version": SCHEMA_VERSION,
                "session_id": self.run_id,
                "trajectory_id": f"{self.run_id}:{author}",
                "agent": {"name": author, "version": "1.0.0"},
                "steps": [],
            }
            self._subagents[author] = sub
        return sub["steps"]

    def record_user_prompt(self, text: str) -> None:
        self._step_counter += 1
        self.doc["steps"].append(
            {
                "step_id": self._step_counter,
                "timestamp": _utc_now_iso(),
                "source": "user",
                "message": text,
            }
        )
        self.doc["final_metrics"]["total_steps"] = self._step_counter

    def record_sse_event(self, event: dict[str, Any]) -> bool:
        """Record one decoded SSE JSON event. Returns True if any state changed."""
        changed = False
        author = event.get("author")
        if author:
            if author != self.current_agent:
                self.current_agent = str(author)
                changed = True
            if author not in self.agents_invoked:
                self.agents_invoked.append(str(author))
                changed = True

        steps = self._target_steps(str(author) if author else None)
        now = _utc_now_iso()
        content = event.get("content") or {}

        for part in content.get("parts") or []:
            if not isinstance(part, dict):
                continue

            fc = part.get("function_call") or part.get("functionCall")
            if isinstance(fc, dict) and fc.get("name"):
                name = str(fc["name"])
                call_id = str(fc.get("id") or f"{author or 'agent'}:{name}:{len(self._pending_calls) + 1}")
                self._pending_calls[call_id] = {
                    "id": call_id,
                    "name": name,
                    "arguments": self._maybe_offload(fc.get("args") or {}),
                    "started_at": now,
                }
                changed = True

            fr = part.get("function_response") or part.get("functionResponse")
            if isinstance(fr, dict) and fr.get("name"):
                rname = str(fr["name"])
                call_id = str(fr.get("id") or "")
                started = self._pending_calls.pop(call_id, None) if call_id else None
                if started is None:
                    # Match oldest pending call with the same function name when SSE omits call id.
                    match_key = next(
                        (k for k, v in self._pending_calls.items() if v.get("name") == rname),
                        None,
                    )
                    started = self._pending_calls.pop(match_key) if match_key else {
                        "id": f"{author or 'agent'}:{rname}:{self._step_counter + 1}",
                        "name": rname,
                        "arguments": {},
                        "started_at": now,
                    }
                resp_obj = fr.get("response")
                is_error = isinstance(resp_obj, dict) and bool(resp_obj.get("error"))
                self._step_counter += 1
                steps.append(
                    {
                        "step_id": self._step_counter,
                        "timestamp": now,
                        "source": "agent",
                        "action": {
                            "id": started["id"],
                            "name": started["name"],
                            "arguments": started["arguments"],
                            "output": self._maybe_offload(resp_obj),
                            "status": "error" if is_error else "ok",
                            "started_at": started["started_at"],
                            "ended_at": now,
                        },
                    }
                )
                self.doc["final_metrics"]["total_actions"] += 1
                if is_error:
                    self.doc["final_metrics"]["failed_actions"] += 1
                changed = True

            if part.get("text"):
                txt = str(part["text"]).strip()
                if txt:
                    self._text_chunks.append(txt)
                    self._step_counter += 1
                    steps.append(
                        {
                            "step_id": self._step_counter,
                            "timestamp": now,
                            "source": "agent",
                            "message": txt,
                        }
                    )
                    changed = True

        usage = event.get("usage_metadata") or event.get("usageMetadata") or {}
        if isinstance(usage, dict):
            self.doc["final_metrics"]["prompt_tokens"] += int(
                usage.get("prompt_token_count") or usage.get("promptTokenCount") or 0
            )
            self.doc["final_metrics"]["completion_tokens"] += int(
                usage.get("candidates_token_count") or usage.get("candidatesTokenCount") or 0
            )

        self.doc["final_metrics"]["total_steps"] = self._step_counter
        return changed

    def summary_text(self, max_chars: int = 3000) -> str:
        return "\n\n".join(self._text_chunks[-3:])[:max_chars] if self._text_chunks else ""

    def finalize(self) -> dict[str, Any]:
        # Flush any unpaired function calls so crashes/aborts remain visible in ATIF.
        now = _utc_now_iso()
        for pending in list(self._pending_calls.values()):
            self._step_counter += 1
            self.doc["steps"].append(
                {
                    "step_id": self._step_counter,
                    "timestamp": now,
                    "source": "agent",
                    "action": {
                        "id": pending["id"],
                        "name": pending["name"],
                        "arguments": pending["arguments"],
                        "output": None,
                        "status": "incomplete",
                        "started_at": pending["started_at"],
                        "ended_at": now,
                    },
                }
            )
            self.doc["final_metrics"]["total_actions"] += 1
        self._pending_calls.clear()
        self.doc["final_metrics"]["total_steps"] = self._step_counter

        return {
            **self.doc,
            "subagent_trajectories": list(self._subagents.values()),
        }


def persist_trajectory(
    run_id: str,
    trajectory: dict[str, Any],
    *,
    local_dir: Path | None = None,
    gcs_bucket: str | None = None,
    auth_headers: dict[str, str] | None = None,
    auth_headers_fn: Callable[[], dict[str, str]] | None = None,
) -> str:
    """Persist ATIF v2.0 JSON locally (and optionally to GCS with fresh-token retry).

    Returns the canonical `gs://...` URI when GCS upload succeeds, or the local path otherwise.
    """
    base_dir = local_dir or Path(os.getenv("ATIF_TRAJECTORY_DIR", "/tmp/atif-trajectories"))
    run_dir = base_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    local_path = run_dir / "trajectory.json"
    serialized = json.dumps(trajectory, indent=2, ensure_ascii=False) + "\n"
    local_path.write_text(serialized, encoding="utf-8")

    bucket = (gcs_bucket if gcs_bucket is not None else os.getenv("ATIF_GCS_BUCKET", "")).strip()
    if bucket:
        object_name = f"trajectories/{run_id}/trajectory.json"
        upload_url = (
            f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o"
            f"?uploadType=media&name={object_name}"
        )
        payload_bytes = serialized.encode("utf-8")

        for attempt in range(2):
            try:
                hdrs = auth_headers_fn() if callable(auth_headers_fn) else (auth_headers or {})
                resp = requests.post(
                    upload_url,
                    headers={**hdrs, "Content-Type": "application/json"},
                    data=payload_bytes,
                    timeout=60,
                )
                if resp.status_code < 300:
                    # Best-effort upload of any offloaded >16 KiB SHA-256 blobs.
                    blob_dir = run_dir / "blobs"
                    if blob_dir.is_dir():
                        for blob_file in blob_dir.glob("*.json"):
                            b_obj = f"trajectories/{run_id}/blobs/{blob_file.name}"
                            b_url = (
                                f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o"
                                f"?uploadType=media&name={b_obj}"
                            )
                            try:
                                requests.post(
                                    b_url,
                                    headers={**hdrs, "Content-Type": "application/json"},
                                    data=blob_file.read_bytes(),
                                    timeout=60,
                                )
                            except Exception as exc:
                                logger.warning("ATIF blob upload failed (%s): %s", b_obj, exc)
                    return f"gs://{bucket}/{object_name}"
                logger.warning(
                    "ATIF GCS upload attempt %d failed for %s: HTTP %s %s",
                    attempt + 1,
                    run_id,
                    resp.status_code,
                    resp.text[:300],
                )
            except Exception as exc:
                logger.warning(
                    "ATIF GCS upload attempt %d raised for %s: %s",
                    attempt + 1,
                    run_id,
                    exc,
                )

    return str(local_path)
