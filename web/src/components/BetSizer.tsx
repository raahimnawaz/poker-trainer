import { useState } from "react";
import type { LegalAction } from "../api";

const PRESETS: { label: string; f: number | "min" | "max" }[] = [
  { label: "min", f: "min" },
  { label: "⅓", f: 0.33 },
  { label: "½", f: 0.5 },
  { label: "¾", f: 0.75 },
  { label: "pot", f: 1 },
  { label: "all in", f: "max" },
];

/**
 * Choose any bet or raise size between the legal bounds.
 *
 * Presets follow the scorer's convention: an f-pot raise goes to the current
 * bet plus f times the pot after calling, so "½" here is the same size the
 * quiz values as ½ pot. Mount it with a key per decision so it resets.
 */
export function BetSizer({ type, min, max, pot, owed, currentBet, busy, onAct }: {
  type: "bet" | "raise";
  min: number;
  max: number;
  pot: number;
  owed: number;
  currentBet: number;
  busy: boolean;
  onAct: (a: LegalAction) => void;
}) {
  const [to, setTo] = useState(min);
  const clamp = (x: number) => Math.max(min, Math.min(max, Math.round(x)));
  const sizeOf = (f: number | "min" | "max") =>
    f === "min" ? min : f === "max" ? max : clamp(currentBet + f * (pot + owed));
  const frac = (to - currentBet) / Math.max(1, pot + owed);
  const verb = to === max ? "all in" : type === "bet" ? "bet" : "raise to";

  return (
    <div className="sizer">
      <div className="sizer-presets">
        {PRESETS.map((p) => {
          const v = sizeOf(p.f);
          // a fraction that rounds to the min or the max is not a third option
          const dup = typeof p.f === "number" && (v === min || v === max);
          return (
            <button key={p.label} disabled={dup || busy}
                    onClick={() => setTo(v)}
                    className={v === to ? "on" : ""}
                    title={dup ? "same as min or all in here" : `${type} to ${v}`}>
              {p.label}
            </button>
          );
        })}
      </div>
      <input type="range" min={min} max={max} step={1} value={to}
             onChange={(e) => setTo(+e.target.value)}
             aria-label={`${type} size`} disabled={busy} />
      <input type="number" min={min} max={max} value={to}
             onChange={(e) => setTo(+e.target.value)}
             onBlur={() => setTo(clamp(to))}
             aria-label={`${type} to`} style={{ width: 72 }} disabled={busy} />
      <button className="act act-primary glass-interactive" disabled={busy || to < min || to > max}
              onClick={() => onAct({ type, amount: clamp(to), label: `${type} to ${clamp(to)}` })}>
        {verb} {to}
        <span className="muted" style={{ fontWeight: 400, marginLeft: 6, fontSize: "var(--t-11)" }}>
          {to === max ? "" : `${frac.toFixed(2)}× pot`}
        </span>
      </button>
    </div>
  );
}
