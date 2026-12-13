<div align="center">
  <img src="assets/logo.svg" alt="Film &amp; TV Deep Plot Explainer Logo" width="108" />
  <h1>Film &amp; TV Deep Plot Explainer</h1>
  <p>
    <strong>面向 Antigravity 的独立影视深度解析与科普推理视频插件 · Remotion 4.x · 音频优先零漂移时间轴 · 声明式跨层清单</strong>
  </p>
  <p>
    <em>Standalone Antigravity Plugin for Investigative Film &amp; TV Deep-Plot Explainers — Remotion 4.x Connected-Scenes, Audio-First Zero-Drift Timelines, Declarative Manifests, and Multi-Stage Static &amp; Visual QA.</em>
  </p>

  <p>
    <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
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
    <a href="#features">核心特性</a> •
    <a href="#workflow">7 阶段流水线</a> •
    <a href="#benchmarks">实战效能</a> •
    <a href="#principles">11 条通用准则</a> •
    <a href="#quick-start">快速开始</a> •
    <a href="#voice-config">独立语音配置</a> •
    <a href="#cli-reference">CLI 全命令</a> •
    <a href="#structure">目录结构</a> •
    <a href="#releases">版本演进</a> •
    <a href="#license">开源协议</a>
  </p>
</div>

---

> **一句话定位**：给定剧集标注截图、前情字幕与考据需求，即可在 Antigravity 内全自动完成**事实考据与白名单清洗 → Packaging-First 标题/双比例封面 → 强类型数据与 11 条准则讲稿审计 → 音频优先零漂移时间轴 → Remotion 4.x 三区安全舞台编排 → Hooks/跨层静态门禁与关键帧视觉 QA → Apple Silicon 1080p/2K/4K 成片交付**。

<a id="features"></a>
## ✨ 核心特性

- **⚡ 100% 独立开源 & 核心零第三方 Python 依赖**：核心 CLI (`plot-explainer`) 完全基于 Python 3.11+ 标准库与本地 `ffmpeg`/`ffprobe` 构建，自带 `pyproject.toml`、`config/mimo_tts.env.example` 与 `config/voice_config.toml.example`，开箱即用（仅在无 MiMo Key 走 `edge_tts` 回退时需按需安装外部 `edge-tts` 包）。
- **🎯 声明式跨层清单 (`content/project_manifest.json`)**：按具体作品配置 `canonical_work_title`、`whitelisted_assets`、`forbidden_assets`、`forbidden_terms`、`unified_tokens` 与 `institution_qualifier_rules`；同一份清单同时约束分拍讲稿（`audit-beats`）与 JSX/TS 源码（`lint-tsx`）。
- **📐 音频优先单向锁帧 & 1920×1080 三区安全几何**：先合成音频并用 `ffprobe` 实测毫秒时长生成 `timeline.generated.ts`，再由 `Root.tsx` 动态绑定帧数（`ExplainerMaster` 按 `TIMELINE_ACTS` 映射 `ACT_SCENE_COMPONENTS`），实现音画字幕零漂移；严格锁定顶部 `78px` 进度条、中部 `1824×825px` 舞台与底部 `150px` 中文字幕安全区。
- **🔧 19 项排雷手册 + 16 规则静态门禁 (`lint-tsx`)**：`0.1s` 拦截早期 `return` 后的 React Hooks 顺序崩溃、`*Billion` 字符串拼接错位、未夹紧 `interpolate`、禁用 CSS `transform:`/`transition:`/`@keyframes`（改用独立 `scale`/`translate`/`rotate` 属性及 `scale` 上的 `output: 'perceptual-scale'`）、3-way 白名单失同步、硬编码 `durationInFrames` 与外部网络请求。
- **🚀 7 个量化排版基准 + Apple Silicon Metal 导出**：内置 `EvidencePlate`、`OrgChartTree`、`CalloutRing`、`ScrimBackdropImg`、`BeatAudioTracks` 与 `CoverThumbnail`（16:9 / 4:3）；导出前强制 30 帧 `ffprobe` 探针校验 `yuv420p`，默认 `--gl=angle` 硬件加速光栅化。
- **📦 4 个专职子代理 & 多技能协同**：内置 `explainer-fact-analyst`、`explainer-packager`、`explainer-beat-architect` 与 `explainer-visual-qa`，原生协同 `remotion-skills`、`douban-character-kit`、`byted-web-search`、`project-relay` 与 `/swarm`。

---

<a id="workflow"></a>
## 📐 7 阶段端到端工作流

```mermaid
flowchart LR
    S0["Stage 0-1 建库考据\ninit-project · prep-assets"] -->|Gate 1| S2["Stage 2-3 包装与脚本\npackager · verify-data · audit-beats"]
    S2 -->|Gate 2| S4["Stage 4-5 音频与编排\nbuild-audio · lint-tsx · tsc"]
    S4 --> S6["Stage 6 视觉质检\nsample-qa-frames · Studio"]
    S6 -->|Gate 3| S7["Stage 7 导出与交接\nrender-final · handoff"]
```

---

<a id="benchmarks"></a>
## ⚡ 实战效能对比

基于长篇深度剧情科普视频（`24,957` 帧 / `2K QHD` 实战工程）的真实工程复盘数据：

| 维度 / 痛点场景 | 手工无插件流程 | `film-deep-explainer v1.0` |
| :--- | :--- | :--- |
| **Apple Silicon 2K/4K 渲染** | 默认 CPU `swiftshader` 占总耗时 `93.4%`，尾部遥测超时挂起 `37s`，小数缩放易现奇数像素 `yuv420p` 报错 | 内置 `setDisableTelemetry(true)` + 30 帧 `ffprobe` 探针 + `--gl=angle` Metal GPU 预设 + `useMemo` 预编译字幕高亮（**光栅化提速 2×–2.5×，省去 37s 空等**） |
| **React Hooks 与跨层术语门禁** | 单帧抽检易漏过 `early return` 后置 `useMemo` 跨阶段播放崩溃及 JSX 术语漂移 | `lint-tsx`（`<0.1s` 静态拦截 16 条 TSX/清单/资产规则，对应 19 项排雷手册）+ `sample-qa-frames --include-phase-edges` 跨相位临界帧必测 |
| **音画字幕零漂移与 TTS 读音** | 先写死帧数再配音易漂移，阿拉伯年份误读为“一千九百九十五”，短句尾段易出 `0ms` 字幕 | `build-audio` 口播逐位中文与屏幕阿拉伯字幕双轨解耦 + `ffprobe` 毫秒锁帧（音画误差 `<=0.015s`）+ 尾段时长余量保护 |
| **沙箱兼容与工程初始化** | 跨目录 `.venv` 触发沙箱拦截，`npx create-video` 中文路径与 `npm 11 EALLOWSCRIPTS` 报错 | Python 3.11+ 纯标准库零依赖 CLI + `_worker_tools.py` 沙箱免审校验 + 离线 `.tmpl` 硬化模板秒级展开 |

---

<a id="principles"></a>
## 📜 11 条通用影视科普准则

内置于 [`copywriting-principles.md`](./skills/deep-plot-explainer/references/copywriting-principles.md)，适用于悬疑罪案、金融商战、历史权谋与硬核科幻等任意题材：

1. **高利害冲突 15 秒开篇钩子**：直抛矛盾与反常数字，禁止寒暄开场。
2. **核心时间跨度与度量词统一**：通过 `unified_tokens` 锁定全局唯一表述。
3. **诚实交代素材来源**：区分“逐帧拉片截图/公开镜头”与原件物证。
4. **保守下界与缺失数据诚实声明**：未拍到的镜头直言“未截到”，禁止脑补原件空白。
5. **从个案升维到制度/机制讽刺**：用法律、金融或科学规律解释反常线索。
6. **时空与物理多维交叉印证**：用距离、时间窗与物理重量/成本相互锁死。
7. **跨集时间线与资历因果自洽**：核对前序字幕，杜绝与原作矛盾。
8. **官方职衔与领域术语零失真**：由 `canonical_term_replacements` 与 `forbidden_terms` 双层强制。
9. **鲜明人物原型标签化**：用直观中文标签替代生硬圈层黑话。
10. **涉外机构加注国家/法域前缀**：由 `institution_qualifier_rules` 自动检查。
11. **宏观数字绑定日常购买力与物理尺度**：让移动端观众无需暂停即可感知量级。

---

<a id="quick-start"></a>
## 🚀 快速开始

### 1. 环境准备
- **Python 3.11+**（核心 CLI 纯标准库运行；`bin/plot-explainer` 启动自动校验版本；测试使用内置 `unittest`；若使用 `edge_tts` 回退需额外安装 `pip install edge-tts`）
- **Node.js >= 22.13** & **npm**（匹配 `package.json` `engines.node`，运行 Remotion 4.x 与 `--experimental-strip-types` 数据校验）
- **FFmpeg / ffprobe**（`brew install ffmpeg`）

### 2. 安装插件与短命令启动器

```bash
# 1) 克隆仓库并软链接至 Antigravity 全局插件目录
git clone https://github.com/CaiJichang212/film-deep-explainer.git ~/plugins/film-deep-explainer
ln -sfn ~/plugins/film-deep-explainer ~/.gemini/config/plugins/film-deep-explainer

# 2) （推荐）软链接短命令启动器，一次授权全局复用；未配置时可直接调用 <plugin_dir>/bin/plot-explainer
mkdir -p ~/.local/bin
ln -sfn ~/plugins/film-deep-explainer/bin/plot-explainer ~/.local/bin/plot-explainer
command -v plot-explainer || echo "Use ~/.gemini/config/plugins/film-deep-explainer/bin/plot-explainer"
```

### 3. 在 Antigravity 中直接对话触发
- 「用 `deep-plot-explainer` 为这部影视作品建立独立深度解析工程，先完成考据、标题封面打包与清单配置」
- 「对当前工程执行 `audit-beats --dry-run` 校验，再合成音频并生成零漂移时间轴」
- 「运行 `lint-tsx` 与多关键帧视觉 QA，并在 Remotion Studio 确认后导出 2K 成片」

### 4. 最小命令行示例

```bash
# 1) 初始化项目与声明式清单（纯沙盒执行）
plot-explainer init-project --dir "/path/to/my-explainer" --slug "my-explainer" --title "深度解析项目" --work-title "《示例作品》"
plot-explainer init-manifest --project "/path/to/my-explainer" --work-title "《示例作品》" --slug "my-explainer"
plot-explainer emit-worker-tools --project "/path/to/my-explainer"

# 2) 校验数据不变量、包装方案与分拍讲稿（零 TTS 开销）
plot-explainer verify-data --project "/path/to/my-explainer"
plot-explainer lint-packaging --title "示例标题" --cover-text "核心悬念" --manifest "/path/to/my-explainer/content/project_manifest.json"
plot-explainer audit-beats --project "/path/to/my-explainer" --dry-run --json

# 3) 安装前端依赖 → 合成音频生成时间轴 → 静态/类型门禁 → 采样抽帧 → 导出成片
(cd "/path/to/my-explainer" && npm i)
plot-explainer build-audio --project "/path/to/my-explainer" --workers 6
plot-explainer lint-tsx --project "/path/to/my-explainer" --json
(cd "/path/to/my-explainer" && npx --no-install tsc --noEmit)
# render-qa 省略 --frames 时会自动按 per_act=3 + 相位边缘采样；如需自定义可传入 sample-qa-frames 的 CSV：
plot-explainer render-qa --project "/path/to/my-explainer" --out "/path/to/my-explainer/out/qa-frames"
plot-explainer render-final --project "/path/to/my-explainer" --preset 2k --out "/path/to/my-explainer/out/final_2k.mp4"
```

---

<a id="voice-config"></a>
## 🔧 独立语音配置（MiMo TTS + Edge TTS 回退）

插件默认 100% 独立运行，不依赖任何外部插件：

1. **配置 MiMo TTS 密钥**（已在 `.gitignore` 中受保护，切勿提交真实密钥）：
   ```bash
   cp config/mimo_tts.env.example config/mimo_tts.env
   chmod 600 config/mimo_tts.env
   # 编辑 config/mimo_tts.env 填入你的 MIMO_TTS_API_KEY（或兼容键 MIMO_SPEECH_API_KEY）
   ```
   环境变量键优先级为 `MIMO_TTS_API_KEY > MIMO_SPEECH_API_KEY`（发现顺序：显式 `--mimo-env`/`MIMO_ENV_FILE` → 插件 `config/mimo_tts.env` → 插件 `config/voice_config.toml` → `~/.gemini/config/film-deep-explainer/voice_config.toml` → `~/.config/film-deep-explainer/mimo_tts.env` → 进程环境变量）。
2. **自定义音色、语速与音调**（可选）：复制 `config/voice_config.toml.example` 到 `config/voice_config.toml` 或 `~/.gemini/config/film-deep-explainer/voice_config.toml` 调整 `voice_name`、`rate` 与 `pitch`（`edge_tts` 与 `mimo_tts` 双引擎均已实现 `pitch` 变调支持）。若在 `[engines.mimo_tts.options].api_key` 中配置密钥，`voice-config` 同样会通过 `redact_secret` 脱敏。
3. **无密钥 Edge TTS 回退**：若未设置 MiMo API Key，系统自动回退至 `edge_tts`（默认 `zh-CN-YunxiNeural`），需本地已安装可选外部包 `edge-tts`（`pip install edge-tts`）且在缓存未命中时联网。
4. **跨项目缓存复用（可选）**：`build-audio --tts-cache-dir <dir>` 兼容标准 SHA-256 `.tts_cache` 目录布局（`sha256(provider|voice|speed|pitch|text)` 及 `tts_raw_unscaled` 标记），可在修订或同系列项目间秒级复用语音。
5. **脱敏检查当前配置**：
   ```bash
   plot-explainer voice-config --json
   ```

---

<a id="cli-reference"></a>
## 📦 全部 14 个 CLI 子命令速查

<details>
<summary><strong>点击展开：`plot-explainer` 完整子命令与参数说明</strong></summary>

| 子命令 | 关键参数与默认值 | 说明 |
| :--- | :--- | :--- |
| `init-project` | `--dir\|--project <dir>` `--slug <ascii>` `[--title <t>]` `[--work-title <w>]` `[--force]` `[--force-all]` | 展开 `.tmpl` Remotion 4.x 脚手架；`--force` 跳过 `content/` 与 `src/components/scenes/`，除非加 `--force-all` |
| `init-manifest` | `--project <dir>` `[--work-title <w>]` `[--slug <ascii>]` `[--force]` | 生成 `content/project_manifest.json` 声明式规范清单 |
| `emit-worker-tools` | `--project <dir>` `[--out <path>]` `[--json]` | 向项目写入内嵌插件路径的纯 stdlib `_worker_tools.py`（默认 `<project>/_worker_tools.py`） |
| `voice-config` | `[--project <dir>]` `[--mimo-env <path>]` `[--json]` | 解析语音配置链路并脱敏打印结果（同时脱敏 `.env` 与 TOML `api_key`） |
| `prep-assets` | `--project <dir>` `[--recipe <json>]` `[--register-only <names...>]` `[--contact-sheet]` `[--json]` | 备份原图至 `out/originals-backup/`、FFmpeg 裁切增强、`struct` 检尺寸并原子更新白名单 |
| `verify-data` | `--project <dir>` `[--file <ts_path>]` `[--strict]` `[--json]` | 禁用 `*Billion`/`*Million` 字段，并通过 Node `--experimental-strip-types` 验算 `TOTALS`（`--strict` 在缺数据时报错） |
| `lint-packaging` | `--title <t>` `--cover-text <c>` `[--manifest <p>]` `[--json]` | 校验标题 `<=40` 字、前 15 字钩子、封面 `<=15` 字、2-gram 重合率 `<=45%` 与禁词 |
| `audit-beats` | `--project <dir>` `[--beats <p>]` `[--manifest <p>]` `[--dry-run]` `[--json]` | 校验清单红线、TTS 数字规范、白名单引用与分幕时长估算（`--dry-run` 为兼容空操作） |
| `build-audio` | `--project <dir>` `[--beats <p>]` `[--tts-cache-dir <d>]` `[--workers 6]` `[--dry-run]` `[--json]` | 并发合成语音、`ffprobe` 测时、响度门禁并生成 `captions.json` 与 `timeline.generated.ts` |
| `lint-tsx` | `--project <dir>` `[--manifest <p>]` `[--json]` | 静态扫描 16 条规则（Hooks 顺序、跨层清单红线、3-way 白名单、CSS 动画、硬编码帧数等） |
| `sample-qa-frames` | `--project <dir>` `[--per-act 3]` `[--include-phase-edges]` `[--json]` | 计算每幕相位边缘与 55% 字幕窗口的采样帧号（默认 `per_act=3`） |
| `render-qa` | `--project <dir>` `[--out out/qa-frames]` `[--frames <csv>]` `[--json]` | 执行 `npm i` 预检 + `tsc` + `lint-tsx` 后批量导出关键帧 PNG 与 `CoverThumbnail`（省略 `--frames` 时自动采样） |
| `render-final` | `--project <dir>` `[--preset 1080p\|2k\|4k]` `[--out <mp4>]` `[--probe-only]` `[--json]` | 默认 `preset=1080p`；先跑 30 帧探针校验 `yuv420p`，再以 `--gl=angle` 渲染并执行音画/响度三重终验 |
| `handoff` | `--project <dir>` `[--phase "阶段交接"]` `[--next-cmd ""]` `[--json]` | 生成 `交接报告-YYYY-MM-DD/` 反偏差双文件与 `run_state.json` |

</details>

---

<a id="structure"></a>
## 🎯 仓库目录结构

<details>
<summary><strong>点击展开：插件目录与核心模块清单</strong></summary>

```text
film-deep-explainer/
├── plugin.json                         # Antigravity 插件元数据清单
├── pyproject.toml                      # Python >=3.11 零运行时依赖配置
├── LICENSE                             # MIT License
├── README.md / README_EN.md            # 中英双语开源文档
├── assets/logo.svg                     # 256x256 矢量图标
├── bin/plot-explainer                  # 兼容软链接的 Bash 启动器（内含 Python >= 3.11 校验）
├── config/
│   ├── mimo_tts.env.example            # 独立 MiMo TTS 环境变量模板
│   └── voice_config.toml.example       # 独立音色、语速与音调模板
├── rules/AGENTS.md                     # 常驻精简工程纪律（无 frontmatter，<8 KB）
├── agents/                             # 4 个专职子代理定义（含 name/description/subagent/mainAgent/tools 元数据）
│   ├── explainer-fact-analyst.md
│   ├── explainer-packager.md
│   ├── explainer-beat-architect.md
│   └── explainer-visual-qa.md
├── skills/deep-plot-explainer/
│   ├── SKILL.md                        # 7-Stage 渐进披露主流程
│   ├── references/                     # 4 份按需加载深度手册
│   │   ├── copywriting-principles.md   # 11 条通用准则与 manifest 跨题材配方
│   │   ├── visual-layout-rubric.md     # 1080p 7 条量化排版与双比例封面规范
│   │   ├── error-fix-playbook.md       # 19 类生产级故障根因与护栏
│   │   └── remotion-patterns.md        # Connected-Scenes / Hooks / GeoJSON / Metal 渲染模式
│   ├── scripts/                        # 纯 stdlib CLI 实现模块
│   └── resources/remotion_scaffold/    # 独立 Remotion 4.x 工程模板（.tmpl + 共享 TSX 组件）
└── tests/                              # 离线确定性 unittest 单元测试套件（76 项用例）
```

> **子代理 Frontmatter 说明**：`agents/*.md` 声明了 `name`、`description`、`subagent: true`、`mainAgent: false` 与 `tools`（使用原生工具名 `read_file`、`write_file`、`edit_file`、`run_command`、`search_web`）；其中 `subagent`、`mainAgent`、`tools` 为 Antigravity 插件子代理约定字段（由宿主运行时按约定解析）。

</details>

---

<a id="releases"></a>
## 📈 版本演进

| 版本 | 核心里程碑 |
| :--- | :--- |
| **`v1.0`** | **首个完整正式版（`v1.0.0`）**：7 阶段标准化工作流、14 子命令纯标准库 `plot-explainer` CLI、声明式 `project_manifest.json` 跨层同步门禁（`lint-tsx` 16 规则）、26 文件 Remotion 4.x 三区安全画布模板、11 条通用影视科普准则、4 个专职子代理与 76 项离线确定性 `unittest` 单元测试。 |

---

## 🤝 参与贡献与生态联动

欢迎提交 Issue 或 Pull Request 补充更多排版组件、科普准则模板或静态校验规则！运行离线单元测试套件：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

### 同系列 Antigravity 开源插件
- [**NarratoAI Film & TV Narration**](https://github.com/CaiJichang212/film-tv-narration)：端到端影视解说插件（线性剧集切片解说 + 跨模型异构视觉质检）
- [**Douban Character Kit**](https://github.com/CaiJichang212/douban-character-kit)：豆瓣演员剧照与中文官方海报双轨高速工具套件
- [**GitHub README Writer**](https://github.com/CaiJichang212/github-readme-writer)：高转化双语 README + 离线 SPDX + 原子发布插件

如果这个项目对你有帮助，欢迎点一颗 **Star ⭐** 支持持续迭代！

[![Star History Chart](https://api.star-history.com/svg?repos=CaiJichang212/film-deep-explainer&type=Date)](https://star-history.com/#CaiJichang212/film-deep-explainer&Date)

---

<a id="license"></a>
## 📄 开源协议

本项目基于 [**MIT License**](./LICENSE) 开源：

- ✅ **允许**：个人学习、学术研究、自由修改、再分发以及**商业使用（Commercial Use）**。
- 📌 **条件**：在所有副本或重要衍生部分中，须**保留原始版权声明与本许可声明（标明出处）**。
