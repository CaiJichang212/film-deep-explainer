#!/usr/bin/env python3
"""100% offline deterministic unit tests for the film-deep-explainer CLI."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "scripts"
BIN_PATH = PLUGIN_ROOT / "bin" / "plot-explainer"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import beats_and_packaging  # noqa: E402
import cli  # noqa: E402
import manifest_and_assets  # noqa: E402
import tsx_and_data_linter  # noqa: E402
import voice_and_timeline  # noqa: E402


def _make_minimal_project(root: Path, manifest: dict | None = None) -> Path:
    (root / "content").mkdir(parents=True, exist_ok=True)
    (root / "src" / "components" / "scenes").mkdir(parents=True, exist_ok=True)
    (root / "src" / "data").mkdir(parents=True, exist_ok=True)
    (root / "public" / "assets").mkdir(parents=True, exist_ok=True)
    if manifest is not None:
        (root / "content" / "project_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return root


class VoiceConfigAndCacheTests(unittest.TestCase):
    def test_standalone_env_var_expansion_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_plugin = tmp_path / "plugin"
            (fake_plugin / "config").mkdir(parents=True)
            env_file = fake_plugin / "config" / "mimo_tts.env"
            env_file.write_text(
                "\n".join(
                    [
                        "RAW_PREFIX=sk-test-secret",
                        'MIMO_TTS_API_KEY="${RAW_PREFIX}-987654xyz"',
                        "MIMO_TTS_API_URL=https://example.invalid/v1",
                        "MIMO_TTS_VOICE=白桦",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_home = tmp_path / "home"
            fake_home.mkdir()

            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k
                not in {
                    "MIMO_ENV_FILE",
                    "MIMO_TTS_API_KEY",
                    "MIMO_SPEECH_API_KEY",
                    "MIMO_TTS_API_URL",
                    "MIMO_TTS_MODEL",
                    "MIMO_TTS_VOICE",
                }
            }
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, clean_env, clear=True),
            ):
                cfg = voice_and_timeline.resolve_voice_config()
                summary = voice_and_timeline.public_voice_summary(cfg)

            self.assertEqual(cfg["provider"], "mimo_tts")
            self.assertEqual(cfg["api_key"], "sk-test-secret-987654xyz")
            self.assertEqual(summary["api_key_redacted"], "sk-***xyz")
            self.assertNotIn("987654", json.dumps(summary))
            # Zero dependency on any external plugin directory
            checked_paths = [s["path"] for s in summary["sources_checked"]]
            legacy_plugin_dir = "narratoai" + "-film-narration"
            self.assertFalse(any(legacy_plugin_dir in p for p in checked_paths))

    def test_edge_tts_zero_key_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_plugin = tmp_path / "empty_plugin"
            fake_plugin.mkdir()
            fake_home = tmp_path / "empty_home"
            fake_home.mkdir()

            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k
                not in {
                    "MIMO_ENV_FILE",
                    "MIMO_TTS_API_KEY",
                    "MIMO_SPEECH_API_KEY",
                    "MIMO_TTS_API_URL",
                    "MIMO_TTS_MODEL",
                    "MIMO_TTS_VOICE",
                }
            }
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, clean_env, clear=True),
            ):
                cfg = voice_and_timeline.resolve_voice_config()
                summary = voice_and_timeline.public_voice_summary(cfg)

            self.assertEqual(cfg["provider"], "edge_tts")
            self.assertEqual(cfg["active_source"], "edge_tts_fallback")
            self.assertFalse(summary["api_key_set"])
            self.assertEqual(summary["api_key_redacted"], "")
            self.assertTrue(summary["fallback_available"])
            self.assertEqual(summary["fallback_engine"], "edge_tts")

    def test_cache_key_sha256_pitch_default_and_single_pass_atempo(self) -> None:
        key_default = voice_and_timeline.compute_cache_key("mimo_tts", "白桦", 1.2, "", "测试文本")
        key_explicit = voice_and_timeline.compute_cache_key("mimo_tts", "白桦", 1.2, "1.0", "测试文本")
        expected = hashlib.sha256("mimo_tts|白桦|1.200|1.0|测试文本".encode("utf-8")).hexdigest()
        self.assertEqual(key_default, expected)
        self.assertEqual(key_explicit, expected)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cache_dir = tmp_path / ".tts_cache"
            cache_dir.mkdir()
            beats_dir = tmp_path / "audio_beats"
            beats_dir.mkdir()

            beat = {"id": "act0_b01", "narration": "测试文本"}
            cache_mp3 = cache_dir / f"{expected}.mp3"
            cache_meta = cache_dir / f"{expected}.json"
            cache_mp3.write_bytes(b"ID3" + b"\x00" * 2048)

            # Case 1: tts_raw_unscaled = true -> single-pass ffmpeg atempo=1.200
            cache_meta.write_text(json.dumps({"tts_raw_unscaled": True}), encoding="utf-8")
            ffmpeg_cmds: list[list[str]] = []

            def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                ffmpeg_cmds.append(cmd)
                Path(cmd[-1]).write_bytes(b"SCALED" + b"\x00" * 2048)
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(voice_and_timeline.subprocess, "run", side_effect=fake_run):
                out_file, hit = voice_and_timeline._materialize_beat_audio(
                    beat,
                    provider="mimo_tts",
                    voice_name="白桦",
                    voice_rate=1.2,
                    voice_pitch="1.0",
                    cfg={"api_key": ""},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )
            self.assertTrue(hit)
            self.assertTrue(out_file.exists())
            self.assertEqual(len(ffmpeg_cmds), 1)
            self.assertIn("atempo=1.200", ffmpeg_cmds[0])

            # Case 2: tts_raw_unscaled = false -> direct copy without double-speed atempo!
            out_file.unlink()
            ffmpeg_cmds.clear()
            cache_meta.write_text(json.dumps({"tts_raw_unscaled": False}), encoding="utf-8")
            with mock.patch.object(voice_and_timeline.subprocess, "run", side_effect=fake_run):
                out_file2, hit2 = voice_and_timeline._materialize_beat_audio(
                    beat,
                    provider="mimo_tts",
                    voice_name="白桦",
                    voice_rate=1.2,
                    voice_pitch="1.0",
                    cfg={"api_key": ""},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )
            self.assertTrue(hit2)
            self.assertTrue(out_file2.exists())
            self.assertEqual(len(ffmpeg_cmds), 0)


class SubtitleFormatterAndChunkerTests(unittest.TestCase):
    def test_longest_first_date_and_percent_formatting(self) -> None:
        manifest = {
            "subtitle_replacements": [
                ["一九九五年", "WRONG_SHORT_MATCH"],
                ["一九九五年十月三十日", "1995年10月30日"],
            ]
        }
        formatted = voice_and_timeline._format_subtitle_display(
            "一九九五年十月三十日，占比百分之八十七点五，二零零零年复查。",
            manifest=manifest,
        )
        self.assertEqual(formatted, "1995年10月30日，占比87.5%，2000年复查。")
        self.assertNotIn("WRONG_SHORT_MATCH", formatted)

    def test_chunker_strips_leading_punctuation(self) -> None:
        chunks = voice_and_timeline._split_caption_chunks(
            "，这是一句用来测试分段逻辑的中文长句；，第二句也应当去掉开头逗号。",
            max_chars=20,
        )
        self.assertGreaterEqual(len(chunks), 2)
        for ch in chunks:
            self.assertFalse(ch[0] in "，。；、：", f"Leading punctuation left in chunk: {ch!r}")
            self.assertFalse(ch[-1] in "，。；、：", f"Trailing weak punctuation left in chunk: {ch!r}")

    def test_short_multi_clause_beat_zero_0ms_collapse(self) -> None:
        # Both tight total duration (450ms for 4 clauses) and ultra-short duration (100ms for 5 clauses)
        for total_ms, chunks in [
            (450, ["第一小句很长很长的话", "第二小句也很长的话", "第三小句继续", "尾句"]),
            (100, ["甲", "乙", "丙", "丁", "戊"]),
            (900, ["一九九五年十月三十日", "九百万资金流水", "二十一年未曾断档", "落"]),
        ]:
            timings = voice_and_timeline.allocate_caption_timings(
                chunks,
                start_ms=1000,
                audio_end_ms=1000 + total_ms,
                act_id="act0",
                beat_id="b_short",
                min_chunk_ms=300,
            )
            self.assertEqual(len(timings), len(chunks))
            prev_end = 1000
            for item in timings:
                self.assertEqual(item["startMs"], prev_end)
                self.assertLess(item["startMs"], item["endMs"], f"0ms caption chunk detected: {item}")
                prev_end = item["endMs"]
            self.assertEqual(prev_end, 1000 + total_ms)


class AuditBeatsAndPackagingTests(unittest.TestCase):
    def test_layer_a_and_layer_b_audit_beats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_minimal_project(
                Path(tmp),
                manifest={
                    "canonical_work_title": "《测试剧集》",
                    "allowed_work_titles": ["《测试剧集》"],
                    "whitelisted_assets": ["approved-clue.png"],
                    "forbidden_assets": ["banned-actor-photo.png"],
                    "excluded_topics": ["终局隐藏案卷"],
                    "forbidden_terms": ["禁词甲"],
                    "unified_tokens": [{"canonical": "二十一年", "variants": ["二十年", "二十多年"]}],
                    "canonical_term_replacements": {"错误简称": "官方全称"},
                    "institution_qualifier_rules": [
                        {"bare": "央行", "required_prefix": "韩国", "allowed_prefixes": ["韩国", "日本"]}
                    ],
                },
            )
            beats_payload = {
                "voiceEngine": "mimo_tts",
                "voiceName": "白桦",
                "voiceRate": 1.2,
                "fps": 30,
                "acts": [{"act": "act0", "actIndex": 0, "title": "序幕"}],
                "beats": [
                    {
                        "id": "b0",
                        "act": "act0",
                        "actIndex": 0,
                        "narration": "大家好，1995年和两千年发生过大事，而且央行与错误简称持续了二十年。",
                        "visualAsset": "banned-actor-photo.png",
                        "pauseAfterMs": 320,
                    },
                    {
                        "id": "b1",
                        "act": "act0",
                        "actIndex": 0,
                        "narration": "主角林探长在韩国央行档案里发现了终局隐藏案卷，禁词甲也不该出现。",
                        "visualAsset": "unlisted.png",
                        "pauseAfterMs": 400,
                    },
                ],
            }
            (project / "content" / "narration_beats.json").write_text(
                json.dumps(beats_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            res = beats_and_packaging.audit_beats(project, dry_run=True)
            self.assertFalse(res["ok"])
            rules = {e["rule"] for e in res["errors"]}
            self.assertIn("no_greeting_opener", rules)
            self.assertIn("tts_no_arabic_digits", rules)
            self.assertIn("tts_no_colloquial_thousand_year", rules)
            self.assertIn("forbidden_assets", rules)
            self.assertIn("whitelisted_assets", rules)
            self.assertIn("unified_tokens", rules)
            self.assertIn("canonical_term_replacements", rules)
            self.assertIn("institution_qualifier_rules", rules)
            self.assertIn("excluded_topics", rules)
            self.assertIn("forbidden_terms", rules)

            # Digit suggestion check for 1995 -> 一九九五
            digit_errs = [e for e in res["errors"] if e["rule"] == "tts_no_arabic_digits"]
            self.assertTrue(any("一九九五" in e["message"] for e in digit_errs))

            # Clean beats verifying forbidden_assets vs forbidden_terms separation & dry-run duration math
            clean_payload = {
                "voiceRate": 1.2,
                "fps": 30,
                "acts": [{"act": "act0", "actIndex": 0, "title": "序幕"}],
                "beats": [
                    {
                        "id": "b0",
                        "act": "act0",
                        "actIndex": 0,
                        "narration": "一九九五年韩国央行内部报告显示，林探长追查二十一年。",
                        "visualAsset": "approved-clue.png",
                        "pauseAfterMs": 500,
                    }
                ],
            }
            (project / "content" / "narration_beats.json").write_text(
                json.dumps(clean_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            clean_res = beats_and_packaging.audit_beats(project, dry_run=True)
            self.assertTrue(clean_res["ok"], clean_res["errors"])
            expected_chars = len(clean_payload["beats"][0]["narration"])
            expected_sec = round(expected_chars / (4.4 * 1.2) + 0.5, 1)
            self.assertEqual(clean_res["total_chars"], expected_chars)
            self.assertEqual(clean_res["estimated_seconds"], expected_sec)

    def test_lint_packaging_rules(self) -> None:
        manifest = {"excluded_topics": ["终局案件墙"]}
        # Valid packaging
        ok_res = beats_and_packaging.lint_packaging(
            title="900万黑金账本！他如何买下整座法庭？《测试作品》深度拆解",
            cover_text="一笔买通二十一年",
            manifest=manifest,
        )
        self.assertTrue(ok_res["ok"], ok_res["errors"])
        self.assertLessEqual(ok_res["title_chars"], 40)
        self.assertLessEqual(ok_res["cover_chars"], 15)
        self.assertLessEqual(ok_res["bigram_overlap"], 0.45)

        # Too long title + slow prefix + long cover + high bigram overlap + excluded topic
        bad_res = beats_and_packaging.lint_packaging(
            title="大家好今天我们来聊终局案件墙这件事情到底有多可怕而且还要写超过四十个字符来测试长度上限",
            cover_text="大家好今天我们来聊终局案件墙超过十五字",
            manifest=manifest,
        )
        self.assertFalse(bad_res["ok"])
        bad_rules = {e["rule"] for e in bad_res["errors"]}
        self.assertIn("title_max_chars", bad_rules)
        self.assertIn("front_15_hook", bad_rules)
        self.assertIn("cover_max_chars", bad_rules)
        self.assertIn("bigram_overlap", bad_rules)
        self.assertIn("excluded_topics", bad_rules)


class TsxLinterAndScaffoldTests(unittest.TestCase):
    def test_lint_tsx_catches_all_historical_failure_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_minimal_project(
                Path(tmp),
                manifest={
                    "canonical_work_title": "《信号》",
                    "allowed_work_titles": ["《信号》"],
                    "whitelisted_assets": ["ok.png"],
                    "forbidden_assets": ["banned.png"],
                    "canonical_term_replacements": {"错误官职": "标准官职"},
                },
            )
            (project / "src" / "theme.ts").write_text(
                "export const WHITELIST_ASSETS = ['ok.png'] as const;\n",
                encoding="utf-8",
            )
            (project / "src" / "Root.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "export const Root: React.FC = () => (\n"
                    "  <Composition id='ExplainerMaster' durationInFrames={1234} fps={30} width={1920} height={1080} />\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            (project / "src" / "components" / "scenes" / "Phase2DualChart.tsx").write_text(
                (
                    "import React, { useMemo } from 'react';\n"
                    "import { interpolate, staticFile, useCurrentFrame } from 'remotion';\n"
                    "export const Phase2DualChart: React.FC<{ frame: number; val: number }> = ({ frame, val }) => {\n"
                    "  const op = interpolate(frame, [0, 15], [0, 1]);\n"
                    "  if (op <= 0) return null;\n"
                    "  const items = useMemo(() => [`${val}0 亿`, '错误官职', '《别的作品》'], [val]);\n"
                    "  const f = useCurrentFrame();\n"
                    "  return (\n"
                    "    <div style={{ transform: 'scale(1)', transition: 'all 0.2s' }}>\n"
                    "      <style>{`@keyframes pulse { 0% { opacity: 0; } }`}</style>\n"
                    "      <Circle padding={12} />\n"
                    "      <img src='https://cdn.example.com/a.png' />\n"
                    "      <img src={staticFile('assets/unlisted.png')} />\n"
                    "      <img src={staticFile('assets/banned.png')} />\n"
                    "      <span>{items[0]}{f}</span>\n"
                    "    </div>\n"
                    "  );\n"
                    "};\n"
                ),
                encoding="utf-8",
            )

            res = tsx_and_data_linter.lint_tsx(project)
            self.assertFalse(res["ok"])
            rules = {e["rule"] for e in res["errors"]}
            self.assertIn("hooks_after_early_return", rules)
            self.assertIn("manifest_canonical_term_replacements", rules)
            self.assertIn("manifest_allowed_work_titles", rules)
            self.assertIn("string_concat_magnitude", rules)
            self.assertIn("unclamped_interpolate", rules)
            self.assertIn("forbidden_css_animation_prop", rules)
            self.assertIn("forbidden_keyframes", rules)
            self.assertIn("numeric_circle_padding", rules)
            self.assertIn("hardcoded_root_duration", rules)
            self.assertIn("external_url", rules)
            self.assertIn("unwhitelisted_asset_ref", rules)
            self.assertIn("forbidden_asset_ref", rules)

    def test_init_project_smoke_passes_audit_beats_and_lint_tsx_out_of_box(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj_dir = Path(tmp) / "smoke-proj"
            init_proc = subprocess.run(
                [
                    str(BIN_PATH),
                    "init-project",
                    "--dir",
                    str(proj_dir),
                    "--slug",
                    "test-explainer",
                    "--title",
                    "测试工程",
                    "--work-title",
                    "《测试作品》",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(init_proc.returncode, 0, init_proc.stderr + init_proc.stdout)

            audit_proc = subprocess.run(
                [str(BIN_PATH), "audit-beats", "--project", str(proj_dir), "--dry-run", "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(audit_proc.returncode, 0, audit_proc.stderr + audit_proc.stdout)
            audit_json = json.loads(audit_proc.stdout)
            self.assertTrue(audit_json["ok"])
            self.assertEqual(audit_json["errors"], [])

            lint_proc = subprocess.run(
                [str(BIN_PATH), "lint-tsx", "--project", str(proj_dir), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(lint_proc.returncode, 0, lint_proc.stderr + lint_proc.stdout)
            lint_json = json.loads(lint_proc.stdout)
            self.assertTrue(lint_json["ok"])
            self.assertEqual(lint_json["errors"], [])

            # Also verify cli.main works cleanly in-process for emit-worker-tools
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["emit-worker-tools", "--project", str(proj_dir), "--json"])
            self.assertEqual(rc, 0)
            self.assertTrue((proj_dir / "_worker_tools.py").exists())

    def test_lint_tsx_allows_clean_hooks_before_early_return_and_clamped_interpolate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_minimal_project(
                Path(tmp),
                manifest={
                    "canonical_work_title": "《信号》",
                    "allowed_work_titles": ["《信号》"],
                    "whitelisted_assets": ["ok.png"],
                },
            )
            (project / "src" / "theme.ts").write_text(
                "export const WHITELIST_ASSETS = ['ok.png'] as const;\n",
                encoding="utf-8",
            )
            (project / "public" / "assets").mkdir(parents=True, exist_ok=True)
            (project / "public" / "assets" / "ok.png").write_bytes(b"png")
            (project / "src" / "Root.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "import { TOTAL_DURATION_FRAMES } from './data/timeline.generated';\n"
                    "export const Root: React.FC = () => (\n"
                    "  <Composition id='ExplainerMaster' durationInFrames={TOTAL_DURATION_FRAMES} fps={30} width={1920} height={1080} />\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            (project / "src" / "components" / "scenes" / "CleanChart.tsx").write_text(
                (
                    "import React, { useMemo } from 'react';\n"
                    "import { interpolate, staticFile, useCurrentFrame } from 'remotion';\n"
                    "export const CleanChart: React.FC<{ val: number }> = ({ val }) => {\n"
                    "  const f = useCurrentFrame();\n"
                    "  const items = useMemo(() => [`${val * 10} 亿`, '《信号》'], [val]);\n"
                    "  const op = interpolate(f, [0, 15], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });\n"
                    "  if (op <= 0) return null;\n"
                    "  return (\n"
                    "    <svg xmlns='http://www.w3.org/2000/svg'>\n"
                    "      <img src={staticFile('assets/ok.png')} />\n"
                    "      <span>{items[0]}</span>\n"
                    "    </svg>\n"
                    "  );\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            self.assertTrue(res["ok"], res["errors"])

    def test_verify_data_catches_banned_english_magnitude_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_minimal_project(Path(tmp))
            data_file = project / "src" / "data" / "caseData.ts"
            data_file.write_text(
                "export const TOTALS = { amountBillion: 12, label: `${1}0万` };\n",
                encoding="utf-8",
            )
            res = tsx_and_data_linter.verify_data(project)
            self.assertFalse(res["ok"])
            rules = {e["rule"] for e in res["errors"]}
            self.assertIn("banned_english_magnitude_field", rules)
            self.assertIn("string_concat_magnitude", rules)


if __name__ == "__main__":
    unittest.main()
