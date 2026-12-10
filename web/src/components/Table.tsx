import { useCallback, useEffect, useState } from "react";
import {
  act, fetchLog, newTable, nextHand, pct0,
  PERSONAS, type LegalAction, type SessionLog, type TableState,
} from "../api";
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

  const guard = useCallback(async (fn: () => Promise<TableState>) => {
    setBusy(true);
    setError(null);
    try {
      setState(await fn());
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

      <Felt state={state} />

      {/* ---- action ---- */}
      <section className="panel action-bar">
        {state.finished ? (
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
                busy={busy}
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
          <button onClick={() => setDrawer((o) => !o)}
                  style={{ borderColor: drawer ? "var(--gold)" : "var(--line)" }}>
            dashboard <span className="kbd" style={{ marginLeft: 4 }}>D</span>
          </button>
        </span>
      </section>

      <Dashboard state={state} log={log} open={drawer} onClose={() => setDrawer(false)} />
    </div>
  );
}

/** A call's `amount` is the street total after calling; show what it costs. */
function actionLabel(a: LegalAction, heroMax: number, owed: number): string {
  if ((a.type === "bet" || a.type === "raise") && a.amount === heroMax) return `all in ${a.amount}`;
  if (a.type === "call") return `call ${owed}`;
  return a.label;
}
