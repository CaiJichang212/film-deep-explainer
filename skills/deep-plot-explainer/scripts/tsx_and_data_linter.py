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

BANNED_EN_MAGNITUDE_RE = re.compile(
    r"\b([A-Za-z0-9_]*(?:billion|million)s?[A-Za-z0-9_]*)\b",
    re.IGNORECASE,
)
CONCAT_MAGNITUDE_BUG_RE = re.compile(r"\$\{[^}]+\}0\s*[亿万]")
CSS_TRANSITION_TRANSFORM_RE = re.compile(r"\b(transform|transition)\s*:")
KEYFRAMES_RE = re.compile(r"@keyframes\b")
NUMERIC_CIRCLE_PADDING_RE = re.compile(
    r"<Circle\b[^>]*\bpadding\s*=\s*\{\s*\d+(?:\.\d+)?\s*\}", re.DOTALL
)
HARDCODED_DURATION_RE = re.compile(r"durationInFrames\s*=\s*\{\s*(\d+)\s*\}")
STATIC_ASSET_RE = re.compile(
    r"""staticFile\(\s*(?:'/?assets/([^'\n]+)'|"/?assets/([^"\n]+)"|`/?assets/([^`\n]+)`)\s*(?:,|\))"""
)
STATIC_ASSET_CONCAT_RE = re.compile(r"""staticFile\(\s*(['"`])/?assets/\1\s*\+""")
WHITELIST_CAST_RE = re.compile(r"\bas\s+WhitelistAsset\b")
DYNAMIC_ASSET_ALLOWED_FILES = frozenset(
    {"ScrimBackdropImg.tsx", "EvidencePlate.tsx", "CoverThumbnail.tsx"}
)
HTTP_URL_RE = re.compile(r"""['"`](https?://[^'"`\s]+)['"`]""")
HOOK_CALL_RE = re.compile(r"\b(use[A-Z][A-Za-z0-9_]*)\s*\(")
# Keep an annotation-tolerant WHITELIST_ASSETS regex locally so bundled _worker_tools.py
# stays self-contained without cross-module constant coupling.
WHITELIST_THEME_RE = re.compile(
    r"export\s+const\s+WHITELIST_ASSETS(?:\s*:\s*[^=]+)?\s*=\s*\[([^\]]*)\](?:\s*as\s+const)?",
    re.DOTALL,
)
_TS_STR_LITERAL_RE = re.compile(r'"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'')

ALLOWED_XML_NS_PREFIXES = (
    "http://www.w3.org/",
    "https://www.w3.org/",
)

_REGEX_PREV_TOKS = frozenset(
    {
        "=",
        "(",
        "[",
        "{",
        "}",
        ",",
        ":",
        ";",
        "!",
        "&",
        "|",
        "?",
        "^",
        "~",
        "+",
        "-",
        "*",
        "%",
        "<",
        ">",
        "=>",
        "return",
        "throw",
        "case",
        "default",
        "typeof",
        "void",
        "delete",
        "in",
        "instanceof",
        "new",
        "await",
        "yield",
        "else",
        "do",
    }
)

_JSX_PREV_TOKS = frozenset(
    {
        "=",
        "(",
        "[",
        "{",
        ",",
        ":",
        ";",
        "!",
        "&",
        "|",
        "?",
        "=>",
        "return",
        "else",
        "yield",
        "throw",
        "await",
        "case",
        "default",
        "export",
        "typeof",
        "void",
        "delete",
    }
)


def _skip_ws_and_comments(source: str, idx: int) -> int:
    n = len(source)
    while idx < n:
        ch = source[idx]
        if ch.isspace():
            idx += 1
            continue
        if ch == "/" and idx + 1 < n:
            nxt = source[idx + 1]
            if nxt == "/":
                idx += 2
                while idx < n and source[idx] != "\n":
                    idx += 1
                continue
            if nxt == "*":
                idx += 2
                while idx < n and not (source[idx] == "*" and idx + 1 < n and source[idx + 1] == "/"):
                    idx += 1
                idx = idx + 2 if idx + 1 < n else n
                continue
        break
    return idx


def _looks_like_jsx_open_tag(source: str, lt_idx: int) -> bool:
    """Return True if `<` at *lt_idx* starts a JSX opening tag or fragment `<>`."""
    n = len(source)
    j = lt_idx + 1
    if j >= n:
        return False

    # Fragment: <> (allow whitespace inside <>)
    k = j
    while k < n and source[k].isspace():
        k += 1
    if k < n and source[k] == ">":
        return True

    if not (source[j].isalpha() or source[j] in "_$"):
        return False

    paren_d = 0
    brace_d = 0
    bracket_d = 0
    angle_d = 0
    i = j
    while i < n:
        ch = source[i]
        if ch in ("'", '"', "`"):
            q = ch
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == q:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < n and source[i + 1] == "/":
            i += 2
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and source[i + 1] == "*":
            i += 2
            while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                i += 1
            i += 2
            continue

        if ch == "(":
            paren_d += 1
        elif ch == ")":
            if paren_d == 0:
                return False
            paren_d -= 1
        elif ch == "{":
            brace_d += 1
        elif ch == "}":
            if brace_d == 0:
                return False
            brace_d -= 1
        elif ch == "[":
            bracket_d += 1
        elif ch == "]":
            if bracket_d == 0:
                return False
            bracket_d -= 1
        elif paren_d == 0 and brace_d == 0 and bracket_d == 0:
            if ch == "<":
                angle_d += 1
            elif ch == ">":
                if angle_d > 0:
                    angle_d -= 1
                else:
                    return True
            elif angle_d == 0:
                if ch in (",", ";"):
                    return False
                if ch == "=" and i + 1 < n and source[i + 1] == ">":
                    return False
                if (
                    source.startswith("extends", i)
                    and (i == 0 or not (source[i - 1].isalnum() or source[i - 1] in "_$"))
                    and (
                        i + 7 >= n
                        or not (source[i + 7].isalnum() or source[i + 7] in "_$")
                    )
                ):
                    return False
        i += 1
    return False


def _prev_non_ws_char(chars: List[str]) -> Optional[str]:
    for idx in range(len(chars) - 1, -1, -1):
        if not chars[idx].isspace():
            return chars[idx]
    return None


def _lex_tsx(source: str, is_tsx: bool = True) -> Tuple[str, str, str]:
    """Produce 1:1 length-matched (no_comments, masked, masked_with_keys) strings.

    - Comments (`//...`, `/*...*/`) in JS/TS and JSX tag contexts are replaced with spaces.
    - String literals, regex literals, template literal static chunks (keeping `${...}`
      expressions unmasked!), and JSX children text (keeping `{...}` expressions unmasked!)
      are masked with spaces in `masked`.
    - `masked_with_keys` additionally preserves quoted object keys (`{'key': ...}`).
    """
    n = len(source)
    no_comments: List[str] = []
    masked: List[str] = []
    masked_keys: List[str] = []

    mode_stack: List[Dict[str, Any]] = [
        {"kind": "js", "brace_depth": 0, "prev_tok": None, "from_template": False}
    ]
    i = 0

    def _emit_both(text: str, mask_text: Optional[str] = None) -> None:
        m_txt = text if mask_text is None else mask_text
        for c in text:
            no_comments.append(c)
        for c in m_txt:
            masked.append(c)
            masked_keys.append(c)

    def _blank(text: str) -> str:
        return "".join("\n" if c == "\n" else " " for c in text)

    while i < n:
        mode = mode_stack[-1]
        kind = mode["kind"]
        ch = source[i]

        if kind == "template":
            if ch == "\\" and i + 1 < n:
                pair = source[i : i + 2]
                no_comments.extend(pair)
                blank = _blank(pair)
                masked.extend(blank)
                masked_keys.extend(blank)
                i += 2
                continue
            if ch == "`":
                _emit_both("`")
                mode_stack.pop()
                if mode_stack and mode_stack[-1]["kind"] == "js":
                    mode_stack[-1]["prev_tok"] = "lit"
                i += 1
                continue
            if ch == "$" and i + 1 < n and source[i + 1] == "{":
                _emit_both("${")
                mode_stack.append(
                    {"kind": "js", "brace_depth": 0, "prev_tok": "{", "from_template": True}
                )
                i += 2
                continue
            no_comments.append(ch)
            mc = "\n" if ch == "\n" else " "
            masked.append(mc)
            masked_keys.append(mc)
            i += 1
            continue

        if kind == "jsx_children":
            if ch == "{":
                _emit_both("{")
                mode_stack.append(
                    {"kind": "js", "brace_depth": 0, "prev_tok": "{", "from_template": False}
                )
                i += 1
                continue
            if ch == "<":
                if i + 1 < n and source[i + 1] == "/":
                    close_end = source.find(">", i + 2)
                    if close_end != -1:
                        seg = source[i : close_end + 1]
                        _emit_both(seg, _blank(seg))
                        mode_stack.pop()
                        if mode_stack and mode_stack[-1]["kind"] == "js":
                            mode_stack[-1]["prev_tok"] = "lit"
                        i = close_end + 1
                        continue
                if _looks_like_jsx_open_tag(source, i):
                    _emit_both("<")
                    mode_stack.append({"kind": "jsx_tag", "angle_depth": 0})
                    i += 1
                    continue
            # Plain JSX text (quotes and // are literal text here)
            no_comments.append(ch)
            mc = "\n" if ch == "\n" else " "
            masked.append(mc)
            masked_keys.append(mc)
            i += 1
            continue

        if kind == "jsx_tag":
            # Comments inside <Tag /* c */ ...>
            if ch == "/" and i + 1 < n and source[i + 1] == "/":
                start = i
                i += 2
                while i < n and source[i] != "\n":
                    i += 1
                blank = _blank(source[start:i])
                _emit_both(blank, blank)
                continue
            if ch == "/" and i + 1 < n and source[i + 1] == "*":
                start = i
                i += 2
                while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                    i += 1
                if i + 1 < n:
                    i += 2
                blank = _blank(source[start:i])
                _emit_both(blank, blank)
                continue
            if ch in ("'", '"'):
                q = ch
                start = i
                i += 1
                while i < n:
                    if source[i] == "\\" and i + 1 < n:
                        i += 2
                        continue
                    if source[i] == q:
                        i += 1
                        break
                    i += 1
                seg = source[start:i]
                inner_blank = _blank(seg[1:-1]) if len(seg) >= 2 and seg[-1] == q else _blank(seg[1:])
                m_seg = seg[0] + inner_blank + (seg[-1] if len(seg) >= 2 and seg[-1] == q else "")
                _emit_both(seg, m_seg)
                continue
            if ch == "{":
                _emit_both("{")
                mode_stack.append(
                    {"kind": "js", "brace_depth": 0, "prev_tok": "{", "from_template": False}
                )
                i += 1
                continue
            if ch == "<":
                mode["angle_depth"] += 1
                _emit_both("<")
                i += 1
                continue
            if ch == "/" and i + 1 < n and source[i + 1] == ">" and mode["angle_depth"] == 0:
                _emit_both("/>")
                mode_stack.pop()
                if mode_stack and mode_stack[-1]["kind"] == "js":
                    mode_stack[-1]["prev_tok"] = "lit"
                i += 2
                continue
            if ch == ">":
                if mode["angle_depth"] > 0:
                    mode["angle_depth"] -= 1
                    _emit_both(">")
                else:
                    _emit_both(">")
                    mode["kind"] = "jsx_children"
                i += 1
                continue
            _emit_both(ch)
            i += 1
            continue

        # kind == "js"
        if ch.isspace():
            _emit_both(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n:
            nxt = source[i + 1]
            if nxt == "/":
                start = i
                i += 2
                while i < n and source[i] != "\n":
                    i += 1
                blank = _blank(source[start:i])
                _emit_both(blank, blank)
                continue
            if nxt == "*":
                start = i
                i += 2
                while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                    i += 1
                if i + 1 < n:
                    i += 2
                blank = _blank(source[start:i])
                _emit_both(blank, blank)
                continue
            # Regex literal vs division
            prev_tok = mode["prev_tok"]
            if prev_tok is None or prev_tok in _REGEX_PREV_TOKS:
                j = i + 1
                in_class = False
                closed = False
                while j < n:
                    rc = source[j]
                    if rc == "\n":
                        break
                    if rc == "\\" and j + 1 < n and source[j + 1] != "\n":
                        j += 2
                        continue
                    if rc == "[" and not in_class:
                        in_class = True
                    elif rc == "]" and in_class:
                        in_class = False
                    elif rc == "/" and not in_class:
                        j += 1
                        while j < n and source[j].isalpha():
                            j += 1
                        closed = True
                        break
                    j += 1
                if closed:
                    seg = source[i:j]
                    # Mask regex interior while keeping delimiters
                    m_seg = "/" + _blank(seg[1:])
                    _emit_both(seg, m_seg)
                    mode["prev_tok"] = "lit"
                    i = j
                    continue

        if ch in ("'", '"'):
            q = ch
            start = i
            i += 1
            while i < n:
                if source[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if source[i] == q:
                    i += 1
                    break
                i += 1
            seg = source[start:i]
            closed_ok = len(seg) >= 2 and seg[-1] == q
            inner = seg[1:-1] if closed_ok else seg[1:]
            m_seg = q + _blank(inner) + (q if closed_ok else "")
            prev_ch = _prev_non_ws_char(no_comments)
            next_idx = _skip_ws_and_comments(source, i)
            is_obj_key = (
                closed_ok
                and "\n" not in inner
                and prev_ch in ("{", ",")
                and next_idx < n
                and source[next_idx] == ":"
            )
            for c in seg:
                no_comments.append(c)
            for c in m_seg:
                masked.append(c)
            if is_obj_key:
                masked_keys.append(" ")
                masked_keys.extend(inner)
                masked_keys.append(" ")
            else:
                masked_keys.extend(m_seg)
            mode["prev_tok"] = "lit"
            continue

        if ch == "`":
            _emit_both("`")
            mode_stack.append({"kind": "template"})
            i += 1
            continue

        if (
            is_tsx
            and ch == "<"
            and not (i + 1 < n and source[i + 1] in ("<", "="))
            and (mode["prev_tok"] is None or mode["prev_tok"] in _JSX_PREV_TOKS)
            and _looks_like_jsx_open_tag(source, i)
        ):
            _emit_both("<")
            mode_stack.append({"kind": "jsx_tag", "angle_depth": 0})
            i += 1
            continue

        if ch == "{":
            mode["brace_depth"] += 1
            _emit_both("{")
            mode["prev_tok"] = "{"
            i += 1
            continue

        if ch == "}":
            if mode["brace_depth"] == 0 and len(mode_stack) > 1:
                _emit_both("}")
                mode_stack.pop()
                if mode_stack and mode_stack[-1]["kind"] == "js":
                    mode_stack[-1]["prev_tok"] = "}"
                i += 1
                continue
            mode["brace_depth"] = max(0, mode["brace_depth"] - 1)
            _emit_both("}")
            mode["prev_tok"] = "}"
            i += 1
            continue

        # Multi-character operators for accurate prev_tok
        if source.startswith("=>", i):
            _emit_both("=>")
            mode["prev_tok"] = "=>"
            i += 2
            continue
        if source.startswith(("===", "!=="), i):
            op = source[i : i + 3]
            _emit_both(op)
            mode["prev_tok"] = "="
            i += 3
            continue
        if source.startswith(("==", "!=", "<=", ">=", "<<", ">>", "&&", "||", "??", "++", "--"), i):
            op = source[i : i + 2]
            _emit_both(op)
            if op in ("++", "--"):
                mode["prev_tok"] = "inc"
            elif op in ("<=", ">=", "<<", ">>"):
                mode["prev_tok"] = "cmp"
            elif op in ("&&", "||", "??"):
                mode["prev_tok"] = "&"
            else:
                mode["prev_tok"] = "="
            i += 2
            continue

        if ch.isalpha() or ch in "_$":
            start = i
            i += 1
            while i < n and (source[i].isalnum() or source[i] in "_$"):
                i += 1
            ident = source[start:i]
            _emit_both(ident)
            mode["prev_tok"] = ident
            continue

        if ch.isdigit():
            start = i
            i += 1
            while i < n and (source[i].isalnum() or source[i] in "._"):
                i += 1
            num = source[start:i]
            _emit_both(num)
            mode["prev_tok"] = "num"
            continue

        _emit_both(ch)
        mode["prev_tok"] = ch
        i += 1

    return "".join(no_comments), "".join(masked), "".join(masked_keys)


def _strip_comments_preserve_lines(source: str, is_tsx: bool = True) -> str:
    """Remove // and /* */ comments while preserving line count and string/JSX literals."""
    return _lex_tsx(source, is_tsx=is_tsx)[0]


def _mask_strings_preserve_lines(code_no_comments: str, is_tsx: bool = True) -> str:
    """Mask string/JSX text/template static chunks while keeping `${...}` expressions intact."""
    return _lex_tsx(code_no_comments, is_tsx=is_tsx)[1]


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


_HOOK_TOKEN_RE = re.compile(
    r"=>|\bfunction\b|\bif\b|\belse\b|\breturn\b"
    r"|\buse[A-Z][A-Za-z0-9_]*(?=\s*\()"
    r"|[A-Za-z_$][A-Za-z0-9_$]*"
    r"|\{|\}|\(|\)|;|,|:|=|\.|\n"
)


def _detect_hooks_after_early_return(
    masked_code: str, rel_path: str
) -> List[Dict[str, Any]]:
    """Detect React Hook calls (useXxx(...)) occurring after an early return in a function/component."""
    issues: List[Dict[str, Any]] = []

    tokens = [(m.group(0), m.start()) for m in _HOOK_TOKEN_RE.finditer(masked_code)]
    n_toks = len(tokens)
    brace_depth = 0
    paren_depth = 0
    # Stack entries: {"depth": int, "saw_early_return": bool}
    fn_stack: List[Dict[str, Any]] = []
    expect_arrow_brace = False
    in_fn_header = False
    fn_header_paren_depth = 0
    saw_fn_params = False
    # Track active `if` blocks at the top function's body depth
    active_if: Optional[Dict[str, Any]] = None
    prev_sig_tok = ""

    def _next_sig_tok(idx: int) -> str:
        j = idx + 1
        while j < n_toks and tokens[j][0] == "\n":
            j += 1
        return tokens[j][0] if j < n_toks else ""

    for idx, (tok, start_pos) in enumerate(tokens):
        line = _line_for_offset(masked_code, start_pos)

        if tok == "\n":
            if (
                active_if is not None
                and not active_if["has_braces"]
                and not active_if["in_cond"]
                and active_if["saw_body_token"]
                and brace_depth == active_if["target_depth"]
                and paren_depth == active_if["target_paren_depth"]
            ):
                if active_if["saw_return"] and fn_stack:
                    fn_stack[-1]["saw_early_return"] = True
                active_if = None
            continue

        # Arrow brace expectation ONLY applies to the very next non-newline token
        if expect_arrow_brace and tok != "{":
            expect_arrow_brace = False

        if tok == "=>":
            expect_arrow_brace = True
            in_fn_header = False
            prev_sig_tok = tok
            continue

        if tok == "function" and prev_sig_tok != ".":
            in_fn_header = True
            fn_header_paren_depth = 0
            saw_fn_params = False
            if active_if is not None and active_if["awaiting_body"]:
                active_if["awaiting_body"] = False
                active_if["saw_body_token"] = True
            prev_sig_tok = tok
            continue

        if tok == "(":
            paren_depth += 1
            if in_fn_header:
                fn_header_paren_depth += 1
            if active_if is not None:
                if active_if["in_cond"] and not active_if["cond_paren_started"]:
                    active_if["cond_paren_started"] = True
                elif active_if["awaiting_body"]:
                    active_if["awaiting_body"] = False
                    active_if["saw_body_token"] = True
            prev_sig_tok = tok
            continue

        if tok == ")":
            paren_depth = max(0, paren_depth - 1)
            if in_fn_header and fn_header_paren_depth > 0:
                fn_header_paren_depth -= 1
                if fn_header_paren_depth == 0:
                    saw_fn_params = True
            if (
                active_if is not None
                and active_if["in_cond"]
                and active_if["cond_paren_started"]
                and paren_depth == active_if["target_paren_depth"]
            ):
                active_if["in_cond"] = False
                active_if["awaiting_body"] = True
            prev_sig_tok = tok
            continue

        if tok == "{":
            brace_depth += 1
            is_fn_body = False
            if expect_arrow_brace:
                is_fn_body = True
                expect_arrow_brace = False
            elif in_fn_header and saw_fn_params and fn_header_paren_depth == 0:
                is_fn_body = True
                in_fn_header = False

            if is_fn_body:
                fn_stack.append({"depth": brace_depth, "saw_early_return": False})
            elif active_if is not None and active_if["awaiting_body"]:
                active_if["has_braces"] = True
                active_if["awaiting_body"] = False
            prev_sig_tok = tok
            continue

        if tok == "}":
            if (
                active_if is not None
                and active_if["has_braces"]
                and brace_depth == active_if["target_depth"] + 1
            ):
                if active_if["saw_return"] and fn_stack:
                    fn_stack[-1]["saw_early_return"] = True
                active_if = None
            while fn_stack and brace_depth <= fn_stack[-1]["depth"]:
                popped = fn_stack.pop()
                if brace_depth == popped["depth"]:
                    break
            brace_depth = max(0, brace_depth - 1)
            prev_sig_tok = tok
            continue

        if tok == ";":
            if (
                active_if is not None
                and not active_if["has_braces"]
                and not active_if["in_cond"]
            ):
                if active_if["saw_return"] and fn_stack:
                    fn_stack[-1]["saw_early_return"] = True
                active_if = None
            expect_arrow_brace = False
            in_fn_header = False
            prev_sig_tok = tok
            continue

        if tok == "if" and prev_sig_tok != "." and _next_sig_tok(idx) == "(":
            if (
                fn_stack
                and brace_depth == fn_stack[-1]["depth"]
                and active_if is None
            ):
                active_if = {
                    "target_depth": brace_depth,
                    "target_paren_depth": paren_depth,
                    "in_cond": True,
                    "cond_paren_started": False,
                    "awaiting_body": False,
                    "has_braces": False,
                    "saw_return": False,
                    "saw_body_token": False,
                }
            elif active_if is not None and active_if["awaiting_body"]:
                active_if["awaiting_body"] = False
                active_if["saw_body_token"] = True
            prev_sig_tok = tok
            continue

        if tok == "return" and prev_sig_tok != "." and _next_sig_tok(idx) != ":":
            if active_if is not None and not active_if["in_cond"]:
                active_if["awaiting_body"] = False
                active_if["saw_body_token"] = True
                if fn_stack and fn_stack[-1]["depth"] == active_if["target_depth"]:
                    active_if["saw_return"] = True
            prev_sig_tok = tok
            continue

        if active_if is not None and active_if["awaiting_body"]:
            active_if["awaiting_body"] = False
            active_if["saw_body_token"] = True

        # Hook call check (token is `useXxx` followed by `(`)
        if prev_sig_tok != "." and tok.startswith("use") and len(tok) > 3 and tok[3].isupper() and _next_sig_tok(idx) == "(":
            if fn_stack and fn_stack[-1]["saw_early_return"]:
                issues.append(
                    {
                        "rule": "hooks_after_early_return",
                        "file": rel_path,
                        "line": line,
                        "message": (
                            f"React Hook '{tok}()' called after an early 'if (...) return' "
                            f"in {rel_path}:{line} (move all hooks before early returns)."
                        ),
                    }
                )
        prev_sig_tok = tok

    return issues


_STYLE_SCAN_TOK_RE = re.compile(
    r"=>|\.\.\.|[A-Za-z_$][A-Za-z0-9_$]*|'[^']*'|\"[^\"]*\"|`[^`]*`|\{|\}|\(|\)|\[|\]|:|,|\?|=|;|<"
)


def _skip_balanced(tokens: List[Tuple[str, int, int]], idx: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    n = len(tokens)
    while idx < n:
        tok = tokens[idx][0]
        if tok == open_ch:
            depth += 1
        elif tok == close_ch:
            depth -= 1
            if depth == 0:
                return idx + 1
        idx += 1
    return n


def _scan_style_objects(
    no_comments: str, masked: str
) -> Tuple[List[Tuple[str, int]], List[int]]:
    """Find forbidden CSS (`transform`/`transition`) keys in style objects and `scale: interpolate(` calls."""
    tokens = [(m.group(0), m.start(), m.end()) for m in _STYLE_SCAN_TOK_RE.finditer(masked)]
    n = len(tokens)
    forbidden_props: List[Tuple[str, int]] = []
    unscaled_scale_lines: List[int] = []
    seen_forbidden: Set[Tuple[str, int]] = set()
    seen_scale: Set[int] = set()

    def _inspect_object_literal(idx: int) -> int:
        """Inspect `{ ... }` starting at tokens[idx] == '{'; return index after matching '}'."""
        idx += 1
        expecting_key = True
        prev_val_tok: Optional[str] = None
        while idx < n:
            tok, t_start, t_end = tokens[idx]
            if tok == "}":
                return idx + 1
            if tok == "{":
                if prev_val_tok in ("=>",):
                    idx = _skip_balanced(tokens, idx, "{", "}")
                else:
                    idx = _inspect_object_literal(idx)
                expecting_key = False
                prev_val_tok = "}"
                continue
            if tok == "(":
                idx = _skip_balanced(tokens, idx, "(", ")")
                expecting_key = False
                prev_val_tok = ")"
                continue
            if tok == "[":
                idx = _skip_balanced(tokens, idx, "[", "]")
                expecting_key = False
                prev_val_tok = "]"
                continue
            if tok == ",":
                expecting_key = True
                prev_val_tok = ","
                idx += 1
                continue
            if tok == "...":
                expecting_key = False
                prev_val_tok = "..."
                idx += 1
                continue

            if expecting_key:
                key_name: Optional[str] = None
                if tok[0] in ("'", '"', "`") and len(tok) >= 2:
                    raw_key = no_comments[t_start + 1 : t_end - 1]
                    if "${" not in raw_key:
                        key_name = raw_key.strip()
                elif tok[0].isalpha() or tok[0] in "_$":
                    key_name = tok

                nxt_tok = tokens[idx + 1][0] if idx + 1 < n else ""
                if key_name is not None and nxt_tok == ":":
                    line_no = _line_for_offset(no_comments, t_start)
                    if key_name in ("transform", "transition"):
                        sig = (key_name, line_no)
                        if sig not in seen_forbidden:
                            seen_forbidden.add(sig)
                            forbidden_props.append(sig)
                    elif key_name == "scale":
                        if (
                            idx + 3 < n
                            and tokens[idx + 2][0] == "interpolate"
                            and tokens[idx + 3][0] == "("
                        ):
                            open_p = tokens[idx + 3][1]
                            close_p = _find_matching_paren(masked, open_p)
                            if close_p != -1:
                                raw_call = no_comments[open_p : close_p + 1]
                                if "perceptual-scale" not in raw_call and line_no not in seen_scale:
                                    seen_scale.add(line_no)
                                    unscaled_scale_lines.append(line_no)
                    idx += 2
                    expecting_key = False
                    prev_val_tok = ":"
                    continue

                if key_name in ("transform", "transition") and nxt_tok in (",", "}"):
                    line_no = _line_for_offset(no_comments, t_start)
                    sig = (key_name, line_no)
                    if sig not in seen_forbidden:
                        seen_forbidden.add(sig)
                        forbidden_props.append(sig)

                expecting_key = False
                prev_val_tok = tok
                idx += 1
                continue

            prev_val_tok = tok
            idx += 1
        return n

    def _inspect_jsx_style_expr(idx: int) -> int:
        """Inspect `style={ ... }` starting at outer '{'; return index after matching '}'."""
        idx += 1
        depth = 1
        prev_tok: Optional[str] = None
        while idx < n and depth > 0:
            tok = tokens[idx][0]
            if tok == "{":
                if prev_tok == "=>":
                    idx = _skip_balanced(tokens, idx, "{", "}")
                    prev_tok = "}"
                    continue
                idx = _inspect_object_literal(idx)
                prev_tok = "}"
                continue
            if tok == "}":
                depth -= 1
                idx += 1
                break
            prev_tok = tok
            idx += 1
        return idx

    i = 0
    while i < n:
        tok = tokens[i][0]
        prev_tok = tokens[i - 1][0] if i > 0 else None

        # Skip `interface Foo { ... }` declarations
        if tok == "interface" and (prev_tok is None or prev_tok in (";", "{", "}", "export")):
            j = i + 1
            while j < n and tokens[j][0] not in ("{", ";"):
                j += 1
            if j < n and tokens[j][0] == "{":
                i = _skip_balanced(tokens, j, "{", "}")
                continue
            i = j + 1
            continue

        # Skip `type Foo = ...` declarations
        if (
            tok == "type"
            and (prev_tok is None or prev_tok in (";", "{", "}", "export"))
            and i + 1 < n
            and (tokens[i + 1][0][0].isalpha() or tokens[i + 1][0][0] in "_$")
            and tokens[i + 1][0] not in ("=", ":")
        ):
            j = i + 1
            while j < n and tokens[j][0] not in ("=", ";"):
                j += 1
            if j < n and tokens[j][0] == "=":
                j += 1
                bd = pd = brd = 0
                while j < n:
                    t = tokens[j][0]
                    if t == "{":
                        bd += 1
                    elif t == "}":
                        if bd == 0:
                            break
                        bd -= 1
                    elif t == "(":
                        pd += 1
                    elif t == ")":
                        pd = max(0, pd - 1)
                    elif t == "[":
                        brd += 1
                    elif t == "]":
                        brd = max(0, brd - 1)
                    elif t == ";" and bd == 0 and pd == 0 and brd == 0:
                        j += 1
                        break
                    elif (
                        bd == 0
                        and pd == 0
                        and brd == 0
                        and t in ("export", "const", "let", "var", "function", "interface", "type", "return")
                        and j > i + 2
                    ):
                        break
                    j += 1
                i = j
                continue

        # Case 1: JSX `style={...}` attribute
        if (
            tok == "style"
            and i + 2 < n
            and tokens[i + 1][0] == "="
            and tokens[i + 2][0] == "{"
        ):
            i = _inspect_jsx_style_expr(i + 2)
            continue

        # Case 2: Variable/const assignment to `*Style` / `*style*` or `: ...CSSProperties = { ... }`
        if tok[0].isalpha() or tok[0] in "_$":
            is_style_name = "style" in tok.lower()
            is_css_props_type = False
            j = i + 1
            # Scan optional `: TypeAnnotation` until `=`, `;`, or unexpected delimiter
            if j < n and tokens[j][0] == ":":
                j += 1
                ad = pd = bd = brd = 0
                while j < n:
                    t = tokens[j][0]
                    if t == "CSSProperties":
                        is_css_props_type = True
                    if t == "<":
                        ad += 1
                    elif t == ">":
                        ad = max(0, ad - 1)
                    elif t == "(":
                        pd += 1
                    elif t == ")":
                        pd = max(0, pd - 1)
                    elif t == "{":
                        bd += 1
                    elif t == "}":
                        bd = max(0, bd - 1)
                    elif t == "[":
                        brd += 1
                    elif t == "]":
                        brd = max(0, brd - 1)
                    elif ad == 0 and pd == 0 and bd == 0 and brd == 0 and t in ("=", ";", ","):
                        break
                    j += 1
            if (is_style_name or is_css_props_type) and j + 1 < n and tokens[j][0] == "=" and tokens[j + 1][0] == "{":
                i = _inspect_object_literal(j + 1)
                continue

        i += 1

    # Also catch any `scale: interpolate(` outside type/interface (e.g. helper objects)
    for m in re.finditer(r"\bscale\s*:\s*interpolate\s*\(", masked):
        open_p = masked.find("(", m.start())
        close_p = _find_matching_paren(masked, open_p)
        if close_p == -1:
            continue
        raw_call = no_comments[open_p : close_p + 1]
        if "perceptual-scale" not in raw_call:
            line_no = _line_for_offset(no_comments, m.start())
            if line_no not in seen_scale:
                seen_scale.add(line_no)
                unscaled_scale_lines.append(line_no)

    return forbidden_props, sorted(unscaled_scale_lines)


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


def _load_theme_whitelist(project_dir: Path) -> Tuple[Set[str], bool]:
    theme_path = project_dir / "src" / "theme.ts"
    if not theme_path.exists():
        return set(), False
    text = theme_path.read_text(encoding="utf-8")
    m = WHITELIST_THEME_RE.search(text)
    if not m:
        return set(), False
    items = {item.strip() for item in _extract_ts_string_literals(m.group(1)) if item.strip()}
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
    forbidden_assets = set(str(x).strip() for x in (manifest.get("forbidden_assets") or []) if str(x).strip())
    assets_dir = project_dir / "public" / "assets"

    files = sorted([*src_dir.rglob("*.ts"), *src_dir.rglob("*.tsx")])
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    # 3-way whitelist sync & disk checks (PC-5)
    has_any_whitelist = has_theme_whitelist or bool(manifest_assets)
    if has_any_whitelist and theme_assets != manifest_assets:
        only_theme = sorted(theme_assets - manifest_assets)
        only_manifest = sorted(manifest_assets - theme_assets)
        errors.append(
            {
                "rule": "whitelist_out_of_sync",
                "file": "src/theme.ts" if has_theme_whitelist else "content/project_manifest.json",
                "line": 1,
                "message": (
                    "WHITELIST_ASSETS in src/theme.ts is out of sync with manifest whitelisted_assets "
                    f"(only in theme: {only_theme}; only in manifest: {only_manifest})."
                ),
            }
        )

    reported_missing_disk: Set[str] = set()
    for asset_rel in sorted(theme_assets | manifest_assets):
        clean_rel = asset_rel.lstrip("/")
        if not (assets_dir / clean_rel).is_file():
            reported_missing_disk.add(clean_rel)
            errors.append(
                {
                    "rule": "asset_missing_on_disk",
                    "file": f"public/assets/{clean_rel}",
                    "line": 1,
                    "message": f"Whitelisted asset 'public/assets/{clean_rel}' does not exist on disk.",
                }
            )

    synced_whitelist = theme_assets & manifest_assets

    for fpath in files:
        rel_path = str(fpath.relative_to(project_dir))
        raw = fpath.read_text(encoding="utf-8")
        is_tsx = fpath.suffix == ".tsx"
        no_comments, masked, masked_with_keys = _lex_tsx(raw, is_tsx=is_tsx)

        # 1. React Hooks after early return
        if is_tsx or "React" in raw or "useCurrentFrame" in raw:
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
            call_body = masked_with_keys[open_idx : close_idx + 1]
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

        # 5. CSS transform: / transition: / @keyframes in style objects + SC-9 scale: interpolate(
        forbidden_css_props, unscaled_scale_lines = _scan_style_objects(no_comments, masked)
        for prop_name, line_no in forbidden_css_props:
            errors.append(
                {
                    "rule": "forbidden_css_animation_prop",
                    "file": rel_path,
                    "line": line_no,
                    "message": (
                        f"CSS '{prop_name}:' at {rel_path}:{line_no} is forbidden in Remotion "
                        "(use individual translate/scale/rotate driven by useCurrentFrame)."
                    ),
                }
            )
        for line_no in unscaled_scale_lines:
            warnings.append(
                {
                    "rule": "scale_missing_perceptual_scale",
                    "file": rel_path,
                    "line": line_no,
                    "message": (
                        f"'scale: interpolate(...)' at {rel_path}:{line_no} omits "
                        "\"output: 'perceptual-scale'\"."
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

        # 8b. Unwhitelisted, forbidden, dynamic, or disk-missing staticFile("assets/...")
        for m in STATIC_ASSET_RE.finditer(no_comments):
            raw_ref = (m.group(1) or m.group(2) or m.group(3) or "").strip()
            line_no = _line_for_offset(no_comments, m.start())
            if "${" in raw_ref:
                if fpath.name not in DYNAMIC_ASSET_ALLOWED_FILES:
                    errors.append(
                        {
                            "rule": "dynamic_asset_ref",
                            "file": rel_path,
                            "line": line_no,
                            "message": (
                                f"Dynamic staticFile('assets/{raw_ref}') outside typed asset components "
                                f"at {rel_path}:{line_no}; pass a static asset literal or use ScrimBackdropImg/EvidencePlate/CoverThumbnail."
                            ),
                        }
                    )
                continue

            asset_rel = raw_ref.split("?", 1)[0].strip().lstrip("/")
            asset_name = Path(asset_rel).name
            if asset_name in forbidden_assets or asset_rel in forbidden_assets:
                errors.append(
                    {
                        "rule": "forbidden_asset_ref",
                        "file": rel_path,
                        "line": line_no,
                        "message": f"Forbidden asset 'assets/{asset_rel}' referenced at {rel_path}:{line_no}.",
                    }
                )
            elif has_any_whitelist and (
                asset_rel not in synced_whitelist and asset_name not in synced_whitelist
            ):
                errors.append(
                    {
                        "rule": "unwhitelisted_asset_ref",
                        "file": rel_path,
                        "line": line_no,
                        "message": (
                            f"Unwhitelisted staticFile('assets/{asset_rel}') at {rel_path}:{line_no}; "
                            "asset must be in both theme.ts WHITELIST_ASSETS and manifest whitelisted_assets "
                            "(register via `plot-explainer prep-assets`)."
                        ),
                    }
                )
            elif not (assets_dir / asset_rel).is_file() and not (assets_dir / asset_name).is_file():
                if asset_rel not in reported_missing_disk and asset_name not in reported_missing_disk:
                    reported_missing_disk.add(asset_rel)
                    errors.append(
                        {
                            "rule": "asset_missing_on_disk",
                            "file": rel_path,
                            "line": line_no,
                            "message": f"Referenced asset 'public/assets/{asset_rel}' at {rel_path}:{line_no} is missing on disk.",
                        }
                    )

        for m in STATIC_ASSET_CONCAT_RE.finditer(no_comments):
            if fpath.name not in DYNAMIC_ASSET_ALLOWED_FILES:
                line_no = _line_for_offset(no_comments, m.start())
                errors.append(
                    {
                        "rule": "dynamic_asset_ref",
                        "file": rel_path,
                        "line": line_no,
                        "message": (
                            f"Dynamic concatenated staticFile('assets/' + ...) at {rel_path}:{line_no}; "
                            "pass a static asset literal or use ScrimBackdropImg/EvidencePlate/CoverThumbnail."
                        ),
                    }
                )

        # 8c. Unsafe `as WhitelistAsset` cast bypass (SC-10)
        for m in WHITELIST_CAST_RE.finditer(masked):
            line_no = _line_for_offset(masked, m.start())
            errors.append(
                {
                    "rule": "unsafe_whitelist_cast",
                    "file": rel_path,
                    "line": line_no,
                    "message": (
                        f"Unsafe 'as WhitelistAsset' cast at {rel_path}:{line_no}; "
                        "register the asset via prep-assets instead of casting."
                    ),
                }
            )

    return {
        "ok": len(errors) == 0,
        "project_dir": str(project_dir),
        "manifest_path": str(resolved_manifest) if resolved_manifest else None,
        "files_scanned": len(files),
        "errors": errors,
        "warnings": warnings,
    }


def _get_node_version(node_bin: str) -> Optional[Tuple[int, ...]]:
    """Return parsed (major, minor, patch) tuple from `node --version`, or None."""
    try:
        proc = subprocess.run(
            [node_bin, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    m = re.search(r"v?(\d+)\.(\d+)(?:\.(\d+))?", proc.stdout.strip())
    if not m:
        return None
    return tuple(int(x) for x in m.groups() if x is not None)


_NODE_ERR_LINE_RE = re.compile(
    r"^\s*(?:[A-Za-z]*Error(?:\s*\[[^\]]+\])?:|ERR_[A-Z0-9_]+)"
)


def _extract_node_error_summary(detail: str) -> str:
    lines = [ln.strip() for ln in detail.splitlines() if ln.strip()]
    for ln in lines:
        if _NODE_ERR_LINE_RE.match(ln):
            return ln
    for ln in lines:
        if (
            not ln.startswith("Node.js v")
            and not ln.startswith("at ")
            and not set(ln) <= {"^", "~", " "}
            and ln not in ("{", "}")
        ):
            return ln
    return lines[-1] if lines else "Unknown Node error"


def _run_node_data_check(ts_file: Path) -> Tuple[List[str], List[str]]:
    """Run Node --experimental-strip-types check on exported TOTALS / verifyData if Node >= 22.6."""
    node_bin = shutil.which("node")
    if not node_bin:
        return [], [f"Node.js binary not found; skipped Node invariant check for {ts_file.name}."]

    node_ver = _get_node_version(node_bin)
    if node_ver is not None and node_ver < (22, 6):
        ver_str = ".".join(str(x) for x in node_ver)
        return [], [
            f"Node.js v{ver_str} < 22.6 does not support --experimental-strip-types; "
            f"skipped Node invariant check for {ts_file.name}."
        ]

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
    try:
        proc = subprocess.run(
            [node_bin, "--experimental-strip-types", "--input-type=module", "-e", js_probe, str(ts_file)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return [f"Node invariant check timed out after 60s in {ts_file.name}."], []

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        summary = _extract_node_error_summary(detail)
        enum_hint = ""
        if "ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX" in detail or (
            "enum" in detail.lower() and "strip" in detail.lower()
        ):
            enum_hint = (
                " (TypeScript 'enum' is unsupported in strip-only mode; "
                "use --experimental-transform-types or 'as const' objects)"
            )
        if "ERR_MODULE_NOT_FOUND" in detail and "node_modules" not in detail:
            return [f"Node module resolution failed in {ts_file.name}: {summary}{enum_hint}"], []
        return [f"Node invariant check failed in {ts_file.name}: {summary}{enum_hint}"], []
    return [], []


def verify_data(
    project_dir: Path,
    file_path: Optional[Path] = None,
    strict: bool = False,
) -> Dict[str, Any]:
    """Validate src/data/*.ts files for banned *Billion/*Million fields and Node invariants."""
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    checked_files: List[str] = []

    if file_path is not None:
        targets = [file_path]
    else:
        data_dir = project_dir / "src" / "data"
        if not data_dir.exists():
            targets = []
            entry = {
                "rule": "no_data_files",
                "file": "src/data",
                "line": 1,
                "message": f"Data directory not found: {data_dir} (no data files to verify).",
            }
            if strict:
                errors.append(entry)
            else:
                warnings.append(entry)
        else:
            targets = sorted(
                p for p in data_dir.glob("*.ts") if p.name != "timeline.generated.ts"
            )
            if not targets:
                entry = {
                    "rule": "no_data_files",
                    "file": "src/data",
                    "line": 1,
                    "message": f"No data files (*.ts excluding timeline.generated.ts) found in {data_dir}.",
                }
                if strict:
                    errors.append(entry)
                else:
                    warnings.append(entry)

    for ts_file in targets:
        if not ts_file.exists():
            raise FileNotFoundError(f"Data file not found: {ts_file}")
        rel = str(ts_file.relative_to(project_dir)) if ts_file.is_relative_to(project_dir) else str(ts_file)
        checked_files.append(rel)
        raw = ts_file.read_text(encoding="utf-8")
        no_comments, _masked, masked_with_keys = _lex_tsx(raw, is_tsx=False)

        for m in BANNED_EN_MAGNITUDE_RE.finditer(masked_with_keys):
            line_no = _line_for_offset(masked_with_keys, m.start())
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

        node_errs, node_warns = _run_node_data_check(ts_file)
        for node_err in node_errs:
            errors.append(
                {
                    "rule": "node_invariant_check",
                    "file": rel,
                    "line": 1,
                    "message": node_err,
                }
            )
        for node_warn in node_warns:
            warnings.append(
                {
                    "rule": "node_check_skipped",
                    "file": rel,
                    "line": 1,
                    "message": node_warn,
                }
            )

    return {
        "ok": len(errors) == 0,
        "project_dir": str(project_dir),
        "checked_files": checked_files,
        "errors": errors,
        "warnings": warnings,
    }


def register_subparsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p_vd = subparsers.add_parser(
        "verify-data",
        help="Check src/data/*.ts for banned *Billion/*Million fields and Node invariants",
    )
    p_vd.add_argument("--project", required=True, help="Project directory")
    p_vd.add_argument("--file", default=None, help="Specific .ts data file to verify")
    p_vd.add_argument(
        "--strict",
        action="store_true",
        help="Fail if src/data is missing or contains no verifiable .ts files",
    )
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
        res = verify_data(project_dir, file_path=file_path, strict=bool(getattr(args, "strict", False)))
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if res["ok"] else "FAIL"
            print(f"[verify-data] {status} | files={len(res['checked_files'])}")
            for err in res["errors"]:
                print(f"  - [{err['rule']}] {err['message']}")
            for warn in res.get("warnings", []):
                print(f"  ! [{warn['rule']}] {warn['message']}")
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
            for warn in res.get("warnings", []):
                print(f"  ! [{warn['rule']}] {warn['message']}")
        return 0 if res["ok"] else 1

    return 1
