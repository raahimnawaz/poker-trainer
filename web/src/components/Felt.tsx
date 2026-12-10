import type { Seat, TableState } from "../api";
import { CardBack, CardSlot, PlayingCard } from "./PlayingCard";

/**
 * The table itself: an oval with the seats on its rail.
 *
 * Hero is always at the bottom centre and the others are spaced evenly
 * clockwise from there, so your seat never moves however many opponents you
 * pick. Positions are percentages of the oval, so it scales with the page.
 */
export function Felt({ state }: { state: TableState }) {
  const n = state.seats.length;
  const angle = (i: number) => Math.PI / 2 + (i * 2 * Math.PI) / n;
  const at = (i: number, rx: number, ry: number, shift = 0) => {
    const a = angle(i) + shift;
    return { left: `${50 + rx * Math.cos(a)}%`, top: `${50 + ry * Math.sin(a)}%` };
  };
  const showdown = Object.keys(state.revealed).length > 0;
  const lastEvent = state.events[state.events.length - 1];

  return (
    <div className="felt-wrap">
      <div className="felt">
        <div className="felt-inner" />

        {/* centre: board and pot */}
        <div className="felt-centre">
          <span className="band-label">
            hand {state.hand_id} &middot; {state.street.toLowerCase()}
          </span>
          <div className="felt-board">
            {Array.from({ length: 5 }, (_, i) =>
              state.board[i]
                ? <PlayingCard key={state.board[i]} card={state.board[i]} size="md"
                               order={i < 3 ? i : 0} />
                : <CardSlot key={`slot-${i}`} size="md" />
            )}
          </div>
          <div className="felt-pot">
            <span className="muted">pot</span>{" "}
            <span key={state.pot} className="figure pot-tick">{state.pot}</span>
          </div>
          {lastEvent && <div className="felt-event muted">{lastEvent}</div>}
        </div>

        {/* chips each player has put in on this street */}
        {state.seats.map((s, i) => s.committed > 0 && (
          <div key={`bet-${s.name}-${s.committed}`} className="felt-bet" style={at(i, 30, 27)}>
            <span className="chip-dot" />
            <span className="num">{s.committed}</span>
          </div>
        ))}

        <div className="dealer-btn" style={at(state.button, 34, 33, n > 2 ? 0.32 : 0.45)}
             title="dealer button">D</div>

        {state.seats.map((s, i) => (
          <SeatPod key={s.name} seat={s} style={at(i, 48, 46)}
                   cards={s.is_hero ? state.hero : state.revealed[s.name]}
                   showdown={showdown} finished={state.finished} handId={state.hand_id} />
        ))}
      </div>
    </div>
  );
}

function SeatPod({ seat, style, cards, showdown, finished, handId }: {
  seat: Seat;
  style: React.CSSProperties;
  cards?: string[];
  showdown: boolean;
  finished: boolean;
  handId: number;
}) {
  const hidden = !seat.is_hero && !cards;
  return (
    <div
      className={[
        "seat",
        seat.is_hero ? "seat-hero" : "",
        seat.to_act ? "seat-acting" : "",
        seat.folded ? "seat-folded" : "",
      ].join(" ")}
      style={style}
    >
      <div className="seat-cards">
        {seat.folded && !showdown ? null
          : hidden ? (finished ? null : <>
              <CardBack key={`${handId}-0`} size="sm" />
              <CardBack key={`${handId}-1`} size="sm" order={1} />
            </>)
          : cards?.map((c, i) => (
            <PlayingCard key={c} card={c} size={seat.is_hero ? "lg" : "sm"} order={i}
                         entrance={seat.is_hero ? "deal" : "flip"} />
          ))}
      </div>
      <div className="seat-plate glass">
        <div className="seat-name">
          {seat.is_hero ? "you" : seat.name}
          {seat.persona && seat.persona !== seat.name && (
            <span className="muted"> &middot; {seat.persona}</span>
          )}
        </div>
        <div className="seat-stack">
          <span className="num">{seat.stack}</span>
          {(seat.all_in || seat.folded) && (
            <span className="muted"> &middot; {seat.all_in ? "all in" : "folded"}</span>
          )}
        </div>
      </div>
    </div>
  );
}
