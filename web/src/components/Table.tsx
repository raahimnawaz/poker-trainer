import { useCallback, useEffect, useState } from "react";
import {
  act, fetchLog, newTable, nextHand, pct0,
  PERSONAS, type LegalAction, type Replay, type ReplayFrame, type SessionLog, type TableState,
} from "../api";
import { Replayer } from "./Replayer";
import { frameView } from "./replay-view";
import type { TrailPoint } from "./Dashboard";
import { Felt } from "./Felt";
import { BetSizer } from "./BetSizer";
import { Dashboard } from "./Dashboard";
import { need, useDrawer, verdictColour } from "./dashboard-state";

/**
 * Play mode: the felt, the action bar, and the dashboard in a drawer.
 *
 * The dashboard is not a separate tool: villain's range is inferred from
 * their own play, so its numbers move as they act. It slides over the side
 * of the page so the table stays in view while you check it.
 */
export function Table() {
  const [state, setState] = useState<TableState | null>(null);
  const [log, setLog] = useState<SessionLog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [quiz, setQuiz] = useState(true);
  const [seats, setSeats] = useState<string[]>(["lag"]);
  const [drawer, setDrawer] = useDrawer();
  // replay: which step of the finished hand is on the felt (null = the end)
  const [step, setStep] = useState<number | null>(null);
  const [replay, setReplay] = useState<Replay | null>(null);
  // this hand's equity and read at each of your decisions, for the tiles
  const [trail, setTrail] = useState<{ hand: number; points: TrailPoint[] }>({ hand: 0, points: [] });
  const [hint, setHint] = useState(() => {
    try { return localStorage.getItem("size-hint") === "1"; } catch { return false; }
  });
  const toggleHint = () => setHint((h) => {
    try { localStorage.setItem("size-hint", h ? "0" : "1"); } catch { /* private mode */ }
    return !h;
  });

  // Playback: a reply can hold several actions and a new street. Show them
  // one at a time, so you can follow who did what, before the live table.
  const [play, setPlay] = useState<{ frames: ReplayFrame[]; i: number } | null>(null);
  useEffect(() => {
    if (!play) return;
    const f = play.frames[play.i];
    const prev = play.frames[play.i - 1];
    // a new street gets a beat longer, so the cards have time to land
    const ms = prev && prev.street !== f.street ? STEP_MS + 450 : STEP_MS;
    const t = window.setTimeout(() => setPlay((p) =>
      p && p.i + 1 < p.frames.length ? { ...p, i: p.i + 1 } : null), ms);
    return () => window.clearTimeout(t);
  }, [play]);

  const guard = useCallback(async (fn: () => Promise<TableState>) => {
    setBusy(true);
    setError(null);
    try {
      const next = await fn();
      const steps = reduceMotion() ? [] : next.steps ?? [];
      // the last step is the live table itself, so only play what comes before
      setPlay(steps.length > 1 ? { frames: steps.slice(0, -1), i: 0 } : null);
      setState(next);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, []);

  const start = () => guard(() => newTable(seats, quiz));

  useEffect(() => { start(); /* eslint-disable-next-line */ }, []);

  // The session charts read the decision log. Refetch only when a new
  // decision has been scored, not on every state change.
  const tableId = state?.table_id;
  const decisions = state?.session.decisions ?? 0;
  useEffect(() => {
    if (!tableId) return;
    let live = true;
    fetchLog(tableId).then((l) => { if (live) setLog(l); }).catch(() => {});
    return () => { live = false; };
  }, [tableId, decisions]);

  // A new hand starts back at the live table, with an empty trail.
  const handId = state?.hand_id;
  useEffect(() => { setStep(null); }, [handId]);
  const a = state?.analysis;
  const point = a ? `${a.equity.value}|${a.confidence}` : null;
  useEffect(() => {
    if (handId === undefined) return;
    setTrail((t) => {
      const points = t.hand === handId ? t.points : [];
      if (!a) return { hand: handId, points };
      const p = { equity: a.equity.value, confidence: a.confidence };
      const last = points[points.length - 1];
      if (last && last.equity === p.equity && last.confidence === p.confidence) return { hand: handId, points };
      return { hand: handId, points: [...points, p] };
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [handId, point]);

  // No polling loop here on purpose. The API runs every bot before it
  // responds, so a reply is always either hero's turn or a finished hand.

  if (!state) {
    return <div className="panel" style={{ padding: "var(--s-6)" }}>
      {error ?? "dealing…"}
    </div>;
  }

  const hero = state.seats.find((s) => s.is_hero);
  const heroMax = hero ? hero.stack + hero.committed : 0;
  const eq = state.analysis?.equity.value ?? null;
  const req = need(state);
  const last = state.last_score;

  return (
    <div style={{ display: "grid", gap: "var(--s-3)" }}>
      {/* ---- setup ---- */}
      <section className="panel" style={{ padding: "var(--s-2) var(--s-4)" }}>
        <div style={{ display: "flex", gap: "var(--s-3)", alignItems: "center", flexWrap: "wrap" }}>
          <span className="band-label">opponents</span>
          {PERSONAS.map((p) => {
            const on = seats.includes(p);
            return (
              <button
                key={p}
                onClick={() => setSeats((s) =>
                  on ? s.filter((x) => x !== p) : [...s, p].slice(0, 5))}
                style={{
                  borderColor: on ? "var(--gold)" : "var(--line)",
                  color: on ? "var(--gold-bright)" : "var(--text-secondary)",
                  fontSize: "var(--t-12)",
                }}
              >
                {p}
              </button>
            );
          })}
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "var(--t-12)" }}
                 className="secondary">
            <input type="checkbox" checked={quiz}
                   onChange={(e) => setQuiz(e.target.checked)} />
            quiz mode
          </label>
          <button onClick={start} style={{ marginLeft: "auto", fontSize: "var(--t-12)" }}>new session</button>
        </div>
      </section>

      {error && (
        <div className="panel" style={{ padding: "var(--s-3)", borderColor: "var(--neg)", color: "var(--neg)" }}>
          {error}
        </div>
      )}

      <div className={step !== null ? "replaying" : ""}>
        <Felt state={play
          ? frameView(state, play.frames[play.i], false)
          : step !== null && replay && replay.hand_id === state.hand_id && replay.frames[step]
          ? frameView(state, replay.frames[step], step === replay.frames.length - 1)
          : state} />
      </div>

      {!play && <Replayer state={state} step={step}
                onStep={(s, r) => { setReplay(r); setStep(s); }} />}

      {/* ---- action ---- */}
      <section className="panel action-bar">
        {play ? (
          <span className="muted" style={{ fontSize: "var(--t-12)" }}>
            {play.frames[play.i].label}…
            <button onClick={() => setPlay(null)} style={{ marginLeft: 10, fontSize: "var(--t-11)", padding: "1px 8px" }}>
              skip
            </button>
          </span>
        ) : state.finished ? (
          <>
            <button className="act act-primary" onClick={() => guard(() => nextHand(state.table_id))}
                    disabled={busy} autoFocus>
              next hand
            </button>
            <span className="muted" style={{ fontSize: "var(--t-12)" }}>
              {Object.keys(state.revealed).length ? "showdown" : "hand over"}
            </span>
          </>
        ) : state.your_turn ? (
          <>
            {/* fold / check / call; sizes go through the sizer, or these
                buttons when the only size left is all-in */}
            {state.legal
              .filter((a) => !state.raise_bounds || (a.type !== "bet" && a.type !== "raise"))
              .map((a) => (
                <button key={a.label} disabled={busy}
                        onClick={() => guard(() => act(state.table_id, a))}
                        className={`act glass-interactive ${a.type === "fold" ? "act-fold" : ""}
                                    ${a.type === "bet" || a.type === "raise" ? "act-primary" : ""}`}>
                  {actionLabel(a, heroMax, Math.min(state.to_call, hero?.stack ?? 0))}
                </button>
              ))}
            {state.raise_bounds && hero && (
              <BetSizer
                key={`${state.hand_id}-${state.street}-${state.raise_bounds.min}-${state.raise_bounds.max}`}
                type={state.raise_bounds.type}
                min={state.raise_bounds.min} max={state.raise_bounds.max}
                pot={state.pot} owed={state.to_call}
                currentBet={state.to_call + hero.committed}
                busy={busy} tableId={state.table_id} hint={hint} villain={state.range.seat}
                onAct={(a) => guard(() => act(state.table_id, a))} />
            )}
          </>
        ) : (
          <span className="muted" style={{ fontSize: "var(--t-12)" }}>waiting on the table…</span>
        )}

        {last && (
          <span className="verdict" title={`you ${last.chosen}, best ${last.best}`}>
            <span className="verdict-mark" style={{ background: verdictColour(last.verdict) }} />
            <span>{last.verdict}</span>
            {last.ev_gap > 0 && <span className="muted num">−{last.ev_gap.toFixed(1)}</span>}
          </span>
        )}

        <span style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: "var(--s-3)" }}>
          <span className="muted num" style={{ fontSize: "var(--t-12)" }}>
            {eq !== null && <>equity <span style={{ color: "var(--text-primary)" }}>{pct0(eq)}</span></>}
            {req !== null && <>{eq !== null && " · "}need <span style={{ color: "var(--text-primary)" }}>{pct0(req)}</span></>}
          </span>
          <button onClick={toggleHint} aria-pressed={hint}
                  title="show how their range answers the size you pick (gives the quiz away)"
                  style={{ borderColor: hint ? "var(--gold)" : "var(--line)", fontSize: "var(--t-12)" }}>
            hint
          </button>
          <button onClick={() => setDrawer((o) => !o)}
                  style={{ borderColor: drawer ? "var(--gold)" : "var(--line)" }}>
            dashboard <span className="kbd" style={{ marginLeft: 4 }}>D</span>
          </button>
        </span>
      </section>

      <Dashboard state={state} log={log} open={drawer} onClose={() => setDrawer(false)}
                 trail={trail.hand === state.hand_id ? trail.points : []} />
    </div>
  );
}

/** Time each played-back action stays on the felt. */
const STEP_MS = 750;

function reduceMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** A call's `amount` is the street total after calling; show what it costs. */
function actionLabel(a: LegalAction, heroMax: number, owed: number): string {
  if ((a.type === "bet" || a.type === "raise") && a.amount === heroMax) return `all in ${a.amount}`;
  if (a.type === "call") return `call ${owed}`;
  return a.label;
}
