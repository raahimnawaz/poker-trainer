import { useState } from "react";
import type { Analysis, ComboRow } from "../api";
import { diverging, pct, pct0 } from "../api";

/**
 * Band 2 -- how you compare.
 *
 * The hero equity figure, and directly beneath it the reason for that figure:
 * hero's equity against every single combo in villain's range, sorted. A bare
 * 55% hides whether you are a small favourite everywhere or crushing half the
 * range and drawing dead to the rest. This shows which.
 *
 * Colour is the app's one diverging scale, anchored at 50% -- the point where
 * hero stops being behind and starts being ahead. That is the meaningful zero,
 * which is what a diverging midpoint has to be.
 */
export function Band2Equity({ data }: { data: Analysis }) {
  const [hover, setHover] = useState<ComboRow | null>(null);
  const curve = data.distribution;
  const eq = data.equity;
  const shown = hover ?? null;

  return (
    <section className="panel" style={{ padding: "var(--s-4)" }}>
      <span className="band-label">2 &middot; How you compare</span>

      <div style={{ display: "flex", alignItems: "flex-end", gap: "var(--s-6)", marginTop: "var(--s-2)" }}>
        <div>
          <div className="hero-value">{pct(eq.value)}</div>
          <div className="muted" style={{ fontSize: "var(--t-12)" }}>equity</div>
        </div>

        <div style={{ paddingBottom: 4 }}>
          <span className="badge" title={`${eq.trials.toLocaleString()} trials`}>
            {eq.method}
            {eq.method === "sampled" && <span className="num">&plusmn;{pct(eq.ci, 2)}</span>}
          </span>
          <div className="muted" style={{ fontSize: "var(--t-12)", marginTop: 6 }}>
            {eq.method === "exact"
              ? `every one of ${eq.trials.toLocaleString()} runouts enumerated`
              : `95% interval ${pct(eq.ci_low)} – ${pct(eq.ci_high)}`}
          </div>
        </div>

        <div style={{ marginLeft: "auto", textAlign: "right", paddingBottom: 4 }}>
          <div className="secondary" style={{ fontSize: "var(--t-12)" }}>
            crushing <span className="num" style={{ color: "var(--text-primary)" }}>{pct0(data.range.crushing)}</span> of their range
          </div>
          <div className="secondary" style={{ fontSize: "var(--t-12)" }}>
            crushed by <span className="num" style={{ color: "var(--text-primary)" }}>{pct0(data.range.crushed_by)}</span>
          </div>
        </div>
      </div>

      {/* the curve: one thin mark per combo, worst to best */}
      <div style={{ marginTop: "var(--s-4)" }}>
        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            gap: 1,
            height: 96,
            padding: "0 1px",
            borderBottom: "1px solid var(--line)",
            position: "relative",
          }}
          onMouseLeave={() => setHover(null)}
        >
          {/* the 50% reference: the only rule on the plot, because it is the
              line the whole band is about */}
          <div style={{
            position: "absolute", left: 0, right: 0, bottom: "50%",
            borderTop: "1px dashed var(--line)", pointerEvents: "none",
          }} />
          {curve.map((c, i) => (
            <div
              key={`${c.combo}-${i}`}
              onMouseEnter={() => setHover(c)}
              title={`${c.combo} · ${c.villain_hand} · ${pct(c.equity)}`}
              style={{
                flex: 1,
                minWidth: 2,
                height: `${Math.max(2, c.equity * 100)}%`,
                background: diverging((c.equity - 0.5) * 2),
                borderRadius: "2px 2px 0 0",
                outline: shown === c ? "1px solid var(--gold)" : "none",
                cursor: "crosshair",
              }}
            />
          ))}
        </div>

        <div style={{
          display: "flex", justifyContent: "space-between",
          marginTop: "var(--s-2)", fontSize: "var(--t-12)", minHeight: 20,
        }}>
          {shown ? (
            <span className="num">
              <span style={{ color: "var(--gold)" }}>{shown.combo}</span>
              <span className="muted"> · {shown.villain_hand} · you win </span>
              <span style={{ color: diverging((shown.equity - 0.5) * 2) }}>{pct(shown.equity)}</span>
            </span>
          ) : (
            <>
              <span className="muted num">
                worst: {curve[0]?.combo} ({curve[0]?.villain_hand}, {pct0(curve[0]?.equity ?? 0)})
              </span>
              <span className="muted num">
                best: {curve[curve.length - 1]?.combo} ({pct0(curve[curve.length - 1]?.equity ?? 0)})
              </span>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
