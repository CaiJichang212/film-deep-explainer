# Film & TV Deep Plot Explainer Plugin Rules

1. **Three Unbreakable Invariants**:
   - **Audio-First One-Way Frame Lock**: `content/narration_beats.json` (TTS-safe Chinese text) -> `plot-explainer build-audio` (`ffprobe` ms probe + acoustic check) -> `src/data/timeline.generated.ts` -> `src/Root.tsx` dynamic binding (`TOTAL_DURATION_FRAMES`, `TIMELINE_ACTS`). Never hardcode `durationInFrames` literals in `Root.tsx` or shift visual beats independently of `timeline.generated.ts`.
   - **1920x1080 3-Zone Safety Geometry**: Top `ChapterProgressBar` (`0..78px`), Main Stage (`top: 90, left: 48, right: 48, bottom: 165` = `1824x825px`, single-line `SceneHeader`), Bottom Chinese Subtitle Safe Zone (`930..1080px`, `150px` height). Never let stage cards, watermarks, or labels intrude into `0..78px` or `930..1080px`.
   - **Compile-Time Asset Whitelist & 3 User Approval Gates**: Every image rendered via `staticFile("assets/...")` must exist in `public/assets/`, `WHITELIST_ASSETS` (`src/theme.ts`), and `content/project_manifest.json`. Enforce 3 mandatory gates: **Gate 1** (Plan, fact table & asset whitelist) -> **Gate 2** (Packaging + full `narration_beats.json` + `--dry-run` before live TTS) -> **Gate 3** (Headless keyframe QA + Remotion Studio preview before final MP4 render). Never run `git commit` unless explicitly asked.

2. **Cross-Layer Manifest Enforcement (`content/project_manifest.json`)**:
   - `content/project_manifest.json` is the single declarative source of truth governing **both** `content/narration_beats.json` (`audit-beats`) **and** `src/**/*.{ts,tsx}` (`lint-tsx`).
   - Configure domain vocabulary per project (`canonical_work_title`, `allowed_work_titles`, `whitelisted_assets`, `forbidden_assets`, `excluded_topics`, `forbidden_terms`, `unified_tokens`, `canonical_term_replacements`, `institution_qualifier_rules`) instead of hardcoding show-specific rules globally.
   - Never put canon character names into `forbidden_terms` when only their unapproved photos are banned (`forbidden_assets`).

3. **Remotion & Data Determinism**:
   - All React hooks (`useCurrentFrame`, `useMemo`, `useState`, `useVideoConfig`) MUST execute unconditionally **before** any early `if (op <= 0) return null;` in every component.
   - Drive motion exclusively via `useCurrentFrame()` and clamped `interpolate(..., { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })` using separate CSS `scale` / `translate` / `rotate` style props (with `output: 'perceptual-scale'` on `scale`, checked by `lint-tsx`); CSS `transform:`, `transition:`, `@keyframes`, and runtime `http(s)://` fetches are banned.
   - Never name CJK numeric fields `*Billion` or `*Million` in `VERIFIED_FACTS` or use `${val}0 亿/万` string concatenation; store native Chinese units (`*Yi`, `*Wan`) or pre-formatted strings verified by `plot-explainer verify-data`.

4. **Standalone Audio & Credential Hygiene**:
   - Use standalone `config/mimo_tts.env` (copied from `config/mimo_tts.env.example`, key precedence `MIMO_TTS_API_KEY > MIMO_SPEECH_API_KEY`) and `config/voice_config.toml` (`[default] pitch` supported on both engines), with automatic zero-config `edge_tts` fallback (requires optional `edge-tts` package + network on cache miss) when no MiMo key is present. Never echo, print, or log raw API keys; inspect config only via `plot-explainer voice-config` (masks keys from both `.env` and TOML `engines.mimo_tts.options.api_key`).
   - Keep `narration` TTS input free of Arabic digits (`\d+`) and colloquial thousand-style year phrasings (e.g. `两千年`, `两千零一年`, while allowing durations like `两千多年` or `一千年前`); convert numbers/dates to Arabic digits only in visual `Caption[]` output.

5. **Sandbox Execution Split & CJK Shell Safety**:
   - Resolve CLI via `command -v plot-explainer` or fallback `<plugin_dir>/bin/plot-explainer`. Run Tier-1/local commands inside the standard sandbox (`BypassSandbox: false`): `plot-explainer` (`init-manifest`, `init-project`, `emit-worker-tools`, `voice-config`, `prep-assets`, `verify-data`, `lint-packaging`, `audit-beats`, `lint-tsx`, `sample-qa-frames`, `handoff`), `<project>/_worker_tools.py`, `npx --no-install tsc --noEmit` (after `npm i`), `ffprobe`, `sips`, and local `ffmpeg`.
   - Run **only** network TTS (`plot-explainer build-audio` on cache miss) and headless Chromium commands (`plot-explainer render-qa`, `plot-explainer render-final`, `npx remotion render/still/studio`) as bare single commands with `BypassSandbox: true` (identical `toolSummary`, never `&&` or `;` chains).
   - Always prefix `ls` on CJK directories with `LC_ALL=en_US.UTF-8`.

6. **Zero-Image Coordinator (`< 90k` Context Budget) & Swarm Discipline**:
   - The Coordinator must NEVER call `read_file` on PNG/JPG frames, contact sheets, plugin source scripts, or >300-line JSON/TS files; keep active context `< 90k` tokens and run `plot-explainer handoff` before `> 80k` bloat or phase transitions.
   - Delegate all image/crop/frame inspections (`<= 6-8` images per batch) to `explainer-visual-qa` (use a multimodal-capable model).
   - Before parallel `/swarm` scene authoring (disjoint scene files only), run `plot-explainer prep-assets --project "<project_dir>" --register-only <asset...>` in a single writer step so `WHITELIST_ASSETS` is locked prior to fan-out.
