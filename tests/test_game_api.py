"""The playable-table endpoints, and the key-normalisation bug they exposed.

A Range built with combos in deck order and one built in rank order used to be
different objects with the same contents, so `to_grid` missed almost every
cell: a 642-combo inferred range lit six of 169 squares. That is the kind of
bug that produces a plausible-looking dashboard rather than an error, so it
gets a test at the Range level as well as through the API.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from api.main import app
from engine.cards import cards
from engine.ranges import Range

client = TestClient(app)


# ------------------------------------------------- key normalisation

def test_range_keys_are_order_independent():
    a, b = cards("As Kd")
    forward = Range({(a, b): 1.0})
    backward = Range({(b, a): 1.0})
    assert list(forward.weights) == list(backward.weights)
    assert forward.weights == backward.weights


def test_grid_sees_combos_given_in_deck_order():
    """Range inference builds keys in deck order; the grid must still find them."""
    from engine.cards import DECK
    import itertools
    deck_order = {(x, y): 1.0
                  for x, y in itertools.combinations(DECK, 2)}
    r = Range(deck_order)
    grid = r.to_grid()
    assert len(grid) == 169, f"only {len(grid)} of 169 cells found"
    assert all(v == pytest.approx(1.0) for v in grid.values())


# ------------------------------------------------------------ table

def _new(**kw):
    body = {"opponents": ["lag"], "starting_stack": 200, "seed": 5}
    body.update(kw)
    r = client.post("/api/game/new", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_new_table_deals_a_hand():
    s = _new()
    assert s["hand_id"] == 1
    assert len(s["hero"]) == 2
    assert s["pot"] > 0
    assert len(s["seats"]) == 2
    assert s["seats"][0]["is_hero"]
    assert s["seats"][1]["persona"] == "lag"


def test_button_moves_each_hand():
    s = _new()
    assert s["blinds"] == [1, 2]
    first = s["button"]
    while not s["finished"]:
        s = client.post("/api/game/act", json={
            "table_id": s["table_id"], "type": "fold", "amount": 0,
        }).json() if any(a["type"] == "fold" for a in s["legal"]) else client.post(
            "/api/game/act", json={"table_id": s["table_id"], **{
                k: s["legal"][0][k] for k in ("type", "amount")}}).json()
    s = client.post(f"/api/game/next?table_id={s['table_id']}").json()
    assert s["button"] == (first + 1) % len(s["seats"])


def test_unknown_persona_is_rejected():
    assert client.post("/api/game/new",
                       json={"opponents": ["wizard"]}).status_code == 400


def test_unknown_table_is_404():
    assert client.get("/api/game/state?table_id=nope").status_code == 404


def test_illegal_action_is_rejected():
    s = _new()
    if not s["your_turn"]:
        pytest.skip("bots closed the action before hero could act")
    r = client.post("/api/game/act", json={"table_id": s["table_id"],
                                           "type": "raise", "amount": 999999})
    assert r.status_code == 400


def test_unknown_action_type_is_rejected():
    s = _new()
    r = client.post("/api/game/act", json={"table_id": s["table_id"],
                                           "type": "telepathy"})
    assert r.status_code == 400


def _play(s, hands=4, quiz=False):
    tid = s["table_id"]
    seen_analysis = None
    played = 0
    for _ in range(300):
        if s["finished"]:
            played += 1
            if played >= hands:
                return s, seen_analysis
            s = client.post(f"/api/game/next?table_id={tid}").json()
            continue
        if not s["your_turn"]:
            s = client.get(f"/api/game/state?table_id={tid}").json()
            continue
        if s.get("analysis") and seen_analysis is None:
            seen_analysis = s["analysis"]
        legal = s["legal"]
        pick = (next((a for a in legal if a["type"] == "check"), None)
                or next((a for a in legal if a["type"] == "call"), None)
                or legal[0])
        s = client.post("/api/game/act",
                        json={"table_id": tid, "type": pick["type"],
                              "amount": pick["amount"]}).json()
    return s, seen_analysis


def test_playing_hands_accumulates_a_decision_log():
    s, _ = _play(_new(), hands=4)
    assert s["session"]["decisions"] > 0
    assert s["session"]["chips_lost"] >= 0
    log = client.get(f"/api/game/log?table_id={s['table_id']}").json()
    assert len(log["decisions"]) == s["session"]["decisions"]
    assert log["by_street"], "no per-street breakdown"
    # street labels must be readable, not raw enum values
    assert set(log["by_street"]) <= {"preflop", "flop", "turn", "river"}


def test_every_logged_decision_carries_a_full_feature_vector():
    s, _ = _play(_new(), hands=4)
    log = client.get(f"/api/game/log?table_id={s['table_id']}").json()
    assert log["decisions"]
    keys = set(log["decisions"][0]["features"])
    assert len(keys) >= 15
    for d in log["decisions"]:
        assert set(d["features"]) == keys, "feature vector is not stable"
        assert all(isinstance(v, (int, float)) for v in d["features"].values())


def test_the_inferred_range_reaches_the_dashboard():
    """The grid must populate from villain's own play, not be left blank."""
    _, analysis = _play(_new(quiz=False), hands=6)
    if analysis is None:
        pytest.skip("no hand reached a postflop hero decision")
    assert 0.0 <= analysis["equity"]["value"] <= 1.0
    assert analysis["distribution"], "no equity curve"
    assert analysis["categories"], "no combo breakdown"
    # the fix: a real inferred range lights most of the grid, not a handful
    assert len(analysis["grid"]) > 100, (
        f"only {len(analysis['grid'])} grid cells populated")


def test_quiz_mode_scores_the_action_taken():
    s = _new(quiz=True)
    tid = s["table_id"]
    for _ in range(60):
        if s["finished"]:
            s = client.post(f"/api/game/next?table_id={tid}").json()
            continue
        if not s["your_turn"]:
            s = client.get(f"/api/game/state?table_id={tid}").json()
            continue
        legal = s["legal"]
        pick = legal[0]
        s = client.post("/api/game/act",
                        json={"table_id": tid, "type": pick["type"],
                              "amount": pick["amount"]}).json()
        sc = s.get("last_score")
        if sc:
            assert sc["verdict"] in {"optimal", "close", "mistake"}
            assert sc["ev_gap"] >= 0
            assert sc["options"], "no options priced"
            evs = [o["ev"] for o in sc["options"]]
            assert evs == sorted(evs, reverse=True), "options not ranked"
            return
    pytest.fail("no scored decision produced")


# ------------------------------------------------ concurrency & lifetime

def test_concurrent_acts_do_not_escape_as_server_errors():
    """FastAPI runs sync endpoints in a threadpool, so two requests for one
    table genuinely race. The guard and the mutation are not atomic, and
    `InvalidAction` is not an HTTPException -- three of four concurrent acts
    used to surface as 500s. A rejected action is the caller's mistake.
    """
    import threading
    from api.game import TABLES

    s = _new()
    tid = s["table_id"]
    table = TABLES[tid]
    codes: list[int] = []
    lock = threading.Lock()

    def hammer():
        legal = table.hand.legal_actions(table.hand.players[0])
        if not legal:
            return
        r = client.post("/api/game/act",
                        json={"table_id": tid, "type": legal[0].type.value,
                              "amount": legal[0].amount})
        with lock:
            codes.append(r.status_code)

    threads = [threading.Thread(target=hammer) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert codes, "no requests completed"
    assert all(c in (200, 400) for c in codes), f"got {codes}"
    assert 500 not in codes

    # And the table must still be internally consistent. Once a hand is over
    # the pot has already been awarded back into the stacks, so adding it
    # would double-count.
    hand = table.hand
    total = sum(p.stack for p in hand.players)
    if not hand.finished:
        total += hand.pot
    assert total == 2 * table.starting_stack, (
        f"chips leaked under concurrency: {total}")


def test_tables_are_evicted_once_over_the_cap():
    """Sessions are in memory and nothing ever ends them, so without a cap the
    process grows for the life of the server."""
    from api.game import MAX_TABLES, TABLES

    for _ in range(MAX_TABLES + 20):
        _new()
    assert len(TABLES) <= MAX_TABLES, f"{len(TABLES)} tables retained"


def test_the_most_recently_used_table_survives_eviction():
    from api.game import MAX_TABLES, TABLES

    keep = _new()["table_id"]
    for i in range(MAX_TABLES + 10):
        _new()
        if i % 3 == 0:
            # touching it must keep it alive
            client.get(f"/api/game/state?table_id={keep}")
    assert keep in TABLES, "an actively used table was evicted"


def _hero_can_raise():
    for seed in range(40):
        s = _new(seed=seed)
        if s["your_turn"] and s["raise_bounds"] and \
                s["raise_bounds"]["max"] - s["raise_bounds"]["min"] > 2:
            return s
    pytest.skip("no deal let hero raise")


def test_any_size_between_the_bounds_is_accepted_and_scored():
    s = _hero_can_raise()
    b = s["raise_bounds"]
    odd = b["min"] + 1
    r = client.post("/api/game/act", json={"table_id": s["table_id"],
                                           "type": b["type"], "amount": odd})
    assert r.status_code == 200, r.text
    last = r.json()["last_score"]
    assert last["chosen"] == f"{b['type']} to {odd}"
    assert any(o["action"] == last["chosen"] for o in last["options"])
    assert all("pot_fraction" in o for o in last["options"])


def test_a_size_outside_the_bounds_is_rejected():
    s = _hero_can_raise()
    b = s["raise_bounds"]
    r = client.post("/api/game/act", json={"table_id": s["table_id"],
                                           "type": b["type"], "amount": b["min"] - 1})
    assert r.status_code == 400
    assert "any" in r.json()["detail"]


# ------------------------------------------------- replay, HUD, showdown

def _finish_hand(s):
    tid = s["table_id"]
    for _ in range(100):
        if s["finished"]:
            return s
        legal = s["legal"]
        pick = (next((a for a in legal if a["type"] == "check"), None)
                or next((a for a in legal if a["type"] == "call"), None)
                or legal[0])
        s = client.post("/api/game/act", json={"table_id": tid, "type": pick["type"],
                                               "amount": pick["amount"]}).json()
    pytest.fail("hand did not finish")


def test_replay_walks_the_hand_in_order():
    s = _finish_hand(_new(opponents=["station"], seed=3))
    r = client.get(f"/api/game/replay?table_id={s['table_id']}").json()
    frames = r["frames"]
    assert frames[0]["label"] == "blinds posted"
    assert frames[-1]["label"] in ("showdown", "hand over")
    assert len(frames) >= 3
    # the board only ever grows, and each frame's board is a prefix of the next
    for a, b in zip(frames, frames[1:]):
        assert b["board"][:len(a["board"])] == a["board"]
    assert all(f["equity"] is None or 0.0 <= f["equity"] <= 1.0 for f in frames)
    assert any(f["equity"] is not None for f in frames)
    assert all("_range" not in f for f in frames)


def test_replay_is_cached_per_hand():
    s = _finish_hand(_new(seed=4))
    tid = s["table_id"]
    a = client.get(f"/api/game/replay?table_id={tid}").json()
    b = client.get(f"/api/game/replay?table_id={tid}").json()
    assert a == b
    s = client.post(f"/api/game/next?table_id={tid}").json()
    c = client.get(f"/api/game/replay?table_id={tid}").json()
    assert c["hand_id"] == a["hand_id"] + 1


def test_hud_counts_hands_and_stays_in_range():
    s = _new(seed=6)
    tid = s["table_id"]
    for _ in range(5):
        s = _finish_hand(s)
        s = client.post(f"/api/game/next?table_id={tid}").json()
    for seat in s["seats"]:
        hud = seat["hud"]
        assert hud["hands"] == 5
        for k in ("vpip", "pfr"):
            assert 0.0 <= hud[k] <= 1.0
        assert hud["pfr"] <= hud["vpip"]


def test_showdown_names_each_hand_and_its_five_cards():
    for seed in range(30):
        s = _finish_hand(_new(opponents=["station"], seed=seed))
        sd = s["showdown"]
        if sd["hands"]:
            for name, info in sd["hands"].items():
                assert len(info["best"]) == 5
                assert set(info["best"]) <= set(s["revealed"][name]) | set(s["board"])
                assert info["name"]
            assert sd["winners"]
            return
    pytest.fail("no hand reached showdown")


def test_preview_fold_share_grows_with_size():
    for seed in range(40):
        s = _new(seed=seed)
        b = s.get("raise_bounds")
        if s["your_turn"] and b and b["max"] - b["min"] > 10:
            small = client.post("/api/game/preview", json={
                "table_id": s["table_id"], "amount": b["min"]}).json()
            big = client.post("/api/game/preview", json={
                "table_id": s["table_id"], "amount": b["max"]}).json()
            assert 0.0 <= small["fold"] <= 1.0
            assert big["fold"] >= small["fold"]
            assert small["fold"] + small["continue"] == pytest.approx(1.0)
            # previewing must not act
            after = client.get(f"/api/game/state?table_id={s['table_id']}").json()
            assert after["your_turn"] and after["pot"] == s["pot"]
            return
    pytest.skip("no deal let hero raise across a range")


def test_preview_rejects_an_out_of_bounds_size():
    for seed in range(40):
        s = _new(seed=seed)
        if s["your_turn"] and s.get("raise_bounds"):
            r = client.post("/api/game/preview", json={
                "table_id": s["table_id"], "amount": s["raise_bounds"]["max"] + 1})
            assert r.status_code == 400
            return
    pytest.skip("no deal let hero raise")


def test_steps_start_at_heros_last_action():
    s = _new(seed=5)
    if not s["your_turn"]:
        pytest.skip("hand ended before hero acted")
    assert s["steps"][0]["label"] == "blinds posted"
    pick = next(a for a in s["legal"] if a["type"] in ("check", "call"))
    s = client.post("/api/game/act", json={"table_id": s["table_id"], "type": pick["type"],
                                           "amount": pick["amount"]}).json()
    assert ": you " in s["steps"][0]["label"]
    assert all("_range" not in f for f in s["steps"])


def test_scoring_never_reads_an_opponent_who_has_folded():
    """Three-handed, the villain read must be someone still in the hand.

    It used to be the first opponent picked, folded or not: 109 of 157 hero
    decisions against a nit and a station were scored against the nit after
    it had folded.
    """
    from api.game import TABLES
    checked = 0
    for seed in range(25):
        s = client.post("/api/game/new", json={"opponents": ["nit", "station"],
                                               "seed": seed, "quiz": True}).json()
        tid = s["table_id"]
        for _ in range(30):
            if s["finished"]:
                break
            t = TABLES[tid]
            v = t.villain_seat()
            assert v is not None and not t.hand.players[v].folded
            assert s["range"]["seat"] == t.hand.players[v].name
            checked += 1
            pick = (next((a for a in s["legal"] if a["type"] == "check"), None)
                    or next((a for a in s["legal"] if a["type"] == "call"), s["legal"][0]))
            s = client.post("/api/game/act", json={"table_id": tid, "type": pick["type"],
                                                   "amount": pick["amount"]}).json()
    assert checked > 50


def test_the_read_follows_the_bet_you_face():
    """Facing a bet, the read is on whoever made it, not just the first seat."""
    from api.game import TABLES
    for seed in range(60):
        s = client.post("/api/game/new", json={"opponents": ["station", "maniac"],
                                               "seed": seed}).json()
        t = TABLES[s["table_id"]]
        if not s["your_turn"] or s["to_call"] <= 0:
            continue
        h = t.hand
        top = max(p.committed for i, p in enumerate(h.players) if i != 0 and not p.folded)
        v = t.villain_seat()
        assert h.players[v].committed == top
        return
    pytest.skip("no deal had hero facing a bet")
