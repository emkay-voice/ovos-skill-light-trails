"""Every language has the rules page, like the board games ("show the rules")."""
import json
from pathlib import Path

from ovos_skill_light_trails.rules import rules_page, rules_url

ROOT = Path(__file__).resolve().parent.parent


def test_every_language_has_the_rules():
    for f in sorted(ROOT.glob("locale/*/light_trails.json")):
        words = json.loads(f.read_text(encoding="utf-8"))
        assert words.get("rules_q"), f
        assert len(words.get("rules_page", [])) >= 4, f
        assert all(isinstance(line, str) and line.strip() for line in words["rules_page"]), f


def test_the_rules_page_is_drawn():
    words = json.loads((ROOT / "locale/en-US/light_trails.json").read_text(encoding="utf-8"))
    for portrait in (False, True):
        svg = rules_page(words["title"], words["rules_page"], portrait=portrait)
        assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert rules_url(words["title"], words["rules_page"]).startswith("data:image/svg+xml;base64,")
