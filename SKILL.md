---
name: video-watch
license: LicenseRef-MITNC-1.0
description: >-
  Watch, listen to, and break down videos with multimodal models—from local
  footage, screen-recorded tutorials, creator videos, keynotes, or authorized
  unencrypted web streams—into structured shot-by-shot storyboards, cutlists,
  or technical notes. Supports three model tiers out of the box: native
  audiovisual video models (Gemini, GPT-6.3 Astra), vision+audio models
  without raw MP4 support (contact sheets + native MP3/WAV audio), and
  vision+text models (contact sheets + subtitles/ASR). Use whenever the user
  asks to "watch this video", "break down a tutorial/course/film", "拉片",
  "拆解分镜", "看视频写笔记", "审片/看原片", or process multi-episode video
  series safely without blowing up high-tier quota or leaving temporary media
  behind.
---

# Video Watch (`video-watch`)

Analyze any video using a four-stage pipeline: **source-decoupled acquisition →
local `ffmpeg` profile compaction (`prep`) or contact-sheet extraction
(`frames`) → isolated lightweight-model inspection → immediate temp cleanup &
zero-residue audit**.

## Mode Selection (3-Tier Capability Matrix)

| Tier & Host Capability | Subcommand | What the Model Reads | Local ASR Needed? |
| :--- | :---: | :--- | :---: |
| **L1 · Native Video + Audio** (Gemini / Antigravity `read_file`, OpenAI `GPT-6.3 Astra` / Codex `video_read`) | `prep` *(preferred)* | Compact `.mp4` chunks (frames + audio fused) + `scene_cuts.json` | No |
| **L2 · Vision + Native Audio** (older audio-capable GPT / Omni models that reject `.mp4`) | `frames --export-audio` | High-res `2×2` contact sheets (`.jpg`) + `frames_manifest.json` + native chunked audio (`.mp3` / `.wav`) | **No** (model hears audio directly) |
| **L3 · Vision + Text Only** (image+text models with no video or audio input) | `frames` *(+ `--subtitle` or `--export-audio`)* | High-res `2×2` contact sheets (`.jpg`) + `frames_manifest.json` + `.srt`/`.vtt` or local ASR text | Only if no subtitle exists |

## Hard Rules

1. **Match mode honestly.** Use `prep` on native video+audio models; fall back
   to `frames` + subtitles/ASR when the host cannot ingest `.mp4`. Never invent
   audio observations (like BGM genre or mixing dB) if audio was not actually
   heard, and never guess illegible tiny UI text.
2. **Isolate each video to prevent token snowballing.** For multi-video series
   (`>= 2` videos), **never** read many videos in one long flagship context
   (repeated turns multiply media token cost 3–5×). Spawn one independent
   lightweight subagent (e.g. `flash`) per video; if running a flagship model
   (such as `GPT-6.3 Astra`), run a strict 1–3 video pilot and cap wave size.
   Reserve the primary model for rubric design, pilot checks, master synthesis,
   and QA.
3. **Never touch original footage; burn temporary media.** Treat local source
   files as strictly read-only. For temporary web/course downloads, buffer only
   1–7 items at a time inside the temp root and **immediately run `cleanup`**
   after each video's notes are saved so zero video, audio, or watermarked
   contact-sheet files remain.
4. **Compliance & zero secrets.** Never bypass DRM (Widevine/FairPlay),
   paywalls, or CAPTCHAs. Never read, print, store, or commit cookies or auth
   tokens.

## Quick Workflow

### Step 1: Pick a Profile

See [references/profiles-and-sources.md](./references/profiles-and-sources.md)
for full details:

| Profile | Best For | Native `prep` | Compat `frames` |
| :--- | :--- | :---: | :---: |
| `tutorial-ui` *(default)* | Software UI tutorials, slides, code demos | `720p @ 4 fps` (12m/40MB) | `960px` tiles, `scene=0.07` |
| `tutorial-action` | Editing workflows, speed ramps, keyframes, VFX | `720p @ 8 fps` (12m/40MB) | `960px` tiles, `scene=0.07` |
| `film-cut` | Films, commercials, creator shot/pacing analysis | `480p @ 8 fps` (15m/40MB) | `640px` tiles, `scene=0.12` |
| `talk-podcast` | Interviews, podcasts, keynotes, talking heads | `360p @ 1 fps` (20m/40MB) | `640px` tiles, `scene=0.18` |

### Step 2: Prepare Media Locally (0 Model Cost)

Run [scripts/prep_video_watch.py](./scripts/prep_video_watch.py) (Python 3.9+
stdlib + `ffmpeg`/`ffprobe` only):

```bash
# Option A (L1): Native video+audio models (Gemini, GPT-6.3 Astra)
python3 scripts/prep_video_watch.py prep \
  --input "/path/to/video.mp4" \
  --id "clip01" \
  --profile tutorial-ui

# Option B (L2): Vision + native audio models (contact sheets + chunked MP3/WAV, no Whisper needed)
python3 scripts/prep_video_watch.py frames \
  --input "/path/to/video.mp4" \
  --id "clip01" \
  --profile tutorial-ui \
  --export-audio \
  --audio-format mp3

# Option C (L3): Vision + text-only models (attach existing .srt/.vtt or run local ASR on exported MP3)
python3 scripts/prep_video_watch.py frames \
  --input "/path/to/video.mp4" \
  --id "clip01" \
  --profile tutorial-ui \
  --subtitle "/path/to/optional.srt"
```

Each `prep` or `frames` run creates a unique directory under the temp root.
Pass the exact `work_dir` from the JSON result to `cleanup` using the same
`VIDEO_WATCH_TMP_ROOT` setting. To specify `--work-dir`, choose a new path
strictly inside that root. Existing directories (even empty ones) and paths
outside the root are refused with exit code 3.

For temporary split streams inside the temp root, pass `--video raw_v.m4s
--audio raw_a.m4s --destroy-source`.

### Step 3: Inspect & Write Structured Output

- **L1 native mode (`prep`):** read `manifest.json` + `scene_cuts.json`, watch
  each `.mp4` chunk natively, add `start_sec` to convert chunk times to absolute
  timestamps, and write notes per
  [references/templates-and-qa.md](./references/templates-and-qa.md).
- **L2 vision+audio mode (`frames --export-audio`):** read `frames_manifest.json`
  (maps every sheet's `row/col` tile and every audio chunk's `start_sec` to
  exact `[MM:SS]`), feed `*_sheet*.jpg` + `*_audio_seg*.mp3` (or `.wav`)
  directly into the model, and set `watch_mode` to `"compat_frames_native_audio"`.
- **L3 vision+text mode (`frames`):** inspect `*_sheet*.jpg` alongside `.srt` /
  local ASR transcript, and set `watch_mode` to `"compat_contact_sheets"`.
- Record provenance in `watch_log.json` (see
  [examples/watch_log.example.json](./examples/watch_log.example.json)).

### Step 4: Destroy Temp Media & Audit Zero Residue

Immediately after each video's notes are saved and verified non-empty:

```bash
python3 scripts/prep_video_watch.py cleanup "<work_dir>"
```

After a wave or full series, verify zero media residue and zero credential leaks
(exit code `0` required):

```bash
python3 scripts/prep_video_watch.py audit "<archive_dir>" "<temp_root>"
```

## References

- [Profiles, Model Matrix, Sources & Compliance](./references/profiles-and-sources.md)
- [Output Templates, `watch_log.json` Schema & Batch QA](./references/templates-and-qa.md)
- [Example Provenance Log](./examples/watch_log.example.json)
