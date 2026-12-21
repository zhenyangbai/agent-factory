# REQ-003: Add `/status` Operational Summary Endpoint

Implement `status_payload(uptime_seconds: float | None = None) -> dict[str, object]`
and a `GET /status` FastAPI route in `src/main.py` returning JSON with:

- `status`: `"ok"`
- `service`: `"agent-factory-app"`
- `version`: `APP_VERSION`
- `env`: `APP_ENV` env var (default `"local"`)
- `build_sha`: `BUILD_SHA` env var (default `"dev"`)
- `uptime_seconds`: non-negative rounded float (`round(..., 2)`)

Add deterministic unit test coverage in `tests/test_smoke.py` and ensure `pytest` passes.
