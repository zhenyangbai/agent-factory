# Business Requirements Document (BRD): Service Status & Export API (v0.3.0)

| Field | Value |
|---|---|
| **Document ID** | `brd-demo-003` |
| **Revision** | `v1` |
| **Owner / Approver** | `admin@zhenyangbai.altostrat.com` |
| **Target Repository** | `zy-af-source-ci / us-central1 / app` (`agent-factory-app`) |
| **Approval Gate** | Human Gate 1 — Google Docs Native Approvals (`APPROVED`) |

## Executive Summary

Operations and release engineers need three lightweight, self-describing endpoints in `agent-factory-app` (`src/main.py`, currently at `v0.2.0` after `REQ-001` and `REQ-002`) so staging canary checks and live customer demos can inspect runtime uptime, toggle environment-driven feature flags, and export a deterministic CSV report—without adding external database dependencies.

## Out of Scope

- Authentication/RBAC middleware (enforced at the Cloud Run IAM / IAP layer).
- Persistent database storage (stateless Cloud Run service).

---

## REQ-003: Add /status operational summary endpoint

**Business Context:**
Canary verification and on-call engineers need a single endpoint that combines service identity, release metadata, and process uptime so staging probes can verify a fresh revision started cleanly.

**Functional Requirements:**
- Add a pure helper `status_payload(uptime_seconds: float | None = None) -> dict[str, object]` in `src/main.py`.
- Add a `GET /status` FastAPI route returning `status_payload()` as JSON with fields:
  - `status`: `"ok"`
  - `service`: `"agent-factory-app"`
  - `version`: `APP_VERSION`
  - `env`: `APP_ENV` env var (default `"local"`)
  - `build_sha`: `BUILD_SHA` env var (default `"dev"`)
  - `uptime_seconds`: non-negative rounded float (`round(..., 2)`) computed from process start time when not explicitly passed.

**Acceptance Criteria:**
- `GET /status` returns HTTP `200` and valid JSON containing all six fields.
- `uptime_seconds` is always `>= 0`.
- Add deterministic unit test(s) in `tests/test_smoke.py` covering `status_payload()`.

---

## REQ-004: Add /flags environment-driven feature flags endpoint

**Business Context:**
Product and release owners want to toggle demo features per environment (`app-staging` vs `app-prod`) via Cloud Run environment variables without rebuilding the container.

**Functional Requirements:**
- Add a pure helper `feature_flags_payload(raw_flags: str | None = None) -> dict[str, dict[str, bool]]` in `src/main.py`.
- Parse the `FEATURE_FLAGS` env var (or passed `raw_flags`) formatted as comma-separated `key=value` pairs (e.g. `canary_ui=true,csv_export=false`):
  - Truthy values (case-insensitive): `true`, `1`, `yes`, `on` → `True`
  - Falsy values (case-insensitive): `false`, `0`, `no`, `off` → `False`
  - Ignore empty segments or malformed entries without `=`; trim whitespace and lowercase keys; return keys sorted alphabetically.
  - When unset or empty, return `{"flags": {}}`.
- Add a `GET /flags` FastAPI route returning `feature_flags_payload()`.

**Acceptance Criteria:**
- `GET /flags` returns HTTP `200` with `{"flags": {...}}`.
- Unit tests in `tests/test_smoke.py` verify empty/unset input, mixed truthy/falsy flags, whitespace/case normalization, and malformed entry handling.

---

## REQ-005: Add /items/export CSV export endpoint

**Business Context:**
Business stakeholders want to download a clean UTF-8 CSV snapshot of active operational check items directly from the app during demos and audits.

**Functional Requirements:**
- Add a pure helper `export_items_csv() -> str` in `src/main.py` using Python's standard-library `csv` and `io.StringIO` modules (no new dependencies).
- Include header row `id,name,status` followed by at least 3 deterministic operational items (e.g., `chk-001,readiness,pass`, `chk-002,version,pass`, `chk-003,canary_slo,pass`).
- Add a `GET /items/export` FastAPI route returning a `PlainTextResponse` / `Response` with media type `text/csv; charset=utf-8` and `Content-Disposition: attachment; filename="items-export.csv"`.

**Acceptance Criteria:**
- `GET /items/export` returns HTTP `200` with `text/csv` content type and valid RFC 4180 CSV.
- Unit tests in `tests/test_smoke.py` verify the CSV header (`id,name,status`), row count (`>= 3` data rows), and non-empty values.
