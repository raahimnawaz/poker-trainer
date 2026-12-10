import { useEffect, useState } from "react";
import { fetchReplay, pct0, type Replay, type ReplayFrame, type TableState } from "../api";

/**
 * Step back through the hand once it is over: every action, with your equity
 * against their range as it stood at that moment.
 */
export function Replayer({ state, step, onStep }: {
  state: TableState;
  step: number | null;
  onStep: (s: number | null, replay: Replay | null) => void;
}) {
  const [replay, setReplay] = useState<Replay | null>(null);
  const handId = state.hand_id;
  const tableId = state.table_id;
  const finished = state.finished;

  useEffect(() => {
    if (!finished) return;
    let live = true;
    fetchReplay(tableId).then((r) => { if (live) setReplay(r); }).catch(() => {});
    return () => { live = false; };
  }, [tableId, handId, finished]);

  const frames = replay && replay.hand_id === handId ? replay.frames : null;

  useEffect(() => {
    if (!frames) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT") return;
      const last = frames.length - 1;
      const at = step ?? last;
      if (e.key === "ArrowLeft") onStep(Math.max(0, at - 1), replay);
      if (e.key === "ArrowRight") onStep(at + 1 >= last ? null : at + 1, replay);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [frames, step, onStep, replay]);

  if (!finished || !frames) return null;
  const last = frames.length - 1;
  const at = step ?? last;

  return (
    <section className="panel replayer">
      <div className="replayer-head">
        <span className="band-label">replay</span>
        <span className="muted" style={{ fontSize: "var(--t-12)" }}>
          step {at + 1} of {frames.length} &middot; {frames[at].label}
        </span>
        <span style={{ marginLeft: "auto", display: "flex", gap: 4 }}>
          <button onClick={() => onStep(Math.max(0, at - 1), replay)} disabled={at === 0}
                  aria-label="previous step">‹</button>
          <button onClick={() => onStep(at + 1 >= last ? null : at + 1, replay)}
                  disabled={at === last} aria-label="next step">›</button>
          <button onClick={() => onStep(null, replay)} disabled={step === null}>end</button>
        </span>
      </div>
      <EquityTrail frames={frames} at={at} onPick={(i) => onStep(i === last ? null : i, replay)} />
    </section>
  );
}

/** Your equity at each step, as a line; click a step to jump to it. */
function EquityTrail({ frames, at, onPick }: {
  frames: ReplayFrame[]; at: number; onPick: (i: number) => void;
}) {
  const W = 600, H = 74, P = { l: 6, r: 6, t: 10, b: 18 };
  const n = frames.length;
  const x = (i: number) => P.l + (n === 1 ? 0 : (i / (n - 1)) * (W - P.l - P.r));
  const y = (v: number) => P.t + (1 - v) * (H - P.t - P.b);
  const pts = frames.map((f, i) => f.equity === null ? null : [x(i), y(f.equity)] as const);
  const path = pts.reduce((d, p, i) => {
    if (!p) return d;
    const prev = pts[i - 1];
    return d + `${prev ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`;
  }, "");
  // street changes get a tick, so the line reads as preflop / flop / turn / river
  const breaks = frames.map((f, i) => i > 0 && f.street !== frames[i - 1].street ? i : -1)
    .filter((i) => i > 0);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block", marginTop: 6 }}
         role="img" aria-label="your equity at each step of the hand">
      <line x1={P.l} x2={W - P.r} y1={y(0.5)} y2={y(0.5)} stroke="var(--line)" strokeDasharray="2 3" />
      <text x={W - P.r} y={y(0.5) - 3} textAnchor="end" fontSize="9" fill="var(--text-muted)">50%</text>
      {breaks.map((i) => (
        <g key={i}>
          <line x1={x(i) - 0.5} x2={x(i) - 0.5} y1={P.t} y2={H - P.b} stroke="var(--line-subtle)" />
          <text x={x(i)} y={H - 5} fontSize="9" fill="var(--text-muted)">
            {frames[i].street.toLowerCase()}
          </text>
        </g>
      ))}
      <path d={path} fill="none" stroke="var(--text-secondary)" strokeWidth="2"
            strokeLinejoin="round" strokeLinecap="round" />
      {frames.map((f, i) => (
        <g key={i} onClick={() => onPick(i)} style={{ cursor: "pointer" }}>
          <rect x={x(i) - (W / n) / 2} y={0} width={W / n} height={H} fill="transparent">
            <title>{`${i + 1}. ${f.label}${f.equity === null ? "" : ` · equity ${pct0(f.equity)}`}`}</title>
          </rect>
          {pts[i] && (
            <circle cx={pts[i]![0]} cy={pts[i]![1]} r={i === at ? 5 : 3}
                    fill={i === at ? "var(--gold-bright)" : "var(--text-secondary)"}
                    stroke="var(--bg-surface)" strokeWidth="2" />
          )}
        </g>
      ))}
    </svg>
  );
}
