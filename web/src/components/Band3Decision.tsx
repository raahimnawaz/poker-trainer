import type { Analysis } from "../api";
import { pct, signedPct } from "../api";

/**
 * Band 3 -- what to do.
 *
 * A row of small tiles rather than prose. Every figure here is a closed-form
 * function of equity and the betting state, so they are cheap; the value is in
 * having them side by side at the moment of the decision.
 */
export function Band3Decision({ data }: { data: Analysis }) {
  const d = data.decision;
  const good = d.margin >= 0;
  const verdict = d.best_action.toUpperCase();

  return (
    <section className="panel" style={{ padding: "var(--s-4)" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s-3)" }}>
        <span className="band-label">3 &middot; What to do</span>
        <span
          className="num"
          style={{
            fontSize: "var(--t-16)",
            fontWeight: 700,
            letterSpacing: "0.04em",
            color: good ? "var(--pos)" : "var(--neg)",
          }}
        >
          {verdict}
        </span>
        <span className="muted" style={{ fontSize: "var(--t-12)" }}>
          {good ? "you have more equity than the price demands" : "the price is worse than your equity"}
          {" · "}
          <span className="num">{signedPct(d.margin)}</span>
        </span>
      </div>

      <div style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(132px, 1fr))",
        gap: "var(--s-2)",
        marginTop: "var(--s-3)",
      }}>
        <Tile
          label="pot odds"
          value={d.pot_odds}
          note={`need ${pct(d.required)}, have ${pct(data.equity.value)}`}
        />
        <Tile
          label="EV of calling"
          value={`${d.ev_call >= 0 ? "+" : ""}${d.ev_call.toFixed(1)}`}
          note="chips, against 0 for folding"
        />
        <Tile
          label="MDF"
          value={pct(d.mdf, 0)}
          note={`they must defend this often (α ${pct(d.alpha, 0)})`}
        />
        <Tile
          label="balance"
          value={d.bluff_to_value ?? "—"}
          note="bluffs to value at this sizing"
        />
        <Tile label="SPR" value={d.spr.toFixed(1)} note="stack to pot" />
        {d.shortcut.outs > 0 && (
          <Tile
            label={`rule of ${d.shortcut.streets >= 2 ? "4" : "2"}`}
            value={pct(d.shortcut.estimate, 0)}
            note={`${d.shortcut.outs} outs — off by ${signedPct(d.shortcut.error)}`}
          />
        )}
      </div>
    </section>
  );
}

/* Tile values are ink, never a data colour. The sign in front of a number
 * already says which way it points; colouring it as well spends the one
 * channel this page reserves for the heat map and the equity curve. */
function Tile({ label, value, note }: {
  label: string;
  value: string;
  note: string;
}) {
  return (
    <div className="solid glass-interactive" style={{
      border: "1px solid var(--line-subtle)",
      borderTopColor: "var(--line)",
      borderRadius: "var(--r-tile)",
      padding: "var(--s-2) var(--s-3)",
    }}>
      <div className="band-label">{label}</div>
      <div className="tile-value" style={{
        fontSize: "var(--t-20)", fontWeight: 600, lineHeight: 1.2,
      }}>
        {value}
      </div>
      <div className="muted" style={{ fontSize: "var(--t-11)", lineHeight: 1.35 }}>{note}</div>
    </div>
  );
}
