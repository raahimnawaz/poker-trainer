import { Fragment, useState } from "react";
import type { Analysis, RunoutRow } from "../api";
import { SUIT_GLYPH, diverging, pct, signedPct } from "../api";

const RANKS = "AKQJT98765432".split("");
const SUITS = ["s", "h", "d", "c"];

/**
 * Band 4 -- what you're hoping for.
 *
 * Every card that can come next, filled by how much it moves hero's equity.
 * Outs are not a separate calculation: an out is a cell whose equity crosses
 * 50%, so the count and the map can never disagree.
 *
 * The scale is normalised symmetrically about zero, so the neutral midpoint
 * really is "this card changes nothing". Outs additionally carry a ring, so
 * they are never identified by colour alone.
 */
export function Band4Runouts({ data }: { data: Analysis }) {
  const [hover, setHover] = useState<RunoutRow | null>(null);
  const rows = data.runouts;
  if (!rows.length) return null;

  const byCard = new Map(rows.map((r) => [r.card, r]));
  const extent = Math.max(...rows.map((r) => Math.abs(r.delta))) || 1;

  const best = [...rows].sort((a, b) => b.delta - a.delta).slice(0, 3);
  const worst = [...rows].sort((a, b) => a.delta - b.delta).slice(0, 3);

  return (
    <section className="panel" style={{ padding: "var(--s-4)" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s-3)", flexWrap: "wrap" }}>
        <span className="band-label">4 &middot; What you&rsquo;re hoping for</span>
        <span style={{ fontSize: "var(--t-12)" }} className="secondary">
          {data.ahead ? (
            <>already ahead — <span className="num">{rows.filter((r) => r.is_disaster).length}</span> cards put you behind</>
          ) : (
            <><span className="num" style={{ color: "var(--gold)" }}>{data.outs}</span> outs — cards that take you from behind to in front</>
          )}
        </span>
        <Legend extent={extent} />
      </div>

      <div style={{ display: "flex", gap: "var(--s-4)", marginTop: "var(--s-3)", flexWrap: "wrap" }}>
        <div
          style={{ display: "grid", gridTemplateColumns: "18px repeat(13, 34px)", gap: 2 }}
          onMouseLeave={() => setHover(null)}
        >
          <span />
          {RANKS.map((r) => (
            <span key={r} className="muted" style={{ fontSize: 10, textAlign: "center" }}>{r}</span>
          ))}
          {SUITS.map((s) => (
            <Fragment key={s}>
              <span style={{ fontSize: 11, color: `var(--suit-${s})`, textAlign: "center" }}>
                {SUIT_GLYPH[s]}
              </span>
              {RANKS.map((r) => {
                const cell = byCard.get(r + s);
                if (!cell) {
                  return (
                    <span
                      key={r + s}
                      aria-label={`${r}${s} already dealt`}
                      title={`${r}${SUIT_GLYPH[s]} is already dealt`}
                      style={{
                        height: 26,
                        borderRadius: "var(--r-cell)",
                        border: "1px solid var(--line-subtle)",
                        background:
                          "repeating-linear-gradient(45deg, var(--bg-base) 0 3px, var(--bg-surface) 3px 6px)",
                        display: "grid",
                        placeItems: "center",
                        fontSize: 9,
                        color: "var(--text-muted)",
                      }}
                    >
                      {r}
                    </span>
                  );
                }
                const t = cell.delta / extent;
                return (
                  <button
                    key={r + s}
                    onMouseEnter={() => setHover(cell)}
                    aria-label={`${cell.card} ${signedPct(cell.delta)}`}
                    style={{
                      height: 26,
                      padding: 0,
                      fontSize: 10,
                      fontWeight: 600,
                      fontVariantNumeric: "tabular-nums",
                      color: Math.abs(t) > 0.55 ? "#fff" : "var(--text-secondary)",
                      background: diverging(t),
                      borderRadius: "var(--r-cell)",
                      border: cell.is_out
                        ? "2px solid var(--gold-bright)"
                        : hover?.card === cell.card
                          ? "1px solid var(--gold)"
                          : "1px solid transparent",
                      cursor: "crosshair",
                    }}
                  >
                    {signedPct(cell.delta, 0)}
                  </button>
                );
              })}
            </Fragment>
          ))}
        </div>

        <div style={{ minWidth: 180, flex: 1 }}>
          <div style={{ minHeight: 52 }}>
            {hover ? (
              <>
                <div className="num" style={{ fontSize: "var(--t-20)", fontWeight: 600 }}>
                  {hover.card[0]}
                  <span style={{ color: `var(--suit-${hover.card[1]})` }}>{SUIT_GLYPH[hover.card[1]]}</span>
                </div>
                <div className="secondary" style={{ fontSize: "var(--t-12)" }}>
                  equity becomes <span className="num">{pct(hover.equity)}</span>
                  {" ("}<span className="num" style={{ color: diverging(hover.delta / extent) }}>
                    {signedPct(hover.delta)}
                  </span>{")"}
                  {hover.is_out && <span style={{ color: "var(--gold-bright)" }}> · an out</span>}
                </div>
              </>
            ) : (
              <div className="muted" style={{ fontSize: "var(--t-12)" }}>
                Hover any card. Ringed cells are outs.
              </div>
            )}
          </div>

          <Ranked title="best cards" rows={best} extent={extent} />
          <Ranked title="worst cards" rows={worst} extent={extent} />
        </div>
      </div>
    </section>
  );
}

function Ranked({ title, rows, extent }: { title: string; rows: RunoutRow[]; extent: number }) {
  return (
    <div style={{ marginTop: "var(--s-3)" }}>
      <div className="band-label">{title}</div>
      {rows.map((r) => (
        <div key={r.card} style={{ display: "flex", gap: "var(--s-2)", fontSize: "var(--t-12)" }}>
          <span className="num" style={{ width: 26 }}>
            {r.card[0]}
            <span style={{ color: `var(--suit-${r.card[1]})` }}>{SUIT_GLYPH[r.card[1]]}</span>
          </span>
          <span className="num" style={{ color: diverging(r.delta / extent) }}>
            {signedPct(r.delta)}
          </span>
        </div>
      ))}
    </div>
  );
}

function Legend({ extent }: { extent: number }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--s-2)", marginLeft: "auto" }}>
      <span className="muted num" style={{ fontSize: "var(--t-11)" }}>{signedPct(-extent, 0)}</span>
      <span style={{
        width: 88, height: 8, borderRadius: 4,
        background: `linear-gradient(90deg, ${diverging(-1)}, ${diverging(0)}, ${diverging(1)})`,
      }} />
      <span className="muted num" style={{ fontSize: "var(--t-11)" }}>{signedPct(extent, 0)}</span>
      <span className="muted" style={{ fontSize: "var(--t-11)" }}>equity change</span>
    </span>
  );
}
