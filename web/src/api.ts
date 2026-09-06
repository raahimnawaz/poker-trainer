export interface Equity {
  value: number;
  win: number;
  tie: number;
  method: "exact" | "sampled";
  ci: number;
  ci_low: number;
  ci_high: number;
  trials: number;
}

export interface ComboRow {
  combo: string;
  weight: number;
  equity: number;
  villain_hand: string;
}

export interface RunoutRow {
  card: string;
  equity: number;
  delta: number;
  is_out: boolean;
  is_disaster: boolean;
}

export interface Analysis {
  hero: string[];
  board: string[];
  equity: Equity;
  range: {
    text: string;
    grid: Record<string, number>;
    survival: Record<string, number>;
    combos_before: number;
    combos_after: number;
    fraction_removed: number;
    categories: Record<string, number>;
    crushing: number;
    crushed_by: number;
  };
  blockers: {
    per_card: Record<string, number>;
    categories: Record<string, number>;
  };
  distribution: ComboRow[];
  decision: {
    required: number;
    pot_odds: string;
    ev_call: number;
    ev_fold: number;
    mdf: number;
    alpha: number;
    spr: number;
    margin: number;
    best_action: string;
    bluff_to_value: string | null;
    shortcut: {
      outs: number;
      streets: number;
      estimate: number;
      error: number;
    };
  };
  runouts: RunoutRow[];
  outs: number;
  ahead: boolean;
  timings_ms: Record<string, number>;
}

export interface AnalyzeRequest {
  hero: string;
  board: string;
  range: string;
  pot: number;
  to_call: number;
  stack: number;
  runouts?: boolean;
}

const BASE = import.meta.env.DEV ? "http://localhost:8000" : "";

export async function analyze(req: AnalyzeRequest): Promise<Analysis> {
  const res = await fetch(`${BASE}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail ?? "analysis failed");
  }
  return res.json();
}

/* ---------------------------------------------------------------- format */

export const pct = (x: number, dp = 1) => `${(x * 100).toFixed(dp)}%`;
export const pct0 = (x: number) => `${Math.round(x * 100)}%`;
export const signedPct = (x: number, dp = 1) =>
  `${x >= 0 ? "+" : ""}${(x * 100).toFixed(dp)}%`;

export const SUIT_GLYPH: Record<string, string> = {
  s: "♠",
  h: "♥",
  d: "♦",
  c: "♣",
};

export const suitVar = (suit: string) => `var(--suit-${suit})`;

/**
 * Map a value in [-1, 1] onto the validated diverging scale.
 *
 * Blue for positive, red for negative, neutral at exactly zero. The caller
 * must normalise symmetrically so that zero really is the midpoint -- a
 * diverging scale whose middle is not the meaningful zero is just a
 * misleading two-colour ramp.
 */
export function diverging(t: number): string {
  const clamped = Math.max(-1, Math.min(1, t));
  const mid = [58, 63, 71];
  const pos = [59, 130, 246];
  const neg = [220, 59, 65];
  const target = clamped >= 0 ? pos : neg;
  const k = Math.abs(clamped);
  const c = mid.map((m, i) => Math.round(m + (target[i] - m) * k));
  return `rgb(${c[0]} ${c[1]} ${c[2]})`;
}
