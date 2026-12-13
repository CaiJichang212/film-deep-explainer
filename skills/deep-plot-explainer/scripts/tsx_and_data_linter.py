#!/usr/bin/env python3
"""Static TSX/Remotion linter (<0.1s) and TypeScript data invariant verifier."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from beats_and_packaging import check_manifest_text_rules
from manifest_and_assets import load_manifest

BANNED_EN_MAGNITUDE_RE = re.compile(r"\b([A-Za-z0-9_]*(?:Billion|Million))\b")
CONCAT_MAGNITUDE_BUG_RE = re.compile(r"\$\{[^}]+\}0\s*[亿万]")
CSS_TRANSITION_TRANSFORM_RE = re.compile(r"\b(transform|transition)\s*:")
KEYFRAMES_RE = re.compile(r"@keyframes\b")
NUMERIC_CIRCLE_PADDING_RE = re.compile(
    r"<Circle\b[^>]*\bpadding\s*=\s*\{\s*\d+(?:\.\d+)?\s*\}", re.DOTALL
)
HARDCODED_DURATION_RE = re.compile(r"durationInFrames\s*=\s*\{\s*(\d+)\s*\}")
STATIC_ASSET_RE = re.compile(r"""staticFile\(\s*['"]assets/([^'"?]+)['"]\s*\)""")
HTTP_URL_RE = re.compile(r"""['"`](https?://[^'"`\s]+)['"`]""")
HOOK_CALL_RE = re.compile(r"\b(use[A-Z][A-Za-z0-9_]*)\s*\(")
WHITELIST_THEME_RE = re.compile(
    r"export\s+const\s+WHITELIST_ASSETS\s*=\s*\[([^\]]*)\]\s*as\s+const",
    re.DOTALL,
)

ALLOWED_XML_NS_PREFIXES = (
    "http://www.w3.org/",
    "https://www.w3.org/",
)


def _strip_comments_preserve_lines(source: str) -> str:
    """Remove // and /* */ comments while preserving line count and string literals."""
    out: List[str] = []
    i = 0
    n = len(source)
    in_quote: Optional[str] = None
    while i < n:
        ch = source[i]
        if in_quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(source[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n:
            nxt = source[i + 1]
            if nxt == "/":
                i += 2
                while i < n and source[i] != "\n":
                    out.append(" ")
                    i += 1
                continue
            if nxt == "*":
                out.append("  ")
                i += 2
                while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                    out.append("\n" if source[i] == "\n" else " ")
                    i += 1
                if i + 1 < n:
                    out.append("  ")
                    i += 2
                continue

        out.append(ch)
        i += 1
    return "".join(out)


def _mask_strings_preserve_lines(code_no_comments: str) -> str:
    """Replace string/template literal interiors with spaces while keeping newlines & quotes."""
    out: List[str] = []
    i = 0
    n = len(code_no_comments)
    in_quote: Optional[str] = None
    while i < n:
        ch = code_no_comments[i]
        if in_quote is not None:
            if ch == "\\" and i + 1 < n:
                out.append(" ")
                out.append("\n" if code_no_comments[i + 1] == "\n" else " ")
                i += 2
                continue
            if ch == in_quote:
                out.append(ch)
                in_quote = None
                i += 1
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def _line_for_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _find_matching_paren(text: str, open_idx: int) -> int:
    depth = 0
    for idx in range(open_idx, len(text)):
        if text[idx] == "(":
            depth += 1
        elif text[idx] == ")":
            depth -= 1
            if depth == 0:
                return idx
    return -1


def _detect_hooks_after_early_return(
    masked_code: str, rel_path: str
) -> List[Dict[str, Any]]:
    """Detect React Hook calls (useXxx(...)) occurring after an early return in a function/component."""
    issues: List[Dict[str, Any]] = []
    # Tokenize relevant syntactic markers while tracking line numbers
    token_re = re.compile(
        r"=>|\bfunction\b|\bif\b|\breturn\b|\buse[A-Z][A-Za-z0-9_]*\s*\(|\{|\}|\(|\)|;"
    )

    brace_depth = 0
    # Stack entries: {"depth": int, "saw_early_return": bool}
    fn_stack: List[Dict[str, Any]] = []
    expect_fn_brace = False
    paren_depth_for_if = 0
    # Track active `if` blocks at the top function's body depth:
    # {"target_depth": int, "has_braces": bool, "saw_return": bool, "awaiting_body": bool}
    active_if: Optional[Dict[str, Any]] = None
    last_tok = ""

    for m in token_re.finditer(masked_code):
        tok = m.group(0)
        line = _line_for_offset(masked_code, m.start())

        if tok == "=>" or tok == "function":
            expect_fn_brace = True
        elif tok == "(":
            if last_tok == "if":
                paren_depth_for_if = 1
            elif paren_depth_for_if > 0:
                paren_depth_for_if += 1
        elif tok == ")":
            if paren_depth_for_if > 0:
                paren_depth_for_if -= 1
                if paren_depth_for_if == 0 and active_if is not None:
                    active_if["awaiting_body"] = True
        elif tok == "{":
            brace_depth += 1
            if expect_fn_brace:
                fn_stack.append({"depth": brace_depth, "saw_early_return": False})
                expect_fn_brace = False
            elif active_if is not None and active_if["awaiting_body"]:
                active_if["has_braces"] = True
                active_if["awaiting_body"] = False
        elif tok == "}":
            if active_if is not None and active_if["has_braces"] and brace_depth == active_if["target_depth"] + 1:
                if active_if["saw_return"] and fn_stack:
                    fn_stack[-1]["saw_early_return"] = True
                active_if = None
            while fn_stack and brace_depth <= fn_stack[-1]["depth"]:
                if brace_depth == fn_stack[-1]["depth"]:
                    fn_stack.pop()
                    break
                fn_stack.pop()
            brace_depth = max(0, brace_depth - 1)
        elif tok == ";":
            if active_if is not None and not active_if["has_braces"] and active_if["awaiting_body"]:
                if active_if["saw_return"] and fn_stack:
                    fn_stack[-1]["saw_early_return"] = True
                active_if = None
            expect_fn_brace = False
        elif tok == "if":
            if fn_stack and brace_depth == fn_stack[-1]["depth"] and active_if is None:
                active_if = {
                    "target_depth": brace_depth,
                    "has_braces": False,
                    "saw_return": False,
                    "awaiting_body": False,
                }
        elif tok == "return":
            if active_if is not None:
                active_if["saw_return"] = True
        elif tok.startswith("use") and "(" in tok:
            hook_name = tok.split("(", 1)[0].strip()
            if fn_stack and fn_stack[-1]["saw_early_return"]:
                issues.append(
                    {
                        "rule": "hooks_after_early_return",
                        "file": rel_path,
                        "line": line,
                        "message": (
                            f"React Hook '{hook_name}()' called after an early 'if (...) return' "
                            f"in {rel_path}:{line} (move all hooks before early returns)."
                        ),
                    }
                )
        last_tok = tok

    return issues


def _load_theme_whitelist(project_dir: Path) -> Tuple[Set[str], bool]:
    theme_path = project_dir / "src" / "theme.ts"
    if not theme_path.exists():
        return set(), False
    text = theme_path.read_text(encoding="utf-8")
    m = WHITELIST_THEME_RE.search(text)
    if not m:
        return set(), False
    items = set(re.findall(r"['\"]([^'\"]+)['\"]", m.group(1)))
    return items, True


def lint_tsx(
    project_dir: Path,
    manifest_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run fast pure-Python static checks across src/**/*.{ts,tsx}."""
    src_dir = project_dir / "src"
    if not src_dir.exists():
        raise FileNotFoundError(f"Source directory not found: {src_dir}")

    manifest, resolved_manifest = load_manifest(project_dir=project_dir, manifest_path=manifest_path)
    theme_assets, has_theme_whitelist = _load_theme_whitelist(project_dir)
    manifest_assets = set(str(x).strip() for x in (manifest.get("whitelisted_assets") or []) if str(x).strip())
    combined_whitelist = theme_assets | manifest_assets
    forbidden_assets = set(str(x).strip() for x in (manifest.get("forbidden_assets") or []) if str(x).strip())

    files = sorted([*src_dir.rglob("*.ts"), *src_dir.rglob("*.tsx")])
    errors: List[Dict[str, Any]] = []

    for fpath in files:
        rel_path = str(fpath.relative_to(project_dir))
        raw = fpath.read_text(encoding="utf-8")
        no_comments = _strip_comments_preserve_lines(raw)
        masked = _mask_strings_preserve_lines(no_comments)

        # 1. React Hooks after early return
        if fpath.suffix == ".tsx" or "React" in raw or "useCurrentFrame" in raw:
            errors.extend(_detect_hooks_after_early_return(masked, rel_path))

        # 2. Cross-layer project_manifest.json terminology leaks in JSX/TS strings
        if manifest and fpath.name != "timeline.generated.ts":
            for line_no, line_txt in enumerate(no_comments.splitlines(), start=1):
                if not line_txt.strip():
                    continue
                for leak in check_manifest_text_rules(line_txt, manifest, f"{rel_path}:{line_no}"):
                    errors.append(
                        {
                            "rule": f"manifest_{leak['rule']}",
                            "file": rel_path,
                            "line": line_no,
                            "message": leak["message"],
                        }
                    )

        # 3. ${...}0 亿/万 string-concat magnitude bug
        for m in CONCAT_MAGNITUDE_BUG_RE.finditer(no_comments):
            line_no = _line_for_offset(no_comments, m.start())
            errors.append(
                {
                    "rule": "string_concat_magnitude",
                    "file": rel_path,
                    "line": line_no,
                    "message": f"Suspicious magnitude string-concat '{m.group(0)}' at {rel_path}:{line_no} (use arithmetic * 10 / * 100).",
                }
            )

        # 4. Unclamped interpolate(...) missing extrapolateLeft / extrapolateRight
        for m in re.finditer(r"\binterpolate\s*\(", masked):
            open_idx = masked.find("(", m.start())
            close_idx = _find_matching_paren(masked, open_idx)
            if close_idx == -1:
                continue
            call_body = masked[open_idx : close_idx + 1]
            if "extrapolateLeft" not in call_body or "extrapolateRight" not in call_body:
                line_no = _line_for_offset(masked, m.start())
                errors.append(
                    {
                        "rule": "unclamped_interpolate",
                        "file": rel_path,
                        "line": line_no,
                        "message": (
                            f"Unclamped interpolate() at {rel_path}:{line_no}: "
                            "specify both extrapolateLeft and extrapolateRight (or use clampedInterpolate)."
                        ),
                    }
                )

        # 5. CSS transform: / transition: / @keyframes in inline styles
        for m in CSS_TRANSITION_TRANSFORM_RE.finditer(masked):
            line_no = _line_for_offset(masked, m.start())
            errors.append(
                {
                    "rule": "forbidden_css_animation_prop",
                    "file": rel_path,
                    "line": line_no,
                    "message": (
                        f"CSS '{m.group(1)}:' at {rel_path}:{line_no} is forbidden in Remotion "
                        "(use individual translate/scale/rotate driven by useCurrentFrame)."
                    ),
                }
            )
        for m in KEYFRAMES_RE.finditer(no_comments):
            line_no = _line_for_offset(no_comments, m.start())
            errors.append(
                {
                    "rule": "forbidden_keyframes",
                    "file": rel_path,
                    "line": line_no,
                    "message": f"CSS @keyframes at {rel_path}:{line_no} is forbidden in Remotion.",
                }
            )

        # 6. Numeric <Circle padding={N}>
        for m in NUMERIC_CIRCLE_PADDING_RE.finditer(no_comments):
            line_no = _line_for_offset(no_comments, m.start())
            errors.append(
                {
                    "rule": "numeric_circle_padding",
                    "file": rel_path,
                    "line": line_no,
                    "message": (
                        f"Numeric <Circle padding={{N}}> at {rel_path}:{line_no}; "
                        "use object form padding={{ top, right, bottom, left }}."
                    ),
                }
            )

        # 7. Hardcoded durationInFrames={1234} literal in Root.tsx
        if fpath.name == "Root.tsx":
            for m in HARDCODED_DURATION_RE.finditer(no_comments):
                line_no = _line_for_offset(no_comments, m.start())
                errors.append(
                    {
                        "rule": "hardcoded_root_duration",
                        "file": rel_path,
                        "line": line_no,
                        "message": (
                            f"Hardcoded durationInFrames={{{m.group(1)}}} in {rel_path}:{line_no}; "
                            "bind to TOTAL_DURATION_FRAMES or TIMELINE_ACTS."
                        ),
                    }
                )

        # 8a. External http(s):// media/font URLs
        for m in HTTP_URL_RE.finditer(no_comments):
            url = m.group(1)
            if any(url.startswith(prefix) for prefix in ALLOWED_XML_NS_PREFIXES):
                continue
            line_no = _line_for_offset(no_comments, m.start())
            errors.append(
                {
                    "rule": "external_url",
                    "file": rel_path,
                    "line": line_no,
                    "message": f"External URL '{url}' at {rel_path}:{line_no}; bundle assets offline via staticFile().",
                }
            )

        # 8b. Unwhitelisted or forbidden staticFile("assets/...")
        for m in STATIC_ASSET_RE.finditer(no_comments):
            asset_rel = m.group(1).strip()
            asset_name = Path(asset_rel).name
            line_no = _line_for_offset(no_comments, m.start())
            if asset_name in forbidden_assets or asset_rel in forbidden_assets:
                errors.append(
                    {
                        "rule": "forbidden_asset_ref",
                        "file": rel_path,
                        "line": line_no,
                        "message": f"Forbidden asset 'assets/{asset_rel}' referenced at {rel_path}:{line_no}.",
                    }
                )
            elif (combined_whitelist or has_theme_whitelist) and (
                asset_rel not in combined_whitelist and asset_name not in combined_whitelist
            ):
                errors.append(
                    {
                        "rule": "unwhitelisted_asset_ref",
                        "file": rel_path,
                        "line": line_no,
                        "message": (
                            f"Unwhitelisted staticFile('assets/{asset_rel}') at {rel_path}:{line_no}; "
                            "register via `plot-explainer prep-assets`."
                        ),
                    }
                )

    return {
        "ok": len(errors) == 0,
        "project_dir": str(project_dir),
        "manifest_path": str(resolved_manifest) if resolved_manifest else None,
        "files_scanned": len(files),
        "errors": errors,
    }


def _run_node_data_check(ts_file: Path) -> List[str]:
    """Run Node --experimental-strip-types check on exported TOTALS / verifyData if node exists."""
    node_bin = shutil.which("node")
    if not node_bin:
        return []
    js_probe = (
        "import { pathToFileURL } from 'node:url';\n"
        "const mod = await import(pathToFileURL(process.argv[1]).href);\n"
        "if (typeof mod.verifyData === 'function') { await mod.verifyData(); }\n"
        "if (typeof mod.assertDataInvariants === 'function') { await mod.assertDataInvariants(); }\n"
        "const seen = new WeakSet();\n"
        "function scan(val, path) {\n"
        "  if (typeof val === 'number' && !Number.isFinite(val)) {\n"
        "    throw new Error(`Non-finite number at ${path}: ${val}`);\n"
        "  }\n"
        "  if (val && typeof val === 'object') {\n"
        "    if (seen.has(val)) return;\n"
        "    seen.add(val);\n"
        "    for (const [k, v] of Object.entries(val)) scan(v, `${path}.${k}`);\n"
        "  }\n"
        "}\n"
        "if (mod.TOTALS !== undefined) scan(mod.TOTALS, 'TOTALS');\n"
        "if (mod.VERIFIED_FACTS !== undefined) scan(mod.VERIFIED_FACTS, 'VERIFIED_FACTS');\n"
    )
    proc = subprocess.run(
        [node_bin, "--experimental-strip-types", "--input-type=module", "-e", js_probe, str(ts_file)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        # Allow pure type-only imports to fail cleanly only if external npm package isn't installed
        if "ERR_MODULE_NOT_FOUND" in detail and "node_modules" not in detail:
            return [f"Node module resolution failed in {ts_file.name}: {detail.splitlines()[-1]}"]
        return [f"Node invariant check failed in {ts_file.name}: {detail}"]
    return []


def verify_data(
    project_dir: Path,
    file_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate src/data/*.ts files for banned *Billion/*Million fields and Node invariants."""
    if file_path is not None:
        targets = [file_path]
    else:
        data_dir = project_dir / "src" / "data"
        targets = sorted(
            p for p in data_dir.glob("*.ts") if p.name != "timeline.generated.ts"
        ) if data_dir.exists() else []

    errors: List[Dict[str, Any]] = []
    checked_files: List[str] = []

    for ts_file in targets:
        if not ts_file.exists():
            raise FileNotFoundError(f"Data file not found: {ts_file}")
        rel = str(ts_file.relative_to(project_dir)) if ts_file.is_relative_to(project_dir) else str(ts_file)
        checked_files.append(rel)
        raw = ts_file.read_text(encoding="utf-8")
        no_comments = _strip_comments_preserve_lines(raw)

        for m in BANNED_EN_MAGNITUDE_RE.finditer(no_comments):
            line_no = _line_for_offset(no_comments, m.start())
            errors.append(
                {
                    "rule": "banned_english_magnitude_field",
                    "file": rel,
                    "line": line_no,
                    "message": (
                        f"Banned field/identifier '{m.group(1)}' at {rel}:{line_no}; "
                        "use native CJK units (*Yi / *Wan) or pre-formatted strings."
                    ),
                }
            )

        for m in CONCAT_MAGNITUDE_BUG_RE.finditer(no_comments):
            line_no = _line_for_offset(no_comments, m.start())
            errors.append(
                {
                    "rule": "string_concat_magnitude",
                    "file": rel,
                    "line": line_no,
                    "message": f"Suspicious magnitude string-concat '{m.group(0)}' at {rel}:{line_no}.",
                }
            )

        for node_err in _run_node_data_check(ts_file):
            errors.append(
                {
                    "rule": "node_invariant_check",
                    "file": rel,
                    "line": 1,
                    "message": node_err,
                }
            )

    return {
        "ok": len(errors) == 0,
        "project_dir": str(project_dir),
        "checked_files": checked_files,
        "errors": errors,
    }


def register_subparsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p_vd = subparsers.add_parser(
        "verify-data",
        help="Check src/data/*.ts for banned *Billion/*Million fields and Node invariants",
    )
    p_vd.add_argument("--project", required=True, help="Project directory")
    p_vd.add_argument("--file", default=None, help="Specific .ts data file to verify")
    p_vd.add_argument("--json", action="store_true", help="Output JSON result")

    p_lt = subparsers.add_parser(
        "lint-tsx",
        help="Fast static TSX/Remotion linter (Hooks order, manifest leaks, clamp, CSS, assets)",
    )
    p_lt.add_argument("--project", required=True, help="Project directory")
    p_lt.add_argument("--manifest", default=None, help="Optional path to project_manifest.json")
    p_lt.add_argument("--json", action="store_true", help="Output JSON result")


def handle_command(args: argparse.Namespace) -> int:
    if args.command == "verify-data":
        project_dir = Path(args.project).resolve()
        file_path = Path(args.file).resolve() if args.file else None
        res = verify_data(project_dir, file_path=file_path)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if res["ok"] else "FAIL"
            print(f"[verify-data] {status} | files={len(res['checked_files'])}")
            for err in res["errors"]:
                print(f"  - [{err['rule']}] {err['message']}")
        return 0 if res["ok"] else 1

    if args.command == "lint-tsx":
        res = lint_tsx(
            Path(args.project).resolve(),
            manifest_path=Path(args.manifest).resolve() if args.manifest else None,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if res["ok"] else "FAIL"
            print(f"[lint-tsx] {status} | files_scanned={res['files_scanned']}")
            for err in res["errors"]:
                print(f"  - [{err['rule']}] {err['message']}")
        return 0 if res["ok"] else 1

    return 1
