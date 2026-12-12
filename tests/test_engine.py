"""The game: the grid, turning, crashing, rounds and the game - in every language."""
import json

import pytest

from conftest import LANGS, ROOT, load, words_for
from ovos_skill_light_trails import engine
from ovos_skill_light_trails.picture import compose


def game(words, bots=2, level="normal", seed=1, portrait=False):
    return engine.Game(engine.new_game(bots, level, seed=seed, portrait=portrait), words)


def safest(gm):
    """A player who looks where there is most room - as a child at the screen would."""
    me = gm.g["riders"][0]
    taken = gm.taken()
    best = None
    for turn, way in ((None, me["dir"]), ("left", engine.LEFT_OF[me["dir"]]), ("right", engine.RIGHT_OF[me["dir"]])):
        dx, dy = engine.DIRS[way]
        room = gm.room((me["pos"][0] + dx, me["pos"][1] + dy), taken)
        if best is None or room > best[0] + (2 if turn else 0):
            best = (room, turn)
    return best[1]


def test_a_new_game(words):
    gm = game(words, bots=3)
    g = gm.g
    assert g["round"] == 1 and g["wins"] == [0, 0, 0, 0] and len(g["riders"]) == 4
    assert all(gm.inside(*r["pos"]) for r in g["riders"])
    assert g["riders"][0]["dir"] == "right" and (g["w"], g["h"]) == (30, 18)
    assert (game(words, portrait=True).g["w"], game(words, portrait=True).g["h"]) == (18, 30)
    assert engine.new_game(9)["bots"] == 3 and engine.new_game(0)["bots"] == 1


def test_turns_are_heard_in_order(words):
    gm = game(words)
    assert gm.turns_in("left") == ["left"]
    assert gm.turns_in("turn left") == ["left"]                 # one turn, not two
    assert gm.turns_in("left left") == ["left", "left"]
    assert gm.turns_in("right and then left") == ["right", "left"]
    assert gm.turns_in("banana") == []


def test_a_turn_waits_for_the_next_tick(words):
    gm = game(words)
    gm.queue(["left", "left", "left", "left"])
    assert gm.g["queue"] == ["left", "left", "left"]             # no more than three wait
    gm.step()
    me = gm.g["riders"][0]
    assert me["dir"] == "up" and me["pos"] == [2, 8] and len(gm.g["queue"]) == 2


def test_riding_into_the_edge_ends_the_round(words):
    gm = game(words, bots=1, level="easy")
    bot = gm.g["riders"][1]
    bot["pos"], bot["trail"], bot["dir"] = [27, 2], [[27, 2]], "left"      # out of your row
    events = []
    for _ in range(40):
        events += gm.step()
        if gm.g["over"]:
            break
    assert ("crash", 0) in events and gm.g["over"]
    assert gm.g["riders"][0]["crash"][0] == gm.g["w"]          # just past the right edge
    assert any(e[0] == "round" for e in events)
    assert gm.step() == []                                      # nothing more happens


def test_riding_into_a_trail(words):
    gm = game(words, bots=1)
    me = gm.g["riders"][0]
    gm.g["riders"][1]["trail"].append([3, me["pos"][1]])         # a wall of light right ahead
    events = gm.step()
    assert ("crash", 0) in events


def test_head_on(words):
    gm = game(words, bots=1)
    me, bot = gm.g["riders"]
    bot["pos"], bot["trail"], bot["dir"] = [4, me["pos"][1]], [[4, me["pos"][1]]], "left"
    gm.g["level"] = "easy"
    import random
    gm._bot_way = lambda i, rng, taken: "left"                  # the bot rides straight at you
    events = gm.step()
    assert ("crash", 0) in events and ("crash", 1) in events
    assert ("round", None) in events                            # a draw


def test_the_bots_ride_it_out_when_you_are_out(words):
    gm = game(words, bots=3)
    gm.g["riders"][0]["dir"] = "up"
    gm.g["riders"][0]["pos"] = [2, 0]
    events = gm.step()
    winner = [i for e, i in events if e == "round"][0]
    assert winner != 0
    assert sum(r["alive"] for r in gm.g["riders"]) <= 1


@pytest.mark.parametrize("level", engine.LEVELS)
def test_three_rounds_win_the_game(words, level):
    gm = game(words, level=level, seed=3)
    for _ in range(20):
        while not gm.g["over"]:
            turn = safest(gm)
            if turn:
                gm.queue([turn])
            gm.step()
        if gm.g["won"] is not None:
            break
        engine.new_round(gm.g)
    assert gm.g["won"] is not None and max(gm.g["wins"]) == 3


def test_good_bots_last_longer(words):
    """Hard and normal bots look for room; easy ones only look one square ahead."""
    def ticks(level):
        total = 0
        for seed in range(6):
            gm = game(words, bots=1, level=level, seed=seed)
            gm.g["riders"][0]["alive"] = False                  # the bot alone on the grid
            gm.g["riders"].append({"pos": [15, 2], "dir": "down", "alive": True, "trail": [[15, 2]], "crash": None})
            for _ in range(500):
                rng = __import__("random").Random(seed)
                bot = gm.g["riders"][1]
                if not bot["alive"]:
                    break
                bot["dir"] = gm._bot_way(1, rng, gm.taken())
                dx, dy = engine.DIRS[bot["dir"]]
                nxt = (bot["pos"][0] + dx, bot["pos"][1] + dy)
                if not gm.free(*nxt, gm.taken()):
                    break
                bot["pos"] = list(nxt)
                bot["trail"].append(list(nxt))
                total += 1
        return total
    assert ticks("normal") > ticks("easy")


def test_danger_says_where_there_is_room(words):
    gm = game(words, bots=1)
    me = gm.g["riders"][0]
    me["pos"], me["trail"] = [28, 8], [[28, 8]]
    ahead, side = gm.danger()
    assert ahead == 1 and side in ("left", "right")


def test_a_game_is_plain_json(words):
    gm = game(words)
    gm.queue(["left"])
    gm.step()
    again = engine.Game(json.loads(json.dumps(gm.g)), words)
    assert again.g["riders"][0]["pos"] == gm.g["riders"][0]["pos"] and again.taken() == gm.taken()


def test_the_news(words):
    gm = game(words, bots=1)
    gm.g["wins"] = [1, 2]
    assert gm.round_news([("round", 0)]) == "You won the round! The score: You 1 and Volt 2."
    gm.g["won"] = 1
    assert gm.round_news([("round", 1), ("won", 1)]).startswith("Volt has won three rounds")


@pytest.mark.parametrize("lang", LANGS)
def test_every_language_has_every_text(lang):
    en, w = load(ROOT / "locale" / "en-US" / "light_trails.json"), load(ROOT / "locale" / lang / "light_trails.json")
    assert set(w) == set(en) and set(w["say"]) == set(en["say"]) and set(w["turns"]) == {"left", "right"}
    for key, text in en["say"].items():
        for slot in ("{name}", "{round}", "{standing}", "{side}"):
            assert (slot in text) == (slot in w["say"][key]), (lang, key, slot)
    gm = engine.Game(engine.new_game(1), words_for(lang))
    for way in ("left", "right"):                               # every way of saying a turn is one turn
        for name in w["turns"][way]:
            assert gm.turns_in(name) == [way], (lang, name)
    other = {n for n in w["turns"]["left"]} & {n for n in w["turns"]["right"]}
    assert not other


@pytest.mark.parametrize("lang", LANGS)
def test_every_language_has_its_play_sentences(lang):
    rows = (ROOT / "test" / "end2end" / f"golden_utterances_{lang}.jsonl").read_text(encoding="utf-8").splitlines()
    intent = (ROOT / "locale" / lang / "play.intent").read_text(encoding="utf-8").split("\n")
    assert {json.loads(r)["utterance"] for r in rows} == {line for line in intent if line}
    skill = load(ROOT / "locale" / lang / "skill.json")
    assert skill["skill_id"] == "ovos-skill-light-trails.emkay-voice" and skill["examples"]


@pytest.mark.parametrize("portrait", [False, True])
def test_the_picture(words, portrait):
    gm = game(words, bots=3, portrait=portrait)
    gm.queue(["left"])
    for _ in range(3):
        gm.step()
    svg = compose(gm.g, words, "Light Trails", overlay="PAUSE", portrait=portrait)
    assert svg.startswith("<svg") and ('viewBox="0 0 480 960"' in svg) == portrait
    assert svg.count("<polyline") == 4 * 3 and "PAUSE" in svg and "LIGHT TRAILS" in svg
