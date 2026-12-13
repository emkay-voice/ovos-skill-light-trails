"""The skill on a fake bus: starting, turning by voice, the clock, rounds, saving, OCP, the panel."""
import json

from ovos_bus_client.message import Message

from conftest import ROOT, sent


def say(text):
    return Message("test", {"utterance": text, "lang": "en-US"})


def heard(skill, text):
    return skill.converse(Message("test", {"utterances": [text], "lang": "en-US"}))


def test_play(skill):
    skill.handle_play(say("play light trails"))
    assert skill.game and skill.said[-1].startswith("Welcome to Light Trails!")
    assert skill.pages == ["SYSTEM_ImageFrame"] and skill.gui["image"].startswith("data:image/svg+xml;base64,")
    assert skill.clocks and skill.can_converse()


def test_a_turn_is_queued_at_once_and_quietly(skill):
    skill.handle_play(say("play light trails"))
    said = len(skill.said)
    assert heard(skill, "left") and skill.game.g["queue"] == ["left"]
    assert heard(skill, "turn right") and skill.game.g["queue"] == ["left", "right"]
    assert heard(skill, "banana") and len(skill.said) == said      # no talking back while you ride


def test_the_clock_rides_rounds_until_the_game_is_won(skill):
    """You never turn: you ride into the wall every round, and a bot wins the game."""
    skill.handle_play(say("play light trails"))
    skill._run()
    text = " ".join(skill.said)
    assert "Ready, set, go!" in text and "Round 2." in text and "Round 3." in text
    assert "has won three rounds and the game" in text and text.endswith("Say play Light Trails to play again.")
    assert skill.game is None and skill._load_game() is None
    assert sent(skill, "recognizer_loop:state.get")                # the listener was asked for hybrid


def test_stop_saves_and_play_carries_on(skill):
    skill.handle_play(say("play light trails"))
    skill.game.g["wins"] = [1, 1, 0]
    skill.game.g["round"] = 3
    heard(skill, "stop playing")
    assert skill.game is None and skill.said[-1] == "Your game is saved. Say play Light Trails to carry on."
    skill.handle_play(say("play light trails"))
    assert skill.said[-1] == "Welcome back to Light Trails. The score: You 1, Volt 1 and Neon 0."
    assert skill.game.g["round"] == 3 and not skill.game.g["over"]
    skill.handle_play(say("start light trails over"))
    assert skill.game.g["wins"] == [0, 0, 0]


def test_pause_and_ready(skill):
    skill.handle_play(say("play light trails"))
    heard(skill, "pause")
    assert skill.paused and "PAUSE" in skill._overlay
    assert heard(skill, "left") and skill.game.g["queue"] == []     # no turning on a break
    heard(skill, "ready")
    assert not skill.paused


def test_faster_and_slower(skill):
    skill.handle_play(say("play light trails"))
    heard(skill, "faster")
    assert skill._quicker < 1 and skill.said[-1] == "Faster."
    heard(skill, "slower")
    heard(skill, "slower")
    assert skill._quicker > 1


def test_spoken_warnings_for_a_device_without_a_screen(skill):
    skill.settings["spoken_warnings"] = True
    skill.handle_play(say("play light trails"))
    skill._countdown = lambda: True
    me = skill.game.g["riders"][0]
    me["pos"], me["trail"] = [26, 5], [[26, 5]]                   # near the edge, away from the bots
    skill._ride()
    assert any(s.startswith("Wall ahead! More room") for s in skill.said)


def test_the_settings_choose_the_bots(skill):
    skill.settings.update(bots=3, level="hard")
    skill.handle_play(say("play light trails"))
    assert len(skill.game.g["riders"]) == 4 and skill.game.g["level"] == "hard"


def test_ocp_finds_the_game(skill):
    from ovos_utils.ocp import MediaType, PlaybackType
    found = skill.search_light_trails("light trails", MediaType.GAME)
    assert len(found) == 1 and found[0].uri == "light-trails:game" and found[0].match_confidence == 100
    assert found[0].playback == PlaybackType.SKILL
    assert skill.search_light_trails("bohemian rhapsody", MediaType.GAME) == []
    assert [e.uri for e in skill.featured_light_trails()] == ["light-trails:game"]


def test_the_game_goes_first_through_ovos_core(skill):
    skill.handle_play(say("play light trails"))
    answers = []
    skill.bus.on("skill.converse.pong", lambda m: answers.append(m.data["can_handle"]))
    skill.bus.emit(Message(f"{skill.skill_id}.converse.ping", {}))
    assert answers == [True]


def test_the_control_panel_page(skill):
    page = json.loads((ROOT / "controlpanel.json").read_text())
    assert page["bus"] == "ovos.light_trails." and (ROOT / page["icon"]).exists()
    wanted = {v for v in json.dumps(page).split('"') if v.startswith("light_trails.")}
    for lang in [d.name for d in (ROOT / "locale").iterdir()]:
        texts = json.loads((ROOT / "locale" / lang / "controlpanel.json").read_text())
        assert wanted <= set(texts), (lang, wanted - set(texts))
    answers = []
    skill.bus.on("ovos.light_trails.status.response", lambda m: answers.append(m.data))
    skill.bus.emit(Message("ovos.light_trails.status", {}))
    assert answers[-1] == {"saved": False, "playing": False}
    skill.start()
    skill.bus.emit(Message("ovos.light_trails.status", {}))
    assert answers[-1]["playing"] and answers[-1]["standing"] == "You 0, Volt 0 and Neon 0"
    skill.bus.emit(Message("ovos.light_trails.reset", {}))
    skill.bus.emit(Message("ovos.light_trails.status", {}))
    assert answers[-1] == {"saved": False, "playing": False}


def test_background_music_is_low_and_steady(skill):
    played = []
    skill._band = lambda data: played.append(data)
    skill.handle_play(say("play light trails"))
    import time
    time.sleep(0.2)
    assert played and played[0]["steady"] and played[0]["volume"] < 0.2 and played[0]["style"] == "disco"
    skill.end()
    skill.settings["listen_during_music"] = False                  # then no music at all
    played.clear()
    skill.handle_play(say("play light trails"))
    time.sleep(0.2)
    assert played == []


def test_show_the_rules(skill):
    """Like the board games: the rules as a page of their own, read aloud - the bikes hold still until "ready"."""
    skill.handle_play(say("play light trails"))
    image = skill.gui["image"]
    heard(skill, "show the rules")
    assert skill.paused and skill.gui["image"] != image
    assert any(text.startswith("You ride a light bike") for text in skill.said)
    heard(skill, "ready")
    assert not skill.paused
