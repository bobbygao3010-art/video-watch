# `video-watch` — Portable Multimodal Video-Watching & Storyboard Skill (v1.2.0)

A self-contained, cross-platform AI Agent Skill for watching and breaking down
any video (local footage, software tutorials, creator videos, keynotes, or
authorized unencrypted web streams) into structured shot-by-shot storyboards,
cutlists, or technical notes—keeping UI menus readable, controlling token cost
via per-video isolation, and guaranteeing immediate destruction of temporary
media.

## Model Compatibility Matrix (3 Tiers)

| Tier | Model / Host Class | Mode | What Gets Fed In | Local Whisper Needed? |
| :---: | :--- | :--- | :--- | :---: |
| **L1** | **Gemini family** (Antigravity `read_file`; `flash` recommended for batch) | **Native Video (`prep`)** | Compact `.mp4` chunks (frames + audio fused) | No |
| **L1** | **OpenAI `GPT-6.3 Astra`** (Codex / Responses API `video_read`) | **Native Video (`prep`)** | Compact `.mp4` chunks (use pilot gates & per-video isolation) | No |
| **L2** | **Vision + Native Audio models** (older audio-capable GPT / Omni models rejecting `.mp4`) | **Frames + Native Audio (`frames --export-audio`)** | `2×2` `.jpg` contact sheets + chunked `.mp3`/`.wav` audio straight to model | **No** |
| **L3** | **Vision + Text-only models** (no raw video or audio ingestion) | **Frames + Transcript (`frames`)** | `2×2` `.jpg` contact sheets + `.srt`/`.vtt` or local ASR (`whisper`) | Only without `.srt` |

## Features

- **Zero Python dependencies**: `scripts/prep_video_watch.py` uses Python 3.9+
  stdlib + `ffmpeg` / `ffprobe` only.
- **3-tier model coverage**: `prep` for native `.mp4` models (L1), `frames
  --export-audio` (chunked `.mp3`/`.wav`/`.m4a` + `2×2` `.jpg` contact sheets)
  for vision+audio models (L2) without requiring Whisper, and `frames` +
  subtitles/ASR for vision+text models (L3).
- **4 content-tuned profiles**: `tutorial-ui`, `tutorial-action`, `film-cut`,
  and `talk-podcast` with automatic duration & MB chunking plus `ffmpeg`
  scene-change detection (`scene_cuts.json`).
- **Quota-safe batch architecture**: Per-video isolated subagents so media
  tokens never snowball across conversation turns.
- **Strict safety guardrails**: Local original files stay strictly read-only;
  `cleanup` and `--destroy-source` refuse to touch any path outside the
  designated temporary root; built-in `audit` verifies zero media residue and
  zero credential leaks.

## Prerequisites

- Python `3.9+`
- `ffmpeg` and `ffprobe` on `PATH`
- Any compatible AI coding agent supporting Agent Skills (Antigravity, Codex,
  OpenCode, etc.)

## Installation

Unzip `video-watch/` into any standard Agent Skills discovery directory:

- **Antigravity (global)**: `~/.gemini/config/skills/video-watch/`
- **Cross-agent standard (Antigravity / Codex / OpenCode)**: `~/.agents/skills/video-watch/`
- **Project-local**: `<your-repo>/.agents/skills/video-watch/`

### Optional Environment Variable

By default, temporary transcoded chunks and contact sheets are written to:
1. `$VIDEO_WATCH_TMP_ROOT` (if set), else
2. `<OS temp dir>/video_watch_tmp`

Each `prep` or `frames` run creates a unique directory under the temp root.
Pass the exact `work_dir` from the JSON result to `cleanup` using the same
`VIDEO_WATCH_TMP_ROOT` setting. To specify `--work-dir`, choose a new path
strictly inside that root. Existing directories (even empty ones) and paths
outside the root are refused with exit code 3.

## Quick CLI Test

```bash
# List profiles and resolved temp root
python3 video-watch/scripts/prep_video_watch.py profiles

# L1: Native audiovisual mode (Gemini / GPT-6.3 Astra)
python3 video-watch/scripts/prep_video_watch.py prep \
  --input "/path/to/clip.mp4" \
  --id "demo" \
  --profile tutorial-ui

# L2: Vision + native audio mode (audio-capable GPT / Omni models — no Whisper needed)
python3 video-watch/scripts/prep_video_watch.py frames \
  --input "/path/to/clip.mp4" \
  --id "demo_l2" \
  --profile tutorial-ui \
  --export-audio \
  --audio-format mp3

# L3: Vision + text-only mode (attach existing .srt or transcribe exported MP3 locally)
python3 video-watch/scripts/prep_video_watch.py frames \
  --input "/path/to/clip.mp4" \
  --id "demo_l3" \
  --profile tutorial-ui \
  --subtitle "/path/to/subtitles.srt"
```

See [SKILL.md](./SKILL.md) for the complete Agent workflow.

## License

Licensed under the **MIT + NO CLAUDE License (`MITNC-1.0`)**
(`SPDX-License-Identifier: LicenseRef-MITNC-1.0`). See [LICENSE](./LICENSE) for
the full terms and exclusions.
