#!/usr/bin/env python3
"""Unit tests for WP-B: manifest_and_assets.py, cli.py, and content templates."""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "scripts"
SCAFFOLD_TIMELINE = (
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
import manifest_and_assets  # noqa: E402


def _make_png_bytes(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def _make_jpeg_bytes(width: int, height: int) -> bytes:
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof0_payload = struct.pack(">BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8" + app0 + b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload + b"\xff\xd9"


def _make_webp_vp8x_bytes(width: int, height: int) -> bytes:
    w_m1 = (width - 1).to_bytes(3, "little")
    h_m1 = (height - 1).to_bytes(3, "little")
    payload = b"\x00\x00\x00\x00" + w_m1 + h_m1
    riff_size = 4 + 8 + len(payload)
    return b"RIFF" + struct.pack("<I", riff_size) + b"WEBP" + b"VP8X" + struct.pack("<I", len(payload)) + payload


def _make_webp_vp8l_bytes(width: int, height: int) -> bytes:
    bits = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    payload = b"\x2f" + struct.pack("<I", bits)
    riff_size = 4 + 8 + len(payload)
    return b"RIFF" + struct.pack("<I", riff_size) + b"WEBP" + b"VP8L" + struct.pack("<I", len(payload)) + payload


class InitProjectAndManifestTests(unittest.TestCase):
    def test_sc8_and_sc14_manifest_alignment_and_starter_timeline_sync(self) -> None:
        scaffold_before = SCAFFOLD_TIMELINE.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "signal-proj"
            res = manifest_and_assets.init_project(
                proj,
                slug="signal-proj",
                title='他说"不"',
                work_title='《他说"不"》',
            )
            self.assertEqual(res["slug"], "signal-proj")

            # SC-7 / PC-9: valid JSON even with quotes in title/work_title
            pkg = json.loads((proj / "package.json").read_text(encoding="utf-8"))
            self.assertEqual(pkg["name"], "signal-proj")
            self.assertEqual(pkg["description"], '他说"不"')

            manifest = json.loads((proj / "content" / "project_manifest.json").read_text(encoding="utf-8"))
            # SC-8: keys aligned with default_manifest
            self.assertEqual(manifest["schema_version"], "1.0")
            self.assertEqual(manifest["slug"], "signal-proj")
            self.assertNotIn("project_slug", manifest)
            self.assertNotIn("project_title", manifest)
            self.assertEqual(manifest["canonical_work_title"], '《他说"不"》')
            self.assertEqual(manifest["subtitle_replacements"], [])
            self.assertEqual(manifest["voice"]["pitch"], "1.0")
            self.assertNotIn("fps", manifest["voice"])

            beats = json.loads((proj / "content" / "narration_beats.json").read_text(encoding="utf-8"))
            self.assertEqual(beats["title"], '他说"不"')

            # SC-14: destination timeline.generated.ts synced with narration_beats.json
            dest_ts = (proj / "src" / "data" / "timeline.generated.ts").read_text(encoding="utf-8")
            self.assertIn('他说\\"不\\"', dest_ts)
            self.assertIn("拆解《他说\\\"不\\\"》背后的完整真相", dest_ts)
            self.assertNotIn("拆解全案背后的完整真相", dest_ts)

        # Ensure scaffold source timeline.generated.ts was untouched
        self.assertEqual(SCAFFOLD_TIMELINE.read_text(encoding="utf-8"), scaffold_before)

    def test_pc23_strip_guillemets_and_cjk_dir_slug_and_nondict_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Title already wrapped in 《》 should not become 《《信号》》
            proj = tmp_path / "signal-wrap"
            res = manifest_and_assets.init_project(proj, slug="signal-wrap", title="《信号》")
            self.assertEqual(res["canonical_work_title"], "《信号》")

            # CJK directory name falls back to valid ASCII slug when --slug is omitted
            cjk_dir = tmp_path / "第二个信号"
            cjk_dir.mkdir()
            manifest_path = manifest_and_assets.init_manifest(cjk_dir, work_title="《第二个信号》")
            cjk_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(cjk_manifest["slug"], "my-explainer")

            # Explicit invalid slug raises ValueError
            with self.assertRaises(ValueError):
                manifest_and_assets.init_manifest(cjk_dir, slug="第二个信号")

            # Non-dict existing manifest raises ValueError when force=False
            bad_proj = tmp_path / "bad-manifest"
            (bad_proj / "content").mkdir(parents=True)
            (bad_proj / "content" / "project_manifest.json").write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                manifest_and_assets.init_manifest(bad_proj, force=False)

    def test_pc8_explicit_missing_manifest_raises(self) -> None:
        missing = Path("/tmp/definitely-does-not-exist-manifest-12345.json")
        with self.assertRaises(FileNotFoundError):
            manifest_and_assets.load_manifest(manifest_path=missing)

        rc = cli.main(["audit-beats", "--project", "/tmp", "--manifest", str(missing)])
        self.assertEqual(rc, 1)

    def test_sc18_force_skips_content_and_scenes_unless_force_all(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "force-proj"
            manifest_and_assets.init_project(proj, slug="force-proj", title="测试")

            beats_file = proj / "content" / "narration_beats.json"
            manifest_file = proj / "content" / "project_manifest.json"
            scene_file = proj / "src" / "components" / "scenes" / "Act0OpeningHook.tsx"
            theme_file = proj / "src" / "theme.ts"

            beats_file.write_text('{"custom": true}\n', encoding="utf-8")
            manifest_file.write_text('{"slug": "custom-keep"}\n', encoding="utf-8")
            scene_file.write_text("// custom scene\n", encoding="utf-8")
            theme_file.write_text("// stale theme\n", encoding="utf-8")

            res_force = manifest_and_assets.init_project(
                proj, slug="force-proj", title="新版", force=True
            )
            self.assertEqual(beats_file.read_text(encoding="utf-8"), '{"custom": true}\n')
            self.assertEqual(manifest_file.read_text(encoding="utf-8"), '{"slug": "custom-keep"}\n')
            self.assertEqual(scene_file.read_text(encoding="utf-8"), "// custom scene\n")
            self.assertIn("WHITELIST_ASSETS", theme_file.read_text(encoding="utf-8"))
            self.assertIn("content/narration_beats.json", res_force["skipped_files"])
            self.assertIn("src/components/scenes/Act0OpeningHook.tsx", res_force["skipped_files"])

            manifest_and_assets.init_project(
                proj, slug="force-proj", title="覆盖版", force=True, force_all=True
            )
            self.assertEqual(json.loads(beats_file.read_text(encoding="utf-8"))["title"], "覆盖版")
            self.assertEqual(json.loads(manifest_file.read_text(encoding="utf-8"))["slug"], "force-proj")
            self.assertNotEqual(scene_file.read_text(encoding="utf-8"), "// custom scene\n")


class PrepAssetsAndImagesTests(unittest.TestCase):
    def test_get_image_dimensions_png_jpeg_webp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            png_p = t / "a.png"
            jpg_p = t / "b.jpg"
            vp8x_p = t / "c.webp"
            vp8l_p = t / "d.webp"
            png_p.write_bytes(_make_png_bytes(640, 520))
            jpg_p.write_bytes(_make_jpeg_bytes(800, 600))
            vp8x_p.write_bytes(_make_webp_vp8x_bytes(1024, 768))
            vp8l_p.write_bytes(_make_webp_vp8l_bytes(512, 512))

            self.assertEqual(manifest_and_assets.get_image_dimensions(png_p), (640, 520))
            self.assertEqual(manifest_and_assets.get_image_dimensions(jpg_p), (800, 600))
            self.assertEqual(manifest_and_assets.get_image_dimensions(vp8x_p), (1024, 768))
            self.assertEqual(manifest_and_assets.get_image_dimensions(vp8l_p), (512, 512))

    def test_pc10_pc13_theme_whitelist_escaping_and_annotations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "theme-proj"
            (proj / "content").mkdir(parents=True)
            (proj / "src").mkdir(parents=True)
            (proj / "public" / "assets").mkdir(parents=True)
            (proj / "public" / "assets" / "it's.png").write_bytes(_make_png_bytes(600, 600))
            (proj / "public" / "assets" / "second.png").write_bytes(_make_png_bytes(600, 600))
            theme = proj / "src" / "theme.ts"
            theme.write_text(
                "export const WHITELIST_ASSETS: readonly string[] = ['old.png'];\n",
                encoding="utf-8",
            )

            res = manifest_and_assets.prep_assets(proj)
            self.assertTrue(res["theme_updated"])
            content = theme.read_text(encoding="utf-8")
            self.assertIn("readonly string[] =", content)
            self.assertIn('"it\'s.png",', content)
            self.assertIn('"second.png",', content)

            # Second pass preserves it's.png properly
            res2 = manifest_and_assets.prep_assets(proj)
            self.assertTrue(res2["theme_updated"])
            self.assertEqual(theme.read_text(encoding="utf-8").count("it's.png"), 1)

            # Missing theme.ts when src/ exists warns loudly
            theme.unlink()
            res3 = manifest_and_assets.prep_assets(proj)
            self.assertFalse(res3["theme_updated"])
            self.assertTrue(any("WHITELIST_ASSETS" in w for w in res3["warnings"]))

    def test_pc12_scan_mode_extension_filter_and_webp_size_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "scan-proj"
            (proj / "content").mkdir(parents=True)
            (proj / "src").mkdir(parents=True)
            (proj / "src" / "theme.ts").write_text("export const WHITELIST_ASSETS = [] as const;\n", encoding="utf-8")
            assets = proj / "public" / "assets"
            assets.mkdir(parents=True)
            (assets / "good.png").write_bytes(_make_png_bytes(600, 600))
            (assets / "icon.svg").write_text("<svg></svg>", encoding="utf-8")
            (assets / "notes.txt").write_text("ignore me", encoding="utf-8")
            (assets / "clip.mp4").write_bytes(b"mp4")

            res = manifest_and_assets.prep_assets(proj)
            self.assertEqual(res["whitelisted_assets"], ["good.png", "icon.svg"])
            self.assertEqual(res["skipped_non_images"], ["clip.mp4", "notes.txt"])
            self.assertTrue(any("notes.txt" in w for w in res["warnings"]))

            # Tiny webp must NOT skip the >=500px size check
            (assets / "tiny.webp").write_bytes(_make_webp_vp8x_bytes(100, 100))
            with self.assertRaises(ValueError):
                manifest_and_assets.prep_assets(proj)

    def test_pc11_pc23_recipe_temp_cleanup_relative_source_dir_and_type_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj = tmp_path / "recipe-proj"
            (proj / "content").mkdir(parents=True)
            (proj / "src").mkdir(parents=True)
            (proj / "src" / "theme.ts").write_text("export const WHITELIST_ASSETS = [] as const;\n", encoding="utf-8")

            recipe_dir = tmp_path / "external-recipes"
            src_dir = recipe_dir / "raw-imgs"
            src_dir.mkdir(parents=True)
            (src_dir / "src1.png").write_bytes(_make_png_bytes(800, 800))

            # Non-dict recipe item raises ValueError (not AttributeError)
            bad_recipe = recipe_dir / "bad.json"
            bad_recipe.write_text(json.dumps(["just-a-string"]), encoding="utf-8")
            with self.assertRaises(ValueError):
                manifest_and_assets.prep_assets(proj, recipe_path=bad_recipe)

            # Relative source_dir resolves against recipe_path.parent; failed size leaves no file in public/assets
            recipe = recipe_dir / "recipe.json"
            recipe.write_text(
                json.dumps(
                    {
                        "source_dir": "raw-imgs",
                        "assets": [{"src": "src1.png", "dst": "small.png"}],
                    }
                ),
                encoding="utf-8",
            )

            def fake_ffmpeg_small(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                Path(cmd[-1]).write_bytes(_make_png_bytes(100, 100))
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(manifest_and_assets.subprocess, "run", side_effect=fake_ffmpeg_small):
                with self.assertRaises(ValueError):
                    manifest_and_assets.prep_assets(proj, recipe_path=recipe)

            self.assertFalse((proj / "public" / "assets" / "small.png").exists())
            self.assertEqual(list((proj / "public" / "assets").iterdir()), [])

    def test_pc6_pc7_pc24_contact_sheet_best_effort_and_setsar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "sheet-proj"
            (proj / "content").mkdir(parents=True)
            (proj / "src").mkdir(parents=True)
            (proj / "src" / "theme.ts").write_text("export const WHITELIST_ASSETS = [] as const;\n", encoding="utf-8")
            assets = proj / "public" / "assets"
            assets.mkdir(parents=True)
            (assets / "a.png").write_bytes(_make_png_bytes(600, 600))
            (assets / "b.png").write_bytes(_make_png_bytes(600, 600))

            captured_cmds: list[list[str]] = []

            def fail_sheet(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                captured_cmds.append(cmd)
                raise subprocess.CalledProcessError(1, cmd, stderr="simulated ffmpeg failure")

            with mock.patch.object(manifest_and_assets.subprocess, "run", side_effect=fail_sheet):
                res = manifest_and_assets.prep_assets(proj, contact_sheet=True)

            # PC-6: whitelists still updated despite contact sheet failure
            self.assertEqual(res["whitelisted_assets"], ["a.png", "b.png"])
            self.assertIsNone(res["contact_sheet"])
            self.assertTrue(res["theme_updated"])
            manifest = json.loads((proj / "content" / "project_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["whitelisted_assets"], ["a.png", "b.png"])
            self.assertIn('"a.png",', (proj / "src" / "theme.ts").read_text(encoding="utf-8"))
            self.assertTrue(any("contact sheet" in w.lower() for w in res["warnings"]))

            # PC-7 & PC-24: concat filter_complex has setsar=1,format=rgb24 and no xstack
            self.assertEqual(len(captured_cmds), 1)
            fc = captured_cmds[0][captured_cmds[0].index("-filter_complex") + 1]
            self.assertIn(",setsar=1,format=rgb24", fc)
            self.assertNotIn("xstack", fc)


class WorkerToolsBundleTests(unittest.TestCase):
    def test_dc1_pm14_pc22_worker_tools_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj = tmp_path / "宿主 工程"
            proj.mkdir()
            manifest_and_assets.init_project(proj, slug="host-proj", title="宿主工程")

            emit_rc = cli.main(["emit-worker-tools", "--project", str(proj)])
            self.assertEqual(emit_rc, 0)
            wt = proj / "_worker_tools.py"
            self.assertTrue(wt.exists())

            clean_env = {
                k: v for k, v in os.environ.items() if k != "FILM_DEEP_EXPLAINER_ROOT"
            }

            # PM-14: voice-config points to plugin config dir via _EMBEDDED_PLUGIN_ROOT
            vc = subprocess.run(
                [sys.executable, str(wt), "voice-config", "--json"],
                cwd=str(proj),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(vc.returncode, 0, vc.stderr + vc.stdout)
            vc_json = json.loads(vc.stdout)
            checked = [s["path"] for s in vc_json["sources_checked"]]
            self.assertIn(str(PLUGIN_ROOT / "config" / "mimo_tts.env"), checked)

            # DC-1: init-project works from _worker_tools.py via derived SCAFFOLD_DIR
            child_proj = tmp_path / "child-proj"
            ip = subprocess.run(
                [
                    sys.executable,
                    str(wt),
                    "init-project",
                    "--dir",
                    str(child_proj),
                    "--slug",
                    "child-proj",
                    "--title",
                    "子工程",
                ],
                cwd=str(proj),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(ip.returncode, 0, ip.stderr + ip.stdout)
            self.assertTrue((child_proj / "package.json").exists())

            # audit-beats and lint-tsx work inside _worker_tools.py
            ab = subprocess.run(
                [sys.executable, str(wt), "audit-beats", "--project", str(child_proj), "--json"],
                cwd=str(proj),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(ab.returncode, 0, ab.stderr + ab.stdout)
            self.assertTrue(json.loads(ab.stdout)["ok"])

            lt = subprocess.run(
                [sys.executable, str(wt), "lint-tsx", "--project", str(child_proj), "--json"],
                cwd=str(proj),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(lt.returncode, 0, lt.stderr + lt.stdout)
            self.assertTrue(json.loads(lt.stdout)["ok"])

            # PC-22: emit-worker-tools works from inside _worker_tools.py
            wt2 = tmp_path / "wt2.py"
            ewt2 = subprocess.run(
                [sys.executable, str(wt), "emit-worker-tools", "--project", str(child_proj), "--out", str(wt2), "--json"],
                cwd=str(proj),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(ewt2.returncode, 0, ewt2.stderr + ewt2.stdout)
            self.assertTrue(wt2.exists())

            # FILM_DEEP_EXPLAINER_ROOT overrides _EMBEDDED_PLUGIN_ROOT
            fake_root = tmp_path / "override-plugin"
            (fake_root / "config").mkdir(parents=True)
            override_env = dict(clean_env, FILM_DEEP_EXPLAINER_ROOT=str(fake_root))
            vc_override = subprocess.run(
                [sys.executable, str(wt2), "voice-config", "--json"],
                cwd=str(proj),
                env=override_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(vc_override.returncode, 0, vc_override.stderr + vc_override.stdout)
            checked_override = [s["path"] for s in json.loads(vc_override.stdout)["sources_checked"]]
            self.assertIn(str((fake_root / "config" / "mimo_tts.env").resolve()), checked_override)

            # PC-22: emit-worker-tools errors are handled cleanly by cli.py try/except (rc == 1, no traceback)
            with mock.patch.object(cli, "emit_worker_tools", side_effect=FileNotFoundError("boom")):
                err_proc = cli.main(["emit-worker-tools", "--project", str(proj)])
            self.assertEqual(err_proc, 1)


if __name__ == "__main__":
    unittest.main()
