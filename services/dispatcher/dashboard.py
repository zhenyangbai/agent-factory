"""Agent Factory Control Tower Dashboard HTML — styled after the Figma architecture diagram."""

from __future__ import annotations

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Agent Factory on Google Cloud — Control Tower</title>
  <style>
    :root {
      --canvas: #f8fafc;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --subtle: #64748b;
      --border: #e2e8f0;
      --pill-bg: #f1f5f9;
      --pill-text: #334155;
      --blue: #2563eb;
      --blue-soft: #eff6ff;
      --blue-border: #93c5fd;
      --purple: #7c3aed;
      --purple-soft: #f5f3ff;
      --purple-border: #c4b5fd;
      --sky: #0284c7;
      --sky-soft: #f0f9ff;
      --sky-border: #7dd3fc;
      --teal: #0d9488;
      --teal-soft: #f0fdfa;
      --teal-border: #5eead4;
      --emerald: #059669;
      --emerald-soft: #ecfdf5;
      --emerald-border: #6ee7b7;
      --amber: #d97706;
      --amber-soft: #fffbeb;
      --amber-border: #f59e0b;
      --red: #dc2626;
      --navy: #0f172a;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--canvas);
      color: var(--text);
      line-height: 1.5;
    }
    .page { max-width: 1360px; margin: 0 auto; padding: 28px 24px 64px; }

    /* Top Header (matches Figma title banner) */
    .hero {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-start;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 24px;
    }
    .hero h1 {
      margin: 0;
      font-size: 1.75rem;
      font-weight: 800;
      letter-spacing: -0.025em;
      color: var(--text);
    }
    .hero p {
      margin: 4px 0 0;
      color: var(--muted);
      font-size: 0.94rem;
    }
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 8px 12px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    select, button {
      font-family: inherit;
      font-size: 0.85rem;
      border-radius: 8px;
      padding: 7px 12px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--text);
      cursor: pointer;
    }
    select:hover, button:hover { border-color: var(--blue); }
    button.primary {
      background: var(--blue);
      color: #ffffff;
      border-color: var(--blue);
      font-weight: 600;
    }
    button.primary:hover { background: #1d4ed8; }
    button.sec {
      background: var(--purple-soft);
      color: var(--purple);
      border-color: var(--purple-border);
      font-weight: 600;
    }
    button.sec:hover { background: #ede9fe; }

    /* Top-Level Tab Navigation */
    .tab-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 18px;
      padding: 6px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
      width: fit-content;
    }
    .tab-btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 9px 16px;
      border-radius: 10px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--muted);
      font-size: 0.88rem;
      font-weight: 700;
      cursor: pointer;
      transition: background 0.15s, color 0.15s, border-color 0.15s;
    }
    .tab-btn:hover {
      background: var(--pill-bg);
      color: var(--text);
      border-color: transparent;
    }
    .tab-btn.active {
      background: var(--blue);
      color: #ffffff;
      border-color: var(--blue);
      box-shadow: 0 2px 6px rgba(37, 99, 235, 0.22);
    }
    .tab-pill {
      font-size: 0.72rem;
      font-weight: 700;
      padding: 1px 7px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.08);
      color: inherit;
    }
    .tab-btn.active .tab-pill {
      background: rgba(255, 255, 255, 0.22);
      color: #ffffff;
    }
    .tab-panel[hidden] { display: none; }

    /* Quick Nav Links */
    .quick-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 22px;
    }
    .nav-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 999px;
      background: var(--card);
      border: 1px solid var(--border);
      color: var(--text);
      font-size: 0.82rem;
      font-weight: 500;
      text-decoration: none;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .nav-pill:hover { border-color: var(--blue); color: var(--blue); }
    .dot { width: 8px; height: 8px; border-radius: 999px; display: inline-block; }
    .dot-green { background: var(--emerald); }
    .dot-teal { background: var(--teal); }
    .dot-purple { background: var(--purple); }
    .dot-sky { background: var(--sky); }

    /* Section Headings */
    .section-head {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
      margin: 28px 0 12px;
    }
    .section-head h2 {
      margin: 0;
      font-size: 1.1rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .section-head span { font-size: 0.82rem; color: var(--subtle); }

    /* Live KPI Cards */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .kpi {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px 18px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .kpi .k-label {
      font-size: 0.74rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--subtle);
    }
    .kpi .k-val {
      font-size: 1.85rem;
      font-weight: 800;
      letter-spacing: -0.02em;
      margin-top: 6px;
      color: var(--text);
    }
    .kpi .k-sub { font-size: 0.8rem; color: var(--muted); margin-top: 4px; }

    /* Architecture Diagram Card */
    .arch-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px;
      box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
      margin-bottom: 24px;
    }
    .arch-frame {
      border: 1px solid var(--border);
      border-radius: 12px;
      overflow: hidden;
      background: #ffffff;
    }
    .arch-frame img {
      display: block;
      width: 100%;
      height: auto;
    }

    /* Dashed GCP Project Zones (matching Figma zone colors) */
    .zones-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
      gap: 16px;
      margin-bottom: 24px;
    }
    .zone {
      border-radius: 16px;
      padding: 16px;
      border: 1.5px dashed var(--border);
      background: var(--card);
    }
    .zone-prod-factory { background: var(--purple-soft); border-color: var(--purple-border); }
    .zone-source-ci { background: var(--sky-soft); border-color: var(--sky-border); }
    .zone-staging { background: var(--teal-soft); border-color: var(--teal-border); }
    .zone-prod-app { background: var(--emerald-soft); border-color: var(--emerald-border); }
    .zone-dev { background: #f8fafc; border-color: #94a3b8; }
    .zone-workspace { background: var(--blue-soft); border-color: var(--blue-border); }

    .zone-tag {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 0.72rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      padding: 4px 10px;
      border-radius: 6px;
      margin-bottom: 10px;
      background: #ffffff;
      border: 1px solid var(--border);
      color: var(--text);
    }
    .zone-purpose { font-size: 0.85rem; color: var(--muted); margin: 0 0 12px; }
    .svc-list { display: flex; flex-direction: column; gap: 10px; }
    .svc-item {
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .svc-top {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      margin-bottom: 4px;
    }
    .svc-name { font-weight: 700; font-size: 0.92rem; color: var(--text); }
    .svc-desc { font-size: 0.82rem; color: var(--muted); margin: 4px 0 8px; }
    .svc-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
    .mono-pill {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.74rem;
      padding: 2px 8px;
      border-radius: 6px;
      background: var(--pill-bg);
      color: var(--pill-text);
      text-decoration: none;
      border: 1px solid #e2e8f0;
    }
    a.mono-pill:hover { border-color: var(--blue); color: var(--blue); }
    .iap-pill {
      font-size: 0.7rem;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      background: #dcfce7;
      color: #166534;
      border: 1px solid #86efac;
    }
    .iam-pill {
      font-size: 0.7rem;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      background: #e0f2fe;
      color: #075985;
      border: 1px solid #7dd3fc;
    }
    .hard-boundary {
      margin-top: 12px;
      background: #065f46;
      color: #ecfdf5;
      font-size: 0.76rem;
      font-weight: 700;
      padding: 8px 12px;
      border-radius: 8px;
      text-align: center;
    }

    /* Telemetry & Leases */
    .grid-2 {
      display: grid;
      grid-template-columns: 1.1fr 0.9fr;
      gap: 16px;
      margin-bottom: 20px;
    }
    @media (max-width: 960px) { .grid-2 { grid-template-columns: 1fr; } }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px 20px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
      margin-bottom: 20px;
    }
    .card h3 { margin: 0 0 12px; font-size: 1rem; display: flex; justify-content: space-between; align-items: center; }

    /* Dark Navy Guardrails Box (matches Figma bottom-right card) */
    .guardrails-card {
      background: var(--navy);
      color: #f8fafc;
      border-radius: 14px;
      padding: 18px 20px;
      margin-bottom: 20px;
    }
    .guardrails-card h3 {
      margin: 0 0 10px;
      font-size: 0.85rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #38bdf8;
    }
    .guardrails-card ol { margin: 0; padding-left: 18px; font-size: 0.83rem; color: #cbd5e1; }
    .guardrails-card li { margin-bottom: 8px; }
    .guardrails-card strong { color: #ffffff; }

    .bar-row { margin-bottom: 10px; }
    .bar-meta { display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 4px; color: var(--muted); }
    .bar-track { height: 8px; background: #f1f5f9; border-radius: 999px; overflow: hidden; }
    .bar-fill { height: 100%; background: var(--blue); border-radius: 999px; }

    table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
    th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--subtle); font-weight: 700; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.04em; }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
      margin: 2px 4px 2px 0;
      border: 1px solid var(--border);
      background: var(--pill-bg);
      color: var(--pill-text);
    }
    .status-COMPLETED { color: #166534; border-color: #86efac; background: #dcfce7; }
    .status-IN_PROGRESS { color: #92400e; border-color: #fcd34d; background: #fef3c7; }
    .status-TIMED_OUT { color: #9a3412; border-color: #fdba74; background: #ffedd5; }
    .status-FAILED { color: #991b1b; border-color: #fca5a5; background: #fee2e2; }
    .nowrap { white-space: nowrap; }
    .agent-flow {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-start;
      gap: 6px;
    }
    .flow-arrow { color: #94a3b8; font-size: 0.78rem; font-weight: 700; margin-top: 8px; user-select: none; }
    .flow-arrow.arrow-active { color: #d97706; }
    .flow-arrow.arrow-pending { color: #cbd5e1; }
    .agent-node {
      appearance: none;
      font-family: inherit;
      text-align: left;
      cursor: pointer;
      display: inline-flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 5px;
      padding: 6px 8px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #ffffff;
      max-width: 240px;
      transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.12s ease, opacity 0.15s ease;
    }
    .agent-node:hover {
      border-color: #93c5fd;
      box-shadow: 0 2px 6px rgba(37, 99, 235, 0.1);
      transform: translateY(-1px);
    }
    .agent-node:focus-visible {
      outline: 2px solid var(--blue);
      outline-offset: 2px;
    }
    .agent-node.node-running {
      border-color: #f59e0b;
      background: #fffdf5;
      box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.22);
      animation: node-glow 1.8s ease-in-out infinite;
    }
    .agent-node.node-running .step-dot {
      animation: pulse-live 1.1s ease-in-out infinite;
    }
    .agent-node.node-failed {
      border-color: #fca5a5;
      background: #fef2f2;
    }
    .agent-node.node-pending {
      border-style: dashed;
      border-color: #cbd5e1;
      background: #f8fafc;
      opacity: 0.58;
    }
    .agent-node.node-pending:hover {
      opacity: 0.88;
    }
    .agent-node.node-selected {
      border-color: var(--blue);
      box-shadow: 0 0 0 2.5px rgba(37, 99, 235, 0.24);
      opacity: 1;
    }
    @keyframes node-glow {
      0%, 100% { box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.28); }
      50% { box-shadow: 0 0 0 5px rgba(245, 158, 11, 0.12); }
    }
    .node-head-row {
      display: flex;
      align-items: center;
      gap: 5px;
      width: 100%;
    }
    .node-live-badge {
      font-size: 0.6rem;
      font-weight: 800;
      letter-spacing: 0.04em;
      padding: 1px 5px;
      border-radius: 999px;
      background: #f59e0b;
      color: #ffffff;
      text-transform: uppercase;
    }
    .node-state-icon {
      font-size: 0.7rem;
      font-weight: 800;
      line-height: 1;
    }
    .node-state-icon.state-done { color: #16a34a; }
    .node-state-icon.state-failed { color: #dc2626; }
    .node-state-icon.state-pending { color: #94a3b8; }
    .node-live-action {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.66rem;
      color: #b45309;
      background: #fef3c7;
      border-radius: 5px;
      padding: 2px 6px;
      max-width: 220px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .agent-step {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.73rem;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--pill-bg);
      color: var(--text);
      white-space: nowrap;
    }
    .step-dot { width: 6px; height: 6px; border-radius: 999px; display: inline-block; }
    .a-router { background: #f1f5f9; border-color: #cbd5e1; color: #334155; }
    .a-router .step-dot { background: #64748b; }
    .a-carbon { background: #f5f3ff; border-color: #ddd6fe; color: #5b21b6; }
    .a-carbon .step-dot { background: #7c3aed; }
    .a-goldfish { background: #fffbeb; border-color: #fde68a; color: #92400e; }
    .a-goldfish .step-dot { background: #d97706; }
    .a-refiner { background: #eef2ff; border-color: #c7d2fe; color: #3730a3; }
    .a-refiner .step-dot { background: #4f46e5; }
    .a-neon { background: #f0f9ff; border-color: #bae6fd; color: #075985; }
    .a-neon .step-dot { background: #0284c7; }
    .a-tester { background: #f0fdfa; border-color: #99f6e4; color: #115e59; }
    .a-tester .step-dot { background: #0d9488; }
    .a-sec { background: #fef2f2; border-color: #fecaca; color: #991b1b; }
    .a-sec .step-dot { background: #dc2626; }
    .node-tools {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 3px;
      padding-left: 2px;
      width: 100%;
    }
    .tool-chip {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.67rem;
      padding: 1px 6px;
      border-radius: 5px;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      color: #334155;
      word-break: break-all;
    }
    .tool-chip.tool-write { background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8; font-weight: 600; }
    .tool-chip.tool-gate { background: #ecfdf5; border-color: #a7f3d0; color: #047857; font-weight: 600; }
    .tool-chip.tool-running {
      background: #fef3c7;
      border-color: #f59e0b;
      color: #92400e;
      font-weight: 700;
      box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.2);
    }
    .stage-inspector {
      margin-top: 8px;
      padding: 10px 12px;
      border-radius: 10px;
      border: 1.5px solid var(--blue-border);
      background: #f8fafc;
      box-shadow: 0 2px 8px rgba(37, 99, 235, 0.06);
    }
    .stage-inspector-head {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .stage-inspector-title {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .stage-state-pill {
      font-size: 0.66rem;
      font-weight: 700;
      padding: 1px 7px;
      border-radius: 999px;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }
    .stage-state-pill.st-running { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
    .stage-state-pill.st-done { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
    .stage-state-pill.st-failed { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
    .stage-state-pill.st-pending { background: #f1f5f9; color: #64748b; border: 1px solid #cbd5e1; }
    .stage-inspector-meta {
      font-size: 0.72rem;
      color: var(--subtle);
    }
    .stage-close-btn {
      appearance: none;
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 6px;
      color: var(--muted);
      font-size: 0.74rem;
      font-weight: 700;
      padding: 2px 8px;
      cursor: pointer;
    }
    .stage-close-btn:hover { background: #f1f5f9; color: var(--text); }
    .stage-inspector-desc {
      font-size: 0.76rem;
      color: var(--muted);
      margin: 5px 0 6px;
    }
    .stage-inspector-tools {
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
      margin-bottom: 6px;
    }
    .stage-empty-log {
      font-size: 0.74rem;
      color: var(--subtle);
      background: #ffffff;
      border: 1px dashed var(--border);
      border-radius: 7px;
      padding: 8px 10px;
      margin-top: 4px;
    }
    .flow-hint {
      font-size: 0.68rem;
      color: var(--subtle);
      margin-top: 4px;
    }
    .run-title { font-weight: 700; color: var(--text); font-size: 0.84rem; margin-bottom: 2px; line-height: 1.3; }
    .run-title a { color: var(--blue); text-decoration: none; }
    .run-title a:hover { text-decoration: underline; }
    .run-sub { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 0.72rem; color: var(--subtle); }
    .time-main { font-size: 0.8rem; font-weight: 600; color: var(--text); white-space: nowrap; }
    .time-sub { font-size: 0.72rem; color: var(--subtle); white-space: nowrap; margin-top: 2px; }
    .live-activity {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      margin-top: 6px;
      padding: 4px 9px;
      border-radius: 8px;
      background: #fffbeb;
      border: 1px solid #fde68a;
      color: #92400e;
      font-size: 0.75rem;
      font-weight: 600;
      max-width: 100%;
    }
    .pulse-dot {
      width: 7px;
      height: 7px;
      border-radius: 999px;
      background: #d97706;
      flex: 0 0 7px;
      animation: pulse-live 1.4s ease-in-out infinite;
    }
    @keyframes pulse-live {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.35; transform: scale(0.8); }
    }
    details.log-drawer {
      margin-top: 8px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #f8fafc;
      padding: 4px 8px;
    }
    details.log-drawer summary {
      cursor: pointer;
      font-size: 0.74rem;
      font-weight: 700;
      color: var(--muted);
      user-select: none;
    }
    pre.live-log-box {
      margin: 6px 0 4px;
      padding: 8px 10px;
      background: #0f172a;
      color: #e2e8f0;
      border-radius: 7px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.7rem;
      line-height: 1.45;
      max-height: 220px;
      overflow-y: auto;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .run-summary-box {
      margin: 6px 0 4px;
      padding: 8px 10px;
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 7px;
      font-size: 0.76rem;
      color: var(--muted);
      max-height: 160px;
      overflow-y: auto;
      white-space: pre-wrap;
    }

    .banner {
      padding: 10px 14px;
      border-radius: 10px;
      margin-bottom: 16px;
      font-size: 0.85rem;
      border: 1px solid var(--border);
      background: #ffffff;
    }
    .banner.error { border-color: #fca5a5; color: #991b1b; background: #fef2f2; }
    .banner.ok { border-color: #86efac; color: #166534; background: #f0fdf4; }

    /* Agent & MCP Roster Cards with Custom Icons */
    .roster-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .agent-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      display: flex;
      gap: 14px;
      align-items: flex-start;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .agent-icon {
      flex: 0 0 42px;
      height: 42px;
      border-radius: 11px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .ic-blue { background: #eff6ff; color: #2563eb; border: 1px solid #bfdbfe; }
    .ic-purple { background: #f5f3ff; color: #7c3aed; border: 1px solid #ddd6fe; }
    .ic-amber { background: #fffbeb; color: #d97706; border: 1px solid #fde68a; }
    .ic-sky { background: #f0f9ff; color: #0284c7; border: 1px solid #bae6fd; }
    .ic-teal { background: #f0fdfa; color: #0d9488; border: 1px solid #99f6e4; }
    .ic-red { background: #fef2f2; color: #dc2626; border: 1px solid #fecaca; }
    .ic-emerald { background: #ecfdf5; color: #059669; border: 1px solid #a7f3d0; }
    .ic-slate { background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; }
    .agent-body { flex: 1; min-width: 0; }
    .agent-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; margin-bottom: 4px; }
    .agent-name { font-weight: 700; font-size: 0.94rem; color: var(--text); }
    .agent-role { font-size: 0.82rem; color: var(--muted); margin: 0 0 8px; }
    .agent-guard { font-size: 0.75rem; color: var(--subtle); background: var(--pill-bg); padding: 4px 8px; border-radius: 6px; display: inline-block; }
    .agent-links { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; font-size: 0.76rem; font-weight: 600; }
    .agent-links a { color: var(--blue); text-decoration: none; }
    .agent-links a:hover { text-decoration: underline; }

    /* Interactive BRD Upload & Demo Panel */
    .demo-card {
      background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
      border: 1.5px solid var(--blue-border);
      border-radius: 16px;
      padding: 20px;
      margin-bottom: 24px;
      box-shadow: 0 2px 8px rgba(37, 99, 235, 0.06);
    }
    .demo-grid { display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 18px; align-items: start; }
    @media (max-width: 900px) { .demo-grid { grid-template-columns: 1fr; } }
    .form-row { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 10px; align-items: center; }
    .form-row input[type="text"], .form-row input[type="email"] {
      flex: 1;
      min-width: 150px;
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: 8px;
      font-family: inherit;
      font-size: 0.85rem;
    }
    .drop-zone {
      border: 1.5px dashed var(--blue-border);
      border-radius: 10px;
      background: var(--blue-soft);
      padding: 12px 14px;
      margin-bottom: 10px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: 0.84rem;
      color: #1e40af;
    }
    textarea.brd-input {
      width: 100%;
      min-height: 150px;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: 10px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.8rem;
      resize: vertical;
      background: #ffffff;
      color: var(--text);
    }
    .gate-check {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 0.84rem;
      font-weight: 600;
      color: #78350f;
      background: var(--amber-soft);
      border: 1px solid var(--amber-border);
      border-radius: 8px;
      padding: 8px 12px;
      margin: 10px 0;
    }
    .demo-result-box {
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      font-size: 0.83rem;
    }
    .issue-action-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 0;
      border-bottom: 1px solid var(--border);
    }
    .issue-action-row:last-child { border-bottom: none; }
    pre.cve-box {
      margin: 12px 0 0;
      padding: 12px;
      background: #0f172a;
      color: #e2e8f0;
      border-radius: 10px;
      font-size: 0.76rem;
      overflow-x: auto;
      white-space: pre-wrap;
    }
  </style>
</head>
<body>
  <div class="page">
    <header class="hero">
      <div>
        <h1>Agent Factory on Google Cloud — From BRD to Production</h1>
        <p>Agents can create issues, branches, pull requests, and preview deployments. Merging to main and promoting to production always require a person.</p>
      </div>
    </header>

    <div id="status-banner" class="banner" hidden></div>

    <!-- Primary Page Tabs -->
    <nav class="tab-bar" role="tablist" aria-label="Control Tower Sections">
      <button id="tab-monitoring" class="tab-btn active" type="button" role="tab" aria-selected="true" aria-controls="panel-monitoring" data-tab="monitoring">
        <span>Monitoring &amp; Agent Runs</span>
        <span id="tab-run-count" class="tab-pill">-</span>
      </button>
      <button id="tab-architecture" class="tab-btn" type="button" role="tab" aria-selected="false" aria-controls="panel-architecture" data-tab="architecture">
        <span>Architecture &amp; Agents</span>
        <span class="tab-pill">6 Projects</span>
      </button>
    </nav>

    <!-- ============================================================ -->
    <!-- TAB 1: MONITORING, METRICS, BRD DEMO & LIVE AGENT RUNS       -->
    <!-- ============================================================ -->
    <div id="panel-monitoring" class="tab-panel" role="tabpanel" aria-labelledby="tab-monitoring">

    <!-- Live SDLC Outcome KPIs -->
    <div class="section-head">
      <h2>Live SDLC Outcome KPIs</h2>
      <span id="last-updated">Loading live telemetry...</span>
    </div>
    <section class="kpi-grid" aria-label="Live SDLC KPIs">
      <div class="kpi">
        <div class="k-label">Total Agent Runs</div>
        <div class="k-val" id="kpi-total-runs">-</div>
        <div class="k-sub" id="kpi-runs-breakdown">Loading...</div>
      </div>
      <div class="kpi">
        <div class="k-label">Run Completion Rate</div>
        <div class="k-val" id="kpi-completion">-</div>
        <div class="k-sub">Finished runs succeeded</div>
      </div>
      <div class="kpi">
        <div class="k-label">Avg Run Cycle Time</div>
        <div class="k-val" id="kpi-duration">-</div>
        <div class="k-sub">Lease acquire → complete</div>
      </div>
      <div class="kpi">
        <div class="k-label">PR Merge Rate</div>
        <div class="k-val" id="kpi-merge-rate">-</div>
        <div class="k-sub" id="kpi-pr-breakdown">-</div>
      </div>
      <div class="kpi">
        <div class="k-label">Agent-Authored PRs</div>
        <div class="k-val" id="kpi-agent-prs">-</div>
        <div class="k-sub">Scoped agent/* branches</div>
      </div>
      <div class="kpi">
        <div class="k-label">CodeMender CVE PRs</div>
        <div class="k-val" id="kpi-sec-prs">-</div>
        <div class="k-sub">Scoped agent/sec-* branches</div>
      </div>
    </section>

    <!-- Live Demo: Upload BRD & Trigger Workflow -->
    <div class="section-head">
      <h2>Live Demo — Upload a Business Requirements Document (BRD)</h2>
      <span>Gate 1 (Approve BRD) → Create SSM Issues → Gate 2 (1-Click Dispatch to EGM Pipeline)</span>
    </div>
    <section class="demo-card" aria-label="Upload BRD Demo">
      <div class="demo-grid">
        <div>
          <div class="drop-zone">
            <span><strong>Upload BRD (.md or .txt)</strong> containing <code>## REQ-NNN: &lt;title&gt;</code> sections</span>
            <div style="display:flex;gap:8px;align-items:center;">
              <input id="brd-file-input" type="file" accept=".md,.txt,text/markdown,text/plain" style="font-size:0.78rem;" />
              <button id="load-sample-btn" type="button">Generate Next Feature BRD</button>
            </div>
          </div>
          <div class="form-row">
            <input id="brd-doc-id" type="text" value="BRD-DEMO-UI" placeholder="Document ID (e.g., BRD-WEBAPP-006)" />
            <input id="brd-rev-id" type="text" value="v1" placeholder="Revision (e.g., v1)" style="max-width:110px;" />
            <input id="brd-approver" type="email" value="admin@zhenyangbai.altostrat.com" placeholder="Approver Email" />
          </div>
          <textarea id="brd-markdown" class="brd-input" placeholder="Upload a .md BRD file above, paste Markdown here, or click 'Generate Next Feature BRD'..."></textarea>
          <label class="gate-check">
            <input id="brd-gate1-confirm" type="checkbox" />
            <span>Human Gate 1: I confirm this BRD is approved to create tracked Secure Source Manager issues.</span>
          </label>
          <div style="display:flex;flex-wrap:wrap;gap:10px;">
            <button id="brd-dryrun-btn" type="button">Dry-Run Parse</button>
            <button id="brd-submit-btn" class="primary" type="button">Convert BRD → Create SSM Issues</button>
          </div>
        </div>
        <div class="demo-result-box">
          <div style="font-weight:700;margin-bottom:6px;">Workflow Output &amp; Gate 2 Dispatch</div>
          <div id="brd-result-summary" style="color:var(--subtle);margin-bottom:8px;">
            Upload or generate a BRD on the left to convert requirements into SSM issues, then authorize any issue below to watch Carbon → Goldfish → Neon → Helium build a live PR.
          </div>
          <div id="brd-issues-list"></div>
          <pre id="brd-raw-output" class="cve-box" hidden></pre>
        </div>
      </div>
    </section>

    <!-- Live Trigger Telemetry + Guardrails -->
    <div class="grid-2">
      <section class="card">
        <h3>Runs by Trigger</h3>
        <div id="trigger-bars" style="color:var(--subtle);font-size:0.84rem;">Loading...</div>
      </section>
      <section class="guardrails-card">
        <h3>Key Security &amp; Reliability Guardrails</h3>
        <ol>
          <li><strong>Trusted-base CI &amp; EGM Goldfish:</strong> Fresh-context reviewers (<code>include_contents=none</code>), role separation (<code>Neon</code> <code>src/**</code> vs <code>Helium</code> <code>tests/**</code>), and trusted <code>origin/main</code> eval configs.</li>
          <li><strong>Dispatcher AuthZ &amp; Leases:</strong> Maintainer allowlist + Firestore atomic lease + runtime <code>LoopAgent(max_iterations=3)</code> retry cap.</li>
          <li><strong>Least-Privilege IAM:</strong> Scoped SAs across 6 GCP projects; zero agent PR approve or prod deploy permissions.</li>
          <li><strong>Supply Chain &amp; Human Gates:</strong> KMS Binary Authorization + Artifact Analysis + CodeMender async/nightly CVE PRs + fail-closed Human Gates 1–4.</li>
        </ol>
      </section>
    </div>

    <!-- Live Firestore Leases Table -->
    <section class="card">
      <h3>Recent Agent Runs &amp; Firestore Leases <span id="lease-count" style="font-size:0.82rem;color:var(--subtle);font-weight:500;"></span></h3>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Run &amp; Purpose</th>
              <th>Started / Duration</th>
              <th>Status &amp; Trigger</th>
              <th>Agents, Tools &amp; Live Verbose Logs</th>
            </tr>
          </thead>
          <tbody id="leases-tbody">
            <tr><td colspan="4" style="color:var(--subtle);">Loading leases...</td></tr>
          </tbody>
        </table>
      </div>
    </section>
    </div>

    <!-- ============================================================ -->
    <!-- TAB 2: ARCHITECTURE DIAGRAM, AGENTS & GCP INFRASTRUCTURE     -->
    <!-- ============================================================ -->
    <div id="panel-architecture" class="tab-panel" role="tabpanel" aria-labelledby="tab-architecture" hidden>

    <!-- Embedded High-Res Figma Architecture Diagram -->
    <div class="section-head">
      <h2>System Architecture Diagram</h2>
      <span><a href="/assets/agent-factory-architecture.png" target="_blank" rel="noopener" style="color:var(--blue);text-decoration:none;font-weight:600;">Open Full-Resolution PNG ↗</a></span>
    </div>
    <section class="arch-card">
      <div class="arch-frame">
        <img src="/assets/agent-factory-architecture.png" alt="Agent Factory on Google Cloud — From BRD to Production Architecture Diagram" />
      </div>
    </section>

    <!-- Meet the Agents & MCP Servers (with Custom Inline SVG Icons) -->
    <div class="section-head">
      <h2>Meet the Agents &amp; MCP Servers</h2>
      <span>Each specialist has a focused role, model tier, and hard IAM / scope guardrail</span>
    </div>
    <section class="roster-grid" aria-label="Agents and MCP Servers">
      <div class="agent-card">
        <div class="agent-icon ic-blue" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="9" y1="15" x2="15" y2="15"/><line x1="9" y1="11" x2="13" y2="11"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">BRD Intake Agent</span><span class="mono-pill">gemini-4-neon</span></div>
          <p class="agent-role">Validates approved Google Doc or Markdown BRDs, parses <code>REQ-NNN</code> blocks, and upserts tracked SSM issues via <code>brd-converter</code>.</p>
          <span class="agent-guard">Gate 1: Fails closed unless approval == APPROVED</span>
          <div class="agent-links">
            <a href="https://zy-af-brd-converter.cloud.run/docs" target="_blank" rel="noopener">BRD Converter Docs ↗</a>
            <a href="/docs" target="_blank" rel="noopener">Dispatcher API Docs ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-purple" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">Carbon — Architecture Planner</span><span class="mono-pill">gemini-4-carbon</span></div>
          <p class="agent-role">Reads the SSM issue and repository code to produce a crisp, verifiable implementation spec and acceptance checklist.</p>
          <span class="agent-guard">Read-only · Cannot push branches or open PRs</span>
          <div class="agent-links">
            <a href="https://console.cloud.google.com/vertex-ai/agents/agent-engines/locations/us-central1/agent-engines/3185180457184526336?project=zy-af-factory-prod" target="_blank" rel="noopener">Agent Engine Traces ↗</a>
            <a href="https://agent-factory-ssm-318718856826.us-central1.sourcemanager.dev" target="_blank" rel="noopener">Secure Source Manager ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-amber" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">Goldfish — Fresh-Context Critics</span><span class="mono-pill">carbon + helium</span></div>
          <p class="agent-role">Two parallel reviewers (Design Critic &amp; Readiness Auditor) inspect the spec with zero prior chat bias before any code is written.</p>
          <span class="agent-guard">include_contents=&quot;none&quot; · Fresh context</span>
          <div class="agent-links">
            <a href="https://console.cloud.google.com/vertex-ai/agents/agent-engines/locations/us-central1/agent-engines/3185180457184526336?project=zy-af-factory-prod" target="_blank" rel="noopener">Agent Engine Traces ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-sky" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">Neon — Autonomous Coder</span><span class="mono-pill">gemini-4-neon</span></div>
          <p class="agent-role">Implements production code on a scoped <code>agent/&lt;issue&gt;-&lt;slug&gt;</code> branch and opens a PR with <code>Fixes: #N</code>.</p>
          <span class="agent-guard">src/** only · Blocked from tests/** &amp; main</span>
          <div class="agent-links">
            <a href="https://agent-factory-ssm-318718856826.us-central1.sourcemanager.dev" target="_blank" rel="noopener">Secure Source Manager ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-teal" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3h6"/><path d="M10 3v5.5L5.2 17.6A2 2 0 0 0 7 20.5h10a2 2 0 0 0 1.8-2.9L14 8.5V3"/><path d="M8.5 14h7"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">Helium — Independent Tester</span><span class="mono-pill">gemini-helium</span></div>
          <p class="agent-role">Fresh-eyes Goldfish tester that authors independent black-box tests and verifies CI &amp; preview E2E in a bounded loop (≤3 retries).</p>
          <span class="agent-guard">tests/** only · Prevents assertion softening</span>
          <div class="agent-links">
            <a href="https://console.cloud.google.com/cloud-build/builds;region=us-central1?project=zy-af-source-ci" target="_blank" rel="noopener">Cloud Build CI ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-red" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M9 12l2 2 4-4"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">CodeMender — Security Agent</span><span class="mono-pill">gemini-4-neon</span></div>
          <p class="agent-role">Triggered after every release &amp; nightly at 02:00 UTC. Audits Artifact Analysis for fixable HIGH/CRITICAL CVEs and opens <code>agent/sec-*</code> fix PRs.</p>
          <span class="agent-guard">Loop-safe · Deduplicated · Gate 3 required</span>
          <div class="agent-links">
            <a href="https://agent-factory-ssm-318718856826.us-central1.sourcemanager.dev" target="_blank" rel="noopener">Secure Source Manager ↗</a>
            <a href="https://console.cloud.google.com/cloud-build/builds;region=us-central1?project=zy-af-source-ci" target="_blank" rel="noopener">Cloud Build CI ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-emerald" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">Verification Agent — SLO Gate</span><span class="mono-pill">gemini-4-carbon</span></div>
          <p class="agent-role">Runs during Cloud Deploy staging canary to inspect HTTP probes, error logs, and latency metrics before recommending Promote or Rollback.</p>
          <span class="agent-guard">Read-only · Zero prod roles · Fails closed</span>
          <div class="agent-links">
            <a href="https://zy-af-app-staging.cloud.run/" target="_blank" rel="noopener">Staging App ↗</a>
            <a href="https://zy-af-app-prod.cloud.run/" target="_blank" rel="noopener">Prod App ↗</a>
          </div>
        </div>
      </div>

      <div class="agent-card">
        <div class="agent-icon ic-slate" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="6" rx="2"/><rect x="2" y="15" width="20" height="6" rx="2"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/></svg>
        </div>
        <div class="agent-body">
          <div class="agent-head"><span class="agent-name">SSM MCP Server &amp; Status Agent</span><span class="mono-pill">Streamable MCP</span></div>
          <p class="agent-role">Scoped MCP gateway exposing read-only SSM issues, pull requests, and branch guardrail validation to status agents and Gemini Enterprise.</p>
          <span class="agent-guard">Read-only MCP · zy-af-ssm-mcp.cloud.run/mcp</span>
          <div class="agent-links">
            <a href="https://zy-af-ssm-mcp.cloud.run/mcp" target="_blank" rel="noopener">SSM MCP Endpoint ↗</a>
            <a href="/docs" target="_blank" rel="noopener">Dispatcher API Docs ↗</a>
          </div>
        </div>
      </div>
    </section>

    <!-- GCP Projects & Live Cloud Run Services Directory -->
    <div class="section-head">
      <h2>GCP Projects, Trust Boundaries &amp; Cloud Run Services</h2>
      <span>6 isolated GCP projects · Least-privilege per-agent service accounts</span>
    </div>
    <section class="zones-grid">
      <div class="zone zone-prod-factory">
        <div class="zone-tag">GCP PROJECT · zy-af-factory-prod · #73939199114</div>
        <p class="zone-purpose">Production Agent Factory control plane: BRD intake, atomic lease dispatcher, MCP gateway, and Vertex AI Agent Engine (Hybrid Neon Router + EGM + CodeMender).</p>
        <div class="svc-list">
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">dispatcher (Control Tower)</span>
              <span class="iap-pill">IAP SSO + IAM</span>
            </div>
            <div class="svc-desc">Enforces Gate 2 allowlist, Firestore atomic leases, 5m SSM poll, SDLC <code>/metrics</code>, Control Tower UI, and deduplicated <code>/codemender</code> CVE sweeps.</div>
            <div class="svc-meta">
              <a class="mono-pill" href="https://zy-af-factory-prod.cloud.run/" target="_blank" rel="noopener">zy-af-factory-prod.cloud.run</a>
              <span class="mono-pill">SA: dispatcher@</span>
            </div>
          </div>
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">brd-converter</span>
              <span class="iam-pill">IAM OIDC</span>
            </div>
            <div class="svc-desc">Enforces Gate 1 (Google Docs native Approvals via <code>/convert-gdoc</code> or <code>/convert</code>), parses <code>## REQ-NNN:</code> blocks, and idempotently upserts SSM issues.</div>
            <div class="svc-meta">
              <a class="mono-pill" href="https://zy-af-brd-converter.cloud.run/docs" target="_blank" rel="noopener">zy-af-brd-converter.cloud.run</a>
              <span class="mono-pill">SA: brd-converter@</span>
            </div>
          </div>
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">ssm-mcp</span>
              <span class="iam-pill">IAM OIDC · MCP</span>
            </div>
            <div class="svc-desc">Read-only Streamable-HTTP MCP gateway (<code>list_issues</code>, <code>list_pull_requests</code>, <code>validate_agent_branch</code>) for status agents and <code>zysobi</code> registry.</div>
            <div class="svc-meta">
              <a class="mono-pill" href="https://zy-af-ssm-mcp.cloud.run/mcp" target="_blank" rel="noopener">zy-af-ssm-mcp.cloud.run/mcp</a>
              <span class="mono-pill">SA: factory-status-agent@</span>
            </div>
          </div>
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">Vertex AI Agent Engine (3185180457184526336)</span>
              <span class="iam-pill">OTel → Cloud Trace</span>
            </div>
            <div class="svc-desc">Runs Carbon planner, Goldfish fresh-context critics, Neon coder (<code>src/**</code>), Helium tester (<code>tests/**</code>), BRD intake, Status, and CodeMender.</div>
            <div class="svc-meta">
              <span class="mono-pill">SA: agent-coder@</span>
              <span class="mono-pill">gemini-4-carbon / neon / gemini-helium</span>
            </div>
          </div>
        </div>
      </div>

      <div class="zone zone-staging">
        <div class="zone-tag">GCP PROJECT · zy-af-app-staging · #900265743802</div>
        <p class="zone-purpose">Pre-production verification zone: 0%-traffic ephemeral PR preview revisions, Cloud Deploy 25%→100% staging canary, and fail-closed Verification Agent.</p>
        <div class="svc-list">
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">agent-factory-app (Staging)</span>
              <span class="iap-pill">IAP SSO + BinAuthZ</span>
            </div>
            <div class="svc-desc">Target web application (Team Task Board) deployed automatically after every merge to <code>main</code>; also hosts tagged 0%-traffic PR previews for E2E.</div>
            <div class="svc-meta">
              <a class="mono-pill" href="https://zy-af-app-staging.cloud.run/" target="_blank" rel="noopener">zy-af-app-staging.cloud.run</a>
              <span class="mono-pill">Cloud Deploy canary-25</span>
            </div>
          </div>
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">verification-agent</span>
              <span class="iam-pill">Read-Only · Fail Closed</span>
            </div>
            <div class="svc-desc">Invoked during Cloud Deploy staging <code>verify:</code> hook. Inspects staging probes, Cloud Logging errors, and Monitoring SLOs to recommend Promote or Rollback.</div>
            <div class="svc-meta">
              <span class="mono-pill">verification-agent-62gaye26jq-uc.a.run.app</span>
              <span class="mono-pill">SA: verification-agent@</span>
            </div>
          </div>
        </div>
      </div>

      <div class="zone zone-prod-app">
        <div class="zone-tag">GCP PROJECT · zy-af-app-prod · #824301246574</div>
        <p class="zone-purpose">Isolated production runtime protected by Human Gate 4 manual Cloud Deploy approval, KMS Binary Authorization admission, and 10%→50%→100% canary rollout.</p>
        <div class="svc-list">
          <div class="svc-item">
            <div class="svc-top">
              <span class="svc-name">agent-factory-app (Production)</span>
              <span class="iap-pill">IAP SSO + BinAuthZ</span>
            </div>
            <div class="svc-desc">Production Team Task Board web app promoted exclusively by human sign-off in Cloud Deploy after staging verification passes.</div>
            <div class="svc-meta">
              <a class="mono-pill" href="https://zy-af-app-prod.cloud.run/" target="_blank" rel="noopener">zy-af-app-prod.cloud.run</a>
              <span class="mono-pill">Cloud Deploy canary-10/50</span>
            </div>
          </div>
        </div>
        <div class="hard-boundary">HARD BOUNDARY: No agent SA holds write or approve roles in zy-af-app-prod</div>
      </div>

      <div class="zone zone-source-ci">
        <div class="zone-tag">GCP PROJECT · zy-af-source-ci · #318718856826</div>
        <p class="zone-purpose">Source of truth, private CI execution, and supply-chain attestation (Cloud Run disabled by design).</p>
        <div class="svc-list">
          <div class="svc-item">
            <div class="svc-top"><span class="svc-name">Secure Source Manager (agent-factory-ssm)</span><span class="iam-pill">CODEOWNERS + Linear</span></div>
            <div class="svc-desc">Hosts <code>app</code>, <code>agent-factory</code> (fast-forward mirrored from GitHub), and <code>sandbox</code> with protected <code>main</code> branches and native CI triggers.</div>
          </div>
          <div class="svc-item">
            <div class="svc-top"><span class="svc-name">Cloud Build Private Pool + Artifact Registry + BinAuthZ</span></div>
            <div class="svc-desc">Runs <code>app-pr-verify</code> (unit tests + preview E2E), <code>app-main-release</code> (build, KMS attestation, Cloud Deploy, async CodeMender), and Artifact Analysis CVE scanning.</div>
          </div>
        </div>
      </div>

      <div class="zone zone-dev">
        <div class="zone-tag">GCP PROJECT · zy-af-factory-dev · #941930897449</div>
        <p class="zone-purpose">Isolated developer inner-loop perimeter for testing agent changes safely without touching production repos.</p>
        <div class="svc-list">
          <div class="svc-item">
            <div class="svc-top"><span class="svc-name">Cloud Workstations (ws-zy) &amp; Dev Agent Engine</span><span class="iam-pill">IAP SSH Tunnel</span></div>
            <div class="svc-desc">Runs Antigravity 2.0, <code>adk web</code>, <code>pytest</code>, and <code>adk eval</code> against <code>sandbox</code> impersonating <code>factory-dev-coder@</code> (dev engine <code>1312808912105242624</code>).</div>
          </div>
        </div>
      </div>

      <div class="zone zone-workspace">
        <div class="zone-tag">GOOGLE WORKSPACE &amp; GEMINI ENTERPRISE · zysobi · #277755707456</div>
        <p class="zone-purpose">Business user entry point for BRD drafting, native Google Docs Approvals, and Agent Registry discovery.</p>
        <div class="svc-list">
          <div class="svc-item">
            <div class="svc-top"><span class="svc-name">Gemini Enterprise &amp; Agent Registry</span><span class="iam-pill">global-gemini-enterprise</span></div>
            <div class="svc-desc">Registers <code>Agent Factory (Hybrid Neon + EGM)</code> and <code>Agent Factory SSM MCP Server</code> for conversational BRD intake, status, and CVE triage.</div>
          </div>
        </div>
      </div>
    </section>
    </div>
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

    const AGENT_META = {
      agent_factory_orchestrator: { label: "Neon Router", cls: "a-router", desc: "Routes the incoming issue to the EGM planning, coding, and testing pipeline." },
      brd_intake_agent: { label: "BRD Intake", cls: "a-neon", desc: "Validates Gate 1 approval and converts BRD REQ blocks into SSM issues." },
      carbon_planner: { label: "Carbon Planner", cls: "a-carbon", desc: "Reads the SSM issue and repository files to author a concrete implementation plan." },
      goldfish_design_critic: { label: "Goldfish Design", cls: "a-goldfish", desc: "Fresh-context review of the architectural design, edge cases, and blast radius." },
      goldfish_readiness_auditor: { label: "Goldfish Readiness", cls: "a-goldfish", desc: "Validates branch naming, scope, and readiness gates before implementation." },
      plan_refiner: { label: "Plan Refiner", cls: "a-refiner", desc: "Incorporates Goldfish review feedback into the finalized build plan." },
      neon_coder: { label: "Neon Coder", cls: "a-neon", desc: "Implements production code (src/**), pushes commits, and opens the SSM pull request." },
      helium_tester: { label: "Helium Tester", cls: "a-tester", desc: "Writes independent tests (tests/**), triggers CI verification, and checks staging readiness." },
      hydrogen_tester: { label: "Helium/Hydrogen Tester", cls: "a-tester", desc: "Writes independent tests (tests/**), triggers CI verification, and checks staging readiness." },
      codemender_agent: { label: "CodeMender", cls: "a-sec", desc: "Audits Artifact Analysis CVEs and opens scoped security remediation PRs." },
      factory_status_agent: { label: "Status Agent", cls: "a-router", desc: "Queries live Agent Factory metrics, leases, and SSM status." },
      quick_planner: { label: "Quick Planner", cls: "a-carbon", desc: "Fast-path planning for lightweight repository changes." },
      quick_tester: { label: "Quick Tester", cls: "a-tester", desc: "Fast-path verification and staging readiness checks." },
    };

    const EGM_PIPELINE_ORDER = [
      "agent_factory_orchestrator",
      "carbon_planner",
      "goldfish_design_critic",
      "goldfish_readiness_auditor",
      "plan_refiner",
      "neon_coder",
      "hydrogen_tester",
    ];

    const WRITE_TOOLS = new Set([
      "push_agent_branch_commit",
      "push_goldfish_test_commit",
      "push_independent_test_commit",
      "create_ssm_pull_request",
      "post_ssm_pr_comment",
      "convert_brd_to_ssm_issues",
      "convert_gdoc_brd_to_ssm_issues",
    ]);
    const GATE_TOOLS = new Set([
      "validate_agent_branch",
      "extract_linked_issues",
      "trigger_pr_verification",
      "check_staging_readiness",
      "approve_and_exit_loop",
      "list_container_vulnerabilities",
    ]);

    // Fallback owner priority for historical leases recorded before per-agent `agent_tools` tracking.
    const TOOL_OWNER_PRIORITY = {
      transfer_to_agent: ["agent_factory_orchestrator"],
      get_ssm_issue: ["carbon_planner", "neon_coder", "quick_planner"],
      list_ssm_issues: ["carbon_planner", "brd_intake_agent", "factory_status_agent", "quick_planner"],
      list_ssm_files: ["carbon_planner", "goldfish_design_critic", "neon_coder", "codemender_agent"],
      read_ssm_file: ["carbon_planner", "goldfish_design_critic", "neon_coder", "codemender_agent", "helium_tester", "hydrogen_tester"],
      list_ssm_pull_requests: ["carbon_planner", "neon_coder", "helium_tester", "hydrogen_tester", "codemender_agent", "factory_status_agent"],
      validate_agent_branch: ["goldfish_readiness_auditor", "neon_coder", "codemender_agent"],
      extract_linked_issues: ["neon_coder", "codemender_agent"],
      push_agent_branch_commit: ["neon_coder", "codemender_agent"],
      create_ssm_pull_request: ["neon_coder", "codemender_agent"],
      push_goldfish_test_commit: ["helium_tester", "hydrogen_tester"],
      push_independent_test_commit: ["helium_tester", "hydrogen_tester"],
      trigger_pr_verification: ["helium_tester", "hydrogen_tester"],
      check_staging_readiness: ["helium_tester", "hydrogen_tester", "quick_tester"],
      post_ssm_pr_comment: ["helium_tester", "hydrogen_tester"],
      approve_and_exit_loop: ["helium_tester", "hydrogen_tester"],
      list_container_vulnerabilities: ["codemender_agent"],
      convert_brd_to_ssm_issues: ["brd_intake_agent"],
      convert_gdoc_brd_to_ssm_issues: ["brd_intake_agent"],
      get_factory_status: ["factory_status_agent"],
    };

    function resolveToolsByAgent(item) {
      const recorded = item.agent_tools;
      if (recorded && typeof recorded === "object" && Object.keys(recorded).length > 0) {
        return recorded;
      }
      const agents = item.agents_invoked || [];
      const tools = item.tools_invoked || [];
      const map = {};
      for (const a of agents) map[a] = [];
      for (const t of tools) {
        const owners = TOOL_OWNER_PRIORITY[t] || [];
        const matched = owners.find((o) => agents.includes(o)) || agents[agents.length - 1];
        if (matched) {
          map[matched].push(t);
        }
      }
      return map;
    }

    const expandedLogIds = new Set();
    const selectedStageByLease = new Map();
    let lastLeasesSig = "";
    let pollTimerId = null;

    function buildWorkflowStages(item) {
      const st = item.status || "UNKNOWN";
      const invoked = [...(item.agents_invoked || [])];
      if (st === "IN_PROGRESS" && item.current_agent && !invoked.includes(item.current_agent)) {
        invoked.push(item.current_agent);
      }

      const stages = invoked.map((a, idx) => {
        let state = "done";
        if (st === "IN_PROGRESS") {
          state = a === item.current_agent ? "running" : "done";
        } else if (st === "FAILED" || st === "TIMED_OUT") {
          const isFailedNode = item.current_agent ? a === item.current_agent : idx === invoked.length - 1;
          state = isFailedNode ? "failed" : "done";
        }
        return { agent: a, state };
      });

      const isCodeMender = (item.id || "").includes("__codemender") || invoked.includes("codemender_agent");
      const isNonEgm = invoked.includes("brd_intake_agent") || invoked.includes("quick_planner") || invoked.includes("factory_status_agent");
      if (st === "IN_PROGRESS" && !isCodeMender && !isNonEgm) {
        const hasTester = invoked.includes("helium_tester") || invoked.includes("hydrogen_tester");
        for (const planned of EGM_PIPELINE_ORDER) {
          if (planned === "hydrogen_tester" && hasTester) continue;
          if (!invoked.includes(planned)) {
            stages.push({ agent: planned, state: "pending" });
          }
        }
      }
      return stages;
    }

    function getStageLogs(item, agentName) {
      const logs = item.live_logs || [];
      const tag = "[" + agentName + "]";
      const includeDispatcher = agentName === "agent_factory_orchestrator" || agentName === "codemender_agent";
      return logs.filter((line) => line.includes(tag) || (includeDispatcher && line.includes("[dispatcher]")));
    }

    function getActiveToolName(item, agentName) {
      if (item.status !== "IN_PROGRESS" || item.current_agent !== agentName) return "";
      const act = item.current_action || "";
      return act.startsWith("calling ") ? act.slice(8).trim() : "";
    }

    function renderStageInspector(container, item, leaseId, stages, toolsByAgent, flowEl) {
      container.replaceChildren();
      const selectedAgent = selectedStageByLease.get(leaseId);
      if (!selectedAgent) {
        container.hidden = true;
        return;
      }
      const stage = stages.find((s) => s.agent === selectedAgent);
      if (!stage) {
        selectedStageByLease.delete(leaseId);
        container.hidden = true;
        return;
      }

      container.hidden = false;
      const meta = AGENT_META[selectedAgent] || { label: selectedAgent, cls: "a-router", desc: "" };
      const stageLogs = getStageLogs(item, selectedAgent);
      const stageTools = toolsByAgent[selectedAgent] || [];
      const activeTool = getActiveToolName(item, selectedAgent);

      const head = document.createElement("div");
      head.className = "stage-inspector-head";

      const titleGroup = document.createElement("div");
      titleGroup.className = "stage-inspector-title";

      const chip = document.createElement("span");
      chip.className = "agent-step " + meta.cls;
      const dot = document.createElement("span");
      dot.className = "step-dot";
      chip.append(dot, document.createTextNode(meta.label));

      const statePill = document.createElement("span");
      statePill.className = "stage-state-pill st-" + stage.state;
      statePill.textContent = stage.state === "running" ? "Running now" : stage.state === "done" ? "Completed" : stage.state === "failed" ? "Failed" : "Pending";

      const metaSpan = document.createElement("span");
      metaSpan.className = "stage-inspector-meta";
      metaSpan.textContent = stageLogs.length + " log event(s)" + (stageTools.length ? " · " + stageTools.length + " tool(s)" : "");

      titleGroup.append(chip, statePill, metaSpan);

      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "stage-close-btn";
      closeBtn.textContent = "Close ×";
      closeBtn.addEventListener("click", () => {
        selectedStageByLease.delete(leaseId);
        flowEl.querySelectorAll(".agent-node.node-selected").forEach((n) => n.classList.remove("node-selected"));
        container.replaceChildren();
        container.hidden = true;
      });

      head.append(titleGroup, closeBtn);
      container.appendChild(head);

      if (meta.desc) {
        const desc = document.createElement("div");
        desc.className = "stage-inspector-desc";
        desc.textContent = meta.desc;
        container.appendChild(desc);
      }

      if (stage.state === "running") {
        const liveBar = document.createElement("div");
        liveBar.className = "live-activity";
        liveBar.style.marginTop = "2px";
        liveBar.style.marginBottom = "6px";
        const pulse = document.createElement("span");
        pulse.className = "pulse-dot";
        liveBar.append(pulse, document.createTextNode("Live: " + (item.current_action || "thinking...")));
        container.appendChild(liveBar);
      }

      if (stageTools.length) {
        const toolsRow = document.createElement("div");
        toolsRow.className = "stage-inspector-tools";
        for (const t of stageTools) {
          const pill = document.createElement("span");
          let cls = "tool-chip";
          if (t === activeTool) cls += " tool-running";
          else if (WRITE_TOOLS.has(t)) cls += " tool-write";
          else if (GATE_TOOLS.has(t)) cls += " tool-gate";
          pill.className = cls;
          pill.textContent = t === activeTool ? "● " + t : t;
          toolsRow.appendChild(pill);
        }
        container.appendChild(toolsRow);
      }

      if (stageLogs.length) {
        const pre = document.createElement("pre");
        pre.className = "live-log-box";
        pre.dataset.scrollKey = "stage:" + leaseId + ":" + selectedAgent;
        pre.textContent = stageLogs.join("\\n");
        container.appendChild(pre);
      } else {
        const empty = document.createElement("div");
        empty.className = "stage-empty-log";
        if (stage.state === "pending") {
          empty.textContent = "Waiting for earlier pipeline stages to complete before " + meta.label + " runs.";
        } else if ((item.live_logs || []).length > 0) {
          empty.textContent = "No stage-tagged log lines recorded for " + selectedAgent + " (see full Verbose Logs below).";
        } else {
          empty.textContent = "No verbose logs were recorded for this historical run. Tools invoked: " + (stageTools.length ? stageTools.join(", ") : "none") + ".";
        }
        container.appendChild(empty);
      }
    }

    function fmtTimestamp(iso) {
      if (!iso) return "-";
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return iso;
      return d.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
    }

    function fmtElapsed(startIso, endIso, status) {
      if (!startIso) return "";
      const start = new Date(startIso).getTime();
      if (Number.isNaN(start)) return "";
      const end = endIso ? new Date(endIso).getTime() : Date.now();
      const sec = Math.max(0, Math.round((end - start) / 1000));
      return status === "IN_PROGRESS" ? "elapsed " + fmtDuration(sec) : "took " + fmtDuration(sec);
    }

    function renderLeases(leases, repo) {
      const tbody = document.getElementById("leases-tbody");
      const filtered = (leases || []).filter((l) => !repo || (l.id || "").startsWith(repo + "__"));
      const hasLive = filtered.some((l) => l.status === "IN_PROGRESS");
      document.getElementById("lease-count").textContent =
        filtered.length + " lease(s)" + (hasLive ? " · ● Live polling every 3s" : "");

      const sig = JSON.stringify({ repo, filtered });
      if (sig === lastLeasesSig) {
        tbody.querySelectorAll("[data-elapsed-start]").forEach((el) => {
          el.textContent = fmtElapsed(el.dataset.elapsedStart, "", "IN_PROGRESS");
        });
        return hasLive;
      }

      const savedScrolls = new Map();
      tbody.querySelectorAll("[data-scroll-key]").forEach((el) => {
        const atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 8;
        savedScrolls.set(el.dataset.scrollKey, { top: el.scrollTop, atBottom });
      });

      lastLeasesSig = sig;
      tbody.replaceChildren();

      if (!filtered.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 4;
        td.textContent = "No leases found for repository " + repo + ".";
        tr.appendChild(td);
        tbody.appendChild(tr);
        return false;
      }

      for (const item of filtered) {
        const tr = document.createElement("tr");
        const st = item.status || "UNKNOWN";
        const leaseId = item.id || "-";

        // Col 1: Run & Purpose
        const tdPurpose = document.createElement("td");
        tdPurpose.style.minWidth = "210px";
        tdPurpose.style.maxWidth = "280px";
        const titleDiv = document.createElement("div");
        titleDiv.className = "run-title";
        const parts = leaseId.split("__");
        const repoPart = parts[0] || repo || "app";
        const targetPart = parts[1] || "";
        const titleText = item.issue_title || (targetPart === "codemender" ? "CodeMender Security Sweep" : "Issue #" + targetPart);
        if (/^\\d+$/.test(targetPart)) {
          const link = document.createElement("a");
          link.href = "https://agent-factory-ssm-318718856826.us-central1.sourcemanager.dev/zy-af-source-ci/" + encodeURIComponent(repoPart) + "/issues/" + encodeURIComponent(targetPart);
          link.target = "_blank";
          link.rel = "noopener";
          link.textContent = "#" + targetPart + " · " + titleText;
          titleDiv.appendChild(link);
        } else {
          titleDiv.textContent = titleText;
        }
        const subDiv = document.createElement("div");
        subDiv.className = "run-sub";
        subDiv.textContent = leaseId + " · " + (item.run_id || "-");
        tdPurpose.append(titleDiv, subDiv);

        // Col 2: Timestamp & Duration
        const tdTime = document.createElement("td");
        tdTime.className = "nowrap";
        const tMain = document.createElement("div");
        tMain.className = "time-main";
        tMain.textContent = fmtTimestamp(item.acquired_at);
        const tSub = document.createElement("div");
        tSub.className = "time-sub";
        if (st === "IN_PROGRESS" && item.acquired_at) {
          tSub.dataset.elapsedStart = item.acquired_at;
        }
        tSub.textContent = fmtElapsed(item.acquired_at, item.completed_at, st) || (item.actor ? item.actor.split("@")[0] : "");
        tdTime.append(tMain, tSub);

        // Col 3: Status & Trigger
        const tdStatus = document.createElement("td");
        tdStatus.className = "nowrap";
        const stBadge = document.createElement("span");
        stBadge.className = "badge status-" + st;
        stBadge.textContent = st;
        const trigDiv = document.createElement("div");
        trigDiv.className = "time-sub";
        trigDiv.textContent = "via " + (item.trigger || "unknown");
        tdStatus.append(stBadge, trigDiv);

        // Col 4: Agents, Tools & Live Verbose Logs
        const tdFlow = document.createElement("td");
        const stages = buildWorkflowStages(item);
        if (stages.length) {
          const toolsByAgent = resolveToolsByAgent(item);
          const flow = document.createElement("div");
          flow.className = "agent-flow";
          const inspector = document.createElement("div");
          inspector.className = "stage-inspector";
          inspector.hidden = true;

          stages.forEach((stage, idx) => {
            const a = stage.agent;
            if (idx > 0) {
              const arrow = document.createElement("span");
              let arrowCls = "flow-arrow";
              if (stage.state === "running") arrowCls += " arrow-active";
              else if (stage.state === "pending") arrowCls += " arrow-pending";
              arrow.className = arrowCls;
              arrow.textContent = "→";
              flow.appendChild(arrow);
            }

            const node = document.createElement("button");
            node.type = "button";
            let nodeCls = "agent-node node-" + stage.state;
            if (selectedStageByLease.get(leaseId) === a) nodeCls += " node-selected";
            node.className = nodeCls;
            node.dataset.stageAgent = a;
            node.title = "Click to inspect " + (AGENT_META[a]?.label || a) + " logs & activity";

            const headRow = document.createElement("div");
            headRow.className = "node-head-row";

            const meta = AGENT_META[a] || { label: a, cls: "a-router" };
            const chip = document.createElement("span");
            chip.className = "agent-step " + meta.cls;
            const dot = document.createElement("span");
            dot.className = "step-dot";
            chip.append(dot, document.createTextNode(meta.label));
            headRow.appendChild(chip);

            if (stage.state === "running") {
              const liveBadge = document.createElement("span");
              liveBadge.className = "node-live-badge";
              liveBadge.textContent = "LIVE";
              headRow.appendChild(liveBadge);
            } else if (stage.state === "done") {
              const icon = document.createElement("span");
              icon.className = "node-state-icon state-done";
              icon.textContent = "✓";
              headRow.appendChild(icon);
            } else if (stage.state === "failed") {
              const icon = document.createElement("span");
              icon.className = "node-state-icon state-failed";
              icon.textContent = "!";
              headRow.appendChild(icon);
            } else if (stage.state === "pending") {
              const icon = document.createElement("span");
              icon.className = "node-state-icon state-pending";
              icon.textContent = "○";
              headRow.appendChild(icon);
            }
            node.appendChild(headRow);

            if (stage.state === "running" && item.current_action) {
              const actLine = document.createElement("div");
              actLine.className = "node-live-action";
              actLine.textContent = item.current_action;
              actLine.title = item.current_action;
              node.appendChild(actLine);
            }

            const agentTools = toolsByAgent[a] || [];
            const activeTool = getActiveToolName(item, a);
            if (agentTools.length) {
              const toolList = document.createElement("div");
              toolList.className = "node-tools";
              for (const t of agentTools) {
                const pill = document.createElement("span");
                let cls = "tool-chip";
                if (t === activeTool) cls += " tool-running";
                else if (WRITE_TOOLS.has(t)) cls += " tool-write";
                else if (GATE_TOOLS.has(t)) cls += " tool-gate";
                pill.className = cls;
                pill.textContent = t === activeTool ? "● " + t : t;
                toolList.appendChild(pill);
              }
              node.appendChild(toolList);
            }

            node.addEventListener("click", () => {
              const cur = selectedStageByLease.get(leaseId);
              if (cur === a) {
                selectedStageByLease.delete(leaseId);
              } else {
                selectedStageByLease.set(leaseId, a);
              }
              flow.querySelectorAll(".agent-node").forEach((n) => {
                n.classList.toggle("node-selected", n.dataset.stageAgent === selectedStageByLease.get(leaseId));
              });
              renderStageInspector(inspector, item, leaseId, stages, toolsByAgent, flow);
            });

            flow.appendChild(node);
          });

          tdFlow.appendChild(flow);
          const hint = document.createElement("div");
          hint.className = "flow-hint";
          hint.textContent = "Click any stage above to inspect its logs & activity";
          tdFlow.appendChild(hint);

          if (selectedStageByLease.has(leaseId)) {
            renderStageInspector(inspector, item, leaseId, stages, toolsByAgent, flow);
          }
          tdFlow.appendChild(inspector);
        } else if (st !== "IN_PROGRESS") {
          const empty = document.createElement("span");
          empty.style.color = "var(--subtle)";
          empty.textContent = "-";
          tdFlow.appendChild(empty);
        }

        if (st === "IN_PROGRESS") {
          const live = document.createElement("div");
          live.className = "live-activity";
          const pulse = document.createElement("span");
          pulse.className = "pulse-dot";
          const curAgentMeta = item.current_agent ? (AGENT_META[item.current_agent]?.label || item.current_agent) : "Agent Factory";
          const curAction = item.current_action || "Executing EGM pipeline...";
          live.append(pulse, document.createTextNode(curAgentMeta + " · " + curAction));
          tdFlow.appendChild(live);
        }

        const logs = item.live_logs || [];
        const hasDetails = logs.length > 0 || Boolean(item.summary) || Boolean(item.error);
        if (hasDetails) {
          const drawer = document.createElement("details");
          drawer.className = "log-drawer";
          if (st === "IN_PROGRESS" || expandedLogIds.has(leaseId)) {
            drawer.open = true;
          }
          drawer.addEventListener("toggle", () => {
            if (drawer.open) expandedLogIds.add(leaseId);
            else expandedLogIds.delete(leaseId);
          });
          const sum = document.createElement("summary");
          const partsLabel = [];
          if (logs.length) partsLabel.push(logs.length + " log event(s)");
          if (item.summary) partsLabel.push("run summary");
          if (item.error) partsLabel.push("error details");
          sum.textContent = (st === "IN_PROGRESS" ? "Live Verbose Logs" : "Verbose Logs & Summary") + " (" + partsLabel.join(" · ") + ")";
          drawer.appendChild(sum);

          if (logs.length) {
            const pre = document.createElement("pre");
            pre.className = "live-log-box";
            pre.dataset.scrollKey = "log:" + leaseId;
            pre.textContent = logs.join("\\n");
            drawer.appendChild(pre);
          }
          if (item.error) {
            const errPre = document.createElement("pre");
            errPre.className = "live-log-box";
            errPre.dataset.scrollKey = "err:" + leaseId;
            errPre.style.color = "#fca5a5";
            errPre.textContent = "ERROR: " + item.error;
            drawer.appendChild(errPre);
          }
          if (item.summary) {
            const sumBox = document.createElement("div");
            sumBox.className = "run-summary-box";
            sumBox.dataset.scrollKey = "sum:" + leaseId;
            sumBox.textContent = item.summary;
            drawer.appendChild(sumBox);
          }
          tdFlow.appendChild(drawer);
        }

        tr.append(tdPurpose, tdTime, tdStatus, tdFlow);
        tbody.appendChild(tr);
      }

      tbody.querySelectorAll("[data-scroll-key]").forEach((el) => {
        const key = el.dataset.scrollKey;
        const saved = savedScrolls.get(key);
        if (!saved) return;
        if ((key.startsWith("log:") || key.startsWith("stage:")) && saved.atBottom && hasLive) {
          el.scrollTop = el.scrollHeight;
        } else {
          el.scrollTop = saved.top;
        }
      });

      return hasLive;
    }

    function scheduleNextPoll(hasLive) {
      if (pollTimerId) clearTimeout(pollTimerId);
      pollTimerId = setTimeout(() => loadDashboard(true), hasLive ? 3000 : 30000);
    }

    const TARGET_REPO = "app";

    async function loadDashboard(isBackgroundPoll) {
      const repo = TARGET_REPO;
      if (!isBackgroundPoll) setBanner("", "");
      try {
        const [metricsRes, leasesRes] = await Promise.all([
          fetch("/metrics?repository=" + encodeURIComponent(repo)),
          fetch("/leases"),
        ]);
        if (!metricsRes.ok) throw new Error("Metrics HTTP " + metricsRes.status);
        const metrics = await metricsRes.json();
        const leasesData = leasesRes.ok ? await leasesRes.json() : { leases: [] };

        const runs = metrics.runs || {};
        const prs = metrics.pull_requests || {};
        document.getElementById("kpi-total-runs").textContent = String(runs.total ?? 0);
        const tabRunCount = document.getElementById("tab-run-count");
        if (tabRunCount) tabRunCount.textContent = String(runs.total ?? 0) + " runs";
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
        const hasLive = renderLeases(leasesData.leases, repo);
        scheduleNextPoll(hasLive);
      } catch (err) {
        setBanner("Failed to load dashboard data: " + err.message, "error");
        scheduleNextPoll(false);
      }
    }

    let sampleOffset = 0;

    async function loadNextDynamicBrd() {
      const btn = document.getElementById("load-sample-btn");
      const repo = TARGET_REPO;
      btn.disabled = true;
      const origLabel = btn.textContent;
      btn.textContent = "Generating...";
      try {
        const res = await fetch(
          "/next-brd-sample?repository=" + encodeURIComponent(repo) + "&offset=" + encodeURIComponent(sampleOffset)
        );
        if (!res.ok) throw new Error("HTTP " + res.status);
        const data = await res.json();
        document.getElementById("brd-markdown").value = data.markdown_body || "";
        document.getElementById("brd-doc-id").value = data.doc_id || "BRD-WEBAPP-NEXT";
        document.getElementById("brd-rev-id").value = data.doc_revision_id || "v1";
        document.getElementById("brd-gate1-confirm").checked = false;
        sampleOffset += 1;
        setBanner(
          "Generated incremental BRD " + data.req_id + ": " + data.title + " (click again to cycle ideas, or check Gate 1 to submit).",
          "ok"
        );
      } catch (err) {
        setBanner("Failed to generate next BRD: " + err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = origLabel;
      }
    }

    document.getElementById("load-sample-btn").addEventListener("click", loadNextDynamicBrd);

    document.getElementById("brd-file-input").addEventListener("change", async (ev) => {
      const file = ev.target.files && ev.target.files[0];
      if (!file) return;
      const text = await file.text();
      document.getElementById("brd-markdown").value = text;
      const base = file.name.replace(/\\.[^.]+$/, "").toUpperCase().replace(/[^A-Z0-9_-]+/g, "-");
      if (base) document.getElementById("brd-doc-id").value = base;
      setBanner("Loaded file: " + file.name + " (" + text.length + " chars)", "ok");
    });

    async function dispatchIssue(issueNumber, btnEl) {
      const approver = document.getElementById("brd-approver").value.trim() || "admin@zhenyangbai.altostrat.com";
      btnEl.disabled = true;
      btnEl.textContent = "Running EGM Pipeline...";
      setBanner("Dispatched Issue #" + issueNumber + " to Agent Factory (Carbon → Goldfish → Neon → Helium). Refreshing leases...", "ok");
      setTimeout(() => loadDashboard(true), 1200);
      try {
        const res = await fetch("/webhook", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            repository: "app",
            issue_number: issueNumber,
            actor: approver,
            labels: ["agent-ready"],
            trigger: "webhook",
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "HTTP " + res.status);
        btnEl.textContent = "Completed (" + (data.run_id || "ok") + ")";
        setBanner("Issue #" + issueNumber + " completed! Check SSM for the newly opened PR.", "ok");
        loadDashboard();
      } catch (err) {
        btnEl.disabled = false;
        btnEl.textContent = "Retry Dispatch #" + issueNumber;
        setBanner("Dispatch #" + issueNumber + ": " + err.message + " (note: long runs continue in background — check Firestore leases below).", "error");
        loadDashboard();
      }
    }

    async function submitBrd(dryRun) {
      const docId = document.getElementById("brd-doc-id").value.trim();
      const revId = document.getElementById("brd-rev-id").value.trim() || "v1";
      const approver = document.getElementById("brd-approver").value.trim();
      const markdown = document.getElementById("brd-markdown").value;
      const approved = document.getElementById("brd-gate1-confirm").checked;
      const summary = document.getElementById("brd-result-summary");
      const listRoot = document.getElementById("brd-issues-list");
      const rawBox = document.getElementById("brd-raw-output");

      if (!markdown.trim()) {
        setBanner("Please upload a BRD file, paste Markdown, or click 'Load Sample BRD' first.", "error");
        return;
      }
      if (!approved) {
        setBanner("Human Gate 1 required: please check the BRD approval confirmation box.", "error");
        return;
      }

      summary.textContent = dryRun ? "Validating BRD blocks..." : "Converting approved BRD into Secure Source Manager issues...";
      listRoot.replaceChildren();
      rawBox.hidden = true;

      try {
        const res = await fetch("/brd-intake", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            doc_id: docId,
            doc_revision_id: revId,
            approver_email: approver,
            approval_confirmed: approved,
            markdown_body: markdown,
            dry_run: dryRun,
          }),
        });
        const data = await res.json();
        rawBox.hidden = false;
        rawBox.textContent = JSON.stringify(data, null, 2);
        if (!res.ok) throw new Error(data.detail || "HTTP " + res.status);

        if (dryRun) {
          summary.textContent = "Dry-run valid! Parsed requirements: " + (data.requirements || []).join(", ");
          setBanner("Dry-run succeeded — ready to create SSM issues.", "ok");
          return;
        }

        const results = data.results || [];
        summary.textContent = "Converted " + results.length + " requirement(s). Click Dispatch (Gate 2) on any open issue below to trigger the EGM Pipeline:";
        const openIssues = data.open_issues || [];
        for (const iss of openIssues) {
          const row = document.createElement("div");
          row.className = "issue-action-row";
          const label = document.createElement("span");
          label.textContent = "#" + iss.issue_number + " — " + iss.title;
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "primary";
          btn.textContent = "Gate 2: Dispatch #" + iss.issue_number;
          btn.addEventListener("click", () => dispatchIssue(iss.issue_number, btn));
          row.append(label, btn);
          listRoot.appendChild(row);
        }
        setBanner("BRD converted to SSM issues! Ready for Human Gate 2 dispatch.", "ok");
        sampleOffset = 0;
        loadDashboard();
      } catch (err) {
        summary.textContent = "Conversion failed: " + err.message;
        setBanner("BRD conversion error: " + err.message, "error");
      }
    }

    function switchTab(tabName, updateHash) {
      const target = tabName === "architecture" ? "architecture" : "monitoring";
      const tabs = document.querySelectorAll(".tab-btn");
      tabs.forEach((btn) => {
        const isActive = btn.dataset.tab === target;
        btn.classList.toggle("active", isActive);
        btn.setAttribute("aria-selected", isActive ? "true" : "false");
      });
      document.getElementById("panel-monitoring").hidden = target !== "monitoring";
      document.getElementById("panel-architecture").hidden = target !== "architecture";
      if (updateHash) {
        history.replaceState(null, "", "#" + target);
      }
    }

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab, true));
    });
    window.addEventListener("hashchange", () => {
      const hash = (window.location.hash || "").replace(/^#/, "");
      if (hash === "monitoring" || hash === "architecture") switchTab(hash, false);
    });
    switchTab((window.location.hash || "").replace(/^#/, ""), false);

    document.getElementById("brd-dryrun-btn").addEventListener("click", () => submitBrd(true));
    document.getElementById("brd-submit-btn").addEventListener("click", () => submitBrd(false));
    loadDashboard();
  </script>
</body>
</html>
"""
