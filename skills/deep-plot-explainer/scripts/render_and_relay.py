#!/usr/bin/env python3
"""QA frame sampling, preflight-gated Remotion rendering, Triple QA, and cross-session handoff."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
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

_VOL_MEAN_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_VOL_MAX_RE = re.compile(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_COMP_ID_RE = re.compile(r"<Composition\b[^>]*\bid\s*=\s*['\"]([^'\"]+)['\"]", re.DOTALL)
_STILL_ID_RE = re.compile(r"<Still\b[^>]*\bid\s*=\s*['\"]([^'\"]+)['\"]", re.DOTALL)


def _extract_ts_const_json(ts_text: str, name: str) -> Any:
    m = re.search(
        rf"export\s+const\s+{re.escape(name)}(?:\s*:[^=]+)?\s*=\s*(\[[\s\S]*?\])\s*;",
        ts_text,
    )
    if not m:
        return None
    return json.loads(m.group(1))


def _load_timeline_summary(project_dir: Path) -> Dict[str, Any]:
    timeline_ts = project_dir / "src" / "data" / "timeline.generated.ts"
    if timeline_ts.exists():
        text = timeline_ts.read_text(encoding="utf-8")
        m_fps = re.search(r"export\s+const\s+TIMELINE_FPS\s*=\s*(\d+)", text)
        m_frames = re.search(r"export\s+const\s+TOTAL_DURATION_FRAMES\s*=\s*(\d+)", text)
        acts = _extract_ts_const_json(text, "TIMELINE_ACTS") or []
        beats = _extract_ts_const_json(text, "TIMELINE_BEATS") or []
        total_frames = int(m_frames.group(1)) if m_frames else (
            acts[-1]["endFrame"] if acts else 0
        )
        return {
            "source": str(timeline_ts),
            "fps": int(m_fps.group(1)) if m_fps else 30,
            "total_frames": total_frames,
            "acts": acts,
            "beats": beats,
        }

    beats_json = project_dir / "content" / "narration_beats.json"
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
            "acts": acts,
            "beats": beat_entries,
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
    }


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
    tsc_proc = subprocess.run(
        ["npx", "tsc", "--noEmit"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
    )
    if tsc_proc.returncode != 0:
        detail = (tsc_proc.stdout or tsc_proc.stderr).strip()
        raise RuntimeError(f"TypeScript check (npx tsc --noEmit) failed:\n{detail}")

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
    _run_preflight_gates(project_dir)
    resolved_out = out_dir or (project_dir / "out" / "qa-frames")
    resolved_out.mkdir(parents=True, exist_ok=True)

    if frames_csv:
        csv_str = ",".join(part.strip() for part in frames_csv.split(",") if part.strip())
    else:
        csv_str = sample_qa_frames(project_dir, per_act=3, include_phase_edges=True)["frames_csv"]

    comp_id, still_ids = _discover_root_ids(project_dir)
    rendered_frames: List[str] = []
    for frame_str in [f for f in csv_str.split(",") if f]:
        frame_out = resolved_out / f"frame-{frame_str}.png"
        subprocess.run(
            [
                "npx",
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
                    "remotion",
                    "still",
                    "src/index.ts",
                    still_id,
                    str(still_out),
                    "--image-format=png",
                    "--gl=angle",
                ],
                cwd=str(project_dir),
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
    }


def _probe_video_streams(mp4_path: Path) -> Dict[str, Any]:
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
        text=True,
    )
    info = json.loads(raw)
    streams = info.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream:
        raise RuntimeError(f"No video stream found in {mp4_path}")

    width = int(v_stream.get("width", 0))
    height = int(v_stream.get("height", 0))
    pix_fmt = str(v_stream.get("pix_fmt", ""))
    if pix_fmt != "yuv420p":
        raise RuntimeError(f"Expected yuv420p pixel format, got '{pix_fmt}' in {mp4_path}")
    if width % 2 != 0 or height % 2 != 0 or width <= 0 or height <= 0:
        raise RuntimeError(f"Video dimensions must be positive even integers, got {width}x{height}")

    v_dur = float(v_stream.get("duration") or info.get("format", {}).get("duration") or 0.0)
    a_dur = float(a_stream.get("duration") or v_dur) if a_stream else 0.0
    av_delta = abs(v_dur - a_dur) if a_stream else 0.0
    if a_stream and av_delta > 0.5:
        raise RuntimeError(
            f"A/V duration delta {av_delta:.3f}s exceeds 0.5s (video={v_dur:.3f}s, audio={a_dur:.3f}s)"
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


def _triple_qa(mp4_path: Path, frames_out_dir: Path) -> Dict[str, Any]:
    stream_meta = _probe_video_streams(mp4_path)

    vol_proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    m_mean = _VOL_MEAN_RE.search(vol_proc.stderr)
    m_max = _VOL_MAX_RE.search(vol_proc.stderr)
    mean_db = float(m_mean.group(1)) if m_mean else None
    max_db = float(m_max.group(1)) if m_max else None
    if mean_db is not None and mean_db <= -40.0:
        raise RuntimeError(f"Final MP4 mean_volume {mean_db} dB <= -40.0 dB")
    if max_db is not None and max_db <= -20.0:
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
    comp_id, _ = _discover_root_ids(project_dir)
    manifest, _ = load_manifest(project_dir=project_dir)
    slug = str(manifest.get("slug") or project_dir.name)

    out_dir = project_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    probe_mp4 = out_dir / f"_probe_30f_{preset}.mp4"

    subprocess.run(
        [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            comp_id,
            str(probe_mp4),
            "--frames=0-30",
            "--gl=angle",
            f"--scale={scale}",
            "--codec=h264",
            "--pixel-format=yuv420p",
        ],
        cwd=str(project_dir),
        check=True,
    )
    probe_meta = _probe_video_streams(probe_mp4)
    if probe_only:
        return {
            "ok": True,
            "probe_only": True,
            "preset": preset,
            "scale": scale,
            "probe_mp4": str(probe_mp4),
            "probe_streams": probe_meta,
        }

    final_mp4 = out_mp4 or (out_dir / f"{slug}_{preset}.mp4")
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "npx",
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
        check=True,
    )
    qa_report = _triple_qa(final_mp4, out_dir / "final-qa-frames")
    return {
        "ok": True,
        "probe_only": False,
        "preset": preset,
        "scale": scale,
        "out_mp4": str(final_mp4),
        "probe_streams": probe_meta,
        "triple_qa": qa_report,
    }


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

    ctx_md = (
        f"# 当前会话上下文 ({today_str})\n\n"
        f"- **项目目录**: `{project_dir}`\n"
        f"- **Slug**: `{slug}`\n"
        f"- **规范作品名**: `{work_title}`\n"
        f"- **当前阶段**: {phase}\n"
        f"- **分镜数 / 帧数**: {beats_count} beats / {total_frames} frames @ {fps}fps\n"
        f"- **白名单素材数**: {len(whitelisted)}\n"
        f"- **TSX 静态检查错误**: {lint_errors}\n"
        f"- **下一步命令**: `{next_cmd or 'plot-explainer render-qa --project .'}`\n"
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
        f"```bash\n"
        f"{next_cmd or 'plot-explainer render-qa --project .'}\n"
        f"```\n"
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
    p_rq.add_argument("--frames", default=None, help="Comma-separated frame numbers")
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
