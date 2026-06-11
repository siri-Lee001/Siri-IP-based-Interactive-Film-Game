# Providers（跨平台可插拔能力）

目标：让 Skill 在“不同平台能力不一致”的情况下仍可运行。  
做法：在需要生图/生视频时，先与用户确认走哪条路线；若选择“直接生成”，则按**优先级**尝试：

1. 平台已内置能力 / 已有 Skill  
2. 已连接的 MCP 工具  
3. 用户提供的第三方接口（URL + 报文模板 + 密钥）→ 写入 `providers/*.json` 后由调用器统一发请求

> 注意：若没有可用能力与接口，本 Skill 必须诚实提示用户改用“本地素材”或提供接口信息，不允许假装已生成成功。

---

## 1) 你需要提供什么（当平台没有生图/生视频能力时）

### 生图接口
请提供：
- `endpoint`：完整 URL
- `method`：`POST`/`GET`
- `headers`：至少包含鉴权（如 `Authorization` / `X-API-Key`）
- `bodyTemplate`：请求 JSON 模板（里面用占位符）
- `responseMap`：响应里“图片 URL 或 base64”在什么字段

### 生视频接口
请提供：
- 同上（endpoint/method/headers/bodyTemplate/responseMap）
- 还要明确：是否支持“首帧参考图/参考视频”，对应字段名是什么
- 是否异步：如果异步，给出“轮询状态接口”或“回调字段”

---

## 2) 配置文件

把用户给的接口信息保存为项目目录或 Skill 目录下的 Provider 配置（建议放项目目录，方便单项目管理）：

- `providers/image.provider.json`
- `providers/video.provider.json`

Schema 见：
- `providers/provider.schema.json`

---

## 3) 占位符约定（bodyTemplate 中可用）

图片生成（image）常用占位符：
- `{{PROMPT}}`：最终提示词
- `{{NEGATIVE_PROMPT}}`：可选
- `{{WIDTH}}` / `{{HEIGHT}}`
- `{{SEED}}`

视频生成（video）常用占位符：
- `{{PROMPT}}`
- `{{DURATION_SECONDS}}`
- `{{FPS}}`
- `{{ASPECT_RATIO}}`（如 `16:9`/`9:16`）
- `{{FIRST_FRAME_IMAGE_BASE64}}`（可选，建议用“故事板图”做参考图，稳定提升一致性与镜头质量）
- `{{FIRST_FRAME_IMAGE_DATA_URL}}`（可选，若接口需要 data url 格式可用）

参考图最佳实践（强烈建议）：
- 节点视频：优先用 `media.storyboardImage` 作为参考图（其次 `sceneImage`）
- 结局视频：也必须先生成 `media.storyboardImage`（如 `assets/images/storyboards/E0_board.jpg`），再生成结局插画 `media.endingImage`，避免“参考图与结局图混用导致视频不可控”

---

## 4) 静态图合成视频（本地降级）

当用户选择“静态图合成视频”：
- 输入：节点故事板/节点海报/结局图等静态图
- 输出：`assets/videos/<节点ID>.mp4`（≥5秒，推荐 10–15 秒）
- 方式：ffmpeg Ken Burns 运镜（默认不裁切；必要时留边）

字幕与旁白推荐策略（v1.0 默认）：
- 字幕：走网页层字幕区（来自 `story.json`），避免视频硬字幕被截断
- 旁白/台词：网页端朗读（如浏览器 TTS），并提供“静音/开声音”按钮
- 仅当用户明确要求“烧录字幕/混音到视频文件”时才走增强链路

相关说明参考：
- `IMPLEMENTATION_NOTES.md`
