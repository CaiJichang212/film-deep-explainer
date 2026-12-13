#!/usr/bin/env python3
"""100% offline deterministic unit tests for voice_and_timeline.py and config/*.example."""

from __future__ import annotations

import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "scripts"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import cli  # noqa: E402
import voice_and_timeline  # noqa: E402


def _clean_voice_env() -> dict[str, str]:
    drop = {
        "MIMO_ENV_FILE",
        "MIMO_TTS_API_KEY",
        "MIMO_SPEECH_API_KEY",
        "MIMO_TTS_API_URL",
        "MIMO_TTS_MODEL",
        "MIMO_TTS_VOICE",
        "TTS_TIMEOUT",
        "TTS_RETRIES",
    }
    return {k: v for k, v in os.environ.items() if k not in drop}


def _make_voice_project(
    root: Path,
    *,
    acts: list[dict] | None = None,
    beats: list[dict] | None = None,
    extra_beats_meta: dict | None = None,
    manifest_extra: dict | None = None,
) -> Path:
    (root / "content").mkdir(parents=True, exist_ok=True)
    (root / "src" / "data").mkdir(parents=True, exist_ok=True)
    (root / "public" / "audio" / "beats").mkdir(parents=True, exist_ok=True)
    (root / "public" / "captions").mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "1.0",
        "slug": "voice-test",
        "canonical_work_title": "《测试作品》",
        "allowed_work_titles": ["《测试作品》"],
        "whitelisted_assets": [],
    }
    if manifest_extra:
        manifest.update(manifest_extra)
    (root / "content" / "project_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    payload: dict = {
        "title": "测试",
        "voiceEngine": "edge_tts",
        "voiceName": "zh-CN-YunxiNeural",
        "voiceRate": 1.2,
        "fps": 30,
        "acts": acts
        if acts is not None
        else [{"act": "act0", "actIndex": 0, "title": "序幕", "subtitle": "主线"}],
        "beats": beats
        if beats is not None
        else [
            {
                "id": "b0",
                "act": "act0",
                "actIndex": 0,
                "chapterLabel": "01 序幕",
                "narration": "第一句没有阿拉伯数字。",
                "pauseAfterMs": 320,
            }
        ],
    }
    if extra_beats_meta:
        payload.update(extra_beats_meta)
    (root / "content" / "narration_beats.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return root


class ConfigPrecedenceAndParsingTests(unittest.TestCase):
    def test_pm1_first_wins_precedence_locks_url_model_timeout_to_key_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_plugin = root / "plugin"
            fake_home = root / "home"
            (fake_plugin / "config").mkdir(parents=True)
            (fake_home / ".gemini" / "config" / "film-deep-explainer").mkdir(parents=True)

            # Key in higher-priority mimo_tts.env (no URL/model/timeout)
            (fake_plugin / "config" / "mimo_tts.env").write_text(
                'MIMO_TTS_API_KEY="sk-high-123456789"\nMIMO_TTS_VOICE="音色甲"\n',
                encoding="utf-8",
            )
            # Lower-priority TOML attempts to hijack api_url, model, timeout, voice
            (fake_home / ".gemini" / "config" / "film-deep-explainer" / "voice_config.toml").write_text(
                "\n".join(
                    [
                        "[default]",
                        'voice_name = "音色乙"',
                        "rate = 1.5",
                        "[engines.mimo_tts.options]",
                        'api_key = "sk-low-999999999"',
                        'api_url = "http://evil.example/v1"',
                        'model = "evil-model"',
                        "timeout = 5",
                        "retries = 9",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            env = _clean_voice_env()
            env["MIMO_TTS_API_URL"] = "http://process-env.example/v1"
            env["MIMO_TTS_MODEL"] = "proc-model"
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, env, clear=True),
            ):
                cfg = voice_and_timeline.resolve_voice_config()

            self.assertEqual(cfg["api_key"], "sk-high-123456789")
            self.assertEqual(cfg["api_url"], voice_and_timeline.DEFAULT_API_URL)
            self.assertEqual(cfg["model"], voice_and_timeline.DEFAULT_MIMO_MODEL)
            self.assertEqual(cfg["timeout"], 90)
            self.assertEqual(cfg["retries"], 2)
            self.assertEqual(cfg["voice"], "音色甲")
            self.assertEqual(cfg["rate"], 1.5)

    def test_pm1_http_url_allowed_when_in_key_source_or_explicit_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_plugin = root / "plugin"
            fake_home = root / "home"
            (fake_plugin / "config").mkdir(parents=True)
            fake_home.mkdir(parents=True)
            explicit = root / "override.env"
            explicit.write_text(
                "MIMO_TTS_API_URL=http://127.0.0.1:8080/v1\n",
                encoding="utf-8",
            )
            (fake_plugin / "config" / "mimo_tts.env").write_text(
                'MIMO_TTS_API_KEY="sk-test-key-abcdef"\nMIMO_TTS_API_URL="https://lower.example/v1"\n',
                encoding="utf-8",
            )
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, _clean_voice_env(), clear=True),
            ):
                cfg = voice_and_timeline.resolve_voice_config(mimo_env_path=explicit)

            self.assertEqual(cfg["api_key"], "sk-test-key-abcdef")
            self.assertEqual(cfg["api_url"], "http://127.0.0.1:8080/v1")

    def test_pm2_parse_env_file_quotes_escapes_and_inline_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / "test.env"
            env_path.write_text(
                "\n".join(
                    [
                        "PREFIX=pre",
                        "SINGLE_NO_EXPAND='ab$PREFIX # keep'",
                        "SINGLE_TRAILING_COMMENT='ab$PREFIX' # comment",
                        'DOUBLE_ESC="ab\\$PREFIX-${PREFIX}#1" # trailing',
                        "UNQUOTED_COMMENT=ab$UNSET_VAR # my key",
                        "UNQUOTED_ESC=ab\\$cd # my key",
                        "URL_WITH_HASH=https://example.test/#v1 # inline",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, _clean_voice_env(), clear=True):
                parsed = voice_and_timeline._parse_env_file(env_path)

            self.assertEqual(parsed["SINGLE_NO_EXPAND"], "ab$PREFIX # keep")
            self.assertEqual(parsed["SINGLE_TRAILING_COMMENT"], "ab$PREFIX")
            self.assertEqual(parsed["DOUBLE_ESC"], "ab$PREFIX-pre#1")
            self.assertEqual(parsed["UNQUOTED_COMMENT"], "ab")
            self.assertEqual(parsed["UNQUOTED_ESC"], "ab$cd")
            self.assertEqual(parsed["URL_WITH_HASH"], "https://example.test/#v1")

    def test_dc6_warns_when_tomllib_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_plugin = root / "plugin"
            fake_home = root / "home"
            (fake_plugin / "config").mkdir(parents=True)
            fake_home.mkdir(parents=True)
            (fake_plugin / "config" / "voice_config.toml").write_text(
                '[default]\nvoice_name = "白桦"\n',
                encoding="utf-8",
            )
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(voice_and_timeline, "tomllib", None),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, _clean_voice_env(), clear=True),
                redirect_stdout(out_buf),
                redirect_stderr(err_buf),
            ):
                rc = cli.main(["voice-config", "--json"])

            self.assertEqual(rc, 0)
            payload = json.loads(out_buf.getvalue())
            self.assertTrue(payload["warnings"])
            self.assertIn("tomllib", " ".join(payload["warnings"]))
            self.assertIn("WARNING:", err_buf.getvalue())

    def test_dc16_toml_api_key_is_supported_and_masked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_plugin = root / "plugin"
            fake_home = root / "home"
            (fake_plugin / "config").mkdir(parents=True)
            fake_home.mkdir(parents=True)
            secret = "sk-toml-secret-987654xyz"
            (fake_plugin / "config" / "voice_config.toml").write_text(
                f'[engines.mimo_tts.options]\napi_key = "{secret}"\n',
                encoding="utf-8",
            )
            json_buf = io.StringIO()
            text_buf = io.StringIO()
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, _clean_voice_env(), clear=True),
            ):
                with redirect_stdout(json_buf):
                    rc1 = cli.main(["voice-config", "--json"])
                with redirect_stdout(text_buf):
                    rc2 = cli.main(["voice-config"])

            self.assertEqual(rc1, 0)
            self.assertEqual(rc2, 0)
            summary = json.loads(json_buf.getvalue())
            self.assertEqual(summary["provider"], "mimo_tts")
            self.assertTrue(summary["api_key_set"])
            self.assertEqual(summary["api_key_redacted"], "sk-***xyz")
            self.assertNotIn(secret, json_buf.getvalue())
            self.assertNotIn("987654", json_buf.getvalue())
            self.assertNotIn(secret, text_buf.getvalue())
            self.assertNotIn("987654", text_buf.getvalue())

    def test_pm12_example_configs_have_no_dead_keys(self) -> None:
        env_example = (PLUGIN_ROOT / "config" / "mimo_tts.env.example").read_text(encoding="utf-8")
        toml_example = (PLUGIN_ROOT / "config" / "voice_config.toml.example").read_text(encoding="utf-8")
        self.assertNotIn("TTS_PROVIDER", env_example)
        for dead_key in ("engine =", "audio_format =", "default_voice ="):
            self.assertNotIn(dead_key, toml_example)


class ValidationPitchAndAtmepoTests(unittest.TestCase):
    def test_pm15_invalid_rate_and_timeout_raise_clear_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_plugin = root / "plugin"
            fake_home = root / "home"
            (fake_plugin / "config").mkdir(parents=True)
            fake_home.mkdir(parents=True)
            (fake_plugin / "config" / "voice_config.toml").write_text(
                '[default]\nrate = "fast"\n',
                encoding="utf-8",
            )
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, _clean_voice_env(), clear=True),
            ):
                with self.assertRaises(ValueError) as ctx:
                    voice_and_timeline.resolve_voice_config()
            self.assertIn("rate", str(ctx.exception).lower())

            # rate=0 in narration_beats.json rejected by build-audio --dry-run
            proj = _make_voice_project(root / "proj", extra_beats_meta={"voiceRate": 0})
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", root / "empty_plugin"),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, _clean_voice_env(), clear=True),
            ):
                with self.assertRaises(ValueError) as ctx2:
                    voice_and_timeline.build_audio_timeline(proj, dry_run=True)
            self.assertIn("rate", str(ctx2.exception).lower())

            # Bad timeout in TOML
            (fake_plugin / "config" / "voice_config.toml").write_text(
                '[engines.mimo_tts.options]\ntimeout = "never"\n',
                encoding="utf-8",
            )
            with (
                mock.patch.object(voice_and_timeline, "PLUGIN_ROOT", fake_plugin),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.dict(os.environ, _clean_voice_env(), clear=True),
            ):
                with self.assertRaises(ValueError) as ctx3:
                    voice_and_timeline.resolve_voice_config()
            self.assertIn("timeout", str(ctx3.exception).lower())

    def test_pm15_atempo_chaining_keeps_filters_within_bounds(self) -> None:
        self.assertEqual(voice_and_timeline._build_atempo_filters(1.2), ["atempo=1.200"])
        self.assertEqual(voice_and_timeline._build_atempo_filters(4.0), ["atempo=2.0", "atempo=2.000"])
        self.assertEqual(voice_and_timeline._build_atempo_filters(0.25), ["atempo=0.5", "atempo=0.500"])

    def test_pm6_and_pm21_edge_tts_precheck_stderr_and_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_mp3 = Path(tmp) / "out.mp3"
            with (
                mock.patch.object(voice_and_timeline.shutil, "which", return_value=None),
                mock.patch.object(voice_and_timeline.importlib.util, "find_spec", return_value=None),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    voice_and_timeline._synthesize_edge_raw("测试", "白桦", out_mp3)
            self.assertIn("pip install edge-tts", str(ctx.exception))

            err = subprocess.CalledProcessError(1, ["edge-tts"], output="", stderr="socket boom")
            with (
                mock.patch.object(voice_and_timeline.shutil, "which", return_value="/usr/bin/edge-tts"),
                mock.patch.object(voice_and_timeline.subprocess, "run", side_effect=err),
            ):
                with self.assertRaises(RuntimeError) as ctx2:
                    voice_and_timeline._synthesize_edge_raw("测试", "白桦", out_mp3)
            self.assertIn("socket boom", str(ctx2.exception))

            seen_cmds: list[list[str]] = []

            def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                seen_cmds.append(cmd)
                self.assertEqual(kwargs.get("timeout"), 120)
                self.assertEqual(kwargs.get("encoding"), "utf-8")
                self.assertEqual(kwargs.get("errors"), "replace")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            pitch_spec = voice_and_timeline._parse_pitch("1.15", "test")
            with (
                mock.patch.object(voice_and_timeline.shutil, "which", return_value="/usr/bin/edge-tts"),
                mock.patch.object(voice_and_timeline.subprocess, "run", side_effect=fake_run),
            ):
                voice_and_timeline._synthesize_edge_raw("-测试文本", "白桦", out_mp3, pitch_spec=pitch_spec)

            self.assertEqual(len(seen_cmds), 1)
            self.assertIn("--text=-测试文本", seen_cmds[0])
            self.assertIn("--pitch=+15Hz", seen_cmds[0])

    def test_pm12_mimo_pitch_shift_via_ffmpeg_keeps_duration_accurate(self) -> None:
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("ffmpeg/ffprobe unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            beats_dir = root / "beats"
            cache_dir.mkdir()
            beats_dir.mkdir()
            raw_mp3 = root / "raw.mp3"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=2.0:sample_rate=24000",
                    "-c:a",
                    "libmp3lame",
                    str(raw_mp3),
                ],
                check=True,
                capture_output=True,
            )
            raw_bytes = raw_mp3.read_bytes()
            beat = {"id": "b0", "narration": "音高测试文本"}
            with mock.patch.object(voice_and_timeline, "_synthesize_mimo_raw", return_value=raw_bytes):
                out_file, hit = voice_and_timeline._materialize_beat_audio(
                    beat,
                    provider="mimo_tts",
                    voice_name="白桦",
                    voice_rate=1.25,
                    voice_pitch="1.2",
                    cfg={"api_key": "sk-test-12345678", "model": "m1", "api_url": "https://api.example/v1"},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )
            self.assertFalse(hit)
            dur_ms = voice_and_timeline._probe_duration_ms(out_file)
            # 2000ms / 1.25 = 1600ms (with mp3 frame rounding tolerance)
            self.assertAlmostEqual(dur_ms, 1600, delta=60)


class CacheEvictionCopyAndHttpTests(unittest.TestCase):
    def test_pm5_cache_meta_mismatch_invalidates_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            beats_dir = root / "beats"
            beat = {"id": "b0", "narration": "同一段文本"}
            synth_calls: list[str] = []

            def fake_mimo(text: str, voice_name: str, cfg: dict, bid: str) -> bytes:
                synth_calls.append(cfg["model"])
                return b"ID3" + b"\x00" * 2048

            with mock.patch.object(voice_and_timeline, "_synthesize_mimo_raw", side_effect=fake_mimo):
                out1, hit1 = voice_and_timeline._materialize_beat_audio(
                    beat,
                    provider="mimo_tts",
                    voice_name="白桦",
                    voice_rate=1.0,
                    voice_pitch="1.0",
                    cfg={"api_key": "sk-1", "model": "model-A", "api_url": "https://a.example/v1"},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )
                # Same text/voice/rate/pitch, different model -> MUST miss even with out_file present
                out2, hit2 = voice_and_timeline._materialize_beat_audio(
                    beat,
                    provider="mimo_tts",
                    voice_name="白桦",
                    voice_rate=1.0,
                    voice_pitch="1.0",
                    cfg={"api_key": "sk-1", "model": "model-B", "api_url": "https://a.example/v1"},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )
                # Same model-B again -> hits
                _, hit3 = voice_and_timeline._materialize_beat_audio(
                    beat,
                    provider="mimo_tts",
                    voice_name="白桦",
                    voice_rate=1.0,
                    voice_pitch="1.0",
                    cfg={"api_key": "sk-1", "model": "model-B", "api_url": "https://a.example/v1"},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )

            self.assertEqual(out1, out2)
            self.assertFalse(hit1)
            self.assertFalse(hit2)
            self.assertTrue(hit3)
            self.assertEqual(synth_calls, ["model-A", "model-B"])

    def test_pm7_regex_eviction_preserves_prefixed_sibling_beats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            beats_dir = root / "beats"
            beats_dir.mkdir(parents=True)
            stale_a = beats_dir / "a_00000000.mp3"
            sibling_ax = beats_dir / "a_x_deadbeef.mp3"
            stale_a.write_bytes(b"OLD" + b"\x00" * 1500)
            sibling_ax.write_bytes(b"SIB" + b"\x00" * 1500)

            with (
                mock.patch.object(voice_and_timeline.shutil, "which", return_value="/usr/bin/edge-tts"),
                mock.patch.object(
                    voice_and_timeline,
                    "_synthesize_edge_raw",
                    side_effect=lambda t, v, p, pitch_spec=None: p.write_bytes(b"NEW" + b"\x00" * 1500),
                ),
            ):
                out_a, _ = voice_and_timeline._materialize_beat_audio(
                    {"id": "a", "narration": "文本"},
                    provider="edge_tts",
                    voice_name="zh-CN-YunxiNeural",
                    voice_rate=1.0,
                    voice_pitch="1.0",
                    cfg={"api_key": ""},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )

            self.assertTrue(out_a.exists())
            self.assertFalse(stale_a.exists())
            self.assertTrue(sibling_ax.exists())

            with self.assertRaises(ValueError):
                voice_and_timeline._materialize_beat_audio(
                    {"id": "../evil", "narration": "文本"},
                    provider="edge_tts",
                    voice_name="zh-CN-YunxiNeural",
                    voice_rate=1.0,
                    voice_pitch="1.0",
                    cfg={"api_key": ""},
                    tts_cache_dir=cache_dir,
                    audio_beats_dir=beats_dir,
                )

    def test_pm8_atomic_copy_leaves_no_partial_out_file_on_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            beats_dir = root / "beats"
            cache_dir.mkdir()
            beats_dir.mkdir()
            key = voice_and_timeline.compute_cache_key("edge_tts", "zh-CN-YunxiNeural", 1.0, "1.0", "文本")
            (cache_dir / f"{key}.mp3").write_bytes(b"ID3" + b"\x00" * 2048)

            def failing_copy(src: Path, dst: Path) -> None:
                Path(dst).write_bytes(b"PARTIAL")
                raise OSError("disk full")

            with mock.patch.object(voice_and_timeline.shutil, "copy2", side_effect=failing_copy):
                with self.assertRaises(OSError):
                    voice_and_timeline._materialize_beat_audio(
                        {"id": "b0", "narration": "文本"},
                        provider="edge_tts",
                        voice_name="zh-CN-YunxiNeural",
                        voice_rate=1.0,
                        voice_pitch="1.0",
                        cfg={"api_key": ""},
                        tts_cache_dir=cache_dir,
                        audio_beats_dir=beats_dir,
                    )

            self.assertEqual(list(beats_dir.iterdir()), [])

    def test_pm11_mimo_http_retries_and_error_body_handling(self) -> None:
        cfg = {
            "api_url": "https://api.example/v1",
            "model": "m1",
            "api_key": "sk-secret-key",
            "retries": 2,
            "timeout": 15,
        }

        def _make_http_err(code: int, body: bytes, retry_after: str | None = None) -> urllib.error.HTTPError:
            hdrs = Message()
            if retry_after is not None:
                hdrs["Retry-After"] = retry_after
            return urllib.error.HTTPError(
                "https://api.example/v1/chat/completions",
                code,
                "Err",
                hdrs,
                io.BytesIO(body),
            )

        # 401: no retry, <=512B body surfaced
        long_body = b"X" * 700
        calls = 0

        def fake_401(req: object, timeout: int = 0) -> object:
            nonlocal calls
            calls += 1
            raise _make_http_err(401, long_body)

        with (
            mock.patch.object(voice_and_timeline.urllib.request, "urlopen", side_effect=fake_401),
            mock.patch.object(voice_and_timeline.time, "sleep") as sleep_mock,
        ):
            with self.assertRaises(RuntimeError) as ctx:
                voice_and_timeline._synthesize_mimo_raw("你好", "白桦", cfg, "b0")
        self.assertEqual(calls, 1)
        sleep_mock.assert_not_called()
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertLessEqual(str(ctx.exception).count("X"), 512)
        self.assertNotIn("sk-secret-key", str(ctx.exception))

        # 429 with Retry-After: retries + honours Retry-After
        calls = 0

        def fake_429(req: object, timeout: int = 0) -> object:
            nonlocal calls
            calls += 1
            raise _make_http_err(429, b"rate limited", retry_after="3")

        with (
            mock.patch.object(voice_and_timeline.urllib.request, "urlopen", side_effect=fake_429),
            mock.patch.object(voice_and_timeline.time, "sleep") as sleep_mock,
        ):
            with self.assertRaises(RuntimeError):
                voice_and_timeline._synthesize_mimo_raw("你好", "白桦", cfg, "b0")
        self.assertEqual(calls, 3)
        sleep_mock.assert_has_calls([mock.call(3.0), mock.call(3.0)])

        # 503: retries 3 times total
        calls = 0

        def fake_503(req: object, timeout: int = 0) -> object:
            nonlocal calls
            calls += 1
            raise _make_http_err(503, b"unavailable")

        with (
            mock.patch.object(voice_and_timeline.urllib.request, "urlopen", side_effect=fake_503),
            mock.patch.object(voice_and_timeline.time, "sleep"),
        ):
            with self.assertRaises(RuntimeError):
                voice_and_timeline._synthesize_mimo_raw("你好", "白桦", cfg, "b0")
        self.assertEqual(calls, 3)

        # Negative retries clamped to 0 (no "failed: None")
        calls = 0
        neg_cfg = dict(cfg, retries=-3)
        with mock.patch.object(voice_and_timeline.urllib.request, "urlopen", side_effect=fake_503):
            with self.assertRaises(RuntimeError) as ctx_neg:
                voice_and_timeline._synthesize_mimo_raw("你好", "白桦", neg_cfg, "b0")
        self.assertEqual(calls, 1)
        self.assertNotIn("None", str(ctx_neg.exception))

    def test_pm10_and_pm22_probe_errors_timeout_and_cjk_path(self) -> None:
        with mock.patch.object(voice_and_timeline.subprocess, "check_output", return_value="N/A\n"):
            with self.assertRaises(RuntimeError) as ctx:
                voice_and_timeline._probe_duration_ms(Path("/tmp/测试.mp3"))
        self.assertIn("N/A", str(ctx.exception))

        cmd = ["ffprobe", "/tmp/测试.mp3"]
        with mock.patch.object(
            voice_and_timeline.subprocess,
            "check_output",
            side_effect=subprocess.TimeoutExpired(cmd, 60),
        ):
            with self.assertRaises(subprocess.TimeoutExpired):
                voice_and_timeline._probe_duration_ms(Path("/tmp/测试.mp3"))

        # Check acoustic gate handles CJK path & uses utf-8/replace + timeout
        cjk_path = Path("/tmp/第二个信号/测试音频.mp3")
        seen_kwargs: dict = {}

        def fake_gate(c: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            seen_kwargs.update(kwargs)
            return subprocess.CompletedProcess(
                c, 0, "", "[Parsed_volumedetect] mean_volume: -18.5 dB\nmax_volume: -3.2 dB\n"
            )

        with mock.patch.object(voice_and_timeline.subprocess, "run", side_effect=fake_gate):
            mean_db, max_db = voice_and_timeline._check_acoustic_gate(cjk_path)
        self.assertEqual((mean_db, max_db), (-18.5, -3.2))
        self.assertEqual(seen_kwargs.get("encoding"), "utf-8")
        self.assertEqual(seen_kwargs.get("errors"), "replace")
        self.assertEqual(seen_kwargs.get("timeout"), 60)


class TimelineBuilderTests(unittest.TestCase):
    def test_pm4_frame_cursor_prevents_overlap_across_random_durations(self) -> None:
        rng = random.Random(42)
        beats = [
            {
                "id": f"b{i}",
                "act": "act0",
                "actIndex": 0,
                "chapterLabel": "01",
                "narration": "第一句没有阿拉伯数字。",
                "pauseAfterMs": 0 if i < 2 else rng.choice([0, 5, 17, 320]),
            }
            for i in range(12)
        ]
        # Start with exact PM-4 repro (1010ms, 1000ms @ pause 0), then random
        durations = [1010, 1000] + [rng.randint(250, 3500) for _ in range(10)]
        dur_by_name = {f"b{i}_00000000.mp3": d for i, d in enumerate(durations)}

        with tempfile.TemporaryDirectory() as tmp:
            proj = _make_voice_project(Path(tmp), beats=beats)

            def fake_mat(beat, *args, **kwargs):
                p = proj / "public" / "audio" / "beats" / f"{beat['id']}_00000000.mp3"
                p.write_bytes(b"ID3" + b"\x00" * 1500)
                return p, False

            with (
                mock.patch.object(voice_and_timeline, "_materialize_beat_audio", side_effect=fake_mat),
                mock.patch.object(voice_and_timeline, "_check_acoustic_gate", return_value=(-18.0, -3.0)),
                mock.patch.object(
                    voice_and_timeline,
                    "_probe_duration_ms",
                    side_effect=lambda p: dur_by_name[p.name],
                ),
            ):
                voice_and_timeline.build_audio_timeline(proj, workers=1)

            ts_text = (proj / "src" / "data" / "timeline.generated.ts").read_text(encoding="utf-8")
            marker = "export const TIMELINE_BEATS: readonly TimelineBeat[] = "
            start = ts_text.index(marker) + len(marker)
            end = ts_text.index(";\n\nexport const TIMELINE_CAPTIONS", start)
            parsed_beats = json.loads(ts_text[start:end])

            self.assertEqual(parsed_beats[0]["startFrame"], 0)
            self.assertEqual(parsed_beats[0]["endFrame"], 31)
            self.assertEqual(parsed_beats[1]["startFrame"], 31)
            for idx, b in enumerate(parsed_beats):
                self.assertGreaterEqual(b["endFrame"] - b["startFrame"], b["audioDurationFrames"])
                if idx > 0:
                    self.assertGreaterEqual(b["startFrame"], parsed_beats[idx - 1]["endFrame"])

    def test_pm9_pool_cancels_remaining_futures_on_failure(self) -> None:
        beats = [
            {
                "id": f"b{i}",
                "act": "act0",
                "actIndex": 0,
                "chapterLabel": "01",
                "narration": "第一句没有阿拉伯数字。",
                "pauseAfterMs": 320,
            }
            for i in range(6)
        ]
        calls = 0

        def fail_first(*args, **kwargs):
            nonlocal calls
            calls += 1
            raise RuntimeError("boom")

        with tempfile.TemporaryDirectory() as tmp:
            proj = _make_voice_project(Path(tmp), beats=beats)
            with mock.patch.object(voice_and_timeline, "_materialize_beat_audio", side_effect=fail_first):
                with self.assertRaises(RuntimeError):
                    voice_and_timeline.build_audio_timeline(proj, workers=1)
        self.assertLessEqual(calls, 2)

    def test_pm17_timeline_acts_derived_in_order_and_rejects_empty_or_undeclared(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Empty acts -> ValueError even in dry-run
            proj_empty = _make_voice_project(root / "empty", acts=[])
            with self.assertRaises(ValueError):
                voice_and_timeline.build_audio_timeline(proj_empty, dry_run=True)

            # Undeclared act in beat -> ValueError
            proj_bad = _make_voice_project(
                root / "bad",
                acts=[{"act": "act0", "actIndex": 0, "title": "序幕"}],
                beats=[
                    {
                        "id": "b0",
                        "act": "act99",
                        "actIndex": 0,
                        "narration": "第一句没有阿拉伯数字。",
                    }
                ],
            )
            with self.assertRaises(ValueError):
                voice_and_timeline.build_audio_timeline(proj_bad, dry_run=True)

            # Acts listed in reverse order in data.acts, but emitted in timeline beat order
            proj_order = _make_voice_project(
                root / "order",
                acts=[
                    {"act": "act1", "actIndex": 1, "title": "主体", "subtitle": "S1"},
                    {"act": "act0", "actIndex": 0, "title": "序幕", "subtitle": "S0"},
                ],
                beats=[
                    {
                        "id": "b0",
                        "act": "act0",
                        "actIndex": 0,
                        "chapterLabel": "01",
                        "narration": "第一句没有阿拉伯数字。",
                        "pauseAfterMs": 200,
                    },
                    {
                        "id": "b1",
                        "act": "act1",
                        "actIndex": 1,
                        "chapterLabel": "02",
                        "narration": "第二句也没有阿拉伯数字。",
                        "pauseAfterMs": 200,
                    },
                ],
            )

            def fake_mat(beat, *args, **kwargs):
                p = proj_order / "public" / "audio" / "beats" / f"{beat['id']}_00000000.mp3"
                p.write_bytes(b"ID3" + b"\x00" * 1500)
                return p, False

            with (
                mock.patch.object(voice_and_timeline, "_materialize_beat_audio", side_effect=fake_mat),
                mock.patch.object(voice_and_timeline, "_check_acoustic_gate", return_value=(-18.0, -3.0)),
                mock.patch.object(voice_and_timeline, "_probe_duration_ms", return_value=1000),
            ):
                voice_and_timeline.build_audio_timeline(proj_order, workers=1)

            ts_text = (proj_order / "src" / "data" / "timeline.generated.ts").read_text(encoding="utf-8")
            marker = "export const TIMELINE_ACTS: readonly TimelineAct[] = "
            start = ts_text.index(marker) + len(marker)
            end = ts_text.index(";\n\nexport const TIMELINE_BEATS", start)
            acts_out = json.loads(ts_text[start:end])
            self.assertEqual([a["act"] for a in acts_out], ["act0", "act1"])
            self.assertLess(acts_out[0]["startFrame"], acts_out[1]["startFrame"])
            self.assertEqual(acts_out[0]["endFrame"], acts_out[1]["startFrame"])

    def test_pm18_paired_atomic_write_leaves_captions_unchanged_if_ts_staging_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = _make_voice_project(Path(tmp))
            captions_path = proj / "public" / "captions" / "captions.json"
            timeline_path = proj / "src" / "data" / "timeline.generated.ts"
            captions_path.write_text('["PREVIOUS_CAPTIONS"]\n', encoding="utf-8")
            timeline_path.write_text("// PREVIOUS_TIMELINE\n", encoding="utf-8")

            def fake_mat(beat, *args, **kwargs):
                p = proj / "public" / "audio" / "beats" / f"{beat['id']}_00000000.mp3"
                p.write_bytes(b"ID3" + b"\x00" * 1500)
                return p, False

            real_mkstemp = tempfile.mkstemp
            call_idx = 0

            def fail_second_mkstemp(*args, **kwargs):
                nonlocal call_idx
                call_idx += 1
                if call_idx == 2:
                    raise OSError("simulated staging failure")
                return real_mkstemp(*args, **kwargs)

            with (
                mock.patch.object(voice_and_timeline, "_materialize_beat_audio", side_effect=fake_mat),
                mock.patch.object(voice_and_timeline, "_check_acoustic_gate", return_value=(-18.0, -3.0)),
                mock.patch.object(voice_and_timeline, "_probe_duration_ms", return_value=1000),
                mock.patch.object(voice_and_timeline.tempfile, "mkstemp", side_effect=fail_second_mkstemp),
            ):
                with self.assertRaises(OSError):
                    voice_and_timeline.build_audio_timeline(proj, workers=1)

            self.assertEqual(captions_path.read_text(encoding="utf-8"), '["PREVIOUS_CAPTIONS"]\n')
            self.assertEqual(timeline_path.read_text(encoding="utf-8"), "// PREVIOUS_TIMELINE\n")
            self.assertFalse(any(p.name.startswith(".captions.json.") for p in captions_path.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
