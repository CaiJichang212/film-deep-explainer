<div align="center">
  <img src="assets/logo.svg" alt="Film &amp; TV Deep Plot Explainer Logo" width="108" />
  <h1>Film &amp; TV Deep Plot Explainer</h1>
  <p>
    <strong>Standalone Antigravity Plugin for Investigative Film &amp; TV Deep-Plot &amp; Popular-Science Explainer Videos</strong>
  </p>
  <p>
    <em>Remotion 4.x Connected-Scenes · Audio-First Zero-Drift Timelines · Declarative Project Manifests · Deterministic TSX &amp; Visual QA</em>
  </p>

  <p>
    <a href="./README.md">简体中文</a> | <strong>English</strong>
  </p>

  <p>
    <a href="https://github.com/CaiJichang212/film-deep-explainer/releases"><img src="https://img.shields.io/badge/Version-v1.0.0-blue?style=flat-square" alt="Version v1.0.0" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License: MIT" /></a>
    <a href="https://github.com/CaiJichang212/film-deep-explainer/stargazers"><img src="https://img.shields.io/github/stars/CaiJichang212/film-deep-explainer?style=flat-square&logo=github" alt="GitHub Stars" /></a>
    <a href="https://github.com/CaiJichang212/film-deep-explainer/network/members"><img src="https://img.shields.io/github/forks/CaiJichang212/film-deep-explainer?style=flat-square&logo=git" alt="GitHub Forks" /></a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/Remotion-4.0.549-0B84F3?style=flat-square" alt="Remotion 4.0.549" />
    <img src="https://img.shields.io/badge/Antigravity-Plugin-8A2BE2?style=flat-square" alt="Antigravity Plugin" />
  </p>

  <p>
    <a href="#features">Features</a> •
    <a href="#workflow">7-Stage Workflow</a> •
    <a href="#benchmarks">Benchmarks</a> •
    <a href="#principles">11 Principles</a> •
    <a href="#quick-start">Quick Start</a> •
    <a href="#voice-config">Voice Setup</a> •
    <a href="#cli-reference">CLI Reference</a> •
    <a href="#structure">Structure</a> •
    <a href="#releases">Releases</a> •
    <a href="#license">License</a>
  </p>
</div>

---

> **One-Line Pitch**: Turn annotated drama/film evidence, episode transcripts, and primary-source research into frame-accurate **1080p/2K/4K Remotion 4.x investigative explainer videos** inside Antigravity — featuring **Audio-First `ffprobe` timelines**, **cross-layer declarative manifests**, **static Hooks/TSX safety gates**, and **Apple Silicon Metal-accelerated rendering**.

<a id="features"></a>
## ✨ Key Features

- **⚡ 100% Standalone & Zero Third-Party Core Python Dependencies**: The `plot-explainer` CLI runs purely on Python 3.11+ stdlib plus system `ffmpeg`/`ffprobe`, shipping self-contained `config/mimo_tts.env.example` and `config/voice_config.toml.example` templates with zero external plugin coupling (optional `edge-tts` package is needed only if falling back to `edge_tts`).
- **🎯 Declarative Cross-Layer Manifest (`content/project_manifest.json`)**: Define per-project `canonical_work_title`, `whitelisted_assets`, `forbidden_assets`, `forbidden_terms`, `unified_tokens`, and `institution_qualifier_rules` once — enforced across both narration scripts (`audit-beats`) and React TSX components (`lint-tsx`).
- **📐 Audio-First Frame Lock & 1920x1080 3-Zone Geometry**: Synthesizes per-beat audio first, probes exact millisecond durations via `ffprobe`, generates `timeline.generated.ts`, and dynamically binds `Root.tsx` durations (`ExplainerMaster` maps `TIMELINE_ACTS` via `ACT_SCENE_COMPONENTS`); protects the top `78px` progress bar, `1824x825px` main stage, and bottom `150px` subtitle zone.
- **🔧 19-Item Error Playbook & 16-Rule Static Linter (`lint-tsx`)**: Catches React Hooks-after-early-return crashes, `*Billion` string-concat magnitude bugs, unclamped `interpolate()`, banned CSS `transform:`/`transition:`/`@keyframes` (use separate `scale`/`translate`/`rotate` props with `output: 'perceptual-scale'` on `scale`), 3-way asset whitelist drift, hardcoded `durationInFrames`, and external URL fetches in `< 0.1s`.
- **🚀 Quantitative Broadcast Layout & Apple Silicon Metal Export**: Includes hardened `EvidencePlate`, `OrgChartTree`, `CalloutRing`, `ScrimBackdropImg`, `BeatAudioTracks`, and dual `16:9` / `4:3` `CoverThumbnail` components; verifies `yuv420p` even dimensions via a 30-frame `ffprobe` probe before `--gl=angle` export.
- **📦 4 Specialized Subagents & Ecosystem Composition**: Bundles `explainer-fact-analyst`, `explainer-packager`, `explainer-beat-architect`, and `explainer-visual-qa`, composing cleanly with `remotion-skills`, `douban-character-kit`, `byted-web-search`, `project-relay`, and `/swarm`.

---

<a id="workflow"></a>
## 📐 7-Stage End-to-End Workflow

```mermaid
flowchart LR
    S0["Stage 0-1 Setup & Audit\ninit-project · prep-assets"] -->|Gate 1| S2["Stage 2-3 Package & Beats\npackager · verify-data · audit-beats"]
    S2 -->|Gate 2| S4["Stage 4-5 Audio & TSX\nbuild-audio · lint-tsx · tsc"]
    S4 --> S6["Stage 6 Visual QA\nsample-qa-frames · Studio"]
    S6 -->|Gate 3| S7["Stage 7 Export & Relay\nrender-final · handoff"]
```

---

<a id="benchmarks"></a>
## ⚡ Production Benchmarks

Measured across a full `24,957`-frame `2K QHD` investigative explainer production workflow:

| Scenario / Bottleneck | Manual Unassisted Workflow | `film-deep-explainer v1.0` |
| :--- | :--- | :--- |
| **Apple Silicon 2K/4K Render** | CPU `swiftshader` consumes `93.4%` of render time, post-encode telemetry hangs `37s`, and fractional `--scale` risks odd `yuv420p` dimensions | Built-in `setDisableTelemetry(true)`, 30-frame `ffprobe` probe, `--gl=angle` Metal GPU preset, and `useMemo` caption precompilation (**2x-2.5x faster rasterization, zero 37s hang**) |
| **React Hooks & Cross-Layer Sync** | Single-frame QA misses post-early-return `useMemo` phase-transition crashes and JSX terminology drift | `lint-tsx` (`<0.1s` static gate across 16 TSX/manifest/asset rules, paired with the 19-item error playbook) + `sample-qa-frames --include-phase-edges` mandatory boundary checks |
| **Zero-Drift Audio & TTS Safety** | Hardcoded frames drift from voiceover, Arabic years read as cardinals, and short clauses risk `0ms` trailing captions | Dual spoken-Chinese / visual-Arabic caption pipeline, `ffprobe` ms frame-locking (`<=0.015s` A/V delta), and trailing headroom reservation |
| **Sandbox & Scaffold Reliability** | Cross-plugin `.venv` hits sandbox blocks; `npx create-video` fails on CJK paths and `npm 11 EALLOWSCRIPTS` | Pure Python 3.11+ stdlib CLI, workspace-local `_worker_tools.py`, and instant offline `.tmpl` scaffold expansion |

---

<a id="principles"></a>
## 📜 11 Universal Explainer Principles

Documented in [`copywriting-principles.md`](./skills/deep-plot-explainer/references/copywriting-principles.md) and adaptable to crime/legal, finance, historical, or sci-fi explainers via `project_manifest.json`:

1. **High-Stakes 15s Hook**: Lead with contradiction or anomaly; zero channel greetings.
2. **Unified Span & Metric Token**: Lock one canonical phrase per concept via `unified_tokens`.
3. **Honest Source Premise**: Frame frame-captures or public records accurately without fake prop roleplay.
4. **Bounded Estimation & Missing-Data Honesty**: Separate visible floors from imputed bounds; state missing frames honestly.
5. **Structural & Institutional Irony**: Elevate isolated clues into systemic mechanisms.
6. **Spatiotemporal & Physical Triangulation**: Cross-lock claims by time, distance, and physical constraints.
7. **Chronological & Seniority Consistency**: Cross-check prior episodes so timelines and ranks never conflict.
8. **Exact Official Titles & Anti-Jargon**: Enforce canonical titles and plain-spoken terms across beats and JSX.
9. **Distinct Archetype Labeling**: Use vivid descriptive labels without alienating niche slang.
10. **Jurisdiction / Country Qualifiers**: Prefix foreign institutions consistently via `institution_qualifier_rules`.
11. **Everyday Purchasing-Power & Physical Analogies**: Convert abstract macro figures into tangible human-scale comparisons.

---

<a id="quick-start"></a>
## 🚀 Quick Start

### 1. Prerequisites
- **Python 3.11+** (pure stdlib core CLI; `bin/plot-explainer` checks version on launch; `unittest` offline test suite; optional `edge-tts` package for `edge_tts` fallback)
- **Node.js >= 22.13** & **npm** (matches `package.json` `engines.node`; Remotion 4.x and `--experimental-strip-types` verification)
- **FFmpeg / ffprobe** (`brew install ffmpeg`)

### 2. Installation

```bash
# 1) Clone and symlink into Antigravity's global plugins directory
git clone https://github.com/CaiJichang212/film-deep-explainer.git ~/plugins/film-deep-explainer
ln -sfn ~/plugins/film-deep-explainer ~/.gemini/config/plugins/film-deep-explainer

# 2) (Recommended) Symlink the short CLI launcher for single-approval prefix reuse (or invoke <plugin_dir>/bin/plot-explainer directly)
mkdir -p ~/.local/bin
ln -sfn ~/plugins/film-deep-explainer/bin/plot-explainer ~/.local/bin/plot-explainer
command -v plot-explainer || echo "Use ~/.gemini/config/plugins/film-deep-explainer/bin/plot-explainer"
```

### 3. Trigger in Antigravity
- "Use `deep-plot-explainer` to scaffold an investigative video project, verify facts, and lock packaging before writing beats"
- "Run `audit-beats --dry-run`, synthesize audio, and build the zero-drift Remotion timeline"
- "Run `lint-tsx`, sample QA keyframes for visual review, and render 2K MP4 after Studio approval"

### 4. CLI Quick Start

```bash
# 1) Initialize Remotion project, manifest, and zero-approval worker tools
plot-explainer init-project --dir "/path/to/my-explainer" --slug "my-explainer" --title "Deep Explainer" --work-title "《Work Title》"
plot-explainer init-manifest --project "/path/to/my-explainer" --work-title "《Work Title》" --slug "my-explainer"
plot-explainer emit-worker-tools --project "/path/to/my-explainer"

# 2) Validate domain invariants, packaging, and beat script (0 TTS cost)
plot-explainer verify-data --project "/path/to/my-explainer"
plot-explainer lint-packaging --title "Sample Title" --cover-text "Core Hook" --manifest "/path/to/my-explainer/content/project_manifest.json"
plot-explainer audit-beats --project "/path/to/my-explainer" --dry-run --json

# 3) Install npm deps -> build audio timeline -> lint TSX / tsc -> render QA frames -> export 2K MP4
(cd "/path/to/my-explainer" && npm i)
plot-explainer build-audio --project "/path/to/my-explainer" --workers 6
plot-explainer lint-tsx --project "/path/to/my-explainer" --json
(cd "/path/to/my-explainer" && npx --no-install tsc --noEmit)
# render-qa auto-samples frames (per_act=3 + phase edges) when --frames is omitted; pass --frames <csv> from sample-qa-frames for custom sampling:
plot-explainer render-qa --project "/path/to/my-explainer" --out "/path/to/my-explainer/out/qa-frames"
plot-explainer render-final --project "/path/to/my-explainer" --preset 2k --out "/path/to/my-explainer/out/final_2k.mp4"
```

---

<a id="voice-config"></a>
## 🔧 Standalone Voice Setup (MiMo TTS + Edge TTS Fallback)

This plugin operates completely standalone without external plugin dependencies:

1. **Configure MiMo TTS** (gitignored for secret safety):
   ```bash
   cp config/mimo_tts.env.example config/mimo_tts.env
   chmod 600 config/mimo_tts.env
   # Add your MIMO_TTS_API_KEY (or compatible MIMO_SPEECH_API_KEY) in config/mimo_tts.env
   ```
   Key precedence is `MIMO_TTS_API_KEY > MIMO_SPEECH_API_KEY` (discovery order: explicit `--mimo-env`/`MIMO_ENV_FILE` -> plugin `config/mimo_tts.env` -> plugin `config/voice_config.toml` -> `~/.gemini/config/film-deep-explainer/voice_config.toml` -> `~/.config/film-deep-explainer/mimo_tts.env` -> process env).
2. **Customize Voice, Rate & Pitch** (optional): Copy `config/voice_config.toml.example` to `config/voice_config.toml` or `~/.gemini/config/film-deep-explainer/voice_config.toml` to override `voice_name`, `rate`, or `pitch` (supported on both `edge_tts` and `mimo_tts`). If you set `[engines.mimo_tts.options].api_key` in TOML, `voice-config` also masks it via `redact_secret`.
3. **Edge TTS Fallback**: When no MiMo API key is configured, `build-audio` automatically falls back to `edge_tts` (`zh-CN-YunxiNeural`), which requires the optional external `edge-tts` package (`pip install edge-tts`) and network access on cache miss.
4. **Shared Cache Compatibility (Optional)**: `build-audio --tts-cache-dir <dir>` supports standard SHA-256 `.tts_cache` layouts (`sha256(provider|voice|speed|pitch|text)` + `tts_raw_unscaled` metadata) for instant reuse across revisions.
5. **Inspect Redacted Config**:
   ```bash
   plot-explainer voice-config --json
   ```

---

<a id="cli-reference"></a>
## 📦 Complete 14-Subcommand CLI Reference

<details>
<summary><strong>Click to expand: `plot-explainer` subcommands and flags</strong></summary>

| Subcommand | Key Flags & Defaults | Purpose |
| :--- | :--- | :--- |
| `init-project` | `--dir\|--project <dir>` `--slug <ascii>` `[--title <t>]` `[--work-title <w>]` `[--force]` `[--force-all]` | Expands `.tmpl` Remotion 4.x scaffold; `--force` skips `content/` & `src/components/scenes/` unless `--force-all` |
| `init-manifest` | `--project <dir>` `[--work-title <w>]` `[--slug <ascii>]` `[--force]` | Writes declarative `content/project_manifest.json` |
| `emit-worker-tools` | `--project <dir>` `[--out <path>]` `[--json]` | Emits pure-stdlib `_worker_tools.py` with embedded plugin root (default `<project>/_worker_tools.py`) |
| `voice-config` | `[--project <dir>]` `[--mimo-env <path>]` `[--json]` | Resolves standalone TTS config and outputs redacted summary (masks both `.env` & TOML `api_key`) |
| `prep-assets` | `--project <dir>` `[--recipe <json>]` `[--register-only <names...>]` `[--contact-sheet]` `[--json]` | Backs up originals, crops/enhances via FFmpeg, checks `>=500px` via `struct`, updates whitelist |
| `verify-data` | `--project <dir>` `[--file <ts_path>]` `[--strict]` `[--json]` | Bans `*Billion`/`*Million` keys and checks `TOTALS` via `node --experimental-strip-types` (`--strict` fails if no data files) |
| `lint-packaging` | `--title <t>` `--cover-text <c>` `[--manifest <p>]` `[--json]` | Enforces title `<=40` chars, 15-char hook, cover `<=15` chars, `<=45%` overlap |
| `audit-beats` | `--project <dir>` `[--beats <p>]` `[--manifest <p>]` `[--dry-run]` `[--json]` | Enforces manifest redlines, TTS digit rules, asset whitelist, and runtime estimate (`--dry-run` is compat no-op) |
| `build-audio` | `--project <dir>` `[--beats <p>]` `[--tts-cache-dir <d>]` `[--workers 6]` `[--dry-run]` `[--json]` | Synthesizes audio, probes durations via `ffprobe`, checks loudness, emits `timeline.generated.ts` |
| `lint-tsx` | `--project <dir>` `[--manifest <p>]` `[--json]` | Scans 16 rules (Hooks ordering, manifest redlines, 3-way whitelist, CSS animation props, hardcoded frames, etc.) |
| `sample-qa-frames` | `--project <dir>` `[--per-act 3]` `[--include-phase-edges]` `[--json]` | Samples phase boundary and 55% active-caption QA frames (default `per_act=3`) |
| `render-qa` | `--project <dir>` `[--out out/qa-frames]` `[--frames <csv>]` `[--json]` | Checks `node_modules` + runs `tsc` + `lint-tsx`, then renders keyframe PNGs and `CoverThumbnail` stills (auto-samples if `--frames` omitted) |
| `render-final` | `--project <dir>` `[--preset 1080p\|2k\|4k]` `[--out <mp4>]` `[--probe-only]` `[--json]` | Default `preset=1080p`; runs 30-frame `ffprobe` check, `--gl=angle` render, and A/V + loudness post-QA |
| `handoff` | `--project <dir>` `[--phase "阶段交接"]` `[--next-cmd ""]` `[--json]` | Generates anti-bias `交接报告-YYYY-MM-DD/` documents and `run_state.json` |

</details>

---

<a id="structure"></a>
## 🎯 Repository Structure

<details>
<summary><strong>Click to expand: plugin files and directories</strong></summary>

```text
film-deep-explainer/
├── plugin.json                         # Antigravity plugin manifest
├── pyproject.toml                      # Python >=3.11 zero-runtime-dep config
├── LICENSE                             # MIT License
├── README.md / README_EN.md            # Bilingual documentation
├── assets/logo.svg                     # 256x256 vector logo
├── bin/plot-explainer                  # Symlink-safe bash CLI launcher (checks Python >= 3.11)
├── config/
│   ├── mimo_tts.env.example            # Standalone MiMo TTS env template
│   └── voice_config.toml.example       # Standalone voice, rate & pitch template
├── rules/AGENTS.md                     # Always-on compact rules (no frontmatter, <8 KB)
├── agents/                             # 4 specialized Antigravity subagents (name/description/subagent/mainAgent/tools frontmatter)
│   ├── explainer-fact-analyst.md
│   ├── explainer-packager.md
│   ├── explainer-beat-architect.md
│   └── explainer-visual-qa.md
├── skills/deep-plot-explainer/
│   ├── SKILL.md                        # 7-Stage progressive-disclosure SOP
│   ├── references/                     # 4 on-demand reference playbooks
│   │   ├── copywriting-principles.md   # 11 universal principles + manifest recipes
│   │   ├── visual-layout-rubric.md     # 7 quantitative 1080p layout & cover rules
│   │   ├── error-fix-playbook.md       # 19 production failure modes & guardrails
│   │   └── remotion-patterns.md        # Connected-Scenes / Hooks / GeoJSON / Metal render
│   ├── scripts/                        # Pure-stdlib CLI modules
│   └── resources/remotion_scaffold/    # Standalone Remotion 4.x scaffold (.tmpl + shared TSX)
└── tests/                              # Offline deterministic unittest suite (76 tests)
```

> **Agent Frontmatter Note**: Each `agents/*.md` file defines `name`, `description`, `subagent: true`, `mainAgent: false`, and `tools` (using native tool names `read_file`, `write_file`, `edit_file`, `run_command`, `search_web`). Note that `subagent`, `mainAgent`, and `tools` are convention-based keys assumed for Antigravity subagent loading.

</details>

---

<a id="releases"></a>
## 📈 Release History

| Version | Milestones |
| :--- | :--- |
| **`v1.0`** | **Initial Official Release (`v1.0.0`)**: 7-stage SOP, 14-subcommand pure-stdlib `plot-explainer` CLI, declarative `project_manifest.json` cross-layer gate (`lint-tsx` 16 rules), 26-file hardened Remotion 4.x 3-zone scaffold, 11 universal explainer principles, 4 specialized subagents, and 76 offline deterministic `unittest` tests. |

---

## 🤝 Contributing & Ecosystem

Issues and Pull Requests for new Remotion layout components, genre manifest templates, or static lint rules are welcome! Run the offline test suite:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

### Related Antigravity Open-Source Plugins
- [**NarratoAI Film & TV Narration**](https://github.com/CaiJichang212/film-tv-narration): End-to-end linear episode recap plugin with cross-model visual QA
- [**Douban Character Kit**](https://github.com/CaiJichang212/douban-character-kit): High-speed Douban actor stills & Chinese poster toolkit
- [**GitHub README Writer**](https://github.com/CaiJichang212/github-readme-writer): High-converting bilingual README, offline SPDX, and atomic publish toolkit

If this plugin saves you hours of timeline alignment and Remotion debugging, please consider giving it a **Star ⭐**!

[![Star History Chart](https://api.star-history.com/svg?repos=CaiJichang212/film-deep-explainer&type=Date)](https://star-history.com/#CaiJichang212/film-deep-explainer&Date)

---

<a id="license"></a>
## 📄 License

Released under the [**MIT License**](./LICENSE):

- ✅ **Allowed**: Personal learning, academic research, modification, redistribution, and **Commercial Use**.
- 📌 **Condition**: Retain the original copyright notice and license text in all copies or substantial portions.
