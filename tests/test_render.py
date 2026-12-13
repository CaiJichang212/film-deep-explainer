#!/usr/bin/env python3
"""100% offline mocked unit tests for render_and_relay.py and TS-shape golden check."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "scripts"
SCAFFOLD_TIMELINE_TS = (
    PLUGIN_ROOT
    / "skills"
    / "deep-plot-explainer"
    / "resources"
    / "remotion_scaffold"
    / "src"
    / "data"
    / "timeline.generated.ts"
)

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import cli  # noqa: E402
import render_and_relay  # noqa: E402
import voice_and_timeline  # noqa: E402


def _make_render_project(
    root: Path,
    *,
    with_node_modules: bool = True,
    total_frames: int = 120,
    total_ms: int = 4000,
    fps: int = 30,
    acts: list[dict] | None = None,
    beats: list[dict] | None = None,
    narration_beats: list[dict] | None = None,
) -> Path:
    (root / "content").mkdir(parents=True, exist_ok=True)
    (root / "src" / "data").mkdir(parents=True, exist_ok=True)
    (root / "src" / "components" / "scenes").mkdir(parents=True, exist_ok=True)
    (root / "public" / "assets").mkdir(parents=True, exist_ok=True)
    if with_node_modules:
        (root / "node_modules").mkdir(parents=True, exist_ok=True)

    (root / "content" / "project_manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "slug": "render-test",
                "canonical_work_title": "《测试作品》",
                "allowed_work_titles": ["《测试作品》"],
                "whitelisted_assets": [],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    if acts is None:
        acts = [
            {
                "act": "act0",
                "actIndex": 0,
                "title": "开场",
                "subtitle": "主线",
                "startFrame": 0,
                "endFrame": total_frames,
                "durationFrames": total_frames,
                "startMs": 0,
                "endMs": total_ms,
            }
        ]
    if beats is None:
        beats = [
            {
                "id": "act0_b01",
                "act": "act0",
                "actIndex": 0,
                "chapterLabel": "01 开场",
                "narration": "第一句旁白。",
                "visualCue": "cue_1",
                "sfx": None,
                "highlightTerms": [],
                "audioFile": "audio/beats/act0_b01_00000000.mp3",
                "audioDurationMs": max(1, total_ms - 300),
                "pauseAfterMs": 300,
                "startMs": 0,
                "endMs": total_ms,
                "startFrame": 0,
                "endFrame": total_frames,
                "durationFrames": total_frames,
                "audioDurationFrames": max(1, total_frames - 9),
            }
        ]

    (root / "src" / "data" / "timeline.generated.ts").write_text(
        (
            "// TEST TIMELINE\n"
            "import type { Caption } from '@remotion/captions';\n"
            f"export const TIMELINE_FPS = {fps} as const;\n"
            f"export const TOTAL_DURATION_MS = {total_ms} as const;\n"
            f"export const TOTAL_DURATION_FRAMES = {total_frames} as const;\n"
            f"export const TIMELINE_ACTS = {json.dumps(acts, ensure_ascii=False, indent=2)};\n"
            f"export const TIMELINE_BEATS = {json.dumps(beats, ensure_ascii=False, indent=2)};\n"
            "export const TIMELINE_CAPTIONS = [];\n"
        ),
        encoding="utf-8",
    )

    if narration_beats is not None:
        (root / "content" / "narration_beats.json").write_text(
            json.dumps(
                {
                    "fps": fps,
                    "voiceRate": 1.2,
                    "acts": acts,
                    "beats": narration_beats,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    (root / "src" / "Root.tsx").write_text(
        (
            "import React from 'react';\n"
            "import { TOTAL_DURATION_FRAMES } from './data/timeline.generated';\n"
            "export const Root: React.FC = () => (\n"
            "  <>\n"
            "    <Composition id='ExplainerMaster' durationInFrames={TOTAL_DURATION_FRAMES} fps={30} width={1920} height={1080} />\n"
            "    <Still id='CoverThumbnail' width={1920} height={1080} />\n"
            "  </>\n"
            ");\n"
        ),
        encoding="utf-8",
    )
    return root


def _ffprobe_json(
    *,
    width: int = 1920,
    height: int = 1080,
    pix_fmt: str = "yuv420p",
    v_dur: str | None = "4.000",
    a_dur: str | None = "4.000",
    include_audio: bool = True,
) -> str:
    streams: list[dict] = [
        {
            "codec_type": "video",
            "codec_name": "h264",
            "width": width,
            "height": height,
            "pix_fmt": pix_fmt,
            **({"duration": v_dur} if v_dur is not None else {}),
        }
    ]
    if include_audio:
        streams.append(
            {
                "codec_type": "audio",
                "codec_name": "aac",
                **({"duration": a_dur} if a_dur is not None else {}),
            }
        )
    return json.dumps({"streams": streams, "format": {"duration": v_dur or "0"}})


class ResilientTimelineParsingTests(unittest.TestCase):
    def test_ts_const_json_handles_literal_bracket_semicolon_in_strings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(
                Path(tmp),
                beats=[
                    {
                        "id": "act0_b01",
                        "act": "act0",
                        "actIndex": 0,
                        "chapterLabel": "01 开场",
                        "narration": '文本包含 ]; 以及 ["];"]; 和 \\"]; 字符',
                        "visualCue": "cue_1",
                        "sfx": None,
                        "highlightTerms": ["];"],
                        "audioFile": "audio/beats/act0_b01_00000000.mp3",
                        "audioDurationMs": 3700,
                        "pauseAfterMs": 300,
                        "startMs": 0,
                        "endMs": 4000,
                        "startFrame": 0,
                        "endFrame": 120,
                        "durationFrames": 120,
                        "audioDurationFrames": 111,
                    }
                ],
                narration_beats=[
                    {
                        "id": "act0_b01",
                        "act": "act0",
                        "actIndex": 0,
                        "chapterLabel": "01 开场",
                        "narration": '文本包含 ]; 以及 ["];"]; 和 \\"]; 字符',
                        "pauseAfterMs": 300,
                    }
                ],
            )
            summary = render_and_relay._load_timeline_summary(project)
            self.assertEqual(len(summary["beats"]), 1)
            self.assertIn("];", summary["beats"][0]["narration"])
            self.assertEqual(summary["warnings"], [])

    def test_stale_timeline_vs_narration_beats_emits_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(
                Path(tmp),
                narration_beats=[
                    {"id": "act0_b01", "act": "act0", "narration": "第一句", "pauseAfterMs": 300},
                    {"id": "act1_b01", "act": "act0", "narration": "新增分镜", "pauseAfterMs": 300},
                ],
            )
            stderr_buf = io.StringIO()
            with self.assertWarns(UserWarning) as cm, redirect_stderr(stderr_buf):
                qa = render_and_relay.sample_qa_frames(project)
            self.assertTrue(any("do not match" in str(w.message) for w in cm.warnings))
            self.assertIn("do not match", stderr_buf.getvalue())
            self.assertEqual(len(qa["warnings"]), 1)


class PreflightAndFramesValidationTests(unittest.TestCase):
    def test_tsc_precheck_requires_node_modules_without_calling_npx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(Path(tmp), with_node_modules=False)
            with mock.patch.object(render_and_relay.subprocess, "run") as mock_run:
                with self.assertRaises(RuntimeError) as ctx:
                    render_and_relay._run_preflight_gates(project)
            self.assertIn("npm i", str(ctx.exception))
            mock_run.assert_not_called()

    def test_preflight_uses_npx_no_install_tsc_with_timeout_and_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(Path(tmp), with_node_modules=True)
            fake_proc = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            with (
                mock.patch.object(render_and_relay.subprocess, "run", return_value=fake_proc) as mock_run,
                mock.patch.object(render_and_relay, "lint_tsx", return_value={"ok": True, "errors": []}),
            ):
                render_and_relay._run_preflight_gates(project)
            mock_run.assert_called_once()
            cmd = mock_run.call_args.args[0]
            kwargs = mock_run.call_args.kwargs
            self.assertEqual(cmd, ["npx", "--no-install", "tsc", "--noEmit"])
            self.assertEqual(kwargs.get("encoding"), "utf-8")
            self.assertEqual(kwargs.get("errors"), "replace")
            self.assertGreater(kwargs.get("timeout", 0), 0)

    def test_cli_invalid_frames_produces_argparse_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(Path(tmp))
            stderr_buf = io.StringIO()
            with (
                mock.patch.object(render_and_relay.subprocess, "run") as mock_run,
                redirect_stderr(stderr_buf),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    cli.main(["render-qa", "--project", str(project), "--frames=1,x"])
            self.assertEqual(ctx.exception.code, 2)
            self.assertIn("argument --frames", stderr_buf.getvalue())
            mock_run.assert_not_called()

    def test_render_qa_rejects_traversal_and_clamps_dedupes_frames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(Path(tmp), total_frames=10, total_ms=333)
            with self.assertRaises(ValueError):
                render_and_relay.render_qa(project, frames_csv="../x")
            with self.assertRaises(ValueError):
                render_and_relay.render_qa(project, frames_csv=",,,")

            calls: list[list[str]] = []

            def _fake_run(cmd, **kwargs):
                calls.append(list(cmd))
                self.assertEqual(kwargs.get("encoding"), "utf-8")
                self.assertEqual(kwargs.get("errors"), "replace")
                self.assertGreater(kwargs.get("timeout", 0), 0)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

            with (
                mock.patch.object(render_and_relay, "_run_preflight_gates"),
                mock.patch.object(render_and_relay.subprocess, "run", side_effect=_fake_run),
            ):
                res = render_and_relay.render_qa(project, frames_csv="-5, 0, 2, 2, 999")

            self.assertEqual(res["frames_csv"], "0,2,9")
            frame_cmds = [c for c in calls if any(arg.startswith("--frame=") for arg in c)]
            self.assertEqual(
                [next(arg for arg in c if arg.startswith("--frame=")) for c in frame_cmds],
                ["--frame=0", "--frame=2", "--frame=9"],
            )
            self.assertTrue(all(c[:3] == ["npx", "--no-install", "remotion"] for c in calls))


class TripleQAAndProbeTests(unittest.TestCase):
    def test_probe_rejects_video_only_stream(self) -> None:
        payload = _ffprobe_json(include_audio=False)
        with mock.patch.object(render_and_relay.subprocess, "check_output", return_value=payload):
            with self.assertRaises(RuntimeError) as ctx:
                render_and_relay._probe_video_streams(Path("/tmp/video_only.mp4"))
        self.assertIn("No audio stream", str(ctx.exception))

    def test_probe_rejects_na_and_invalid_output(self) -> None:
        for bad_out in ("N/A", "", "not-json", _ffprobe_json(v_dur="N/A")):
            with mock.patch.object(render_and_relay.subprocess, "check_output", return_value=bad_out):
                with self.assertRaises(RuntimeError):
                    render_and_relay._probe_video_streams(Path("/tmp/bad.mp4"))

    def test_probe_timeout_expired_surfaces_cleanly(self) -> None:
        with mock.patch.object(
            render_and_relay.subprocess,
            "check_output",
            side_effect=subprocess.TimeoutExpired(cmd=["ffprobe"], timeout=60),
        ):
            with self.assertRaises(subprocess.TimeoutExpired):
                render_and_relay._probe_video_streams(Path("/tmp/hang.mp4"))

    def test_triple_qa_rejects_unparsable_volumedetect_and_quiet_audio(self) -> None:
        payload = _ffprobe_json(v_dur="4.000", a_dur="4.000")
        with tempfile.TemporaryDirectory() as tmp:
            frames_dir = Path(tmp) / "qa"
            bad_vol = subprocess.CompletedProcess(
                args=[], returncode=0, stdout="", stderr="no volume stats here"
            )
            with (
                mock.patch.object(render_and_relay.subprocess, "check_output", return_value=payload),
                mock.patch.object(render_and_relay.subprocess, "run", return_value=bad_vol),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    render_and_relay._triple_qa(
                        Path(tmp) / "out.mp4",
                        frames_dir,
                        expected_duration_ms=4000,
                        fps=30,
                    )
            self.assertIn("volumedetect", str(ctx.exception))

            quiet_vol = subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="",
                stderr="mean_volume: -45.0 dB\nmax_volume: -10.0 dB\n",
            )
            with (
                mock.patch.object(render_and_relay.subprocess, "check_output", return_value=payload),
                mock.patch.object(render_and_relay.subprocess, "run", return_value=quiet_vol),
            ):
                with self.assertRaises(RuntimeError) as ctx2:
                    render_and_relay._triple_qa(
                        Path(tmp) / "out.mp4",
                        frames_dir,
                        expected_duration_ms=4000,
                        fps=30,
                    )
            self.assertIn("mean_volume", str(ctx2.exception))

    def test_triple_qa_enforces_total_duration_ms_tolerance_and_cjk_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cjk_dir = Path(tmp) / "第二个信号_测试"
            cjk_dir.mkdir(parents=True)
            mp4 = cjk_dir / "成片.mp4"
            frames_dir = cjk_dir / "frames"

            mismatch_payload = _ffprobe_json(v_dur="4.200", a_dur="4.200")
            with mock.patch.object(render_and_relay.subprocess, "check_output", return_value=mismatch_payload):
                with self.assertRaises(RuntimeError) as ctx:
                    render_and_relay._triple_qa(
                        mp4,
                        frames_dir,
                        expected_duration_ms=4000,
                        fps=30,
                    )
            self.assertIn("TOTAL_DURATION_MS", str(ctx.exception))

            ok_payload = _ffprobe_json(v_dur="4.020", a_dur="4.020")
            ok_vol = subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="",
                stderr="[Parsed_volumedetect] mean_volume: -18.5 dB\n[Parsed_volumedetect] max_volume: -2.0 dB\n",
            )
            seen_kwargs: list[dict] = []

            def _fake_run(cmd, **kwargs):
                seen_kwargs.append(kwargs)
                return ok_vol

            with (
                mock.patch.object(render_and_relay.subprocess, "check_output", return_value=ok_payload) as mock_co,
                mock.patch.object(render_and_relay.subprocess, "run", side_effect=_fake_run),
            ):
                qa = render_and_relay._triple_qa(
                    mp4,
                    frames_dir,
                    expected_duration_ms=4000,
                    fps=30,
                )

            self.assertEqual(len(qa["extracted_frames"]), 5)
            self.assertEqual(mock_co.call_args.kwargs.get("encoding"), "utf-8")
            self.assertEqual(mock_co.call_args.kwargs.get("errors"), "replace")
            self.assertGreater(mock_co.call_args.kwargs.get("timeout", 0), 0)
            self.assertTrue(all(kw.get("encoding") == "utf-8" and kw.get("errors") == "replace" for kw in seen_kwargs))
            self.assertTrue(all(kw.get("timeout", 0) > 0 for kw in seen_kwargs))

    def test_render_final_clamps_probe_frames_and_wires_triple_qa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(Path(tmp), total_frames=10, total_ms=333)
            run_cmds: list[list[str]] = []

            def _fake_run(cmd, **kwargs):
                run_cmds.append(list(cmd))
                if "volumedetect" in cmd:
                    return subprocess.CompletedProcess(
                        args=cmd,
                        returncode=0,
                        stdout="",
                        stderr="mean_volume: -16.0 dB\nmax_volume: -1.5 dB\n",
                    )
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

            ffprobe_outputs = [
                _ffprobe_json(v_dur="0.333", include_audio=False),  # 10f probe can pass without audio
                _ffprobe_json(v_dur="0.333", a_dur="0.333", include_audio=True),  # final Triple QA requires audio
            ]

            with (
                mock.patch.object(render_and_relay, "_run_preflight_gates"),
                mock.patch.object(render_and_relay.subprocess, "run", side_effect=_fake_run),
                mock.patch.object(render_and_relay.subprocess, "check_output", side_effect=ffprobe_outputs),
            ):
                res = render_and_relay.render_final(project, preset="1080p", probe_only=False)

            self.assertTrue(res["ok"])
            probe_render_cmd = run_cmds[0]
            self.assertEqual(probe_render_cmd[:4], ["npx", "--no-install", "remotion", "render"])
            self.assertIn("--frames=0-9", probe_render_cmd)


class HandoffMarkdownEscapingTests(unittest.TestCase):
    def test_generate_handoff_escapes_backticks_and_triple_backticks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(Path(tmp))
            tricky_cmd = "echo ```bash\nfoo\n``` && echo `date`"
            res = render_and_relay.generate_handoff(project, phase="渲染交接", next_cmd=tricky_cmd)

            report_md = Path(res["report_md"]).read_text(encoding="utf-8")
            ctx_md = Path(res["context_md"]).read_text(encoding="utf-8")

            self.assertIn("````bash\n" + tricky_cmd + "\n````", report_md)
            self.assertIn("```` echo ```bash foo ``` && echo `date` ````", ctx_md)


class TimelineShapeGoldenTests(unittest.TestCase):
    def test_scaffold_and_generated_ts_match_type_block_and_parse_via_render_and_relay(self) -> None:
        scaffold_text = SCAFFOLD_TIMELINE_TS.read_text(encoding="utf-8")
        # Extract the TypeScript type block between line 2 and TIMELINE_FPS
        scaffold_type_block = re.search(
            r"(import type \{ Caption \} from '@remotion/captions';[\s\S]*?export type TimelineCaption =[\s\S]*?\};)",
            scaffold_text,
        )
        self.assertIsNotNone(scaffold_type_block)

        with tempfile.TemporaryDirectory() as tmp:
            project = _make_render_project(
                Path(tmp),
                narration_beats=[
                    {
                        "id": "act0_b01",
                        "act": "act0",
                        "actIndex": 0,
                        "chapterLabel": "01 开场",
                        "narration": "第一句旁白，带有 ]; 符号。",
                        "visualCue": "hook_core",
                        "sfx": None,
                        "highlightTerms": ["旁白"],
                        "pauseAfterMs": 320,
                    }
                ],
            )
            fake_cache = Path(tmp) / "tts_cache"

            def _fake_materialize(
                beat: dict,
                provider: str,
                voice_name: str,
                voice_rate: float,
                voice_pitch: str,
                cfg: dict,
                tts_cache_dir: Path,
                audio_beats_dir: Path,
            ):
                audio_beats_dir.mkdir(parents=True, exist_ok=True)
                out_mp3 = audio_beats_dir / f"{beat['id']}_deadbeef.mp3"
                out_mp3.write_bytes(b"ID3" + b"\x00" * 1024)
                return out_mp3, False

            fake_cfg = {
                "provider": "edge_tts",
                "api_key": "",
                "voice": "白桦",
                "rate": 1.2,
                "pitch": "1.0",
            }
            with (
                mock.patch.object(voice_and_timeline, "resolve_voice_config", return_value=fake_cfg),
                mock.patch.object(voice_and_timeline, "_materialize_beat_audio", side_effect=_fake_materialize),
                mock.patch.object(voice_and_timeline, "_probe_duration_ms", return_value=2000),
                mock.patch.object(voice_and_timeline, "_check_acoustic_gate", return_value=(-18.0, -3.0)),
            ):
                build_res = voice_and_timeline.build_audio_timeline(
                    project,
                    tts_cache_dir=fake_cache,
                )

            self.assertTrue(build_res["ok"])
            generated_text = (project / "src" / "data" / "timeline.generated.ts").read_text(encoding="utf-8")
            gen_type_block = re.search(
                r"(import type \{ Caption \} from '@remotion/captions';[\s\S]*?export type TimelineCaption =[\s\S]*?\};)",
                generated_text,
            )
            self.assertIsNotNone(gen_type_block)
            self.assertEqual(gen_type_block.group(1), scaffold_type_block.group(1))

            # Golden field-by-field shape check against scaffold TIMELINE_ACTS/BEATS/CAPTIONS
            scaffold_acts = render_and_relay._extract_ts_const_json(scaffold_text, "TIMELINE_ACTS")
            scaffold_beats = render_and_relay._extract_ts_const_json(scaffold_text, "TIMELINE_BEATS")
            scaffold_captions = render_and_relay._extract_ts_const_json(scaffold_text, "TIMELINE_CAPTIONS")

            gen_acts = render_and_relay._extract_ts_const_json(generated_text, "TIMELINE_ACTS")
            gen_beats = render_and_relay._extract_ts_const_json(generated_text, "TIMELINE_BEATS")
            gen_captions = render_and_relay._extract_ts_const_json(generated_text, "TIMELINE_CAPTIONS")

            self.assertEqual(set(gen_acts[0].keys()), set(scaffold_acts[0].keys()))
            self.assertEqual(set(gen_beats[0].keys()), set(scaffold_beats[0].keys()))
            self.assertEqual(set(gen_captions[0].keys()), set(scaffold_captions[0].keys()))

            # Generated TS parses cleanly through render_and_relay._load_timeline_summary with zero warnings
            summary = render_and_relay._load_timeline_summary(project)
            self.assertEqual(summary["fps"], 30)
            self.assertEqual(summary["total_frames"], build_res["total_frames"])
            self.assertEqual(summary["total_ms"], build_res["total_ms"])
            self.assertEqual(summary["warnings"], [])


if __name__ == "__main__":
    unittest.main()
