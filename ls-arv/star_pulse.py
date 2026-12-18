#!/usr/bin/env python3
"""
star_pulse.py - render an audio-reactive overlay of the Lucky Streak star.

The star scales ("pumps") and glows in time with the bass/kick of a song.
Output is a video you drop on top of your photo video in CapCut (or any editor).

Export modes (--mode):
  mov    ProRes 4444 with real alpha (.mov)           - best quality, big files
  webm   VP9 with real alpha (.webm)                  - small files
  black  star on pure black (.mp4)                    - use Screen blend mode
  green  star on chroma green (.mp4)                  - use Chroma Key tool

Example:
  python star_pulse.py "songs/Song Name.mp3" --star assets/star.png --mode black
"""
import argparse
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
from PIL import Image, ImageFilter


# ----------------------------------------------------------------------------
# Audio analysis
# ----------------------------------------------------------------------------
def analyze_audio(path, fps, band, start, duration, gamma, attack_ms, release_ms):
    """Return (per-video-frame envelope in 0..1, duration in seconds)."""
    y, sr = librosa.load(path, sr=22050, mono=True, offset=start, duration=duration)
    total = len(y) / sr

    n_fft, hop = 2048, 256
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    mask = (freqs >= band[0]) & (freqs <= band[1])
    energy = np.sqrt(S[mask].sum(axis=0))  # bass-band amplitude per STFT frame

    # Emphasise hits: blend raw level with its positive change (onset-ish).
    onset = np.maximum(0, np.diff(energy, prepend=energy[0]))
    sig = energy / (energy.max() + 1e-9) * 0.5 + onset / (onset.max() + 1e-9) * 0.5

    # Resample from STFT frame times to video frame times.
    n_frames = int(np.ceil(total * fps))
    t_stft = librosa.frames_to_time(np.arange(len(sig)), sr=sr, hop_length=hop)
    t_video = np.arange(n_frames) / fps
    sig = np.interp(t_video, t_stft, sig)

    # Normalise using percentiles so one loud peak doesn't flatten everything.
    lo, hi = np.percentile(sig, [10, 98])
    sig = np.clip((sig - lo) / (hi - lo + 1e-9), 0, 1)
    sig = sig ** gamma  # >1 = punchier / fewer weak pulses

    # Envelope follower: fast attack, slower release = a "pump", not a flicker.
    a = 1 - np.exp(-1.0 / (fps * attack_ms / 1000.0))
    r = 1 - np.exp(-1.0 / (fps * release_ms / 1000.0))
    env = np.zeros_like(sig)
    cur = 0.0
    for i, v in enumerate(sig):
        cur += (a if v > cur else r) * (v - cur)
        env[i] = cur
    return env, total


# ----------------------------------------------------------------------------
# Star / glow assets
# ----------------------------------------------------------------------------
def prepare_assets(star_path, canvas_w, size_frac, glow_radius_frac, glow_color):
    star = Image.open(star_path).convert("RGBA")
    # Crop to the visible pixels so the star centers properly regardless of padding.
    bbox = star.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        star = star.crop(bbox)

    target_w = int(canvas_w * size_frac)
    scale = target_w / star.width
    star = star.resize((target_w, max(1, int(star.height * scale))), Image.LANCZOS)

    # Glow: padded, blurred, tinted copy of the star's alpha.
    radius = max(2, int(target_w * glow_radius_frac))
    pad = radius * 3
    alpha = Image.new("L", (star.width + 2 * pad, star.height + 2 * pad), 0)
    alpha.paste(star.getchannel("A"), (pad, pad))
    glow_alpha = alpha.filter(ImageFilter.GaussianBlur(radius))
    # Boost so the blurred halo is actually visible.
    glow_alpha = glow_alpha.point(lambda v: min(255, int(v * 1.8)))
    glow = Image.new("RGBA", alpha.size, glow_color + (0,))
    glow.putalpha(glow_alpha)
    return star, glow


def place(canvas_size, img, cx, cy):
    """Return a full-size RGBA layer with img centered at (cx, cy)."""
    layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    layer.paste(img, (int(cx - img.width / 2), int(cy - img.height / 2)))
    return layer


def scaled(img, s):
    if abs(s - 1.0) < 1e-3:
        return img
    return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.BILINEAR)


# ----------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------
def ffmpeg_cmd(mode, w, h, fps, out):
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if mode == "mov":
        enc = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    elif mode == "webm":
        enc = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24",
               "-auto-alt-ref", "0"]
    else:  # black / green are flat H.264
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", "-preset", "medium",
               "-movflags", "+faststart"]
    return base + enc + [str(out)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("audio")
    p.add_argument("--star", default="assets/star.png")
    p.add_argument("--out", help="output path (default: output/<song>_<mode>.<ext>)")
    p.add_argument("--mode", choices=["mov", "webm", "black", "green"], default="black")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1920)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--start", type=float, default=0.0, help="start offset in seconds")
    p.add_argument("--duration", type=float, default=None, help="seconds to render (use ~10 to preview)")

    g = p.add_argument_group("look")
    g.add_argument("--size", type=float, default=0.75, help="star width as fraction of video width")
    g.add_argument("--y", type=float, default=0.5, help="vertical position, 0=top 1=bottom")
    g.add_argument("--pump", type=float, default=0.22, help="max extra scale on a hit (0.22 = +22%%)")
    g.add_argument("--glow", type=float, default=1.0, help="glow intensity multiplier (0 = off)")
    g.add_argument("--glow-radius", type=float, default=0.06, help="glow blur as fraction of star width")
    g.add_argument("--glow-color", default="255,70,60", help="R,G,B of the glow")
    g.add_argument("--base-glow", type=float, default=0.0, help="always-on glow level 0..1")

    a = p.add_argument_group("audio")
    a.add_argument("--band", default="40,150", help="Hz range that drives the pulse, e.g. 40,150 for kick/bass")
    a.add_argument("--gamma", type=float, default=1.4, help=">1 = only strong hits pulse")
    a.add_argument("--attack", type=float, default=15, help="attack time in ms (lower = snappier)")
    a.add_argument("--release", type=float, default=140, help="release time in ms (higher = smoother)")
    args = p.parse_args()

    audio = Path(args.audio)
    ext = {"mov": "mov", "webm": "webm", "black": "mp4", "green": "mp4"}[args.mode]
    out = Path(args.out) if args.out else Path("output") / f"{audio.stem}_{args.mode}.{ext}"
    out.parent.mkdir(parents=True, exist_ok=True)

    band = tuple(float(x) for x in args.band.split(","))
    glow_color = tuple(int(x) for x in args.glow_color.split(","))

    print(f"Analyzing {audio.name} ...")
    env, total = analyze_audio(audio, args.fps, band, args.start, args.duration,
                               args.gamma, args.attack, args.release)
    n = len(env)
    print(f"{n} frames ({total:.1f}s @ {args.fps} fps)")

    star, glow = prepare_assets(args.star, args.width, args.size, args.glow_radius, glow_color)
    size = (args.width, args.height)
    cx, cy = args.width / 2, args.height * args.y

    bg = {"black": (0, 0, 0, 255), "green": (0, 255, 0, 255)}.get(args.mode)
    proc = subprocess.Popen(ffmpeg_cmd(args.mode, args.width, args.height, args.fps, out),
                            stdin=subprocess.PIPE)
    try:
        for i, e in enumerate(env):
            s = 1.0 + args.pump * e
            frame = Image.new("RGBA", size, (0, 0, 0, 0))

            gi = min(1.0, (args.base_glow + (1 - args.base_glow) * e) * args.glow)
            if gi > 0.01:
                g_img = scaled(glow, s)
                g_img.putalpha(g_img.getchannel("A").point(lambda v, k=gi: int(v * k)))
                frame = Image.alpha_composite(frame, place(size, g_img, cx, cy))

            frame = Image.alpha_composite(frame, place(size, scaled(star, s), cx, cy))

            if bg:
                flat = Image.new("RGBA", size, bg)
                frame = Image.alpha_composite(flat, frame)

            proc.stdin.write(frame.tobytes())
            if i % 90 == 0:
                print(f"  {i}/{n}", end="\r", flush=True)
    except BrokenPipeError:
        print("\nffmpeg closed early - check that it is installed and the mode is supported.", file=sys.stderr)
    finally:
        proc.stdin.close()
        proc.wait()

    print(f"\nDone: {out}")


if __name__ == "__main__":
    main()
