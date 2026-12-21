"""Harbor custom agent adapter for Agent Factory (Hybrid Neon Router + EGM Pipeline).

Declares `capabilities = AgentCapabilities(atif=True)` and emits ATIF v2.0
trajectories to `<logs_dir>/trajectory.json` using the shared `AtifRecorder`.

Usage (with `harbor` installed):
    harbor run \
        --agent-import-path evals.harbor.egm_agent:AgentFactoryEgmHarborAgent \
        --dataset evals/harbor/tasks \
        --n-concurrent 2
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from services.dispatcher.atif_recorder import AtifRecorder

try:
    from harbor.agents.base import BaseAgent
    from harbor.models.agent.capabilities import AgentCapabilities
except ImportError:  # Allows running deterministic unit tests without `harbor` installed.

    @dataclass(frozen=True)
    class AgentCapabilities:  # type: ignore[no-redef]
        atif: bool = False

    class BaseAgent:  # type: ignore[no-redef]
        def __init__(self, logs_dir: Path | str | None = None, **kwargs: Any) -> None:
            self.logs_dir = Path(logs_dir) if logs_dir else Path("/tmp/harbor-logs")
            self.kwargs = kwargs


class AgentFactoryEgmHarborAgent(BaseAgent):
    """Wraps Agent Factory's EGM pipeline as a Harbor-compatible ATIF v2.0 agent."""

    name = "agent-factory-egm"
    capabilities = AgentCapabilities(atif=True)

    def __init__(
        self,
        logs_dir: Path | str | None = None,
        *,
        event_stream_fn: Callable[[str, Any], Iterable[str]] | None = None,
        model_name: str = "gemini-4-neon",
        **kwargs: Any,
    ) -> None:
        super().__init__(logs_dir=logs_dir, **kwargs)
        self.logs_dir = Path(logs_dir) if logs_dir else getattr(self, "logs_dir", Path("/tmp/harbor-logs"))
        self._event_stream_fn = event_stream_fn
        self.model_name = model_name

    def _default_stream(self, instruction: str, task: Any) -> Iterable[str]:
        """Stream SSE events from a configured Vertex AI Agent Engine resource."""
        resource = os.getenv("AGENT_ENGINE_RESOURCE", "").strip()
        if not resource:
            raise RuntimeError(
                "AGENT_ENGINE_RESOURCE is not set (configure an isolated factory-dev Agent Engine "
                "or pass `event_stream_fn` for offline testing)."
            )
        location = os.getenv("AGENT_ENGINE_LOCATION", "us-central1").strip()
        import google.auth
        import google.auth.transport.requests
        import requests

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(google.auth.transport.requests.Request())
        url = f"https://{location}-aiplatform.googleapis.com/v1/{resource}:streamQuery?alt=sse"
        payload = {
            "class_method": "async_stream_query",
            "input": {"user_id": "harbor-bench", "message": instruction},
        }
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"},
            json=payload,
            timeout=840,
            stream=True,
        )
        if resp.status_code >= 300:
            raise RuntimeError(f"Agent Engine HTTP {resp.status_code}: {resp.text[:400]}")
        return resp.iter_lines(decode_unicode=True)

    def solve(self, task: Any) -> Path:
        """Execute the Agent Factory workflow for `task` and write ATIF v2.0 `trajectory.json`."""
        task_id = str(getattr(task, "id", "harbor-task"))
        instruction = str(getattr(task, "instruction", ""))
        recorder = AtifRecorder(
            run_id=task_id,
            agent_name=self.name,
            model_name=self.model_name,
            blob_dir=self.logs_dir / "blobs",
        )
        recorder.record_user_prompt(instruction)

        stream_fn = self._event_stream_fn or self._default_stream
        try:
            for line in stream_fn(instruction, task):
                if isinstance(line, bytes):
                    line = line.decode("utf-8", errors="replace")
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.startswith("data:"):
                    stripped = stripped[5:].strip()
                if not stripped or stripped == "[DONE]":
                    continue
                try:
                    event = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                recorder.record_sse_event(event)
        finally:
            out_path = self.logs_dir / "trajectory.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(recorder.finalize(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        return out_path
