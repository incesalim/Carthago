/**
 * Free OpenAI-compatible chat client for the Cloudflare Worker (Telegram bot).
 *
 * Provider chain (see PROVIDERS below):
 *   OpenRouter deepseek/deepseek-v4-flash  (PAID, pinned upstream, seeded)
 *     →  OpenRouter nvidia/nemotron-3-super-120b-a12b:free
 *     →  Groq openai/gpt-oss-120b
 *     →  Cerebras gpt-oss-120b
 *     →  Cerebras gemma-4-31b
 *
 * ⚠️ THE HEAD OF THIS CHAIN IS METERED (user decision, 2026-08-17: deepseek-flash
 * primary on every lane, Baidu upstream). It was free top-to-bottom until then, so
 * two things that used to be safe no longer are:
 *
 *   - COST. The bot resends a ~32KB system prompt (`bot-schema.ts`) across up to
 *     seven calls with accumulating history — measured 70–100k input tokens PER
 *     QUESTION (docs/knowledge/2026-08-03-llm-agent-teams-external-report.md §11).
 *     `BOT_GLOBAL_DAILY` (default 300) is now the spend cap, not just an abuse
 *     cap: at the ceiling that is ~25M input tokens/day. Prompt-caching that
 *     static prefix is the obvious next lever and is NOT done here.
 *   - LATENCY. `CALL_TIMEOUT_MS` is 12s inside a 20s `RUN_BUDGET_MS`, and the
 *     2026-08-01 outage was a slow head-of-chain killing replies AFTER they were
 *     generated. The deadline plumbing below now bounds that, but confirm the new
 *     head against `npx wrangler tail` rather than assuming "flash" means fast.
 *
 * WHY THE FIRST ATTEMPT AT NEMOTRON FAILED, and what fixed it (2026-08-01/02).
 * Promoting it to first worked at the model level — the Worker logged
 * `llm: answered by openrouter/nemotron-3-super-120b`, no fallback — and the bot
 * then went SILENT on Telegram:
 *
 *   waitUntil() tasks did not complete within the allowed time and have been
 *   cancelled
 *
 * The webhook ACKs immediately and runs the agent loop inside `ctx.waitUntil`,
 * so exceeding that allowance kills the reply AFTER the answer exists. Healthy
 * logs, no message. Two causes, both now closed:
 *
 *   1. nemotron-3 is a REASONING model. At OpenRouter's default effort it emits
 *      a long thinking trace before each answer; `stripReasoning()` discards
 *      that text but we still waited for every token. Six of those per question
 *      is what blew the budget. Fixed with `reasoning: { effort: "low" }` on the
 *      provider — see the note there.
 *   2. Nothing bounded the run in TIME. Step count cannot, because the cost of a
 *      step depends on the model. `bot.ts` now runs to a wall-clock budget and
 *      passes a `deadline` down through here, so the chain stops walking
 *      providers and stops sleeping between retries once the caller can no
 *      longer use the result — leaving room to send a degraded answer instead of
 *      being cancelled mid-flight.
 *
 * The second fix is the load-bearing one: it makes ANY slow provider safe here,
 * not just this one.
 *
 * Both chains now LEAD with deepseek-flash, but they still diverge below the head
 * and that is deliberate: this one is Groq-before-Cerebras (an agent loop makes
 * several calls per question, and Groq's free-tier limit is far higher), while the
 * Python headline lane (src/news/free_llm.py) is Cerebras-first, makes one call per
 * run, and ends at a deterministic template rather than at an error. Don't
 * "resync" the tails.
 *
 * Keys (set with `wrangler secret put` — see docs/TELEGRAM_BOT.md):
 *   OPEN_ROUTER_API (or OPENROUTER_API_KEY), GROQ_API_KEY (or GROQ_API_TOKEN),
 *   CEREBRAS_KEY (or CEREBRAS_API_KEY).
 *
 * ⚠️ A GitHub Actions secret is NOT a Worker secret. `OPEN_ROUTER_API` was set on
 * the Worker on 2026-08-01 with `wrangler secret put`; the identically-named
 * Actions secret is a different store and never reached it.
 */
import type { StringEnv } from "./cf-env";

export interface ChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
  /** Character offsets in `content` where text ends that the next call will
   *  send again unchanged. Only providers with `promptCache` are told. */
  cacheAt?: number[];
}

interface Provider {
  name: string;
  base: string;
  model: string;
  keys: string[];
  /** Extra request headers this provider wants (OpenRouter's attribution). */
  headers?: Record<string, string>;
  /** Extra body fields merged into the completion request. */
  params?: Record<string, unknown>;
  /** Not part of the default walk — reachable only when a caller names it in
   *  `providerOrder`. Lets a lane opt into a provider without changing the
   *  bot's tuned chain. */
  optIn?: boolean;
  /** Takes `prompt_cache_breakpoint` marks (OpenAI models from GPT-5.6 on). */
  promptCache?: boolean;
}

/** A message as the provider takes it: split at its cache marks where those are understood. */
export function wireMessage(m: ChatMessage, promptCache?: boolean): { role: string; content: unknown } {
  const marks = promptCache ? (m.cacheAt ?? []).filter((n) => n > 0 && n <= m.content.length) : [];
  if (!marks.length) return { role: m.role, content: m.content };
  const ends = [...new Set(marks)].sort((a, b) => a - b);
  const blocks: Record<string, unknown>[] = ends.map((end, i) => ({
    type: "text", text: m.content.slice(i ? ends[i - 1] : 0, end), prompt_cache_breakpoint: { mode: "explicit" },
  }));
  const rest = m.content.slice(ends[ends.length - 1]);
  if (rest) blocks.push({ type: "text", text: rest });
  return { role: m.role, content: blocks };
}

// Ordered fallback chain. Each is OpenAI-compatible (`/chat/completions`).
// deepseek-flash leads every lane (2026-08-17). Behind it the free chain is
// unchanged and still load-bearing: it is what an upstream outage or a spent budget
// falls into, and Groq precedes Cerebras because its free-tier rate limit is far
// higher (~5 req/min on Cerebras) and the agent loop makes several calls per
// question.
const PROVIDERS: Provider[] = [
  // PRIMARY, all lanes. PAID. Upstream pinned (DeepInfra, then Cohere) — unpinned, OpenRouter
  // draws from ~8 providers whose output quality ranged 7–4,436 tokens and whose
  // PARAMETER SUPPORT differs (one serves this model with no response_format at
  // all). `allow_fallbacks: false` only stops OpenRouter substituting an
  // upstream; it does NOT disable the chain below, so an upstream outage still fails
  // down into the free models rather than off a cliff.
  // Seeded to pair with temperature 0 for reproducibility.
  {
    name: "openrouter/deepseek-v4-flash",
    base: "https://openrouter.ai/api/v1",
    model: "deepseek/deepseek-v4-flash",
    keys: ["OPEN_ROUTER_API", "OPENROUTER_API_KEY"],
    headers: { "HTTP-Referer": "https://carthago.app", "X-Title": "carthago" },
    // Two named endpoints, both honouring response_format AND seed. Baidu alone
    // until 2026-12-19, when it stopped serving this model (every call 429).
    params: { provider: { order: ["deepinfra/fp8", "cohere/fp8"], allow_fallbacks: false }, seed: 1729 },
  },
  {
    name: "openrouter/nemotron-3-super-120b",
    base: "https://openrouter.ai/api/v1",
    // Pinned to the `:free` variant on purpose. The paid twin
    // (nvidia/nemotron-3-super-120b-a12b) is a different id and WOULD BILL;
    // dropping the suffix is the one-character mistake that turns this lane
    // from free to metered without any other visible change.
    model: "nvidia/nemotron-3-super-120b-a12b:free",
    keys: ["OPEN_ROUTER_API", "OPENROUTER_API_KEY"],
    // OpenRouter attributes usage to a referring app. Same pair the Python
    // lanes send (scripts/scratch/scratch_test_openrouter.py, summarize_regulations.py).
    headers: { "HTTP-Referer": "https://carthago.app", "X-Title": "carthago" },
    // ⚠️ THIS LINE IS WHY NEMOTRON IS USABLE HERE. nemotron-3 is a REASONING
    // model (its endpoint advertises reasoning / reasoning_effort /
    // include_reasoning). At OpenRouter's default effort it emits a long
    // thinking trace before every answer — `stripReasoning()` below throws that
    // text away, but we still WAITED for every token of it. Six of those in one
    // agent loop blew the Worker's waitUntil budget and the bot went silent on
    // 2026-08-01: answers were generated and then cancelled before sending.
    // Low effort keeps the reasoning that helps it write SQL and drops the
    // essay. Do not remove this without re-measuring against `wrangler tail`.
    params: { reasoning: { effort: "low" } },
  },
  {
    name: "groq/openai/gpt-oss-120b",
    base: "https://api.groq.com/openai/v1",
    model: "openai/gpt-oss-120b",
    keys: ["GROQ_API_KEY", "GROQ_API_TOKEN"],
  },
  {
    name: "cerebras/gpt-oss-120b",
    base: "https://api.cerebras.ai/v1",
    model: "gpt-oss-120b",
    keys: ["CEREBRAS_KEY", "CEREBRAS_API_KEY"],
  },
  {
    name: "cerebras/gemma-4-31b",
    base: "https://api.cerebras.ai/v1",
    model: "gemma-4-31b",
    keys: ["CEREBRAS_KEY", "CEREBRAS_API_KEY"],
  },
  // OPT-IN. Was the V2 research-loop lead until 2026-08-17, when deepseek-flash
  // took every lane's primary slot; it now sits SECOND in that loop's explicit
  // providerOrder and is unreachable by default. Kept, not deleted: its 1.05M
  // context is the only thing here that absorbs a full case file without
  // truncation pressure, which is what the V2 acceptance run was measured on.
  // Slug VERIFIED
  // against the OpenRouter models API before wiring — the guessed-slug 404 is
  // a once-only lesson. 1.05M context; list price on 2027-01-01 $0.20/M in,
  // $0.02/M read from the cache, $0.25/M written to it, $1.20/M out. Without
  // cache marks half of a research run's input was billed in full.
  {
    name: "openrouter/gpt-5.6-luna-pro",
    base: "https://openrouter.ai/api/v1",
    model: "openai/gpt-5.6-luna-pro",
    keys: ["OPEN_ROUTER_API", "OPENROUTER_API_KEY"],
    headers: { "HTTP-Referer": "https://carthago.app", "X-Title": "carthago" },
    params: { seed: 1729 },
    optIn: true,
    promptCache: true,
  },
];

const THINK_RE = /<think>[\s\S]*?<\/think>/gi;

/** Drop chain-of-thought that some gpt-oss checkpoints emit before the answer. */
function stripReasoning(text: string): string {
  let t = text.replace(THINK_RE, "");
  const idx = t.lastIndexOf("</think>");
  if (idx !== -1) t = t.slice(idx + "</think>".length);
  return t.trim();
}

function keyFor(env: StringEnv, p: Provider): string | undefined {
  for (const k of p.keys) {
    const v = env[k];
    if (v) return v;
  }
  return undefined;
}

/** True if at least one provider has a usable key configured. */
export function llmConfigured(env: StringEnv): boolean {
  return PROVIDERS.some((p) => keyFor(env, p) !== undefined);
}

/** What a call consumed, as the provider reports it. `cost_usd` is null where
 *  the provider does not say (only OpenRouter does): unknown, not free. */
export interface ChatUsage {
  input_tokens: number;
  cached_tokens: number;
  cache_write_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
}

export interface ChatResult {
  text: string;
  model: string;
  usage?: ChatUsage;
}

interface ChatOpts {
  temperature?: number;
  maxTokens?: number;
  timeoutMs?: number;
  /** One name for all calls of a conversation, so that its cache is found again. */
  session?: string;
  /** Absolute wall-clock cutoff (Date.now() ms) for this whole call, retries
   *  and fallbacks included. Without it the chain can walk every provider and
   *  every retry pass, which is far longer than any single `timeoutMs` — and
   *  the caller's own budget is what the Worker's waitUntil actually enforces.
   *  Past the cutoff the chain stops trying and throws, so the caller can still
   *  send a degraded reply instead of being cancelled mid-flight. */
  deadline?: number;
  /** Provider names (the `name` field) this CALL should skip. The analyst memo
   *  lane excludes nemotron: on a long instruction-heavy prose prompt the
   *  reasoning model leaks its planning monologue into the CONTENT channel
   *  (measured 2026-08-04 — both calibration memos came back as "We must not
   *  compute…" essays, truncated at max_tokens, with the figure guard
   *  helplessly passing one because every echoed number was in the data).
   *  The bot's short SQL loop keeps nemotron first — the chains differ on
   *  purpose, like the Python headline lane does. */
  excludeProviders?: string[];
  /** Full replacement chain for this CALL: exactly these provider names, in
   *  this order (unknown names are ignored). The only way to reach an
   *  `optIn` provider. Callers that pass nothing get the default walk. */
  providerOrder?: string[];
}

async function callProvider(
  p: Provider,
  key: string,
  messages: ChatMessage[],
  opts: ChatOpts,
): Promise<{ text: string; usage?: ChatUsage }> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? 45_000);
  try {
    const r = await fetch(`${p.base}/chat/completions`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${key}`,
        "Content-Type": "application/json",
        ...p.headers,
      },
      body: JSON.stringify({
        model: p.model,
        temperature: opts.temperature ?? 0,
        max_tokens: opts.maxTokens ?? 1024,
        messages: messages.map((m) => wireMessage(m, p.promptCache)),
        // Keeps a conversation on the upstream that holds its cache.
        ...(p.promptCache && opts.session ? { session_id: opts.session } : {}),
        ...p.params,
      }),
      signal: ctrl.signal,
    });
    if (!r.ok) {
      const body = await r.text().catch(() => "");
      throw new Error(`HTTP ${r.status}: ${body.slice(0, 160)}`);
    }
    const data = (await r.json()) as {
      choices?: { message?: { content?: string } }[];
      usage?: { prompt_tokens?: number; completion_tokens?: number; cost?: number; prompt_tokens_details?: { cached_tokens?: number; cache_write_tokens?: number } };
    };
    const u = data.usage;
    return {
      text: stripReasoning(data.choices?.[0]?.message?.content ?? ""),
      usage: u && {
        input_tokens: u.prompt_tokens ?? 0,
        cached_tokens: u.prompt_tokens_details?.cached_tokens ?? 0,
        cache_write_tokens: u.prompt_tokens_details?.cache_write_tokens ?? 0,
        output_tokens: u.completion_tokens ?? 0,
        cost_usd: typeof u.cost === "number" ? u.cost : null,
      },
    };
  } finally {
    clearTimeout(timer);
  }
}

/** One pass over the provider fallback chain. */
async function attemptChain(
  env: StringEnv,
  messages: ChatMessage[],
  opts: ChatOpts,
): Promise<ChatResult> {
  const errors: string[] = [];
  const skipped: string[] = [];
  const chain = opts.providerOrder
    ? opts.providerOrder
        .map((name) => PROVIDERS.find((p) => p.name === name))
        .filter((p): p is Provider => p != null)
    : PROVIDERS.filter((p) => !p.optIn);
  for (const p of chain) {
    if (opts.deadline != null && Date.now() >= opts.deadline) {
      errors.push("deadline reached before trying remaining providers");
      break;
    }
    if (opts.excludeProviders?.includes(p.name)) {
      continue;
    }
    const key = keyFor(env, p);
    if (!key) {
      skipped.push(p.name);
      continue;
    }
    try {
      const { text, usage } = await callProvider(p, key, messages, opts);
      if (text) {
        // WHICH provider actually answered. The chain falls back silently by
        // design, so without this a mis-set key or a wrong model id looks
        // exactly like success: the bot replies normally, one model down the
        // list, and nothing anywhere records that it did. `bot_queries` logs the
        // SQL but not the model. Read it with `npx wrangler tail`.
        // Deliberately no question text and no key material — this is a public
        // bot and the query log already hashes the chat id.
        console.log(
          `llm: answered by ${p.name}` +
            (skipped.length ? ` (no key for: ${skipped.join(", ")})` : "") +
            (errors.length ? ` (failed first: ${errors.join("; ")})` : ""),
        );
        return { text, model: p.name, usage };
      }
      errors.push(`${p.name}: empty`);
    } catch (e) {
      errors.push(`${p.name}: ${e instanceof Error ? e.message : String(e)}`);
    }
  }
  throw new Error(
    errors.length ? `all LLM providers failed — ${errors.join("; ")}` : "no LLM provider configured",
  );
}

/**
 * Run a chat completion through the provider fallback chain. Since the agent
 * loop makes several calls per question and the free tiers are rate-limited
 * (Cerebras ~5/min), a whole-chain failure gets ONE retry after a short backoff
 * to ride out transient 429s. Throws only if both passes fail.
 */
export async function chatComplete(
  env: StringEnv,
  messages: ChatMessage[],
  opts: ChatOpts = {},
): Promise<ChatResult> {
  const backoffs = [2000, 4000]; // ms between retries
  let last: unknown;
  for (let attempt = 0; attempt <= backoffs.length; attempt++) {
    try {
      return await attemptChain(env, messages, opts);
    } catch (e) {
      last = e;
      if (!llmConfigured(env) || attempt === backoffs.length) break;
      // Don't sleep into a deadline we've already missed — the retry would
      // start work the caller can no longer use, and burn the budget it needs
      // to send a degraded answer.
      if (opts.deadline != null && Date.now() + backoffs[attempt] >= opts.deadline) break;
      await new Promise((r) => setTimeout(r, backoffs[attempt]));
    }
  }
  throw last;
}
