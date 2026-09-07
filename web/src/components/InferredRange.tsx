import { useState } from "react";
import { diverging, pct, pct0, type ComboRow, type GameAnalysis } from "../api";

const RANKS = "AKQJT98765432".split("");

function cellLabel(r: number, c: number): string {
  const hi = RANKS[Math.min(r, c)];
  const lo = RANKS[Math.max(r, c)];
  if (r === c) return hi + hi;
  return `${hi}${lo}${r < c ? "s" : "o"}`;
}

/**
 * Bands 1 and 2, driven by what the opponent has actually done.
 *
 * There is no range input. The grid is the posterior from inverting their
 * policy, so it narrows as they act -- and the confidence readout is shown
 * next to it, because a read from two checks has not earned the same standing
 * as one from three barrels.
 */
export function InferredRange({ analysis }: { analysis: GameAnalysis }) {
  const [hover, setHover] = useState<ComboRow | null>(null);
  const { grid, survival, equity, distribution } = analysis;
  const peak = Math.max(...Object.values(grid), 0.0001);
  const cats = Object.entries(analysis.categories).sort((a, b) => b[1] - a[1]);

  return (
    <section className="panel" style={{ padding: "var(--s-4)" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s-3)", flexWrap: "wrap" }}>
        <span className="band-label">what they can have</span>
        <span className="muted" style={{ fontSize: "var(--t-12)" }}>
          inferred from <span className="num">{analysis.observations}</span> action
          {analysis.observations === 1 ? "" : "s"} — <span className="num">
            {Math.round(analysis.combos_after)}</span> combos
        </span>
        <Confidence value={analysis.confidence} />
      </div>

      <div style={{ display: "flex", gap: "var(--s-6)", marginTop: "var(--s-3)", flexWrap: "wrap" }}>
        <div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(13, 26px)", gap: 2 }}>
            {RANKS.map((_, r) =>
              RANKS.map((__, c) => {
                const label = cellLabel(r, c);
                const w = (grid[label] ?? 0) / peak;
                const alive = survival[label] ?? 1;
                return (
                  <div
                    key={label}
                    title={`${label} — ${Math.round(w * 100)}% of this cell survives their line`}
                    style={{
                      height: 26,
                      display: "grid",
                      placeItems: "center",
                      fontSize: 9,
                      fontFamily: "var(--mono)",
                      fontVariantNumeric: "tabular-nums",
                      borderRadius: "var(--r-cell)",
                      color: w > 0.05 ? "var(--text-primary)" : "var(--text-muted)",
                      background: w > 0.01
                        ? `color-mix(in srgb, var(--gold-dim) ${12 + w * 62}%, var(--bg-raised))`
                        : "var(--bg-base)",
                      border: "1px solid var(--line-subtle)",
                      opacity: w > 0.01 ? 0.34 + 0.66 * alive : 1,
                    }}
                  >
                    {label}
                  </div>
                );
              })
            )}
          </div>
          <p className="muted" style={{ fontSize: "var(--t-11)", marginTop: "var(--s-2)", maxWidth: 360 }}>
            Nothing to type here. This is their own policy inverted — the shading
            is how much of each holding is still consistent with how they have played.
          </p>
        </div>

        <div style={{ flex: 1, minWidth: 260 }}>
          <div className="hero-value">{pct(equity.value)}</div>
          <div className="muted" style={{ fontSize: "var(--t-12)" }}>
            your equity against that range
            <span className="badge" style={{ marginLeft: "var(--s-2)" }}>{equity.method}</span>
          </div>

          <div className="secondary" style={{ fontSize: "var(--t-12)", marginTop: "var(--s-2)" }}>
            crushing <span className="num">{pct0(analysis.crushing)}</span> of it,
            crushed by <span className="num">{pct0(analysis.crushed_by)}</span>
          </div>

          <div style={{ marginTop: "var(--s-3)" }}>
            <div className="band-label">they hold</div>
            {cats.slice(0, 5).map(([name, n]) => (
              <div key={name} style={{ display: "flex", alignItems: "center", gap: "var(--s-2)", marginBottom: 3 }}>
                <span className="secondary" style={{ width: 76, fontSize: "var(--t-12)" }}>{name}</span>
                <div style={{ flex: 1, height: 5, background: "var(--bg-base)", borderRadius: 3 }}>
                  <div style={{
                    width: `${(n / analysis.combos_after) * 100}%`,
                    height: "100%", background: "var(--line-strong)", borderRadius: 3,
                  }} />
                </div>
                <span className="num muted" style={{ fontSize: "var(--t-11)", width: 32, textAlign: "right" }}>
                  {Math.round(n)}
                </span>
              </div>
            ))}
          </div>

          {/* the curve: why the equity number is what it is */}
          <div style={{ marginTop: "var(--s-3)" }}>
            <div className="band-label">your equity against each combo</div>
            <div
              style={{
                display: "flex", alignItems: "flex-end", gap: 1, height: 56,
                marginTop: 4, borderBottom: "1px solid var(--line)", position: "relative",
              }}
              onMouseLeave={() => setHover(null)}
            >
              <div style={{
                position: "absolute", left: 0, right: 0, bottom: "50%",
                borderTop: "1px dashed var(--line)", pointerEvents: "none",
              }} />
              {sample(distribution, 90).map((c, i) => (
                <div
                  key={`${c.combo}-${i}`}
                  onMouseEnter={() => setHover(c)}
                  style={{
                    flex: 1, minWidth: 1,
                    height: `${Math.max(2, c.equity * 100)}%`,
                    background: diverging((c.equity - 0.5) * 2),
                    borderRadius: "1px 1px 0 0",
                    cursor: "crosshair",
                  }}
                />
              ))}
            </div>
            <div style={{ fontSize: "var(--t-11)", minHeight: 16, marginTop: 4 }}>
              {hover ? (
                <span className="num">
                  <span style={{ color: "var(--gold)" }}>{hover.combo}</span>
                  <span className="muted"> · {hover.villain_hand} · you win </span>
                  {pct(hover.equity)}
                </span>
              ) : (
                <span className="muted">hover the curve</span>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/** A read from two checks has not earned the same standing as one from three barrels. */
function Confidence({ value }: { value: number }) {
  // Thresholds match the metric's actual scale: it is normalised against the
  // prior, so narrowing 1225 combos to ~100 is already 35%, and to four is 81%.
  const words = value < 0.10 ? "barely a read"
    : value < 0.30 ? "a rough read"
    : value < 0.55 ? "a real read" : "a strong read";
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--s-2)", marginLeft: "auto" }}>
      <span className="muted" style={{ fontSize: "var(--t-11)" }}>{words}</span>
      <span style={{ width: 60, height: 5, background: "var(--bg-base)", borderRadius: 3 }}>
        <span style={{
          display: "block", width: `${Math.min(100, value * 100)}%`, height: "100%",
          background: "var(--gold)", borderRadius: 3,
        }} />
      </span>
      <span className="num muted" style={{ fontSize: "var(--t-11)" }}>{pct0(value)}</span>
    </span>
  );
}

/** Thin the curve to a fixed width so the marks stay legible on any range size. */
function sample<T>(rows: T[], n: number): T[] {
  if (rows.length <= n) return rows;
  const step = rows.length / n;
  return Array.from({ length: n }, (_, i) => rows[Math.floor(i * step)]);
}
