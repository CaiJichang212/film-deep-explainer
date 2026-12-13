#!/usr/bin/env python3
"""Project manifest, Remotion scaffold initializer, and pure-stdlib asset preparation."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
_DEFAULT_PLUGIN_ROOT = (
    SCRIPT_DIR.parents[2] if len(SCRIPT_DIR.parents) > 2 else SCRIPT_DIR
)


def _resolve_plugin_root() -> Path:
    """Resolve plugin root via env -> embedded worker-tools root -> __file__."""
    env_root = os.environ.get("FILM_DEEP_EXPLAINER_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()

    main_mod = sys.modules.get("__main__")
    embedded = globals().get("_EMBEDDED_PLUGIN_ROOT")
    if not (isinstance(embedded, str) and embedded.strip()) and main_mod is not None:
        embedded = getattr(main_mod, "_EMBEDDED_PLUGIN_ROOT", None)
    if not (isinstance(embedded, str) and embedded.strip()):
        for finder in sys.meta_path:
            candidate = getattr(finder, "_embedded_plugin_root", None)
            if isinstance(candidate, str) and candidate.strip():
                embedded = candidate
                break
    if isinstance(embedded, str) and embedded.strip():
        return Path(embedded.strip()).expanduser().resolve()

    return _DEFAULT_PLUGIN_ROOT.resolve()


PLUGIN_ROOT = _resolve_plugin_root()
SKILL_DIR = PLUGIN_ROOT / "skills" / "deep-plot-explainer"
SCAFFOLD_DIR = SKILL_DIR / "resources" / "remotion_scaffold"
_INITIAL_PLUGIN_ROOT = PLUGIN_ROOT
_INITIAL_SCAFFOLD_DIR = SCAFFOLD_DIR

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]*$")
WHITELIST_BLOCK_RE = re.compile(
    r"(export\s+const\s+WHITELIST_ASSETS(?:\s*:\s*[^=]+)?\s*=\s*)\[([^\]]*)\](\s*(?:as\s+const)?\s*;?)",
    re.DOTALL,
)
_TS_STR_LITERAL_RE = re.compile(r'"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'')
IMAGE_EXTS = {".png", ".jpg", ".jpeg"}
RASTER_IMAGE_EXTS = IMAGE_EXTS | {".webp"}
VECTOR_IMAGE_EXTS = {".svg"}
ALLOWED_ASSET_EXTS = RASTER_IMAGE_EXTS | VECTOR_IMAGE_EXTS
MIN_ASSET_DIM_PX = 500
PLACEHOLDER_WORK_TITLES = frozenset({"", "《作品名》", "《未命名作品》"})


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Atomically write text content to *path* using a same-directory temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def default_manifest(
    work_title: str = "《作品名》",
    slug: str = "my-explainer",
) -> Dict[str, Any]:
    """Return a clean, generalized declarative project_manifest.json structure."""
    title = work_title.strip() if work_title else "《作品名》"
    allowed = [title] if title else []
    return {
        "schema_version": "1.0",
        "slug": slug,
        "canonical_work_title": title,
        "allowed_work_titles": allowed,
        "whitelisted_assets": [],
        "forbidden_assets": [],
        "excluded_topics": [],
        "forbidden_terms": [],
        "unified_tokens": {},
        "canonical_term_replacements": {},
        "institution_qualifier_rules": [],
        "subtitle_replacements": [],
        "tts_cache_dir": "",
        "voice": {
            "engine": "mimo_tts",
            "voice_name": "白桦",
            "rate": 1.2,
            "pitch": "1.0",
        },
    }


def resolve_manifest_path(
    project_dir: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
) -> Optional[Path]:
    """Resolve the path to project_manifest.json if provided or present in project_dir."""
    if manifest_path is not None:
        return manifest_path
    if project_dir is not None:
        candidate = project_dir / "content" / "project_manifest.json"
        if candidate.exists():
            return candidate
    return None


def load_manifest(
    project_dir: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
) -> Tuple[Dict[str, Any], Optional[Path]]:
    """Load project_manifest.json if it exists; otherwise return ({}, None)."""
    resolved = resolve_manifest_path(project_dir, manifest_path)
    if manifest_path is not None and (resolved is None or not resolved.exists()):
        raise FileNotFoundError(f"Explicit manifest file not found: {manifest_path}")
    if resolved is None or not resolved.exists():
        return {}, None
    data = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Manifest must be a JSON object: {resolved}")
    return data, resolved


def _default_slug_for_dir(project_dir: Path) -> str:
    name = project_dir.name.strip()
    return name if name and SLUG_RE.fullmatch(name) else "my-explainer"


def init_manifest(
    project_dir: Path,
    work_title: Optional[str] = None,
    slug: Optional[str] = None,
    force: bool = False,
) -> Path:
    """Create or update <project_dir>/content/project_manifest.json."""
    target = project_dir / "content" / "project_manifest.json"
    if slug is not None:
        validate_ascii_slug(slug)
        resolved_slug = slug
    else:
        resolved_slug = _default_slug_for_dir(project_dir)
    resolved_title = work_title.strip() if work_title and work_title.strip() else "《作品名》"

    if target.exists() and not force:
        existing = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(existing, dict):
            raise ValueError(f"Existing manifest must be a JSON object: {target}")
        existing_slug = existing.get("slug")
        base_slug = (
            existing_slug
            if isinstance(existing_slug, str) and SLUG_RE.fullmatch(existing_slug)
            else resolved_slug
        )
        base = default_manifest(
            existing.get("canonical_work_title") or resolved_title,
            base_slug,
        )
        base.update(existing)
        if work_title:
            base["canonical_work_title"] = resolved_title
            allowed = list(base.get("allowed_work_titles") or [])
            if resolved_title not in allowed:
                allowed.insert(0, resolved_title)
            base["allowed_work_titles"] = allowed
        if slug is not None:
            base["slug"] = slug
        elif not (isinstance(base.get("slug"), str) and SLUG_RE.fullmatch(base["slug"])):
            base["slug"] = resolved_slug
        manifest = base
    else:
        manifest = default_manifest(resolved_title, resolved_slug)

    atomic_write_text(target, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return target


def validate_ascii_slug(slug: str) -> str:
    """Validate strict ASCII kebab-case project slug."""
    if not slug or not SLUG_RE.fullmatch(slug):
        raise ValueError(
            f"Invalid project slug '{slug}'. Must be ASCII kebab-case matching ^[a-z][a-z0-9-]*$."
        )
    return slug


def _ensure_project_dirs(project_dir: Path) -> List[Path]:
    created: List[Path] = []
    for rel in (
        "content",
        "public/assets",
        "public/sfx",
        "public/audio/beats",
        "public/captions",
        "out",
    ):
        d = project_dir / rel
        d.mkdir(parents=True, exist_ok=True)
        created.append(d)
    return created


def _replace_ts_const_json(ts_text: str, name: str, transform: Any) -> str:
    pattern = re.compile(rf"export\s+const\s+{re.escape(name)}\b(?:\s*:[^=]+)?\s*=\s*")
    m = pattern.search(ts_text)
    if not m:
        return ts_text
    start = m.end()
    if start >= len(ts_text) or ts_text[start] != "[":
        return ts_text
    obj, end = json.JSONDecoder().raw_decode(ts_text, start)
    updated_obj = transform(obj)
    serialized = json.dumps(updated_obj, ensure_ascii=False, indent=2)
    return ts_text[:start] + serialized + ts_text[end:]


def _sync_starter_timeline(target_dir: Path) -> None:
    """Keep destination src/data/timeline.generated.ts synced with rendered narration_beats.json."""
    beats_path = target_dir / "content" / "narration_beats.json"
    ts_path = target_dir / "src" / "data" / "timeline.generated.ts"
    if not beats_path.exists() or not ts_path.exists():
        return
    beats_data = json.loads(beats_path.read_text(encoding="utf-8"))
    if not isinstance(beats_data, dict):
        return

    act_map = {
        a["act"]: a
        for a in (beats_data.get("acts") or [])
        if isinstance(a, dict) and isinstance(a.get("act"), str)
    }
    beat_map = {
        b["id"]: b
        for b in (beats_data.get("beats") or [])
        if isinstance(b, dict) and isinstance(b.get("id"), str)
    }

    ts_text = ts_path.read_text(encoding="utf-8")

    def _update_acts(acts_list: Any) -> Any:
        if not isinstance(acts_list, list):
            return acts_list
        for item in acts_list:
            if isinstance(item, dict) and item.get("act") in act_map:
                src_act = act_map[item["act"]]
                for key in ("title", "subtitle"):
                    if key in src_act:
                        item[key] = src_act[key]
        return acts_list

    def _update_beats(beats_list: Any) -> Any:
        if not isinstance(beats_list, list):
            return beats_list
        for item in beats_list:
            if isinstance(item, dict) and item.get("id") in beat_map:
                src_beat = beat_map[item["id"]]
                for key in ("narration", "chapterLabel", "visualCue", "highlightTerms"):
                    if key in src_beat:
                        item[key] = src_beat[key]
        return beats_list

    updated = _replace_ts_const_json(ts_text, "TIMELINE_ACTS", _update_acts)
    updated = _replace_ts_const_json(updated, "TIMELINE_BEATS", _update_beats)
    if updated != ts_text:
        atomic_write_text(ts_path, updated)


def _resolve_scaffold_dir(scaffold_dir: Optional[Path] = None) -> Path:
    if scaffold_dir is not None:
        return scaffold_dir
    if SCAFFOLD_DIR != _INITIAL_SCAFFOLD_DIR:
        return SCAFFOLD_DIR
    if PLUGIN_ROOT != _INITIAL_PLUGIN_ROOT:
        return PLUGIN_ROOT / "skills" / "deep-plot-explainer" / "resources" / "remotion_scaffold"
    return SCAFFOLD_DIR


def init_project(
    target_dir: Path,
    slug: str,
    title: Optional[str] = None,
    work_title: Optional[str] = None,
    force: bool = False,
    force_all: bool = False,
    scaffold_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Initialize a new Remotion deep-explainer project from resources/remotion_scaffold."""
    validate_ascii_slug(slug)
    src_root = _resolve_scaffold_dir(scaffold_dir)
    if not src_root.exists():
        raise FileNotFoundError(f"Remotion scaffold directory not found: {src_root}")

    resolved_title = title.strip() if title and title.strip() else slug
    clean_for_wrap = resolved_title.strip("《》").strip()
    if work_title and work_title.strip():
        resolved_work_title = work_title.strip()
    elif title and clean_for_wrap:
        resolved_work_title = f"《{clean_for_wrap}》"
    else:
        resolved_work_title = "《作品名》"

    replacements = {
        "__PROJECT_SLUG__": slug,
        "__PROJECT_TITLE__": resolved_title,
        "__CANONICAL_WORK_TITLE__": resolved_work_title,
    }

    target_dir.mkdir(parents=True, exist_ok=True)
    written_files: List[str] = []
    skipped_files: List[str] = []

    for src_path in sorted(src_root.rglob("*")):
        if src_path.is_dir():
            continue
        rel = src_path.relative_to(src_root)
        if rel.name == ".DS_Store" or "__pycache__" in rel.parts:
            continue
        dest_rel = rel.with_name(rel.name[:-5]) if rel.name.endswith(".tmpl") else rel
        dest_path = target_dir / dest_rel
        is_protected = (
            dest_rel.parts[:1] == ("content",)
            or dest_rel.parts[:3] == ("src", "components", "scenes")
        )
        if dest_path.exists():
            if not (force or force_all):
                skipped_files.append(str(dest_rel))
                continue
            if is_protected and not force_all:
                skipped_files.append(str(dest_rel))
                continue

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            raw_text = src_path.read_text(encoding="utf-8")
            ext = dest_rel.suffix.lower()
            is_code_or_json = ext in {".json", ".ts", ".tsx"}
            for token, val in replacements.items():
                sub_val = json.dumps(val, ensure_ascii=False)[1:-1] if is_code_or_json else val
                raw_text = raw_text.replace(token, sub_val)
            if ext == ".json":
                try:
                    json.loads(raw_text)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Rendered JSON template {dest_rel} is invalid JSON: {exc}") from exc
            atomic_write_text(dest_path, raw_text)
        except UnicodeDecodeError:
            shutil.copy2(src_path, dest_path)
        written_files.append(str(dest_rel))

    _ensure_project_dirs(target_dir)

    manifest_file = target_dir / "content" / "project_manifest.json"
    if not manifest_file.exists():
        init_manifest(target_dir, work_title=resolved_work_title, slug=slug)
        written_files.append("content/project_manifest.json")

    if "src/data/timeline.generated.ts" in written_files:
        _sync_starter_timeline(target_dir)

    return {
        "project_dir": str(target_dir),
        "slug": slug,
        "title": resolved_title,
        "canonical_work_title": resolved_work_title,
        "written_files": written_files,
        "skipped_files": skipped_files,
    }


def get_image_dimensions(path: Path) -> Tuple[int, int]:
    """Read (width, height) of a PNG, JPEG, or WebP file using pure Python struct (no PIL)."""
    data = path.read_bytes()
    if len(data) < 24:
        raise ValueError(f"File too small to be a valid image: {path}")

    # PNG signature + IHDR
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        if data[12:16] != b"IHDR":
            raise ValueError(f"Invalid PNG IHDR header: {path}")
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)

    # WebP RIFF container (VP8 / VP8L / VP8X)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
            raw_w, raw_h = struct.unpack("<HH", data[26:30])
            return int(raw_w & 0x3FFF), int(raw_h & 0x3FFF)
        if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
            bits = struct.unpack("<I", data[21:25])[0]
            return int((bits & 0x3FFF) + 1), int(((bits >> 14) & 0x3FFF) + 1)
        if chunk == b"VP8X" and len(data) >= 30:
            width = int.from_bytes(data[24:27], "little") + 1
            height = int.from_bytes(data[27:30], "little") + 1
            return width, height
        raise ValueError(f"Invalid or unsupported WebP header: {path}")

    # JPEG SOI marker
    if data[:2] == b"\xff\xd8":
        pos = 2
        length = len(data)
        while pos < length:
            while pos < length and data[pos] != 0xFF:
                pos += 1
            while pos < length and data[pos] == 0xFF:
                pos += 1
            if pos >= length:
                break
            marker = data[pos]
            pos += 1
            if marker in (0xD8, 0xD9, 0x00, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if pos + 2 > length:
                break
            seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
            if seg_len < 2 or pos + seg_len > length:
                break
            # SOF0..SOF15 excluding DHT(0xC4), JPG(0xC8), DAC(0xCC)
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                if pos + 7 > length:
                    break
                height, width = struct.unpack(">HH", data[pos + 3 : pos + 7])
                return int(width), int(height)
            pos += seg_len
        raise ValueError(f"Could not find JPEG SOF frame dimensions: {path}")

    raise ValueError(f"Unsupported image format (expected PNG/JPEG/WebP): {path}")


def _extract_ts_string_literals(array_body: str) -> List[str]:
    values: List[str] = []
    for m in _TS_STR_LITERAL_RE.finditer(array_body):
        dq, sq = m.group(1), m.group(2)
        if dq is not None:
            try:
                values.append(str(json.loads(f'"{dq}"')))
            except json.JSONDecodeError:
                values.append(dq)
        elif sq is not None:
            values.append(sq.replace("\\'", "'").replace("\\\\", "\\"))
    return values


def _update_theme_whitelist(theme_path: Path, asset_names: Sequence[str]) -> bool:
    """Atomically merge *asset_names* into WHITELIST_ASSETS in src/theme.ts."""
    if not theme_path.exists():
        return False
    text = theme_path.read_text(encoding="utf-8")
    match = WHITELIST_BLOCK_RE.search(text)
    if not match:
        return False

    existing = _extract_ts_string_literals(match.group(2))
    merged: List[str] = []
    for name in [*existing, *asset_names]:
        clean = name.strip()
        if clean and clean not in merged:
            merged.append(clean)

    if merged:
        inner = "\n" + "\n".join(f"  {json.dumps(item, ensure_ascii=False)}," for item in merged) + "\n"
    else:
        inner = ""
    replacement = f"{match.group(1)}[{inner}]{match.group(3)}"
    updated = text[: match.start()] + replacement + text[match.end() :]
    if updated != text:
        atomic_write_text(theme_path, updated)
    return True


def _update_manifest_whitelist(
    project_dir: Path,
    asset_names: Sequence[str],
) -> Path:
    """Atomically merge *asset_names* into whitelisted_assets in content/project_manifest.json."""
    manifest_path = project_dir / "content" / "project_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError(f"Manifest must be a JSON object: {manifest_path}")
    else:
        manifest = default_manifest(slug=_default_slug_for_dir(project_dir))

    forbidden = set(manifest.get("forbidden_assets") or [])
    for name in asset_names:
        if name in forbidden:
            raise ValueError(f"Refusing to whitelist forbidden asset '{name}'.")

    existing = list(manifest.get("whitelisted_assets") or [])
    merged: List[str] = []
    for name in [*existing, *asset_names]:
        clean = str(name).strip()
        if clean and clean not in merged:
            merged.append(clean)
    manifest["whitelisted_assets"] = merged
    atomic_write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest_path


def _generate_contact_sheet(asset_paths: Sequence[Path], out_path: Path) -> Optional[Path]:
    if not asset_paths:
        return None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = min(3, len(asset_paths))
    rows = (len(asset_paths) + cols - 1) // cols
    cmd: List[str] = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in asset_paths:
        cmd.extend(["-i", str(p)])
    if len(asset_paths) == 1:
        filter_complex = "[0:v]scale=960:-2,setsar=1,format=rgb24[outv]"
    else:
        # Pad each tile to 480x270 with uniform SAR and pixel format, then concat+tile
        pad_chain = "".join(
            f"[{i}:v]scale=480:270:force_original_aspect_ratio=decrease,"
            f"pad=480:270:(ow-iw)/2:(oh-ih)/2:color=#0F172A,setsar=1,format=rgb24[t{i}];"
            for i in range(len(asset_paths))
        )
        t_refs = "".join(f"[t{i}]" for i in range(len(asset_paths)))
        filter_complex = f"{pad_chain}{t_refs}concat=n={len(asset_paths)}:v=1:a=0,tile={cols}x{rows}[outv]"
    cmd.extend(["-filter_complex", filter_complex, "-map", "[outv]", "-frames:v", "1", str(out_path)])
    subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out_path


def _validate_asset_file(path: Path, name: str, min_dim: int, mode: str) -> Dict[str, Any]:
    ext = path.suffix.lower()
    if ext not in ALLOWED_ASSET_EXTS:
        raise ValueError(
            f"Unsupported asset extension '{ext or '(none)'}' for '{name}'. "
            f"Allowed: {sorted(ALLOWED_ASSET_EXTS)}."
        )
    info: Dict[str, Any] = {"name": name, "path": str(path), "mode": mode}
    if ext in RASTER_IMAGE_EXTS:
        w, h = get_image_dimensions(path)
        if w < min_dim or h < min_dim:
            raise ValueError(
                f"Asset '{name}' resolution {w}x{h} is below minimum {min_dim}px."
            )
        info["width"] = w
        info["height"] = h
    else:
        info["kind"] = "vector"
    return info


def prep_assets(
    project_dir: Path,
    recipe_path: Optional[Path] = None,
    register_only: Optional[Sequence[str]] = None,
    contact_sheet: bool = False,
    min_dim: int = MIN_ASSET_DIM_PX,
) -> Dict[str, Any]:
    """Prepare, validate (>=500px), and atomically whitelist visual assets."""
    assets_dir = project_dir / "public" / "assets"
    backup_dir = project_dir / "out" / "originals-backup"
    assets_dir.mkdir(parents=True, exist_ok=True)

    manifest, _ = load_manifest(project_dir=project_dir)
    forbidden = set(manifest.get("forbidden_assets") or [])

    processed: List[Dict[str, Any]] = []
    registered_names: List[str] = []
    produced_paths: List[Path] = []
    warnings: List[str] = []
    skipped_non_images: List[str] = []

    if register_only:
        for raw_name in register_only:
            name = Path(raw_name).name
            if name in forbidden:
                raise ValueError(f"Forbidden asset cannot be registered: {name}")
            dst_path = assets_dir / name
            if not dst_path.exists():
                raise FileNotFoundError(f"Asset to register does not exist: {dst_path}")
            info = _validate_asset_file(dst_path, name, min_dim=min_dim, mode="register-only")
            processed.append(info)
            registered_names.append(name)
            produced_paths.append(dst_path)

    elif recipe_path is not None:
        raw_recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
        recipe_base = recipe_path.parent.resolve()
        if isinstance(raw_recipe, list):
            items = raw_recipe
            default_src_dir = recipe_base
            want_sheet = contact_sheet
        elif isinstance(raw_recipe, dict):
            raw_items = raw_recipe.get("assets")
            if raw_items is None:
                raw_items = raw_recipe.get("crops")
            if raw_items is None:
                raw_items = []
            if not isinstance(raw_items, list):
                raise ValueError(f"Recipe 'assets'/'crops' must be a JSON array: {recipe_path}")
            items = raw_items
            src_dir_val = raw_recipe.get("source_dir")
            if src_dir_val is not None:
                if not isinstance(src_dir_val, str) or not src_dir_val.strip():
                    raise ValueError(f"Recipe 'source_dir' must be a non-empty string: {recipe_path}")
                cand = Path(src_dir_val)
                default_src_dir = cand if cand.is_absolute() else (recipe_base / cand).resolve()
            else:
                default_src_dir = recipe_base
            want_sheet = contact_sheet or bool(raw_recipe.get("contact_sheet", False))
        else:
            raise ValueError("Recipe JSON must be an object or array.")

        if not items:
            raise ValueError(f"No asset items found in recipe: {recipe_path}")

        backup_dir.mkdir(parents=True, exist_ok=True)
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValueError(
                    f"Recipe item at index {idx} must be a JSON object, got {type(item).__name__}."
                )
            src_val = item.get("src") if "src" in item else item.get("source")
            if not isinstance(src_val, str) or not src_val.strip():
                raise ValueError(f"Recipe item missing valid string 'src': {item}")
            dst_raw = item.get("dst") if item.get("dst") is not None else item.get("target")
            if dst_raw is not None and (not isinstance(dst_raw, str) or not dst_raw.strip()):
                raise ValueError(f"Recipe item 'dst' must be a non-empty string: {item}")
            dst_val = dst_raw or Path(src_val).name
            vf = str(item.get("vf") or item.get("filter") or "").strip()

            dst_name = Path(dst_val).name
            if dst_name in forbidden:
                raise ValueError(f"Forbidden asset in recipe: {dst_name}")

            item_src_dir = item.get("source_dir")
            if item_src_dir is not None:
                if not isinstance(item_src_dir, str) or not item_src_dir.strip():
                    raise ValueError(f"Recipe item 'source_dir' must be a non-empty string: {item}")
                base_dir = Path(item_src_dir)
                if not base_dir.is_absolute():
                    base_dir = (recipe_base / base_dir).resolve()
            else:
                base_dir = default_src_dir

            src_path = Path(src_val)
            if not src_path.is_absolute():
                src_path = (base_dir / src_path).resolve()
            if not src_path.exists():
                raise FileNotFoundError(f"Source asset not found: {src_path}")

            backup_target = backup_dir / src_path.name
            if not backup_target.exists():
                shutil.copy2(src_path, backup_target)

            dst_path = assets_dir / dst_name
            ext = dst_path.suffix.lower()
            if ext not in ALLOWED_ASSET_EXTS:
                raise ValueError(
                    f"Unsupported target asset extension '{ext or '(none)'}' for '{dst_name}'."
                )

            fd, tmp_name = tempfile.mkstemp(
                prefix=f".tmp_{dst_path.stem}_",
                suffix=ext,
                dir=str(assets_dir),
            )
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src_path)]
                if vf:
                    cmd.extend(["-vf", vf])
                cmd.extend(["-frames:v", "1"])
                if ext == ".png":
                    cmd.extend(["-pix_fmt", "rgb24"])
                elif ext in (".jpg", ".jpeg"):
                    cmd.extend(["-q:v", "2"])
                cmd.append(str(tmp_path))
                subprocess.run(
                    cmd,
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )

                info = _validate_asset_file(tmp_path, dst_name, min_dim=min_dim, mode="ffmpeg")
                info["src"] = str(src_path)
                info["path"] = str(dst_path)
                os.replace(tmp_path, dst_path)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise

            processed.append(info)
            registered_names.append(dst_name)
            produced_paths.append(dst_path)

        contact_sheet = want_sheet
    else:
        for dst_path in sorted(assets_dir.iterdir()):
            if not dst_path.is_file() or dst_path.name.startswith("."):
                continue
            name = dst_path.name
            if dst_path.suffix.lower() not in ALLOWED_ASSET_EXTS:
                skipped_non_images.append(name)
                warn_msg = (
                    f"Skipping non-image file in public/assets during scan: {name} "
                    f"(allowed: {sorted(ALLOWED_ASSET_EXTS)})"
                )
                warnings.append(warn_msg)
                print(f"[prep-assets] WARNING: {warn_msg}", file=sys.stderr)
                continue
            if name in forbidden:
                raise ValueError(f"Forbidden asset present in public/assets: {name}")
            info = _validate_asset_file(dst_path, name, min_dim=min_dim, mode="scan")
            processed.append(info)
            registered_names.append(name)
            produced_paths.append(dst_path)

    manifest_file = _update_manifest_whitelist(project_dir, registered_names)
    theme_path = project_dir / "src" / "theme.ts"
    theme_updated = _update_theme_whitelist(theme_path, registered_names)
    if not theme_updated and (project_dir / "src").exists():
        if not theme_path.exists():
            warn_msg = (
                f"src/ exists but {theme_path} was not found; "
                "WHITELIST_ASSETS in src/theme.ts was NOT updated."
            )
        else:
            warn_msg = (
                f"Could not locate WHITELIST_ASSETS array in {theme_path}; "
                "WHITELIST_ASSETS in src/theme.ts was NOT updated."
            )
        warnings.append(warn_msg)
        print(f"[prep-assets] WARNING: {warn_msg}", file=sys.stderr)

    sheet_path: Optional[Path] = None
    if contact_sheet and produced_paths:
        image_paths = [p for p in produced_paths if p.suffix.lower() in RASTER_IMAGE_EXTS]
        if image_paths:
            try:
                sheet_path = _generate_contact_sheet(
                    image_paths, project_dir / "out" / "assets-contact-sheet.png"
                )
            except (subprocess.CalledProcessError, OSError) as exc:
                detail = ""
                if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
                    detail = f" ({exc.stderr.strip()})"
                warn_msg = f"Failed to generate contact sheet: {exc}{detail}"
                warnings.append(warn_msg)
                print(f"[prep-assets] WARNING: {warn_msg}", file=sys.stderr)

    return {
        "project_dir": str(project_dir),
        "processed": processed,
        "whitelisted_assets": registered_names,
        "skipped_non_images": skipped_non_images,
        "manifest_path": str(manifest_file),
        "theme_updated": theme_updated,
        "contact_sheet": str(sheet_path) if sheet_path else None,
        "warnings": warnings,
    }


def register_subparsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p_manifest = subparsers.add_parser(
        "init-manifest",
        help="Initialize or update content/project_manifest.json",
    )
    p_manifest.add_argument("--project", required=True, help="Target project directory")
    p_manifest.add_argument("--work-title", default=None, help="Canonical work title, e.g. 《作品名》")
    p_manifest.add_argument("--slug", default=None, help="ASCII project slug")
    p_manifest.add_argument("--force", action="store_true", help="Overwrite existing manifest")

    p_init = subparsers.add_parser(
        "init-project",
        help="Scaffold a new standalone Remotion deep-explainer project",
    )
    p_init.add_argument("--dir", "--project", dest="dir", required=True, help="Target project directory")
    p_init.add_argument("--slug", required=True, help="ASCII kebab-case slug (e.g. my-explainer)")
    p_init.add_argument("--title", default=None, help="Project display title")
    p_init.add_argument("--work-title", default=None, help="Canonical work title, e.g. 《作品名》")
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing scaffold files (skips content/ and src/components/scenes/ unless --force-all)",
    )
    p_init.add_argument(
        "--force-all",
        action="store_true",
        help="Overwrite all existing scaffold files including content/ and src/components/scenes/",
    )

    p_assets = subparsers.add_parser(
        "prep-assets",
        help="Crop/enhance, validate (>=500px), and atomically whitelist visual assets",
    )
    p_assets.add_argument("--project", required=True, help="Target project directory")
    p_assets.add_argument("--recipe", default=None, help="Path to asset crop recipe JSON")
    p_assets.add_argument(
        "--register-only",
        nargs="+",
        default=None,
        help="Register existing assets in public/assets/ without running ffmpeg",
    )
    p_assets.add_argument("--contact-sheet", action="store_true", help="Generate out/assets-contact-sheet.png")
    p_assets.add_argument("--json", action="store_true", help="Output JSON result")


def handle_command(args: argparse.Namespace) -> int:
    if args.command == "init-manifest":
        out = init_manifest(
            Path(args.project).resolve(),
            work_title=args.work_title,
            slug=args.slug,
            force=args.force,
        )
        print(f"[init-manifest] Wrote {out}")
        return 0

    if args.command == "init-project":
        res = init_project(
            Path(args.dir).resolve(),
            slug=args.slug,
            title=args.title,
            work_title=args.work_title,
            force=args.force,
            force_all=getattr(args, "force_all", False),
        )
        print(
            f"[init-project] Initialized {res['slug']} at {res['project_dir']} "
            f"(wrote {len(res['written_files'])} files, skipped {len(res['skipped_files'])})"
        )
        return 0

    if args.command == "prep-assets":
        res = prep_assets(
            Path(args.project).resolve(),
            recipe_path=Path(args.recipe).resolve() if args.recipe else None,
            register_only=args.register_only,
            contact_sheet=args.contact_sheet,
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            for item in res["processed"]:
                dim = f" ({item['width']}x{item['height']})" if "width" in item else ""
                print(f"[prep-assets] {item['name']}{dim} [{item['mode']}]")
            print(
                f"[prep-assets] Registered {len(res['whitelisted_assets'])} asset(s) "
                f"(theme_updated={res['theme_updated']})"
            )
        return 0

    return 1
