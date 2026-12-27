# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-skill-light-trails/main/icon.png' card_color='#00617A' width='50' height='50' style='vertical-align:bottom'/> Light Trails

> **Alpha** – the first release; it may still change.

**A light-bike game by voice.** You ride a light bike on a dark grid, leaving a wall of light behind
you – and so do the bots. It keeps on going: say *left* or *right* in time, and don't ride into a
wall. The last one riding wins the round; three rounds win the game. Made for
[Emkay](https://emkay.ai), works on any OpenVoiceOS.

<img src='https://raw.githubusercontent.com/emkay-voice/ovos-skill-light-trails/main/screenshot.png' alt='Light Trails on a lying screen' height='300'/> <img src='https://raw.githubusercontent.com/emkay-voice/ovos-skill-light-trails/main/screenshot-portrait.png' alt='Light Trails on a standing screen' height='300'/>

## Examples

```
"play Light Trails"               "start Light Trails over"
"left"  "right"  "turn left"      "left left"   (a U-turn)
"faster"  "slower"                "what's the score?"
"pause" ... "ready"               "help"   "show the rules"
"stop playing"

"spil Lysspor", "venstre", "højre", "venstre venstre", "hurtigere", "pause", "stop spillet"   (Danish)
```

## How it plays

- Everyone moves one square every tick – you and one to three bots (Volt, Neon and Pixel).
- **Left** and **right** are the bike's own: *left* turns the bike to its left, whichever way it rides.
- **Say the turn a little early.** A turn that comes before you get there waits in a queue (up to
  three), and one is taken each tick – the arrows at the top show what is waiting. *Left left* is a U-turn.
- Ride into the edge or any trail – yours too – and you are out. Two bikes into the same square: both out.
- The last one riding wins the round. When you are out, the bots ride it out between them in a flash.
- The first to win **three rounds** wins the game. Each round gets a little quicker as it goes on.

## Played by voice, the OpenVoiceOS way

Nothing special is needed on the device: the game uses OpenVoiceOS' own listening.

- **No wake word while you ride.** The game asks the listener for its *hybrid* mode (through
  [ovos-patient-listening](https://github.com/emkay-voice/ovos-patient-listening)) and keeps it
  open while you play; when the game ends, the listener goes back to how it was. A listener
  without modes is asked to listen again and again (`mycroft.mic.listen`).
- **Your turns go to the game first** (converse), before any other skill – so *left* is the bike's.
  A turn is queued right where it is heard, so it is in time for the next tick.
- **The speed fits the device.** How quickly a turn is heard depends on the device's speech
  recognition. *Slow* gives a square every 1.5 seconds, *normal* 1.1, *fast* 0.75 – and *faster* and
  *slower* change it while you play.
- **No screen?** Turn on *Say when a wall is near*: the game says "wall ahead – more room to the
  left" when you get close, and waits while it says it.
- **Pause** or *I need a break* pauses the game, *ready* goes on with *ready, set, go*. While you
  ride, nothing else is said back – words the game doesn't know are let be.

## Saved as you go

The score is saved after every round, on the device – and, where a sync plugin answers
`ovos.sync.set` (My Emkay does), for your other devices too. *Stop playing*, and *play Light
Trails* goes on with the score as it was, with a new round.

## Pictures and music

The grid is drawn every tick: glowing trails in cyan (you), orange, pink and green, a bright
square for each bike's head, a burst where one crashed, and at the top who has won how many
rounds and the turns that are waiting. It is one plain SVG, so it shows on every screen. On a
standing screen the grid stands too.

The [jam band](https://github.com/emkay-voice/ovos-skill-jamband) plays disco and rock under the
rounds. It is background music: low, and never turned down while the game speaks.

## Settings

In the control panel (*Light Trails*, under Games): the score of the game on now or the saved one,
play on the device, start over, stop, and change the settings below.

## Without the control panel

The settings are in `~/.config/mycroft/skills/ovos-skill-light-trails.emkay-voice/settings.json`:

| Setting | Default | What it does |
|---|---|---|
| `speed` | `"normal"` | `"slow"`, `"normal"` or `"fast"`. Slow suits a device that is slow to hear what is said |
| `bots` | `2` | How many bots you ride against: 1, 2 or 3 |
| `level` | `"normal"` | How good the bots are: `"easy"` (they look one square ahead), `"normal"` (they look for room) or `"hard"` (they also try to cut in ahead of you) |
| `pictures` | `true` | Show pictures on the screen |
| `spoken_warnings` | `false` | Say when a wall is near, and where there is room: for a device without a screen |
| `music` | `true` | Background music from the [jam band](https://github.com/emkay-voice/ovos-skill-jamband) |
| `music_volume` | `20` | How loud the music is, 5–100 |
| `listen_during_music` | `true` | Play the music while you play; your ways are heard over it. Turn it off on a device that hears its own music as words, and the game is quiet |
| `layout` | `"auto"` | `"auto"` (as the screen stands), `"portrait"` or `"landscape"` |

For example, to begin gently:

```json
{
  "speed": "slow",
  "bots": 1,
  "level": "easy"
}
```

OpenVoiceOS makes the file the first time the skill runs: add your lines inside its `{ }` and keep
the rest. Changes work from the next game.

## For developers

The game (`engine.py`) is plain Python with no OVOS in it:
`Game(new_game(bots=2), words)`, `game.queue(game.turns_in("left"))`, `game.step()`. The game is a
small dict that is saved as JSON; the skill keeps the clock. The words of each language are in
`locale/<lang>/light_trails.json`.

## Languages

Catalan, Danish, Dutch, English, French, Galician, German, Italian, Norwegian (bokmål), Portuguese
(Brazil and Portugal), Spanish, Swedish and Basque. Everything except English and Danish is machine
translated and only loosely read through by a native Dane – corrections are very welcome.

## Category

**Entertainment**

## Tags

#game #arcade #kids #emkay

## Questions and ideas

Ask, share an idea or show what you made in [Store & Skills](https://github.com/orgs/emkay-voice/discussions/categories/store-skills) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-skill-light-trails/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.
