"""Agent Factory Control Tower Dashboard HTML (zero external CDN dependencies)."""

from __future__ import annotations

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Agent Factory Control Tower</title>
  <style>
    :root {
      --bg: #0b1120;
      --surface: #111827;
      --surface-2: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
      --purple: #a78bfa;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container { max-width: 1280px; margin: 0 auto; padding: 24px 20px 48px; }
    header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 24px;
    }
    .brand h1 { margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }
    .brand p { margin: 4px 0 0; color: var(--muted); font-size: 0.9rem; }
    .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    select, button, a.btn {
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 12px;
      font-size: 0.875rem;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    button:hover, a.btn:hover, select:hover { border-color: var(--accent); }
    button.primary { background: #0284c7; border-color: #0284c7; font-weight: 600; }
    button.primary:hover { background: #0369a1; }
    .quick-links {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 20px;
    }
    .pill-link {
      font-size: 0.8rem;
      padding: 6px 10px;
      border-radius: 999px;
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--accent);
      text-decoration: none;
    }
    .pill-link:hover { border-color: var(--accent); }
    .gates {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 10px;
      margin-bottom: 24px;
    }
    .gate {
      background: var(--surface);
      border: 1px solid var(--border);
      border-left: 3px solid var(--accent);
      border-radius: 10px;
      padding: 12px 14px;
    }
    .gate .g-num { font-size: 0.72rem; text-transform: uppercase; color: var(--accent); font-weight: 700; }
    .gate .g-title { font-weight: 600; font-size: 0.92rem; margin: 2px 0; }
    .gate .g-desc { font-size: 0.78rem; color: var(--muted); }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
    }
    .kpi .label { font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
    .kpi .value { font-size: 1.75rem; font-weight: 700; margin-top: 6px; }
    .kpi .sub { font-size: 0.8rem; color: var(--muted); margin-top: 4px; }
    .grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 16px;
      margin-bottom: 24px;
    }
    @media (max-width: 900px) { .grid-2 { grid-template-columns: 1fr; } }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px;
      margin-bottom: 20px;
    }
    .card h2 { margin: 0 0 12px; font-size: 1.05rem; display: flex; justify-content: space-between; align-items: center; }
    .bar-row { margin-bottom: 10px; }
    .bar-meta { display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 4px; }
    .bar-track { height: 8px; background: var(--surface-2); border-radius: 999px; overflow: hidden; }
    .bar-fill { height: 100%; background: var(--accent); border-radius: 999px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
    th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--muted); font-weight: 600; font-size: 0.75rem; text-transform: uppercase; }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 600;
      margin: 2px 4px 2px 0;
      background: var(--surface-2);
      border: 1px solid var(--border);
    }
    .status-COMPLETED { color: var(--green); border-color: rgba(34,197,94,0.4); background: rgba(34,197,94,0.12); }
    .status-IN_PROGRESS { color: var(--amber); border-color: rgba(245,158,11,0.4); background: rgba(245,158,11,0.12); }
    .status-FAILED { color: var(--red); border-color: rgba(239,68,68,0.4); background: rgba(239,68,68,0.12); }
    .agent-chip { color: var(--purple); border-color: rgba(167,139,250,0.35); background: rgba(167,139,250,0.1); }
    .banner {
      padding: 10px 14px;
      border-radius: 8px;
      margin-bottom: 16px;
      font-size: 0.85rem;
      border: 1px solid var(--border);
      background: var(--surface-2);
    }
    .banner.error { border-color: var(--red); color: #fecaca; background: rgba(239,68,68,0.12); }
    .banner.ok { border-color: var(--green); color: #bbf7d0; background: rgba(34,197,94,0.12); }
    .muted { color: var(--muted); font-size: 0.82rem; }
    pre.cve-box {
      margin: 10px 0 0;
      padding: 10px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 0.78rem;
      overflow-x: auto;
      white-space: pre-wrap;
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>Agent Factory Control Tower</h1>
        <p id="subtitle">zy-af-factory-prod · Vertex AI Agent Engine (Hybrid Neon + EGM) · IAP Protected</p>
      </div>
      <div class="controls">
        <label for="repo-select" class="muted">Repo:</label>
        <select id="repo-select">
          <option value="app" selected>app</option>
          <option value="agent-factory">agent-factory</option>
          <option value="sandbox">sandbox</option>
        </select>
        <button id="refresh-btn" class="primary" type="button">Refresh Now</button>
        <button id="codemender-btn" type="button">Dry-Run CodeMender</button>
      </div>
    </header>

    <div class="quick-links">
      <a class="pill-link" href="https://agent-factory-ssm-318718856826.us-central1.sourcemanager.dev" target="_blank" rel="noopener">SSM Web UI</a>
      <a class="pill-link" href="https://zy-af-app-staging.cloud.run/" target="_blank" rel="noopener">Staging App</a>
      <a class="pill-link" href="https://zy-af-app-prod.cloud.run/" target="_blank" rel="noopener">Prod App</a>
      <a class="pill-link" href="https://console.cloud.google.com/vertex-ai/agents/agent-engines/locations/us-central1/agent-engines/3185180457184526336?project=zy-af-factory-prod" target="_blank" rel="noopener">Agent Engine Traces</a>
      <a class="pill-link" href="https://console.cloud.google.com/cloud-build/builds;region=us-central1?project=zy-af-source-ci" target="_blank" rel="noopener">Cloud Build CI</a>
      <a class="pill-link" href="/docs" target="_blank" rel="noopener">Dispatcher API Docs</a>
    </div>

    <div id="status-banner" class="banner" hidden></div>

    <section class="gates" aria-label="Four Human Gates">
      <div class="gate">
        <div class="g-num">Human Gate 1</div>
        <div class="g-title">BRD Native Approval</div>
        <div class="g-desc">Google Docs Approval → brd-converter → SSM REQ issues</div>
      </div>
      <div class="gate">
        <div class="g-num">Human Gate 2</div>
        <div class="g-title">agent-ready Label</div>
        <div class="g-desc">Maintainer allowlist + Firestore atomic lease → EGM pipeline</div>
      </div>
      <div class="gate">
        <div class="g-num">Human Gate 3</div>
        <div class="g-title">CODEOWNERS PR Merge</div>
        <div class="g-desc">Sync app-pr-verify + preview E2E; no self-approval</div>
      </div>
      <div class="gate">
        <div class="g-num">Human Gate 4</div>
        <div class="g-title">Cloud Deploy Prod</div>
        <div class="g-desc">BinAuthZ + verification-agent SLO check → manual promotion</div>
      </div>
    </section>

    <section class="kpi-grid" aria-label="SDLC KPIs">
      <div class="kpi">
        <div class="label">Total Agent Runs</div>
        <div class="value" id="kpi-total-runs">-</div>
        <div class="sub" id="kpi-runs-breakdown">Loading...</div>
      </div>
      <div class="kpi">
        <div class="label">Run Completion Rate</div>
        <div class="value" id="kpi-completion">-</div>
        <div class="sub">Finished runs succeeded</div>
      </div>
      <div class="kpi">
        <div class="label">Avg Run Cycle Time</div>
        <div class="value" id="kpi-duration">-</div>
        <div class="sub">Lease acquire → complete</div>
      </div>
      <div class="kpi">
        <div class="label">PR Merge Rate</div>
        <div class="value" id="kpi-merge-rate">-</div>
        <div class="sub" id="kpi-pr-breakdown">-</div>
      </div>
      <div class="kpi">
        <div class="label">Agent-Authored PRs</div>
        <div class="value" id="kpi-agent-prs">-</div>
        <div class="sub">Scoped agent/* branches</div>
      </div>
      <div class="kpi">
        <div class="label">CodeMender CVE PRs</div>
        <div class="value" id="kpi-sec-prs">-</div>
        <div class="sub">Scoped agent/sec-* branches</div>
      </div>
    </section>

    <div class="grid-2">
      <section class="card">
        <h2>Runs by Trigger <span class="muted" id="last-updated"></span></h2>
        <div id="trigger-bars" class="muted">Loading...</div>
      </section>
      <section class="card">
        <h2>Runtime &amp; CodeMender Status</h2>
        <div id="runtime-info" class="muted">Loading...</div>
        <pre id="codemender-output" class="cve-box" hidden></pre>
      </section>
    </div>

    <section class="card">
      <h2>Recent Agent Runs &amp; Firestore Leases <span class="muted" id="lease-count"></span></h2>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Lease ID</th>
              <th>Run ID</th>
              <th>Status</th>
              <th>Trigger</th>
              <th>Agents Invoked</th>
              <th>Tools</th>
            </tr>
          </thead>
          <tbody id="leases-tbody">
            <tr><td colspan="6" class="muted">Loading leases...</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>

  <script>
    "use strict";

    function setBanner(text, kind) {
      const el = document.getElementById("status-banner");
      if (!text) { el.hidden = true; return; }
      el.textContent = text;
      el.className = "banner " + (kind || "");
      el.hidden = false;
    }

    function pct(val) {
      if (val === null || val === undefined) return "N/A";
      return Math.round(val * 1000) / 10 + "%";
    }

    function fmtDuration(sec) {
      if (sec === null || sec === undefined) return "N/A";
      if (sec < 60) return Math.round(sec) + "s";
      const m = Math.floor(sec / 60);
      const s = Math.round(sec % 60);
      return m + "m " + s + "s";
    }

    function renderTriggerBars(byTrigger) {
      const root = document.getElementById("trigger-bars");
      root.replaceChildren();
      const entries = Object.entries(byTrigger || {});
      if (!entries.length) {
        const p = document.createElement("div");
        p.className = "muted";
        p.textContent = "No runs recorded for this repository yet.";
        root.appendChild(p);
        return;
      }
      const total = entries.reduce((acc, [, n]) => acc + n, 0) || 1;
      for (const [name, count] of entries.sort((a, b) => b[1] - a[1])) {
        const row = document.createElement("div");
        row.className = "bar-row";
        const meta = document.createElement("div");
        meta.className = "bar-meta";
        const left = document.createElement("span");
        left.textContent = name;
        const right = document.createElement("span");
        right.textContent = count + " (" + Math.round((count / total) * 100) + "%)";
        meta.append(left, right);
        const track = document.createElement("div");
        track.className = "bar-track";
        const fill = document.createElement("div");
        fill.className = "bar-fill";
        fill.style.width = Math.max(4, Math.round((count / total) * 100)) + "%";
        track.appendChild(fill);
        row.append(meta, track);
        root.appendChild(row);
      }
    }

    function renderLeases(leases, repo) {
      const tbody = document.getElementById("leases-tbody");
      tbody.replaceChildren();
      const filtered = (leases || []).filter((l) => !repo || (l.id || "").startsWith(repo + "__"));
      document.getElementById("lease-count").textContent = filtered.length + " lease(s)";
      if (!filtered.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 6;
        td.className = "muted";
        td.textContent = "No leases found for repository " + repo + ".";
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }
      for (const item of filtered) {
        const tr = document.createElement("tr");
        const tdId = document.createElement("td");
        tdId.textContent = item.id || "-";
        const tdRun = document.createElement("td");
        tdRun.textContent = item.run_id || "-";

        const tdStatus = document.createElement("td");
        const stBadge = document.createElement("span");
        const st = item.status || "UNKNOWN";
        stBadge.className = "badge status-" + st;
        stBadge.textContent = st;
        tdStatus.appendChild(stBadge);

        const tdTrig = document.createElement("td");
        tdTrig.textContent = item.trigger || "-";

        const tdAgents = document.createElement("td");
        const agents = item.agents_invoked || [];
        if (!agents.length) {
          tdAgents.textContent = "-";
        } else {
          for (const a of agents) {
            const chip = document.createElement("span");
            chip.className = "badge agent-chip";
            chip.textContent = a;
            tdAgents.appendChild(chip);
          }
        }

        const tdTools = document.createElement("td");
        const tools = item.tools_invoked || [];
        tdTools.textContent = tools.length + " tool(s)";
        tdTools.title = tools.join(", ");

        tr.append(tdId, tdRun, tdStatus, tdTrig, tdAgents, tdTools);
        tbody.appendChild(tr);
      }
    }

    async function loadDashboard() {
      const repo = document.getElementById("repo-select").value;
      setBanner("", "");
      try {
        const [metricsRes, leasesRes, readyRes] = await Promise.all([
          fetch("/metrics?repository=" + encodeURIComponent(repo)),
          fetch("/leases"),
          fetch("/readyz"),
        ]);
        if (!metricsRes.ok) throw new Error("Metrics HTTP " + metricsRes.status);
        const metrics = await metricsRes.json();
        const leasesData = leasesRes.ok ? await leasesRes.json() : { leases: [] };
        const ready = readyRes.ok ? await readyRes.json() : {};

        const runs = metrics.runs || {};
        const prs = metrics.pull_requests || {};
        document.getElementById("kpi-total-runs").textContent = String(runs.total ?? 0);
        document.getElementById("kpi-runs-breakdown").textContent =
          (runs.completed ?? 0) + " ok · " + (runs.in_progress ?? 0) + " active · " + (runs.failed ?? 0) + " failed";
        document.getElementById("kpi-completion").textContent = pct(runs.completion_rate);
        document.getElementById("kpi-duration").textContent = fmtDuration(runs.avg_duration_seconds);
        document.getElementById("kpi-merge-rate").textContent = pct(prs.merge_rate);
        document.getElementById("kpi-pr-breakdown").textContent =
          (prs.merged ?? 0) + " merged · " + (prs.open ?? 0) + " open of " + (prs.total ?? 0);
        document.getElementById("kpi-agent-prs").textContent = String(prs.agent_authored ?? 0);
        document.getElementById("kpi-sec-prs").textContent = String(prs.codemender_security ?? 0);
        document.getElementById("last-updated").textContent = "Updated " + new Date().toLocaleTimeString();

        renderTriggerBars(runs.by_trigger);
        renderLeases(leasesData.leases, repo);

        const rt = document.getElementById("runtime-info");
        rt.replaceChildren();
        const lines = [
          "Project: " + (ready.project || "zy-af-factory-prod"),
          "Agent Engine: " + (ready.agent_engine_resource || "not configured"),
          "Lease TTL: " + (ready.lease_ttl_seconds || 1800) + "s · Maintainers: " + (ready.maintainers_count || 1),
        ];
        for (const line of lines) {
          const div = document.createElement("div");
          div.textContent = line;
          rt.appendChild(div);
        }
      } catch (err) {
        setBanner("Failed to load dashboard data: " + err.message, "error");
      }
    }

    async function runCodeMenderDryRun() {
      const repo = document.getElementById("repo-select").value;
      const box = document.getElementById("codemender-output");
      box.hidden = false;
      box.textContent = "Running CodeMender Artifact Analysis pre-check for " + repo + "...";
      try {
        const res = await fetch("/codemender", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ repository: repo, trigger: "manual", min_severity: "HIGH", dry_run: true }),
        });
        const data = await res.json();
        box.textContent = JSON.stringify(data, null, 2);
        setBanner("CodeMender dry-run status: " + (data.status || res.status), "ok");
      } catch (err) {
        box.textContent = "Error: " + err.message;
        setBanner("CodeMender dry-run failed: " + err.message, "error");
      }
    }

    document.getElementById("refresh-btn").addEventListener("click", loadDashboard);
    document.getElementById("repo-select").addEventListener("change", loadDashboard);
    document.getElementById("codemender-btn").addEventListener("click", runCodeMenderDryRun);
    loadDashboard();
    setInterval(loadDashboard, 30000);
  </script>
</body>
</html>
"""
