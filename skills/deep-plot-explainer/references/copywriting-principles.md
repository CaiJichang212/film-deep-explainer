# Copywriting, Manifest & Packaging Principles

本参考文档面向深度影视剧情分析与科普推理长视频的文案策划、数据建模与审核校验，包含 **11 条通用影视科普文案准则**、`content/project_manifest.json` 跨题材声明式配置配方、Packaging-First 标题/封面规范，以及口播 TTS 与视觉字幕双层文本规则。

---

## 1. 11 条通用影视科普文案准则（11 Universal Explainer Principles）

所有准则均适用于任意题材（悬疑罪案、金融商战、历史权谋、硬核科幻），具体术语由项目级 `content/project_manifest.json` 声明：

1. **高利害冲突 15 秒开篇钩子（High-Stakes 15s Hook）**
   - 前 15 秒（约 100–150 字）必须直接抛出核心矛盾、反常识数字或第一条关键破绽，正面兑现标题与封面的好奇心缺口。
   - 严禁“大家好”“欢迎来到本频道”“今天我们来聊一下……”等慢热寒暄或自报家门。
2. **核心时间跨度与度量词全局统一（Unified Span & Metric Token）**
   - 同一事件的时间跨度、核心规模、关键代号在全片口播与屏幕卡片中只能使用 **唯一标准表述**（如在 `unified_tokens` 中锁定标准词并列出禁混用变体），杜绝同一事一处说“二十年”、下一幕说“二十多年”。
3. **诚实交代素材来源与拉片边界（Honest Source Premise）**
   - 若分析对象为正片帧画面或公开镜头，须诚实使用“逐帧拉片截图”“公开镜头对比”等真实语境，禁止假装“我手里拿到一份纸质物证原件”进行虚假角色扮演。
4. **保守下界与推算上界分离，缺失数据诚实声明（Bounded Estimation & Missing-Data Honesty）**
   - 遇到模糊遮挡、局部镜头或残缺账目/档案时，明确区分“可见下界（conservative visible floor）”与“合理推算值（imputed estimate）”，使用“约”“至少”“如果算上缺失部分铁定超过……”等严谨措辞；对画面未拍到的页面/年份，直接声明“未截到/镜头未给到该部分”，禁止把“镜头缺失”脑补成剧情中的“原件空白或被销毁”。
5. **从个案线索升维到制度/机制讽刺（Structural & Institutional Irony）**
   - 表面看似偶然的细节（固定月费、特定会所、异常调动、技术参数异常），应结合真实历史、法律、金融或科学机制升维成结构性解读（例如“把隐秘交易变成制度化固定薪资加奖金”），避免停留在流水账复述。
6. **多维交叉印证替代单点猜测（Behavioral & Spatiotemporal Triangulation）**
   - 推理必须用“时间 × 空间 × 物理约束/金钱成本”交叉锁死（如往返距离、周末/非工作时间窗口、物理重量/体积变化、公开行政沿革），不要仅凭孤立台词下主观结论。
7. **跨集时间线与人物资历因果自洽（Chronological & Seniority Consistency）**
   - 动笔前必须交叉核对前序剧集字幕或官方设定集：人物出场时的职级、年龄、案发年份、前后集因果（如谁主动设局、谁录音取证）必须严丝合缝，防止后续推理推翻前作既定事实。
8. **官方职衔与领域术语零失真（Exact Official Titles & Anti-Jargon）**
   - 通过 `project_manifest.json` 的 `forbidden_terms` 与 `canonical_term_replacements` 锁定角色正式头衔、部门名称与机构全称；禁用生硬外来缩略语、圈内黑话或易引起误解的口语替换词，口播须一听即懂。
9. **鲜明人物原型标签化（Archetype Labeling Without Jargon）**
   - 用极具画面感的中文短标签界定角色双重性或核心人设（如“双面……”“幕后……”），既增强记忆点，又避免小众圈层黑话劝退泛科普受众。
10. **涉外机构与制度必须加注国家/法域前缀（Jurisdiction & Country Qualifiers）**
    - 凡提及剧集或史料中的外国央行、法务部、记录院、统计局、特定法案与司法体系，必须在 `institution_qualifier_rules` 中声明并强制加注国家或地区前缀，防止观众误读为跨国混淆或本土机构。
11. **宏观数字必须绑定日常购买力与物理尺度类比（Everyday Scale Anchoring）**
    - 任何大额货币、宏观通胀、天文距离、算力能耗或法案年限，都必须立即折算为观众熟悉的日常参照物（如“相当于当时多少斤纸币的重量”“够买几套中心城区住房”“相当于普通人法定年薪的多少倍”“一顿家常便饭涨了多少”），确保手机端观众无需暂停也能瞬间感知量级。

---

## 2. `content/project_manifest.json` 跨题材声明式配置配方

每个新项目通过 `plot-explainer init-manifest` 生成独立的 `content/project_manifest.json`。该文件同时驱动 `audit-beats`（讲稿层）与 `lint-tsx`（组件代码层），实现跨层统一执法。

```json
{
  "project_slug": "example-case",
  "canonical_work_title": "《示例作品》",
  "allowed_work_titles": ["《示例作品》", "《关联参考史料名》"],
  "whitelisted_assets": ["evidence-01.png", "portrait-a.jpg"],
  "forbidden_assets": ["spoilers-finale-wall.png", "unapproved-char.png"],
  "excluded_topics": ["终局剧透章节占位词"],
  "forbidden_terms": ["易错简称", "生造黑话"],
  "unified_tokens": [
    {
      "canonical": "二十一年",
      "banned_variants": ["二十年", "二十多年", "20多年"]
    }
  ],
  "canonical_term_replacements": [
    {
      "wrong": "错误头衔示例",
      "right": "标准官方头衔示例"
    }
  ],
  "institution_qualifier_rules": [
    {
      "term": "央行",
      "required_prefix": "韩国",
      "exempt_if_preceded_by": ["韩国", "日本", "美国", "欧洲"]
    }
  ],
  "subtitle_replacements": [
    ["一九九五年十月三十日", "1995年10月30日"],
    ["百分之八十七点五", "87.5%"]
  ],
  "tts_cache_dir": "",
  "voice": {
    "engine": "mimo_tts",
    "voice_name": "白桦",
    "rate": 1.2,
    "fps": 30
  }
}
```

### 跨题材配置速览

| 题材类型 | `canonical_term_replacements` 示例 | `institution_qualifier_rules` 示例 | `unified_tokens` 示例 | `excluded_topics` 示例 |
| :--- | :--- | :--- | :--- | :--- |
| **罪案 / 律政** | `检察官头衔简称` -> `完整官方职衔` | `法务部`/`最高法院` 须加所属国前缀 | 涉案跨度统一词、关键日期标准表达 | 未授权大结局壁画/剧照支线 |
| **金融 / 商战** | `外储` -> `外汇储备`；`空壳` -> `离岸控股实体` | `证监会`/`央行`/`交易所` 须加国别前缀 | 财务口径（如统一按调整后净现金流） | 未披露后续季报剧透线 |
| **历史 / 权谋** | 官职俗称 -> 史料正名（如区分品级/实职） | 朝代/藩镇官署须注明时期与政权名 | 年号与公历对应口径统一 | 演义野史非正史桥段 |
| **硬核科幻** | 民间误译术语 -> 官方物理/设定专名 | 虚构联合体/现实航天机构区分标注 | 光年/天文单位/纪年法全局统一 | 续作或设定集未解禁剧透 |

> **关键防误伤原则**：若某位角色的**照片**被列入 `forbidden_assets`（不可展示图片），**切勿**顺手把该角色姓名放进 `forbidden_terms`，否则下游编剧会被迫抹除其合法剧情戏份并编造替代因果。

---

## 3. Packaging-First 标题与封面硬规则

在进入 Stage 3 全篇写稿前（Stage 2），由 `explainer-packager` 产出的候选方案必须通过 `plot-explainer lint-packaging`：

1. **标题长度与黄金前 15 字**：总长 `<= 40` 字符（推荐 `22–34` 字）；前 15 字直接抛核心冲突、惊人反差或强数据，禁止用冗长 `【深度解说】` 前缀浪费移动端首屏展示位。
2. **封面短文案**：全封面文字总计 `<= 15` 汉字（主钩子 `4–10` 字），保证 0.5 秒手机缩略图可读性。
3. **标题-封面互补（低重合率）**：2-gram 字符重合率 `<= 45%`。封面负责情绪与单点视觉冲击，标题负责机制揭秘、作品名 SEO 与悬念补全。
4. **剧透分级**：严格区分 `keep_secret`（绝对压轴底牌，标题封面禁用）与 `tease_outcome`（可抛反常结果、保留底层动机）。
5. **反营销号红线**：禁用“震惊”“全网疯传”“不看后悔”“必看神作”等廉价词，避免“并且/以及”把单一好奇心缺口稀释成并列清单。

---

## 4. 口播 TTS vs 视觉字幕双层文本规则

`content/narration_beats.json` 中的 `narration` 字段服务于 **TTS 听觉自然度**，`build-audio` 生成的 `Caption[]` 服务于 **1080p 屏幕视觉阅读速度**：

| 维度 | `narration`（送入 TTS 引擎） | `Caption[]`（屏幕 `SubtitleOverlay` 展示） |
| :--- | :--- | :--- |
| **年份** | 一律逐字汉字：`一九九五年`、`二零零零年`（禁止 `\d+` 阿拉伯数字，也禁止 `两千年`/`一千九百九十五` 基数读法） | 自动映射为清晰阿拉伯数字：`1995年`、`2000年` |
| **日期与百分比** | 纯汉字口播：`十月三十日`、`百分之八十七点五` | **最长匹配优先**执行 `subtitle_replacements`（先于 `_YEAR_RE`！），转成 `1995年10月30日`、`87.5%` |
| **分句切割** | 允许完整复句保持语气连贯 | 按中文标点 `(?<=[，。；！？：、—])` 切分，单行 `<= 20` 字符；`[A-Za-z0-9.%+-]+` 英文/数字不可从中间撕裂；`.strip("，。；、：")` 剥离首尾弱标点 |
| **时间窗锚定** | 每拍真实语音时长由 `ffprobe` 测定，后接静音缓冲 `pauseAfterMs`（默认 `320ms`） | 字幕切片严格压缩在 `[startMs, startMs + audioDurationMs]` 内，绝不侵占 `pauseAfterMs`，且为剩余切片预留 `300ms` 下限余量防止末条坍缩为 `0ms` |
