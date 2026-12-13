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

"""The rules as a page of their own, the same as in emkay-voice's board games
(boardgame.py's rules_page): "show the rules" (words "rules_q") puts the
rules (words "rules_page", a list of short lines) on the screen and reads
them."""
import base64
from xml.sax.saxutils import escape


def wrap(text, width):
    """Lines of at most width characters (words are not broken)."""
    lines, line = [], ""
    for word in str(text).split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + ([line] if line else [])


def rules_page(title, rules, portrait=False, background="#0b1020", accent="#ffd23f"):
    """The rules as a page: the title, and each rule as a bullet, wrapped to fit."""
    W, H = (480, 960) if portrait else (800, 500)
    width = 30 if portrait else 54
    size = 22 if portrait else 21
    step = size * 1.38
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
           f'<rect width="{W}" height="{H}" fill="{background}"/>',
           f'<text x="{W / 2}" y="{58 if portrait else 46}" text-anchor="middle" font-size="{30 if portrait else 28}" '
           f'font-weight="bold" letter-spacing="3" fill="{accent}" font-family="DejaVu Sans, Arial, sans-serif">'
           f'{escape(str(title).upper())}</text>']
    y = (110 if portrait else 84)
    for rule in rules:
        lines = wrap(rule, width)
        out.append(f'<circle cx="{28}" cy="{y - size * 0.35:.1f}" r="4.5" fill="{accent}"/>')
        for line in lines:
            out.append(f'<text x="44" y="{y:.1f}" font-size="{size}" fill="#eef2ff" '
                       f'font-family="DejaVu Sans, Arial, sans-serif">{escape(line)}</text>')
            y += step
        y += step * 0.35
    out.append("</svg>")
    return "".join(out)


def rules_url(title, rules, portrait=False, background="#0b1020", accent="#ffd23f"):
    svg = rules_page(title, rules, portrait, background, accent)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
