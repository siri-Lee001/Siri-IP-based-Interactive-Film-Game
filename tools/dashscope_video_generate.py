import json
import os
import base64
import re
import sys
import time
import urllib.request
from pathlib import Path


def deep_get(obj, path: str):
    cur = obj
    for part in re.split(r"\.(?![^\[]*\])", path):
        if not part:
            continue
        m = re.match(r"^(\w+)\[(\d+)\]$", part)
        if m:
            key, idx = m.group(1), int(m.group(2))
            cur = cur.get(key, [])
            cur = cur[idx]
        else:
            if isinstance(cur, dict):
                cur = cur.get(part)
            else:
                return None
        if cur is None:
            return None
    return cur


def read_api_key(project_dir: Path) -> str:
    k = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if k:
        return k
    env_md = project_dir / "ENV.md"
    if env_md.exists():
        m = re.search(r'sk-[0-9a-fA-F]{20,}', env_md.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(0)
    raise RuntimeError("Missing DASHSCOPE_API_KEY. Set env var or provide project ENV.md.")


def http_json(method: str, url: str, headers: dict, body: dict | None):
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url=url, data=data, method=method.upper())
    for k, v in headers.items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8", errors="ignore"))


def download(url: str, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url=url, method="GET")
    with urllib.request.urlopen(req, timeout=600) as resp, open(out_path, "wb") as f:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
        f.flush()
        os.fsync(f.fileno())
    if out_path.stat().st_size <= 0:
        raise RuntimeError(f"Downloaded video is empty: {out_path}")


def read_image_base64(project_dir: Path, rel_path: str | None) -> tuple[str, str] | tuple[None, None]:
    """
    Returns (raw_base64, data_url_base64) for a local image path relative to project_dir.
    If file missing or path empty, returns (None, None).
    """
    if not rel_path:
        return None, None
    p = (project_dir / rel_path).resolve()
    if not p.exists() or p.stat().st_size <= 0:
        return None, None
    ext = (p.suffix or ".jpg").lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else ("image/png" if ext == "png" else "application/octet-stream")
    raw = base64.b64encode(p.read_bytes()).decode("ascii")
    return raw, f"data:{mime};base64,{raw}"


def build_prompt(story_meta: dict, node: dict) -> str:
    q = (story_meta.get("questionnaire") or {})
    style = q.get("visual_style", "CG写实")
    mood = q.get("mood", "轻松搞笑")
    tone = q.get("color_tone", "明亮治愈")

    title = (node.get("title") or "").strip()
    desc = (node.get("description") or "").strip()
    dialogue = (node.get("dialogue") or "").strip()
    narration = (node.get("narration") or "").strip()

    # Note: voiceover is model-dependent. We include dialogue/narration in prompt to encourage speech-like audio.
    lines = []
    lines.append(f"{style}风格，{tone}色调，整体情绪偏{mood}。竖屏 9:16。明亮通透，高调光。")
    lines.append("主角：一只小灰鸟（略丑但可爱），坚信自己是神鸟。周围小动物会嘲笑它。")
    lines.append(f"镜头：{title}。{desc}")
    if narration:
        lines.append(f"旁白（自然中文）：{narration}")
    if dialogue:
        # Keep as spoken lines
        lines.append(f"对白（自然中文）：{dialogue}")
    lines.append("音频要求：自动生成合适的中文配音（旁白/对白自然清晰）、配合剧情的背景配乐与环境音，整体混音均衡，不要出现刺耳噪声或明显失真。")
    lines.append("要求：画面稳定、主体清晰、无可读文字、无水印。")
    return "\n".join(lines)


def main():
    if len(sys.argv) < 3:
        print(
            "Usage: python dashscope_video_generate.py <project_dir> <story_json_path> [provider_json_path] "
            "[--only N0,N1,...] [--skip-existing]",
            file=sys.stderr,
        )
        sys.exit(2)

    project_dir = Path(sys.argv[1]).resolve()
    story_path = Path(sys.argv[2]).resolve()
    provider_path = (
        Path(sys.argv[3]).resolve()
        if (len(sys.argv) >= 4 and not str(sys.argv[3]).startswith("--"))
        else (project_dir / "providers" / "video.provider.json")
    )
    if not provider_path.exists():
        raise FileNotFoundError(provider_path)

    only_ids = None
    skip_existing = False
    argv_tail = sys.argv[4:] if provider_path != (project_dir / "providers" / "video.provider.json") else sys.argv[3:]
    i = 0
    while i < len(argv_tail):
        a = argv_tail[i]
        if a == "--only" and i + 1 < len(argv_tail):
            only_ids = [x.strip() for x in argv_tail[i + 1].split(",") if x.strip()]
            i += 2
            continue
        if a == "--skip-existing":
            skip_existing = True
            i += 1
            continue
        i += 1

    provider = json.loads(provider_path.read_text(encoding="utf-8"))
    http_cfg = provider["http"]

    api_key = read_api_key(project_dir)
    headers = dict(http_cfg["headers"])
    # Substitute key
    for hk, hv in list(headers.items()):
        headers[hk] = hv.replace("{{API_KEY}}", api_key)

    story = json.loads(story_path.read_text(encoding="utf-8"))
    meta = story.get("meta") or {}
    q = meta.get("questionnaire") or {}

    vd = meta.get("videoDefaults") or {}
    ratio = (vd.get("ratio") or ("9:16" if q.get("aspect_ratio") == "竖版9:16" else "16:9")).strip()
    resolution = (vd.get("resolution") or "720P").strip()
    duration_default = int(vd.get("durationSeconds") or 5)

    endpoint = http_cfg["endpoint"]
    status_endpoint_tpl = (http_cfg.get("async") or {}).get("statusEndpoint") or ""
    status_path = (http_cfg.get("async") or {}).get("statusPath") or "output.task_status"
    success_value = (http_cfg.get("async") or {}).get("successValue") or "SUCCEEDED"
    result_path = (http_cfg.get("async") or {}).get("resultPath") or "output.video_url"

    body_tpl = http_cfg["bodyTemplate"]
    # bodyTemplate contains placeholders for prompt/duration/etc.

    nodes = story.get("nodes") or []
    for node in nodes:
        if only_ids and node.get("id") not in only_ids:
            continue
        media = node.get("media") or {}
        rel_out = media.get("video")
        if not rel_out:
            continue
        out_path = (project_dir / rel_out).resolve()
        if skip_existing and out_path.exists() and out_path.stat().st_size > 0:
            print(f"[{node.get('id')}] SKIP (exists) -> {out_path.name}")
            continue

        prompt = build_prompt(meta, node)
        duration = int(media.get("durationSeconds") or duration_default)
        ref_rel = media.get("videoRefImage") or media.get("storyboardImage") or media.get("sceneImage") or media.get("poster")
        ref_b64, ref_data_url = read_image_base64(project_dir, ref_rel)

        def subst(obj):
            if isinstance(obj, str):
                if obj.strip() == "{{DURATION_SECONDS}}":
                    return duration
                # Optional reference image placeholders (provider decides which field to use)
                if obj.strip() in ("{{FIRST_FRAME_IMAGE_BASE64}}", "{{REFERENCE_IMAGE_BASE64}}"):
                    return ref_b64 or ""
                if obj.strip() in ("{{FIRST_FRAME_IMAGE_DATA_URL}}", "{{REFERENCE_IMAGE_DATA_URL}}"):
                    return ref_data_url or ""
                return (
                    obj.replace("{{PROMPT}}", prompt)
                    .replace("{{ASPECT_RATIO}}", ratio)
                    .replace("{{RESOLUTION}}", resolution)
                    .replace("{{DURATION_SECONDS}}", str(duration))
                )
            if isinstance(obj, dict):
                return {k: subst(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [subst(x) for x in obj]
            return obj

        body = subst(body_tpl)

        # Create task
        rsp = http_json(http_cfg["method"], endpoint, headers, body)
        task_id = deep_get(rsp, http_cfg["responseMap"]["path"])
        if not task_id:
            raise RuntimeError(f"Failed to create task for {node.get('id')}: {rsp}")

        if not status_endpoint_tpl:
            raise RuntimeError("Provider async.statusEndpoint missing.")

        # Poll status
        video_url = None
        for _ in range(60):  # up to ~15 minutes with 15s interval
            time.sleep(15)
            status_url = status_endpoint_tpl.replace("{task_id}", str(task_id))
            status_rsp = http_json("GET", status_url, {"Authorization": headers["Authorization"]}, None)
            st = deep_get(status_rsp, status_path)
            if st == success_value:
                video_url = deep_get(status_rsp, result_path)
                break
            if st in ("FAILED", "CANCELED"):
                raise RuntimeError(f"Task failed for {node.get('id')}: {status_rsp}")

        if not video_url:
            raise TimeoutError(f"Timeout waiting for task {task_id} ({node.get('id')})")

        download(str(video_url), out_path)
        print(f"[{node.get('id')}] OK -> {out_path.name}")


if __name__ == "__main__":
    main()
