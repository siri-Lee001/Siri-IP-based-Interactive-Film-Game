import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path


def aspect_to_ratio(aspect: str) -> str:
    return "9:16" if aspect == "竖版9:16" else "16:9"


def default_duration_by_length(length: str) -> int:
    # Conservative defaults; user can override per node via media.durationSeconds
    if length == "短":
        return 10
    if length == "中":
        return 12
    if length == "长":
        return 15
    return 10


def normalize_filename(s: str) -> str:
    # Keep it safe for file names
    s = re.sub(r"[\\/:*?\"<>|]+", "_", s)
    return s.strip()[:120] if s else "untitled"


def build_character_ref_block(story: dict, node: dict) -> str:
    chars = story.get("characters") or []
    id_map = {str(ch.get("id")): ch for ch in chars}
    refs = []
    for cid in node.get("characterRefs") or []:
        ch = id_map.get(str(cid))
        if not ch:
            continue
        img = ch.get("images") or {}
        local_refs = ch.get("referenceImages") or []
        source = ch.get("imageSourceStrategy") or ("local" if local_refs else "generate")
        ref_paths = [p for p in [img.get("sheet"), img.get("front"), img.get("side"), img.get("back"), img.get("face")] if p]
        ref_paths.extend([p for p in local_refs if p and p not in ref_paths])
        line = f"角色：{ch.get('name')}"
        if ch.get("visualState"):
            line += f"（{ch.get('visualState')}）"
        if source == "local":
            line += "；该角色已有用户确认过的本地角色图，后续画面必须优先沿用这些参考图，不得擅自重新设计。"
        else:
            line += "；该角色已有确认过的角色定妆基准图，后续画面必须保持一致。"
        if ref_paths:
            line += f" 参考图路径：{'；'.join(ref_paths)}"
        refs.append(line)
    return "\n".join(refs)


def build_scene_prompt(story: dict, meta: dict, node: dict, aspect_ratio: str) -> str:
    q = (meta.get("questionnaire") or {})
    style = q.get("visual_style", "二次元动漫")
    tone = q.get("color_tone", "古风淡雅")
    mood = q.get("mood", "轻松搞笑")
    title = (node.get("title") or "").strip()
    desc = (node.get("description") or "").strip()
    char_block = build_character_ref_block(story, node)
    # Internal prompt, keep concise but directive
    return (
        f"互动影游节点场景图（{aspect_ratio}，用于网页展示与视频开场）："
        f"{style}风格，{tone}色调，整体情绪偏{mood}。"
        f"场景：{title}。{desc}。"
        f"{('角色一致性要求：' + char_block + '。') if char_block else ''}"
        f"画面要求：角色全身从头到脚可见，清晰构图，明亮通透，避免过暗。"
        f"禁止出现可读文字。高细节，高质感。"
    )


def build_storyboard_prompt(story: dict, meta: dict, node: dict, aspect_ratio: str, duration_seconds: int, segment_seconds: int) -> str:
    q = (meta.get("questionnaire") or {})
    style = q.get("visual_style", "二次元动漫")
    tone = q.get("color_tone", "古风淡雅")
    mood = q.get("mood", "轻松搞笑")
    title = (node.get("title") or "").strip()
    char_block = build_character_ref_block(story, node)

    # Use node text as script material for storyboard decomposition
    parts = []
    for k in ("description", "narration", "dialogue", "endingText"):
        v = (node.get(k) or "").strip()
        if v:
            parts.append(f"{k}：{v}")
    script = "\n".join(parts) if parts else (title or "（无剧情文本）")

    # The prompt below is intended to be sent DIRECTLY to an image generation model
    # to generate a storyboard still (one image containing 3x3 keyframes + tri-view + prop thumbnails).
    return f"""故事板图片（{aspect_ratio}，用于后续视频生成参考）：{style}风格，{tone}色调，情绪偏{mood}。
节点：{title}
节点时长：{duration_seconds}秒；故事板分段：{segment_seconds}秒/段（用于计算需要几个故事板概念，不必在图上写字）

核心要求（严格执行）：
1) 生成一张“电影级故事板大图”，画面为 3x3 网格，共 9 个连续关键帧（01/09-09/09）。
2) 左侧附加：角色全身三视图（正/侧/背，必须从头到脚）+ 核心道具缩略图。
3) 所有关键帧必须出现同一角色的全身像，造型完全一致（不变脸、不换衣服、不换发型、不换道具）。
4) 光影强制：必须明亮、通透，高调柔和照明；严格遵守剧情中的光源（阳光/月光/灯光等），禁止暗调、低光、重阴影。
5) 禁止出现任何可读文字（包括字幕、编号、注释都不要写出来）。
6) 若已存在用户确认过的角色图/三视图/设定图，必须优先沿用，不得擅自改脸、改发型、改服装体系。

剧情素材（用于镜头拆解，按时间顺序）：
{script}

角色一致性参考（严格执行）：
{char_block or "（未显式指定角色参考；如项目里已有角色定妆图，仍应优先沿用）"}

镜头语言（让画面更“高级/更情绪”）：
- 镜头节奏：从全景建立场景 → 中景推进动作 → 近景强调表情/道具 → 收束回全景
- 构图：主体明确，留白有节奏，层次清晰
- 质感：高细节，清晰，避免糊和噪点
"""


def main():
    if len(sys.argv) < 2:
        print("Usage: python generate_node_prompts.py <project_dir> [story_json=story.json]", file=sys.stderr)
        sys.exit(2)

    project_dir = Path(sys.argv[1]).resolve()
    story_path = project_dir / (sys.argv[2] if len(sys.argv) >= 3 else "story.json")
    if not story_path.exists():
        raise FileNotFoundError(story_path)

    story = json.loads(story_path.read_text(encoding="utf-8"))
    meta = story.get("meta") or {}
    q = meta.get("questionnaire") or {}
    aspect_ratio = aspect_to_ratio(q.get("aspect_ratio", "竖版9:16"))

    default_duration = default_duration_by_length(q.get("length", "短"))
    prompts_dir = project_dir / "assets" / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)

    changed = False
    for node in story.get("nodes") or []:
        media = node.get("media") or {}

        duration = int(media.get("durationSeconds") or default_duration)
        seg = int(media.get("storyboardSegmentSeconds") or min(15, max(5, duration)))

        # File naming convention (do not overwrite existing paths if present)
        if not media.get("sceneImage"):
            media["sceneImage"] = f"assets/images/scenes/{node['id']}.jpg"
            changed = True
        sb_default = f"assets/images/storyboards/{node['id']}_board.jpg"
        ending_img = (media.get("endingImage") or "").strip()
        sb_cur = (media.get("storyboardImage") or "").strip()
        # 结局也必须有独立的故事板图：避免把 endingImage 当故事板用，导致“参考图不对/质量不可控”
        if node.get("isEnding") is True:
            if (not sb_cur) or (ending_img and sb_cur == ending_img):
                media["storyboardImage"] = sb_default
                changed = True
        else:
            if not sb_cur:
                media["storyboardImage"] = sb_default
                changed = True

        # Decide which image should be fed to video API by default
        prefer = media.get("storyboardImage") or media.get("sceneImage") or media.get("poster")
        if prefer and media.get("videoRefImage") != prefer:
            media["videoRefImage"] = prefer
            changed = True

        # Generate prompts
        if not media.get("scenePrompt"):
            media["scenePrompt"] = build_scene_prompt(story, meta, node, aspect_ratio)
            changed = True
        if not media.get("storyboardPrompt"):
            media["storyboardPrompt"] = build_storyboard_prompt(story, meta, node, aspect_ratio, duration, seg)
            changed = True

        # Persist duration settings (explicit)
        if media.get("durationSeconds") != duration:
            media["durationSeconds"] = duration
            changed = True
        if media.get("storyboardSegmentSeconds") != seg:
            media["storyboardSegmentSeconds"] = seg
            changed = True

        node["media"] = media

        # Write prompt files for human inspection / external tools
        (prompts_dir / f"{normalize_filename(node['id'])}_scene.txt").write_text(media["scenePrompt"], encoding="utf-8")
        (prompts_dir / f"{normalize_filename(node['id'])}_storyboard.txt").write_text(media["storyboardPrompt"], encoding="utf-8")

    if changed:
        # Touch createdAt to help cache bust in game.html (optional)
        meta.setdefault("updatedAt", datetime.now().astimezone().isoformat(timespec="seconds"))
        story["meta"] = meta
        story_path.write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"DONE. aspect={aspect_ratio}, nodes={len(story.get('nodes') or [])}, prompts_dir={prompts_dir}")


if __name__ == "__main__":
    main()
