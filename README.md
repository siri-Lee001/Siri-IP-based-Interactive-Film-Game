# ai_interactive_film_generator（IP 影游一键生成）

把一句话/短剧本，做成**可离线双击运行**的 HTML 互动影游：分支剧情、地图跳转、节点视频播放、结局收束。

本仓库同时包含：
- 技能实现：`.trae/skills/ai_interactive_film_generator/`
- 生成出的项目样例：`output/`

---

## 适用人群

- 想快速做“互动短剧/互动影游/分支剧情 demo”的创作者
- 想把故事结构化成节点、可视化路线图并落地成可试玩网页的团队
- 需要“先跑通可玩逻辑，再逐步补素材/替换成高质量视频”的制作流程

---

## 核心能力

- **6 次询问的交互流程**：先要故事，再补关键缺口，然后逐步确认剧本/角色图/节点图/视频/网页主题色
- **角色一致性闭环**：先做“角色定妆多视角图（21:9）”，再做节点场景图与故事板图
- **结局质量控制**：每个结局也必须有故事板图，结局视频播完跳回结局图 + 结局文案
- **可降级落地**：无视频 API 时可用“静态图 + 轻微运镜”本地合成 mp4，照样可试玩
- **离线可玩**：输出 `game.html`，双击即可游玩（Chrome/Edge）

---

## 目录结构

```text
.trae/skills/ai_interactive_film_generator/   # 技能本体
  SKILL.md                                   # 能力边界与生成策略（权威说明）
  WORKFLOW_SOP.md                            # 运行 SOP（详细版）
  prompts/                                   # 提示词模板库
  schemas/                                   # story.json schema
  providers/                                 # API provider 模板（不含密钥）
  templates/                                 # game.html 模板
  tools/                                     # 真实执行脚本（生成提示词/合成视频/打包/自检）
  web/                                       # 打包脚本与 ui 默认配置

output/<项目名>/                              # 每次生成的影游项目目录
  story.json                                 # 结构化剧本（权威源）
  ui.json                                    # UI 配置（主题色、布局、功能开关）
  game.html                                  # 可双击运行的影游
  assets/
    images/ (poster/scenes/storyboards/endings/characters)
    videos/
  providers/                                 # 当前项目的视频 provider（可选）
  log.json                                   # 过程日志（建议保留）
```

---

## 运行 SOP（简明版）

下面是“手工跑通一轮”的最短路径（用于你本地调试/复现）。真实对话运行请以 `SKILL.md` + `WORKFLOW_SOP.md` 为准。

### 1) 准备项目

确保项目目录（例如 `output/仙魔大战·小路三结局/`）里至少有：
- `story.json`
- `assets/`（可先缺素材）

### 2) 生成节点提示词（可选，但推荐）

```powershell
python '.trae/skills/ai_interactive_film_generator/tools/generate_node_prompts.py' `
  'output/你的项目目录'
```

它会写回 `story.json`，并补齐：
- `media.scenePrompt`
- `media.storyboardPrompt`
- 以及更稳的 `storyboardImage/videoRefImage` 路径等

### 3) 生成/整理角色定妆提示词（可选，但推荐）

```powershell
python '.trae/skills/ai_interactive_film_generator/tools/generate_character_prompts.py' `
  'output/你的项目目录'
```

它会为 `characters[]` 补齐：
- `characterSheetPrompt`
- `images.sheet/front/side/back/face`
并写出提示词文件到 `assets/prompts/characters/`

### 4) 纯本地“静态图合成视频”（不调用任何 API）

```powershell
# 可选：为了测试更快，降到 1280x720
$env:AIFILM_VIDEO_SIZE='1280x720'

python '.trae/skills/ai_interactive_film_generator/tools/make_videos_from_images.py' `
  'output/你的项目目录' `
  'output/你的项目目录/story.json'
```

合成规则（脚本内置）：
- 先用 `sceneImage` 做 2 秒开场（含 `contain+pad`，不裁切）
- 再用 `storyboardImage` 做剩余段落
- 生成 `assets/videos/<节点ID>.mp4`（并附带空白音轨，保证播放器兼容）

### 5) 打包生成 `game.html`

```powershell
powershell -ExecutionPolicy Bypass -File '.trae/skills/ai_interactive_film_generator/web/build-game.ps1' `
  -ProjectDir 'output/你的项目目录'
```

### 6) 资产自检（强烈推荐）

```powershell
python '.trae/skills/ai_interactive_film_generator/tools/verify_project_assets.py' `
  'output/你的项目目录' `
  'output/你的项目目录/story.json'
```

如果看到 `ASSET VERIFY: OK`，基本就能离线试玩。

---

## 机制与流程图

### 交互流程（6 次询问）

```mermaid
flowchart TD
  A[第一次询问：用户给故事主题/剧本] --> B[自动拆解：能推断就填，缺的列出来]
  B -->|信息不足| C[第二次询问：一次性补问8题<br/>视频风格/类型/情绪/长度/互动深度/比例/执行模式/注意事项]
  B -->|信息足够| D[第三次询问：产出角色小传+剧本+地图框架并让用户确认]
  C --> D
  D -->|用户确认剧本| E[第四次询问：角色图来源<br/>直接生成 / 使用本地已有角色图]
  E --> F[生成并确认角色定妆（21:9多视角）]
  F --> G[第五次询问：节点图来源<br/>直接生成 / 使用本地已有图片]
  G --> H[生成并确认 节点场景图+故事板图+结局图]
  H --> I[第六次询问：生视频方式<br/>视频API / 静态图合成 / 本地视频]
  I --> J[生成视频]
  J --> K[确认网页主题色（不答则AI判断）]
  K --> L[生成 game.html + 资产自检 + 交付]
```

### 素材生成链路（推荐）

```mermaid
flowchart LR
  R[角色定妆图 21:9] --> S[节点场景图 scene still]
  R --> SB[节点故事板图 storyboard still]
  SB --> V[视频参考图 videoRefImage（优先故事板）]
  S --> M[静态合成视频：开场段]
  SB --> N[静态合成视频：主体段]
  M --> O[concat -> mp4]
  N --> O
  O --> H[game.html 可离线试玩]
```

---

## 提示词库（按“节点/阶段”整理）

这里的“节点”指的是生成流程的关键节点（不是剧情节点 N0/E0）。

### 节点1：结构化剧本（LLM 输出 story.json）

> 说明：实际对话由模型生成；以下给出推荐提示词骨架，便于你迁移到其它模型/平台。

```text
你是互动影游编剧与分镜师。请基于用户输入与问卷答案，生成严格可解析的 JSON（禁止 Markdown、禁止解释）。

目标：
- 生成可离线双击运行的互动影游数据：story.json
- 节点数匹配故事长度：{{LENGTH}}
- 分支结构匹配互动深度：{{INTERACTIVITY}}
- 画面比例：{{ASPECT_RATIO}}（后续图片/视频/网页必须一致）
- 结局必须 >= 1 个，并写明 isEnding=true
- 每个结局也必须预留 storyboardImage 与 endingImage

必须输出字段：
- meta: title/slug/tagline/synopsis/questionnaire/runMode/videoDefaults
- characters[]: 角色小传、外观、关键词；允许按视觉状态拆分（幼年/成年/入魔/修仙）
- nodes[]: N0..Nx / E0..Ex，含 description/dialogue/narration/choices/isEnding/endingText/media

硬规则：
- 不生成任何真实密钥/隐私信息
- 不要写死在模板里；所有故事内容必须来自 story.json
```

### 节点2：第二次询问（信息不足补问模板）

模板文件：`.trae/skills/ai_interactive_film_generator/prompts/intake_questions_step2.md`

### 节点3：角色定妆多视角图（不限物种）

模板文件：`.trae/skills/ai_interactive_film_generator/prompts/character_sheet_prompt_template.md`

关键约束（摘要）：
- 21:9 超宽合成图
- 左特写 / 中三视图 / 右 2×3 表情与角度网格
- **不允许任何可读文字**
- **不限物种**：动物/妖怪/机器人也必须先做定妆一致性

### 节点4：节点场景图与故事板图

脚本：`.trae/skills/ai_interactive_film_generator/tools/generate_node_prompts.py`

它会生成：
- `media.scenePrompt`（用于 `sceneImage`）
- `media.storyboardPrompt`（用于 `storyboardImage`）
- 并把“本地角色图优先/角色定妆一致性”写进提示词（当 `characterRefs/referenceImages` 存在时）

故事板提示词模板（镜头语言约束）：`.trae/skills/ai_interactive_film_generator/prompts/storyboard_prompt_template.md`

### 节点5：生视频（可选）

1) 视频 API（示例：DashScope）
- 脚本：`.trae/skills/ai_interactive_film_generator/tools/dashscope_video_generate.py`
- Provider 模板：`.trae/skills/ai_interactive_film_generator/providers/video.provider.template.json`
- 支持把 `media.videoRefImage` 注入为 `{{FIRST_FRAME_IMAGE_DATA_URL}}`（用于参考图模式）

2) 静态图合成视频（本地）
- 脚本：`.trae/skills/ai_interactive_film_generator/tools/make_videos_from_images.py`
- 默认 `contain+pad`，避免裁切；并做“0 字节文件”落盘兜底

### 节点6：打包 HTML

脚本：`.trae/skills/ai_interactive_film_generator/web/build-game.ps1`  
模板：`.trae/skills/ai_interactive_film_generator/templates/game.singlefile.template.html`

---

## 安全机制

### 成本与权限门禁

- 任何“视频 API 生成”必须在对话里**明确得到用户允许**后才会触发
- 默认优先可落地路径：本地素材 / 静态图合成视频，先保证可试玩

### 密钥与打包规则

- Skill 不内置任何密钥
- Provider 使用占位符（如 `{{API_KEY}}`）
- 打包 zip **不包含任何密钥文件**（见下文“打包上传”）

### 离线播放与资产可靠性

- `file://` 本地双击场景下，禁止随意追加 cache-bust query，避免资源路径失效
- `verify_project_assets.py` 会检查：
  - 引用视频是否存在、是否为 0 字节、ffprobe 是否可读
  - `game.html` 是否存在可能导致 `file://` 播放失败的写法

---

## 打包上传（不含密钥）

仓库根目录会生成一个 zip（仅包含 Skill 本体）方便你上传网盘：
- `.trae/skills/ai_interactive_film_generator/`
- 自动排除：`__pycache__/`、`tools/_render_tmp/`、`*.pyc`

生成后文件名示例：
- `ai_interactive_film_generator_skill_v1.2.zip`

---

## 相关文档

- Skill 总览与能力边界：`.trae/skills/ai_interactive_film_generator/SKILL.md`
- 运行 SOP（详细版）：`.trae/skills/ai_interactive_film_generator/WORKFLOW_SOP.md`
- Provider 接入说明：`.trae/skills/ai_interactive_film_generator/providers/README.md`

