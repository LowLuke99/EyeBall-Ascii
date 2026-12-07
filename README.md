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
- **Full menu**: three scenes (The Eye, Pair of Eyes, Eye Swarm), a settings screen, and a help screen. Settings are saved to `~/.config/eyeball-ascii/settings-v2.json`.
- **5 render styles**: HD Blocks (half-block pixels), ASCII Shaded, ASCII Color, Mono ASCII, Phosphor.

![ASCII Shaded style](docs/preview-ascii.svg)

![Pair of Eyes](docs/preview-pair.svg)

## Controls

| Where | Key | Does |
|---|---|---|
| Menu | ↑ ↓ / 1-6 / Enter / click | pick an item |
| Scene | move the mouse | the eye follows |
| Scene | click | poke it (it gets angry) |
| Scene | scroll | dilate / shrink the pupil |
| Scene | B / Space | blink / startle |
| Scene | C / S / P / V | cycle iris / style / pupil / veins |
| Scene | H | hide the status bar |
| Swarm | R | reshuffle the eyes |
| Anywhere | Esc or Q | back to menu (Q on the menu quits) |

## Command line

```bash
./eyeball --scene eye              # skip the menu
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
