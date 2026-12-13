# Remotion 4.x Patterns & Hardware Optimization

本手册提供 `film-deep-explainer` 脚手架内建的 Remotion 4.x 核心代码模式，覆盖 Connected Compositions、`StandaloneChrome` 双环境零漂移、字幕与 GeoJSON 性能优化及 Apple Silicon 2K/4K 渲染参数。

> 通用 Remotion API 细节请按需组合全局 `remotion-skills`（`remotion-markup`、`remotion-captions`、`remotion-interactivity`、`remotion-render`）。

---

## 1. `Interactive.create` Connected-Scenes 规范

为了让用户在 Remotion Studio 中既能整片联调，又能单独切幕点击任意 Stage 元素直达源码坐标：

1. **禁止在被包裹组件中声明 `style`、`width`、`height` Props**：`Interactive.create({ layout: 'absolute-fill' })` 会通过 `Omit<Props, 'style' | 'width' | 'height'>` 注入或管理这些属性。
2. **统一通过 `standalone` 开关控制 Chrome 挂载**：在 `Master` 中传 `standalone={false}`（由 Master 统一挂载背景、音轨、进度条与字幕），在 `Root.tsx` `<Folder name="Acts">` 中传 `standalone={true}`（由 `StandaloneChrome` 挂载等价偏移后的局部音画层）。
3. **多幕映射 `ACT_SCENE_COMPONENTS` 与 `ExplainerMaster`**：新增分幕时必须在 `src/Root.tsx` 的 `ACT_SCENE_COMPONENTS`（类型为 `Record<string, React.ComponentType<SceneComponentProps>>`，`SceneComponentProps` 为 `{ standalone?: boolean; actId?: string }`）注册对应组件。`src/ExplainerMaster.tsx` 在 `<Track name="Acts">` 中遍历 `TIMELINE_ACTS`，将每一幕映射到 `<Sequence from={act.startFrame} durationInFrames={act.durationFrames}><SceneComponent standalone={false} actId={act.act} /></Sequence>`；若 `TIMELINE_ACTS` 为空、场景未注册、或 `timelineHelpers.ts` 中 `getActTimeline(actId)` / `getBeatRange(act, visualCue)` 找不到目标，脚手架会直接抛出显式 `Error` 避免静默渲染错误分幕。
4. **动态绑定时间轴，零硬编码帧数**：

```tsx
// src/Root.tsx — 严禁手写 durationInFrames={24957}
<Composition
  id="ExplainerMaster"
  component={ExplainerMaster}
  durationInFrames={TOTAL_DURATION_FRAMES}
  fps={TIMELINE_FPS}
  width={1920}
  height={1080}
/>
```

---

## 2. Hooks 顺序安全与 `phaseOpacity` 模式

多幕内多相位并发挂载时，**所有 React Hooks 必须无条件位于 `if (op <= 0) return null;` 之前**：

```tsx
const Phase2Chart: React.FC<{ start: number; end: number }> = ({ start, end }) => {
  const frame = useCurrentFrame(); // ✅ Hook 1 在条件返回前
  const op = phaseOpacity(frame, start, end);

  const { pathD, points } = useMemo(() => {
    // ✅ Hook 2 在条件返回前；op <= 0 时不提前 return 跳过此 Hook
    return buildChartGeometry();
  }, []);

  if (op <= 0) {
    return null; // ✅ 安全：所有 Hook 已按固定顺序执行完毕
  }

  const progress = clampedInterpolate(frame, [start + 8, start + 48], [0, 1]);
  return <div style={{ opacity: op }}>{/* ... */}</div>;
};
```

---

## 3. `StandaloneChrome` + `BeatAudioTracks` 单源复用

`ExplainerMaster` 与 `StandaloneChrome` 共用同一个 `<BeatAudioTracks>` 组件，杜绝音效截断或音量衰减参数漂移：

- **旁白音轨**：按 `beat.startFrame`（或减去 `act.startFrame` 的局部偏移）挂载 `beat.audioFile`，持续 `beat.audioDurationFrames`。
- **SFX 音效轨**：触发 `sfx/{beat.sfx}.wav`，时长强制封顶 `Math.min(45, beat.durationFrames)` 并衰减至 `volume={0.22}`。
- **进度条与字幕偏移**：Standalone 模式下传入 `ChapterProgressBar(frameOffset={act.startFrame})` 与 `SubtitleOverlay(msOffset={act.startMs})`，确保单独预览某一幕时进度高亮与时间轴毫秒完全对齐。

---

## 4. `SubtitleOverlay` `useMemo` 预编译（消除 24,000+ 帧正则开销）

不要在每帧渲染时对当前台词反复 `new RegExp(...)`。脚手架 `SubtitleOverlay.tsx` 通过 `useMemo` 按 `caption.id` 一次性预编译全部高亮分段数组（琥珀色 `#F4B942` 命中 `highlightTerms`/数字实体，亮红色 `#FF5C5F` 命中告警关键词），每帧仅做 `O(log N)` 或轻量时间窗定位，显著降低 Chromium 帧光栅化耗时。

---

## 5. 离线 GeoJSON (`d3-geo`) + `evolvePath()` + Zoom Inset

1. **100% 离线数据与按需装包**：默认精简脚手架 `package.json.tmpl` 不预装 `d3-geo`；若项目包含地图分幕，先执行 `npm i d3-geo && npm i -D @types/d3-geo`。将简化后的行政区划 GeoJSON 固化为 `src/data/*Geo.ts` TypeScript 常量，禁止运行时请求 Mapbox/远程瓦片或外部字体 CDN。
2. **密集区放大插图（Zoom Inset）**：当 `>= 3` 个坐标点落在地图总包围盒 `< 5%` 区域内时：
   - 主地图用 `geoMercator().fitExtent([[462, 22], [width - 84, height - 24]], geo)` 为左侧留出固定区域；
   - 左侧渲染独立 `424×336` Zoom Inset 放大视窗；
   - 相邻城市标签交替使用 `textAnchor: 'start'` / `'end'` 与反向 `dx`，并在 SVG `<text>` 下方垫不透明 `<rect>` 遮罩避免线条穿字。
3. **路径演进**：使用 `@remotion/paths` 的 `evolvePath(progress, pathD)` 驱动路线动画。

---

## 6. `ScrimBackdropImg` 与 `@remotion/rough-notation` `CalloutRing`

- **背景图缩放与独立 CSS 变换属性**：Remotion 中禁用 `transform:`、`transition:` 与 `@keyframes`；统一使用独立 CSS `scale` / `translate` / `rotate` 属性并由夹紧的 `interpolate()` 驱动。使用 `<ScrimBackdropImg>`，内置 `objectFit="cover"`、数字 `scale` 配合 `output: 'perceptual-scale'` 与三段式纵向渐变暗幕（若 `scale: interpolate(...)` 遗漏 `output: 'perceptual-scale'`，`lint-tsx` 会发出 `scale_missing_perceptual_scale` 告警）。
- **手绘圈选**：使用 `<CalloutRing>`，内部使用对象 `padding={{ top: 6, right: 10, bottom: 6, left: 10 }}`，并将悬浮说明胶囊用 `position: 'absolute', top: '100%', left: '50%', translate: '-50% 10px'` 解耦到靶框外部。
- **盖章动画时机**：`<StampBadge>` 的 `enterFrame` 应设为 `<= phaseStart + 45`，确保在 55% 节拍抽帧检查前已完成 10 帧回弹落稳。

---

## 7. Apple Silicon `--gl=angle` 2K/4K 渲染与 30 帧探针标准

实测 M4 芯片下，默认 `--gl=swiftshader` 导致 93.4% 时间耗在单核/软光栅化；启用 Metal 后端与合理并发可提速 `2x–2.5x`：

- **精确有理数缩放（严禁用 `1.33` 近似值）**：
  - `1080p`：`--scale=1` → `1920×1080`
  - `2K QHD`：`--scale=1.3333333333333333` → `2560×1440`
  - `4K UHD`：`--scale=2` → `3840×2160`
- **强制 30 帧先导探针**：全量渲染前先跑 `--frames=0-30`，用 `ffprobe` 校验 `width`、`height`（均为偶数）与 `pix_fmt=yuv420p` 通过后再启动全片。
- **推荐导出参数**（已内建于 `plot-explainer render-final`）：
  `--gl=angle --concurrency=8 --codec=h264 --crf=18 --x264-preset=veryfast --pixel-format=yuv420p --image-format=jpeg --jpeg-quality=90 --audio-codec=aac --audio-bitrate=320k`（保留 `x264` CRF 锐利字幕边缘，不开启降画质的 `--hardware-acceleration=required`）。
- **零遥测卡顿**：`remotion.config.ts` 中默认配置 `Config.setDisableTelemetry(true)`，消除编码完成后长达 37 秒的遥测重试等待。
