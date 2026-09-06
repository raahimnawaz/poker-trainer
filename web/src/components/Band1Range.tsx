import { useState } from "react";
import type { Analysis } from "../api";
import { pct0 } from "../api";

const RANKS = "AKQJT98765432".split("");

function cellLabel(r: number, c: number): string {
  const hi = RANKS[Math.min(r, c)];
  const lo = RANKS[Math.max(r, c)];
  if (r === c) return hi + hi;
  return `${hi}${lo}${r < c ? "s" : "o"}`;
}

/**
 * Band 1 -- who they are.
 *
 * The combo counter and the blocker readout are not separate panels. They are
 * this grid's own annotations: the counter is what the selection sums to, and
 * blocked combos are greyed in place.
 */
export function Band1Range({ data, onSelect }: {
  data: Analysis;
  onSelect?: (cells: string[]) => void;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const grid = data.range.grid;
  const survival = data.range.survival;

  const cats = Object.entries(data.range.categories)
    .sort((a, b) => b[1] - a[1]);

  return (
    <section className="panel" style={{ padding: "var(--s-4)" }}>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
        <span className="band-label">1 &middot; Who they are</span>
        <span className="muted num" style={{ fontSize: "var(--t-12)" }}>
          {data.range.text || "custom range"}
        </span>
      </div>

      <div style={{ display: "flex", gap: "var(--s-6)", marginTop: "var(--s-3)", flexWrap: "wrap" }}>
        <div>
          <div
            role="grid"
            aria-label="villain range"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(13, 28px)",
              gap: 2,
            }}
          >
            {RANKS.map((_, r) =>
              RANKS.map((__, c) => {
                const label = cellLabel(r, c);
                const w = grid[label] ?? 0;
                // Blocking is a matter of degree: your cards may remove three
                // of six AA combos, not all six. Fade proportionally.
                const alive = survival[label] ?? 1;
                return (
                  <button
                    key={label}
                    role="gridcell"
                    aria-label={`${label} ${Math.round(w * 100)} percent${
                      alive < 1 ? `, ${Math.round((1 - alive) * 100)} percent blocked` : ""
                    }`}
                    onMouseEnter={() => setHover(label)}
                    onMouseLeave={() => setHover(null)}
                    onClick={() => onSelect?.([label])}
                    style={{
                      height: 28,
                      padding: 0,
                      fontSize: 10,
                      fontWeight: w > 0 ? 600 : 400,
                      fontFamily: "var(--mono)",
                      fontVariantNumeric: "tabular-nums",
                      borderRadius: "var(--r-cell)",
                      cursor: "pointer",
                      color: w > 0 ? "var(--text-primary)" : "var(--text-muted)",
                      background: w > 0
                        ? `color-mix(in srgb, var(--gold-dim) ${18 + w * 55}%, var(--bg-raised))`
                        : "var(--bg-base)",
                      border: `1px solid ${hover === label ? "var(--gold)" : "var(--line-subtle)"}`,
                      opacity: w > 0 ? 0.32 + 0.68 * alive : 1,
                    }}
                  >
                    {label}
                  </button>
                );
              })
            )}
          </div>
          <p className="muted" style={{ fontSize: "var(--t-11)", marginTop: "var(--s-2)" }}>
            Shaded cells are in their range; how faded a cell is shows how much of it your own cards block.
          </p>
        </div>

        <div style={{ minWidth: 210, flex: 1 }}>
          <Readout
            label="combos"
            value={`${Math.round(data.range.combos_after)}`}
            note={`of ${Math.round(data.range.combos_before)} possible — you block ${pct0(data.range.fraction_removed)}`}
          />
          <div style={{ marginTop: "var(--s-3)" }}>
            <div className="band-label" style={{ marginBottom: "var(--s-1)" }}>
              What they can have
            </div>
            {cats.map(([name, n]) => (
              <div key={name} style={{ display: "flex", alignItems: "center", gap: "var(--s-2)", marginBottom: 3 }}>
                <span style={{ width: 78, fontSize: "var(--t-12)" }} className="secondary">{name}</span>
                <div style={{ flex: 1, height: 6, background: "var(--bg-base)", borderRadius: 3 }}>
                  <div style={{
                    width: `${(n / data.range.combos_after) * 100}%`,
                    height: "100%",
                    background: "var(--line-strong)",
                    borderRadius: 3,
                  }} />
                </div>
                <span className="num muted" style={{ fontSize: "var(--t-12)", width: 26, textAlign: "right" }}>
                  {Math.round(n)}
                </span>
              </div>
            ))}
          </div>

          <div style={{ marginTop: "var(--s-3)" }}>
            <div className="band-label" style={{ marginBottom: "var(--s-1)" }}>Your blockers</div>
            {Object.entries(data.blockers.per_card).map(([card, n]) => (
              <div key={card} className="secondary" style={{ fontSize: "var(--t-12)" }}>
                <span className="num" style={{ color: "var(--gold)" }}>{card}</span>
                {" removes "}
                <span className="num">{Math.round(n)}</span>
                {" combos"}
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Readout({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div>
      <div className="band-label">{label}</div>
      <div className="num" style={{ fontSize: "var(--t-28)", fontWeight: 600, lineHeight: 1.1 }}>
        {value}
      </div>
      <div className="muted" style={{ fontSize: "var(--t-12)" }}>{note}</div>
    </div>
  );
}
