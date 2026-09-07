import { useCallback, useEffect, useState } from "react";
import {
  act, fetchLog, newTable, nextHand, pct0,
  PERSONAS, type LastScore, type SessionLog, type TableState,
} from "../api";
import { CardRow } from "./CardChip";
import { InferredRange } from "./InferredRange";

/**
 * The table.
 *
 * The dashboard beside it is not a separate tool: villain's range is inferred
 * from their own play, so the grid narrows as they act. That is why there is
 * no range input here -- there is nothing to type.
 */
export function Table() {
  const [state, setState] = useState<TableState | null>(null);
  const [log, setLog] = useState<SessionLog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [quiz, setQuiz] = useState(true);
  const [seats, setSeats] = useState<string[]>(["lag"]);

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

  // No polling loop here on purpose. The API runs every bot before it
  // responds, so a reply is always either hero's turn or a finished hand.
  // A poll guarded on `busy` would also spin forever if that invariant ever
  // broke, since re-running it flips `busy` and retriggers the effect.

  if (!state) {
    return <div className="panel" style={{ padding: "var(--s-6)" }}>
      {error ?? "dealing…"}
    </div>;
  }

  const showdown = Object.keys(state.revealed).length > 0;

  return (
    <div style={{ display: "grid", gap: "var(--s-3)" }}>
      {/* ---- setup ---- */}
      <section className="panel" style={{ padding: "var(--s-3) var(--s-4)" }}>
        <div style={{ display: "flex", gap: "var(--s-4)", alignItems: "center", flexWrap: "wrap" }}>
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
            quiz mode — score every decision
          </label>
          <button onClick={start} style={{ marginLeft: "auto" }}>new session</button>
        </div>
      </section>

      {error && (
        <div className="panel" style={{ padding: "var(--s-3)", borderColor: "var(--neg)", color: "var(--neg)" }}>
          {error}
        </div>
      )}

      {/* ---- the felt ---- */}
      <section className="panel" style={{ padding: "var(--s-4)" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <span className="band-label">
            hand {state.hand_id} &middot; {state.street.toLowerCase()}
          </span>
          <span className="muted num" style={{ fontSize: "var(--t-12)" }}>
            pot <span className="tile-value" style={{ fontSize: "var(--t-14)" }}>{state.pot}</span>
            {state.to_call > 0 && <> &middot; to call <span className="tile-value" style={{ fontSize: "var(--t-14)" }}>{state.to_call}</span></>}
          </span>
        </div>

        <div style={{ display: "flex", gap: "var(--s-6)", marginTop: "var(--s-3)", flexWrap: "wrap" }}>
          <div>
            <div className="band-label">board</div>
            <div style={{ marginTop: 4, minHeight: 34 }}>
              <CardRow cards={state.board} size="lg" empty="preflop" />
            </div>
            <div className="band-label" style={{ marginTop: "var(--s-3)" }}>your hand</div>
            <div style={{ marginTop: 4 }}><CardRow cards={state.hero} size="lg" /></div>
          </div>

          <div style={{ flex: 1, minWidth: 220 }}>
            {state.seats.map((s) => (
              <div key={s.name} style={{
                display: "flex", alignItems: "center", gap: "var(--s-2)",
                padding: "3px 0", fontSize: "var(--t-12)",
                opacity: s.folded ? 0.4 : 1,
              }}>
                <span style={{
                  width: 6, height: 6, borderRadius: 3,
                  background: s.to_act ? "var(--gold)" : "transparent",
                }} />
                <span style={{ width: 90, color: s.is_hero ? "var(--gold-bright)" : "var(--text-primary)" }}>
                  {s.name}
                </span>
                <span className="num secondary" style={{ width: 46, textAlign: "right" }}>{s.stack}</span>
                {s.committed > 0 && <span className="num muted">+{s.committed}</span>}
                {s.folded && <span className="muted">folded</span>}
                {s.all_in && <span className="muted">all in</span>}
                {showdown && state.revealed[s.name] && (
                  <CardRow cards={state.revealed[s.name]} size="sm" />
                )}
              </div>
            ))}
          </div>

          <div style={{ minWidth: 190 }}>
            <div className="band-label">this hand</div>
            {state.events.length === 0 && <div className="muted" style={{ fontSize: "var(--t-12)" }}>no action yet</div>}
            {state.events.map((e, i) => (
              <div key={i} className="secondary" style={{ fontSize: "var(--t-11)" }}>{e}</div>
            ))}
          </div>
        </div>

        {/* ---- action ---- */}
        <div style={{
          display: "flex", gap: "var(--s-2)", marginTop: "var(--s-4)",
          paddingTop: "var(--s-3)", borderTop: "1px solid var(--line-subtle)",
          flexWrap: "wrap", alignItems: "center",
        }}>
          {state.finished ? (
            <>
              <button onClick={() => guard(() => nextHand(state.table_id))}
                      style={{ borderColor: "var(--gold)", color: "var(--gold-bright)" }}>
                next hand
              </button>
              <span className="muted" style={{ fontSize: "var(--t-12)" }}>
                {showdown ? "showdown" : "hand over"}
              </span>
            </>
          ) : state.your_turn ? (
            state.legal.map((a) => (
              <button key={a.label} disabled={busy}
                      onClick={() => guard(() => act(state.table_id, a))}
                      className="glass-interactive"
                      style={{ minWidth: 92, padding: "var(--s-2) var(--s-3)" }}>
                {a.label}
              </button>
            ))
          ) : (
            <span className="muted" style={{ fontSize: "var(--t-12)" }}>waiting on the table…</span>
          )}

          <span style={{ marginLeft: "auto", fontSize: "var(--t-11)" }} className="muted num">
            {state.session.decisions} decisions &middot; {state.session.chips_lost} chips given up
          </span>
        </div>
      </section>

      {state.last_score && <ScoreCard score={state.last_score} />}

      {state.analysis && <InferredRange analysis={state.analysis} />}

      <section className="panel" style={{ padding: "var(--s-3) var(--s-4)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "var(--s-3)" }}>
          <span className="band-label">session</span>
          <button onClick={async () => setLog(await fetchLog(state.table_id))}
                  style={{ fontSize: "var(--t-11)" }}>
            where am I losing?
          </button>
        </div>
        {log && <Leaks log={log} />}
      </section>
    </div>
  );
}

/** Quiz feedback: what each option was worth, and what this one cost. */
function ScoreCard({ score }: { score: LastScore }) {
  const tone = score.verdict === "optimal" ? "var(--pos)"
    : score.verdict === "mistake" ? "var(--neg)" : "var(--text-primary)";
  return (
    <section className="panel" style={{ padding: "var(--s-4)" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s-3)", flexWrap: "wrap" }}>
        <span className="band-label">your last decision</span>
        <span className="num" style={{ fontSize: "var(--t-16)", fontWeight: 700, color: tone }}>
          {score.verdict.toUpperCase()}
        </span>
        <span className="secondary" style={{ fontSize: "var(--t-12)" }}>
          you {score.chosen}
          {score.ev_gap > 0 && <> — best was <span className="num">{score.best}</span>,
            costing <span className="num">{score.ev_gap.toFixed(2)}</span> chips</>}
        </span>
      </div>

      <table className="num" style={{ marginTop: "var(--s-3)", borderCollapse: "collapse", fontSize: "var(--t-12)" }}>
        <thead>
          <tr className="muted" style={{ textAlign: "left" }}>
            <th style={{ padding: "2px 20px 4px 0", fontWeight: 500 }}>option</th>
            <th style={{ padding: "2px 20px 4px 0", fontWeight: 500 }}>EV</th>
            <th style={{ padding: "2px 20px 4px 0", fontWeight: 500 }}>they fold</th>
            <th style={{ padding: "2px 0 4px 0", fontWeight: 500 }}>your equity if called</th>
          </tr>
        </thead>
        <tbody>
          {score.options.map((o) => (
            <tr key={o.action} style={{
              color: o.action === score.chosen ? "var(--gold-bright)" : "var(--text-primary)",
            }}>
              <td style={{ padding: "2px 20px 2px 0" }}>{o.action}</td>
              <td style={{ padding: "2px 20px 2px 0" }}>
                {o.ev >= 0 ? "+" : ""}{o.ev.toFixed(2)}
              </td>
              <td className="secondary" style={{ padding: "2px 20px 2px 0" }}>
                {o.fold_equity === null ? "—" : pct0(o.fold_equity)}
              </td>
              <td className="secondary" style={{ padding: "2px 0" }}>
                {o.equity_when_called === null ? "—" : pct0(o.equity_when_called)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted" style={{ fontSize: "var(--t-11)", marginBottom: 0 }}>
        Fold frequencies are computed from the opponent's own policy against the
        range they have shown, not guessed from a slider.
      </p>
    </section>
  );
}

function Leaks({ log }: { log: SessionLog }) {
  const rows = Object.entries(log.by_street);
  const worst = log.worst.slice(0, 4);
  return (
    <div style={{ display: "flex", gap: "var(--s-6)", marginTop: "var(--s-3)", flexWrap: "wrap" }}>
      <div style={{ minWidth: 200 }}>
        <div className="band-label">chips given up by street</div>
        {rows.map(([street, lost]) => (
          <div key={street} style={{ display: "flex", gap: "var(--s-2)", fontSize: "var(--t-12)" }}>
            <span className="secondary" style={{ width: 66 }}>{street}</span>
            <span className="num">{lost.toFixed(1)}</span>
          </div>
        ))}
        {rows.length === 0 && <div className="muted" style={{ fontSize: "var(--t-12)" }}>nothing logged yet</div>}
      </div>
      <div style={{ flex: 1, minWidth: 260 }}>
        <div className="band-label">worst decisions</div>
        {worst.map((d, i) => (
          <div key={i} className="secondary" style={{ fontSize: "var(--t-12)" }}>
            <span className="num">{d.hole.join(" ")}</span>
            <span className="muted"> on {d.board.join(" ") || "preflop"} — you {d.chosen}, </span>
            <span className="num">{d.ev_gap.toFixed(1)}</span>
            <span className="muted"> chips</span>
          </div>
        ))}
        {worst.length === 0 && <div className="muted" style={{ fontSize: "var(--t-12)" }}>nothing logged yet</div>}
      </div>
    </div>
  );
}
