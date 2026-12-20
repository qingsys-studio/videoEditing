# ClipForge Studio · 工业级模块化底座总架构设计规范（`v2.2` 锁定版 · `v0.7 → v1.0+`）

> **文档状态**：`v2.2` 架构评审收敛锁定版（已完整吸纳全部 P0/P1 工程评审修订及双维度国际化中英文切换架构，作为 `v0.7 → v1.0+` 唯一施工蓝图）。
> **核心目标**：以“零历史包袱、高内聚低耦合、确定性工业生产、可插拔多渲染后端”为最高准则，支撑从 **高清 UI 演示 / 无限 2D 图解 / 智能录屏精剪** 到 **可组合风格化 3D 世界（Pixel3D / Toon / Blueprint / PBR）** 再到 **2.5D 动态漫剧与 3D VRM 动漫短剧** 的平滑演进，确保未来每扩展一项高阶能力只需“插模块”，永不推倒重构。

---

## 一、六条不可动摇的架构公理

1. **公理 1 · 声明式单一真相（Declarative World First）**
   一切视频作品的唯一权威表示是不可变声明式文档 `WorldSpec v2.1` + `TimingGrid`。任何渲染后端（WebView2 舞台引擎、Godot 4 片场 Runner、FFmpeg 装配器）都只是它的无状态纯函数求值器：
   $$\text{Frame}(t) = \text{Eval}(\text{WorldSpec},\ \text{Canvas},\ \text{VaultAssets},\ t)$$
2. **公理 2 · 时间基准单一来源（Single Source of Time）**
   彻底禁止字幕、配音、镜头、转场、音效各自维护私有时间轴。全部时间偏移统一由 `TimingGrid` 派生（融合语音自然停顿、静音窗口内 `±0.25s` 鼓点磁吸与帧精确对齐），从根源上消除音画字漂移。
3. **公理 3 · 预览即成片与绝对确定性（WYSIWYG Determinism）**
   舞台渲染逻辑严禁依赖墙钟（`Date.now()`、`performance.now()`）、无种子随机（`Math.random()`）与不受控动画循环（`requestAnimationFrame`）。任意时刻 `renderAt(t)` 必须等待图片解码、字体、GLTF/HDRI 与单帧 GPU 冲刷全部完毕再 Resolve，确保预览与导出逐像素可复现。
4. **公理 4 · 零信任 AI 护栏（Harness Isolation）**
   大模型只负责“编剧、视觉隐喻、参数建议与受审沙盒创意代码”，**严禁**直接写入磁盘状态、篡改原始素材或绕过状态机。所有状态变更必须经由用户确认或确定性校验后通过 `CommandBus` 派发。
5. **公理 5 · 三层存储写权限隔离（Vault → Campaign → Run）**
   产品原始素材库（`Vault/media/`）对所有企划（`Campaign`）与单次运行（`Run`）严格只读；视觉识别索引按文件 `SHA256` 跨企划复用；单次运行产物严格隔离在不可变 `Run` 目录内。
6. **公理 6 · 机器执裁的模块化红线（Automated Architecture Gates）**
   单文件体积上限、单向分层依赖（含 DIP 依赖反转）、统一原子写盘、零硬编码外部路径、渲染确定性与按 LookDev Profile 分派的 3D 生产门禁全部由 `scripts/check-architecture-gates.py` 自动化 AST 扫描执裁。

---

## 二、全景五层单向依赖架构图（含 DIP 依赖反转声明）

```mermaid
flowchart TD
    subgraph L4["L4 · 交互与宿主层（desktop-shell .NET 10 + desktop-ui Vue 3 + engine/api）"]
        Host[".NET 10 WPF + WebView2 宿主<br/>可见预览窗 / 独立屏幕外抓帧窗 / FrameRendererBridge 实现"]
        UI["Vue 3 导演台前端<br/>项目Vault / 企划Campaign / 资产库 / 实时预览与镜头时间条"]
        API["Python 纯标准库 HTTP + SSE 网关（engine/api）"]
    end

    subgraph L3["L3 · 编排、代理与渲染插件层（engine/pipeline + engine/agent + engine/renderers）"]
        Bus["CommandBus + PipelineStateMachine（唯一状态写入口）"]
        Agent["AI 导演代理（只读查询 + 提案卡片 + 沙盒代码生成）"]
        RReg["BaseRenderer 渲染插件注册表 + FrameRendererBridge 抽象协议"]
        RWeb["WebView2OffscreenRenderer（经 DIP 调用宿主桥）"]
        RGodot["Godot4RunnerRenderer（按需 2.5D/VRM 短剧）"]
        RFF["FFmpegAssembler（总装 / 录屏无损切片 / bt709 编码封装）"]
    end

    subgraph L2["L2 · 领域内核层（engine/perception + engine/audio + engine/cinema + engine/skills）"]
        Perc["Perception：多模态 ROI 识意 + SequenceFrameAnalyzer(diff_bbox)"]
        Audio["Audio：BaseTTSProvider + BeatDetector + TimingGrid + AudioMixer"]
        Cinema["Cinema：WorldPlanner + DirectionCompiler + AestheticLinter"]
        Skills["Skills：美学宪章 + .cfasset 统一资产包 + 3D 灵感仓库"]
    end

    subgraph L1["L1 · 三层隔离存储层（engine/storage）"]
        Vault["VaultStore（只读 media/ + 轻量 asset-index.json + cache/perception/）"]
        Camp["CampaignStore（企划配置 + 独立对话/提案）"]
        Run["RunStore（单次不可变快照 + cut_hash 缓存 + atomic_io 原子写盘）"]
    end

    subgraph L0["L0 · 纯契约层（engine/contracts — 零外部依赖）"]
        CWorld["WorldSpec v2.1（Canvas / Assets / Scenes[] / Cuts[] / OverlayTracks[]）"]
        CTime["TimingGrid & TTSManifest 契约"]
        CPerc["VisualAssetAnalysis & SequenceFrameAnalysis 契约"]
        CRun["RunModels & AestheticCharter & AssetPackage 契约"]
    end

    L4 --> L3
    L3 --> L2
    L3 --> L1
    L2 --> L1
    L3 --> L0
    L2 --> L0
    L1 --> L0
    Host -. "实现并注入 FrameRendererBridge (DIP)" .-> RReg
    RWeb --> RFF
    RGodot --> RFF
```

> **严格依赖方向（DIP 合规）**：`L4 -> L3 -> L2 -> L1 -> L0`。`L3` 的 `WebView2OffscreenRenderer` 仅依赖自身定义的抽象协议 `FrameRendererBridge`，由 `L4` `.NET 10` 宿主在启动时通过受令牌保护的本地回环 RPC 实现并注入，确保静态代码严格单向无环。

---

## 三、六大核心子系统专业设计规范

### 子系统 A：三层隔离存储与内容寻址索引（`engine/storage/`）

```text
<ProductVaultRoot>/
├── vault-meta.json                    # 产品元信息（vault_id, name, created_at, schema_version）
├── product-info.md                    # 跨宣发共享的背景文档
├── media/                             # 【对 Campaign/Run 严格只读】原始截图 / 连拍序列 / 录屏
├── asset-index.json                   # 轻量元数据索引（SHA256、语义摘要、roi_boxes、sequence_groups[]）
├── cache/
│   ├── objects/<sha256>.<ext>         # 内容寻址软保护缓存（防止用户删除 media/ 后历史 Run 回看损坏）
│   └── perception/<sha256>.json       # 长录屏/连拍大体积逐帧曲线独立落盘，避免污染 asset-index.json
└── campaigns/
    └── <campaign_id>/                 # 独立宣发企划（同一产品可建 N 个）
        ├── campaign-config.yaml       # 画幅、轨道模式、叙事/氛围/字幕/音频配方
        ├── director-chat.json         # 该企划独立对话历史
        ├── director-proposals.json    # 该企划独立提案队列
        └── runs/
            └── <run_id>/              # 不可变单次执行快照
                ├── config.snapshot.yaml
                ├── world-spec.json    # WorldSpec v2.1 冻结场景图
                ├── timing-grid.json   # 唯一时间基准
                ├── tts-manifest.json  # 强指纹绑定（run_id + spec_sha256 + text_sha256）
                ├── narration.wav / canonical-subtitle-cues.json / mixed_audio.wav
                ├── rendered-cuts/     # 按 cut_hash 缓存的单段切片（保障 15s 单镜局部重渲）
                └── final-render-contract.json
```

- **素材删除软保护与分组**：删除或替换 `media/` 中文件时，被历史 `Run` 引用的文件按 `SHA256` 自动保留于 `cache/objects/`；`asset-index.json` 显式维护 `sequence_groups[]`（按命名正则自动归组同功能连拍序列，支持手动调整），避免把无关单图误算差分。
- **旧工作区无损迁移器（`engine/storage/vault_migrator.py`）**：自动识别 `v0.6.x` 旧单层工作区并无损映射至 `Vault + campaigns/default/`。

---

### 子系统 B：统一视觉感知与序列热区分析（`engine/perception/`）

1. **单帧多模态解构（`VisualAssetAnalysis`）**：延续原生多模态识意，输出 `semantic_summary`、`surface_tone`、`layout_pattern`、`roi_boxes[]`。
2. **统一序列变化分析（`SequenceFrameAnalyzer` → `SequenceFrameAnalysis`）**：
   - **高响应采样频率**：对 `.mp4` 录屏使用内置 FFmpeg 抽取 **`8–10fps @ 320×180`** 轻量灰度流（防止漏掉灵动岛 `150–300ms` 瞬时弹窗展开），与有序连拍 PNG 序列共用同一分析管道；
   - **抗噪热区聚类与“滚动 vs 切页”区分**：
     1. 屏蔽顶部/底部 `3%` 系统状态栏噪点；
     2. 映射至 `64×36` 网格做连通块聚类，剔除 `< 1.5%` 微弱抖动；
     3. 区分 **连续多帧大面积变化（页面滚动，保持平滑跟拍）** 与 **1–2 帧突变后稳住（全局切页锚点）**；
     4. 对 **局部交互高光段（1% ~ 45%）** 输出主变化外接框 `diff_bbox: [x, y, w, h]` 与临界阻尼平滑聚焦轨迹，对 **静止死水段（< 1%）** 标记自动裁剪或 `4x~6x` 快进。
   - **大曲线独立落盘**：逐帧变化曲线写入 `cache/perception/<sha256>.json`，`asset-index.json` 仅存精简摘要。

---

### 子系统 C：多舞台世界场景图契约 `WorldSpec v2.1`（`engine/contracts/world_spec.py`）

原生支持 **跨 LookDev 管线混剪**（如开场 `pixel_3d` + 中段 `sharp_2d` 高清灵动岛 + 全程 `1080P` 锐利字幕与漫画冲击帧）：

```yaml
schema_version: "2.1"
mode: "world_multicam"              # fast_promo_track | world_multicam
canvas:
  width: 1920
  height: 1080
  fps: 30
  background: "#0B0F17"
timing_grid_ref: "timing-grid.json"
assets:                             # 顶层内容寻址资源清单，实体严禁裸写宿主机路径
  img_island_01: { sha256: "...", relative_path: "media/island_01.png", kind: "image" }
  vid_demo_01:   { sha256: "...", relative_path: "media/demo_01.mp4", kind: "video_clip", proxy_all_intra: true }

scenes:                             # 多独立舞台，各自拥有独立 LookDev 管线，互不污染清晰度
  - id: "scene_pixel_hook"
    lookdev:
      pipeline: "pixel_3d"          # sharp_2d | pixel_3d | toon_anime | blueprint_wireframe | industrial_pbr
      internal_resolution: [480, 270]
      profile_rig: "Pixel3DRigProfile"
    entities:
      - id: "actor_carrier"
        actor_type: "voxel_3d"      # ui_sequence | video_clip | diagram_2d | sprite_25d | voxel_3d | vrm_3d | mesh_gltf
        parent: null
        transform: { pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] }
        props: {}
    simulation:
      stepped_actor_fps: 12         # 角色/体素 8~12fps 抽帧，相机与粒子保持 30fps 平滑
      tracks: []

  - id: "scene_sharp_ui"
    lookdev:
      pipeline: "sharp_2d"          # 全分辨率像素级锐利，零模糊零 Bloom
      internal_resolution: [1920, 1080]
    entities:
      - id: "actor_ui_seq"
        actor_type: "ui_sequence"
        props: { asset_refs: ["img_island_01"], focus_curve_ref: "cache/perception/..." }

cuts:                               # 导播切镜表
  - cut_id: "S01"
    scene_id: "scene_pixel_hook"
    t_start: 0.0
    t_end: 3.0
    target_entity: "actor_carrier"
    framing: "establishing_wide"
    trajectory: "orbit"
    transition_in: "none"
  - cut_id: "S02"
    scene_id: "scene_sharp_ui"
    t_start: 3.0
    t_end: 7.5
    target_entity: "actor_ui_seq"
    framing: "focus_diff_bbox"
    trajectory: "dolly_in"
    transition_in: "whip_pan"

overlay_tracks:                     # 始终以全分辨率（1080P）叠加在最顶层，不受底层 pixel_3d 分辨率影响
  - track_type: "subtitle"          # subtitle | headline | comic_panel | anime_fx
    t_start: 0.0
    t_end: 7.5
    style_id: "glass_pill"
    props: {}
```

- **`video_clip` 精准逐帧解码契约**：浏览器 `<video>` 随机 seek 慢且易丢帧，接入 `video_clip` 实体时由预处理阶段按需经内置 FFmpeg 转为轻量全关键帧代理流（All-Intra）或预解序列帧，保证 `renderAt(t)` 零掉帧。
- **单段增量缓存键 `cut_hash`**：
  `cut_hash = sha256(scene_slice + lookdev + cut_camera + overlay_slice + timing_slice + referenced_assets_sha256)`
  确保在 `world_multicam` 模式下依然 100% 保留 **15 秒单段局部重渲** 能力。
- **向后兼容桥接（`LegacyShotAdapter`）**：现有 27 种 `v0.6.6` 画面积木自动映射为单 `scene` + 单 `cut` 特例，老项目零破坏。

---

### 子系统 D：统一音频插件层与单一时间基准（`engine/audio/`）

- **`providers.py`（`BaseTTSProvider` 插件接口）**：
  - 统一返回 `{ wav_path, duration_sec, word_timings?: [...] }`；**`word_timings` 明确为可选契约**，针对真人干声上传或无时间戳外部 API，内置静音检测切句 + 字符权重插值降级对齐。
  - 内置 `EdgeTTSProvider`、`LocalVoiceUploadProvider`，预留即插即用的 BYOK 高情感语音适配器（FishAudio / 豆包语音 / CosyVoice）。
- **`manifest.py`（`TTSManifest` 强指纹校验）**：严格校验 `run_id + world_spec_sha256 + narration_text_sha256`，彻底杜绝跨 Run 音频串味。
- **`beat_detector.py`（毫秒级零重依赖鼓点检测）**：
  - **严禁纯 Python 算全频谱 FFT**；改由内置 FFmpeg 先做低频带通滤波（`lowpass=f=180`）并降采样至 **`1000–2000Hz`** 单声道 PCM，Python 仅对数万采样点计算短时能量包络峰值与自相关 BPM，毫秒级出结果且对底鼓更精准。
- **`timing_grid.py`（`TimingGrid` + 静音窗口磁吸护栏）**：
  - `±0.25s` 鼓点磁吸 **严格限定在静音呼吸区间 `[speech_end + 0.05s, next_speech_start - 0.05s]` 内**，严禁一刀切进上一句台词尾音；无静音空隙时仅吸附视觉微动效/强调元素、不硬切口播。

---

### 子系统 E：可插拔渲染后端与 `.NET 10` 离屏 WebView2 步进桥

#### 1. 纯静态内嵌舞台包（`stage-runtime/`）与 `remotion-shim.ts`
- 开发构建期经 Vite 打包为纯静态 ES Module 资源内嵌至 `app/stage-runtime/`，**用户运行期零 Node.js、零 Webpack、零 Remotion**。
- `remotion-shim.ts` 完整实现：`useCurrentFrame`、`useVideoConfig`、`spring`、`interpolate`、`<AbsoluteFill>`、`<Img>`、`<Sequence>` 局部帧重映射、`delayRender / continueRender` 异步门控，并将 `@react-three/fiber` 强制切换为 **`frameloop="demand"`**，由 `renderAt(t)` 显式驱动 `invalidate() / advance()`。

#### 2. 离屏 WebView2 像素传输、合成层与色彩空间硬契约
- **独立屏幕外无边框宿主窗**：新建 `ShowInTaskbar=False`、移出屏幕可视区的独立无边框离屏宿主窗（替代主窗口 `Opacity="0.001"` 规避 WPF HWND Airspace 冲突）；启动参数必须包含：
  `--disable-background-timer-throttling --disable-renderer-backgrounding --disable-features=CalculateNativeWinOcclusion`
  并强制锁定 `RasterizationScale = 1.0` / `devicePixelRatio = 1`，避免高 DPI 缩放屏分辨率畸变。
- **完整合成层抓帧 + 零 Base64 IPC**：
  - 严禁走 Base64 字符串 IPC（防 20GB 跨进程内存爆炸）；
  - 优先采用 **CDP `Page.captureScreenshot`（抓完整浏览器合成层，100% 保留 WebGL 3D + DOM/CSS/SVG 字幕与毛玻璃）** 或 **`CoreWebView2SharedBuffer` 共享内存直写**（经 `B0` Spike 实测择优定型），直灌内置 FFmpeg stdin 编码。
- **Python ↔ `.NET 10` RPC 与生命周期契约**：采用带一次性令牌保护的本地回环 RPC（或 Named Pipe），强制支持单帧超时、作业强制取消（`Cancel`）与异常进程清理。
- **帧就绪与 `bt709` 色彩空间铁律**：
  - `renderAt(t)` 必须等待图片 `.decode()`、WebFont、GLTF/HDRI 与单帧 GPU 冲刷全部完毕再 Resolve；
  - FFmpeg 编码参数强制锁定 `-color_primaries bt709 -color_trc bt709 -colorspace bt709` 与 `scale=out_color_matrix=bt709`，彻底杜绝高清 UI 截图导出泛灰偏暗。

---

### 子系统 F：按 LookDev Profile 分派的 3D 基座与创意沙盒安全红线

- **`StudioRigProfile` 分派基座（重构自 `IndustrialStudioRig3D`）**：
  - 按 `scene.lookdev.pipeline` 自动加载对应光学配置：`industrial_pbr`（HDRI + 2048 软阴影 + ACES + 安全 Bloom）、`pixel_3d`（关闭抗锯齿 + `NearestFilter` + 硬方向光 + 禁用 Bloom + 色彩量化）、`toon_anime`（三渲二阶梯阴影 + 轮廓描边）、`blueprint_wireframe`（工程线框）。
- **精雕创意代码沙盒安全红线**：
  - AI 沙盒脚本静态扫描强制禁用 `fetch`、`XMLHttpRequest`、`WebSocket`、`eval`、`Function`、`localStorage` 与越权 `window.parent / chrome.webview` 访问；运行期强制单帧超时强杀（如 `5s`），超限自动回退安全 DSL 舞台。

---

### 子系统 G：双维度国际化架构（`i18n` · 中英文实时切换与出海内容支持）

在 AI 视频工具中，**“软件界面语言”** 与 **“成片内容语言”** 必须严格解耦（例如：国内开发者习惯用中文界面，但需要为海外 Product Hunt / X / YouTube 制作全英文宣发片）：

1. **维度 1 · 软件交互语言（`ui_locale`: `zh-CN` | `en-US`）**
   - **前端轻量词典引擎（`desktop-ui/src/i18n/`）**：采用零重依赖 TypeScript 强类型字典（`zh-CN.ts` / `en-US.ts` + `useI18n()`），顶栏提供一键 `中 / EN` 实时切换（无需重启），持久化至 `runtime/studio-settings.yaml`；
   - **原生宿主与后端同步**：`.NET 10` 启动屏/窗口标题/原生对话框文案随 `ui_locale` 同步；后端 API 返回结构化错误码与状态键，由前端按当前语言渲染；
   - **资产包双语元数据**：`.cfasset` 标准包（画面积木、字幕花样、氛围预设、叙事风格、美学宪章）扩展可选多语字段 `i18n: { "zh-CN": { name, summary }, "en-US": { name, summary } }`，缺失时平滑回退默认字段。
2. **维度 2 · 成片内容语言（`content_locale`: `auto` | `zh-CN` | `en-US`，独立配置于 `Campaign`）**
   - **编剧与文案语言锁定**：在 `Campaign` 级别显式设定成片输出语言，驱动 AI 导演生成对应语言的剧本、屏幕大字、口播旁白与字幕（`auto` 时自动跟随项目背景文档与对话语言）；
   - **语音与排版自适应**：切换 `content_locale` 时自动匹配默认神经语音音色（如 `zh-CN` 默认 `zh-CN-YunxiNeural`，`en-US` 默认 `en-US-AndrewMultilingualNeural`），舞台引擎同步切换中英文最佳字体栈、字距与英文按词换行策略。

---

## 四、7 条自动化架构门禁（`scripts/check-architecture-gates.py`）与量化 SLA

| 门禁 | 检查项 | 执裁规则与豁免边界 | 生效阶段 |
| :---: | :--- | :--- | :---: |
| **G1** | 单文件体积零豁免 | 全库 `engine/**/*.py` 与前端 `*.{ts,vue}` 强制 ≤ 500 行（推荐 ≤ 350 行） | 已生效 |
| **G2** | 严格五层单向依赖 | AST 校验 `L4 -> L3 -> L2 -> L1 -> L0`（`L3` 经 DIP 依赖 `FrameRendererBridge`） | 已生效 |
| **G3** | 统一原子写盘与状态隔离 | 禁止业务层裸 `.write_text()`，禁止非 `CommandBus` 直写 `pipeline-state.json` | 已生效 |
| **G4** | LookDev 3D 基座门禁 | 程序化 3D 舞台必须接入 `StudioRigProfile`（按 `lookdev.pipeline` 分派，兼容 `pixel_3d/toon_anime/industrial_pbr`） | 已生效/C1扩展 |
| **G5** | 三层存储只读隔离门禁 | AST 校验 `Campaign` / `Run` 阶段逻辑严禁对 `Vault/media/` 执行任何写/删操作 | Phase A1 |
| **G6** | 渲染确定性静态门禁 | 仅扫描 `stage-runtime/src/` 自研源码（排除 `node_modules` 与 `stage-runtime/bridge/` 调度核），禁止 `Date.now`/`performance.now`/裸 `Math.random`/非托管 `rAF` | Phase B1 |
| **G7** | 零硬编码外部运行时门禁 | 扫描 `engine/` 禁止宿主机绝对路径（如 `D:\soft\MotionStudio`）与隐式 `node`/`npx`/`webpack` 调用 | Phase B2 |

### 量化验收 SLA 目标
- **渲染吞吐**：`1080P @ 30fps` 1 分钟常规 2D/3D 混剪成片，主流核显/集显本机离线渲染目标 ≤ `90s`（单镜增量重渲 ≤ `15s`）；
- **内存红线**：离屏 WebView2 渲染子进程峰值常驻内存 ≤ `1.5 GB`，单任务结束后完整回收零泄漏；
- **音画字同步精度**：字幕与配音/鼓点切点误差 ≤ `±33ms`（`±1 帧`）；
- **色彩保真**：`bt709` 全链路零肉眼偏灰，2D 高清截图区域无非预期模糊。

---

## 五、零技术债渐进式施工路线图（含 `B0` Spike 与 `A3` 提前打样）

> **生产保护原则**：先将 `v0.6.6` 存为稳定基线（`dist\ClipForgeStudio-Setup-v0.6.6.exe` 继续用于日常出片）；新架构在独立开发分支渐进合入，每步通过全量门禁与回归测试。

| 阶段 | 里程碑 | 精确落地内容 | 验收标准 |
| :---: | :--- | :--- | :--- |
| **Phase A1** | `v0.7.0-a1` | `VaultStore` / `CampaignStore` / `RunStore` 三层隔离 + 轻量 `asset-index.json` + `cache/objects/` 软删除保护 + `sequence_groups[]` + 旧工作区无损迁移器 + **前端/配置 `i18n` 中英文切换底座（`ui_locale`）** + 上线 **G5** | 同一产品可建多个独立企划且零重复识意 Token；界面一键中英文实时切换无乱码；旧工作区无缝打开 |
| **Phase A2** | `v0.7.0-a2` | 抽离 `engine/audio/`（`BaseTTSProvider`、可选 `word_timings` 降级、`TTSManifest` 指纹校验、FFmpeg 低通降采样 `BeatDetector`、静音窗约束 `TimingGrid`）+ **成片语言 `content_locale` 与中英文默认音色/排版自动联动** | 鼓点磁吸不切台词尾音；纯 Python 毫秒级提节拍；中文界面可一键产出地道英文宣发片 |
| **Phase A3** | `v0.7.0-a3` | `WorldSpec v2.1`（多 `scenes[]` + `cuts[]` + 顶层 `overlay_tracks[]` + `cut_hash` + `LegacyShotAdapter`）+ `SequenceFrameAnalyzer`（`8–10fps @ 320×180` 抗噪 `diff_bbox` + 滚动/切页区分） | **【提前实战打样】用现有渲染器产出「灵动岛」第一版真实宣发样片**，用真成片验收 `WorldSpec` 与 `diff_bbox` |
| **Phase B0** | `v0.8.0-spike` | **1–2 天离屏抓帧 Spike**：独立屏幕外宿主窗 + `remotion-shim.ts`（含 R3F `demand` 步进与 `delayRender`）+ 实测 1 个重 3D 舞台与 1 个混排 DOM 舞台的抓帧速率、内存曲线与 `bt709` 色彩 | 抓帧速率、内存、DOM+WebGL 完整合成与色彩 100% 达标，锁定最优传输方案后再进 B1 |
| **Phase B1** | `v0.8.0-a1` | 纯静态 `stage-runtime/` 全量平移 27 种现有积木 + `loadScene / renderAt(t)` 确定性协议 + 上线 **G6** | 右侧预览窗支持毫秒级拖拽实时预览，完全脱离 Remotion |
| **Phase B2** | `v0.8.0-a2` | `.NET 10` 离屏步进桥直连 FFmpeg `bt709` 编码 + `FrameRendererBridge` DIP 注入 + `webview2_renderer.py` 接管主渲染 + 退场 `MotionStudio` + 上线 **G7** | 移除 `D:\soft\MotionStudio` 后，单文件安装程序 100% 独立稳定出片且预览即成片 |
| **Phase C1** | `v0.9.0-a1` | 可组合 3D 世界图播放器 + `StudioRigProfile`（`Pixel3D` / `Toon` / `Blueprint` / `PBR`）+ 无限 2D 逻辑图解画布升级 + 创意沙盒安全拦截 | 零预置模板可凭空生成跨管线混剪风格化 3D 短片，消除低模塑料感 |
| **Phase C2** | `v0.9.0` | `.mp4` 实操录屏自动裁剪死水段 + 热区聚焦跟踪 + 接入高情感 BYOK TTS（FishAudio/豆包/CosyVoice） | 用新版实战产出 **灵动岛（迭代版）→ myLedger → ClipForge 自证大片** 三条标杆片 |
| **Phase D** | `v1.0+` | 2.5D 分层立绘演员 + 3D VRM 标准角色规范（`MToon` + `SpringBone` + 8–12fps 抽帧）+ 按需挂载 `Godot 4` 独立片场 Runner 插件 | 统一 `WorldSpec` 同时驱动 2.5D 与 3D VRM 混剪漫剧/动漫短剧投产 |
