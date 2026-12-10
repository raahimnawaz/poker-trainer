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

/* ------------------------------------------------------------ the table */

export interface Seat {
  name: string;
  stack: number;
  committed: number;
  folded: boolean;
  all_in: boolean;
  is_hero: boolean;
  persona: string | null;
  to_act: boolean;
  /** Session tracking stats for this seat, as a HUD shows them. */
  hud: { hands: number; vpip: number | null; pfr: number | null; af: number | null } | null;
}

export interface LegalAction {
  type: string;
  amount: number;
  label: string;
}

export interface ScoredOption {
  action: string;
  ev: number;
  fold_equity: number | null;
  equity_when_called: number | null;
  /** Share of their range that re-raises this size. */
  reraise: number | null;
  /** Bets and raises only: the size as a fraction of the pot after calling. */
  pot_fraction: number | null;
}

export interface LastScore {
  chosen: string;
  best: string;
  ev_gap: number;
  verdict: "optimal" | "close" | "mistake";
  equity: number;
  options: ScoredOption[];
}

/** The dashboard bands, computed against the *inferred* range. */
export interface GameAnalysis {
  equity: { value: number; method: string; ci: number; trials: number };
  categories: Record<string, number>;
  crushing: number;
  crushed_by: number;
  grid: Record<string, number>;
  survival: Record<string, number>;
  combos_after: number;
  distribution: ComboRow[];
  confidence: number;
  observations: number;
}

export interface TableState {
  table_id: string;
  hand_id: number;
  quiz: boolean;
  street: string;
  finished: boolean;
  your_turn: boolean;
  hero: string[];
  board: string[];
  pot: number;
  to_call: number;
  /** Index into `seats` of the dealer button. */
  button: number;
  blinds: [number, number];
  seats: Seat[];
  legal: LegalAction[];
  /** Any whole-chip total from min to max is a legal bet or raise. */
  raise_bounds: { type: "bet" | "raise"; min: number; max: number } | null;
  events: string[];
  revealed: Record<string, string[]>;
  /** Set once the hand is over: who won, and each shown hand in words. */
  showdown: Showdown | null;
  /** What happened since you last acted, for playing back one step at a time. */
  steps?: ReplayFrame[];
  range: {
    text: string;
    /** Name of the opponent the read, the scoring and the hint are about. */
    seat: string | null;
    confidence: number;
    observations: number;
    combos: number;
  };
  analysis: GameAnalysis | null;
  last_score: LastScore | null;
  session: {
    decisions: number;
    chips_lost: number;
    verdicts: Record<string, number>;
  };
}

export interface Showdown {
  winners: string[];
  hands: Record<string, { name: string; best: string[] }>;
}

export interface ReplayFrame {
  label: string;
  actor: number | null;
  street: string;
  board: string[];
  pot: number;
  to_act: number | null;
  seats: { stack: number; committed: number; folded: boolean; all_in: boolean }[];
  confidence: number;
  /** Hero's equity against villain's range as it stood then; null if unknown. */
  equity: number | null;
}

export interface Replay {
  hand_id: number;
  hero: string[];
  frames: ReplayFrame[];
}

export interface SizePreview {
  amount: number;
  fold: number;
  continue: number;
  call: number;
  reraise: number;
  equity_when_called: number | null;
  pot_fraction: number;
}

export interface DecisionRow {
  hand_id: number;
  street: string;
  hole: string[];
  board: string[];
  chosen: string;
  best: string;
  ev_gap: number;
  verdict: string;
  equity: number;
  features: Record<string, number>;
}

export interface SessionLog {
  decisions: DecisionRow[];
  chips_lost: number;
  verdicts: Record<string, number>;
  worst: DecisionRow[];
  by_street: Record<string, number>;
  by_position: Record<string, number>;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const b = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(b.detail ?? "request failed");
  }
  return res.json();
}

export const newTable = (opponents: string[], quiz: boolean) =>
  post<TableState>("/api/game/new", { opponents, quiz, starting_stack: 200 });

export const act = (table_id: string, a: LegalAction) =>
  post<TableState>("/api/game/act", { table_id, type: a.type, amount: a.amount });

export const nextHand = (table_id: string) =>
  post<TableState>(`/api/game/next?table_id=${table_id}`, {});

export async function fetchLog(table_id: string): Promise<SessionLog> {
  const res = await fetch(`${BASE}/api/game/log?table_id=${table_id}`);
  if (!res.ok) throw new Error("could not load the session log");
  return res.json();
}

export const PERSONAS = ["nit", "tag", "lag", "station", "maniac"] as const;

export async function fetchReplay(table_id: string): Promise<Replay> {
  const res = await fetch(`${BASE}/api/game/replay?table_id=${table_id}`);
  if (!res.ok) throw new Error("could not load the replay");
  return res.json();
}

export const previewSize = (table_id: string, amount: number) =>
  post<SizePreview>("/api/game/preview", { table_id, amount });
