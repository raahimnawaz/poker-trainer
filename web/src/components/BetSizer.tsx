import { useEffect, useState } from "react";
import { pct0, previewSize, type LegalAction, type SizePreview } from "../api";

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
export function BetSizer({ type, min, max, pot, owed, currentBet, busy, onAct, tableId, hint, villain }: {
  type: "bet" | "raise";
  min: number;
  max: number;
  pot: number;
  owed: number;
  currentBet: number;
  busy: boolean;
  onAct: (a: LegalAction) => void;
  tableId: string;
  /** Show how their range would answer this size. Gives the quiz away. */
  hint: boolean;
  /** Whose answer the hint shows. */
  villain?: string | null;
}) {
  const [to, setTo] = useState(min);
  const [preview, setPreview] = useState<SizePreview | null>(null);

  // Ask the server how villain's range answers this size, once the slider
  // settles. Each answer is tagged with its size so a late one cannot land
  // on a different size.
  useEffect(() => {
    if (!hint || to < min || to > max) return;
    let live = true;
    const t = window.setTimeout(() => {
      previewSize(tableId, to).then((p) => { if (live) setPreview(p); }).catch(() => {});
    }, 160);
    return () => { live = false; window.clearTimeout(t); };
  }, [hint, to, min, max, tableId]);
  const shown = hint && preview && preview.amount === to ? preview : null;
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
      {hint && (
        <div className="size-hint" aria-live="polite">
          <span className="muted">{villain ? `${villain} at ${to}:` : `at ${to}:`}</span>
          <span className="size-hint-bar" role="img"
                aria-label={shown ? `they fold ${pct0(shown.fold)}, call ${pct0(shown.call)}, re-raise ${pct0(shown.reraise)}` : "working out"}>
            <span style={{ flexGrow: shown?.fold ?? 1, background: "var(--pos)" }} />
            <span style={{ flexGrow: shown?.call ?? 1, background: "var(--text-muted)" }} />
            <span style={{ flexGrow: shown?.reraise ?? 1, background: "var(--neg)" }} />
          </span>
          <span className="num">
            {shown ? <>fold <b>{pct0(shown.fold)}</b> &middot; call <b>{pct0(shown.call)}</b> &middot; re-raise <b>{pct0(shown.reraise)}</b>
              {shown.equity_when_called !== null && <> &middot; equity vs calls <b>{pct0(shown.equity_when_called)}</b></>}</>
              : <span className="muted">…</span>}
          </span>
        </div>
      )}
    </div>
  );
}
