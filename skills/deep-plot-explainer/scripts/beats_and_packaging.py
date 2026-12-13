#!/usr/bin/env python3
"""Packaging linter and two-layer (universal + manifest) beats auditor."""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from manifest_and_assets import PLACEHOLDER_WORK_TITLES, load_manifest

MAX_TITLE_CHARS = 40
MAX_COVER_CHARS = 15
MAX_BIGRAM_OVERLAP = 0.45
FRONT_HOOK_WINDOW = 15

SLOW_OPENERS = (
    "大家好",
    "欢迎收看",
    "欢迎来到",
    "今天我们来聊",
    "今天我们聊",
    "哈喽大家好",
    "本期视频",
)

PACKAGING_SLOW_PREFIXES = (
    "大家好",
    "欢迎收看",
    "欢迎来到",
    "今天我们来",
    "本期视频",
    "浅谈",
    "聊聊",
)

HOOK_SIGNAL_RE = re.compile(
    r"(?:\d|[？！?!：:《》]|为什么|为何|居然|竟然|真身|真相|背后|隐藏|细思极恐|"
    r"漏洞|拆穿|骗局|铁证|反转|秘密|危机|崩盘|暴跌|暴涨|亿|倍|死|杀|案|谜|谁|到底)"
)

PUNCT_STRIP_RE = re.compile(r"[\s，。；！？、：:,.!?《》「」『』\"'“”‘’—\-()（）]+")
DIGIT_RUN_RE = re.compile(r"\d+")
COLLOQUIAL_THOUSAND_YEAR_RE = re.compile(
    r"[一两二]千(?:零?[零〇一二三四五六七八九十]{1,3}年|年(?![前后间来]|以[前后来]|之[前后间]))"
)
BEAT_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
WORK_TITLE_RE = re.compile(r"《([^》]+)》")

_DIGIT_TO_CN = str.maketrans("0123456789", "零一二三四五六七八九")


def _suggest_tts_number(num_str: str) -> str:
    """Suggest spoken Chinese reading for an Arabic digit run (especially 4-digit years)."""
    if len(num_str) == 4 and num_str.startswith(("19", "20")):
        return num_str.translate(_DIGIT_TO_CN)
    return f"汉字读法（如年份逐字读：{num_str.translate(_DIGIT_TO_CN)}）"


def _char_bigrams(text: str) -> Set[str]:
    cleaned = PUNCT_STRIP_RE.sub("", text.strip())
    if len(cleaned) < 2:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + 2] for i in range(len(cleaned) - 1)}


def check_manifest_text_rules(
    text: str,
    manifest: Dict[str, Any],
    location: str,
) -> List[Dict[str, Any]]:
    """Apply Layer B declarative project_manifest.json rules to *text*.

    Shared between audit-beats and lint-tsx so copywriting and JSX stay locked.
    """
    issues: List[Dict[str, Any]] = []
    if not manifest or not text:
        return issues

    def _add(rule: str, message: str, snippet: str = "") -> None:
        issues.append(
            {
                "layer": "B",
                "rule": rule,
                "location": location,
                "message": message,
                "snippet": snippet,
            }
        )

    for term in manifest.get("forbidden_terms") or []:
        t = str(term).strip()
        if t and t in text:
            _add("forbidden_terms", f"Forbidden term '{t}' found in {location}.", t)

    for topic in manifest.get("excluded_topics") or []:
        tp = str(topic).strip()
        if tp and tp in text:
            _add("excluded_topics", f"Excluded topic '{tp}' found in {location}.", tp)

    canonical_title = str(manifest.get("canonical_work_title") or "").strip()
    allowed_raw = [str(x).strip() for x in (manifest.get("allowed_work_titles") or []) if str(x).strip()]
    allowed_set = {x for x in allowed_raw if x not in PLACEHOLDER_WORK_TITLES}
    if canonical_title and canonical_title not in PLACEHOLDER_WORK_TITLES:
        allowed_set.add(canonical_title)

    if allowed_set:
        # Normalize inner names so both 《作品名》 and 作品名 match cleanly
        allowed_inner = {t[1:-1] if t.startswith("《") and t.endswith("》") else t for t in allowed_set}
        for match in WORK_TITLE_RE.finditer(text):
            inner = match.group(1).strip()
            wrapped = f"《{inner}》"
            if wrapped not in allowed_set and inner not in allowed_inner:
                _add(
                    "allowed_work_titles",
                    f"Off-manifest work title '{wrapped}' in {location} (allowed: {sorted(allowed_set)}).",
                    wrapped,
                )

    unified = manifest.get("unified_tokens") or {}
    unified_pairs: List[Tuple[str, List[str]]] = []
    if isinstance(unified, dict):
        for key, val in unified.items():
            if isinstance(val, dict):
                canonical = str(val.get("canonical") or key).strip()
                variants = [str(v).strip() for v in (val.get("rejected") or val.get("variants") or [])]
            elif isinstance(val, list):
                canonical = str(key).strip()
                variants = [str(v).strip() for v in val]
            else:
                continue
            unified_pairs.append((canonical, variants))
    elif isinstance(unified, list):
        for item in unified:
            if not isinstance(item, dict):
                continue
            canonical = str(item.get("canonical") or "").strip()
            variants = [str(v).strip() for v in (item.get("rejected") or item.get("variants") or [])]
            if canonical or variants:
                unified_pairs.append((canonical, variants))

    for canonical, variants in unified_pairs:
        for variant in variants:
            if not variant or variant == canonical:
                continue
            for m in re.finditer(re.escape(variant), text):
                if canonical and variant in canonical:
                    c_start = m.start() - canonical.find(variant)
                    if c_start >= 0 and text[c_start : c_start + len(canonical)] == canonical:
                        continue
                _add(
                    "unified_tokens",
                    f"Non-unified token '{variant}' in {location}; use canonical '{canonical}'.",
                    variant,
                )
                break

    replacements = manifest.get("canonical_term_replacements") or {}
    if isinstance(replacements, dict):
        for wrong, right in replacements.items():
            w = str(wrong).strip()
            r = str(right).strip()
            if w and w != r and w in text:
                _add(
                    "canonical_term_replacements",
                    f"Non-canonical term '{w}' in {location}; replace with '{r}'.",
                    w,
                )

    qual_rules = manifest.get("institution_qualifier_rules") or []
    if isinstance(qual_rules, list):
        for rule in qual_rules:
            if not isinstance(rule, dict):
                continue
            bare = str(rule.get("bare") or rule.get("term") or rule.get("pattern") or "").strip()
            if not bare:
                continue
            prefixes: List[str] = []
            if rule.get("required_prefix"):
                prefixes.append(str(rule["required_prefix"]).strip())
            for p in rule.get("allowed_prefixes") or rule.get("required_prefixes") or []:
                prefixes.append(str(p).strip())
            qualified = str(rule.get("qualified") or "").strip()
            if qualified and qualified.endswith(bare):
                derived = qualified[: -len(bare)]
                if derived and derived not in prefixes:
                    prefixes.append(derived)
            prefixes = [p for p in prefixes if p]
            if not prefixes:
                continue
            for m in re.finditer(re.escape(bare), text):
                before = text[max(0, m.start() - 24) : m.start()]
                if not any(before.endswith(p) for p in prefixes):
                    hint = qualified or f"{prefixes[0]}{bare}"
                    _add(
                        "institution_qualifier_rules",
                        f"Unqualified institution '{bare}' in {location}; expected prefix {prefixes} (e.g. '{hint}').",
                        bare,
                    )

    return issues


def lint_packaging(
    title: str,
    cover_text: str,
    manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate title length, front-15-char hook, cover length, bigram overlap, and manifest rules."""
    clean_title = title.strip()
    clean_cover = cover_text.strip()
    errors: List[Dict[str, Any]] = []

    if not clean_title:
        errors.append({"rule": "title_non_empty", "message": "Title cannot be empty."})
    elif len(clean_title) > MAX_TITLE_CHARS:
        errors.append(
            {
                "rule": "title_max_chars",
                "message": f"Title length {len(clean_title)} exceeds {MAX_TITLE_CHARS} chars.",
            }
        )

    front = clean_title[:FRONT_HOOK_WINDOW]
    if clean_title:
        if any(front.startswith(p) for p in PACKAGING_SLOW_PREFIXES):
            errors.append(
                {
                    "rule": "front_15_hook",
                    "message": f"Title starts with slow generic prefix in first {FRONT_HOOK_WINDOW} chars: '{front}'.",
                }
            )
        elif not HOOK_SIGNAL_RE.search(front):
            errors.append(
                {
                    "rule": "front_15_hook",
                    "message": (
                        f"First {FRONT_HOOK_WINDOW} chars of title ('{front}') lack a clear hook "
                        "(number, question, suspense, or conflict signal)."
                    ),
                }
            )

    if not clean_cover:
        errors.append({"rule": "cover_non_empty", "message": "Cover text cannot be empty."})
    elif len(clean_cover) > MAX_COVER_CHARS:
        errors.append(
            {
                "rule": "cover_max_chars",
                "message": f"Cover text length {len(clean_cover)} exceeds {MAX_COVER_CHARS} chars.",
            }
        )

    b_title = _char_bigrams(clean_title)
    b_cover = _char_bigrams(clean_cover)
    overlap_ratio = 0.0
    shared_bigrams: List[str] = []
    if b_title and b_cover:
        inter = b_title & b_cover
        shared_bigrams = sorted(inter)
        overlap_ratio = len(inter) / min(len(b_title), len(b_cover))
        if overlap_ratio > MAX_BIGRAM_OVERLAP:
            errors.append(
                {
                    "rule": "bigram_overlap",
                    "message": (
                        f"Title/cover bigram overlap {overlap_ratio:.1%} exceeds "
                        f"{MAX_BIGRAM_OVERLAP:.0%} limit (shared: {shared_bigrams})."
                    ),
                }
            )

    if manifest:
        errors.extend(check_manifest_text_rules(clean_title, manifest, "packaging.title"))
        errors.extend(check_manifest_text_rules(clean_cover, manifest, "packaging.cover_text"))

    return {
        "ok": len(errors) == 0,
        "title": clean_title,
        "title_chars": len(clean_title),
        "cover_text": clean_cover,
        "cover_chars": len(clean_cover),
        "bigram_overlap": round(overlap_ratio, 4),
        "shared_bigrams": shared_bigrams,
        "errors": errors,
    }


def _non_ws_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def _coerce_int(
    value: Any,
    default: int,
    field: str,
    location: str,
    errors: List[Dict[str, Any]],
    rule: str,
    min_value: Optional[int] = None,
) -> int:
    """Safely validate and coerce an integer schema field, recording a schema error on failure."""
    if isinstance(value, bool) or not isinstance(value, int):
        errors.append(
            {
                "layer": "schema",
                "rule": rule,
                "location": location,
                "message": f"Invalid {field} {value!r} at {location}; expected integer.",
            }
        )
        return default
    if min_value is not None and value < min_value:
        errors.append(
            {
                "layer": "schema",
                "rule": rule,
                "location": location,
                "message": f"Invalid {field} {value} at {location}; must be >= {min_value}.",
            }
        )
        return default
    return value


def _coerce_positive_float(
    value: Any,
    default: float,
    field: str,
    location: str,
    errors: List[Dict[str, Any]],
    rule: str,
) -> float:
    """Safely validate a positive finite number schema field, recording a schema error on failure."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(
            {
                "layer": "schema",
                "rule": rule,
                "location": location,
                "message": f"Invalid {field} {value!r} at {location}; expected positive number.",
            }
        )
        return default
    fval = float(value)
    if not math.isfinite(fval) or fval <= 0:
        errors.append(
            {
                "layer": "schema",
                "rule": rule,
                "location": location,
                "message": f"Invalid {field} {value!r} at {location}; must be a finite number > 0.",
            }
        )
        return default
    return fval


def audit_beats(
    project_dir: Path,
    beats_path: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Run schema, Layer A universal TTS/hook checks, and Layer B manifest checks on narration_beats.json."""
    del dry_run  # Unused compatibility parameter; audit_beats never performs TTS synthesis.
    resolved_beats = beats_path or (project_dir / "content" / "narration_beats.json")
    if not resolved_beats.exists():
        raise FileNotFoundError(f"Beats file not found: {resolved_beats}")

    data = json.loads(resolved_beats.read_text(encoding="utf-8"))
    manifest, resolved_manifest = load_manifest(project_dir=project_dir, manifest_path=manifest_path)

    errors: List[Dict[str, Any]] = []
    if not isinstance(data, dict):
        errors.append(
            {
                "layer": "schema",
                "rule": "beats_root_object",
                "location": "root",
                "message": f"narration_beats.json root must be a JSON object, got {type(data).__name__}.",
            }
        )
        return {
            "ok": False,
            "beats_path": str(resolved_beats),
            "manifest_path": str(resolved_manifest) if resolved_manifest else None,
            "title": "",
            "voiceEngine": "mimo_tts",
            "voiceName": "白桦",
            "voiceRate": 1.2,
            "total_beats": 0,
            "total_chars": 0,
            "estimated_seconds": 0.0,
            "estimated_minutes": 0.0,
            "per_act": [],
            "errors": errors,
        }

    beats = data.get("beats")
    if not isinstance(beats, list) or not beats:
        errors.append({"layer": "schema", "rule": "beats_non_empty", "location": "beats", "message": "No beats found in narration_beats.json."})
        beats = []

    raw_acts = data.get("acts")
    acts: List[Any] = []
    if raw_acts is None:
        acts = []
    elif not isinstance(raw_acts, list):
        errors.append(
            {
                "layer": "schema",
                "rule": "acts_list",
                "location": "acts",
                "message": f"'acts' must be a list, got {type(raw_acts).__name__}.",
            }
        )
    else:
        acts = raw_acts

    act_stats: Dict[str, Dict[str, Any]] = {}
    for act_idx, act in enumerate(acts):
        if not isinstance(act, dict):
            errors.append(
                {
                    "layer": "schema",
                    "rule": "act_object",
                    "location": f"acts[{act_idx}]",
                    "message": "Act entry must be an object.",
                }
            )
            continue
        act_name = str(act.get("act") or "").strip()
        if not act_name:
            continue
        if "actIndex" in act:
            act_index = _coerce_int(
                act["actIndex"],
                default=len(act_stats),
                field="actIndex",
                location=act_name,
                errors=errors,
                rule="invalid_act_index",
            )
        else:
            act_index = len(act_stats)
        act_stats[act_name] = {
            "actIndex": act_index,
            "title": str(act.get("title", "")),
            "beats": 0,
            "chars": 0,
            "pauseMs": 0,
        }

    seen_ids: Set[str] = set()
    total_chars = 0
    forbidden_assets = set(str(x).strip() for x in (manifest.get("forbidden_assets") or []) if str(x).strip())
    whitelisted_assets = set(str(x).strip() for x in (manifest.get("whitelisted_assets") or []) if str(x).strip())

    allow_global_greeting = bool(data.get("allow_greeting", False))

    for idx, beat in enumerate(beats):
        if not isinstance(beat, dict):
            errors.append({"layer": "schema", "rule": "beat_object", "location": f"beats[{idx}]", "message": "Beat entry must be an object."})
            continue
        raw_id = beat.get("id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            errors.append({"layer": "schema", "rule": "beat_id", "location": f"beats[{idx}]", "message": "Missing beat id."})
            bid = f"beats[{idx}]"
        else:
            bid = raw_id
            if not BEAT_ID_RE.match(bid):
                errors.append(
                    {
                        "layer": "schema",
                        "rule": "beat_id_format",
                        "location": bid,
                        "message": f"Invalid beat id {bid!r}; must match ^[A-Za-z0-9_-]+$.",
                    }
                )
            if bid in seen_ids:
                errors.append({"layer": "schema", "rule": "unique_beat_id", "location": bid, "message": f"Duplicate beat id: {bid}."})
        seen_ids.add(bid)

        act_id = str(beat.get("act") or "").strip()
        if not act_id:
            errors.append({"layer": "schema", "rule": "beat_act", "location": bid, "message": f"Beat {bid} missing 'act'."})

        if "pauseAfterMs" in beat:
            pause_ms = _coerce_int(
                beat["pauseAfterMs"],
                default=320,
                field="pauseAfterMs",
                location=bid,
                errors=errors,
                rule="invalid_pause_after_ms",
                min_value=0,
            )
        else:
            pause_ms = 320

        beat_act_index: Optional[int] = None
        if "actIndex" in beat:
            beat_act_index = _coerce_int(
                beat["actIndex"],
                default=len(act_stats),
                field="actIndex",
                location=bid,
                errors=errors,
                rule="invalid_act_index",
            )

        text = str(beat.get("narration") or "").strip()
        if not text:
            errors.append({"layer": "schema", "rule": "beat_narration", "location": bid, "message": f"Empty narration for beat {bid}."})
            continue

        # Layer A: Beat 0 slow greeting opener check
        if idx == 0 and not (allow_global_greeting or bool(beat.get("allow_greeting", False))):
            for opener in SLOW_OPENERS:
                if opener in text[:24]:
                    errors.append(
                        {
                            "layer": "A",
                            "rule": "no_greeting_opener",
                            "location": bid,
                            "message": f"Beat 0 contains slow greeting opener '{opener}' (set allow_greeting: true if intentional).",
                            "snippet": opener,
                        }
                    )

        # Layer A: Spoken TTS Arabic digit check
        for m in DIGIT_RUN_RE.finditer(text):
            num_str = m.group(0)
            errors.append(
                {
                    "layer": "A",
                    "rule": "tts_no_arabic_digits",
                    "location": bid,
                    "message": f"Arabic digits '{num_str}' in TTS narration {bid}; convert to Chinese reading (suggestion: {_suggest_tts_number(num_str)}).",
                    "snippet": num_str,
                }
            )

        # Layer A: Colloquial thousand-year phrasing check
        for m in COLLOQUIAL_THOUSAND_YEAR_RE.finditer(text):
            phrase = m.group(0)
            errors.append(
                {
                    "layer": "A",
                    "rule": "tts_no_colloquial_thousand_year",
                    "location": bid,
                    "message": f"Colloquial year phrasing '{phrase}' in {bid}; read digit-by-digit instead (e.g. 二零零一年).",
                    "snippet": phrase,
                }
            )

        # Layer B: Declarative manifest text checks
        if manifest:
            errors.extend(check_manifest_text_rules(text, manifest, bid))
            # Check visualAsset / visualAssets against forbidden_assets & whitelisted_assets
            visual_refs: List[str] = []
            if beat.get("visualAsset"):
                visual_refs.append(str(beat["visualAsset"]).strip())
            if isinstance(beat.get("visualAssets"), list):
                visual_refs.extend(str(v).strip() for v in beat["visualAssets"] if str(v).strip())
            for asset_ref in visual_refs:
                asset_name = Path(asset_ref).name
                if asset_name in forbidden_assets or asset_ref in forbidden_assets:
                    errors.append(
                        {
                            "layer": "B",
                            "rule": "forbidden_assets",
                            "location": bid,
                            "message": f"Forbidden visualAsset '{asset_ref}' referenced in beat {bid}.",
                            "snippet": asset_ref,
                        }
                    )
                elif whitelisted_assets and asset_name not in whitelisted_assets and asset_ref not in whitelisted_assets:
                    errors.append(
                        {
                            "layer": "B",
                            "rule": "whitelisted_assets",
                            "location": bid,
                            "message": f"Unwhitelisted visualAsset '{asset_ref}' in beat {bid}.",
                            "snippet": asset_ref,
                        }
                    )

        chars = _non_ws_len(text)
        total_chars += chars
        act_key = act_id or "unknown"
        if act_key not in act_stats:
            act_stats[act_key] = {
                "actIndex": beat_act_index if beat_act_index is not None else len(act_stats),
                "title": str(beat.get("chapterLabel") or act_id),
                "beats": 0,
                "chars": 0,
                "pauseMs": 0,
            }
        st = act_stats[act_key]
        st["beats"] += 1
        st["chars"] += chars
        st["pauseMs"] += pause_ms

    if "voiceRate" in data:
        voice_rate = _coerce_positive_float(
            data["voiceRate"],
            default=1.2,
            field="voiceRate",
            location="voiceRate",
            errors=errors,
            rule="invalid_voice_rate",
        )
    else:
        voice_rate = 1.2
    chars_per_sec = 4.4 * voice_rate
    per_act: List[Dict[str, Any]] = []
    total_pause_ms = 0
    for act_id, st in sorted(act_stats.items(), key=lambda kv: kv[1]["actIndex"]):
        total_pause_ms += st["pauseMs"]
        est_s = (st["chars"] / chars_per_sec) + (st["pauseMs"] / 1000.0)
        per_act.append(
            {
                "act": act_id,
                "actIndex": st["actIndex"],
                "title": st["title"],
                "beats": st["beats"],
                "chars": st["chars"],
                "pauseMs": st["pauseMs"],
                "estimatedSeconds": round(est_s, 1),
            }
        )

    est_total_s = (total_chars / chars_per_sec) + (total_pause_ms / 1000.0)

    return {
        "ok": len(errors) == 0,
        "beats_path": str(resolved_beats),
        "manifest_path": str(resolved_manifest) if resolved_manifest else None,
        "title": data.get("title", ""),
        "voiceEngine": data.get("voiceEngine", "mimo_tts"),
        "voiceName": data.get("voiceName", "白桦"),
        "voiceRate": voice_rate,
        "total_beats": len(beats),
        "total_chars": total_chars,
        "estimated_seconds": round(est_total_s, 1),
        "estimated_minutes": round(est_total_s / 60.0, 2),
        "per_act": per_act,
        "errors": errors,
    }


def register_subparsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p_pkg = subparsers.add_parser(
        "lint-packaging",
        help="Validate packaging title, front-15 hook, cover length, and bigram overlap",
    )
    p_pkg.add_argument("--title", required=True, help="Video title")
    p_pkg.add_argument("--cover-text", required=True, help="Cover headline text")
    p_pkg.add_argument("--manifest", default=None, help="Optional path to project_manifest.json")
    p_pkg.add_argument("--json", action="store_true", help="Output JSON result")

    p_audit = subparsers.add_parser(
        "audit-beats",
        help="Audit narration_beats.json against universal Layer A and manifest Layer B rules",
    )
    p_audit.add_argument("--project", required=True, help="Project directory")
    p_audit.add_argument("--beats", default=None, help="Optional custom path to narration_beats.json")
    p_audit.add_argument("--manifest", default=None, help="Optional custom path to project_manifest.json")
    p_audit.add_argument(
        "--dry-run",
        action="store_true",
        help="Compatibility no-op flag (audit-beats never runs TTS synthesis)",
    )
    p_audit.add_argument("--json", action="store_true", help="Output JSON result")


def handle_command(args: argparse.Namespace) -> int:
    if args.command == "lint-packaging":
        manifest, _ = load_manifest(
            manifest_path=Path(args.manifest).resolve() if args.manifest else None
        )
        res = lint_packaging(args.title, args.cover_text, manifest=manifest)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if res["ok"] else "FAIL"
            print(
                f"[lint-packaging] {status} | title={res['title_chars']}c | "
                f"cover={res['cover_chars']}c | bigram_overlap={res['bigram_overlap']:.1%}"
            )
            for err in res["errors"]:
                print(f"  - [{err['rule']}] {err['message']}")
        return 0 if res["ok"] else 1

    if args.command == "audit-beats":
        res = audit_beats(
            Path(args.project).resolve(),
            beats_path=Path(args.beats).resolve() if args.beats else None,
            manifest_path=Path(args.manifest).resolve() if args.manifest else None,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if res["ok"] else "FAIL"
            print(
                f"[audit-beats] {status} | beats={res['total_beats']} | chars={res['total_chars']} | "
                f"est={res['estimated_minutes']:.2f}m ({res['estimated_seconds']}s @ {res['voiceRate']}x)"
            )
            for act in res["per_act"]:
                print(
                    f"  - {act['act']} ({act['title']}): {act['beats']} beats, "
                    f"{act['chars']} chars, ~{act['estimatedSeconds']}s"
                )
            for err in res["errors"]:
                print(f"  - [Layer {err['layer']}:{err['rule']}] {err['message']}")
        return 0 if res["ok"] else 1

    return 1
