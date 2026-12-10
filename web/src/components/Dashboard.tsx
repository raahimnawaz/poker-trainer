import { useState } from "react";
import {
  diverging, pct, pct0,
  type ComboRow, type DecisionRow, type LastScore, type SessionLog, type TableState,
} from "../api";
import { InferredRange } from "./InferredRange";
import { need, verdictColour } from "./dashboard-state";

/**
 * The slide-out dashboard.
 *
 * Six numbers first -- the ones you would actually glance at mid-hand -- then
 * three small charts, then everything else folded away. The four full bands
 * are still here, one click down, rather than stacked under the table.
 */
/** One reading per decision this hand, for the tiles' trend lines. */
export interface TrailPoint { equity: number | null; confidence: number | null }

export function Dashboard({ state, log, open, onClose, trail = [] }: {
  trail?: TrailPoint[];
  state: TableState;
  log: SessionLog | null;
  open: boolean;
  onClose: () => void;
}) {
  return (
    <>
      <div className={`drawer-scrim ${open ? "open" : ""}`} onClick={onClose} />
      <aside className={`drawer glass ${open ? "open" : ""}`} aria-hidden={!open}
             aria-label="dashboard">
        <div className="drawer-head">
          <span className="band-label" style={{ color: "var(--text-secondary)" }}>dashboard</span>
          <span className="muted" style={{ fontSize: "var(--t-11)" }}>
            hand {state.hand_id} &middot; {state.street.toLowerCase()}
          </span>
          <span style={{ marginLeft: "auto" }} className="kbd">D</span>
          <button onClick={onClose} aria-label="close dashboard">close</button>
        </div>

        <div className="drawer-body">
          <Vitals state={state} trail={trail} />

          {state.analysis && (
            <EquityCurve rows={state.analysis.distribution} need={need(state)} />
          )}

          <SessionLine decisions={log?.decisions ?? []} />
          <ByStreet byStreet={log?.by_street ?? {}} />

          <div>
            {state.last_score && (
              <details open>
                <summary className="band-label">last decision, every option</summary>
                <ScoreTable score={state.last_score} />
              </details>
            )}
            {state.analysis && (
              <details>
                <summary className="band-label">what they can have</summary>
                <InferredRange analysis={state.analysis} />
              </details>
            )}
            <details>
              <summary className="band-label">this hand</summary>
              <div style={{ paddingTop: "var(--s-2)" }}>
                {state.events.length === 0 && <div className="muted" style={{ fontSize: "var(--t-12)" }}>no action yet</div>}
                {state.events.map((e, i) => (
                  <div key={i} className="secondary" style={{ fontSize: "var(--t-12)" }}>{e}</div>
                ))}
              </div>
            </details>
            {log && log.worst.length > 0 && (
              <details>
                <summary className="band-label">worst decisions</summary>
                <div style={{ paddingTop: "var(--s-2)" }}>
                  {log.worst.slice(0, 5).map((d, i) => (
                    <div key={i} className="secondary" style={{ fontSize: "var(--t-12)" }}>
                      <span className="num">{d.hole.join(" ")}</span>
                      <span className="muted"> on {d.board.join(" ") || "preflop"}: you {d.chosen}, best {d.best}, </span>
                      <span className="num">{d.ev_gap.toFixed(1)}</span>
                      <span className="muted"> chips</span>
                    </div>
                  ))}
                </div>
              </details>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}


/* ------------------------------------------------------------ vitals */

function Vitals({ state, trail }: { state: TableState; trail: TrailPoint[] }) {
  const a = state.analysis;
  const eq = a?.equity.value ?? null;
  const req = need(state);
  const edge = eq !== null && req !== null ? eq - req : null;
  const last = state.last_score;
  const sess = state.session;
  const optimal = sess.decisions ? (sess.verdicts.optimal ?? 0) / sess.decisions : null;

  return (
    <div className="vitals">
      <Vital label="your equity" gold spark={trail.map((t) => t.equity)}
             value={eq === null ? "—" : pct(eq)}
             sub={a ? (a.equity.method === "exact" ? `exact, vs ${state.range.seat ?? "their"} inferred range`
               : `±${pct(a.equity.ci, 1)}, vs ${state.range.seat ?? "their"} inferred range`) : "no range read yet"} />
      <Vital label="equity needed"
             value={req === null ? "—" : pct(req)}
             sub={req === null ? "nothing to call" : `call ${state.to_call} into ${state.pot}`} />
      <Vital label="edge on a call"
             value={edge === null ? "—" : `${edge >= 0 ? "+" : ""}${(edge * 100).toFixed(1)}`}
             mark={edge === null ? undefined : edge >= 0 ? "var(--pos)" : "var(--neg)"}
             sub={edge === null ? "needs a bet to face" : edge >= 0 ? "points ahead of the price" : "points short of the price"} />
      <Vital label={state.range.seat ? `read on ${state.range.seat}` : "read on them"} spark={trail.map((t) => t.confidence)}
             value={a ? pct0(a.confidence) : "—"}
             sub={a ? `${a.observations} action${a.observations === 1 ? "" : "s"}, ${Math.round(a.combos_after)} combos left` : "they have not acted"} />
      <Vital label="last decision"
             value={last ? last.verdict : "—"}
             mark={last ? verdictColour(last.verdict) : undefined}
             sub={!last ? "quiz mode scores each one"
               : last.ev_gap > 0 ? `cost ${last.ev_gap.toFixed(1)} chips, best ${last.best}` : "the best option"} />
      <Vital label="chips given up"
             value={sess.chips_lost.toFixed(1)}
             sub={optimal === null ? "this session" : `${sess.decisions} decision${sess.decisions === 1 ? "" : "s"}, ${pct0(optimal)} optimal`} />
    </div>
  );
}

function Vital({ label, value, sub, gold, mark, spark }: {
  label: string; value: string; sub: string; gold?: boolean; mark?: string;
  spark?: (number | null)[];
}) {
  return (
    <div className="vital">
      <div className="band-label">{label}</div>
      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
        {mark && <span className="verdict-mark" style={{ background: mark }} />}
        <span className={`tile-value ${gold ? "gold" : ""}`}>{value}</span>
      </div>
      <div className="vital-sub">{sub}</div>
      {spark && <Spark values={spark} />}
    </div>
  );
}

/**
 * How a 0–1 number moved over this hand's decisions. Fixed 0–1 scale, so a
 * flat line means nothing changed rather than a zoomed-in wobble.
 */
function Spark({ values }: { values: (number | null)[] }) {
  const pts = values.map((v, i) => [i, v] as const).filter(([, v]) => v !== null) as [number, number][];
  if (pts.length < 2) return <svg className="spark" width="120" height="22" aria-hidden />;
  const W = 120, H = 22, n = values.length - 1;
  const x = (i: number) => 2 + (i / n) * (W - 4);
  const y = (v: number) => 2 + (1 - v) * (H - 4);
  const d = pts.map(([i, v], k) => `${k ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const [li, lv] = pts[pts.length - 1];
  return (
    <svg className="spark" viewBox={`0 0 ${W} ${H}`} width={W} height={H}
         role="img" aria-label={`this hand: ${pts.map(([, v]) => Math.round(v * 100)).join(", ")}%`}>
      <line x1="2" x2={W - 2} y1={y(0.5)} y2={y(0.5)} stroke="var(--line-subtle)" strokeDasharray="2 3"
            vectorEffect="non-scaling-stroke" />
      <path d={d} fill="none" stroke="var(--text-secondary)" strokeWidth="1.5"
            vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      <circle cx={x(li)} cy={y(lv)} r="2.5" fill="var(--gold-bright)" />
    </svg>
  );
}


/* ------------------------------------------------------------ charts */

/** Hero's equity against each combo still in their range, worst to best. */
function EquityCurve({ rows, need }: { rows: ComboRow[]; need: number | null }) {
  const [hover, setHover] = useState<ComboRow | null>(null);
  const shown = thin(rows, 80);
  if (!shown.length) return null;
  const ahead = rows.filter((r) => r.equity > 0.5).reduce((s, r) => s + r.weight, 0)
    / Math.max(1e-9, rows.reduce((s, r) => s + r.weight, 0));
  return (
    <div>
      <div className="chart-title">Your equity against each hand they can hold</div>
      <div
        style={{
          display: "flex", alignItems: "flex-end", gap: 1, height: 88,
          borderBottom: "1px solid var(--line)", position: "relative",
        }}
        onMouseLeave={() => setHover(null)}
      >
        {/* labels sit at the left, over the shortest bars: the curve is sorted ascending */}
        <RefLine at={0.5} label="50%" offset={0} />
        {need !== null && <RefLine at={need} label={`need ${pct0(need)}`} offset={34} gold />}
        {shown.map((c, i) => (
          <div
            key={`${c.combo}-${i}`}
            onMouseEnter={() => setHover(c)}
            style={{
              flex: 1, minWidth: 2,
              height: `${Math.max(2, c.equity * 100)}%`,
              background: diverging((c.equity - 0.5) * 2),
              borderRadius: "2px 2px 0 0",
              outline: hover === c ? "1px solid var(--text-primary)" : "none",
              cursor: "crosshair",
            }}
          />
        ))}
      </div>
      <div className="chart-readout num">
        {hover ? (
          <><span style={{ color: "var(--text-primary)" }}>{hover.combo}</span>
            <span className="muted"> · {hover.villain_hand} · you win </span>{pct(hover.equity)}</>
        ) : (
          <span className="muted">ahead of {pct0(ahead)} of their range · hover a bar</span>
        )}
      </div>
    </div>
  );
}

function RefLine({ at, label, offset, gold }: {
  at: number; label: string; offset: number; gold?: boolean;
}) {
  return (
    <div style={{
      position: "absolute", left: 0, right: 0, bottom: `${at * 100}%`,
      borderTop: `1px dashed ${gold ? "var(--gold-dim)" : "var(--line)"}`,
      pointerEvents: "none", zIndex: 1,
    }}>
      <span style={{
        position: "absolute", left: offset, top: -15, fontSize: 10,
        color: gold ? "var(--gold)" : "var(--text-muted)",
        background: "var(--bg-surface)", padding: "0 3px",
      }}>{label}</span>
    </div>
  );
}

/** Running total of chips given up, one step per scored decision. */
function SessionLine({ decisions }: { decisions: DecisionRow[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 400, H = 110, P = { l: 30, r: 8, t: 8, b: 18 };

  if (decisions.length === 0) {
    return (
      <div>
        <div className="chart-title">Chips given up, decision by decision</div>
        <div className="muted" style={{ fontSize: "var(--t-12)" }}>
          Nothing scored yet. Turn on quiz mode and act on a hand.
        </div>
      </div>
    );
  }

  const cum: number[] = [];
  decisions.reduce((s, d, i) => (cum[i] = s + d.ev_gap), 0);
  const top = Math.max(1, ...cum);
  const n = decisions.length;
  const x = (i: number) => P.l + (n === 1 ? (W - P.l - P.r) / 2 : (i / (n - 1)) * (W - P.l - P.r));
  const y = (v: number) => P.t + (1 - v / top) * (H - P.t - P.b);
  const path = cum.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const h = hover !== null ? decisions[hover] : null;

  return (
    <div>
      <div className="chart-title">Chips given up, decision by decision</div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block" }}
           onMouseLeave={() => setHover(null)}>
        <line x1={P.l} x2={W - P.r} y1={y(0)} y2={y(0)} stroke="var(--line)" />
        <line x1={P.l} x2={W - P.r} y1={y(top)} y2={y(top)} stroke="var(--line-subtle)" strokeDasharray="2 3" />
        <text x={P.l - 4} y={y(top) + 3} textAnchor="end" fontSize="9" fill="var(--text-muted)">{top.toFixed(0)}</text>
        <text x={P.l - 4} y={y(0) + 3} textAnchor="end" fontSize="9" fill="var(--text-muted)">0</text>
        {n > 1 && <>
          <text x={P.l} y={H - 4} fontSize="9" fill="var(--text-muted)">1</text>
          <text x={W - P.r} y={H - 4} textAnchor="end" fontSize="9" fill="var(--text-muted)">{n}</text>
        </>}
        {hover !== null && (
          <line x1={x(hover)} x2={x(hover)} y1={P.t} y2={H - P.b} stroke="var(--line-strong)" />
        )}
        <path d={path} fill="none" stroke="var(--text-secondary)" strokeWidth="2"
              strokeLinejoin="round" strokeLinecap="round" />
        {decisions.map((d, i) => d.verdict === "mistake" && (
          <circle key={i} cx={x(i)} cy={y(cum[i])} r="4" fill="var(--neg)"
                  stroke="var(--bg-surface)" strokeWidth="2" />
        ))}
        {decisions.map((_, i) => (
          <rect key={`hit-${i}`} x={x(i) - (W - P.l - P.r) / Math.max(1, n - 1) / 2} y={0}
                width={Math.max(8, (W - P.l - P.r) / Math.max(1, n - 1))} height={H}
                fill="transparent" onMouseEnter={() => setHover(i)} />
        ))}
      </svg>
      <div className="chart-readout num">
        {h ? (
          <><span style={{ color: "var(--text-primary)" }}>#{hover! + 1} {h.street.toLowerCase()}</span>
            <span className="muted"> · {h.hole.join(" ")} · you {h.chosen}, best {h.best} · </span>
            {h.ev_gap.toFixed(1)}<span className="muted"> chips</span></>
        ) : (
          <span className="muted">
            <span style={{ color: "var(--neg)" }}>●</span> mistake · total {cum[n - 1].toFixed(1)} over {n} decision{n === 1 ? "" : "s"}
          </span>
        )}
      </div>
    </div>
  );
}

const STREETS = ["PREFLOP", "FLOP", "TURN", "RIVER"];

function ByStreet({ byStreet }: { byStreet: Record<string, number> }) {
  const get = (s: string) => byStreet[s] ?? byStreet[s.toLowerCase()] ?? 0;
  const peak = Math.max(0.001, ...STREETS.map(get));
  if (Object.keys(byStreet).length === 0) return null;
  return (
    <div>
      <div className="chart-title">Chips given up by street</div>
      {STREETS.map((s) => (
        <div key={s} style={{ display: "flex", alignItems: "center", gap: "var(--s-2)", marginBottom: 4 }}
             title={`${s.toLowerCase()}: ${get(s).toFixed(1)} chips`}>
          <span className="secondary" style={{ width: 60, fontSize: "var(--t-12)" }}>{s.toLowerCase()}</span>
          <div style={{ flex: 1, height: 10 }}>
            <div style={{
              width: `${(get(s) / peak) * 100}%`, minWidth: get(s) > 0 ? 2 : 0, height: "100%",
              background: "var(--line-strong)", borderRadius: "0 4px 4px 0",
            }} />
          </div>
          <span className="num" style={{ width: 40, textAlign: "right", fontSize: "var(--t-12)" }}>
            {get(s).toFixed(1)}
          </span>
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------ details */

function ScoreTable({ score }: { score: LastScore }) {
  return (
    <div style={{ paddingTop: "var(--s-2)" }}>
      <div className="secondary" style={{ fontSize: "var(--t-12)" }}>
        you {score.chosen}
        {score.ev_gap > 0 && <> — best was <span className="num">{score.best}</span>,
          costing <span className="num">{score.ev_gap.toFixed(2)}</span> chips</>}
      </div>
      <table className="num" style={{ marginTop: "var(--s-2)", borderCollapse: "collapse", fontSize: "var(--t-12)", width: "100%" }}>
        <thead>
          <tr className="muted" style={{ textAlign: "left" }}>
            <th style={{ padding: "2px 12px 4px 0", fontWeight: 500 }}>option</th>
            <th style={{ padding: "2px 12px 4px 0", fontWeight: 500 }}>EV</th>
            <th style={{ padding: "2px 12px 4px 0", fontWeight: 500 }}>they fold</th>
            <th style={{ padding: "2px 12px 4px 0", fontWeight: 500 }}>re-raise</th>
            <th style={{ padding: "2px 0 4px 0", fontWeight: 500 }}>equity if called</th>
          </tr>
        </thead>
        <tbody>
          {score.options.map((o) => (
            <tr key={o.action} style={{
              color: o.action === score.chosen ? "var(--gold-bright)" : "var(--text-primary)",
            }}>
              <td style={{ padding: "2px 12px 2px 0" }}>
                {o.action}
                {o.pot_fraction !== null && (
                  <span className="muted"> · {o.pot_fraction.toFixed(2)}×</span>
                )}
              </td>
              <td style={{ padding: "2px 12px 2px 0" }}>{o.ev >= 0 ? "+" : ""}{o.ev.toFixed(2)}</td>
              <td className="secondary" style={{ padding: "2px 12px 2px 0" }}>
                {o.fold_equity === null ? "—" : pct0(o.fold_equity)}
              </td>
              <td className="secondary" style={{ padding: "2px 12px 2px 0" }}>
                {o.reraise === null ? "—" : pct0(o.reraise)}
              </td>
              <td className="secondary" style={{ padding: "2px 0" }}>
                {o.equity_when_called === null ? "—" : pct0(o.equity_when_called)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted" style={{ fontSize: "var(--t-11)", marginBottom: 0 }}>
        Fold and re-raise frequencies come from the opponent's own policy
        against the range they have shown, not from a slider. A raise's EV
        counts their re-raises too, with your better answer to each: fold, or
        call against the hands that re-raise.
      </p>
    </div>
  );
}

function thin<T>(rows: T[], n: number): T[] {
  if (rows.length <= n) return rows;
  const step = rows.length / n;
  return Array.from({ length: n }, (_, i) => rows[Math.floor(i * step)]);
}
