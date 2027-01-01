/**
 * Minimal GitHub Actions client for the admin panel: list recent workflow runs
 * and dispatch an allow-listed workflow. Auth via the GITHUB_DISPATCH_TOKEN
 * secret (a fine-grained PAT with Actions: read+write on the repo).
 *
 * When the token is absent, callers get GitHubNotConfigured so the UI can show
 * a "set GITHUB_DISPATCH_TOKEN" empty state instead of erroring.
 */
import { getEnv } from "./cf-env";

const REPO = "incesalim/turkish-banking-sector";
const API = "https://api.github.com";

export interface WorkflowDef {
  file: string;
  label: string;
  description: string;
}

/**
 * Allow-list of dispatchable workflows (also used to label runs).
 *
 * Descriptions name every data lane each cron actually pulls. The narrow daily
 * jobs pass explicit skip lists; the Saturday job is the only full `refresh.py`
 * sweep. Quiet runs stop before D1 and R2.
 */
export const WORKFLOWS: WorkflowDef[] = [
  {
    file: "refresh-bddk-bulletins.yml",
    label: "BDDK bulletins",
    description: "BDDK monthly at month edges + weekly on Fridays → D1 · no-op when unchanged",
  },
  {
    file: "refresh-data.yml",
    label: "Full refresh",
    description:
      "Full weekly sweep: bulletins + every EVDS cadence + TEFAS + KAP + TBB/TKBB + TÜİK + non-bank → D1 · Sat",
  },
  {
    file: "refresh-evds-daily.yml",
    label: "EVDS daily series",
    description:
      "Daily/workday EVDS (FX, policy/funding, sterilization) + TÜİK → D1 · Sun–Fri · no-op when unchanged",
  },
  {
    file: "acquire-audit.yml",
    label: "Acquire audit PDFs",
    description: "Download new audit PDFs → R2 without extraction · manual diagnostic",
  },
  {
    file: "analyst-daily.yml",
    label: "Analyst memos (V1)",
    description:
      "Detectors → grounded LLM memos (artifacts; the regression baseline) · manual · banks=CALIBRATE for the ALBRK+SKBNK pair",
  },
  {
    file: "analyst-research.yml",
    label: "Analyst research (V2)",
    description:
      "Anomaly scout → bounded research loop over typed tools → deterministic verifier · artifacts only, evaluation phase · manual",
  },
  {
    file: "refresh-audit.yml",
    label: "Audit reports",
    description: "Filing-window daily: discover → extract → validate/coverage → one D1 batch · manual repairs too",
  },
  {
    file: "refresh-news-daily.yml",
    label: "News (daily)",
    description: "KAP bank filings, TCMB, BDDK and Official Gazette → D1 · daily",
  },
  {
    file: "refresh-news-feed.yml",
    label: "News feed (hourly)",
    description: "Headlines for /news: KAP, TCMB, BDDK, Official Gazette, press → D1 · weekdays hourly",
  },
  {
    file: "summarize-regulations.yml",
    label: "Regulation summaries",
    description: "Weekly LLM regulation briefing → D1 · weekly (Sun)",
  },
  {
    file: "healthcheck.yml",
    label: "Health check",
    description: "Daily data-freshness + chart-spec verification → Telegram alerts (read-only)",
  },
];

/** The audit workflow accepts a per-bank `bank` dispatch input. */
export const AUDIT_WORKFLOW = "refresh-audit.yml";

/**
 * Targeted single-cell re-extract (the coverage-matrix per-cell button). Takes
 * statement + banks + periods + kind + force; not in WORKFLOWS because it needs
 * a statement (it's not a blind "trigger" like the others), but it IS dispatchable.
 */
export const REEXTRACT_WORKFLOW = "reextract-statement.yml";

/**
 * THE allow-list for dispatch — every workflow this module will trigger.
 *
 * Exported because callers were re-deriving it and drifting: the admin dispatch
 * route allowed `WORKFLOWS + REEXTRACT_WORKFLOW` while the guard inside
 * `dispatchWorkflow` was built from `WORKFLOWS` alone. Since REEXTRACT_WORKFLOW
 * is deliberately not in WORKFLOWS (it needs a statement, so it is not a blind
 * trigger and does not belong in the panel's button list), every press of the
 * coverage matrix's "Force re-extract this cell" died on
 * `workflow not allowed: reextract-statement.yml` — a 502 the route reported as
 * a GitHub failure. Two allow-lists that must agree is the bug; one is the fix.
 */
export const DISPATCHABLE = new Set<string>([
  ...WORKFLOWS.map((w) => w.file),
  REEXTRACT_WORKFLOW,
]);

/** Statement-type keys the coverage matrix uses (registry keys) — validated
 *  server-side before being forwarded as the `statement` dispatch input. */
export const STATEMENT_TYPES = new Set<string>([
  "balance_sheet_assets", "balance_sheet_liabilities", "profit_loss",
  "other_comprehensive_income", "equity_change", "cash_flow", "off_balance",
  "credit_quality", "stages", "loans_by_sector", "loans_currency", "risk_profile",
  "npl_movement",
  "capital", "liquidity", "fx_position", "repricing", "profile",
  "audit_opinion", "free_provision",
  // prose is deliberately parked in a local-only database; do not dispatch it
  // from the D1 coverage UI until that lane is explicitly reactivated.
]);

/**
 * Tickers the audit pipeline knows about — mirrors the keys of
 * data/banks/audit_report_urls.json (which isn't bundled into the Worker).
 * Used both to populate the admin panel's bank picker and to validate the
 * `bank` dispatch input server-side. Keep in sync when banks are added.
 */
export const AUDIT_BANKS = [
  "AKBNK", "YKBNK", "HALKB", "VAKBN", "ICBCT", "QNBFB", "SKBNK", "ALBRK",
  "KLNMA", "ISCTR", "TSKB", "ZIRAAT", "DENIZ", "TEB", "ING", "FIBA",
  "BURGAN", "ODEA", "ATBANK", "KUVEYT", "TFKB", "VAKIFK", "ZIRAATK", "EMLAK",
  "EXIM", "AKTIF", "PASHA", "HSBC", "ANADOLU", "ALNTF", "GARAN",
] as const;

export interface WorkflowRun {
  id: number;
  name: string;
  workflowFile: string;
  status: string | null; // queued | in_progress | completed
  conclusion: string | null; // success | failure | cancelled | …
  event: string;
  createdAt: string;
  /** When GitHub queued the run. For a scheduled run, minus the cron slot, this
   *  is how late GitHub started it (often hours). */
  queuedAt: string;
  updatedAt: string;
  url: string;
}

export class GitHubNotConfigured extends Error {
  constructor() {
    super("GITHUB_DISPATCH_TOKEN not set");
    this.name = "GitHubNotConfigured";
  }
}

async function token(): Promise<string> {
  const t = (await getEnv()).GITHUB_DISPATCH_TOKEN;
  if (!t) throw new GitHubNotConfigured();
  return t;
}

function ghHeaders(t: string): Record<string, string> {
  return {
    Authorization: `Bearer ${t}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "bddk-admin-panel",
    "X-GitHub-Api-Version": "2022-11-28",
  };
}

interface RawRun {
  id: number;
  name: string;
  path?: string;
  status: string | null;
  conclusion: string | null;
  event: string;
  created_at: string;
  run_started_at?: string;
  updated_at: string;
  html_url: string;
}

function toRun(r: RawRun): WorkflowRun {
  return {
    id: r.id,
    name: r.name,
    workflowFile: (r.path ?? "").split("/").pop() ?? "",
    status: r.status,
    conclusion: r.conclusion,
    event: r.event,
    createdAt: r.run_started_at ?? r.created_at,
    queuedAt: r.created_at,
    updatedAt: r.updated_at,
    url: r.html_url,
  };
}

/**
 * The newest runs across the WHOLE repository. ⚠️ Not a per-workflow view: CI
 * and deploy runs fill it, so a job that ran yesterday is usually absent. The
 * admin pages showed "no runs" / "never dispatched" for healthy jobs because
 * of exactly that until 2026-12-19. For one job's state use `listWorkflowRuns`.
 */
export async function listRuns(perPage = 25): Promise<WorkflowRun[]> {
  const res = await fetch(`${API}/repos/${REPO}/actions/runs?per_page=${perPage}`, {
    headers: ghHeaders(await token()),
  });
  if (!res.ok) {
    throw new Error(`GitHub API ${res.status}: ${(await res.text().catch(() => "")).slice(0, 200)}`);
  }
  const data = (await res.json()) as { workflow_runs?: RawRun[] };
  return (data.workflow_runs ?? []).map(toRun);
}

export interface WorkflowHistory {
  file: string;
  /** Newest first. */
  runs: WorkflowRun[];
  /** Every run this workflow has ever had, not just the page returned. */
  totalCount: number;
}

/** One workflow's own run history, newest first. */
export async function listWorkflowRuns(file: string, perPage = 8): Promise<WorkflowHistory> {
  const res = await fetch(
    `${API}/repos/${REPO}/actions/workflows/${encodeURIComponent(file)}/runs?per_page=${perPage}&exclude_pull_requests=true`,
    { headers: ghHeaders(await token()) },
  );
  if (!res.ok) {
    throw new Error(`GitHub API ${res.status} for ${file}: ${(await res.text().catch(() => "")).slice(0, 200)}`);
  }
  const data = (await res.json()) as { workflow_runs?: RawRun[]; total_count?: number };
  const runs = (data.workflow_runs ?? []).map(toRun);
  return { file, runs, totalCount: data.total_count ?? runs.length };
}

export async function dispatchWorkflow(
  file: string,
  opts: { ref?: string; inputs?: Record<string, string> } = {},
): Promise<void> {
  if (!DISPATCHABLE.has(file)) throw new Error(`workflow not allowed: ${file}`);
  const { ref = "master", inputs } = opts;
  const body = inputs && Object.keys(inputs).length ? { ref, inputs } : { ref };
  const res = await fetch(`${API}/repos/${REPO}/actions/workflows/${file}/dispatches`, {
    method: "POST",
    headers: { ...ghHeaders(await token()), "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status !== 204) {
    throw new Error(
      `dispatch failed ${res.status}: ${(await res.text().catch(() => "")).slice(0, 300)}`,
    );
  }
}
