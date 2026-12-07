# 👁 EyeBall ASCII

A dark-fantasy eyeball that lives in your Mac terminal. It blinks, glares, follows your mouse cursor across the **whole screen**, and is drawn entirely with text characters and colour.

![The Eye, HD Blocks style](docs/preview.svg)

## Run it (Mac)

```bash
git clone https://github.com/LowLuke99/EyeBall-Ascii.git
cd EyeBall-Ascii
./eyeball
```

Or double-click **`EyeBall.command`** in Finder; it opens a Terminal window at a good size.

Needs only Python 3.8+ (macOS ships it with the Xcode command line tools: `xcode-select --install`). No packages to install.

## What's in it

- **Hyper-detailed procedural eye**: sphere-shaded eyeball, molten slit pupil that narrows as you get close, glowing iris fibres, bloodshot veins, wet corneal glints, cracked demon skin with ember light, lashes and brows.
- **Alive**: natural blinks and double blinks, saccades and micro-saccades, a heartbeat pulse, rage when you click it, a squint when you come near, and it falls asleep (Zzz) if you leave it alone.
- **Dark-fantasy theme**: blood-red drifting fog, rising embers, a turning rune circle, a dripping-blood title menu. Switch to the *Natural* theme for a plain human eye.
- **Follows your cursor everywhere**: inside the window via terminal mouse reporting, and outside it via the macOS pointer position (auto-calibrated to your window, no permissions needed).
- **Full menu**: five scenes (The Eye, Pair of Eyes, Eye Swarm, Sunset Swing, The Spider), a settings screen, and a help screen. Settings are saved to `~/.config/eyeball-ascii/settings-v2.json`.
- **5 render styles**: HD Blocks (half-block pixels), ASCII Shaded, ASCII Color, Mono ASCII, Phosphor.

### 🌅 Sunset Swing

A swing hangs from a tree beside a lake at sunset. The year turns every two minutes. The tree, ground, lake, sky and weather all change with the season:

- **Spring**: blossom, a rainbow, a light shower and petals on the wind
- **Summer**: a full green canopy, fireflies and the most butterflies
- **Autumn**: orange leaves blowing off the tree, geese flying south in a V
- **Winter**: bare snowy branches, snowfall and a frozen, cracked lake

Butterflies dance around your cursor and rest on flowers when you stop moving. The lake ripples and reflects the sun, and the grass sways in the wind.

![Sunset Swing in autumn](docs/preview-lake.svg)
![Sunset Swing in winter](docs/preview-lake-winter.svg)

### 🕷 The Spider

A hairy spider drops in on a silk thread and crawls around your screen. Each of its eight legs bends at the knee and steps in a real spider's alternating gait. It stalks your cursor, wanders when you are still, rushes at a click and bolts if you click on it. Press **+** for more spiders.

![The Spider](docs/preview-spider.svg)

### More eye styles

![ASCII Shaded style](docs/preview-ascii.svg)

![Pair of Eyes](docs/preview-pair.svg)

## Controls

| Where | Key | Does |
|---|---|---|
| Menu | ↑ ↓ / 1-8 / Enter / click | pick an item |
| Scene | move the mouse | the eye follows |
| Scene | click | poke it (it gets angry) |
| Scene | scroll | dilate / shrink the pupil |
| Scene | B / Space | blink / startle |
| Scene | C / S / P / V | cycle iris / style / pupil / veins |
| Scene | H | hide the status bar |
| Swarm | R | reshuffle the eyes |
| Sunset Swing | N / F | next season / freeze the season |
| Sunset Swing | Space / click | push the swing / scatter the butterflies |
| The Spider | + / - | more / fewer spiders |
| The Spider | Space / click | scare them / lure them (click ON one to shoo it) |
| Anywhere | Esc or Q | back to menu (Q on the menu quits) |

## Command line

```bash
./eyeball --scene eye              # skip the menu (eye, pair, swarm, lake, spider)
./eyeball --style "ASCII Shaded"   # pick a render style
./eyeball --iris "Blood Moon" --pupil Round
./eyeball --snapshot eye.svg       # render one frame to an image and exit
```

## Terminal tips

- **iTerm2, Ghostty, WezTerm, Warp** show 24-bit colour; **Terminal.app** uses 256 colours (still looks good). Force it in Settings → Color depth.
- A dark background and a window around **150×46** look best. Zoom out (⌘ −) for more detail.
- If the eye only tracks inside the window, that is normal while it calibrates: move the mouse over the window once.

## Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT
