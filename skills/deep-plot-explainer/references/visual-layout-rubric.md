# 1080p Broadcast Visual Layout & Typography Rubric

本规范沉淀自多轮 Remotion Studio 实拍审片与移动端小屏可读性迭代，定义 **1920×1080@30fps** 画布的三区安全结构与 **7 条量化排版/构图规则**。

---

## 0. 1920×1080 三区安全几何（Three-Zone Canvas Geometry）

```text
+------------------------------------------------------------------+  y = 0
| Zone 1: ChapterProgressBar (height: 78px, equal flex:1 tabs)     |
+------------------------------------------------------------------+  y = 78
| (12px gap)                                                       |
+------------------------------------------------------------------+  y = 90
| Zone 2: Main Stage (top:90, left:48, right:48, bottom:165)       |
|   - Size: 1824 x 825px                                           |
|   - SceneHeader: single-line nowrap title (35px) + subtitle      |
|   - Active Phase Body: ~730-740px vertical workspace             |
|   - Watermark: inside stage (top: LAYOUT.stageBottom - 24, left: LAYOUT.stagePadX, fontSize >= 14, y < 915; never top-right or 930..1080) |
+------------------------------------------------------------------+  y = 915
| (15px gap)                                                       |
+------------------------------------------------------------------+  y = 930
| Zone 3: SubtitleOverlay Safe Zone (height: 150px, 44px bold)     |
+------------------------------------------------------------------+  y = 1080
```

- **硬边界**：任何舞台卡片、SVG 图表、印章或角标不得侵入 `y < 78` 或 `y > 915`；多幕场景切换时各组件须自管不透明度，保证 3 区边界始终干净。

---

## 1. 7 条量化排版与构图规则（7 Quantitative Layout Rules）

### Rule 1: `2×2` 与三栏卡片网格的紧致边界（Compact Grid Bounds）
- **反模式**：直接铺满 `1824×650+` 舞台的 3 栏/4 宫格卡片会产生巨大空洞与廉价“PPT 方框感”。
- **量化标准**：
  - `2×2` 网格限制 `maxWidth: 1460–1520px`、`alignSelf: 'center'`、纵向居中（`justifyContent: 'center'`）。
  - 双行轻量信息卡显式锁定行高 **`168px`**；“标题 + 双条要点”卡片显式锁定行高 **`220px`**。
  - 底部配通栏结论/时间弧线提示条（`padding: '12px 24px'`）收束视觉重心。
  - 3 栏横向推理链卡片高度封顶 **`278px`**，卡片间用 `→`（`30px` monospace）连接，下方叠加一条高对比 `VS` 总结横条。

### Rule 2: `65:35` 到 `70:30` 非对称主辅分栏（Asymmetric Hero vs `2/3` Sidebar）
- **反模式**：`50:50` 平分让复杂证据（账本、地图、剪报）空间局促，却让右侧统计环或列表显得空旷膨胀。
- **量化标准**：
  - 采用 **`65:35` 至 `70:30`** 非对称分栏：主证据/主地图占 **`920px–1268px`**；辅助统计栏或清单缩减至常规宽度的约 `2/3`（侧栏宽 **`530px–550px`**，或数据行高 **`410px`**）。
  - 圆形进度环缩至 **`196×196`**（`r=76`, `strokeWidth=18`）。
  - 缩窄侧栏后释放出的底部空间，用**双列行动/结论摘要条**填充，避免下方留白。

### Rule 3: 4 列横向时代信息条（4-Column Chronological Era Infographic）
- **反模式**：4 个纯灰底 `2×2` 方框展示跨年代对照，信息层次平庸。
- **量化标准**：
  - 使用 **`gridTemplateColumns: 'repeat(4, 1fr)'`**、`minHeight: 390px`、`gap: 20`。
  - 每列分配独立语义强调色（如 Cyan `#4EA8DE`、Amber `#F4B942`、Violet `#A78BFA`、Emerald `#34D399`），配 **`4px` 顶部色条**与 **`14%` 顶部渐变浅底**（`linear-gradient(180deg, tint 0%, #141A24 46%)`）。
  - 内部层级：时代标签 → **`52–56px` monospace 核心指标** → **`25px` 标题** → **`19px` 深色嵌底胶囊总结**。

### Rule 4: 三层 SVG 正交组织架构图（3-Tier Hierarchical `OrgChartTree`）
- **反模式**：用 3 个平铺并列方框表达上下级汇报或权力垄断结构。
- **量化标准**（复用脚手架 `OrgChartTree.tsx`）：
  1. **顶层根节点**：居中渐变卡片（`24px` 主标题、`17px` 副标题、`1.5px` 琥珀边框）。
  2. **中层连接总线**：`<svg viewBox="0 0 820 44">` 正交树状线（中心垂线 → 水平母线 → 分色落线 + 双圆发光端点）。
  3. **底层 3 分支卡片**：`4px` 顶边色条、`11%` 浅色背景、`14px` 英文代号、`26px` 机构名、2 行 `19px` 职责对照。

### Rule 5: 禁止嵌套 `EvidencePlate` + 子卡密度与 `>= 23px` 正文底线
- **反模式**：在半宽子卡内部再嵌套带标题栏的 `EvidencePlate`，导致标题截断、外框叠外框、正文被迫缩到 `<18px`。
- **量化标准**：
  - 子卡内配图**严禁嵌套 `EvidencePlate`**，改用全高 `<Img objectFit="cover" />`（`height: '100%'`，`~1.55:1` 剧照固定 `width: 470px`）+ 左上角悬浮 `● REC` 状态胶囊（`16px`）。
  - 卡片内边距收紧至 `padding: '14px 16px'`、`alignItems: 'stretch'`；主标题单行截断 `34–38px`（`<= 18` 汉字，`whiteSpace: 'nowrap'`）；最多 2 条深色嵌底要点条（`26px` 粗白字，`<= 20` 汉字/条，`5px` 左侧色条）。
  - 合并双层底部条为 **1 条统一结论条**（顶部进度条 + 底部结论 + 预留 `StampBadge` 落位）。
  - **1080p 最小字号预算**：

| 元素层级 | 最低字号预算 | 说明 |
| :--- | :--- | :--- |
| 封面 / 章节巨型展示字 | `62–126px` | 仅限 4–12 字强钩子 |
| 核心 KPI 大数字（Mono） | `52–92px` | 配合 `fontVariantNumeric: 'tabular-nums'` |
| `SceneHeader` 单行标题 | `35px`（副标题 `20px`） | 强制 `whiteSpace: 'nowrap'` + `textOverflow: 'ellipsis'` |
| 卡片标题 | `28–44px` | 粗体，高对比 |
| 正文 / 要点 / 结论句 | **`>= 23px`**（最低容忍 `21–30px`） | **中文说明文字严禁低于 `18px`** |
| 微型 Mono 标签 / 14 步密集格 | `14–20px` | 仅限英文代码、日期索引或密集矩阵单元格 |
| 顶部导航 Tab / 底部字幕 | 导航 `19px`（序号 `16px`）；字幕 `44px` | `ChapterProgressBar` 高度 `78px`；`SubtitleOverlay` `maxWidth: 1620` |

### Rule 6: 3-Stop 渐变暗幕与高/低反差双面人格卡（Contextual Scrim & High/Low-Key Duality）
- **场景氛围背景（`ScrimBackdropImg`）**：底层 `<Img objectFit="cover" />` 配合缓慢 Ken Burns 推进（`scale: 1 -> 1.06`，`output: 'perceptual-scale'`，`opacity: 0.26–0.56`），叠加 **3-Stop 纵向渐变暗幕**：上下文字区高不透明（`0.76–0.88`），中段人物面部或主体焦点区降低遮罩（`0.32–0.52`，配合 `objectPosition: 'center 15%–25%'`），前景卡片采用磨砂深底（`rgba(..., 0.78–0.86)`）。
- **人物双面/矛盾对比卡**：左卡采用 **暖羊皮纸高调（High-Key）**（`#EFE7D6` 底 + `62px` 衬线引文 + 炭黑边框），右卡采用 **深绯暗调（Low-Key）**（`#161115` 底 + `84px` 等宽关键数据 + `#FF5C5F` 警戒边框），形成强烈戏剧张力。

### Rule 7: 双比例高转化封面几何（Dual-Aspect `16:9` & `4:3` Cover）
- **画幅双出**：同时注册 `CoverThumbnail`（`1920×1080` 16:9 横版）与 `CoverThumbnail4x3`（`1600×1200` 4:3 B 站信息流兼容版）。
- **文字预算与描边**：全封面总字数 `<= 15` 汉字；爆炸红关键数字使用 `-3deg` 倾斜、`116–126px` 巨字、浅米白外描边（`WebkitTextStroke: '3.5px #FFF4DC'` + `paintOrder: 'stroke fill'`）。
- **去耦合圆圈标注（`CalloutRing`）**：`@remotion/rough-notation` `<Circle>` 必须包裹固定尺寸空靶框，下方标签胶囊通过 `position: 'absolute', top: '100%', left: '50%', translate: '-50% 10px'` 脱离文档流，防止标签字号变大把红圈拉偏目标。
- **羽化接缝与安全区**：左右拼接图采用宽重叠 + 对称 `maskImage` 透明渐变 + `backdropFilter: 'blur(6px)'` 桥接缝隙；右侧悬念人物可加 `gblur=sigma=3.2` 适度虚化；`4:3` 封面右下角强制留出 **`130px`** 避让平台时长角标。
