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

"""The game: light trails on a dark grid - and it keeps on going.

You ride a light bike that leaves a wall of light behind it, and so do the
bots. Every tick everyone moves one square. You turn by voice - "left",
"right" - and left and right are the bike's own. Whoever rides into the edge
or a trail is out; the last one riding wins the round, and the first to win
three rounds wins the game.

A turn said a little early waits in a queue, and one is taken each tick: say
"left left" and the bike makes a U-turn. That is what makes it playable by
voice - say the turn before you get there.

The game is plain data (``g``), so it is saved as JSON. Nothing here speaks,
draws or keeps time: the skill ticks it."""
import random
import re
import unicodedata
from collections import deque

DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
LEFT_OF = {"up": "left", "left": "down", "down": "right", "right": "up"}
RIGHT_OF = {v: k for k, v in LEFT_OF.items()}
SIZE = {False: (30, 18), True: (18, 30)}   # the grid, lying and standing
WINS = 3                                   # rounds to win the game
QUEUE = 3                                  # turns that can wait
LEVELS = ("easy", "normal", "hard")


def normalize(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def new_game(bots=2, level="normal", seed=None, portrait=False):
    """A new game against 1-3 bots."""
    bots = max(1, min(3, int(bots)))
    g = {"seed": random.randrange(1 << 30) if seed is None else seed, "bots": bots,
         "level": level if level in LEVELS else "normal", "round": 0, "wins": [0] * (bots + 1),
         "won": None}
    new_round(g, portrait)
    return g


def new_round(g, portrait=False):
    """Everyone at the start: you on the left riding right, the bots on the other sides."""
    w, h = SIZE[bool(portrait)]
    g.update(w=w, h=h, tick=0, queue=[], over=False, round_winner=None)
    g["round"] += 1
    starts = [([2, h // 2], "right"), ([w - 3, h // 2], "left"), ([w // 2, 2], "down"), ([w // 2, h - 3], "up")]
    g["riders"] = [{"pos": list(p), "dir": d, "alive": True, "trail": [list(p)], "crash": None}
                   for p, d in starts[:g["bots"] + 1]]


class Game:
    """One game, played with one language's words."""

    def __init__(self, g, words):
        self.g = g
        self.words = words

    # -- the grid ---------------------------------------------------------------

    def taken(self):
        return {tuple(c) for r in self.g["riders"] for c in r["trail"]}

    def inside(self, x, y):
        return 0 <= x < self.g["w"] and 0 <= y < self.g["h"]

    def free(self, x, y, taken):
        return self.inside(x, y) and (x, y) not in taken

    def ahead(self, rider, way=None, taken=None):
        """Free squares straight ahead (or ``way``) before the edge or a trail."""
        taken = self.taken() if taken is None else taken
        dx, dy = DIRS[way or rider["dir"]]
        x, y = rider["pos"]
        n = 0
        while self.free(x + dx, y + dy, taken) and n < 40:
            x, y, n = x + dx, y + dy, n + 1
        return n

    def room(self, start, taken, limit=150):
        """How many free squares can be reached from ``start`` (a flood fill, up to limit)."""
        if not self.free(*start, taken):
            return 0
        seen, todo = {tuple(start)}, deque([tuple(start)])
        while todo and len(seen) < limit:
            x, y = todo.popleft()
            for dx, dy in DIRS.values():
                n = (x + dx, y + dy)
                if n not in seen and self.free(*n, taken):
                    seen.add(n)
                    todo.append(n)
        return len(seen)

    # -- the bots ---------------------------------------------------------------------

    def _bot_way(self, i, rng, taken):
        rider = self.g["riders"][i]
        d = rider["dir"]
        x, y = rider["pos"]
        options = [w for w in (d, LEFT_OF[d], RIGHT_OF[d]) if self.free(x + DIRS[w][0], y + DIRS[w][1], taken)]
        if not options:
            return d
        level = self.g["level"]
        if level == "easy":                            # only looks one square ahead
            if d in options and rng.random() > 0.12:
                return d
            return rng.choice(options)
        heads = set()                                  # where the others may be next
        for j, r in enumerate(self.g["riders"]):
            if j != i and r["alive"]:
                for dx, dy in DIRS.values():
                    heads.add((r["pos"][0] + dx, r["pos"][1] + dy))
        me = self.g["riders"][0]

        def score(way):
            dx, dy = DIRS[way]
            nxt = (x + dx, y + dy)
            room = self.room(nxt, taken | (heads - {nxt}))
            s = min(room, 120) + (3 if way == d else 0) + rng.random() * 2
            if nxt in heads:                           # don't ride head first into another
                s -= 40
            if level == "hard" and me["alive"]:        # and cut in ahead of you
                mx, my = me["pos"]
                fx, fy = DIRS[me["dir"]]
                tx, ty = mx + 4 * fx, my + 4 * fy
                s -= 0.5 * (abs(nxt[0] - tx) + abs(nxt[1] - ty))
            return s
        return max(options, key=score)

    # -- a tick --------------------------------------------------------------------------

    def turns_in(self, utterance):
        """"left", "right", "left left" -> ["left", "left"], in the order said."""
        said = f" {normalize(utterance)} "
        found = []
        for way in ("left", "right"):
            for name in self.words["turns"][way]:
                n = normalize(name)
                start = 0
                while n:
                    i = said.find(f" {n} ", start)
                    if i < 0:
                        break
                    found.append((i, i + len(n) + 1, way))
                    start = i + 1
        found.sort(key=lambda t: (t[0], -t[1]))
        out, end = [], -1
        for i, stop, way in found:                     # "to the left" is one turn, not two
            if i >= end:
                out.append(way)
                end = stop
        return out

    def queue(self, turns):
        q = self.g["queue"]
        for t in turns:
            if len(q) < QUEUE:
                q.append(t)
        return bool(turns)

    def _move(self, riders, nxt, taken):
        crashed = {i for i, p in nxt.items() if not self.free(*p, taken)}
        crashed |= {i for i, p in nxt.items() if list(nxt.values()).count(p) > 1}   # into the same square
        out = []
        for i, p in nxt.items():
            r = riders[i]
            if i in crashed:
                r["alive"], r["crash"] = False, list(p)
                out.append(("crash", i))
            else:
                r["pos"] = list(p)
                r["trail"].append(list(p))
        return out

    def step(self):
        """Everyone moves one square. Returns what happened, in order:
        ("crash", i), ("round", winner or None), ("won", i)."""
        g = self.g
        if g["over"]:
            return []
        g["tick"] += 1
        rng = random.Random(g["seed"] * 7919 + g["round"] * 131 + g["tick"])
        riders = g["riders"]
        taken = self.taken()
        if riders[0]["alive"] and g["queue"]:
            turn = g["queue"].pop(0)
            riders[0]["dir"] = (LEFT_OF if turn == "left" else RIGHT_OF)[riders[0]["dir"]]
        for i in range(1, len(riders)):
            if riders[i]["alive"]:
                riders[i]["dir"] = self._bot_way(i, rng, taken)
        nxt = {}
        for i, r in enumerate(riders):
            if r["alive"]:
                dx, dy = DIRS[r["dir"]]
                nxt[i] = (r["pos"][0] + dx, r["pos"][1] + dy)
        events = self._move(riders, nxt, taken)
        return events + self._round_over()

    def _round_over(self):
        g = self.g
        alive = [i for i, r in enumerate(g["riders"]) if r["alive"]]
        if 0 in alive and len(alive) > 1:
            return []                                  # you and a bot or more: on it goes
        if len(alive) > 1:                             # you are out, the bots ride it out
            alive = self._ride_on_without_you()
        winner = alive[0] if len(alive) == 1 else None
        g["over"], g["round_winner"] = True, winner
        events = [("round", winner)]
        if winner is not None:
            g["wins"][winner] += 1
            if g["wins"][winner] >= WINS:
                g["won"] = winner
                events.append(("won", winner))
        return events

    def _ride_on_without_you(self):
        """You are out and more than one bot rides on: they ride it out between them, quickly."""
        g = self.g
        for _ in range(g["w"] * g["h"]):
            alive = [i for i, r in enumerate(g["riders"]) if r["alive"]]
            if len(alive) <= 1:
                break
            g["tick"] += 1
            rng = random.Random(g["seed"] * 7919 + g["round"] * 131 + g["tick"])
            taken = self.taken()
            nxt = {}
            for i in alive:
                r = g["riders"][i]
                r["dir"] = self._bot_way(i, rng, taken)
                dx, dy = DIRS[r["dir"]]
                nxt[i] = (r["pos"][0] + dx, r["pos"][1] + dy)
            self._move(g["riders"], nxt, taken)
        return [i for i, r in enumerate(g["riders"]) if r["alive"]]

    def danger(self):
        """For a voice without a screen: (free squares ahead, the side with more room) - or None."""
        me = self.g["riders"][0]
        if not me["alive"]:
            return None
        taken = self.taken()
        x, y = me["pos"]
        rooms = {}
        for side, way in (("left", LEFT_OF[me["dir"]]), ("right", RIGHT_OF[me["dir"]])):
            dx, dy = DIRS[way]
            rooms[side] = self.room((x + dx, y + dy), taken, limit=80)
        side = max(rooms, key=rooms.get) if any(rooms.values()) else None
        return self.ahead(me, taken=taken), side

    # -- words --------------------------------------------------------------------------------

    def say(self, key, **values):
        text = self.words["say"][key]
        if isinstance(text, list):
            text = random.choice(text)
        return text.format(**values)

    def name(self, i):
        return self.words["say"]["you"] if i == 0 else self.words["bots"][(i - 1) % len(self.words["bots"])]

    def standing(self):
        """"You 1, Volt 2 and Neon 0." """
        parts = [f"{self.name(i)} {w}" for i, w in enumerate(self.g["wins"])]
        return ", ".join(parts[:-1]) + f" {self.words['say']['and']} " + parts[-1]

    def says(self, utterance, key):
        said = f" {normalize(utterance)} "
        return any(f" {normalize(w)} " in said for w in self.words[key])

    def round_news(self, events):
        """What happened, in words: who crashed, who won the round, and the game."""
        g = self.g
        parts = []
        for event, i in events:
            if event == "round":
                if i == 0:
                    parts.append(self.say("round_you"))
                elif i is None:
                    parts.append(self.say("round_draw"))
                else:
                    parts.append(self.say("round_bot", name=self.name(i)))
            elif event == "won":
                parts = parts[:-1] if parts else parts
                parts.append(self.say("won_you") if i == 0 else self.say("won_bot", name=self.name(i)))
        if g["won"] is None and any(e == "round" for e, _ in events):
            parts.append(self.say("standing", standing=self.standing()))
        return " ".join(parts)
