#!/usr/bin/env python3
"""Unit tests for WP-A fixes in tsx_and_data_linter.py (PC-1..5, PC-17..21, SC-9, SC-10)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "scripts"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import tsx_and_data_linter  # noqa: E402


def _make_project(
    root: Path,
    *,
    whitelisted: list[str] | None = None,
    forbidden: list[str] | None = None,
    theme_text: str | None = None,
    disk_assets: list[str] | None = None,
) -> Path:
    (root / "content").mkdir(parents=True, exist_ok=True)
    (root / "src" / "components" / "scenes").mkdir(parents=True, exist_ok=True)
    (root / "src" / "components" / "shared").mkdir(parents=True, exist_ok=True)
    (root / "src" / "data").mkdir(parents=True, exist_ok=True)
    (root / "public" / "assets").mkdir(parents=True, exist_ok=True)

    manifest = {
        "canonical_work_title": "《信号》",
        "allowed_work_titles": ["《信号》"],
        "whitelisted_assets": whitelisted if whitelisted is not None else [],
        "forbidden_assets": forbidden if forbidden is not None else [],
    }
    (root / "content" / "project_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if theme_text is None:
        items = ", ".join(json.dumps(x) for x in manifest["whitelisted_assets"])
        theme_text = f"export const WHITELIST_ASSETS = [{items}] as const;\n"
    (root / "src" / "theme.ts").write_text(theme_text, encoding="utf-8")

    for name in disk_assets or []:
        p = root / "public" / "assets" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"png")
    return root


class LexerAndHooksTests(unittest.TestCase):
    def test_pc1_template_literal_interpolate_is_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "components" / "scenes" / "TplScene.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "import { interpolate, useCurrentFrame } from 'remotion';\n"
                    "export const TplScene: React.FC = () => {\n"
                    "  const f = useCurrentFrame();\n"
                    "  const note = `transform: 'fake' ${interpolate(f, [0, 1], [0, 2])}`;\n"
                    "  return <div style={{ opacity: 1 }}>{note}</div>;\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            rules = [e["rule"] for e in res["errors"]]
            self.assertIn("unclamped_interpolate", rules)
            self.assertNotIn("forbidden_css_animation_prop", rules)

    def test_pc2_jsx_text_apostrophe_and_url_do_not_hide_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "components" / "scenes" / "JsxTextScene.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "import { interpolate, useCurrentFrame } from 'remotion';\n"
                    "export const JsxTextScene: React.FC = () => {\n"
                    "  const f = useCurrentFrame();\n"
                    "  return (\n"
                    "    <div>\n"
                    "      <p>Don't ignore transform: none {interpolate(f, [0, 1], [0, 10])}</p>\n"
                    "      <p>see http://x.com {interpolate(f, [0, 2], [0, 20])}</p>\n"
                    "    </div>\n"
                    "  );\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            unclamped = [e for e in res["errors"] if e["rule"] == "unclamped_interpolate"]
            self.assertEqual(len(unclamped), 2, res["errors"])
            css_errs = [e for e in res["errors"] if e["rule"] == "forbidden_css_animation_prop"]
            self.assertEqual(css_errs, [])

    def test_pc3_semicolonless_early_return_and_concise_arrow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "components" / "scenes" / "SemiLess1.tsx").write_text(
                (
                    "import React from 'react'\n"
                    "import { useCurrentFrame, useVideoConfig } from 'remotion'\n"
                    "export const SemiLess1: React.FC = () => {\n"
                    "  const f = useCurrentFrame()\n"
                    "  if (f < 0) return null\n"
                    "  const v = useVideoConfig()\n"
                    "  return <div>{v.width}</div>\n"
                    "}\n"
                ),
                encoding="utf-8",
            )
            (project / "src" / "components" / "scenes" / "SemiLess2.tsx").write_text(
                (
                    "import React from 'react'\n"
                    "import { useVideoConfig } from 'remotion'\n"
                    "export const SemiLess2: React.FC<{ xs: { id: string }[] }> = ({ xs }) => {\n"
                    "  const ids = xs.map((x) => x.id)\n"
                    "  if (!ids.length) { return null }\n"
                    "  const v = useVideoConfig()\n"
                    "  return <div>{v.width}</div>\n"
                    "}\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            hook_errs = [e for e in res["errors"] if e["rule"] == "hooks_after_early_return"]
            files_flagged = {e["file"] for e in hook_errs}
            self.assertEqual(
                files_flagged,
                {
                    "src/components/scenes/SemiLess1.tsx",
                    "src/components/scenes/SemiLess2.tsx",
                },
            )

    def test_pc4_nested_callback_return_inside_if_is_not_early_return(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "components" / "scenes" / "CallbackReturn.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "import { useCurrentFrame } from 'remotion';\n"
                    "export const CallbackReturn: React.FC<{ x: boolean; xs: number[] }> = ({ x, xs }) => {\n"
                    "  if (x) {\n"
                    "    xs.forEach((v) => { return; });\n"
                    "  }\n"
                    "  const f = useCurrentFrame();\n"
                    "  return <div>{f}</div>;\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            self.assertTrue(res["ok"], res["errors"])


class WhitelistAndAssetTests(unittest.TestCase):
    def test_pc5_three_way_whitelist_and_annotation_tolerance(self) -> None:
        # 1. Manifest-only fails with whitelist_out_of_sync + unwhitelisted_asset_ref
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(
                Path(tmp),
                whitelisted=["a.png"],
                theme_text="export const WHITELIST_ASSETS = [] as const;\n",
                disk_assets=["a.png"],
            )
            (project / "src" / "components" / "scenes" / "S.tsx").write_text(
                "import { staticFile } from 'remotion';\nexport const S = () => <img src={staticFile('assets/a.png')} />;\n",
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            rules = {e["rule"] for e in res["errors"]}
            self.assertFalse(res["ok"])
            self.assertIn("whitelist_out_of_sync", rules)
            self.assertIn("unwhitelisted_asset_ref", rules)

        # 2. Theme + manifest but missing on disk -> asset_missing_on_disk
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(
                Path(tmp),
                whitelisted=["a.png"],
                theme_text="export const WHITELIST_ASSETS = ['a.png'] as const;\n",
                disk_assets=[],
            )
            res = tsx_and_data_linter.lint_tsx(project)
            rules = {e["rule"] for e in res["errors"]}
            self.assertFalse(res["ok"])
            self.assertIn("asset_missing_on_disk", rules)

        # 3. Annotated WHITELIST_ASSETS + manifest + disk -> passes
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(
                Path(tmp),
                whitelisted=["a.png"],
                theme_text='export const WHITELIST_ASSETS: readonly string[] = ["a.png"] as const;\n',
                disk_assets=["a.png"],
            )
            (project / "src" / "components" / "scenes" / "S.tsx").write_text(
                (
                    "import { staticFile } from 'remotion';\n"
                    "export const S = () => (\n"
                    "  <>\n"
                    "    <img src={staticFile('/assets/a.png')} />\n"
                    "    <img src={staticFile(`assets/a.png`)} />\n"
                    "  </>\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            self.assertTrue(res["ok"], res["errors"])

        # 4. Quote-aware theme whitelist parsing (PC-10 cross-check: "it's.png")
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(
                Path(tmp),
                whitelisted=["it's.png", 'say"hi".png'],
                theme_text=(
                    'export const WHITELIST_ASSETS = [\n'
                    '  "it\'s.png",\n'
                    '  \'say"hi".png\',\n'
                    '] as const;\n'
                ),
                disk_assets=["it's.png", 'say"hi".png'],
            )
            (project / "src" / "components" / "scenes" / "S.tsx").write_text(
                (
                    "import { staticFile } from 'remotion';\n"
                    "export const S = () => (\n"
                    "  <>\n"
                    "    <img src={staticFile(\"assets/it's.png\")} />\n"
                    "    <img src={staticFile('assets/say\"hi\".png')} />\n"
                    "  </>\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            self.assertTrue(res["ok"], res["errors"])

    def test_pc19_sc10_staticfile_variants_dynamic_and_cast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(
                Path(tmp),
                whitelisted=["ok.png"],
                disk_assets=["ok.png"],
            )
            # Allowed dynamic template inside ScrimBackdropImg.tsx
            (project / "src" / "components" / "shared" / "ScrimBackdropImg.tsx").write_text(
                (
                    "import { staticFile } from 'remotion';\n"
                    "import type { WhitelistAsset } from '../../theme';\n"
                    "export const ScrimBackdropImg = ({ asset }: { asset: WhitelistAsset }) => (\n"
                    "  <img src={staticFile(`assets/${asset}`)} />\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            # Disallowed variants in a regular scene
            (project / "src" / "components" / "scenes" / "BadAssets.tsx").write_text(
                (
                    "import { staticFile } from 'remotion';\n"
                    "import type { WhitelistAsset } from '../../theme';\n"
                    "export const BadAssets = ({ x }: { x: string }) => (\n"
                    "  <div>\n"
                    "    <img src={staticFile(`assets/bad1.png`)} />\n"
                    "    <img src={staticFile('/assets/bad2.png')} />\n"
                    "    <img src={staticFile(`assets/${x as any}`)} />\n"
                    "    <span>{'fake.png' as WhitelistAsset}</span>\n"
                    "  </div>\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            self.assertFalse(res["ok"])
            by_file = {}
            for err in res["errors"]:
                by_file.setdefault(err["file"], set()).add(err["rule"])
            self.assertNotIn("src/components/shared/ScrimBackdropImg.tsx", by_file)
            bad_rules = by_file.get("src/components/scenes/BadAssets.tsx", set())
            self.assertIn("unwhitelisted_asset_ref", bad_rules)
            self.assertIn("dynamic_asset_ref", bad_rules)
            self.assertIn("unsafe_whitelist_cast", bad_rules)


class CssAndScaleRulesTests(unittest.TestCase):
    def test_pc18_style_objects_quoted_keys_and_non_style_exclusions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "components" / "scenes" / "CssClean.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "type P = { transform: string; transition: string };\n"
                    "interface Q { transform: number }\n"
                    "export const CssClean: React.FC<{ flag: boolean; transform: number; other: number }> = ({\n"
                    "  flag,\n"
                    "  transform,\n"
                    "  other,\n"
                    "}) => {\n"
                    "  const picked = flag ? transform : other;\n"
                    "  return <div style={{ background: 'transform: scale(1)' }}>{picked}</div>;\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            clean_res = tsx_and_data_linter.lint_tsx(project)
            self.assertTrue(clean_res["ok"], clean_res["errors"])

            (project / "src" / "components" / "scenes" / "CssBad.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "const boxStyle: React.CSSProperties = { 'transition': 'all 0.2s' };\n"
                    "export const CssBad: React.FC = () => (\n"
                    "  <div style={{ 'transform': 'scale(1)' }} data-s={boxStyle.transition} />\n"
                    ");\n"
                ),
                encoding="utf-8",
            )
            bad_res = tsx_and_data_linter.lint_tsx(project)
            css_errs = [e for e in bad_res["errors"] if e["rule"] == "forbidden_css_animation_prop"]
            self.assertEqual(len(css_errs), 2, bad_res["errors"])

    def test_sc9_scale_interpolate_perceptual_scale_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "components" / "scenes" / "ScaleWarn.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "import { interpolate, useCurrentFrame } from 'remotion';\n"
                    "export const ScaleWarn: React.FC = () => {\n"
                    "  const f = useCurrentFrame();\n"
                    "  return (\n"
                    "    <div\n"
                    "      style={{\n"
                    "        scale: interpolate(f, [0, 10], [1, 1.2], {\n"
                    "          extrapolateLeft: 'clamp',\n"
                    "          extrapolateRight: 'clamp',\n"
                    "        }),\n"
                    "      }}\n"
                    "    />\n"
                    "  );\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            res = tsx_and_data_linter.lint_tsx(project)
            self.assertTrue(res["ok"], res["errors"])
            warn_rules = {w["rule"] for w in res["warnings"]}
            self.assertIn("scale_missing_perceptual_scale", warn_rules)

            (project / "src" / "components" / "scenes" / "ScaleWarn.tsx").write_text(
                (
                    "import React from 'react';\n"
                    "import { interpolate, useCurrentFrame } from 'remotion';\n"
                    "export const ScaleWarn: React.FC = () => {\n"
                    "  const f = useCurrentFrame();\n"
                    "  return (\n"
                    "    <div\n"
                    "      style={{\n"
                    "        scale: interpolate(f, [0, 10], [1, 1.2], {\n"
                    "          extrapolateLeft: 'clamp',\n"
                    "          extrapolateRight: 'clamp',\n"
                    "          output: 'perceptual-scale',\n"
                    "        }),\n"
                    "      }}\n"
                    "    />\n"
                    "  );\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            res_ok = tsx_and_data_linter.lint_tsx(project)
            self.assertEqual(res_ok["warnings"], [])


class VerifyDataTests(unittest.TestCase):
    def test_pc17_tightened_magnitude_identifiers_and_string_prose_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            (project / "src" / "data" / "facts.ts").write_text(
                (
                    "export const TOTALS = {\n"
                    "  revenueBillionUsd: 1,\n"
                    "  amount_billion: 2,\n"
                    "  billions: 3,\n"
                    "  totalMillions: 4,\n"
                    "  \"quotedMillion\": 5,\n"
                    "  prose: '10 Billion views',\n"
                    "};\n"
                ),
                encoding="utf-8",
            )
            with mock.patch.object(tsx_and_data_linter, "_run_node_data_check", return_value=([], [])):
                res = tsx_and_data_linter.verify_data(project)
            self.assertFalse(res["ok"])
            msgs = "\n".join(e["message"] for e in res["errors"])
            for ident in (
                "revenueBillionUsd",
                "amount_billion",
                "billions",
                "totalMillions",
                "quotedMillion",
            ):
                self.assertIn(ident, msgs)
            self.assertNotIn("10 Billion views", msgs)

    def test_pc20_node_version_stderr_enum_hint_and_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(Path(tmp))
            ts_file = project / "src" / "data" / "facts.ts"
            ts_file.write_text("export const TOTALS = { ok: 1 };\n", encoding="utf-8")

            # 1. Node < 22.6 skips with warning
            with (
                mock.patch.object(tsx_and_data_linter.shutil, "which", return_value="/usr/bin/node"),
                mock.patch.object(tsx_and_data_linter, "_get_node_version", return_value=(20, 11, 0)),
            ):
                res_old = tsx_and_data_linter.verify_data(project)
            self.assertTrue(res_old["ok"], res_old["errors"])
            self.assertTrue(any("22.6" in w["message"] for w in res_old["warnings"]))

            # 2. ERR_MODULE_NOT_FOUND extracts Error line instead of trailing "Node.js v26.7.0"
            fake_stderr = (
                "node:internal/modules/esm/resolve:272\n"
                "    throw new ERR_MODULE_NOT_FOUND(\n"
                "Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/x/missing.ts'\n"
                "    at finalizeResolution (node:internal/modules/esm/resolve:272:11)\n"
                "Node.js v26.7.0\n"
            )
            with (
                mock.patch.object(tsx_and_data_linter.shutil, "which", return_value="/usr/bin/node"),
                mock.patch.object(tsx_and_data_linter, "_get_node_version", return_value=(26, 7, 0)),
                mock.patch.object(
                    tsx_and_data_linter.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(["node"], 1, "", fake_stderr),
                ) as mock_run,
            ):
                res_err = tsx_and_data_linter.verify_data(project)
            self.assertFalse(res_err["ok"])
            self.assertEqual(mock_run.call_args.kwargs.get("timeout"), 60)
            err_msg = res_err["errors"][0]["message"]
            self.assertIn("ERR_MODULE_NOT_FOUND", err_msg)
            self.assertNotIn("Node.js v26.7.0", err_msg)

            # 3. TS enum gives --experimental-transform-types hint
            enum_stderr = (
                "SyntaxError [ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX]: TypeScript enum is not supported in strip-only mode\n"
                "Node.js v26.7.0\n"
            )
            with (
                mock.patch.object(tsx_and_data_linter.shutil, "which", return_value="/usr/bin/node"),
                mock.patch.object(tsx_and_data_linter, "_get_node_version", return_value=(26, 7, 0)),
                mock.patch.object(
                    tsx_and_data_linter.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(["node"], 1, "", enum_stderr),
                ),
            ):
                res_enum = tsx_and_data_linter.verify_data(project)
            self.assertFalse(res_enum["ok"])
            self.assertIn("--experimental-transform-types", res_enum["errors"][0]["message"])

            # 4. TimeoutExpired handled cleanly
            with (
                mock.patch.object(tsx_and_data_linter.shutil, "which", return_value="/usr/bin/node"),
                mock.patch.object(tsx_and_data_linter, "_get_node_version", return_value=(26, 7, 0)),
                mock.patch.object(
                    tsx_and_data_linter.subprocess,
                    "run",
                    side_effect=subprocess.TimeoutExpired(["node"], 60),
                ),
            ):
                res_to = tsx_and_data_linter.verify_data(project)
            self.assertFalse(res_to["ok"])
            self.assertIn("timed out", res_to["errors"][0]["message"])

    def test_pc21_missing_or_empty_src_data_warning_and_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            # Missing src/data entirely
            res_missing = tsx_and_data_linter.verify_data(project)
            self.assertTrue(res_missing["ok"])
            self.assertEqual(res_missing["checked_files"], [])
            self.assertTrue(len(res_missing["warnings"]) >= 1)
            self.assertEqual(res_missing["warnings"][0]["rule"], "no_data_files")

            res_strict = tsx_and_data_linter.verify_data(project, strict=True)
            self.assertFalse(res_strict["ok"])
            self.assertEqual(res_strict["errors"][0]["rule"], "no_data_files")


if __name__ == "__main__":
    unittest.main()
