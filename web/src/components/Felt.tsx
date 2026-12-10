import type { Seat, Showdown, TableState } from "../api";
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
  const sd = state.finished ? state.showdown : null;
  // the cards that made the winning hand; everything else dims at showdown
  const winning = new Set(sd && sd.winners.length
    ? sd.winners.flatMap((w) => sd.hands[w]?.best ?? []) : []);
  const mark = (c: string) => winning.size === 0 ? "" : winning.has(c) ? "pcard-win" : "pcard-dim";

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
                               order={i < 3 ? i : 0} extra={mark(state.board[i])} />
                : <CardSlot key={`slot-${i}`} size="md" />
            )}
          </div>
          <div className="felt-pot">
            <span className="muted">pot</span>{" "}
            <span key={state.pot} className="figure pot-tick">{state.pot}</span>
          </div>
          {sd ? <ShowdownLine sd={sd} seats={state.seats} />
              : lastEvent && <div key={lastEvent} className="felt-event muted">{lastEvent}</div>}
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
                   showdown={showdown} finished={state.finished} handId={state.hand_id}
                   mark={mark} won={!!sd?.winners.includes(s.name)} />
        ))}
      </div>
    </div>
  );
}

/** Who won, and with what, in words. */
function ShowdownLine({ sd, seats }: { sd: Showdown; seats: Seat[] }) {
  const name = (n: string) => seats.find((s) => s.name === n)?.is_hero ? "you" : n;
  const who = sd.winners.map(name);
  const verb = who.length === 1 && who[0] === "you" ? "win" : who.length > 1 ? "split" : "wins";
  const hand = sd.winners.length ? sd.hands[sd.winners[0]]?.name : undefined;
  return (
    <div className="showdown-line">
      <span className="showdown-who">{who.join(" and ") || "no one"} {verb}</span>
      {hand && <span className="muted"> &middot; {hand}</span>}
    </div>
  );
}

function SeatPod({ seat, style, cards, showdown, finished, handId, mark, won }: {
  seat: Seat;
  style: React.CSSProperties;
  cards?: string[];
  showdown: boolean;
  finished: boolean;
  handId: number;
  mark: (c: string) => string;
  won: boolean;
}) {
  const hidden = !seat.is_hero && !cards;
  return (
    <div
      className={[
        "seat",
        seat.is_hero ? "seat-hero" : "",
        seat.to_act ? "seat-acting" : "",
        seat.folded ? "seat-folded" : "",
        won ? "seat-won" : "",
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
                         entrance={seat.is_hero ? "deal" : "flip"} extra={mark(c)} />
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
        {!seat.is_hero && seat.hud && seat.hud.hands > 0 && <Hud hud={seat.hud} />}
      </div>
    </div>
  );
}

/**
 * The three numbers a tracking HUD shows, counted over this session:
 * how often they play, how often they raise first in, and bets per call.
 */
function Hud({ hud }: { hud: NonNullable<Seat["hud"]> }) {
  const p = (x: number | null) => x === null ? "–" : Math.round(x * 100).toString();
  const af = hud.af === null ? "–" : hud.af.toFixed(1);
  return (
    <div className="seat-hud num"
         title={`over ${hud.hands} hand${hud.hands === 1 ? "" : "s"}: plays ${p(hud.vpip)}% of hands, `
           + `raises ${p(hud.pfr)}% preflop, ${af} bets or raises per call after the flop`}>
      <span>{p(hud.vpip)}</span><i>/</i><span>{p(hud.pfr)}</span><i>/</i><span>{af}</span>
      <i className="seat-hud-n">{hud.hands}h</i>
    </div>
  );
}
