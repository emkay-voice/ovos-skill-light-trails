# Copyright 2026 emkay-voice
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Light Trails: ride a light bike by voice.

"Play Light Trails" - and you ride a light bike on a dark grid, leaving a
wall of light behind you, against one to three bots. It keeps on going: say
"left" or "right" in time, and don't ride into a wall. The last one riding
wins the round; three rounds and you have won.

Only OpenVoiceOS' own listening is used: while you ride, the listener hears
you without the wake word (its hybrid mode, through ovos-patient-listening),
and what you say comes to the game first (converse). Turns said a little early
wait in a queue. The speed is a setting, so it fits how quickly a device
hears. Made for Emkay, works on any OpenVoiceOS."""
import json
import random
import threading
import time
from pathlib import Path

from ovos_bus_client.message import Message
from ovos_patient_listening import PatientListening
from ovos_utils import classproperty
from ovos_utils.ocp import MediaEntry, MediaType, PlaybackType, PlayerState, Playlist
from ovos_utils.process_utils import RuntimeRequirements
from ovos_workshop.decorators import intent_handler, ocp_featured_media, ocp_search
from ovos_workshop.skills.common_play import OVOSCommonPlaybackSkill
from ovos_workshop.skills.converse import ConversationalSkill

from .engine import Game, new_game, new_round, normalize
from .picture import compose, data_url
from .rules import rules_url

ICON = "https://raw.githubusercontent.com/emkay-voice/ovos-skill-light-trails/main/icon.png"
DEFAULTS = {"music": True, "music_volume": 20, "pictures": True, "layout": "auto",
            "listen_during_music": True, "speed": "normal", "bots": 2, "level": "normal",
            "spoken_warnings": False}
#: seconds a square, at the start of a round (it gets a little quicker as the round goes on)
SPEEDS = {"slow": 1.5, "normal": 1.1, "fast": 0.75}
FASTEST = 0.6                    # the round never gets quicker than this share of its start
MUSIC = [{"style": "disco", "tempo": 120, "parts": ["drums", "bass", "strings", "piano"]},
         {"style": "rock", "tempo": 138, "parts": ["drums", "bass", "guitar"]}]
WON_MUSIC = {"style": "disco", "tempo": 124, "parts": ["drums", "bass", "strings", "brass", "piano"]}
KEEP_LISTENING = 5.0             # seconds between keeping the listener's hybrid window open
PAUSE_SECONDS = 180              # a pause this long: the game is saved and ends


class LightTrailsSkill(PatientListening, ConversationalSkill, OVOSCommonPlaybackSkill):
    """A common play skill too: OCP takes every "play ...", so "play Light Trails"
    comes here through OCP's search, as a game (MediaType.GAME)."""

    @classproperty
    def runtime_requirements(self):
        return RuntimeRequirements(
            internet_before_load=False, network_before_load=False,
            requires_internet=False, requires_network=False,
            no_internet_fallback=True, no_network_fallback=True)

    def __init__(self, *args, **kwargs):
        self.game = None                # the Game while one is on
        self._music = None
        self._orientation = None        # "portrait" or "landscape", as the screen says
        self._overlay = ""              # a word in the middle of the picture
        self._held = False              # paused by OCP ("pause")
        self._quicker = 1.0             # "faster" / "slower" while playing
        self._stopping = threading.Event()
        self._thread = None
        self._lock = threading.RLock()
        self._shown = False
        kwargs.setdefault("supported_media", list(MediaType))
        kwargs.setdefault("skill_voc_filename", "light_trails_skill")
        kwargs.setdefault("skill_icon", ICON)
        super().__init__(*args, playback_handler=self._ocp_play, pause_handler=self._ocp_pause,
                         resume_handler=self._ocp_resume, **kwargs)

    def initialize(self):
        self.add_event(f"{self.skill_id}.said", self.handle_said)
        for msg_type, handler in (("status", self.handle_panel_status), ("start", self.handle_panel_start),
                                  ("reset", self.handle_panel_reset), ("stop", self.handle_panel_stop)):
            self.add_event("ovos.light_trails." + msg_type, handler)
        self.add_event("ovos.phal.sensor", self.handle_sensor)
        threading.Thread(target=self._ask_orientation, daemon=True).start()
        try:
            self.register_ocp_keyword(MediaType.GAME, "game_name", self._words()["names"] + [self._words()["title"]])
        except Exception as e:                      # an older OCP, or none
            self.log.debug(f"no OCP keywords: {e}")

    # -- the screen: standing or lying -----------------------------------------

    def _ask_orientation(self):
        """A device that knows which way its screen stands says so (ovos.phal.sensor)."""
        answer = self.bus.wait_for_response(
            Message("ovos.phal.sensor.get", {"sensor_ids": ["screen_orientation"]}),
            "ovos.phal.sensor.get.response", timeout=3)
        reading = ((answer.data.get("sensors") or {}).get("screen_orientation") or {}) if answer else {}
        if reading.get("state") in ("portrait", "landscape"):
            self._orientation = reading["state"]

    def handle_sensor(self, message):
        data = message.data or {}
        if data.get("sensor_id") == "screen_orientation" and data.get("state") in ("portrait", "landscape"):
            self._orientation = data["state"]        # the next round is drawn that way

    def _portrait(self):
        layout = self._setting("layout")
        if layout in ("portrait", "landscape"):
            return layout == "portrait"
        return self._orientation == "portrait"

    # -- settings and texts --------------------------------------------------

    def _setting(self, key):
        return self.settings.get(key, DEFAULTS[key])

    def _words(self):
        return self.resources.load_json_file("light_trails.json")

    def _say(self, key, **values):
        text = self._words()["say"][key]
        return (random.choice(text) if isinstance(text, list) else text).format(**values)

    def _match(self, utterance, key):
        said = f" {normalize(utterance)} "
        return any(f" {normalize(w)} " in said for w in self._words()[key])

    def _speak(self, text, wait=True):
        try:
            self.speak(text, wait=wait)
        except TypeError:                            # an older speak() without wait
            self.speak(text)

    # -- saving --------------------------------------------------------------------

    def _save_path(self):
        folder = Path(self.file_system.path)
        folder.mkdir(parents=True, exist_ok=True)
        return folder / "game.json"

    def _load_game(self):
        try:
            return json.loads(self._save_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _save(self):
        game = self.game
        if game and game.g["won"] is None:
            self._save_path().write_text(json.dumps(game.g), encoding="utf-8")
            self.bus.emit(Message("ovos.sync.set", {"ns": self.skill_id, "key": "game", "value": game.g}))

    def _forget_save(self):
        self._save_path().unlink(missing_ok=True)
        self.bus.emit(Message("ovos.sync.set", {"ns": self.skill_id, "key": "game", "value": None}))

    def _synced_game(self):
        """A game saved on another of your devices, if a sync plugin answers (ovos.sync.get)."""
        answer = self.bus.wait_for_response(Message("ovos.sync.get", {"ns": self.skill_id, "key": "game"}),
                                            "ovos.sync.get.response", timeout=1.5)
        value = answer.data.get("value") if answer else None
        return value if isinstance(value, dict) and value.get("riders") else None

    # -- playing -------------------------------------------------------------------------

    @intent_handler("play.intent")
    def handle_play(self, message):
        """"Play Light Trails", "start Light Trails over"."""
        self.start(fresh=self._match(message.data.get("utterance", ""), "restart"))

    def start(self, fresh=False):
        self._halt()
        saved = None if fresh else (self._load_game() or self._synced_game())
        words = self._words()
        if saved and saved.get("won") is None and saved.get("riders"):
            self.game = Game(saved, words)
            if not saved.get("over"):
                saved["round"] -= 1                    # the round that was stopped is ridden again
            new_round(saved, self._portrait())
            opening = self._say("welcome_back") + " " + self._say("standing", standing=self.game.standing())
        else:
            self.game = Game(new_game(self._setting("bots"), self._setting("level"),
                                      portrait=self._portrait()), words)
            opening = self._say("intro")
        self._quicker = 1.0
        self._held = False
        self._overlay = ""
        self._show()
        self._play_music()
        self._speak(opening)
        self._save()
        self._start_clock()

    def _start_clock(self):
        self._stopping.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _music_on(self):
        """Music only where your turns are still heard over it (listen_during_music)."""
        return bool(self._setting("music")) and bool(self._setting("listen_during_music"))

    # -- the clock ----------------------------------------------------------------------------

    def _run(self):
        """Round after round, until the game is won or stopped."""
        self.listen_on()                               # no wake word while you ride
        try:
            while not self._stopping.is_set() and self.game:
                if not self._countdown():
                    break
                events = self._ride()
                if not events or not self._after_round(events):
                    break
        except Exception as e:                         # never leave the listener in hybrid
            self.log.exception(f"light trails stopped: {e}")
            self.end()

    def _countdown(self):
        game = self.game
        if not game:
            return False
        self._overlay = self._words()["say"]["hud_ready"]
        self._show()
        line = self._say("ready")
        if game.g["round"] > 1:
            line = self._say("round_start", round=game.g["round"]) + " " + line
        self._speak(line)
        self.keep_listening()
        self._overlay = ""
        return not self._stopping.is_set() and self.game is game

    def _seconds(self, tick):
        start = SPEEDS.get(self._setting("speed"), SPEEDS["normal"]) * self._quicker
        return start * max(FASTEST, 1 - 0.02 * (tick // 10))

    def _ride(self):
        """Tick until the round is over. Returns its events ([] when stopped)."""
        game = self.game
        listened = time.monotonic()
        paused_at = None
        warned = -9
        while game is self.game and not self._stopping.is_set():
            if time.monotonic() - listened > KEEP_LISTENING:
                self.keep_listening()
                listened = time.monotonic()
            if self.paused:
                paused_at = paused_at or time.monotonic()
                if time.monotonic() - paused_at > PAUSE_SECONDS:
                    self._save()
                    self.end()
                    return []
                self._stopping.wait(0.3)
                continue
            if paused_at:                              # back from a pause: ready, set, go
                paused_at = None
                if not self._countdown():
                    return []
            if self._stopping.wait(self._seconds(game.g["tick"])):
                return []
            with self._lock:
                events = game.step()
            self._show()
            if any(e[0] == "round" for e in events):
                return events
            if self._setting("spoken_warnings"):        # for a device without a screen
                danger = game.danger()
                if danger and danger[0] <= 2 and game.g["tick"] - warned > 2:
                    warned = game.g["tick"]
                    side = self._words()["say"]["side_" + (danger[1] or "left")]
                    self._speak(self._say("warning", side=side))
        return []

    def _after_round(self, events):
        """The round is over: say so, and go on to the next - or the game is won."""
        game = self.game
        if not game:
            return False
        news = game.round_news(events)
        if game.g["won"] is not None:
            self._forget_save()
            self._overlay = "★" if game.g["won"] == 0 else ""
            self._show()
            if game.g["won"] == 0:
                self._music = None
                self._play_music(WON_MUSIC)
            else:
                self._stop_music()
            self._speak(news + " " + self._say("again"))
            self.end(release=False)
            return False
        self._save()
        self._speak(news)
        if self._stopping.is_set() or game is not self.game:
            return False
        with self._lock:
            new_round(game.g, self._portrait())
        self._show()
        self._play_music()
        return True

    # -- what is said while you ride -----------------------------------------------------------

    @property
    def paused(self):
        """On a break ("pause", "I need a break" - ovos-patient-listening), or paused by OCP."""
        return self.on_break or self._held

    def can_converse(self, message=None):
        return self.game is not None

    def converse(self, message=None):
        """While a game is on, what is said goes to the game first - "left" is the
        bike's. A turn is queued right here, so it is in time for the next tick;
        anything else is handled on the skill's own event."""
        if not self.game or message is None:
            return False
        utterance = (message.data.get("utterances") or [""])[0]
        game = self.game
        if not self.paused:
            turns = game.turns_in(utterance)
            if turns:
                with self._lock:
                    game.queue(turns)
                self._show()
                return True
        self.bus.emit(message.forward(f"{self.skill_id}.said", {"utterance": utterance}))
        return True

    def handle_said(self, message):
        if self.game:
            self.on_said(message.data.get("utterance", ""))

    def on_said(self, utterance):
        game = self.game
        turn = self.break_turn(utterance, listen=True)   # "pause" ... "ready" (ovos-patient-listening)
        if turn == "break":
            self._show_pause()
            return
        if turn == "back":
            self._held = False                          # the clock counts down and rides on
            return
        if turn:
            return
        if self._held and self.is_ready(utterance):
            self._held = False
            return
        if self._match(utterance, "quit"):
            self._save()
            bye = self._say("bye")
            self.end()
            self._speak(bye, wait=False)
            return
        if self._match(utterance, "restart"):
            self._halt()
            self._forget_save()
            threading.Thread(target=self.start, kwargs={"fresh": True}, daemon=True).start()
            return
        if self._match(utterance, "rules_q"):        # a break while the rules are shown and read
            self._show_rules()
            return
        if self._match(utterance, "help"):              # a break while the help is said
            self._show_pause()
            self._speak(self._say("help"))
            self.take_break()
            return
        if self._match(utterance, "score"):
            self._speak(self._say("standing", standing=game.standing()), wait=False)
            return
        if self._match(utterance, "faster"):
            self._quicker = max(0.6, self._quicker * 0.85)
            self._speak(self._say("faster"), wait=False)
            return
        if self._match(utterance, "slower"):
            self._quicker = min(1.6, self._quicker / 0.85)
            self._speak(self._say("slower"), wait=False)
            return
        # anything else is let be: no talking back while you ride

    def _show_rules(self):
        """The rules on the screen as a page of their own, and read aloud, like
        the board games' - the game holds still meanwhile and waits for
        "ready", then the field comes back."""
        self._held = True
        words = self._words()
        rules = words.get("rules_page", [])
        if self._setting("pictures"):
            self.gui["image"] = rules_url(words["title"], rules, self._portrait(), "#02030d")
            self.gui["title"] = words["title"]
            self.gui["caption"] = ""
            self.gui["fill"] = "PreserveAspectFit"
            self.gui["background_color"] = "#02030d"
            self.gui.show_page("SYSTEM_ImageFrame", override_idle=True)
            self._shown = False
        self._speak(" ".join(rules))
        self.take_break()

    def _show_pause(self):
        self._overlay = self._words()["say"]["hud_pause"]
        self._show()

    # -- stopping ---------------------------------------------------------------------------------

    def _halt(self):
        """Stop the clock (and wait for it), without ending the game."""
        self._stopping.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=5)
        self._thread = None

    def _leave(self):
        try:
            self.deactivate()
        except Exception:
            pass

    def end(self, release=True):
        self._stopping.set()
        self.game = None
        self._held = False
        self.done_waiting()                            # the listener's mode as it was
        self._leave()
        if release:
            self._stop_music()
            try:
                self.gui.release()
            except Exception:
                pass
            self._shown = False
        self._ocp_stopped()

    def can_stop(self, message=None):
        return bool(self.game)

    def stop(self):
        """"Stop": the game is saved and ends - "play ..." goes on with it."""
        if self.game:
            self._save()
            bye = self._say("bye")
            self.end()
            self._speak(bye, wait=False)
            return True
        return False

    def shutdown(self):
        self._stopping.set()
        super().shutdown()

    # -- OCP: "play ..." -----------------------------------------------------------------------------

    def _entry(self, confidence):
        return MediaEntry(uri="light-trails:game", title=self._words()["title"], image=ICON, skill_icon=ICON,
                          playback=PlaybackType.SKILL, media_type=MediaType.GAME, match_confidence=confidence)

    @ocp_search()
    def search_light_trails(self, phrase, media_type=MediaType.GENERIC):
        said = normalize(phrase)
        names = sorted((normalize(n) for n in self._words()["names"]), key=len, reverse=True)
        for n in names:
            if n and f" {n} " in f" {said} ":
                whole = len(n) >= len(said) - 4
                game = media_type in (MediaType.GAME, MediaType.GENERIC)
                confidence = (100 if whole else 90) if game else (80 if whole else 0)
                return [self._entry(confidence)] if confidence else []
        return []

    @ocp_featured_media()
    def featured_light_trails(self):
        playlist = Playlist(title=self._words()["title"], image=ICON, skill_icon=ICON,
                            playback=PlaybackType.SKILL, media_type=MediaType.GAME, match_confidence=100)
        playlist.add_entry(self._entry(100))
        return playlist

    def _ocp_play(self, message=None):
        threading.Thread(target=self.start, daemon=True).start()

    def _ocp_pause(self, message=None):
        if self.game:
            self._held = True
            self._show_pause()
        return True

    def _ocp_resume(self, message=None):
        self._held = False
        return True

    def _ocp_stopped(self):
        playing = getattr(self, "_playing", None)
        if playing is not None and playing.is_set():
            playing.clear()
            self.bus.emit(Message("ovos.common_play.player.state", {"state": PlayerState.STOPPED}))

    # -- the screen and the music -----------------------------------------------------------------

    def _show(self):
        game = self.game
        if not game or not self._setting("pictures"):
            return
        words = game.words
        portrait = game.g["h"] > game.g["w"]
        with self._lock:
            svg = compose(game.g, words, words["title"], overlay=self._overlay, portrait=portrait)
        self.gui["image"] = data_url(svg)
        if not self._shown:
            self.gui["title"] = words["title"]
            self.gui["caption"] = ""
            self.gui["fill"] = "PreserveAspectFit"
            self.gui["background_color"] = "#02030d"
            self.gui.show_page("SYSTEM_ImageFrame", override_idle=True)
            self._shown = True

    def _play_music(self, music=None):
        if not self._music_on() or not self.game:
            return
        music = music or MUSIC[(self.game.g["round"] - 1) % len(MUSIC)]
        if music == self._music:
            return
        self._stop_music()
        # background music: low, and never turned down while it speaks (steady)
        volume = min(1.0, 0.18 * self._setting("music_volume") / 30)
        data = dict(music, volume=round(volume, 2), lang=self.lang, steady=True)
        threading.Thread(target=self._band, args=(data,), daemon=True).start()
        self._music = music

    def _band(self, data):
        self.bus.wait_for_response(Message("ovos.jamband.background.start", data),
                                   "ovos.jamband.background.start.response", timeout=5)

    def _stop_music(self):
        if self._music:
            self.bus.emit(Message("ovos.jamband.background.stop", {"finish": True}))
            self._music = None

    # -- the control panel -------------------------------------------------------------------------

    def handle_panel_status(self, message):
        g = self.game.g if self.game else self._load_game()
        saved = bool(g and g.get("won") is None and g.get("riders"))
        data = {"saved": saved, "playing": self.game is not None}
        if saved:
            words = self._words()
            data["standing"] = Game(g, words).standing()
        self.bus.emit(message.response(data))

    def handle_panel_start(self, message):
        threading.Thread(target=self.start, daemon=True).start()
        self.bus.emit(message.response({"started": True}))

    def handle_panel_reset(self, message):
        if self.game:
            self.end()
        self._forget_save()
        self.bus.emit(message.response({"reset": True}))

    def handle_panel_stop(self, message):
        self.bus.emit(message.response({"stopped": self.stop()}))
