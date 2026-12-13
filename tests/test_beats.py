#!/usr/bin/env python3
"""Unit tests for beats_and_packaging.py (WP-C)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "scripts"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import beats_and_packaging  # noqa: E402
import cli  # noqa: E402


def _write_beats(root: Path, payload: object) -> Path:
    content_dir = root / "content"
    content_dir.mkdir(parents=True, exist_ok=True)
    beats_file = content_dir / "narration_beats.json"
    beats_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return beats_file


def _base_payload(**overrides: object) -> dict:
    data: dict = {
        "title": "测试工程",
        "voiceEngine": "mimo_tts",
        "voiceName": "白桦",
        "voiceRate": 1.2,
        "fps": 30,
        "acts": [{"act": "act0", "actIndex": 0, "title": "序幕"}],
        "beats": [
            {
                "id": "act0_b01",
                "act": "act0",
                "actIndex": 0,
                "narration": "二零零一年的一份档案揭开了全部真相。",
                "pauseAfterMs": 320,
            }
        ],
    }
    data.update(overrides)
    return data


class BeatsSchemaValidationTests(unittest.TestCase):
    def test_pc15_non_dict_json_root_returns_schema_error(self) -> None:
        for invalid_root in ([], ["x"], "hello", 123, None):
            with self.subTest(root=invalid_root):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp)
                    _write_beats(project, invalid_root)
                    res = beats_and_packaging.audit_beats(project)
                    self.assertFalse(res["ok"])
                    self.assertEqual(res["total_beats"], 0)
                    self.assertEqual(res["errors"][0]["layer"], "schema")
                    self.assertEqual(res["errors"][0]["rule"], "beats_root_object")

    def test_pc15_cli_non_dict_root_exits_1_without_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            _write_beats(project, [])
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["audit-beats", "--project", str(project), "--json"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["errors"][0]["rule"], "beats_root_object")

    def test_pc14_null_and_invalid_numeric_fields_produce_schema_errors(self) -> None:
        cases = [
            ("pauseAfterMs", None, "invalid_pause_after_ms"),
            ("pauseAfterMs", "fast", "invalid_pause_after_ms"),
            ("pauseAfterMs", True, "invalid_pause_after_ms"),
            ("pauseAfterMs", 12.5, "invalid_pause_after_ms"),
            ("actIndex", None, "invalid_act_index"),
            ("actIndex", "0", "invalid_act_index"),
            ("actIndex", False, "invalid_act_index"),
            ("actIndex", 1.5, "invalid_act_index"),
        ]
        for field, bad_val, expected_rule in cases:
            with self.subTest(field=field, bad_val=bad_val):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp)
                    beat = {
                        "id": "act0_b01",
                        "act": "act0",
                        "actIndex": 0,
                        "narration": "二零零一年的一份档案揭开了全部真相。",
                        "pauseAfterMs": 320,
                    }
                    beat[field] = bad_val
                    _write_beats(project, _base_payload(beats=[beat]))
                    res = beats_and_packaging.audit_beats(project)
                    self.assertFalse(res["ok"])
                    self.assertIn(expected_rule, {e["rule"] for e in res["errors"]})
                    self.assertTrue(all(e["layer"] == "schema" for e in res["errors"]))

    def test_pc14_invalid_act_level_act_index_and_voice_rate(self) -> None:
        for bad_rate in (None, "fast", "1.2", 0, -1.0, True):
            with self.subTest(voiceRate=bad_rate):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp)
                    payload = _base_payload(
                        voiceRate=bad_rate,
                        acts=[{"act": "act0", "actIndex": None, "title": "序幕"}],
                    )
                    _write_beats(project, payload)
                    res = beats_and_packaging.audit_beats(project)
                    self.assertFalse(res["ok"])
                    rules = {e["rule"] for e in res["errors"]}
                    self.assertIn("invalid_voice_rate", rules)
                    self.assertIn("invalid_act_index", rules)
                    self.assertGreater(res["voiceRate"], 0)

    def test_pm4_reject_negative_pause_allow_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            _write_beats(
                project,
                _base_payload(
                    beats=[
                        {
                            "id": "act0_b01",
                            "act": "act0",
                            "actIndex": 0,
                            "narration": "二零零一年的一份档案揭开了全部真相。",
                            "pauseAfterMs": 0,
                        }
                    ]
                ),
            )
            ok_res = beats_and_packaging.audit_beats(project)
            self.assertTrue(ok_res["ok"], ok_res["errors"])

            for neg in (-1, -320):
                _write_beats(
                    project,
                    _base_payload(
                        beats=[
                            {
                                "id": "act0_b01",
                                "act": "act0",
                                "actIndex": 0,
                                "narration": "二零零一年的一份档案揭开了全部真相。",
                                "pauseAfterMs": neg,
                            }
                        ]
                    ),
                )
                bad_res = beats_and_packaging.audit_beats(project)
                self.assertFalse(bad_res["ok"])
                self.assertIn("invalid_pause_after_ms", {e["rule"] for e in bad_res["errors"]})

    def test_pm7_beat_id_charset_validation(self) -> None:
        for valid_id in ("act0_b01", "Act-1_B2", "a"):
            with self.subTest(valid_id=valid_id):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp)
                    _write_beats(
                        project,
                        _base_payload(
                            beats=[
                                {
                                    "id": valid_id,
                                    "act": "act0",
                                    "actIndex": 0,
                                    "narration": "二零零一年的一份档案揭开了全部真相。",
                                }
                            ]
                        ),
                    )
                    res = beats_and_packaging.audit_beats(project)
                    self.assertTrue(res["ok"], res["errors"])

        for bad_id in ("../x", "a/b", "a[0]", "a b", "中文", "act0_b01 "):
            with self.subTest(bad_id=bad_id):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp)
                    _write_beats(
                        project,
                        _base_payload(
                            beats=[
                                {
                                    "id": bad_id,
                                    "act": "act0",
                                    "actIndex": 0,
                                    "narration": "二零零一年的一份档案揭开了全部真相。",
                                }
                            ]
                        ),
                    )
                    res = beats_and_packaging.audit_beats(project)
                    self.assertFalse(res["ok"])
                    self.assertIn("beat_id_format", {e["rule"] for e in res["errors"]})


class ColloquialYearAndPackagingTests(unittest.TestCase):
    def test_pc16_thousand_year_regex_avoids_duration_false_positives(self) -> None:
        should_pass = [
            "这座古城已经矗立了两千多年。",
            "一千年前的档案早已被封存。",
            "两千年后人们才重新发现这段历史。",
            "这在两千年间反复发生。",
            "两千年来从未改变。",
            "一千年以前这里是一片荒原。",
            "两千年之后终于重见天日。",
            "他当年用两千块钱买了一台车那年正好下雪。",
        ]
        should_fail = [
            "两千零一年发生了一起悬案。",
            "两千〇一年份的卷宗。",
            "两千年冬天那场风暴。",
            "两千零八年之后才公布。",
            "两千零二十四年出现反转。",
        ]

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            for text in should_pass:
                with self.subTest(should_pass=text):
                    _write_beats(
                        project,
                        _base_payload(
                            beats=[{"id": "b0", "act": "act0", "actIndex": 0, "narration": text}]
                        ),
                    )
                    res = beats_and_packaging.audit_beats(project)
                    self.assertTrue(res["ok"], f"False positive for {text!r}: {res['errors']}")

            for text in should_fail:
                with self.subTest(should_fail=text):
                    _write_beats(
                        project,
                        _base_payload(
                            beats=[{"id": "b0", "act": "act0", "actIndex": 0, "narration": text}]
                        ),
                    )
                    res = beats_and_packaging.audit_beats(project)
                    self.assertFalse(res["ok"], f"Expected failure for {text!r}")
                    self.assertIn(
                        "tts_no_colloquial_thousand_year",
                        {e["rule"] for e in res["errors"]},
                    )

    def test_pc24_curly_quotes_stripped_in_bigrams(self) -> None:
        self.assertEqual(
            beats_and_packaging._char_bigrams("“秘密”‘铁证’"),
            beats_and_packaging._char_bigrams("秘密铁证"),
        )
        res = beats_and_packaging.lint_packaging(
            title="“秘密”究竟是什么？为什么没人敢提",
            cover_text="“秘密”究竟",
        )
        self.assertFalse(res["ok"])
        self.assertIn("bigram_overlap", {e["rule"] for e in res["errors"]})
        self.assertEqual(res["bigram_overlap"], 1.0)

    def test_pc24_hook_signal_drops_broad_year_and_wan(self) -> None:
        for weak_title in ("那一年我们一起看过的剧", "一万个不想出门的理由"):
            with self.subTest(weak_title=weak_title):
                res = beats_and_packaging.lint_packaging(
                    title=weak_title,
                    cover_text="平静日常回忆",
                )
                self.assertFalse(res["ok"])
                self.assertIn("front_15_hook", {e["rule"] for e in res["errors"]})

        strong_res = beats_and_packaging.lint_packaging(
            title="为什么那一年改变了一切",
            cover_text="关键转折点",
        )
        self.assertTrue(strong_res["ok"], strong_res["errors"])

    def test_pc24_dry_run_cleanup_and_compat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            _write_beats(project, _base_payload())
            res = beats_and_packaging.audit_beats(project)
            self.assertNotIn("dry_run", res)
            res_compat = beats_and_packaging.audit_beats(project, dry_run=True)
            self.assertTrue(res_compat["ok"])
            self.assertNotIn("dry_run", res_compat)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["audit-beats", "--project", str(project), "--dry-run", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["ok"])
            self.assertNotIn("dry_run", payload)


if __name__ == "__main__":
    unittest.main()
