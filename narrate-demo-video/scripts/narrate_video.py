#!/usr/bin/env python3
"""Mix per-paragraph voice-over clips into a silent demo video.

Usage: narrate_video.py config.json [--dry-run]

config.json
  video      path to the silent mp4
  audio_dir  folder with 01.mp3, 02.mp3 ... (one clip per paragraph, in order)
  out        output mp4
  cues       start time (seconds, ORIGINAL silent video) of each paragraph, same order as the clips
  gap        seconds of air kept after a clip before the next cue (default 0.4)
  cuts       optional [[start, end], ...] ranges (ORIGINAL timeline) to remove, e.g. a static "waiting" screen
  end        optional: video length in seconds (default: probed)

What it does
  1. For every clip that would run past the next cue, freezes the last frame of the scene
     (tpad clone) at that cue for just long enough (overrun + gap). The voice is never sped up.
  2. Removes the cut ranges from the video; clips after a cut start earlier by the same amount.
  3. Places every clip with adelay at its (shifted) cue, mixes with amix normalize=0, encodes
     H.264 CRF 18 / AAC 192k, 25 fps.
Prints the freezes it inserted, so you can report them.
"""
import json, subprocess, sys

def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))

cfg = json.load(open(sys.argv[1]))
dry = "--dry-run" in sys.argv
V, A, out = cfg["video"], cfg["audio_dir"], cfg["out"]
cue, GAP = cfg["cues"], cfg.get("gap", 0.4)
cuts = sorted(tuple(c) for c in cfg.get("cuts", []))
vd = cfg.get("end") or dur(V)
n = len(cue)
d = [dur(f"{A}/{i+1:02d}.mp3") for i in range(n)]

freezes = {}  # original time -> extra seconds
for i in range(n - 1):
    over = cue[i] + d[i] + GAP - cue[i + 1]
    if over > 0:
        freezes[round(cue[i + 1], 2)] = round(over, 2)
last_over = cue[-1] + d[-1] - vd
print("freezes (original time: +seconds):", freezes)
if last_over > 0:
    print(f"WARNING: last clip runs {last_over:.2f}s past the end of the video; extend the closing card")
total = vd + sum(freezes.values()) - sum(b - a for a, b in cuts)
print(f"output length ~{total:.1f}s")
if dry:
    sys.exit(0)

bounds = sorted({0, vd, *freezes, *[x for c in cuts for x in c]})
inside = lambda a, b: any(a >= c0 and b <= c1 for c0, c1 in cuts)
parts, labels = [], []
for k in range(len(bounds) - 1):
    a, b = bounds[k], bounds[k + 1]
    if inside(a, b):
        continue
    f = f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS"
    if round(b, 2) in freezes:
        f += f",tpad=stop_mode=clone:stop_duration={freezes[round(b, 2)]}"
    parts.append(f + f"[v{k}]")
    labels.append(f"[v{k}]")
fc = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(labels)}:v=1:a=0[v]"

ins, al = [], []
for i in range(n):
    shift = sum(x for t, x in freezes.items() if t <= cue[i]) - sum(c1 - c0 for c0, c1 in cuts if c1 <= cue[i])
    ms = int(round((cue[i] + shift) * 1000))
    ins += ["-i", f"{A}/{i+1:02d}.mp3"]
    al.append(f"[{i+1}:a]adelay={ms}|{ms}[a{i}]")
fc += ";" + ";".join(al) + ";" + "".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest[a]"

subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", V, *ins, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "25", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", "-t", str(total), out], check=True)
print("wrote", out, f"{dur(out):.1f}s")
