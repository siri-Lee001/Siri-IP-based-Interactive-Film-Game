# v1.0 落地实现备忘（降级优先保证可玩）

本文件给实现者参考：当无法接入云端视频 API 时，如何在本地仍“生成”可播放的节点视频，以满足演示与验收（分支逻辑、流程完整）。

---

## 1) 统一命名与路径

- 节点视频：`assets/videos/<NodeId>.mp4`（例：`assets/videos/N0.mp4`）
- 节点海报/故事板：`assets/images/storyboards/<NodeId>.png`
- 结局插画：`assets/images/endings/<NodeId>.png`

在 `story.json` 内写相对路径，例如：

```json
{
  "id": "N0",
  "media": {
    "video": "assets/videos/N0.mp4",
    "poster": "assets/images/storyboards/N0.png"
  }
}
```

---

## 2) 本地“静态图转视频”降级方案（推荐）

目标：10–15 秒、带轻微运镜（缩放/平移）的 MP4，避免页面显得“卡死”。

### 2.1 依赖检测
- 优先检测是否存在 `ffmpeg`。
  - 若不存在：直接使用占位 MP4（可复用同一个占位视频），并在 HTML 中提示“视频缺失”。

### 2.2 典型 ffmpeg 命令（Ken Burns 轻微缩放）

从一张图生成 12 秒 30fps 的视频（以 1080x1920 为例，可按横竖版调整）：

```bash
ffmpeg -y -loop 1 -i input.png -t 12 -r 30 ^
  -vf "scale=1080:1920,zoompan=z='min(1.12,1+0.0015*on)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=360:s=1080x1920" ^
  -c:v libx264 -pix_fmt yuv420p output.mp4
```

提示：
- 竖版：`1080x1920`；横版：`1920x1080`
- 若输入图比例不同，可在 `scale` 前增加 `pad` 或 `crop` 策略

---

## 3) “单文件 HTML” vs “文件夹 HTML+素材”

### 3.1 单文件（可选）
当总视频体积很小（例如 ≤ 50MB）：
- 可把视频读入并转为 Base64 DataURI 注入 HTML（注意体积会膨胀约 1.33 倍）
- 风险：浏览器加载慢、内存占用高

### 3.2 文件夹（推荐默认）
产出：
- `game.html`
- `assets/...`
优点：稳定、可扩展、加载快。

若用户需要“可分发”：
- 再生成 `export.zip`（将 `game.html` 与 `assets` 一起压缩）。

---

## 4) CORS/本地读取注意

为了支持“直接双击打开”：
- 不要依赖 `fetch('story.json')` 读取本地 JSON（不同浏览器会被 CORS 限制）
- 建议把 `story.json` 的内容**内嵌**进 `game.html`（模板中 `__STORY_JSON__` 位置）

---

## 5) 失败处理（建议）

- 缺视频：不阻塞游玩；显示提示；仍展示 choices
- 目标节点不存在：提示“找不到节点”，不崩溃
- 结局节点：默认无 choices；如果结局也有视频，可先播视频再到结局页

