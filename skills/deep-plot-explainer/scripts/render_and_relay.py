#!/usr/bin/env python3
"""QA frame sampling, preflight-gated Remotion rendering, Triple QA, and cross-session handoff."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import warnings
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from manifest_and_assets import atomic_write_text, load_manifest
from tsx_and_data_linter import lint_tsx

PRESET_SCALES: Dict[str, str] = {
    "1080p": "1",
    "2k": "1.3333333333333333",
    "4k": "2",
}


def _env_timeout(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val > 0 else default
    except ValueError:
        return default


TSC_TIMEOUT_S = _env_timeout("TSC_TIMEOUT_S", 120)
FFPROBE_TIMEOUT_S = _env_timeout("FFPROBE_TIMEOUT_S", 60)
FFMPEG_TIMEOUT_S = _env_timeout("FFMPEG_TIMEOUT_S", 120)
REMOTION_STILL_TIMEOUT_S = _env_timeout("REMOTION_STILL_TIMEOUT_S", 180)
REMOTION_RENDER_TIMEOUT_S = _env_timeout("REMOTION_RENDER_TIMEOUT_S", 1800)

_VOL_MEAN_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_VOL_MAX_RE = re.compile(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_COMP_ID_RE = re.compile(r"<Composition\b[^>]*\bid\s*=\s*['\"]([^'\"]+)['\"]", re.DOTALL)
_STILL_ID_RE = re.compile(r"<Still\b[^>]*\bid\s*=\s*['\"]([^'\"]+)['\"]", re.DOTALL)
_INT_TOKEN_RE = re.compile(r"^[+-]?\d+$")


def _extract_ts_const_json(ts_text: str, name: str) -> Any:
    m = re.search(
        rf"export\s+const\s+{re.escape(name)}\b(?:\s*:[^=]+)?\s*=\s*",
        ts_text,
    )
    if not m:
        return None
    start = m.end()
    if start >= len(ts_text) or ts_text[start] != "[":
        return None
    obj, _ = json.JSONDecoder().raw_decode(ts_text, start)
    return obj


def _load_timeline_summary(project_dir: Path) -> Dict[str, Any]:
    timeline_ts = project_dir / "src" / "data" / "timeline.generated.ts"
    beats_json = project_dir / "content" / "narration_beats.json"
    timeline_warnings: List[str] = []

    if timeline_ts.exists():
        text = timeline_ts.read_text(encoding="utf-8")
        m_fps = re.search(r"export\s+const\s+TIMELINE_FPS\s*=\s*(\d+)", text)
        m_frames = re.search(r"export\s+const\s+TOTAL_DURATION_FRAMES\s*=\s*(\d+)", text)
        m_ms = re.search(r"export\s+const\s+TOTAL_DURATION_MS\s*=\s*(\d+)", text)
        acts = _extract_ts_const_json(text, "TIMELINE_ACTS") or []
        beats = _extract_ts_const_json(text, "TIMELINE_BEATS") or []
        fps = int(m_fps.group(1)) if m_fps else 30
        total_frames = int(m_frames.group(1)) if m_frames else (
            acts[-1]["endFrame"] if acts else 0
        )
        if m_ms:
            total_ms = int(m_ms.group(1))
        elif acts and "endMs" in acts[-1]:
            total_ms = int(acts[-1]["endMs"])
        elif beats and "endMs" in beats[-1]:
            total_ms = int(beats[-1]["endMs"])
        else:
            total_ms = int(round(total_frames * 1000.0 / max(1, fps)))

        if beats_json.exists():
            try:
                beats_data = json.loads(beats_json.read_text(encoding="utf-8"))
                ts_beat_ids = [str(b.get("id", "")) for b in beats]
                json_beat_ids = [str(b.get("id", "")) for b in (beats_data.get("beats") or [])]
                if ts_beat_ids != json_beat_ids:
                    warn_msg = (
                        f"timeline.generated.ts beat IDs ({len(ts_beat_ids)} beats: {ts_beat_ids[:5]}) "
                        f"do not match content/narration_beats.json ({len(json_beat_ids)} beats: {json_beat_ids[:5]}); "
                        "run `plot-explainer build-audio` to regenerate timeline.generated.ts."
                    )
                    warnings.warn(warn_msg, UserWarning, stacklevel=2)
                    print(f"[warning] {warn_msg}", file=sys.stderr)
                    timeline_warnings.append(warn_msg)
            except (OSError, json.JSONDecodeError):
                pass

        return {
            "source": str(timeline_ts),
            "fps": fps,
            "total_frames": total_frames,
            "total_ms": total_ms,
            "acts": acts,
            "beats": beats,
            "warnings": timeline_warnings,
        }

    if beats_json.exists():
        data = json.loads(beats_json.read_text(encoding="utf-8"))
        fps = int(data.get("fps", 30))
        rate = float(data.get("voiceRate", 1.2))
        cps = 4.4 * rate
        cursor_f = 0
        beat_entries: List[Dict[str, Any]] = []
        act_map: Dict[str, Dict[str, Any]] = {}
        for b in data.get("beats") or []:
            chars = len(re.sub(r"\s+", "", str(b.get("narration") or "")))
            dur_s = chars / cps + int(b.get("pauseAfterMs", 320)) / 1000.0
            dur_f = max(1, int(round(dur_s * fps)))
            start_f = cursor_f
            end_f = start_f + dur_f
            cursor_f = end_f
            act_id = str(b.get("act") or "act0")
            beat_entries.append({"id": b.get("id", ""), "act": act_id, "startFrame": start_f, "endFrame": end_f})
            if act_id not in act_map:
                act_map[act_id] = {
                    "act": act_id,
                    "actIndex": int(b.get("actIndex", len(act_map))),
                    "title": str(b.get("chapterLabel", act_id)),
                    "startFrame": start_f,
                    "endFrame": end_f,
                }
            else:
                act_map[act_id]["endFrame"] = end_f
        acts = sorted(act_map.values(), key=lambda a: a["actIndex"])
        return {
            "source": str(beats_json),
            "fps": fps,
            "total_frames": cursor_f,
            "total_ms": int(round(cursor_f * 1000.0 / max(1, fps))),
            "acts": acts,
            "beats": beat_entries,
            "warnings": timeline_warnings,
        }

    raise FileNotFoundError(
        f"Neither src/data/timeline.generated.ts nor content/narration_beats.json found in {project_dir}"
    )


def sample_qa_frames(
    project_dir: Path,
    per_act: int = 3,
    include_phase_edges: bool = False,
) -> Dict[str, Any]:
    """Compute representative per-act & cross-phase boundary QA frame numbers."""
    tl = _load_timeline_summary(project_dir)
    total_frames = int(tl["total_frames"])
    max_frame = max(0, total_frames - 1)
    acts = tl["acts"]
    beats = tl["beats"]

    def _clamp(f: int) -> int:
        return max(0, min(max_frame, f))

    per_act_frames: Dict[str, List[int]] = {}
    all_frames: set[int] = set()

    for act in acts:
        act_id = str(act["act"])
        start_f = int(act["startFrame"])
        end_f = int(act["endFrame"])
        dur = max(1, end_f - start_f)

        pts: List[int] = [
            _clamp(start_f + 2),
            _clamp(start_f + int(round(dur * 0.55))),
            _clamp(end_f - 2),
        ]
        if per_act > 3:
            extra = per_act - 3
            for k in range(1, extra + 1):
                pts.append(_clamp(start_f + int(round(dur * (k / (extra + 1))))))
        elif per_act == 2:
            pts = [_clamp(start_f + 2), _clamp(start_f + int(round(dur * 0.55)))]
        elif per_act == 1:
            pts = [_clamp(start_f + int(round(dur * 0.55)))]

        if include_phase_edges:
            act_beats = [b for b in beats if str(b.get("act")) == act_id]
            for b in act_beats:
                b_start = int(b["startFrame"])
                b_end = int(b["endFrame"])
                b_dur = max(1, b_end - b_start)
                pts.extend(
                    [
                        _clamp(b_start + 2),
                        _clamp(b_start + int(round(b_dur * 0.55))),
                        _clamp(b_end - 2),
                    ]
                )

        uniq = sorted(set(pts))
        per_act_frames[act_id] = uniq
        all_frames.update(uniq)

    sorted_frames = sorted(all_frames)
    return {
        "project_dir": str(project_dir),
        "timeline_source": tl["source"],
        "fps": tl["fps"],
        "total_frames": total_frames,
        "include_phase_edges": include_phase_edges,
        "per_act_frames": per_act_frames,
        "frames": sorted_frames,
        "frames_csv": ",".join(str(f) for f in sorted_frames),
        "warnings": tl.get("warnings", []),
    }


def parse_frames_csv(frames_csv: str) -> List[int]:
    """Parse a comma-separated list of integer frame numbers."""
    parts = [part.strip() for part in frames_csv.split(",") if part.strip()]
    if not parts:
        raise ValueError("No valid frame numbers provided in --frames")
    parsed: List[int] = []
    for part in parts:
        if not _INT_TOKEN_RE.fullmatch(part):
            raise ValueError(
                f"Invalid frame number {part!r} in --frames CSV; expected integer frame indices."
            )
        parsed.append(int(part))
    return parsed


def validate_and_clamp_frames(frames_csv: str, total_frames: int) -> List[int]:
    """Validate, clamp to [0, total_frames - 1], and deduplicate --frames CSV."""
    parsed = parse_frames_csv(frames_csv)
    max_frame = max(0, total_frames - 1)
    clamped = [max(0, min(max_frame, f)) for f in parsed]
    return list(dict.fromkeys(clamped))


def _validate_frames_csv_arg(value: str) -> str:
    try:
        parse_frames_csv(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return value


def _discover_root_ids(project_dir: Path) -> Tuple[str, List[str]]:
    root_tsx = project_dir / "src" / "Root.tsx"
    if not root_tsx.exists():
        return "ExplainerMaster", []
    text = root_tsx.read_text(encoding="utf-8")
    comps = _COMP_ID_RE.findall(text)
    stills = _STILL_ID_RE.findall(text)
    main_comp = "ExplainerMaster" if "ExplainerMaster" in comps else (comps[0] if comps else "ExplainerMaster")
    return main_comp, stills


def _run_preflight_gates(project_dir: Path) -> None:
    node_modules = project_dir / "node_modules"
    if not node_modules.is_dir():
        raise RuntimeError(
            f"Missing node_modules in {project_dir}; run `npm i` before running render preflight."
        )

    tsc_proc = subprocess.run(
        ["npx", "--no-install", "tsc", "--noEmit"],
        cwd=str(project_dir),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=TSC_TIMEOUT_S,
    )
    if tsc_proc.returncode != 0:
        detail = (tsc_proc.stdout or tsc_proc.stderr or "").strip()
        raise RuntimeError(f"TypeScript check (npx --no-install tsc --noEmit) failed:\n{detail}")

    lint_res = lint_tsx(project_dir)
    if not lint_res["ok"]:
        msgs = "\n".join(f"  - [{e['rule']}] {e['message']}" for e in lint_res["errors"])
        raise RuntimeError(f"TSX static lint failed with {len(lint_res['errors'])} error(s):\n{msgs}")


def render_qa(
    project_dir: Path,
    out_dir: Optional[Path] = None,
    frames_csv: Optional[str] = None,
) -> Dict[str, Any]:
    """Run tsc + lint-tsx preflight, then render headless QA PNGs & CoverThumbnail stills."""
    if frames_csv is not None:
        parse_frames_csv(frames_csv)

    _run_preflight_gates(project_dir)
    resolved_out = out_dir or (project_dir / "out" / "qa-frames")
    resolved_out.mkdir(parents=True, exist_ok=True)

    tl_warnings: List[str] = []
    if frames_csv is not None:
        tl = _load_timeline_summary(project_dir)
        tl_warnings = list(tl.get("warnings", []))
        clamped_frames = validate_and_clamp_frames(frames_csv, int(tl["total_frames"]))
        csv_str = ",".join(str(f) for f in clamped_frames)
    else:
        qa_sample = sample_qa_frames(project_dir, per_act=3, include_phase_edges=True)
        tl_warnings = list(qa_sample.get("warnings", []))
        csv_str = qa_sample["frames_csv"]

    comp_id, still_ids = _discover_root_ids(project_dir)
    rendered_frames: List[str] = []
    for frame_str in [f for f in csv_str.split(",") if f]:
        frame_out = resolved_out / f"frame-{frame_str}.png"
        subprocess.run(
            [
                "npx",
                "--no-install",
                "remotion",
                "still",
                "src/index.ts",
                comp_id,
                str(frame_out),
                f"--frame={frame_str}",
                "--image-format=png",
                "--gl=angle",
            ],
            cwd=str(project_dir),
            encoding="utf-8",
            errors="replace",
            timeout=REMOTION_STILL_TIMEOUT_S,
            check=True,
        )
        rendered_frames.append(str(frame_out))

    rendered_stills: List[str] = []
    for still_id in still_ids:
        if "Cover" in still_id or still_id in ("CoverThumbnail", "CoverThumbnail4x3"):
            still_out = resolved_out / f"{still_id}.png"
            subprocess.run(
                [
                    "npx",
                    "--no-install",
                    "remotion",
                    "still",
                    "src/index.ts",
                    still_id,
                    str(still_out),
                    "--image-format=png",
                    "--gl=angle",
                ],
                cwd=str(project_dir),
                encoding="utf-8",
                errors="replace",
                timeout=REMOTION_STILL_TIMEOUT_S,
                check=True,
            )
            rendered_stills.append(str(still_out))

    return {
        "ok": True,
        "composition": comp_id,
        "out_dir": str(resolved_out),
        "frames_csv": csv_str,
        "rendered_frames": rendered_frames,
        "rendered_stills": rendered_stills,
        "warnings": tl_warnings,
    }


def _parse_ffprobe_float(raw_val: Any, label: str, mp4_path: Path) -> float:
    if raw_val is None or str(raw_val).strip() in ("", "N/A"):
        raise RuntimeError(f"ffprobe returned {raw_val!r} for {label} in {mp4_path}")
    try:
        return float(raw_val)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            f"ffprobe returned unparsable {label} ({raw_val!r}) for {mp4_path}"
        ) from exc


def _probe_video_streams(
    mp4_path: Path,
    *,
    require_audio: bool = True,
    expected_duration_ms: Optional[int] = None,
    fps: int = 30,
) -> Dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(mp4_path),
        ],
        encoding="utf-8",
        errors="replace",
        timeout=FFPROBE_TIMEOUT_S,
    )
    try:
        info = json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise RuntimeError(f"ffprobe returned {raw!r} for {mp4_path}: {exc}") from exc
    if not isinstance(info, dict):
        raise RuntimeError(f"ffprobe returned {raw!r} for {mp4_path}")

    streams = info.get("streams") or []
    v_stream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), None)
    if not v_stream:
        raise RuntimeError(f"No video stream found in {mp4_path}")
    if require_audio and not a_stream:
        raise RuntimeError(f"No audio stream found in {mp4_path}")

    try:
        width = int(v_stream.get("width", 0))
        height = int(v_stream.get("height", 0))
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"ffprobe returned invalid video dimensions for {mp4_path}: {v_stream!r}") from exc

    pix_fmt = str(v_stream.get("pix_fmt", ""))
    if pix_fmt != "yuv420p":
        raise RuntimeError(f"Expected yuv420p pixel format, got '{pix_fmt}' in {mp4_path}")
    if width % 2 != 0 or height % 2 != 0 or width <= 0 or height <= 0:
        raise RuntimeError(f"Video dimensions must be positive even integers, got {width}x{height}")

    raw_v_dur = v_stream.get("duration")
    if raw_v_dur is None or str(raw_v_dur).strip() in ("", "N/A"):
        fmt = info.get("format") if isinstance(info.get("format"), dict) else {}
        raw_v_dur = fmt.get("duration")
    v_dur = _parse_ffprobe_float(raw_v_dur, "video duration", mp4_path)
    if v_dur <= 0.0:
        raise RuntimeError(f"ffprobe returned non-positive video duration {v_dur!r} for {mp4_path}")

    if a_stream:
        if "duration" in a_stream and a_stream.get("duration") is not None:
            a_dur = _parse_ffprobe_float(a_stream.get("duration"), "audio duration", mp4_path)
        else:
            a_dur = v_dur
        av_delta = abs(v_dur - a_dur)
        if av_delta > 0.5:
            raise RuntimeError(
                f"A/V duration delta {av_delta:.3f}s exceeds 0.5s (video={v_dur:.3f}s, audio={a_dur:.3f}s)"
            )
    else:
        a_dur = 0.0
        av_delta = 0.0

    if expected_duration_ms is not None:
        expected_dur_s = expected_duration_ms / 1000.0
        tolerance_s = 1.0 / max(1, fps)
        dur_delta_s = abs(v_dur - expected_dur_s)
        if dur_delta_s > tolerance_s:
            raise RuntimeError(
                f"Final MP4 video duration {v_dur:.3f}s differs from TOTAL_DURATION_MS/1000 "
                f"({expected_dur_s:.3f}s) by {dur_delta_s:.3f}s > {tolerance_s:.3f}s"
            )

    return {
        "width": width,
        "height": height,
        "pix_fmt": pix_fmt,
        "video_codec": v_stream.get("codec_name"),
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "video_duration_s": round(v_dur, 3),
        "audio_duration_s": round(a_dur, 3),
        "av_delta_s": round(av_delta, 3),
    }


def _triple_qa(
    mp4_path: Path,
    frames_out_dir: Path,
    *,
    expected_duration_ms: Optional[int] = None,
    fps: int = 30,
) -> Dict[str, Any]:
    stream_meta = _probe_video_streams(
        mp4_path,
        require_audio=True,
        expected_duration_ms=expected_duration_ms,
        fps=fps,
    )

    vol_proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=FFMPEG_TIMEOUT_S,
        check=True,
    )
    vol_stderr = vol_proc.stderr or ""
    m_mean = _VOL_MEAN_RE.search(vol_stderr)
    m_max = _VOL_MAX_RE.search(vol_stderr)
    if not m_mean or not m_max:
        raise RuntimeError(f"Could not parse ffmpeg volumedetect output for {mp4_path}")
    mean_db = float(m_mean.group(1))
    max_db = float(m_max.group(1))
    if mean_db <= -40.0:
        raise RuntimeError(f"Final MP4 mean_volume {mean_db} dB <= -40.0 dB")
    if max_db <= -20.0:
        raise RuntimeError(f"Final MP4 max_volume {max_db} dB <= -20.0 dB")

    frames_out_dir.mkdir(parents=True, exist_ok=True)
    dur = max(0.5, float(stream_meta["video_duration_s"]))
    extracted: List[str] = []
    for idx, frac in enumerate((0.08, 0.28, 0.50, 0.72, 0.92), start=1):
        ts = round(dur * frac, 2)
        out_png = frames_out_dir / f"final_qa_{idx:02d}.png"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-ss",
                str(ts),
                "-i",
                str(mp4_path),
                "-frames:v",
                "1",
                str(out_png),
            ],
            encoding="utf-8",
            errors="replace",
            timeout=FFMPEG_TIMEOUT_S,
            check=True,
        )
        extracted.append(str(out_png))

    return {
        "streams": stream_meta,
        "mean_volume_db": mean_db,
        "max_volume_db": max_db,
        "extracted_frames": extracted,
    }


def render_final(
    project_dir: Path,
    preset: str = "1080p",
    out_mp4: Optional[Path] = None,
    probe_only: bool = False,
) -> Dict[str, Any]:
    """Preflight, run 30-frame probe + ffprobe check, then full --gl=angle render + Triple QA."""
    if preset not in PRESET_SCALES:
        raise ValueError(f"Unsupported preset '{preset}'. Choose from: {sorted(PRESET_SCALES)}")
    scale = PRESET_SCALES[preset]

    _run_preflight_gates(project_dir)
    tl = _load_timeline_summary(project_dir)
    total_frames = int(tl["total_frames"])
    if total_frames <= 0:
        raise RuntimeError(f"Timeline has no frames (TOTAL_DURATION_FRAMES={total_frames}) in {project_dir}")
    probe_end = min(30, total_frames - 1)

    comp_id, _ = _discover_root_ids(project_dir)
    manifest, _ = load_manifest(project_dir=project_dir)
    slug = str(manifest.get("slug") or project_dir.name)

    out_dir = project_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    probe_mp4 = out_dir / f"_probe_30f_{preset}.mp4"

    subprocess.run(
        [
            "npx",
            "--no-install",
            "remotion",
            "render",
            "src/index.ts",
            comp_id,
            str(probe_mp4),
            f"--frames=0-{probe_end}",
            "--gl=angle",
            f"--scale={scale}",
            "--codec=h264",
            "--pixel-format=yuv420p",
        ],
        cwd=str(project_dir),
        encoding="utf-8",
        errors="replace",
        timeout=REMOTION_RENDER_TIMEOUT_S,
        check=True,
    )
    probe_meta = _probe_video_streams(probe_mp4, require_audio=False)
    if probe_only:
        return {
            "ok": True,
            "probe_only": True,
            "preset": preset,
            "scale": scale,
            "probe_mp4": str(probe_mp4),
            "probe_streams": probe_meta,
            "warnings": list(tl.get("warnings", [])),
        }

    final_mp4 = out_mp4 or (out_dir / f"{slug}_{preset}.mp4")
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "npx",
            "--no-install",
            "remotion",
            "render",
            "src/index.ts",
            comp_id,
            str(final_mp4),
            "--gl=angle",
            f"--scale={scale}",
            "--codec=h264",
            "--pixel-format=yuv420p",
        ],
        cwd=str(project_dir),
        encoding="utf-8",
        errors="replace",
        timeout=REMOTION_RENDER_TIMEOUT_S,
        check=True,
    )
    qa_report = _triple_qa(
        final_mp4,
        out_dir / "final-qa-frames",
        expected_duration_ms=int(tl["total_ms"]),
        fps=int(tl["fps"]),
    )
    return {
        "ok": True,
        "probe_only": False,
        "preset": preset,
        "scale": scale,
        "out_mp4": str(final_mp4),
        "probe_streams": probe_meta,
        "triple_qa": qa_report,
        "warnings": list(tl.get("warnings", [])),
    }


def _max_backtick_run(text: str) -> int:
    runs = re.findall(r"`+", text)
    return max((len(r) for r in runs), default=0)


def _md_inline_code(text: str) -> str:
    single_line = " ".join(text.splitlines()) if ("\n" in text or "\r" in text) else text
    fence = "`" * (_max_backtick_run(single_line) + 1)
    if (
        single_line.startswith("`")
        or single_line.endswith("`")
        or (single_line.startswith(" ") and single_line.endswith(" ") and single_line.strip())
    ):
        return f"{fence} {single_line} {fence}"
    return f"{fence}{single_line}{fence}"


def _md_fenced_block(text: str, lang: str = "bash") -> str:
    fence = "`" * max(3, _max_backtick_run(text) + 1)
    return f"{fence}{lang}\n{text}\n{fence}"


def generate_handoff(
    project_dir: Path,
    phase: str = "阶段交接",
    next_cmd: str = "",
) -> Dict[str, Any]:
    """Generate cross-session handoff reports and run_state.json."""
    manifest, _ = load_manifest(project_dir=project_dir)
    slug = str(manifest.get("slug") or project_dir.name)
    work_title = str(manifest.get("canonical_work_title") or "《未命名作品》")
    whitelisted = list(manifest.get("whitelisted_assets") or [])

    beats_count = 0
    beats_path = project_dir / "content" / "narration_beats.json"
    if beats_path.exists():
        try:
            beats_data = json.loads(beats_path.read_text(encoding="utf-8"))
            beats_count = len(beats_data.get("beats") or [])
        except Exception:
            pass

    total_frames = 0
    fps = 30
    try:
        tl = _load_timeline_summary(project_dir)
        total_frames = int(tl["total_frames"])
        fps = int(tl["fps"])
    except Exception:
        pass

    lint_errors = 0
    if (project_dir / "src").exists():
        lint_errors = len(lint_tsx(project_dir)["errors"])

    today_str = date.today().isoformat()
    handoff_dir = project_dir / f"交接报告-{today_str}"
    handoff_dir.mkdir(parents=True, exist_ok=True)

    run_state = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "project_dir": str(project_dir),
        "slug": slug,
        "canonical_work_title": work_title,
        "phase": phase,
        "next_cmd": next_cmd,
        "beats_count": beats_count,
        "total_frames": total_frames,
        "fps": fps,
        "whitelisted_assets_count": len(whitelisted),
        "lint_tsx_errors": lint_errors,
        "handoff_dir": str(handoff_dir),
    }

    resolved_cmd = next_cmd or "plot-explainer render-qa --project ."
    ctx_md = (
        f"# 当前会话上下文 ({today_str})\n\n"
        f"- **项目目录**: `{project_dir}`\n"
        f"- **Slug**: `{slug}`\n"
        f"- **规范作品名**: `{work_title}`\n"
        f"- **当前阶段**: {phase}\n"
        f"- **分镜数 / 帧数**: {beats_count} beats / {total_frames} frames @ {fps}fps\n"
        f"- **白名单素材数**: {len(whitelisted)}\n"
        f"- **TSX 静态检查错误**: {lint_errors}\n"
        f"- **下一步命令**: {_md_inline_code(resolved_cmd)}\n"
    )

    report_md = (
        f"# 交接报告 ({today_str})\n\n"
        f"## 1. 工程与不变量快照\n\n"
        f"- 规范作品名（不可跨 IP 漂移）: {work_title}\n"
        f"- 分镜与音频时间轴: {beats_count} beats, {total_frames} frames ({total_frames / max(1, fps):.1f}s @ {fps}fps)\n"
        f"- 资产白名单 (`content/project_manifest.json`): {', '.join(whitelisted) if whitelisted else '暂无'}\n"
        f"- 静态规范 (`lint-tsx`): {lint_errors} errors\n\n"
        f"## 2. 当前进度\n\n"
        f"- 阶段: {phase}\n"
        f"- 状态文件: `run_state.json`\n\n"
        f"## 3. 下一会话直接执行\n\n"
        f"{_md_fenced_block(resolved_cmd, lang='bash')}\n"
    )

    ctx_path = handoff_dir / "当前会话上下文.md"
    report_path = handoff_dir / "交接报告.md"
    state_path = project_dir / "run_state.json"

    atomic_write_text(ctx_path, ctx_md)
    atomic_write_text(report_path, report_md)
    atomic_write_text(state_path, json.dumps(run_state, ensure_ascii=False, indent=2) + "\n")

    return {
        "ok": True,
        "handoff_dir": str(handoff_dir),
        "context_md": str(ctx_path),
        "report_md": str(report_path),
        "run_state_json": str(state_path),
        "run_state": run_state,
    }


def register_subparsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p_sq = subparsers.add_parser(
        "sample-qa-frames",
        help="Generate representative per-act & phase-edge QA frame numbers",
    )
    p_sq.add_argument("--project", required=True, help="Project directory")
    p_sq.add_argument("--per-act", type=int, default=3, help="Frames per act (default: 3)")
    p_sq.add_argument(
        "--include-phase-edges",
        action="store_true",
        help="Include beat/phase start+2, mid55%%, end-2 edges",
    )
    p_sq.add_argument("--json", action="store_true", help="Output JSON result")

    p_rq = subparsers.add_parser(
        "render-qa",
        help="Run tsc + lint-tsx preflight, then render QA PNG frames & CoverThumbnail stills",
    )
    p_rq.add_argument("--project", required=True, help="Project directory")
    p_rq.add_argument("--out", default=None, help="Output directory (default: out/qa-frames)")
    p_rq.add_argument(
        "--frames",
        default=None,
        type=_validate_frames_csv_arg,
        help="Comma-separated frame numbers",
    )
    p_rq.add_argument("--json", action="store_true", help="Output JSON result")

    p_rf = subparsers.add_parser(
        "render-final",
        help="Probe 30 frames (ffprobe yuv420p), then render final MP4 (--gl=angle) + Triple QA",
    )
    p_rf.add_argument("--project", required=True, help="Project directory")
    p_rf.add_argument(
        "--preset",
        choices=("1080p", "2k", "4k"),
        default="1080p",
        help="Resolution preset (default: 1080p)",
    )
    p_rf.add_argument("--out", default=None, help="Output MP4 file path")
    p_rf.add_argument("--probe-only", action="store_true", help="Run 30-frame probe + ffprobe only")
    p_rf.add_argument("--json", action="store_true", help="Output JSON result")

    p_ho = subparsers.add_parser(
        "handoff",
        help="Generate cross-session handoff reports and run_state.json",
    )
    p_ho.add_argument("--project", required=True, help="Project directory")
    p_ho.add_argument("--phase", default="阶段交接", help="Current production phase description")
    p_ho.add_argument("--next-cmd", default="", help="Exact CLI command for the next session")
    p_ho.add_argument("--json", action="store_true", help="Output JSON result")


def handle_command(args: argparse.Namespace) -> int:
    if args.command == "sample-qa-frames":
        res = sample_qa_frames(
            Path(args.project).resolve(),
            per_act=args.per_act,
            include_phase_edges=args.include_phase_edges,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(
                f"[sample-qa-frames] total_frames={res['total_frames']} | "
                f"sampled={len(res['frames'])}"
            )
            for act_id, frames in res["per_act_frames"].items():
                print(f"  - {act_id}: {','.join(str(f) for f in frames)}")
            print(f"--frames={res['frames_csv']}")
        return 0

    if args.command == "render-qa":
        res = render_qa(
            Path(args.project).resolve(),
            out_dir=Path(args.out).resolve() if args.out else None,
            frames_csv=args.frames,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(
                f"[render-qa] Rendered {len(res['rendered_frames'])} frame(s) and "
                f"{len(res['rendered_stills'])} still(s) into {res['out_dir']}"
            )
        return 0

    if args.command == "render-final":
        res = render_final(
            Path(args.project).resolve(),
            preset=args.preset,
            out_mp4=Path(args.out).resolve() if args.out else None,
            probe_only=args.probe_only,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif res["probe_only"]:
            print(f"[render-final] Probe OK ({res['preset']}): {res['probe_mp4']}")
        else:
            print(f"[render-final] Exported & Triple-QA verified ({res['preset']}): {res['out_mp4']}")
        return 0

    if args.command == "handoff":
        res = generate_handoff(
            Path(args.project).resolve(),
            phase=args.phase,
            next_cmd=args.next_cmd,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"[handoff] Wrote {res['context_md']}, {res['report_md']}, and {res['run_state_json']}")
        return 0

    return 1
