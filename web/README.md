# 网页框架（可复用硬编码文件）

这套网页框架用于把 `story.json`（结构化剧本）渲染为可离线双击运行的 `game.html`。

## 目录结构（在 Skill 内）
- `templates/game.singlefile.template.html`：单文件 HTML 模板（包含地图、章节跳转、新手引导、播放器与分支逻辑）
- `web/ui.default.json`：默认 UI 配置（主题色、字体、最大宽度、功能开关、引导文案等）
- `web/ui.schema.json`：UI 配置的 JSON Schema
- `web/build-game.ps1`：构建脚本（把 `story.json + ui.json` 注入模板生成 `game.html`）

## 变量不写死（怎么实现）

1) 章节数 / 节点数  
来自 `story.json` 的 `nodes[]`，地图和章节列表自动渲染，不需要手工写节点数量。

2) 颜色主题 / 字体 / 最大宽度  
来自 `ui.json`（如果项目目录没有 `ui.json`，就使用 Skill 内置 `ui.default.json`）。
其中主题色建议按以下优先级生成：
- 用户第 9 题明确指定颜色：直接用该颜色为主色生成整套主题
- 用户选择“开盲盒”：在符合剧情气质的范围内随机一套主题色
- 否则：综合 `故事类型 + 核心情绪 + 视觉风格 + 色调倾向` 自动推断

3) 视频比例  
优先使用 `ui.layout.videoAspectRatio`（例如 `16:9` / `9:16` / `4:3` / `1:1` / `auto`）。  
当为 `auto` 时，会根据 `story.meta.questionnaire.aspect_ratio`（横版16:9/竖版9:16）自动设置。

补充（本次迭代沉淀）：
- 比例是全链路约束：问卷选了 `9:16`，则生图应使用 `portrait_9_16`，视频画布应为 `1080x1920`，网页播放器应使用 `object-fit: contain` 避免裁切。

4) 图片张数  
海报/故事板/结局图都可缺省：模板会自动回退为文字海报或不显示插画，不影响可玩性。

补充（显示策略）：
- 首页海报与结局插画采用“自适应居中显示（contain）”，避免“只看到 1/3”或被裁切。
  - 竖图优先高度（限制在视口高度内）
  - 横图优先宽度（限制最大高度）

5) 故事背景 / 节点文案 / 路线图  
全部来自当前项目的 `story.json`，**模板中不得写死具体故事内容**。  
也就是说，后续换任何剧本，页面会自动替换为对应标题、简介、路线、章节、结局文案。

## 构建 SOP（后续每次做网页就照这个调用）

在“项目目录”（包含 `story.json` 的那个文件夹）执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill>/web/build-game.ps1" -ProjectDir "<projectDir>"
```

可选：指定 UI 配置文件

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill>/web/build-game.ps1" -ProjectDir "<projectDir>" -UiConfigPath "<projectDir>\\ui.json"
```

生成结果：`<projectDir>/game.html`

## 资产生成（真实执行逻辑，新增）
本 Skill 现在提供两条可直接运行的脚本，用于把“节点时长→提示词→素材→视频”变成可执行链路：

1) 自动生成每个节点的 `scenePrompt/storyboardPrompt`，并决定视频 API 的优先参考图：
```powershell
python "<skill>/tools/generate_node_prompts.py" "<projectDir>" "story.json"
```
产出：
- 写回 `story.json`：`media.sceneImage/storyboardImage/scenePrompt/storyboardPrompt/videoRefImage/durationSeconds/storyboardSegmentSeconds`
- 写出提示词文件：`assets/prompts/<node>_scene.txt` / `assets/prompts/<node>_storyboard.txt`

2) 静态图合成视频（更丰富）：默认“角色场景图开头 + 故事板图主体段落”
```powershell
python "<skill>/tools/make_videos_from_images.py" "<projectDir>" "<projectDir>\\story.json"
```
说明：
- 合成策略为 `contain + pad`，不裁切
- 若缺少 `storyboardImage`，会回退使用 `sceneImage/poster`

## UI 功能开关（新增）
`ui.json -> features`：
- `showSoundButton`：是否显示顶部“开旁白/关旁白”按钮（默认 `true`，只控制网页 TTS，不影响视频声音）
- `showVoiceSettings`：是否显示音色选择（默认 `false`，v1.0 建议隐藏）

说明：
- 即使隐藏“音色选择”，网页仍可使用系统/浏览器可用的中文音色朗读旁白与台词。
- 当 `story.json -> meta.videoDefaults.provider` 有值时（通常表示视频来自 API / 用户上传素材，可能自带音轨），网页会默认关闭 TTS，避免与视频声音冲突；用户仍可点顶部按钮手动开启旁白。
