# Poker Trainer

A playable No-Limit Hold'em trainer with a live decision dashboard: not just
*what* your equity is, but *why* — which combos you beat, which cards you need,
and what the pot is offering you.

## Status

Playable against 1-5 bots, with quiz scoring on every decision, a range read
inferred from each opponent's own play, and a leak detector over your history.
176 tests passing.

![The table, mid-hand on the flop](docs/img/table.png)

**Play mode.** An oval table, with you fixed at the bottom. Bets sit in front of
each seat, there is a dealer button, and whoever is acting is highlighted. You
can bet any legal size, with shortcuts for min, a third, a half, three
quarters, pot and all-in, and every size is scored. While you drag the size,
a bar shows how villain's range would answer it: fold, call or re-raise.
Cards come in ivory or black faces with red or black backs. Bot actions play
out one at a time (0.75 s each, a little longer when a new card comes), with a
skip button. Each seat shows a HUD of how that bot has played this session
(VPIP / PFR / aggression factor). At showdown the five cards that make each hand are
lifted and the rest dimmed, with the hand named. A music panel in the top bar
embeds a Spotify or SoundCloud playlist.

**The replayer** steps back through a finished hand action by action. A line
shows your equity against their range as it stood at each step; click a
point to jump to it.

![The dashboard drawer](docs/img/dashboard.png)

**The dashboard** slides out over the side of the table (press `D`). It shows
six numbers: your equity, the equity you need to call, your edge on a call, how
strong the read on them is, the verdict on your last decision, and chips given
up this session. Small sparklines show how the equity and the read moved through the hand.
Under those are three charts: your equity against each hand
they can hold with the price marked, chips given up decision by decision, and by
street. Every option's EV, the 13x13 range grid, the hand log and your worst
decisions fold out beneath.

![Analyse mode](docs/img/analyse.png)

**Analyse mode** takes a hand, a board and a range you type, and shows all four
bands: the range, the equity and why, the decision, and how each runout changes
it.

<img src="docs/img/mobile.png" width="260" alt="The table at phone width">

**What scoring covers.** Each option is valued against the inferred range, with
fold equity computed from the opponent's own policy. Bet sizes are compared
across a menu of pot fractions plus the size you chose. A raise is only worth
what villain can actually call. Fold equity is computed with your raise already
in the pot, and before that fix it was overstated: an all-in averaged 82.6%
fold equity against 41.0% after, over 30 postflop spots. The bots now read the
price before the flop too, so preflop sizing changes how often they fold.

Villain's answer to a raise is split three ways: fold, call, and re-raise at
each size their policy uses. Facing a re-raise, hero takes the better of
folding and calling against the hands that make it. Until 2026-12-10 the
scorer never reopened the action for a villain who had already acted, so the
rules offered only fold or call and every re-raise was counted as a call;
re-raises now come to 6–12% of villain's range on average over 40 postflop
spots per persona, up to 26%. Raises into the lag and maniac are worth more
on average for it (+0.7 and +1.0 chips): they re-raise as bluffs, which a
strong hand gets paid by. Every equity estimate in one scoring pass shares a
seed, so options are compared on the same sampled runouts; with independent
draws, sampling noise alone changed the best option in 2–12 of 40 spots.
Scoring a decision takes about 57 ms (median) with the Rust kernel built,
about 0.7 s without it (see "Scoring reads one table per decision" below).

**Known limits.** Multiway, fold equity comes from one opponent: the live
one with the most chips in on this street (until 2026-12-10 it was the first
opponent picked, even after they folded). After a re-raise, hero folds or calls; a fourth bet is not
considered, and a call is valued at showdown equity like any other call.
Reads reset every hand and nothing is saved between sessions. Outside quiz
mode, raises get no fold equity at all. The read assumes you know the bot's
exact policy, which a real opponent does not give you. The bots are
rule-based, not a solver.

| Module | Does |
|---|---|
| `engine/cards.py` | Card primitives, parsing, deck |
| `engine/evaluator.py` | The single point of contact with eval7 |
| `engine/equity.py` | Exact enumeration and unbiased Monte Carlo with a CI; per-combo equity tables |
| `native/` | Rust kernel (pyo3) for the per-combo equity table |
| `engine/ranges.py` | Weighted ranges, 13x13 grid |
| `engine/metrics.py` | Pot odds, EV, MDF, alpha, SPR, bluff ratios |
| `engine/analysis.py` | Per-combo breakdown, runout map, outs, blockers |
| `game/state.py` | NLHE state machine: betting, side pots, showdown |
| `game/personas.py` | Persona parameter space and named archetypes |
| `game/strength.py` | Fast hand strength and board wetness for bot decisions |
| `game/bots.py` | Persona-driven rule-based policy |
| `game/table.py` | Session runner and tracking statistics |
| `dashboard.py` | Terminal rendering of all four bands |
| `api/main.py` | FastAPI: one /analyze endpoint returning every band |
| `game/range_inference.py` | Posterior over villain's holding, from their own policy |
| `game/decisions.py` | EV of every option, plus the decision log |
| `api/game.py` | Playable table endpoints |
| `web/` | Vite + React: play mode, analyse mode, styleguide |
| `ml/leaks.py` | Leak detector, held to a group-by baseline |
| `run.py` | One command to run all of it |

Not yet built: saved reads and per-opponent profiles, invite-only multiplayer,
the learned opponent model, CFR.

## The idea

Villain's range is **not something you type**. Their policy is a known
function, so the range consistent with their actions is computable: for each
of the 1326 combos, ask what probability they would have assigned to the action
they took, and weight the holding by it. The grid narrows as they act, and the
confidence readout says how much of a read you have actually earned -- six
passive actions yield about 2%, three aggressive ones nine times that.

Fold equity is computed the same way. Most tools give you a slider and ask how
often you think villain folds; here the answer is available, along with the
range that *continues*, which is what a raise actually has to beat.

## Running it

```bash
.venv/bin/python run.py
```

(This Mac has no bare `python` command; use the venv's.) That is the whole thing: it installs UI dependencies on first run, builds the
frontend if it is stale, serves everything from one process on
http://localhost:8000 and opens a browser. `--dev` runs Vite alongside for hot
reload while changing the UI; `--no-open` skips the browser.

Optional, and worth it: the Rust equity kernel (needs a Rust toolchain from
rustup). Without it the app still works, but grading each decision takes
about 0.7 s instead of about 0.06 s. Build it once, and again after editing
`native/src/lib.rs`; then restart the server.

```bash
.venv/bin/pip install "maturin>=1.7,<2" && (cd native && PATH="$HOME/.cargo/bin:$PATH" ../.venv/bin/maturin develop -r)
```

The `PATH` part is only needed if `rustc` is not already on your shell's
path (rustup installs it to `~/.cargo/bin`).

Tests:

```bash
.venv/bin/python -m pytest -q
```

Optional, for the leak detector (~25 min of self-play, then a report):

```bash
.venv/bin/python scripts/build_dataset.py 2000 data/decisions.json station
```

```bash
.venv/bin/python scripts/leak_report.py
```

## Design notes

**Every number says how it was produced.** Equity carries `exact` or `sampled`,
and sampled results carry a 95% confidence interval. A dashboard that reports a
noisy estimate as a hard number is the main way a tool like this lies to you.

**Outs are not computed separately.** An out is a card in the runout map whose
resulting equity crosses 50%, so the outs count and the heat map can never
disagree.

**The equity distribution and the aggregate are one enumeration.** `breakdown`
accumulates per-combo results in a single pass and derives the aggregate as
their weighted mean, rather than walking every (runout, combo) pair twice.

**Any bet size is scored, not just two.** Quiz mode values every raise from
a menu (min, ⅓, ½, ¾, pot, 1.5× pot, all-in) plus whatever size you picked, so
a free size is graded against the best size rather than waved through. Fold
equity for each size asks villain's policy with your raise already in the pot;
leaving it out (as the scorer did until 2026-12-09) overstated fold equity, on
30 postflop spots from 83% to 41% for an all-in. Preflop, the bots now read
price too: above the standard price (a quarter of the pot, what completing the
small blind costs) they continue only with the equity to pay for the call
against the raiser's likely range: a typical opening range (`vs_open`,
built by `scripts/build_preflop_vs_open.py`), blended toward a random hand when
few players are in and the raise is small. So a shove folds out more than a
min-raise.

**Ranges depend on the table.** A persona's `vpip` and `pfr` are six-handed
numbers, the way tracking sites quote them, and six-handed VPIP measures
within 2 points of every persona (PFR within 5; the station's runs 12%
against 8%). With fewer opponents
in the hand a bot plays wider: a hand at percentile s beats k random hands
about s^k of the time, so the threshold t moves to t^(2.4/k), where 2.4 is
fitted to the six-handed numbers. Position enters the same way: in position
after the flop, k counts at half, and the big blind facing a raise (it has a
blind in already) at 0.7. Before this (2026-12-10), heads-up bots used
six-handed thresholds and folded their big blind to a min-raise 42–90% of the
time; raising any two cards beat every persona but the maniac. Now: nit 69%,
tag 46%, lag 23%, station 17%, maniac 7%. First in on the button heads-up
they play nit 42%, tag 66%, lag 87%, station 91%, maniac 95%; in the big
blind against a 2.5bb open they defend 33%, 54%, 78%, 84%, 93%. 

Postflop, a bot facing a bet judges its hand against the bettor's range,
modelled as the better of two random hands, instead of against one random
hand. It used to fold to a half-pot flop bet 3–8% of the time; heads-up in
the big blind against a continuation bet it now folds 26–49% (station least,
nit most), near the 40–50% real players fold to a flop bet.

**Bots raise real sizes.** They used to have two raises, the minimum and
all-in, and the same hands raised at every level, so raising wars ended in
all-ins: five-handed, 63% of hands saw a preflop all-in. Now a bot opens to
2.5 big blinds (plus half a blind per extra player), re-raises to 3x, raises
again to 2.3x, and after the flop bets by board texture (next note). Each re-raise level uses 40% of the last one's
range. All-in is for a raising war or a low stack-to-pot ratio (below 2.5),
or when a raise would commit 40% of the stack anyway. Measured over 2,000
hands per table: preflop all-ins 2-8% of hands (from 24-63%), and five-handed
23% of hands end before the flop (from 42%). Heads-up, 51% end before the
flop (from 80%); it was 61% until the bots learned position.

**After the flop, bots read the board and position.** A board's wetness
(`game/strength.py`: flush and straight draws, 0 for K72 rainbow, 0.8 for
JT9 two-tone) sets bet size, 0.33 + 0.2 x aggression + 0.3 x wetness of the
pot. The preflop raiser continuation-bets: heads-up it bets 49-70% of dry
flops and 42-64% of wet ones by persona. The caller, out of position,
leads into the raiser 4-16% of the time, and in position it stabs more when
checked to. Facing a bet, out of position costs 3 points of margin. Before
this, raiser and caller bet the flop equally (9-33%) at one size on every
board.

**Scoring reads one table per decision.** Grading a decision asks for
hero's equity against many ranges: the whole read, then for each bet size
the hands that call it and the hands that re-raise it. Each was a separate
Monte Carlo run, 0.7 s per decision. Every villain combo meets the same
runouts, so the equity against any of those ranges is a weighted mean of
per-combo equities. `native/` (Rust, via pyo3) computes that table once:
exact on the flop and turn (3 ms for all 1,081 combos), and about 16k
runouts shared by every combo preflop (~50 ms on 10 cores). Its hand
evaluator agrees with eval7 on every one of 200,000 random hand pairs. On
41 test spots the best action matches the old scorer in 39; the two misses
are ties within 0.01 chips. Median grading time went from 700 ms to 57 ms.

**Personas are vectors, not categories.** Named archetypes are regions of a
continuous parameter space, and each bot samples its own point. A model trained
against four fixed opponents would learn four-way classification; against a
continuum it has to learn the mapping from parameters to behaviour. Since we
generate the vector, it is known ground truth.

**Bot policies are inspectable.** `RuleBot.action_probabilities` returns the
full distribution rather than just a sampled action, so range inference can
invert it and ask which holdings would have taken the observed action.

**One request, one source of truth.** `POST /api/analyze` returns every number
the four bands render, so they cannot disagree about equity. Card-dependent work
is cached separately from pot sizes, so moving a bet slider costs 10ms rather
than recomputing equity.

**Chart colour was computed, not chosen.** The diverging scale is blue/red, not
the obvious green/red: measured against this app's surface, green/red scored a
colourblind separation of ΔE 12.0 against blue/red's 27.8. See
`docs/design.md`.

See `docs/eval7-findings.md` for measured performance and two silent
correctness traps in eval7's convenience API that the engine works around, and
`docs/design.md` for the design system.

## Tests

```bash
.venv/bin/python -m pytest -q
```
