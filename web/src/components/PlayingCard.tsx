import { SUIT_GLYPH } from "../api";

type Size = "sm" | "md" | "lg";

const DIMS: Record<Size, { w: number; h: number; rank: number; pip: number }> = {
  sm: { w: 40, h: 56, rank: 16, pip: 20 },
  md: { w: 56, h: 79, rank: 21, pip: 28 },
  lg: { w: 74, h: 104, rank: 27, pip: 38 },
};

/** How a card arrives: dealt in, turned over, or already there. */
type Entrance = "deal" | "flip" | "none";

/**
 * A card as it sits on the felt: a traditional two-colour face, ivory with a
 * thin gold edge, rank and suit in the corner and one large pip.
 *
 * The rest of the app uses a four-colour deck on its small card chips, where
 * cards are data at dashboard density. On the felt they are cards, so they
 * look like cards.
 */
export function PlayingCard({ card, size = "md", dim = false, entrance = "deal", order = 0, extra = "" }: {
  card: string;
  size?: Size;
  dim?: boolean;
  entrance?: Entrance;
  /** Position in a row dealt together, to stagger the entrance. */
  order?: number;
  /** Extra class, e.g. pcard-win / pcard-dim at showdown. */
  extra?: string;
}) {
  const d = DIMS[size];
  const rank = card[0] === "T" ? "10" : card[0];
  const suit = card[1];
  const red = suit === "h" || suit === "d";
  return (
    <span
      className={`pcard pcard-face ${red ? "red" : "black"} enter-${entrance} ${extra}`}
      title={card}
      style={{
        width: d.w, height: d.h,
        opacity: dim ? 0.45 : undefined,
        animationDelay: `${order * 70}ms`,
      }}
    >
      <span className="pcard-rank" style={{ fontSize: d.rank }}>
        {rank}
        <span className="pcard-rank-suit">{SUIT_GLYPH[suit]}</span>
      </span>
      <span className="pcard-pip" style={{ fontSize: d.pip }}>{SUIT_GLYPH[suit]}</span>
    </span>
  );
}

/** Red or black depending on the deck chosen in the header (see prefs.ts). */
export function CardBack({ size = "md", order = 0 }: { size?: Size; order?: number }) {
  const d = DIMS[size];
  return (
    <span className="pcard pcard-back enter-deal"
          style={{ width: d.w, height: d.h, animationDelay: `${order * 70}ms` }}>
      <span className="pcard-back-inlay" />
    </span>
  );
}

export function CardSlot({ size = "md" }: { size?: Size }) {
  const d = DIMS[size];
  return <span className="pcard-slot" style={{ width: d.w, height: d.h }} />;
}
