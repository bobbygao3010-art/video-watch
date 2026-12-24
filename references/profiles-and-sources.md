# Profiles, Model Matrix, Source Adapters & Compliance Reference

## 1. Model Compatibility & 3-Tier Mode Routing

| Tier | Model / Host | Recommended Mode | Notes |
| :---: | :--- | :--- | :--- |
| **L1** | **Gemini family** (Antigravity `read_file`; `flash` for workers) | `prep` (native `.mp4`) | Reads frames + audio together; lightweight `flash` workers keep multi-hour series affordable |
| **L1** | **OpenAI `GPT-6.3 Astra`** (Codex / Responses API `video_read`) | `prep` (native `.mp4`) | Native MP4/WebM + audio; because Astra is flagship tier, enforce a 1–3 video pilot and strict per-video isolation |
| **L2** | **Vision + Native Audio models** (older audio-capable GPT / Omni models that reject `.mp4`) | `frames --export-audio` (`2×2` `.jpg` + `.mp3`/`.wav`) | Feed `*_sheet*.jpg` + `*_audio_seg*.mp3` (or `--audio-format wav`) straight to the model; **no local Whisper needed**, preserves real voice tone, SFX, and music perception |
| **L3** | **Vision + Text-only models** (no raw video or audio input) | `frames` (`2×2` `.jpg` + `.srt`/ASR) | Pair `*_sheet*.jpg` + `frames_manifest.json` tile timestamps with `.srt`/`.vtt` subtitles or local ASR (`whisper` / `mlx-whisper` on exported `.mp3`) |

---

## 2. Compaction & Keyframe Profiles

| Profile | Native Scale | FPS | CRF | Max Chunk | Compat Frame Scale | Scene Threshold | When to Choose |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `tutorial-ui` | `1280:-2` | `4` | `26` | `12m / 40MB` | `960:-2` | `0.07` | Software tutorials, IDE/code walkthroughs, parameter panels, spreadsheets |
| `tutorial-action` | `1280:-2` | `8` | `26` | `12m / 40MB` | `960:-2` | `0.07` | Practical NLE editing, speed ramps, transitions, VFX, motion tracking |
| `film-cut` | `-2:480` | `8` | `27` | `15m / 40MB` | `640:-2` | `0.12` | Film/ad/creator shot-by-shot analysis, pacing, framing, B-roll rhythm |
| `talk-podcast` | `-2:360` | `1` | `28` | `20m / 40MB` | `640:-2` | `0.18` | Keynotes, podcasts, long interviews, talking-head lectures |

### Audio Policy
- Native `prep` default: `AAC 48 kbps / mono / 24 kHz`; pass `--audio-stereo` (`96 kbps / stereo / 44.1 kHz`) for stereo mixing or music production reviews.
- Compat `frames --export-audio`:
  - `--audio-format mp3` *(default)*: `64 kbps / mono / 24 kHz` (`128k / stereo / 44.1 kHz` with `--audio-stereo`) — accepted natively by audio-capable GPT/Omni APIs and local Whisper alike;
  - `--audio-format wav`: uncompressed `16 kHz` PCM (for hosts that strictly require WAV);
  - `--audio-format m4a`: compact `48 kbps` AAC;
  - Automatically splits long audio into `--audio-chunk-sec` chunks (default `900s` = 15 min) with `start_sec` / `offset_ts` recorded in `frames_manifest.json`.

### Optional `read_file` Fine-Tuning (Native Mode)
When inspecting a critical short segment at higher fidelity inside `read_file`:
- Set `VideoOptions.StartTime` / `EndTime` (milliseconds) to zoom into a 15–60s window;
- Raise `MediaResolution` to `"medium"` or `"high"` for dense UI tables;
- Keep `ContentLayers: ["frames", "audio"]` so visual and spoken cues stay aligned.

---

## 3. Source Acquisition Matrix

The downstream pipeline (`prep_video_watch.py` → inspection → `cleanup` → `audit`) is 100% platform-agnostic. Only Step 1 varies by source:

| Video Source | How to Acquire | Cleanup Rule |
| :--- | :--- | :--- |
| **Local video files** (camera footage, screen recordings, exported cuts) | Pass original path directly to `--input` (strictly read-only). | Run `cleanup` only on the temp `<work_dir>`; **never** touch original files. |
| **Public web videos** (YouTube, public talks, public creator posts) | Download unencrypted stream into `<temp_root>/<id>/` using standard CLI (e.g., `yt-dlp`) or browser session, then run `prep`/`frames` with `--destroy-source`. | Delete temp `<work_dir>` immediately after notes are written. |
| **Authorized unencrypted web courses / meeting recordings** | Fetch single-episode stream inside the user's already-logged-in browser session (e.g., browser `fetch(..., { saveAs })` without ever reading/exporting cookies) into `<temp_root>/<id>/`; pass `--destroy-source`. | Buffer at most 1–7 episodes at once; delete each `<work_dir>` immediately after writing its notes; run final `audit`. |
| **DRM-protected streaming / paywalled / CAPTCHA-gated content** | **Out of scope — DO NOT attempt.** Never bypass Widevine/FairPlay DRM, paywalls, or anti-bot challenges. | Report the restriction clearly and stop. |

---

## 4. Temporary Storage & Guardrails

`prep_video_watch.py` resolves its temporary root in this order:
1. `VIDEO_WATCH_TMP_ROOT` environment variable (if set);
2. OS temp directory (`<tempdir>/video_watch_tmp`).

Both `cleanup` and `--destroy-source` **refuse (exit code `3`)** to delete any file or directory outside the resolved temporary root.
