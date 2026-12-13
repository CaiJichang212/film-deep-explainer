#!/usr/bin/env python3
"""Standalone MiMo/Edge TTS config discovery, shared .tts_cache synthesis, and timeline builder."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore

from beats_and_packaging import audit_beats
from manifest_and_assets import PLUGIN_ROOT, atomic_write_text, load_manifest

DEFAULT_API_URL = "https://api.xiaomimimo.com/v1"
DEFAULT_MIMO_MODEL = "mimo-v2.5-tts"
DEFAULT_MIMO_VOICE = "白桦"
DEFAULT_EDGE_VOICE = "zh-CN-YunxiNeural"

_EXPORT_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")
_VAR_REF_RE = re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?")
_CN_DIGIT_MAP = str.maketrans("零一二三四五六七八九", "0123456789")
_YEAR_RE = re.compile(r"([一二][零一二三四五六七八九]{3})")
_CN_DATE_RE = re.compile(
    r"([一二][零一二三四五六七八九]{3})年"
    r"(十[一二]?|[一二三四五六七八九])月"
    r"(三十[一]?|二十[一二三四五六七八九]?|十[一二三四五六七八九]?|[一二三四五六七八九])日"
)
_CN_PERCENT_RE = re.compile(r"百分之([零一二三四五六七八九十百千万两点]+)")
_VOL_MEAN_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_VOL_MAX_RE = re.compile(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")


def redact_secret(value: str) -> str:
    """Redact API keys/secrets safely (never expose raw secret values)."""
    clean = value.strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "***"
    return f"{clean[:3]}***{clean[-3:]}"


def _parse_env_file(path: Path) -> Dict[str, str]:
    env_map: Dict[str, str] = {}
    if not path.exists() or not path.is_file():
        return env_map
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = _EXPORT_RE.match(line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            val = val[1:-1]
        val = _VAR_REF_RE.sub(
            lambda mm: env_map.get(mm.group(1), os.environ.get(mm.group(1), "")),
            val,
        )
        env_map[key] = val
    return env_map


def _parse_toml_file(path: Path) -> Dict[str, Any]:
    if tomllib is None or not path.exists() or not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def resolve_voice_config(
    project_dir: Optional[Path] = None,
    mimo_env_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Resolve standalone TTS config with strict discovery order and secret redaction."""
    cfg: Dict[str, Any] = {
        "provider": "edge_tts",
        "api_key": "",
        "api_url": DEFAULT_API_URL,
        "model": DEFAULT_MIMO_MODEL,
        "voice": DEFAULT_MIMO_VOICE,
        "rate": 1.2,
        "pitch": "1.0",
        "timeout": 90,
        "retries": 2,
        "active_source": "edge_tts_fallback",
        "sources_checked": [],
    }

    explicit_env = mimo_env_path or (
        Path(os.environ["MIMO_ENV_FILE"]).expanduser()
        if os.environ.get("MIMO_ENV_FILE")
        else None
    )

    candidates: List[Tuple[str, Path]] = []
    if explicit_env is not None:
        candidates.append(("env", explicit_env))
    candidates.extend(
        [
            ("env", PLUGIN_ROOT / "config" / "mimo_tts.env"),
            ("toml", PLUGIN_ROOT / "config" / "voice_config.toml"),
            ("toml", Path.home() / ".gemini" / "config" / "film-deep-explainer" / "voice_config.toml"),
            ("env", Path.home() / ".config" / "film-deep-explainer" / "mimo_tts.env"),
        ]
    )

    key_found = False

    def _apply_env(env_map: Dict[str, str], source_label: str) -> None:
        nonlocal key_found
        if not key_found:
            candidate_key = (
                env_map.get("MIMO_TTS_API_KEY") or env_map.get("MIMO_SPEECH_API_KEY") or ""
            ).strip()
            if candidate_key:
                cfg["api_key"] = candidate_key
                cfg["provider"] = "mimo_tts"
                cfg["active_source"] = source_label
                key_found = True
        if env_map.get("MIMO_TTS_API_URL") and cfg["api_url"] == DEFAULT_API_URL:
            cfg["api_url"] = env_map["MIMO_TTS_API_URL"].strip()
        if env_map.get("MIMO_TTS_MODEL") and cfg["model"] == DEFAULT_MIMO_MODEL:
            cfg["model"] = env_map["MIMO_TTS_MODEL"].strip()
        if env_map.get("MIMO_TTS_VOICE") and cfg["voice"] == DEFAULT_MIMO_VOICE:
            cfg["voice"] = env_map["MIMO_TTS_VOICE"].strip()
        if env_map.get("TTS_TIMEOUT"):
            try:
                cfg["timeout"] = int(env_map["TTS_TIMEOUT"])
            except ValueError:
                pass
        if env_map.get("TTS_RETRIES"):
            try:
                cfg["retries"] = int(env_map["TTS_RETRIES"])
            except ValueError:
                pass

    def _apply_toml(toml_data: Dict[str, Any], source_label: str) -> None:
        nonlocal key_found
        default_sec = toml_data.get("default") or {}
        if isinstance(default_sec, dict):
            if default_sec.get("voice_name"):
                cfg["voice"] = str(default_sec["voice_name"]).strip()
            if default_sec.get("rate") is not None:
                cfg["rate"] = float(default_sec["rate"])
            if default_sec.get("pitch") is not None:
                cfg["pitch"] = str(default_sec["pitch"]).strip()

        mimo_sec = (toml_data.get("engines") or {}).get("mimo_tts") or {}
        mimo_opts = mimo_sec.get("options") if isinstance(mimo_sec, dict) else {}
        if isinstance(mimo_opts, dict):
            if not key_found and str(mimo_opts.get("api_key") or "").strip():
                cfg["api_key"] = str(mimo_opts["api_key"]).strip()
                cfg["provider"] = "mimo_tts"
                cfg["active_source"] = source_label
                key_found = True
            if mimo_opts.get("api_url"):
                cfg["api_url"] = str(mimo_opts["api_url"]).strip()
            if mimo_opts.get("model"):
                cfg["model"] = str(mimo_opts["model"]).strip()
            if mimo_opts.get("timeout"):
                cfg["timeout"] = int(mimo_opts["timeout"])
            if mimo_opts.get("retries") is not None:
                cfg["retries"] = int(mimo_opts["retries"])

    for kind, path in candidates:
        exists = path.exists()
        cfg["sources_checked"].append({"kind": kind, "path": str(path), "exists": exists})
        if not exists:
            continue
        if kind == "env":
            _apply_env(_parse_env_file(path), str(path))
        else:
            _apply_toml(_parse_toml_file(path), str(path))

    # Process environment fallback
    proc_key = (
        os.environ.get("MIMO_TTS_API_KEY") or os.environ.get("MIMO_SPEECH_API_KEY") or ""
    ).strip()
    if not key_found and proc_key:
        cfg["api_key"] = proc_key
        cfg["provider"] = "mimo_tts"
        cfg["active_source"] = "process_env"
        key_found = True
    if os.environ.get("MIMO_TTS_API_URL"):
        cfg["api_url"] = os.environ["MIMO_TTS_API_URL"].strip()
    if os.environ.get("MIMO_TTS_MODEL"):
        cfg["model"] = os.environ["MIMO_TTS_MODEL"].strip()
    if os.environ.get("MIMO_TTS_VOICE"):
        cfg["voice"] = os.environ["MIMO_TTS_VOICE"].strip()

    # Project manifest voice defaults (non-secret)
    if project_dir is not None:
        manifest, _ = load_manifest(project_dir=project_dir)
        voice_sec = manifest.get("voice") or {}
        if isinstance(voice_sec, dict):
            if voice_sec.get("voice_name"):
                cfg["voice"] = str(voice_sec["voice_name"]).strip()
            if voice_sec.get("rate") is not None:
                cfg["rate"] = float(voice_sec["rate"])
            if voice_sec.get("pitch") is not None:
                cfg["pitch"] = str(voice_sec["pitch"]).strip()

    if not cfg["api_key"]:
        cfg["provider"] = "edge_tts"
        cfg["active_source"] = "edge_tts_fallback"

    return cfg


def public_voice_summary(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return a secret-redacted dictionary safe to print or serialize."""
    raw_key = str(cfg.get("api_key") or "")
    return {
        "provider": cfg["provider"],
        "active_source": cfg["active_source"],
        "api_key_set": bool(raw_key),
        "api_key_redacted": redact_secret(raw_key),
        "api_url": cfg["api_url"],
        "model": cfg["model"],
        "voice": cfg["voice"],
        "rate": cfg["rate"],
        "pitch": cfg["pitch"],
        "fallback_available": True,
        "fallback_engine": "edge_tts",
        "sources_checked": cfg["sources_checked"],
    }


def resolve_tts_cache_dir(
    project_dir: Path,
    cli_cache_dir: Optional[Path] = None,
    manifest: Optional[Dict[str, Any]] = None,
) -> Path:
    """Resolve shared .tts_cache directory from CLI -> manifest -> series_profile -> project/.tts_cache."""
    if cli_cache_dir is not None:
        return cli_cache_dir.expanduser().resolve()

    if manifest and str(manifest.get("tts_cache_dir") or "").strip():
        p = Path(str(manifest["tts_cache_dir"]).strip()).expanduser()
        return p if p.is_absolute() else (project_dir / p).resolve()

    for search_dir in (project_dir, project_dir.parent):
        if not search_dir.exists():
            continue
        for prof_path in sorted(search_dir.glob("*_series_profile.json")):
            try:
                prof = json.loads(prof_path.read_text(encoding="utf-8"))
                cache_str = str(
                    (prof.get("render_options") or {}).get("tts_cache_dir") or ""
                ).strip()
                if cache_str:
                    p = Path(cache_str).expanduser()
                    return p if p.is_absolute() else (search_dir / p).resolve()
            except Exception:
                continue

    return (project_dir / ".tts_cache").resolve()


def _cn_int_under_100(token: str) -> Optional[int]:
    digits = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if not token:
        return None
    if token in digits:
        return digits[token]
    if token == "十":
        return 10
    if token.startswith("十"):
        ones = digits.get(token[1:])
        return (10 + ones) if ones is not None else None
    if "十" in token:
        parts = token.split("十", 1)
        tens = digits.get(parts[0])
        if tens is None:
            return None
        ones = 0 if not parts[1] else digits.get(parts[1])
        return (tens * 10 + ones) if ones is not None else None
    return None


def _cn_number_to_ascii(token: str) -> Optional[str]:
    """Convert simple Chinese numeral phrases (used in percentages) to Arabic representation."""
    if "点" in token:
        int_part, frac_part = token.split("点", 1)
        int_val = _cn_number_to_ascii(int_part) if int_part else "0"
        if int_val is None or not frac_part:
            return None
        frac_ascii = frac_part.translate(_CN_DIGIT_MAP)
        if not frac_ascii.isdigit():
            return None
        return f"{int_val}.{frac_ascii}"

    if len(token) == 1 or "十" in token:
        val = _cn_int_under_100(token)
        if val is not None:
            return str(val)

    # Support hundreds like 四百九十七 or 二百零五
    if "百" in token and "千" not in token and "万" not in token:
        digits = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
        h_part, rest = token.split("百", 1)
        hundreds = digits.get(h_part)
        if hundreds is None:
            return None
        if not rest:
            return str(hundreds * 100)
        if rest.startswith("零"):
            rem = digits.get(rest[1:])
            return str(hundreds * 100 + rem) if rem is not None else None
        if len(rest) == 1 and rest in digits:
            return str(hundreds * 100 + digits[rest] * 10)
        rem = _cn_int_under_100(rest)
        if rem is not None:
            return str(hundreds * 100 + rem)
    return None


def _format_subtitle_display(
    text: str,
    manifest: Optional[Dict[str, Any]] = None,
) -> str:
    """Format spoken Chinese narration into crisp visual captions (longest-first)."""
    out = text

    # 1. Manifest-declared subtitle_replacements (longest first)
    pairs: List[Tuple[str, str]] = []
    if manifest:
        raw_rep = manifest.get("subtitle_replacements") or []
        if isinstance(raw_rep, dict):
            pairs = [(str(k), str(v)) for k, v in raw_rep.items() if k]
        elif isinstance(raw_rep, list):
            for item in raw_rep:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    pairs.append((str(item[0]), str(item[1])))
                elif isinstance(item, dict) and item.get("from") is not None:
                    pairs.append((str(item["from"]), str(item.get("to", ""))))
    pairs.sort(key=lambda kv: len(kv[0]), reverse=True)
    for src, dst in pairs:
        if src:
            out = out.replace(src, dst)

    # 2. Universal Chinese full date & percentage normalizer (applied BEFORE _YEAR_RE)
    def _replace_date(m: re.Match[str]) -> str:
        year = m.group(1).translate(_CN_DIGIT_MAP)
        month = _cn_int_under_100(m.group(2))
        day = _cn_int_under_100(m.group(3))
        if month is None or day is None:
            return m.group(0)
        return f"{year}年{month}月{day}日"

    def _replace_percent(m: re.Match[str]) -> str:
        num = _cn_number_to_ascii(m.group(1))
        return f"{num}%" if num is not None else m.group(0)

    out = _CN_DATE_RE.sub(_replace_date, out)
    out = _CN_PERCENT_RE.sub(_replace_percent, out)

    # 3. Standalone 4-digit Chinese years
    out = _YEAR_RE.sub(lambda m: m.group(1).translate(_CN_DIGIT_MAP), out)
    return out


def _split_caption_chunks(text: str, max_chars: int = 20) -> List[str]:
    """Split formatted caption text into readable <=20-char chunks along clause punctuation."""
    clean = re.sub(r"\s+", " ", text.strip())
    parts = [p.strip() for p in re.split(r"(?<=[，。；！？：、—])", clean) if p.strip()]
    chunks: List[str] = []
    buf = ""
    for part in parts:
        candidate = (buf + part).strip()
        if len(candidate) <= max_chars:
            buf = candidate
        else:
            if buf:
                chunks.append(buf)
                buf = ""
            if len(part) <= max_chars:
                buf = part
            else:
                tokens = re.findall(r"[A-Za-z0-9.%+-]+|.", part)
                cur = ""
                for tok in tokens:
                    if len(cur) + len(tok) <= max_chars or not cur:
                        cur += tok
                    else:
                        chunks.append(cur.strip())
                        cur = tok
                if cur.strip():
                    buf = cur.strip()
    if buf:
        chunks.append(buf)

    cleaned: List[str] = []
    for ch in chunks:
        c = ch.strip("，。；、：")
        if c:
            cleaned.append(c)
    return cleaned or [clean]


def allocate_caption_timings(
    chunks: Sequence[str],
    start_ms: int,
    audio_end_ms: int,
    act_id: str,
    beat_id: str,
    min_chunk_ms: int = 300,
) -> List[Dict[str, Any]]:
    """Distribute [start_ms, audio_end_ms] across *chunks* reserving trailing headroom.

    Guarantees strict monotonicity: startMs < endMs for every single chunk (no 0ms collapse).
    """
    audio_ms = max(1, audio_end_ms - start_ms)
    n = len(chunks)
    if n == 0:
        return []
    eff_min = min_chunk_ms if audio_ms >= n * min_chunk_ms else max(1, audio_ms // n)
    weights = [max(1, len(re.sub(r"\s+", "", c))) for c in chunks]
    total_weight = sum(weights)

    out: List[Dict[str, Any]] = []
    cap_cursor = start_ms
    for idx, (chunk, w) in enumerate(zip(chunks, weights)):
        if idx == n - 1:
            c_end = audio_end_ms
        else:
            remaining_after = n - 1 - idx
            max_end = audio_end_ms - (remaining_after * eff_min)
            c_dur = int(round((w / total_weight) * audio_ms))
            c_end = min(max_end, cap_cursor + max(eff_min, c_dur))
            c_end = max(cap_cursor + 1, c_end)
        out.append(
            {
                "text": chunk,
                "startMs": cap_cursor,
                "endMs": c_end,
                "timestampMs": (cap_cursor + c_end) // 2,
                "confidence": 1.0,
                "act": act_id,
                "beatId": beat_id,
            }
        )
        cap_cursor = c_end
    return out


def _probe_duration_ms(audio_path: Path) -> int:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        text=True,
    ).strip()
    return int(round(float(out) * 1000.0))


def _check_acoustic_gate(audio_path: Path) -> Tuple[float, float]:
    """Enforce ffmpeg volumedetect gate: mean_volume > -40.0 dB and max_volume > -20.0 dB."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(audio_path),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    stderr = proc.stderr
    m_mean = _VOL_MEAN_RE.search(stderr)
    m_max = _VOL_MAX_RE.search(stderr)
    if not m_mean or not m_max:
        raise RuntimeError(f"Could not parse volumedetect output for {audio_path}")
    mean_db = float(m_mean.group(1))
    max_db = float(m_max.group(1))
    if mean_db <= -40.0 or max_db <= -20.0:
        raise RuntimeError(
            f"Acoustic QA gate failed for {audio_path.name}: "
            f"mean_volume={mean_db} dB (need > -40.0), max_volume={max_db} dB (need > -20.0)"
        )
    return mean_db, max_db


def _synthesize_mimo_raw(text: str, voice_name: str, cfg: Dict[str, Any], beat_id: str) -> bytes:
    base_url = str(cfg["api_url"]).rstrip("/")
    endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "assistant", "content": text}],
        "audio": {"format": "mp3", "voice": voice_name},
    }
    raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    retries = int(cfg.get("retries", 2))
    timeout = int(cfg.get("timeout", 90))
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(endpoint, data=raw_body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
            b64 = (
                (resp_data.get("choices") or [{}])[0]
                .get("message", {})
                .get("audio", {})
                .get("data", "")
            )
            if not b64:
                raise RuntimeError(f"Missing audio payload for {beat_id}")
            audio_bytes = base64.b64decode(b64)
            if not audio_bytes:
                raise RuntimeError(f"Empty decoded audio for {beat_id}")
            return audio_bytes
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (2**attempt))
    raise RuntimeError(f"MiMo TTS failed for {beat_id}: {last_err}")


def _synthesize_edge_raw(text: str, voice_name: str, out_mp3: Path) -> None:
    edge_voice = voice_name if ("Neural" in voice_name or "-" in voice_name) else DEFAULT_EDGE_VOICE
    exe = shutil.which("edge-tts")
    cmd = (
        [exe, "--voice", edge_voice, "--text", text, "--write-media", str(out_mp3)]
        if exe
        else ["python3", "-m", "edge_tts", "--voice", edge_voice, "--text", text, "--write-media", str(out_mp3)]
    )
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def compute_cache_key(
    provider: str,
    voice_name: str,
    speed: float,
    pitch: str,
    text: str,
) -> str:
    """Compute SHA-256 content-addressed TTS cache key."""
    norm_provider = provider.strip().lower()
    norm_voice = voice_name.strip()
    norm_pitch = (pitch or "1.0").strip() or "1.0"
    norm_text = text.strip()
    raw = f"{norm_provider}|{norm_voice}|{float(speed):.3f}|{norm_pitch}|{norm_text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _materialize_beat_audio(
    beat: Dict[str, Any],
    provider: str,
    voice_name: str,
    voice_rate: float,
    voice_pitch: str,
    cfg: Dict[str, Any],
    tts_cache_dir: Path,
    audio_beats_dir: Path,
) -> Tuple[Path, bool]:
    text = str(beat["narration"]).strip()
    bid = str(beat["id"])
    cache_key = compute_cache_key(provider, voice_name, voice_rate, voice_pitch, text)
    hash8 = cache_key[:8]
    out_file = audio_beats_dir / f"{bid}_{hash8}.mp3"

    # Evict stale versions for this beat id
    for old in audio_beats_dir.glob(f"{bid}_*.mp3"):
        if old != out_file:
            old.unlink(missing_ok=True)

    if out_file.exists() and out_file.stat().st_size > 1000:
        return out_file, True

    tts_cache_dir.mkdir(parents=True, exist_ok=True)
    cache_mp3 = tts_cache_dir / f"{cache_key}.mp3"
    cache_meta = tts_cache_dir / f"{cache_key}.json"

    cache_hit = cache_mp3.exists() and cache_mp3.stat().st_size > 1000
    tts_raw_unscaled = True

    if cache_hit:
        if cache_meta.exists():
            try:
                meta = json.loads(cache_meta.read_text(encoding="utf-8"))
                tts_raw_unscaled = bool(meta.get("tts_raw_unscaled", True))
            except Exception:
                tts_raw_unscaled = True
    else:
        fd, tmp_name = tempfile.mkstemp(prefix=f".{cache_key}.", suffix=".mp3", dir=str(tts_cache_dir))
        os.close(fd)
        tmp_mp3 = Path(tmp_name)
        try:
            if provider == "mimo_tts" and cfg.get("api_key"):
                audio_bytes = _synthesize_mimo_raw(text, voice_name, cfg, bid)
                tmp_mp3.write_bytes(audio_bytes)
            else:
                _synthesize_edge_raw(text, voice_name, tmp_mp3)
            os.replace(tmp_mp3, cache_mp3)
            meta_payload = {
                "provider": provider.strip().lower(),
                "voice": voice_name.strip(),
                "speed": round(float(voice_rate), 3),
                "pitch": (voice_pitch or "1.0").strip() or "1.0",
                "tts_raw_unscaled": True,
            }
            atomic_write_text(cache_meta, json.dumps(meta_payload, ensure_ascii=False, indent=2) + "\n")
        except Exception:
            tmp_mp3.unlink(missing_ok=True)
            raise

    audio_beats_dir.mkdir(parents=True, exist_ok=True)
    if tts_raw_unscaled and abs(voice_rate - 1.0) > 0.01:
        fd_out, tmp_out_name = tempfile.mkstemp(prefix=f".{bid}.", suffix=".mp3", dir=str(audio_beats_dir))
        os.close(fd_out)
        tmp_out = Path(tmp_out_name)
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(cache_mp3),
                    "-af",
                    f"atempo={voice_rate:.3f}",
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    "192k",
                    str(tmp_out),
                ],
                check=True,
            )
            os.replace(tmp_out, out_file)
        except Exception:
            tmp_out.unlink(missing_ok=True)
            raise
    else:
        shutil.copy2(cache_mp3, out_file)

    return out_file, cache_hit


def build_audio_timeline(
    project_dir: Path,
    beats_path: Optional[Path] = None,
    tts_cache_dir: Optional[Path] = None,
    workers: int = 6,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Audit beats, synthesize/cache TTS, check acoustic gate, and write timeline + captions."""
    audit_res = audit_beats(project_dir, beats_path=beats_path, dry_run=dry_run)
    if not audit_res["ok"]:
        err_msgs = "; ".join(e["message"] for e in audit_res["errors"][:5])
        raise ValueError(f"Beat audit failed before TTS synthesis: {err_msgs}")

    resolved_beats = Path(audit_res["beats_path"])
    data = json.loads(resolved_beats.read_text(encoding="utf-8"))
    manifest, _ = load_manifest(project_dir=project_dir)
    cfg = resolve_voice_config(project_dir=project_dir)
    resolved_cache_dir = resolve_tts_cache_dir(
        project_dir, cli_cache_dir=tts_cache_dir, manifest=manifest
    )

    provider = str(data.get("voiceEngine") or cfg["provider"] or "mimo_tts")
    if provider == "mimo_tts" and not cfg.get("api_key"):
        provider = "edge_tts"
    voice_name = str(data.get("voiceName") or cfg["voice"] or DEFAULT_MIMO_VOICE)
    voice_rate = float(data.get("voiceRate") or cfg["rate"] or 1.2)
    voice_pitch = str(data.get("voicePitch") or cfg["pitch"] or "1.0")
    fps = int(data.get("fps", 30))

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "provider": provider,
            "voice": voice_name,
            "rate": voice_rate,
            "pitch": voice_pitch,
            "tts_cache_dir": str(resolved_cache_dir),
            "audit": audit_res,
        }

    audio_beats_dir = project_dir / "public" / "audio" / "beats"
    captions_json = project_dir / "public" / "captions" / "captions.json"
    timeline_ts = project_dir / "src" / "data" / "timeline.generated.ts"
    audio_beats_dir.mkdir(parents=True, exist_ok=True)

    beats: List[Dict[str, Any]] = data["beats"]
    beat_files: Dict[str, Path] = {}
    cache_hits = 0

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        future_map = {
            pool.submit(
                _materialize_beat_audio,
                beat,
                provider,
                voice_name,
                voice_rate,
                voice_pitch,
                cfg,
                resolved_cache_dir,
                audio_beats_dir,
            ): str(beat["id"])
            for beat in beats
        }
        for fut in as_completed(future_map):
            bid = future_map[fut]
            out_path, hit = fut.result()
            beat_files[bid] = out_path
            if hit:
                cache_hits += 1

    timeline_beats: List[Dict[str, Any]] = []
    captions: List[Dict[str, Any]] = []
    cursor_ms = 0

    for beat in beats:
        bid = str(beat["id"])
        audio_path = beat_files[bid]
        if not audio_path.exists() or audio_path.stat().st_size <= 1000:
            raise RuntimeError(f"Generated beat audio missing or too small: {audio_path}")
        _check_acoustic_gate(audio_path)
        audio_ms = _probe_duration_ms(audio_path)
        pause_ms = int(beat.get("pauseAfterMs", 320))
        start_ms = cursor_ms
        audio_end_ms = start_ms + audio_ms
        end_ms = audio_end_ms + pause_ms

        start_frame = int(round((start_ms / 1000.0) * fps))
        end_frame = int(round((end_ms / 1000.0) * fps))
        audio_duration_frames = max(1, int(math.ceil((audio_ms / 1000.0) * fps)))
        duration_frames = max(audio_duration_frames, end_frame - start_frame)
        end_frame = start_frame + duration_frames

        subtitle_text = _format_subtitle_display(str(beat["narration"]), manifest=manifest)
        chunks = _split_caption_chunks(subtitle_text, max_chars=20)
        beat_captions = allocate_caption_timings(
            chunks,
            start_ms=start_ms,
            audio_end_ms=audio_end_ms,
            act_id=str(beat["act"]),
            beat_id=bid,
        )
        captions.extend(beat_captions)

        timeline_beats.append(
            {
                "id": bid,
                "act": beat["act"],
                "actIndex": beat.get("actIndex", 0),
                "chapterLabel": beat.get("chapterLabel", beat["act"]),
                "narration": beat["narration"],
                "visualCue": beat.get("visualCue", ""),
                "sfx": beat.get("sfx"),
                "highlightTerms": beat.get("highlightTerms", []),
                "audioFile": f"audio/beats/{audio_path.name}",
                "audioDurationMs": audio_ms,
                "pauseAfterMs": pause_ms,
                "startMs": start_ms,
                "endMs": end_ms,
                "startFrame": start_frame,
                "endFrame": end_frame,
                "durationFrames": duration_frames,
                "audioDurationFrames": audio_duration_frames,
            }
        )
        cursor_ms = end_ms

    timeline_acts: List[Dict[str, Any]] = []
    for act in data.get("acts") or []:
        act_id = str(act["act"])
        act_beats = [b for b in timeline_beats if b["act"] == act_id]
        if not act_beats:
            continue
        start_f = act_beats[0]["startFrame"]
        end_f = act_beats[-1]["endFrame"]
        timeline_acts.append(
            {
                "act": act_id,
                "actIndex": act.get("actIndex", 0),
                "title": act.get("title", act_id),
                "subtitle": act.get("subtitle", ""),
                "startFrame": start_f,
                "endFrame": end_f,
                "durationFrames": end_f - start_f,
                "startMs": act_beats[0]["startMs"],
                "endMs": act_beats[-1]["endMs"],
            }
        )

    total_frames = timeline_beats[-1]["endFrame"] if timeline_beats else 0
    total_ms = timeline_beats[-1]["endMs"] if timeline_beats else 0

    # Strict monotonicity verification across all generated captions
    prev_end = 0
    for cap in captions:
        if not (prev_end <= cap["startMs"] < cap["endMs"] <= total_ms):
            raise RuntimeError(
                f"Caption timing invariant failed at {cap['beatId']}: "
                f"prev_end={prev_end}, start={cap['startMs']}, end={cap['endMs']}, total={total_ms}"
            )
        prev_end = cap["endMs"]

    atomic_write_text(captions_json, json.dumps(captions, ensure_ascii=False, indent=2) + "\n")

    ts_payload = (
        "// AUTO-GENERATED BY plot-explainer build-audio — DO NOT EDIT MANUALLY\n"
        "import type { Caption } from '@remotion/captions';\n\n"
        "export type TimelineBeat = {\n"
        "  readonly id: string;\n"
        "  readonly act: string;\n"
        "  readonly actIndex: number;\n"
        "  readonly chapterLabel: string;\n"
        "  readonly narration: string;\n"
        "  readonly visualCue: string;\n"
        "  readonly sfx: string | null;\n"
        "  readonly highlightTerms: readonly string[];\n"
        "  readonly audioFile: string;\n"
        "  readonly audioDurationMs: number;\n"
        "  readonly pauseAfterMs: number;\n"
        "  readonly startMs: number;\n"
        "  readonly endMs: number;\n"
        "  readonly startFrame: number;\n"
        "  readonly endFrame: number;\n"
        "  readonly durationFrames: number;\n"
        "  readonly audioDurationFrames: number;\n"
        "};\n\n"
        "export type TimelineAct = {\n"
        "  readonly act: string;\n"
        "  readonly actIndex: number;\n"
        "  readonly title: string;\n"
        "  readonly subtitle: string;\n"
        "  readonly startFrame: number;\n"
        "  readonly endFrame: number;\n"
        "  readonly durationFrames: number;\n"
        "  readonly startMs: number;\n"
        "  readonly endMs: number;\n"
        "};\n\n"
        "export type TimelineCaption = Caption & {\n"
        "  readonly act: string;\n"
        "  readonly beatId: string;\n"
        "};\n\n"
        f"export const TIMELINE_FPS = {fps} as const;\n"
        f"export const TOTAL_DURATION_MS = {total_ms} as const;\n"
        f"export const TOTAL_DURATION_FRAMES = {total_frames} as const;\n\n"
        f"export const TIMELINE_ACTS: readonly TimelineAct[] = {json.dumps(timeline_acts, ensure_ascii=False, indent=2)};\n\n"
        f"export const TIMELINE_BEATS: readonly TimelineBeat[] = {json.dumps(timeline_beats, ensure_ascii=False, indent=2)};\n\n"
        f"export const TIMELINE_CAPTIONS: readonly TimelineCaption[] = {json.dumps(captions, ensure_ascii=False, indent=2)};\n"
    )
    atomic_write_text(timeline_ts, ts_payload)

    return {
        "ok": True,
        "dry_run": False,
        "provider": provider,
        "voice": voice_name,
        "rate": voice_rate,
        "pitch": voice_pitch,
        "tts_cache_dir": str(resolved_cache_dir),
        "cache_hits": cache_hits,
        "beats_count": len(timeline_beats),
        "captions_count": len(captions),
        "total_ms": total_ms,
        "total_frames": total_frames,
        "captions_json": str(captions_json),
        "timeline_ts": str(timeline_ts),
    }


def register_subparsers(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p_vc = subparsers.add_parser(
        "voice-config",
        help="Inspect standalone MiMo/Edge TTS configuration with redacted secrets",
    )
    p_vc.add_argument("--project", default=None, help="Optional project directory")
    p_vc.add_argument("--mimo-env", default=None, help="Optional explicit mimo_tts.env path")
    p_vc.add_argument("--json", action="store_true", help="Output JSON result")

    p_ba = subparsers.add_parser(
        "build-audio",
        help="Synthesize/cache TTS beats, run acoustic gate, and emit timeline.generated.ts + captions.json",
    )
    p_ba.add_argument("--project", required=True, help="Project directory")
    p_ba.add_argument("--beats", default=None, help="Optional path to narration_beats.json")
    p_ba.add_argument("--tts-cache-dir", default=None, help="Override shared .tts_cache directory")
    p_ba.add_argument("--workers", type=int, default=6, help="Concurrent TTS synthesis workers")
    p_ba.add_argument("--dry-run", action="store_true", help="Audit & resolve config without synthesizing audio")
    p_ba.add_argument("--json", action="store_true", help="Output JSON result")


def handle_command(args: argparse.Namespace) -> int:
    if args.command == "voice-config":
        cfg = resolve_voice_config(
            project_dir=Path(args.project).resolve() if args.project else None,
            mimo_env_path=Path(args.mimo_env).resolve() if args.mimo_env else None,
        )
        summary = public_voice_summary(cfg)
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(
                f"[voice-config] provider={summary['provider']} | voice={summary['voice']} | "
                f"rate={summary['rate']} | pitch={summary['pitch']} | "
                f"api_key={summary['api_key_redacted'] or 'UNSET'}"
            )
            print(f"  active_source: {summary['active_source']}")
            print(f"  api_url: {summary['api_url']} | model: {summary['model']}")
        return 0

    if args.command == "build-audio":
        res = build_audio_timeline(
            Path(args.project).resolve(),
            beats_path=Path(args.beats).resolve() if args.beats else None,
            tts_cache_dir=Path(args.tts_cache_dir).resolve() if args.tts_cache_dir else None,
            workers=args.workers,
            dry_run=args.dry_run,
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif res["dry_run"]:
            audit = res["audit"]
            print(
                f"[build-audio dry-run] provider={res['provider']} | voice={res['voice']}@{res['rate']}x | "
                f"beats={audit['total_beats']} | est={audit['estimated_minutes']:.2f}m | "
                f"cache={res['tts_cache_dir']}"
            )
        else:
            print(
                f"[build-audio] Synthesized {res['beats_count']} beats ({res['cache_hits']} cache hits), "
                f"{res['captions_count']} captions, {res['total_ms'] / 1000.0:.2f}s ({res['total_frames']} frames)"
            )
        return 0

    return 1
