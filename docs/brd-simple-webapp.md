# Business Requirements Document (BRD): Team Task Board Web App

- **Document ID:** `BRD-WEBAPP-001`
- **Target Repository:** `zy-af-source-ci/us-central1/app`
- **App Type:** `traditional` (`.agents/app.yaml`)
- **Owner:** Engineering / Product
- **Approval Gate:** Google Docs Native Approval (`approval_state: APPROVED`)

---

## Overview

Build a lightweight, containerized **Team Task Board** web application deployed on Cloud Run. Users can view, create, update status (`todo`, `in_progress`, `done`), and delete team tasks through a clean web UI backed by a JSON REST API.

### Non-Functional & Delivery Guardrails
- Containerized Python (FastAPI) or Node.js web service listening on `$PORT` (default `8080`).
- Every requirement below must ship via a scoped `agent/<issue>-<slug>` branch with `Fixes: #<N>` in the PR body.
- Must pass `make test` (unit/API tests) and `make e2e BASE_URL=$PREVIEW_URL` against the 0%-traffic Cloud Run preview revision before human `CODEOWNERS` merge.

---

## REQ-001: Health Check & App Shell Endpoint

### Business Requirement
Provide a reliable health endpoint for Cloud Run readiness/liveness probes and serve the root HTML shell for the Team Task Board web application.

### Functional Specification
- `GET /healthz` returns HTTP `200` with JSON `{"status": "ok", "service": "task-board"}`.
- `GET /` returns HTTP `200` (`text/html`) rendering the Team Task Board page with a clean header, task creation form, and status columns (`To Do`, `In Progress`, `Done`).

### Acceptance Criteria
- [ ] `GET /healthz` responds in < 100ms with HTTP `200` and exact JSON schema.
- [ ] `GET /` renders valid HTML without console errors and loads static assets cleanly.
- [ ] Unit tests in `tests/` cover both endpoints and pass under `make test`.

---

## REQ-002: Task CRUD REST API

### Business Requirement
Expose a deterministic JSON REST API so the web UI (and E2E tests) can create, list, filter, update, and delete tasks.

### Functional Specification
- `GET /api/tasks` returns HTTP `200` with a JSON array of tasks (supports optional `?status=todo|in_progress|done` filter).
- `POST /api/tasks` accepts `{"title": string, "description": string?, "status": "todo"|"in_progress"|"done"?}`:
  - Validates non-empty `title` (1–120 chars); returns HTTP `422` on invalid input.
  - Defaults `status` to `"todo"` and returns HTTP `201` with the created task (`id`, `title`, `description`, `status`, `created_at`).
- `PATCH /api/tasks/{task_id}` updates `title`, `description`, and/or `status`; returns HTTP `200` with updated task or `404` if not found.
- `DELETE /api/tasks/{task_id}` deletes the task and returns HTTP `204` (or `404` if not found).

### Acceptance Criteria
- [ ] Full create → list → filter → patch → delete lifecycle works via API.
- [ ] Invalid status values or empty titles return HTTP `422`.
- [ ] Unknown `task_id` returns HTTP `404`.
- [ ] Deterministic unit/API tests cover happy paths and error cases (`make test`).

---

## REQ-003: Interactive Web UI & Preview E2E Verification

### Business Requirement
Connect the frontend page to the Task CRUD API so users can manage tasks directly in the browser without page reloads, and verify the deployed preview revision end-to-end.

### Functional Specification
- Submitting the "Add Task" form calls `POST /api/tasks` and renders the new card in the matching column.
- Clicking a status button on a task card calls `PATCH /api/tasks/{id}` and moves the card between `To Do`, `In Progress`, and `Done`.
- Clicking "Delete" calls `DELETE /api/tasks/{id}` and removes the card from the board.
- Display clear inline error banners if an API request fails.

### Acceptance Criteria
- [ ] Adding, moving, and deleting a task works interactively in the browser and persists across page reload.
- [ ] `make e2e BASE_URL=$PREVIEW_URL` verifies `/healthz`, `/`, and the full API CRUD flow against the 0%-traffic Cloud Run preview revision.
- [ ] No hardcoded secrets or external third-party CDN dependencies required for core functionality.

---

## REQ-004: Live Task Search Filter & Column Count Badges

### Business Requirement
Give users instant visual feedback on workload distribution and fast client-side task filtering directly in the Team Task Board UI without adding backend latency or external dependencies.

### Functional Specification
- **Column Count Badges**: Display a live numeric count badge (`span.column-count`) next to each column heading (`To Do`, `In Progress`, `Done`) showing the number of visible tasks in that column, updated automatically on initial load, task creation, status change, deletion, and search filtering.
- **Live Search Input**: Add a search bar (`<input id="task-search" type="search" placeholder="Filter tasks by title or description...">`) above the board columns that filters rendered task cards client-side (case-insensitive substring match against task `title` and `description`) in real time as the user types.
- **Empty Filter State**: When a column has zero matching tasks, display a subtle empty-state message (`No tasks`) inside the column without breaking layout or throwing console errors.
- **Security & Compatibility**: Use strict DOM construction (`document.createElement` / `textContent`, zero `innerHTML`) and preserve all existing endpoints (`/`, `/healthz`, `/readyz`, `/version`, `/api/tasks`, `/static/*`) and CSP headers.

### Acceptance Criteria
- [ ] Each of the three columns (`To Do`, `In Progress`, `Done`) renders a live count badge that reflects the current visible card count after add, move, delete, and search.
- [ ] Typing into `#task-search` immediately filters visible cards by title or description (case-insensitive) and clearing the input restores all cards.
- [ ] Unit tests in `tests/` verify `#task-search`, `.column-count` markup, and JS/CSS assets under `make test`, and all existing tests continue to pass.
