---
name: narrate-demo-video
description: >-
  Turn a silent product-demo video plus a voice-over script into a narrated video with ElevenLabs
  (MCP connector) and ffmpeg: one mp3 per paragraph, placed at cue times, freeze-frames inserted
  where a clip overruns, dead "waiting" stretches cut out. Proven on the Atlas Wargame Studio
  5-minute demo (worked example, not a requirement). Use it for: "voice-over for the demo video", "generate mp3 for each section",
  "ElevenLabs narration", "add narration to the mp4", "cue sheet", "VOICEOVER.md",
  "Demo-Walkthrough.md", "remove the blank stretch", "narrated demo".
---

# narrate-demo-video: voice-over and mix

## What it is
Works for any silent demo video, from any source. To record the screen first (a scripted tour of a local web app), use `demo-video`; this skill is the step after it.

A repeatable way to narrate a silent demo video. Inputs live in a demo package (example: `RAS-Atlas-Wargame-Demo/`):
- `01-Demonstration/<name>.mp4`: the silent video.
- `01-Demonstration/Demo-Walkthrough.md`: the **cue sheet** (paragraph number, start time, minimum time on screen).
- `04-Narration/VOICEOVER.md`: the text, one paragraph per section, no markup.
- `04-Narration/VOICEOVER-NOTES.md`: voice settings, pronunciation notes, ffmpeg hint, wording to review.

Read all three first. The notes file decides pronunciation and whether to speed anything up (rule so far: never speed up the voice; hold the video instead).

## Steps
1. **Read** the three files. Count paragraphs in `VOICEOVER.md` and rows in the cue sheet; they must match.
2. **Voice**: use the voice the user names (used so far: `EwzF7Z2UMSib9JaKx0Kg`, "Jeremy - Warm, Trustworthy, Sincere"). A voice_id only comes from the user or `creative_list_voices`.
3. **Generate** with `mcp__plugin_elevenlabs_elevenlabs__creative_generate_speech`, one call per paragraph, `model_id: eleven_v4`, `generations_count: 1` (the default is 2 and doubles the cost). First call `creative_create_flow` and pass its `flow_id` to every call so all takes sit on one canvas. Send the paragraph text exactly; the only allowed substitution is the one the notes permit (e.g. "RÁS" written "Rows" if the voice can't say it; say so to the user, since you cannot listen).
4. **Pace the calls.** The free plan rejects a burst: about 16 calls in one message worked, the rest failed with "per-minute generation limit" (nothing charged, and the tool says to stop for that turn). Send at most ~10 per message, then poll. Do not retry within the same turn after that error.
5. **Credits.** 21 paragraphs, about 550 words, cost about 3,500 credits. A run that exceeds the quota ends as `failed` with "exceeds your quota ... 0 credits remaining" (also for a call that was only retrying). Tell the user, and resume only after they top up.
6. **Poll** with `creative_get_flow_run_status` (`flow_id` plus `session_ids`). The reply is huge (word timings, signed URLs), so it gets saved to a file; read it with `jq`, never in full. Statuses: `completed`, `pending` (may be auto-retrying a concurrency limit), `failed`. Match generations to paragraphs by `prompt` prefix, not by order, because order differs.
7. **Download** `content_url` with `curl -sfL` into `04-Narration/audio/NN.mp3` (two-digit paragraph number). URLs are signed and expire in about 2 hours.
8. **Mix** with `scripts/narrate_video.py` (below), then check the result.

## Mixing: `scripts/narrate_video.py`
```bash
python3 ~/.claude/skills/narrate-demo-video/scripts/narrate_video.py config.json --dry-run   # report only
python3 ~/.claude/skills/narrate-demo-video/scripts/narrate_video.py config.json
```
`scripts/example-config.json` is the Wargame demo's config (paths relative to the package; make them absolute). Needs `ffmpeg` and `ffprobe`.
- Cue times come from the cue sheet, in the **original** video's time.
- A clip that would run past the next cue gets a **freeze-frame** at that cue (overrun + `gap`, default 0.4 s). Later clips shift by the same amount. For the Wargame demo: +0.68 s at 0:32, +0.70 at 1:04.5, +3.20 at 3:35, +1.56 at 3:46, +1.74 at 4:15.
- `cuts` removes ranges (original time) and pulls later clips earlier. Use it for a long static wait, e.g. the "Drafting..." screen while Atlas Knowledge writes an inject (Wargame demo: `[146.62, 158.62]`).
- When the user gives a time from the **narrated** video, convert to original time first: subtract the freezes that come before it. Then look at frames (`ffmpeg -ss T -i out.mp4 -frames:v 1`) and run `silencedetect` to confirm the stretch is really static and silent before cutting.
- The last clip must end before the video does; the script warns if not.

## Gotchas
- You cannot hear the audio. Say so; ask the user to check pronunciation (names, "RÁS"), and offer to regenerate single clips (`NN.mp3`) and rebuild.
- Regenerating one clip means one new `creative_generate_speech` call (credits) and re-running the script; nothing else changes.
- Keep everything local: scratch files in the session scratchpad, finals next to the source video, and do not overwrite the silent original.
- Existing ElevenLabs mp3 files in a repo's `docs/videos/` may belong to older videos; the notes file says so. Do not reuse them.
- Do not quote legal or regulatory deadlines in narration; the Wargame script deliberately does not.

## Report back
State: which clips exist, which failed and why, the freezes and cuts applied, final length, and what was not verified (listening).
