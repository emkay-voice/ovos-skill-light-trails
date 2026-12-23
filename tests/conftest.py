"""Shared fixtures: the words of each language, and the skill on a fake bus (with no clock)."""
import itertools
import json
import os
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="light-trails-tests-")
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TMP, "config")
os.environ["XDG_DATA_HOME"] = os.path.join(_TMP, "data")

import pytest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
#: Emkay's languages (emkay-voice/design's languages.json) have every text. Other
#: languages come one file at a time from OVOS Localize, so they may be partial.
LANGS = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT", "nb-NO", "nl-NL",
         "pt-BR", "pt-PT", "sv-SE"]
_ids = itertools.count(1)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def words_for(lang):
    w = load(ROOT / "locale" / lang / "light_trails.json")
    w["say"] = {k: (v[0] if isinstance(v, list) else v) for k, v in w["say"].items()}
    return w


@pytest.fixture
def words():
    return words_for("en-US")


@pytest.fixture
def skill():
    """The skill, but its clock does not run by itself: tests tick it (s.tick())."""
    from ovos_utils.fakebus import FakeBus
    from ovos_skill_light_trails import LightTrailsSkill
    import ovos_skill_light_trails as package
    LightTrailsSkill.__del__ = lambda self: None
    package.random.choice = lambda options: options[0]
    bus = FakeBus()
    bus.sent = []
    original = bus.emit

    def emit(message):
        bus.sent.append(message)
        return original(message)
    bus.emit = emit
    s = LightTrailsSkill(bus=bus, skill_id=f"ovos-skill-light-trails.test{next(_ids)}")
    s.said, s.pages = [], []
    s.speak = lambda text, *a, **k: s.said.append(text)
    s.gui.show_page = lambda page, **k: s.pages.append(page)
    s.gui.release = lambda: None
    s._band = lambda data: None
    s._synced_game = lambda: None
    s.clocks = []
    s._start_clock = lambda: (s._stopping.clear(), s.clocks.append(True))   # the test runs s._run() itself
    s._seconds = lambda tick: 0                                             # and a tick takes no time
    yield s
    s._stopping.set()
    s.shutdown()


def sent(skill, msg_type):
    return [m for m in skill.bus.sent if m.msg_type == msg_type]
