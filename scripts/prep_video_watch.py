#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""
Portable multimodal video-watching preparer, scene-cut extractor, contact-sheet
& native-audio fallback builder (`frames`), safe temp cleaner, and zero-residue
auditor (`video-watch` Skill v1.2.0).

Zero external Python dependencies (Python 3.9+ stdlib + ffmpeg/ffprobe).
Works across macOS, Linux, and Windows.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MEDIA_EXTS = {
    ".mp4", ".m4s", ".m4a", ".mp3", ".wav", ".flv", ".mkv", ".webm", ".mov",
    ".avi", ".ts", ".jpg", ".jpeg", ".png", ".webp",
}
SECRET_RE = re.compile(
    r"(?:^|\s)(?:Cookie|Set-Cookie)\s*:\s*[^\s]{12,}"
    r"|Authorization\s*:\s*Bearer\s+[A-Za-z0-9._-]{20,}"
    r"|\b(?:api_key|access_token|refresh_token|session_id|auth_token)\s*[:=]\s*['\"]?[A-Za-z0-9._%-]{12,}"
    r"|-----BEGIN\s+(?:RSA\s+|EC\s+|OPENSSH\s+)?PRIVATE\s+KEY-----",
    re.I,
)
AUDIT_SKIP_NAMES = {
    "prep_video_watch.py",
    "SKILL.md",
    "README.md",
    "LICENSE",
    "profiles-and-sources.md",
    "templates-and-qa.md",
}

PROFILES: dict[str, dict[str, Any]] = {
    "tutorial-ui": {
        "desc": "Software screen recordings / UI tutorials (sharp menus & small numbers)",
        "scale": "1280:-2",
        "fps": 4,
        "crf": 26,
        "max_chunk_sec": 720,
        "max_mb": 40.0,
        "scene_threshold": 0.07,
        "frame_scale": "960:-2",
    },
    "tutorial-action": {
        "desc": "Practical editing, speed ramping, transitions, keyframes, VFX & tracking demos",
        "scale": "1280:-2",
        "fps": 8,
        "crf": 26,
        "max_chunk_sec": 720,
        "max_mb": 40.0,
        "scene_threshold": 0.07,
        "frame_scale": "960:-2",
    },
    "film-cut": {
        "desc": "Film / commercial / creator shot-by-shot breakdown & pacing analysis",
        "scale": "-2:480",
        "fps": 8,
        "crf": 27,
        "max_chunk_sec": 900,
        "max_mb": 40.0,
        "scene_threshold": 0.12,
        "frame_scale": "640:-2",
    },
    "talk-podcast": {
        "desc": "Talks, interviews, keynotes, podcasts (long-form speech + slides)",
        "scale": "-2:360",
        "fps": 1,
        "crf": 28,
        "max_chunk_sec": 1200,
        "max_mb": 40.0,
        "scene_threshold": 0.18,
        "frame_scale": "640:-2",
    },
}


def resolve_temp_roots() -> tuple[Path, list[Path]]:
    """Return (default_work_root, allowed_delete_roots)."""
    env_root = os.environ.get("VIDEO_WATCH_TMP_ROOT", "").strip()
    if env_root:
        p = Path(env_root).expanduser().resolve()
        return p, [p]
    sys_tmp_root = (Path(tempfile.gettempdir()) / "video_watch_tmp").resolve()
    return sys_tmp_root, [sys_tmp_root]


def is_safe_temp_target(path: Path) -> bool:
    """Permit deletion ONLY strictly inside an allowed temporary scratch root."""
    _, allowed_roots = resolve_temp_roots()
    try:
        resolved = path.resolve()
        for root in allowed_roots:
            if resolved != root and root in resolved.parents:
                return True
        return False
    except Exception:
        return False


def create_work_dir(args: argparse.Namespace, root: Path, source: Path) -> tuple[str, Path]:
    """Reserve a fresh directory even when multiple inputs sanitize to the same ID."""
    item_id = re.sub(r"[^A-Za-z0-9._-]+", "_", args.id or source.stem).strip("_") or "video"
    if item_id in {".", ".."}:
        item_id = "video"
    try:
        if args.work_dir is None:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            work_dir = Path(tempfile.mkdtemp(prefix=f"{item_id}-", dir=str(root)))
        else:
            requested = Path(args.work_dir).expanduser()
            if not args.work_dir.strip() or requested.is_symlink() or not is_safe_temp_target(requested):
                raise ValueError(f"choose a new subdirectory strictly inside {root}")
            work_dir = requested.resolve()
            work_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"REFUSED: cannot create a fresh work directory: {exc}", file=sys.stderr)
        raise SystemExit(3) from exc
    return item_id, work_dir


def fmt_ts(sec: float) -> str:
    total = max(0, int(round(sec)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def ensure_binaries() -> None:
    for b in ("ffmpeg", "ffprobe"):
        if shutil.which(b) is None:
            raise SystemExit(f"Error: required binary '{b}' not found on PATH.")


def ffprobe_meta(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of", "json", str(path),
        ],
        text=True,
    )
    j = json.loads(out)
    fmt = j.get("format") or {}
    vs = next((s for s in j.get("streams") or [] if s.get("codec_type") == "video"), {})
    aus = next((s for s in j.get("streams") or [] if s.get("codec_type") == "audio"), {})
    size_bytes = int(fmt.get("size") or path.stat().st_size)
    return {
        "duration_sec": round(float(fmt.get("duration") or 0.0), 2),
        "bytes": size_bytes,
        "mb": round(size_bytes / (1024 * 1024), 2),
        "width": int(vs.get("width") or 0),
        "height": int(vs.get("height") or 0),
        "vcodec": str(vs.get("codec_name") or ""),
        "acodec": str(aus.get("codec_name") or ""),
        "has_audio": bool(aus),
    }


def extract_scene_cuts(
    mp4_path: Path,
    threshold: float,
    min_gap_sec: float = 4.0,
    start_sec: float = 0.0,
    dur_sec: float | None = None,
) -> list[dict[str, Any]]:
    cmd = ["ffmpeg", "-v", "info"]
    if start_sec > 0:
        cmd += ["-ss", f"{start_sec:.2f}"]
    if dur_sec is not None and dur_sec > 0:
        cmd += ["-t", f"{dur_sec:.2f}"]
    cmd += [
        "-i", str(mp4_path),
        "-vf", f"select='gt(scene,{threshold})',showinfo",
        "-f", "null", "-",
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    pts = re.findall(r"pts_time:([0-9.]+)", p.stderr)
    cuts: list[dict[str, Any]] = []
    last_t = -999.0
    for raw in pts:
        t = round(float(raw), 2)
        if t - last_t >= min_gap_sec:
            cuts.append({"sec": t, "ts": fmt_ts(t)})
            last_t = t
    return cuts


def transcode_segment(
    src_video: Path,
    src_audio: Path | None,
    dst: Path,
    start_sec: float,
    dur_sec: float,
    scale: str,
    fps: int,
    crf: int,
    audio_stereo: bool,
    has_audio: bool,
) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if start_sec > 0:
        cmd += ["-ss", f"{start_sec:.2f}"]
    cmd += ["-t", f"{dur_sec:.2f}", "-i", str(src_video)]
    if src_audio is not None:
        if start_sec > 0:
            cmd += ["-ss", f"{start_sec:.2f}"]
        cmd += ["-t", f"{dur_sec:.2f}", "-i", str(src_audio)]
    cmd += [
        "-vf", f"scale={scale}:flags=lanczos,fps={fps}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
    ]
    if src_audio is not None or has_audio:
        if audio_stereo:
            cmd += ["-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "96k"]
        else:
            cmd += ["-c:a", "aac", "-ac", "1", "-ar", "24000", "-b:a", "48k"]
    else:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", "-shortest", str(dst)]
    subprocess.run(cmd, check=True)


def validate_sources(args: argparse.Namespace) -> tuple[Path, Path | None, Path, list[Path]]:
    if bool(args.input) == bool(args.video):
        raise SystemExit("Error: specify either --input <file> OR --video <v> [--audio <a>]")

    src_video = Path(args.input or args.video).expanduser().resolve()
    src_audio = Path(args.audio).expanduser().resolve() if args.audio else None
    if not src_video.exists():
        raise SystemExit(f"Error: source video not found: {src_video}")
    if src_audio is not None and not src_audio.exists():
        raise SystemExit(f"Error: source audio not found: {src_audio}")

    default_root, allowed_roots = resolve_temp_roots()
    if args.destroy_source:
        for p in [src_video] + ([src_audio] if src_audio else []):
            if not is_safe_temp_target(p):
                print(
                    f"REFUSED: --destroy-source only permits temporary files strictly inside {[str(r) for r in allowed_roots]}. "
                    f"Refusing to touch: {p}",
                    file=sys.stderr,
                )
                raise SystemExit(3)
    return src_video, src_audio, default_root, allowed_roots


def cmd_prep(args: argparse.Namespace) -> int:
    ensure_binaries()
    src_video, src_audio, default_root, _ = validate_sources(args)

    prof = PROFILES[args.profile]
    scale = args.scale or prof["scale"]
    fps = args.fps if args.fps is not None else prof["fps"]
    crf = args.crf if args.crf is not None else prof["crf"]
    max_chunk_sec = args.max_chunk_sec if args.max_chunk_sec is not None else prof["max_chunk_sec"]
    max_mb = args.max_mb if args.max_mb is not None else prof["max_mb"]
    scene_threshold = args.scene_threshold if args.scene_threshold is not None else prof["scene_threshold"]

    vmeta = ffprobe_meta(src_video)
    dur = vmeta["duration_sec"]
    if dur <= 0:
        print(f"Error: invalid duration ({dur}s) for {src_video}", file=sys.stderr)
        return 2

    clip_start = max(0.0, float(args.clip_start or 0.0))
    clip_end = min(dur, clip_start + float(args.clip_duration)) if args.clip_duration else dur
    span = max(0.1, clip_end - clip_start)

    item_id, work_dir = create_work_dir(args, default_root, src_video)
    n_chunks = max(1, math.ceil(span / max_chunk_sec))
    chunk_dur = span / n_chunks

    queue: list[tuple[float, float]] = [
        (round(clip_start + i * chunk_dur, 2), round(min(chunk_dur, clip_end - (clip_start + i * chunk_dur)), 2))
        for i in range(n_chunks)
    ]

    final_chunks: list[dict[str, Any]] = []
    all_cuts: list[dict[str, Any]] = []
    idx = 0
    while queue:
        st, cd = queue.pop(0)
        idx += 1
        tmp_out = work_dir / f"{item_id}_seg{idx:02d}.mp4"
        transcode_segment(
            src_video=src_video,
            src_audio=src_audio,
            dst=tmp_out,
            start_sec=st,
            dur_sec=cd,
            scale=scale,
            fps=fps,
            crf=crf,
            audio_stereo=args.audio_stereo,
            has_audio=vmeta["has_audio"],
        )
        meta = ffprobe_meta(tmp_out)
        if meta["mb"] > max_mb and cd > 60.0:
            tmp_out.unlink(missing_ok=True)
            idx -= 1
            half = round(cd / 2.0, 2)
            queue.insert(0, (round(st + half, 2), round(cd - half, 2)))
            queue.insert(0, (st, half))
            continue

        if not args.no_scene_cuts:
            local_cuts = extract_scene_cuts(tmp_out, threshold=scene_threshold, min_gap_sec=4.0)
            for c in local_cuts:
                abs_sec = round(st + c["sec"], 2)
                all_cuts.append({"sec": abs_sec, "ts": fmt_ts(abs_sec), "part": idx})

        final_chunks.append({
            "part": idx,
            "start_sec": st,
            "end_sec": round(st + meta["duration_sec"], 2),
            "offset_ts": fmt_ts(st),
            "path": str(tmp_out),
            **meta,
        })

    total_parts = len(final_chunks)
    for c in final_chunks:
        c["total_parts"] = total_parts

    source_destroyed = False
    if args.destroy_source:
        src_video.unlink(missing_ok=True)
        if src_audio is not None:
            src_audio.unlink(missing_ok=True)
        source_destroyed = (not src_video.exists()) and (src_audio is None or not src_audio.exists())

    scene_path: str | None = None
    if not args.no_scene_cuts:
        sf = work_dir / "scene_cuts.json"
        sf.write_text(
            json.dumps(
                {
                    "id": item_id,
                    "profile": args.profile,
                    "duration_sec": round(span, 2),
                    "fps": fps,
                    "cuts": all_cuts,
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        scene_path = str(sf)

    manifest = {
        "id": item_id,
        "mode": "native_video",
        "profile": args.profile,
        "work_dir": str(work_dir),
        "source_width": vmeta["width"],
        "source_height": vmeta["height"],
        "source_duration_sec": dur,
        "watched_span_sec": round(span, 2),
        "target_scale": scale,
        "target_fps": fps,
        "audio_stereo": args.audio_stereo,
        "source_destroyed": source_destroyed,
        "chunks_count": total_parts,
        "chunks": final_chunks,
        "scene_cuts_count": len(all_cuts),
        "scene_cuts_path": scene_path,
    }
    (work_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def select_frame_timestamps(
    scene_secs: list[float],
    clip_start: float,
    clip_end: float,
    min_gap_sec: float,
    fallback_interval: float,
    max_frames: int,
) -> list[float]:
    """Merge opening/closing anchors, scene cuts, and periodic gap fillers, capped at max_frames."""
    span = max(0.2, clip_end - clip_start)
    pts: list[float] = [round(clip_start + min(0.5, span * 0.1), 2)]
    for s in sorted(scene_secs):
        abs_s = round(clip_start + s, 2)
        if clip_start <= abs_s <= clip_end - 0.1:
            if abs_s - pts[-1] >= min_gap_sec:
                pts.append(abs_s)

    # Fill long static gaps so no stretch > fallback_interval goes uninspected
    filled: list[float] = []
    anchors = pts + [round(max(clip_start, clip_end - min(0.5, span * 0.1)), 2)]
    for i, t in enumerate(anchors):
        if not filled or t - filled[-1] >= min_gap_sec * 0.5:
            filled.append(t)
        if i + 1 < len(anchors):
            nxt = anchors[i + 1]
            cur = t + fallback_interval
            while cur < nxt - min_gap_sec:
                filled.append(round(cur, 2))
                cur += fallback_interval

    filled = sorted(set(filled))
    if len(filled) > max_frames:
        # Uniformly subsample while keeping first and last frame
        idxs = [round(i * (len(filled) - 1) / (max_frames - 1)) for i in range(max_frames)]
        filled = [filled[i] for i in sorted(set(idxs))]
    return filled


def cmd_frames(args: argparse.Namespace) -> int:
    """
    Compatibility fallback for vision+text models that do not accept raw MP4 video/audio.
    Extracts scene-driven keyframes, tiles them into high-res contact sheets (.jpg),
    records exact per-tile timestamps in frames_manifest.json, and optionally exports
    compact audio (.m4a) for external/local ASR (e.g. whisper).
    """
    ensure_binaries()
    src_video, src_audio, default_root, _ = validate_sources(args)

    prof = PROFILES[args.profile]
    frame_scale = args.scale or prof["frame_scale"]
    scene_threshold = args.scene_threshold if args.scene_threshold is not None else prof["scene_threshold"]

    vmeta = ffprobe_meta(src_video)
    dur = vmeta["duration_sec"]
    if dur <= 0:
        print(f"Error: invalid duration ({dur}s) for {src_video}", file=sys.stderr)
        return 2

    clip_start = max(0.0, float(args.clip_start or 0.0))
    clip_end = min(dur, clip_start + float(args.clip_duration)) if args.clip_duration else dur
    span = max(0.1, clip_end - clip_start)

    cuts = extract_scene_cuts(
        src_video,
        threshold=scene_threshold,
        min_gap_sec=args.min_gap_sec,
        start_sec=clip_start,
        dur_sec=span,
    )
    timestamps = select_frame_timestamps(
        scene_secs=[c["sec"] for c in cuts],
        clip_start=clip_start,
        clip_end=clip_end,
        min_gap_sec=args.min_gap_sec,
        fallback_interval=args.fallback_interval,
        max_frames=args.max_frames,
    )

    item_id, work_dir = create_work_dir(args, default_root, src_video)
    with tempfile.TemporaryDirectory(prefix="_raw_frames-", dir=str(work_dir)) as scratch:
        raw_frames_dir = Path(scratch)
        # Extract clean scaled keyframes at chosen timestamps
        extracted: list[tuple[float, Path]] = []
        for i, ts in enumerate(timestamps, 1):
            fp = raw_frames_dir / f"f_{i:04d}.jpg"
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", f"{ts:.2f}", "-i", str(src_video),
                "-frames:v", "1",
                "-vf", f"scale={frame_scale}:flags=lanczos",
                "-q:v", "3",
                str(fp),
            ]
            subprocess.run(cmd, check=True)
            if fp.exists() and fp.stat().st_size > 0:
                extracted.append((ts, fp))

        cols = max(1, int(args.cols))
        rows = max(1, int(args.rows))
        per_sheet = cols * rows
        sheets: list[dict[str, Any]] = []

        for s_idx in range(0, len(extracted), per_sheet):
            group = extracted[s_idx : s_idx + per_sheet]
            sheet_num = (s_idx // per_sheet) + 1
            sheet_path = work_dir / f"{item_id}_sheet{sheet_num:02d}.jpg"
            # Rename/copy contiguous sequence for ffmpeg tile filter
            batch_dir = raw_frames_dir / f"b_{sheet_num:02d}"
            batch_dir.mkdir(exist_ok=True)
            tiles_meta: list[dict[str, Any]] = []
            for k, (ts, fp) in enumerate(group, 1):
                shutil.copy2(fp, batch_dir / f"t_{k:02d}.jpg")
                r_pos, c_pos = divmod(k - 1, cols)
                tiles_meta.append({
                    "index": k,
                    "row": r_pos + 1,
                    "col": c_pos + 1,
                    "sec": ts,
                    "ts": fmt_ts(ts),
                })

            actual_rows = math.ceil(len(group) / cols)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-i", str(batch_dir / "t_%02d.jpg"),
                    "-vf", f"tile={cols}x{actual_rows}:padding=6:margin=6:color=black",
                    "-q:v", "3",
                    str(sheet_path),
                ],
                check=True,
            )
            sheets.append({
                "sheet": sheet_num,
                "path": str(sheet_path),
                "bytes": sheet_path.stat().st_size,
                "grid": f"{cols}x{actual_rows}",
                "time_range": f"{tiles_meta[0]['ts']} - {tiles_meta[-1]['ts']}",
                "tiles": tiles_meta,
            })

    audio_chunks: list[dict[str, Any]] = []
    audio_src = src_audio or (src_video if vmeta["has_audio"] else None)
    if args.export_audio and audio_src is not None:
        a_fmt = args.audio_format
        a_chunk_sec = max(60, int(args.audio_chunk_sec))
        n_aud = max(1, math.ceil(span / a_chunk_sec))
        per_aud = span / n_aud
        for i in range(n_aud):
            a_st = round(clip_start + i * per_aud, 2)
            a_dur = round(min(per_aud, clip_end - a_st), 2)
            ext = a_fmt
            ap = work_dir / f"{item_id}_audio_seg{i+1:02d}.{ext}"
            cmd = ["ffmpeg", "-y", "-loglevel", "error"]
            if a_st > 0:
                cmd += ["-ss", f"{a_st:.2f}"]
            cmd += ["-t", f"{a_dur:.2f}", "-i", str(audio_src), "-vn"]
            ch = "2" if args.audio_stereo else "1"
            if a_fmt == "mp3":
                sr = "44100" if args.audio_stereo else "24000"
                br = "128k" if args.audio_stereo else "64k"
                cmd += ["-c:a", "libmp3lame", "-ac", ch, "-ar", sr, "-b:a", br]
            elif a_fmt == "wav":
                sr = "24000" if args.audio_stereo else "16000"
                cmd += ["-c:a", "pcm_s16le", "-ac", ch, "-ar", sr]
            else:  # m4a
                sr = "44100" if args.audio_stereo else "24000"
                br = "96k" if args.audio_stereo else "48k"
                cmd += ["-c:a", "aac", "-ac", ch, "-ar", sr, "-b:a", br]
            cmd.append(str(ap))
            subprocess.run(cmd, check=True)
            ameta = ffprobe_meta(ap)
            audio_chunks.append({
                "part": i + 1,
                "total_parts": n_aud,
                "start_sec": a_st,
                "end_sec": round(a_st + ameta["duration_sec"], 2),
                "offset_ts": fmt_ts(a_st),
                "format": a_fmt,
                "path": str(ap),
                "duration_sec": ameta["duration_sec"],
                "bytes": ameta["bytes"],
                "mb": ameta["mb"],
            })

    source_destroyed = False
    if args.destroy_source:
        src_video.unlink(missing_ok=True)
        if src_audio is not None:
            src_audio.unlink(missing_ok=True)
        source_destroyed = (not src_video.exists()) and (src_audio is None or not src_audio.exists())

    subtitle_path = str(Path(args.subtitle).expanduser().resolve()) if args.subtitle else None

    manifest = {
        "id": item_id,
        "mode": "compat_frames_native_audio" if audio_chunks else "compat_contact_sheets",
        "profile": args.profile,
        "work_dir": str(work_dir),
        "source_width": vmeta["width"],
        "source_height": vmeta["height"],
        "source_duration_sec": dur,
        "watched_span_sec": round(span, 2),
        "frame_scale": frame_scale,
        "frames_extracted": len(extracted),
        "sheets_count": len(sheets),
        "sheets": sheets,
        "audio_format": args.audio_format if audio_chunks else None,
        "audio_stereo": args.audio_stereo if audio_chunks else False,
        "audio_chunks_count": len(audio_chunks),
        "audio_chunks": audio_chunks,
        "subtitle_path": subtitle_path,
        "source_destroyed": source_destroyed,
    }
    (work_dir / "frames_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    _, allowed_roots = resolve_temp_roots()
    target = Path(args.work_dir).expanduser()
    if not args.work_dir.strip() or target.is_symlink() or not is_safe_temp_target(target):
        print(
            f"REFUSED: cleanup only deletes subdirectories strictly inside {[str(r) for r in allowed_roots]}. "
            f"Refused: {target}",
            file=sys.stderr,
        )
        return 3
    target = target.resolve()
    existed = target.exists()
    if existed:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
    print(json.dumps({"target": str(target), "existed": existed, "destroyed": not target.exists()}, ensure_ascii=False))
    return 0 if not target.exists() else 1


def cmd_audit(args: argparse.Namespace) -> int:
    roots = [Path(p).expanduser().resolve() for p in args.paths]
    media_found: list[str] = []
    secret_found: list[str] = []

    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.lower() in MEDIA_EXTS:
                media_found.append(str(p))
            elif p.suffix.lower() in {".md", ".json", ".txt", ".py", ".mjs", ".yaml", ".yml"}:
                if p.name in AUDIT_SKIP_NAMES:
                    continue
                txt = p.read_text(encoding="utf-8", errors="ignore")
                if SECRET_RE.search(txt):
                    secret_found.append(str(p))

    ok = (len(media_found) == 0) and (len(secret_found) == 0)
    print(
        json.dumps(
            {
                "ok": ok,
                "audited_paths": [str(r) for r in roots],
                "media_residue_count": len(media_found),
                "media_residue": media_found[:20],
                "secret_leaks_count": len(secret_found),
                "secret_leaks": secret_found[:20],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if ok else 1


def add_common_input_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--input", help="Single source video file (.mp4/.mov/.mkv/.webm/...)")
    p.add_argument("--video", help="Split video stream file (e.g. raw_v.m4s)")
    p.add_argument("--audio", help="Optional split audio stream file (e.g. raw_a.m4s)")
    p.add_argument("--id", help="Short safe identifier for output files and default work_dir")
    p.add_argument("--work-dir", help="New, unused directory inside the temp root (default: <temp_root>/<id>-<random>)")
    p.add_argument("--profile", choices=list(PROFILES.keys()), default="tutorial-ui")
    p.add_argument("--scale", help="Override ffmpeg scale filter (e.g. 1280:-2 or 960:-2)")
    p.add_argument("--clip-start", type=float, default=0.0, help="Optional start offset in seconds")
    p.add_argument("--clip-duration", type=float, help="Optional max clip duration in seconds")
    p.add_argument("--scene-threshold", type=float, help="Override ffmpeg scene cut detection threshold")
    p.add_argument(
        "--destroy-source",
        action="store_true",
        help="Immediately delete source stream(s) after processing (ONLY permitted inside temp root)",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Portable multimodal video-watching prep, frames fallback, cleanup & audit CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prep", help="Transcode video into compact MP4 chunks for native video+audio models")
    add_common_input_args(p_prep)
    p_prep.add_argument("--fps", type=int, help="Override target FPS")
    p_prep.add_argument("--crf", type=int, help="Override x264 CRF")
    p_prep.add_argument("--max-chunk-sec", type=int, help="Override max seconds per chunk")
    p_prep.add_argument("--max-mb", type=float, help="Override max MB per chunk (auto re-splits if exceeded)")
    p_prep.add_argument("--no-scene-cuts", action="store_true", help="Skip scene_cuts.json extraction")
    p_prep.add_argument("--audio-stereo", action="store_true", help="Keep stereo 96kbps audio (for mixing/music review)")
    p_prep.set_defaults(func=cmd_prep)

    p_frames = sub.add_parser(
        "frames",
        help="Compatibility mode: extract scene-driven contact sheets (.jpg) + optional audio for vision+text models",
    )
    add_common_input_args(p_frames)
    p_frames.add_argument("--cols", type=int, default=2, help="Contact sheet columns (default: 2)")
    p_frames.add_argument("--rows", type=int, default=2, help="Contact sheet rows (default: 2)")
    p_frames.add_argument("--min-gap-sec", type=float, default=3.0, help="Minimum gap between sampled frames")
    p_frames.add_argument("--fallback-interval", type=float, default=20.0, help="Max static gap before forcing a frame")
    p_frames.add_argument("--max-frames", type=int, default=48, help="Max total keyframes per video (default: 48)")
    p_frames.add_argument("--export-audio", action="store_true", help="Export chunked audio (.mp3/.wav/.m4a) for audio-capable models or local ASR")
    p_frames.add_argument("--audio-format", choices=["mp3", "wav", "m4a"], default="mp3", help="Exported audio format (default: mp3)")
    p_frames.add_argument("--audio-chunk-sec", type=int, default=900, help="Max seconds per exported audio chunk (default: 900 = 15 min)")
    p_frames.add_argument("--audio-stereo", action="store_true", help="Keep stereo audio when exporting (for mixing/music review)")
    p_frames.add_argument("--subtitle", help="Optional path to existing .srt/.vtt/.json transcript to register in manifest")
    p_frames.set_defaults(func=cmd_frames)

    p_clean = sub.add_parser("cleanup", help="Safely destroy a temp directory strictly inside temp root")
    p_clean.add_argument("work_dir", help="Temporary directory path inside temp root")
    p_clean.set_defaults(func=cmd_cleanup)

    p_audit = sub.add_parser("audit", help="Verify zero media residue and zero credential leaks")
    p_audit.add_argument("paths", nargs="+", help="One or more archive or scratch directories to audit")
    p_audit.set_defaults(func=cmd_audit)

    p_prof = sub.add_parser("profiles", help="List built-in profiles and resolved temp root")
    p_prof.set_defaults(
        func=lambda _: (
            print(json.dumps({"default_temp_root": str(resolve_temp_roots()[0]), "profiles": PROFILES}, ensure_ascii=False, indent=2)),
            0,
        )[1]
    )

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
