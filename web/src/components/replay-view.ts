import type { ReplayFrame, TableState } from "../api";

/**
 * The table as it stood at one frame of the replay.
 *
 * Only the last frame shows hands and the showdown; before that, villains'
 * cards are face down, exactly as they were at the time.
 */
export function frameView(state: TableState, frame: ReplayFrame, last: boolean): TableState {
  return {
    ...state,
    street: frame.street,
    board: frame.board,
    pot: frame.pot,
    finished: last,
    your_turn: false,
    legal: [],
    raise_bounds: null,
    events: [frame.label],
    revealed: last ? state.revealed : {},
    showdown: last ? state.showdown : null,
    seats: state.seats.map((s, i) => ({
      ...s,
      ...frame.seats[i],
      to_act: frame.to_act === i,
    })),
  };
}
