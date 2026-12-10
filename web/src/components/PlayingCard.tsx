import { SUIT_GLYPH, suitVar } from "../api";

type Size = "sm" | "md" | "lg";

const DIMS: Record<Size, { w: number; h: number; rank: number; pip: number }> = {
  sm: { w: 30, h: 42, rank: 13, pip: 15 },
  md: { w: 44, h: 62, rank: 17, pip: 22 },
  lg: { w: 58, h: 82, rank: 22, pip: 30 },
};

/**
 * A card as it sits on the felt: rank in the corner, one large pip in the
 * middle. Drawn rather than taken from an image deck so it stays in the
 * app's palette -- the four-colour suits from tokens.css, on a raised dark face.
 */
export function PlayingCard({ card, size = "md", dim = false }: {
  card: string;
  size?: Size;
  dim?: boolean;
}) {
  const d = DIMS[size];
  const rank = card[0] === "T" ? "10" : card[0];
  const suit = card[1];
  return (
    <span
      className="pcard"
      title={card}
      style={{
        width: d.w, height: d.h, color: suitVar(suit),
        opacity: dim ? 0.45 : 1,
      }}
    >
      <span className="pcard-rank" style={{ fontSize: d.rank }}>
        {rank}
        <span style={{ fontSize: "0.7em", display: "block", marginTop: -2 }}>{SUIT_GLYPH[suit]}</span>
      </span>
      <span className="pcard-pip" style={{ fontSize: d.pip }}>{SUIT_GLYPH[suit]}</span>
    </span>
  );
}

export function CardBack({ size = "md" }: { size?: Size }) {
  const d = DIMS[size];
  return <span className="pcard pcard-back" style={{ width: d.w, height: d.h }} />;
}

export function CardSlot({ size = "md" }: { size?: Size }) {
  const d = DIMS[size];
  return <span className="pcard-slot" style={{ width: d.w, height: d.h }} />;
}
