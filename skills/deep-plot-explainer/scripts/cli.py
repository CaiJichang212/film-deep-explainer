#!/usr/bin/env python3
"""Unified pure-Python-stdlib CLI for the film-deep-explainer Antigravity plugin."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import beats_and_packaging
import manifest_and_assets
import render_and_relay
import tsx_and_data_linter
import voice_and_timeline

SUBMODULE_NAMES = (
    "manifest_and_assets",
    "beats_and_packaging",
    "voice_and_timeline",
    "tsx_and_data_linter",
    "render_and_relay",
    "cli",
)

_WORKER_TOOLS_TEMPLATE = '''#!/usr/bin/env python3
"""Standalone pure-stdlib workspace CLI emitted by `plot-explainer emit-worker-tools`."""

from __future__ import annotations

import importlib.abc
import importlib.util
import sys
from typing import Dict, Optional

_EMBEDDED_PLUGIN_ROOT: str = __EMBEDDED_PLUGIN_ROOT_JSON__
_BUNDLED_MODULES: Dict[str, str] = __MODULES_JSON__


class _BundledFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    _embedded_plugin_root = _EMBEDDED_PLUGIN_ROOT
    _bundled_modules = _BUNDLED_MODULES

    def find_spec(self, fullname: str, path: Optional[object], target: Optional[object] = None):
        if fullname in _BUNDLED_MODULES:
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module) -> None:
        module.__file__ = __file__
        code = compile(_BUNDLED_MODULES[module.__name__], f"<_worker_tools:{module.__name__}>", "exec")
        exec(code, module.__dict__)


def main() -> int:
    if not any(isinstance(f, _BundledFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _BundledFinder())
    import cli
    return cli.main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
'''


def emit_worker_tools(project_dir: Path, output_path: Optional[Path] = None) -> Path:
    """Bundle all pure-stdlib CLI modules into a single standalone <project>/_worker_tools.py."""
    target = output_path or (project_dir / "_worker_tools.py")
    bundled: Dict[str, str] = {}

    main_mod = sys.modules.get("__main__")
    existing_bundle = globals().get("_BUNDLED_MODULES")
    if not (isinstance(existing_bundle, dict) and all(name in existing_bundle for name in SUBMODULE_NAMES)) and main_mod is not None:
        existing_bundle = getattr(main_mod, "_BUNDLED_MODULES", None)
    if not (isinstance(existing_bundle, dict) and all(name in existing_bundle for name in SUBMODULE_NAMES)):
        for finder in sys.meta_path:
            candidate = getattr(finder, "_bundled_modules", None)
            if isinstance(candidate, dict) and all(name in candidate for name in SUBMODULE_NAMES):
                existing_bundle = candidate
                break

    if isinstance(existing_bundle, dict) and all(name in existing_bundle for name in SUBMODULE_NAMES):
        bundled = {name: existing_bundle[name] for name in SUBMODULE_NAMES}
    else:
        for name in SUBMODULE_NAMES:
            mod_file = SCRIPT_DIR / f"{name}.py"
            if not mod_file.exists():
                raise FileNotFoundError(f"Missing CLI module for bundling: {mod_file}")
            bundled[name] = mod_file.read_text(encoding="utf-8")

    embedded_root = str(manifest_and_assets.PLUGIN_ROOT)
    content = _WORKER_TOOLS_TEMPLATE.replace(
        "__EMBEDDED_PLUGIN_ROOT_JSON__",
        json.dumps(embedded_root, ensure_ascii=False),
    ).replace(
        "__MODULES_JSON__",
        json.dumps(bundled, ensure_ascii=False),
    )
    manifest_and_assets.atomic_write_text(target, content)
    os.chmod(target, 0o755)
    return target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plot-explainer",
        description="Standalone Film & TV Deep Plot Explainer CLI (Remotion 4.x + Audio-First TTS)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    manifest_and_assets.register_subparsers(subparsers)
    beats_and_packaging.register_subparsers(subparsers)
    voice_and_timeline.register_subparsers(subparsers)
    tsx_and_data_linter.register_subparsers(subparsers)
    render_and_relay.register_subparsers(subparsers)

    p_ewt = subparsers.add_parser(
        "emit-worker-tools",
        help="Bundle standalone pure-stdlib _worker_tools.py into <project> for sandboxed checks",
    )
    p_ewt.add_argument("--project", required=True, help="Target project directory")
    p_ewt.add_argument("--out", default=None, help="Optional output script path")
    p_ewt.add_argument("--json", action="store_true", help="Output JSON result")

    return parser


_DISPATCH: Dict[str, Callable[[argparse.Namespace], int]] = {
    "init-manifest": manifest_and_assets.handle_command,
    "init-project": manifest_and_assets.handle_command,
    "prep-assets": manifest_and_assets.handle_command,
    "lint-packaging": beats_and_packaging.handle_command,
    "audit-beats": beats_and_packaging.handle_command,
    "voice-config": voice_and_timeline.handle_command,
    "build-audio": voice_and_timeline.handle_command,
    "verify-data": tsx_and_data_linter.handle_command,
    "lint-tsx": tsx_and_data_linter.handle_command,
    "sample-qa-frames": render_and_relay.handle_command,
    "render-qa": render_and_relay.handle_command,
    "render-final": render_and_relay.handle_command,
    "handoff": render_and_relay.handle_command,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        if args.command == "emit-worker-tools":
            project_dir = Path(args.project).resolve()
            out = emit_worker_tools(
                project_dir,
                output_path=Path(args.out).resolve() if args.out else None,
            )
            if args.json:
                print(json.dumps({"ok": True, "worker_tools": str(out)}, ensure_ascii=False, indent=2))
            else:
                print(f"[emit-worker-tools] Wrote standalone {out}")
            return 0

        handler = _DISPATCH.get(args.command)
        if handler is None:
            parser.print_help()
            return 2
        return handler(args)
    except Exception as exc:
        print(f"[error] {args.command}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
