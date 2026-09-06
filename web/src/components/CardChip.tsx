import { SUIT_GLYPH, suitVar } from "../api";

/**
 * A playing card.
 *
 * Suit is carried by hue here because a card chip encodes identity and
 * nothing else. The heat map deliberately does not do this: there, fill
 * already encodes magnitude, and putting suit hue on the same mark would put
 * two variables in one channel.
 */
export function CardChip({ card, size = "md" }: { card: string; size?: "sm" | "md" | "lg" }) {
  const rank = card[0];
  const suit = card[1];
  const pad = size === "lg" ? "6px 10px" : size === "sm" ? "1px 5px" : "3px 7px";
  const font = size === "lg" ? "var(--t-20)" : size === "sm" ? "var(--t-11)" : "var(--t-14)";

  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "baseline",
        gap: 2,
        padding: pad,
        fontSize: font,
        fontWeight: 600,
        fontVariantNumeric: "tabular-nums",
        color: suitVar(suit),
        background: "var(--bg-raised)",
        border: "1px solid var(--line)",
        borderRadius: "var(--r-ctrl)",
        lineHeight: 1.1,
      }}
      title={card}
    >
      {rank}
      <span style={{ fontSize: "0.85em" }}>{SUIT_GLYPH[suit]}</span>
    </span>
  );
}

export function CardRow({ cards, size = "md", empty }: {
  cards: string[];
  size?: "sm" | "md" | "lg";
  empty?: string;
}) {
  if (!cards.length && empty) {
    return <span className="muted" style={{ fontSize: "var(--t-14)" }}>{empty}</span>;
  }
  return (
    <span style={{ display: "inline-flex", gap: "var(--s-1)" }}>
      {cards.map((c) => <CardChip key={c} card={c} size={size} />)}
    </span>
  );
}
