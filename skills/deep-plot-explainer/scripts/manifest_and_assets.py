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
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
_DEFAULT_PLUGIN_ROOT = (
    SCRIPT_DIR.parents[2] if len(SCRIPT_DIR.parents) > 2 else SCRIPT_DIR
)
PLUGIN_ROOT = Path(os.environ.get("FILM_DEEP_EXPLAINER_ROOT") or _DEFAULT_PLUGIN_ROOT)
SCAFFOLD_DIR = SKILL_DIR / "resources" / "remotion_scaffold"

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]*$")
WHITELIST_BLOCK_RE = re.compile(
    r"(export\s+const\s+WHITELIST_ASSETS\s*=\s*)\[[^\]]*\](\s*as\s+const\s*;)",
    re.DOTALL,
)
IMAGE_EXTS = {".png", ".jpg", ".jpeg"}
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
    if resolved is None or not resolved.exists():
        return {}, None
    data = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Manifest must be a JSON object: {resolved}")
    return data, resolved


def init_manifest(
    project_dir: Path,
    work_title: Optional[str] = None,
    slug: Optional[str] = None,
    force: bool = False,
) -> Path:
    """Create or update <project_dir>/content/project_manifest.json."""
    target = project_dir / "content" / "project_manifest.json"
    resolved_slug = slug or project_dir.name or "my-explainer"
    resolved_title = work_title or "《作品名》"

    if target.exists() and not force:
        existing = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(existing, dict):
            existing = default_manifest(resolved_title, resolved_slug)
        base = default_manifest(
            existing.get("canonical_work_title") or resolved_title,
            existing.get("slug") or resolved_slug,
        )
        base.update(existing)
        if work_title:
            base["canonical_work_title"] = work_title
            allowed = list(base.get("allowed_work_titles") or [])
            if work_title not in allowed:
                allowed.insert(0, work_title)
            base["allowed_work_titles"] = allowed
        if slug:
            base["slug"] = slug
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


def init_project(
    target_dir: Path,
    slug: str,
    title: Optional[str] = None,
    work_title: Optional[str] = None,
    force: bool = False,
    scaffold_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Initialize a new Remotion deep-explainer project from resources/remotion_scaffold."""
    validate_ascii_slug(slug)
    src_root = scaffold_dir or SCAFFOLD_DIR
    if not src_root.exists():
        raise FileNotFoundError(f"Remotion scaffold directory not found: {src_root}")

    resolved_title = title.strip() if title else slug
    resolved_work_title = (
        work_title.strip()
        if work_title
        else (f"《{resolved_title}》" if title else "《作品名》")
    )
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
        if dest_path.exists() and not force:
            skipped_files.append(str(dest_rel))
            continue

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            raw_text = src_path.read_text(encoding="utf-8")
            for token, val in replacements.items():
                raw_text = raw_text.replace(token, val)
            atomic_write_text(dest_path, raw_text)
        except UnicodeDecodeError:
            shutil.copy2(src_path, dest_path)
        written_files.append(str(dest_rel))

    _ensure_project_dirs(target_dir)

    manifest_file = target_dir / "content" / "project_manifest.json"
    if not manifest_file.exists():
        init_manifest(target_dir, work_title=resolved_work_title, slug=slug)
        written_files.append("content/project_manifest.json")

    return {
        "project_dir": str(target_dir),
        "slug": slug,
        "title": resolved_title,
        "canonical_work_title": resolved_work_title,
        "written_files": written_files,
        "skipped_files": skipped_files,
    }


def get_image_dimensions(path: Path) -> Tuple[int, int]:
    """Read (width, height) of a PNG or JPEG file using pure Python struct (no PIL)."""
    data = path.read_bytes()
    if len(data) < 24:
        raise ValueError(f"File too small to be a valid image: {path}")

    # PNG signature + IHDR
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        if data[12:16] != b"IHDR":
            raise ValueError(f"Invalid PNG IHDR header: {path}")
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)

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

    raise ValueError(f"Unsupported image format (expected PNG/JPEG): {path}")


def _update_theme_whitelist(theme_path: Path, asset_names: Sequence[str]) -> bool:
    """Atomically merge *asset_names* into WHITELIST_ASSETS in src/theme.ts."""
    if not theme_path.exists():
        return False
    text = theme_path.read_text(encoding="utf-8")
    match = WHITELIST_BLOCK_RE.search(text)
    if not match:
        return False

    existing = re.findall(r"['\"]([^'\"]+)['\"]", match.group(0))
    merged: List[str] = []
    for name in [*existing, *asset_names]:
        clean = name.strip()
        if clean and clean not in merged:
            merged.append(clean)

    if merged:
        inner = "\n" + "\n".join(f"  '{item}'," for item in merged) + "\n"
    else:
        inner = ""
    replacement = f"{match.group(1)}[{inner}]{match.group(2)}"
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
    else:
        manifest = default_manifest(slug=project_dir.name)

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
    inputs_expr = "".join(f"[{i}:v]scale=480:-2[v{i}];" for i in range(len(asset_paths)))
    stack_inputs = "".join(f"[v{i}]" for i in range(len(asset_paths)))
    if len(asset_paths) == 1:
        filter_complex = "[0:v]scale=960:-2[outv]"
    else:
        filter_complex = f"{inputs_expr}{stack_inputs}xstack=inputs={len(asset_paths)}:layout="
        # Simpler & robust across unequal heights: pad each tile to 480x270 then concat+tile
        pad_chain = "".join(
            f"[{i}:v]scale=480:270:force_original_aspect_ratio=decrease,"
            f"pad=480:270:(ow-iw)/2:(oh-ih)/2:color=#0F172A[t{i}];"
            for i in range(len(asset_paths))
        )
        t_refs = "".join(f"[t{i}]" for i in range(len(asset_paths)))
        filter_complex = f"{pad_chain}{t_refs}concat=n={len(asset_paths)}:v=1:a=0,tile={cols}x{rows}[outv]"
    cmd.extend(["-filter_complex", filter_complex, "-map", "[outv]", "-frames:v", "1", str(out_path)])
    subprocess.run(cmd, check=True)
    return out_path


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

    if register_only:
        for raw_name in register_only:
            name = Path(raw_name).name
            if name in forbidden:
                raise ValueError(f"Forbidden asset cannot be registered: {name}")
            dst_path = assets_dir / name
            if not dst_path.exists():
                raise FileNotFoundError(f"Asset to register does not exist: {dst_path}")
            info: Dict[str, Any] = {"name": name, "path": str(dst_path), "mode": "register-only"}
            if dst_path.suffix.lower() in IMAGE_EXTS:
                w, h = get_image_dimensions(dst_path)
                if w < min_dim or h < min_dim:
                    raise ValueError(
                        f"Asset '{name}' resolution {w}x{h} is below minimum {min_dim}px."
                    )
                info["width"] = w
                info["height"] = h
            processed.append(info)
            registered_names.append(name)
            produced_paths.append(dst_path)

    elif recipe_path is not None:
        raw_recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
        if isinstance(raw_recipe, list):
            items = raw_recipe
            default_src_dir = recipe_path.parent
            want_sheet = contact_sheet
        elif isinstance(raw_recipe, dict):
            items = raw_recipe.get("assets") or raw_recipe.get("crops") or []
            src_dir_val = raw_recipe.get("source_dir")
            default_src_dir = Path(src_dir_val) if src_dir_val else recipe_path.parent
            if not default_src_dir.is_absolute():
                default_src_dir = (project_dir / default_src_dir).resolve()
            want_sheet = contact_sheet or bool(raw_recipe.get("contact_sheet", False))
        else:
            raise ValueError("Recipe JSON must be an object or array.")

        if not items:
            raise ValueError(f"No asset items found in recipe: {recipe_path}")

        backup_dir.mkdir(parents=True, exist_ok=True)
        for item in items:
            src_val = item.get("src") or item.get("source")
            dst_val = item.get("dst") or item.get("target") or Path(str(src_val)).name
            vf = str(item.get("vf") or item.get("filter") or "").strip()
            if not src_val:
                raise ValueError(f"Recipe item missing 'src': {item}")

            dst_name = Path(str(dst_val)).name
            if dst_name in forbidden:
                raise ValueError(f"Forbidden asset in recipe: {dst_name}")

            src_path = Path(str(src_val))
            if not src_path.is_absolute():
                src_path = (Path(item["source_dir"]) if item.get("source_dir") else default_src_dir) / src_path
            if not src_path.exists():
                raise FileNotFoundError(f"Source asset not found: {src_path}")

            backup_target = backup_dir / src_path.name
            if not backup_target.exists():
                shutil.copy2(src_path, backup_target)

            dst_path = assets_dir / dst_name
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src_path)]
            if vf:
                cmd.extend(["-vf", vf])
            cmd.extend(["-frames:v", "1"])
            ext = dst_path.suffix.lower()
            if ext == ".png":
                cmd.extend(["-pix_fmt", "rgb24"])
            elif ext in (".jpg", ".jpeg"):
                cmd.extend(["-q:v", "2"])
            cmd.append(str(dst_path))
            subprocess.run(cmd, check=True)

            info = {"name": dst_name, "src": str(src_path), "path": str(dst_path), "mode": "ffmpeg"}
            if ext in IMAGE_EXTS:
                w, h = get_image_dimensions(dst_path)
                if w < min_dim or h < min_dim:
                    raise ValueError(
                        f"Processed asset '{dst_name}' resolution {w}x{h} is below minimum {min_dim}px."
                    )
                info["width"] = w
                info["height"] = h
            processed.append(info)
            registered_names.append(dst_name)
            produced_paths.append(dst_path)

        contact_sheet = want_sheet
    else:
        for dst_path in sorted(assets_dir.iterdir()):
            if not dst_path.is_file() or dst_path.name.startswith("."):
                continue
            name = dst_path.name
            if name in forbidden:
                raise ValueError(f"Forbidden asset present in public/assets: {name}")
            info = {"name": name, "path": str(dst_path), "mode": "scan"}
            if dst_path.suffix.lower() in IMAGE_EXTS:
                w, h = get_image_dimensions(dst_path)
                if w < min_dim or h < min_dim:
                    raise ValueError(
                        f"Asset '{name}' resolution {w}x{h} is below minimum {min_dim}px."
                    )
                info["width"] = w
                info["height"] = h
            processed.append(info)
            registered_names.append(name)
            produced_paths.append(dst_path)

    sheet_path: Optional[Path] = None
    if contact_sheet and produced_paths:
        image_paths = [p for p in produced_paths if p.suffix.lower() in IMAGE_EXTS]
        if image_paths:
            sheet_path = _generate_contact_sheet(
                image_paths, project_dir / "out" / "assets-contact-sheet.png"
            )

    manifest_file = _update_manifest_whitelist(project_dir, registered_names)
    theme_updated = _update_theme_whitelist(project_dir / "src" / "theme.ts", registered_names)

    return {
        "project_dir": str(project_dir),
        "processed": processed,
        "whitelisted_assets": registered_names,
        "manifest_path": str(manifest_file),
        "theme_updated": theme_updated,
        "contact_sheet": str(sheet_path) if sheet_path else None,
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
    p_init.add_argument("--force", action="store_true", help="Overwrite existing scaffold files")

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
