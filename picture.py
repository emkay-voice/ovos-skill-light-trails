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

"""The picture of the game as it is: the grid, the glowing trails, the bikes'
heads and who has won how many rounds. One plain SVG - no scripts, no
animation, no filters - so it shows on every screen. A new one is drawn every
tick; the skill sends it to the screen."""
import base64

W, H = 800, 500                  # lying
PW, PH = 480, 960                # standing
COLOURS = ["#38e8ff", "#ff9f1c", "#ff4dd2", "#a6ff4d"]     # you, then the bots
FONT = 'font-family="DejaVu Sans, Verdana, sans-serif"'
DEFS = ('<defs>'
        '<radialGradient id="bg" cx="0.5" cy="0.45" r="0.85"><stop offset="0" stop-color="#101a4a"/>'
        '<stop offset="0.6" stop-color="#070b26"/><stop offset="1" stop-color="#02030d"/></radialGradient>'
        '<linearGradient id="title" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#38e8ff"/>'
        '<stop offset="0.5" stop-color="#7d8bff"/><stop offset="1" stop-color="#ff4dd2"/></linearGradient>'
        '</defs>')
ARROW = {"left": "↰", "right": "↱"}


def _grid(g, x0, y0, cell):
    w, h = g["w"], g["h"]
    out = [f'<rect x="{x0}" y="{y0}" width="{w * cell}" height="{h * cell}" fill="#03051a" fill-opacity="0.75"/>']
    lines = [f"M{x0 + i * cell} {y0} V{y0 + h * cell}" for i in range(w + 1)]
    lines += [f"M{x0} {y0 + j * cell} H{x0 + w * cell}" for j in range(h + 1)]
    out.append(f'<path d="{" ".join(lines)}" stroke="#2a3d9a" stroke-opacity="0.35" stroke-width="1"/>')
    out.append(f'<rect x="{x0}" y="{y0}" width="{w * cell}" height="{h * cell}" fill="none" '
               f'stroke="#7d8bff" stroke-opacity="0.35" stroke-width="10"/>'
               f'<rect x="{x0}" y="{y0}" width="{w * cell}" height="{h * cell}" fill="none" '
               f'stroke="#c9d2ff" stroke-width="2"/>')
    return out


def _trail(rider, colour, x0, y0, cell):
    pts = " ".join(f"{x0 + x * cell + cell / 2:.1f},{y0 + y * cell + cell / 2:.1f}" for x, y in rider["trail"])
    dim = 1.0 if rider["alive"] else 0.4
    k = cell / 24
    out = [f'<polyline points="{pts}" fill="none" stroke="{colour}" stroke-opacity="{0.18 * dim:.2f}" '
           f'stroke-width="{20 * k:.1f}" stroke-linecap="round" stroke-linejoin="round"/>',
           f'<polyline points="{pts}" fill="none" stroke="{colour}" stroke-opacity="{0.55 * dim:.2f}" '
           f'stroke-width="{9 * k:.1f}" stroke-linecap="round" stroke-linejoin="round"/>',
           f'<polyline points="{pts}" fill="none" stroke="#ffffff" stroke-opacity="{0.9 * dim:.2f}" '
           f'stroke-width="{2.6 * k:.1f}" stroke-linecap="round" stroke-linejoin="round"/>']
    hx, hy = rider["pos"]
    cx, cy = x0 + hx * cell + cell / 2, y0 + hy * cell + cell / 2
    if rider["alive"]:
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{cell * 0.95:.1f}" fill="{colour}" fill-opacity="0.25"/>'
                   f'<rect x="{cx - cell * 0.42:.1f}" y="{cy - cell * 0.42:.1f}" width="{cell * 0.84:.1f}" '
                   f'height="{cell * 0.84:.1f}" rx="{cell * 0.2:.1f}" fill="{colour}"/>'
                   f'<rect x="{cx - cell * 0.2:.1f}" y="{cy - cell * 0.2:.1f}" width="{cell * 0.4:.1f}" '
                   f'height="{cell * 0.4:.1f}" rx="{cell * 0.1:.1f}" fill="#ffffff"/>')
    elif rider.get("crash"):
        bx, by = rider["crash"]
        bx, by = x0 + bx * cell + cell / 2, y0 + by * cell + cell / 2
        spikes = " ".join(f"M{bx:.1f} {by:.1f} l{dx * cell:.1f} {dy * cell:.1f}"
                          for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)))
        out.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{cell * 1.1:.1f}" fill="{colour}" fill-opacity="0.25"/>'
                   f'<path d="{spikes}" stroke="{colour}" stroke-width="{3 * k:.1f}" stroke-linecap="round"/>'
                   f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{cell * 0.3:.1f}" fill="#ffffff"/>')
    return out


def _chip(x, y, colour, name, wins, alive, size=17):
    stars = "".join("★" if n < wins else "☆" for n in range(3))
    opacity = "1" if alive else "0.45"
    return (f'<g opacity="{opacity}"><circle cx="{x + 9}" cy="{y - size * 0.35:.1f}" r="8" fill="{colour}"/>'
            f'<text x="{x + 24}" y="{y}" {FONT} font-size="{size}" font-weight="bold" fill="#ffffff">{name}</text>'
            f'<text x="{x + 24}" y="{y + size + 4}" {FONT} font-size="{size}" fill="{colour}" letter-spacing="2">{stars}</text></g>')


def _overlay(text, x, y, w, h, size=46):
    if not text:
        return ""
    return (f'<rect x="{x + w * 0.1:.1f}" y="{y + h / 2 - size:.1f}" width="{w * 0.8:.1f}" height="{size * 2}" rx="22" '
            f'fill="#03051a" fill-opacity="0.85" stroke="#7d8bff" stroke-width="2"/>'
            f'<text x="{x + w / 2:.1f}" y="{y + h / 2 + size / 3:.1f}" {FONT} font-size="{size}" font-weight="bold" '
            f'fill="#ffffff" text-anchor="middle">{text}</text>')


def compose(g, words, title="LIGHT TRAILS", overlay="", portrait=False):
    """The SVG of the game as it is now: 800 x 500 lying, 480 x 960 standing.
    ``overlay`` is a word in the middle ("3", "2", "1", "GO", "PAUSE")."""
    say = words["say"]
    names = [say["you"]] + [words["bots"][(i - 1) % len(words["bots"])] for i in range(1, len(g["riders"]))]
    queued = " ".join(ARROW[t] for t in g.get("queue", []))
    if portrait:
        cell = min((PW - 28) / g["w"], 720 / g["h"])
        x0, y0 = (PW - g["w"] * cell) / 2, 220
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {PW} {PH}" width="{PW}" height="{PH}">', DEFS,
               f'<rect width="{PW}" height="{PH}" fill="url(#bg)"/>',
               f'<text x="{PW / 2}" y="58" {FONT} font-size="38" font-weight="bold" fill="url(#title)" '
               f'text-anchor="middle" letter-spacing="4">{title.upper()}</text>',
               f'<text x="{PW / 2}" y="88" {FONT} font-size="16" fill="#8fa2ff" text-anchor="middle" '
               f'letter-spacing="3">{say["hud_round"]} {g["round"]}</text>']
        for i, r in enumerate(g["riders"]):
            out.append(_chip(24 + (i % 2) * 220, 128 + (i // 2) * 48, COLOURS[i], names[i], g["wins"][i], r["alive"], size=16))
        out.append(f'<text x="{PW - 24}" y="88" {FONT} font-size="26" fill="{COLOURS[0]}" text-anchor="end">{queued}</text>')
    else:
        cell = min((W - 40) / g["w"], (H - 76) / g["h"])
        x0, y0 = (W - g["w"] * cell) / 2, 66
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">', DEFS,
               f'<rect width="{W}" height="{H}" fill="url(#bg)"/>',
               f'<text x="{x0}" y="40" {FONT} font-size="28" font-weight="bold" fill="url(#title)" '
               f'letter-spacing="3">{title.upper()}</text>',
               f'<text x="{x0}" y="58" {FONT} font-size="12" fill="#8fa2ff" letter-spacing="3">'
               f'{say["hud_round"]} {g["round"]}</text>']
        for i, r in enumerate(g["riders"]):
            out.append(_chip(300 + i * 118, 30, COLOURS[i], names[i], g["wins"][i], r["alive"], size=14))
        out.append(f'<text x="{W - 20}" y="44" {FONT} font-size="24" fill="{COLOURS[0]}" text-anchor="end">{queued}</text>')
    out += _grid(g, x0, y0, cell)
    for i in range(len(g["riders"]) - 1, -1, -1):
        out += _trail(g["riders"][i], COLOURS[i], x0, y0, cell)
    out.append(_overlay(overlay, x0, y0, g["w"] * cell, g["h"] * cell, size=44 if portrait else 46))
    out.append("</svg>")
    return "".join(out)


def data_url(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
