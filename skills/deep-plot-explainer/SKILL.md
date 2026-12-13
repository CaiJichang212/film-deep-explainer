---
name: deep-plot-explainer
description: >-
  End-to-end Remotion 4.x investigative film/TV deep-plot & popular-science
  explainer video production workflow. Handles source material audit, primary
  fact verification, Packaging-First titles/covers, declarative manifest linting,
  Audio-First MiMo/Edge TTS synthesis with ffprobe zero-drift timelines,
  Connected-Scenes React/TSX motion graphics, multi-keyframe visual QA, and
  2K/4K Apple Silicon H.264 rendering. Use when creating deep plot analysis,
  clue-breakdown, or investigative explainer videos from drama/film materials
  (影视剧情深度分析、科普推理视频、逐帧拉片深度解读、Remotion 深度讲解视频).
---

# Deep Plot Explainer (7-Stage Remotion Production SOP)

将影视标注素材、剧集台词与权威考据转化为 **音画字幕零漂移的 1080p/2K/4K Remotion 深度科普推理视频**。

> **不要花轮次去读脚本源码探参，全部子命令参数已内联在下文。**
> 先检查 `command -v plot-explainer`；若未配置 `~/.local/bin/plot-explainer` 软链接，则回退使用 `<plugin_dir>/bin/plot-explainer <subcmd> ...`（如 `~/.gemini/config/plugins/film-deep-explainer/bin/plot-explainer`）。纯 stdlib 流程亦可直接运行 `<project>/_worker_tools.py <subcmd>`（已内嵌插件根目录）。

## 生态协同（按需组合，不重复造轮子）

- **`remotion-skills`**：按需读取 `remotion-captions`、`remotion-interactivity`、`remotion-markup`、`remotion-render`，专注 Remotion 原语细节；本插件补充 3-Zone 布局、Hooks 安全、离线 GeoJSON 与音频锁帧约束。
- **`douban-character-kit`**：补充人物剧照/官方海报（须经 Gate 1 白名单授权）。
- **`byted-web-search` / `search_web`**：核验现实历史、法律、财经与机构公开史料（若用户要求仅用一手素材则跳过）。
- **`project-relay`**：长项目跨会话交接时配合 `plot-explainer handoff` 输出反偏差交接包。
- **`/swarm`**：多幕并行制作时严格按场景文件分片（`ActX*.tsx` 零重叠），并发前先由单写者执行 `plot-explainer prep-assets --project "<project_dir>" --register-only <asset...>` 锁定 `WHITELIST_ASSETS`。

---

## 7-Stage 标准流水线

### Stage 0: 初始化项目与声明式清单（沙盒零审批）
1. 脚手架化新项目（自动使用 ASCII slug 与 `.tmpl` 安全替换，适配中文目录）并初始化清单与零审批工具：
   ```bash
   plot-explainer init-project --dir "<project_dir>" --slug "<ascii-slug>" --title "<项目名>" --work-title "《作品名》"
   plot-explainer init-manifest --project "<project_dir>" --work-title "《作品名》" --slug "<ascii-slug>"
   plot-explainer emit-worker-tools --project "<project_dir>"
   plot-explainer voice-config --project "<project_dir>" --json
   ```
2. 独立语音凭证：`cp config/mimo_tts.env.example config/mimo_tts.env`（`chmod 600`，密钥优先级 `MIMO_TTS_API_KEY > MIMO_SPEECH_API_KEY`）并可选配置 `config/voice_config.toml`（支持双引擎 `pitch`；`voice-config` 会同时脱敏 `.env` 与 TOML `engines.mimo_tts.options.api_key`）。无 MiMo Key 时自动降级零配置 `edge_tts`（需已安装可选 `edge-tts` 包且可联网）。

### Stage 1: 一手素材盘点、权威考据与素材清洗（Gate 1）
1. 委派 `explainer-fact-analyst` 审计输入截图/标注/前情字幕，并用其内置 `search_web` 核验法律、历史、经济原始出处（若需 `byted-web-search` 补充检索可由主控按需调用），输出结构化事实表与允许/禁用清单。
2. 写入 `content/project_manifest.json`（参见 [copywriting-principles.md](./references/copywriting-principles.md) 的跨题材声明式配置配方）。
3. 清洗裁切截图（去除播放器标题栏/进度条/角标，自动备份至 `out/originals-backup/`）并注册白名单：
   ```bash
   plot-explainer prep-assets --project "<project_dir>" --recipe "<crop_recipe.json>"
   ```
4. 由 `explainer-visual-qa` 抽检联系表确认无文字裁切与水印残留。
5. **Gate 1（人工审批）**：向用户呈现全片分幕规划、核验事实表与资产白名单，锁定后进入下一阶段。

### Stage 2: Packaging-First 标题与封面策划
1. 委派 `explainer-packager` 基于确认的分幕规划生成 3 组「标题 × 封面短字 × 前 15s Hook × 剧透红线」候选方案。
2. 执行确定性校验：
   ```bash
   plot-explainer lint-packaging --title "<标题>" --cover-text "<封面字>" --manifest "<project_dir>/content/project_manifest.json" --json
   ```

### Stage 3: 强类型数据建模与分拍讲稿审计（Gate 2）
1. 委派 `explainer-beat-architect` 编写 `src/data/*Data.ts`（及离线 GeoJSON，如适用）与 `content/narration_beats.json`，遵循 [copywriting-principles.md](./references/copywriting-principles.md) 11 条通用准则。
2. 运行确定性数据不变量与讲稿红线/时长预估校验（零 TTS 额度消耗）：
   ```bash
   plot-explainer verify-data --project "<project_dir>"
   plot-explainer audit-beats --project "<project_dir>" --dry-run --json
   ```
3. **Gate 2（人工审批）**：向用户展示选定 Packaging 方案、分幕节奏时长预估与完整讲稿摘要，确认后再合成语音。

### Stage 4: Audio-First 语音合成与零漂移时间轴生成
1. 合成音频、用 `ffprobe` 实测毫秒时长、执行响度/静音门禁并生成 `public/captions/captions.json` 与 `src/data/timeline.generated.ts`（缓存未命中需联网时单条命令使用 `BypassSandbox: true`）：
   ```bash
   plot-explainer build-audio --project "<project_dir>" --workers 6
   ```
   > 兼容标准 SHA-256 `.tts_cache` 布局：通过 `--tts-cache-dir` 或 `project_manifest.json` 复用已有原始语音缓存（自动识别 `tts_raw_unscaled` 与 `pitch="1.0"` 避免重复变速）。

### Stage 5: Connected-Scenes 视觉编排与静态门禁
1. 按 [visual-layout-rubric.md](./references/visual-layout-rubric.md) 与 [remotion-patterns.md](./references/remotion-patterns.md) 编写分幕组件与 `CoverThumbnail`（`16:9` + `4:3`），并在 `src/Root.tsx` 的 `ACT_SCENE_COMPONENTS` 注册每一幕（供 `ExplainerMaster` 按 `TIMELINE_ACTS` 映射渲染）。动画禁用 `transform:`/`transition:`/`@keyframes`，改用独立 `scale`/`translate`/`rotate` 样式属性配合夹紧 `interpolate()`（`scale` 须带 `output: 'perceptual-scale'`）。
2. `/swarm` 并行开发前先执行 `plot-explainer prep-assets --project "<project_dir>" --register-only <asset...>`；每个分幕作者独占各自 `ActX*.tsx`。
3. 静态与类型双门禁（先在 `<project_dir>` 执行 `npm i` 安装依赖；`lint-tsx` 沙盒内 `<0.1s` 拦截 Hooks 顺序、跨层红线、未夹紧动画、3-way 白名单同步等 16 条规则——15 类错误 + 1 类 `scale_missing_perceptual_scale` 告警；其余工程/渲染排雷见 19 项 [error-fix-playbook.md](./references/error-fix-playbook.md)）：
   ```bash
   npm i
   plot-explainer lint-tsx --project "<project_dir>" --json
   npx --no-install tsc --noEmit
   ```

### Stage 6: 无头多关键帧视觉 QA 与 Studio 交互预览（Gate 3）
1. 渲染关键帧静态验证图（`render-qa` 需 `BypassSandbox: true`；省略 `--frames` 时会自动按 `per_act=3` 加相位边缘采样，如需自定义采样可先跑 `sample-qa-frames --json` 再把 `frames_csv` 传给 `render-qa --frames <csv>`）：
   ```bash
   plot-explainer sample-qa-frames --project "<project_dir>" --per-act 3 --include-phase-edges --json
   plot-explainer render-qa --project "<project_dir>" --out "<project_dir>/out/qa-frames"
   ```
2. 委派 `explainer-visual-qa`（每批 `<= 6-8` 张图）多模态核验文字截断、安全区侵占、图表重叠与事实单位。
3. 启动预览（裸单命令 `IsDaemon: true, BypassSandbox: true`）：`npx remotion studio --no-open --port=3100`。
4. **Gate 3（人工审批）**：用户确认 Studio 画面与双比例封面后进入成片导出。

### Stage 7: 合理缩放导出、三重终验与会话交接
1. 导出 1080p / 2K / 4K 成片（自动先跑 30 帧 `--frames=0-30` + `ffprobe` 校验 `yuv420p` 偶数像素，再以 `--gl=angle` 导出并执行音画差值、`volumedetect` 与抽帧三重终验；`BypassSandbox: true`）：
   ```bash
   plot-explainer render-final --project "<project_dir>" --preset 2k --out "<project_dir>/out/final_2k.mp4"
   ```
2. 若上下文接近 `80k` tokens 或需跨会话续作，生成反偏差交接报告：
   ```bash
   plot-explainer handoff --project "<project_dir>" --phase "<当前阶段>" --next-cmd "<下一步命令>"
   ```

---

## 全部 14 个 CLI 子命令速查

| 子命令 | 关键参数与默认值 | 作用与沙盒归属 |
| :--- | :--- | :--- |
| `init-project` | `--dir\|--project <dir>` `--slug <ascii>` `[--title <t>]` `[--work-title <w>]` `[--force]` `[--force-all]` | 复制模板并替换占位符，建立标准目录；`--force` 跳过 `content/` 与 `src/components/scenes/`，除非加 `--force-all`（沙盒） |
| `init-manifest` | `--project <dir>` `[--work-title <w>]` `[--slug <ascii>]` `[--force]` | 生成 `content/project_manifest.json` 声明式骨架（沙盒） |
| `emit-worker-tools` | `--project <dir>` `[--out <path>]` `[--json]` | 释放内嵌插件根目录的纯 stdlib `_worker_tools.py`（默认 `<project>/_worker_tools.py`）（沙盒） |
| `voice-config` | `[--project <dir>]` `[--mimo-env <path>]` `[--json]` | 探测并脱敏展示 MiMo（`.env` / TOML `api_key`）与 Edge TTS 配置（沙盒） |
| `prep-assets` | `--project <dir>` `[--recipe <json>]` `[--register-only <names...>]` `[--contact-sheet]` `[--json]` | 备份原图、FFmpeg 裁切增强、`struct` 检尺寸并原子更新白名单（沙盒） |
| `verify-data` | `--project <dir>` `[--file <ts_path>]` `[--strict]` `[--json]` | 禁英制字段名并经 `node --experimental-strip-types` 验算 `TOTALS`；`--strict` 在缺数据时报错（沙盒） |
| `lint-packaging` | `--title <t>` `--cover-text <c>` `[--manifest <p>]` `[--json]` | 校验标题长度、前 15 字钩子、封面重合率 `<=45%` 与禁词（沙盒） |
| `audit-beats` | `--project <dir>` `[--beats <p>]` `[--manifest <p>]` `[--dry-run]` `[--json]` | 检查 11 项红线、TTS 数字规范、白名单并估算分幕时长（`--dry-run` 为兼容空操作）（沙盒） |
| `build-audio` | `--project <dir>` `[--beats <p>]` `[--tts-cache-dir <d>]` `[--workers 6]` `[--dry-run]` `[--json]` | 并发合成音频、`ffprobe` 测时、响度门禁并生成 `timeline.generated.ts`（缓存未命中时 `BypassSandbox`） |
| `lint-tsx` | `--project <dir>` `[--manifest <p>]` `[--json]` | 静态扫描 16 条规则（Hooks、跨层红线、3-way 白名单、CSS 动画、硬编码帧数等）（沙盒） |
| `sample-qa-frames` | `--project <dir>` `[--per-act 3]` `[--include-phase-edges]` `[--json]` | 计算每幕相位边缘与 55% 字幕窗采样帧号（默认 `per_act=3`）（沙盒） |
| `render-qa` | `--project <dir>` `[--out out/qa-frames]` `[--frames <csv>]` `[--json]` | 先过 `tsc` + `lint-tsx`，再渲染 QA 关键帧与封面（省略 `--frames` 时自动采样）（`BypassSandbox`） |
| `render-final` | `--project <dir>` `[--preset 1080p\|2k\|4k]` `[--out <mp4>]` `[--probe-only]` `[--json]` | 默认 `preset=1080p`；30 帧探针 + `--gl=angle` 渲染 + A/V 差值与响度三重终验（`BypassSandbox`） |
| `handoff` | `--project <dir>` `[--phase "阶段交接"]` `[--next-cmd ""]` `[--json]` | 生成 `交接报告-YYYY-MM-DD/` 与 `run_state.json`（沙盒） |
