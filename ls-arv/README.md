# Lucky Streak star pulse

Renders an overlay video of the red star that pumps and glows with the bass/kick
of a song. Drop it over a photo video in CapCut.

## Setup

1. Install Python 3.10+ and FFmpeg (https://ffmpeg.org/download.html).
2. `pip install -r requirements.txt`
3. Put the star PNG at `assets/star.png` and songs wherever you like.

## Run

    # quick 10-second preview of the best bit
    python star_pulse.py "songs/My Song.mp3" --mode black --start 30 --duration 10

    # full song
    python star_pulse.py "songs/My Song.mp3" --mode black

Output lands in `output/`.

## Which mode for CapCut mobile?

CapCut's handling of alpha video varies by version and platform, so test a short clip first.

| Mode  | File | How to use in CapCut |
|-------|------|----------------------|
| black | .mp4 | Overlay > add the clip > Blend > **Screen**. Black becomes transparent, glow stays luminous. Most reliable. |
| green | .mp4 | Overlay > Cutout > **Chroma Key**, pick the green. Edge quality depends on the key. |
| webm  | .webm | True alpha. Try importing it; if CapCut shows a black box, use black or green. |
| mov   | .mov  | True alpha (ProRes 4444). Works in desktop editors (DaVinci Resolve, CapCut desktop); large files. |

Tip: with `black` mode the star's red is preserved but any dark-red glow edges
fade slightly under Screen blend, which usually looks good.

## Tuning

| Flag | What it does |
|------|--------------|
| `--pump 0.22` | How much bigger the star gets on a hit. 0.1 subtle, 0.4 aggressive. |
| `--glow 1.0` | Glow flash strength. 0 turns it off. |
| `--base-glow 0.15` | Faint always-on glow so the star never looks flat. |
| `--band 40,150` | Frequencies that drive it. Use `60,250` for bass-heavy mixes, `2000,8000` to follow snare/hats. |
| `--gamma 1.4` | Higher = only strong hits pulse. Lower = reacts to everything. |
| `--attack 15 --release 140` | ms. Shorter release = tighter, choppier. Longer = smoother. |
| `--size 0.75` | Star width as a fraction of video width. |
| `--y 0.5` | Vertical position (0 top, 1 bottom). |
| `--fps 30` | Use 60 for smoother motion (twice the render time). |

## Batch all songs

    for f in songs/*.mp3; do python star_pulse.py "$f" --mode black; done

## Matching timing in CapCut

Render from the start of the song (no `--start`) and start the overlay at the
same moment the audio starts in your timeline. Both then stay in sync.
