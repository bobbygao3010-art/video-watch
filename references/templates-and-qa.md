# Output Templates, Provenance Schema & Batch QA Reference

## 1. Template A — Tutorial / Screen-Recording Storyboard (5-Section)

Use for software courses, coding demos, and technical walkthroughs:

1. `# 一、基础信息与实看溯源` — sequence/id, title, duration, watch mode (`native_multimodal_direct_watch`), resolution/FPS/chunks, transcript source (`native_multimodal`), and temp media destruction status.
2. `# 二、本集速查卡` — one-line takeaway, exact panels/menus touched, shortcuts table (default vs custom), exact parameters/recipes, and high-frequency pitfalls.
3. `# 三、逐镜完整操作分镜表` — contiguous shot table `S01, S02, ...` covering `00:00` through the end with columns:
   `| 镜号 | 时间段 | 页面 / 面板 | 画面实操动作（精准复刻） | 关键参数 / 视觉与听觉结果 | 底层逻辑与避坑 |`
   - Add pure-text **ASCII diagrams** for timeline tracks, node graphs, or easing curves instead of saving copyrighted screenshots.
   - For practical editing lessons, add `### 3.2 实战拉片剪接决策拆解` (A-roll breath/pacing, B-roll shot sizes & motion match, J/L-cut timing, BGM/SFX dB targets).
4. `# 四、自动化与个人复刻映射` — what maps to scripts/APIs/templates vs manual review checkpoints + 3–6 step hands-on practice checklist.
5. `# 五、校对版完整时间戳口述记录` — complete timestamped spoken record grouped into 20–60s paragraphs with domain terminology corrected (no truncation or placeholders).

## 2. Template B — Film / Creator / Footage Breakdown

Use for commercials, creator analysis, or raw footage review:

1. **Metadata & Provenance** — source, duration, resolution/FPS, watch mode, temp cleanup confirmation.
2. **Timestamped Spoken Record / Dialogue** — full `[MM:SS]` paragraphs (or explicit `no_speech` note).
3. **Shot-by-Shot Storyboard & Pacing Table** — shot ID, `[MM:SS–MM:SS]`, shot size/camera motion, visual content, transition, audio/BGM/SFX notes, and editorial intent.
4. **Actionable Cutlist / Takeaways** — reusable rules, select clips (`in`/`out`), or JSON cutlist mapping.

## 3. Multi-Chunk & Contact-Sheet Timestamp Rules

- **L1 native `prep` multi-chunk mode (`chunks_count > 1`)**: Chunk `k` starts at `start_sec` (`offset_ts`). Convert every local observation `t_local` inside Chunk `k` to absolute time `t_abs = start_sec + t_local` before writing into the storyboard or spoken record.
- **L2 vision+native-audio mode (`frames --export-audio`)**: Read `frames_manifest.json` before inspecting `*_sheet*.jpg` and `*_audio_seg*.mp3` (or `.wav`). Align sheet tile timestamps (`row`/`col`/`ts`) with audio chunk offsets (`start_sec`/`offset_ts`), and record `"watch_mode": "compat_frames_native_audio"` and `"transcript_source": "native_audio_input"` in `watch_log.json`.
- **L3 vision+text mode (`frames` + subtitle/ASR)**: Align `frames_manifest.json` tile timestamps with `.srt`/`.vtt` or local ASR output, record `"watch_mode": "compat_contact_sheets"` and `"transcript_source": "subtitle_file"` (or `"whisper_asr"`), and do not fabricate unverified acoustic details (e.g. mixing dB or BGM genre).

## 4. Series Batch Execution Playbook (`>= 10` Videos)

1. **Pilot Gate (1–3 representative videos)**: validate UI text legibility, shot density, timestamp conversion, and cleanup behavior before scaling.
2. **Rolling Waves (5–7 concurrent videos per wave)**:
   - Coordinator prepares compact `.mp4` chunks for the current wave only (keeping peak temp disk tiny);
   - Launch **1 independent lightweight subagent (`flash`) per video** in parallel;
   - Each subagent writes its Markdown doc → runs `prep_video_watch.py cleanup <work_dir>` → writes `watch_log.json` (`"temp_media_destroyed": true`) → exits cleanly;
   - Coordinator runs `prep_video_watch.py audit <archive_dir> <temp_root>` at the end of every wave.
3. **Final Master Synthesis & QA**:
   - High-tier primary model synthesizes `README.md` (index table) and `MASTER_GUIDE.md` (cross-video knowledge graph, unified shortcuts/recipes, decision patterns);
   - Final audit verifies: 100% 1-to-1 coverage, zero placeholders (`TODO`/`TBD`/`此处省略`), zero broken relative links, zero media residue, zero credential leaks.
