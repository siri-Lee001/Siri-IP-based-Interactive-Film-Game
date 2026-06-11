import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def ensure_parent(p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)


def get_aspect_size(aspect: str) -> tuple[int, int]:
    # Optional override (e.g. 720x1280) for lightweight test videos
    env = os.environ.get("AIFILM_VIDEO_SIZE", "").strip().lower()
    if "x" in env:
        try:
            w, h = env.split("x", 1)
            ww, hh = int(w), int(h)
            if ww >= 256 and hh >= 256:
                return ww, hh
        except Exception:
            pass
    if aspect == "横版16:9":
        return 1920, 1080
    if aspect == "竖版9:16":
        return 1080, 1920
    return 1080, 1920


def resolve_media(project_dir: Path, rel: str | None) -> Path | None:
    if not rel:
        return None
    return (project_dir / rel).resolve()


def pick_scene_image(project_dir: Path, story: dict, node: dict) -> Path | None:
    media = node.get("media") or {}
    for key in ("sceneImage", "poster", "endingImage"):
        p = resolve_media(project_dir, media.get(key))
        if p and p.exists():
            return p
    p = resolve_media(project_dir, (story.get("meta") or {}).get("poster"))
    if p and p.exists():
        return p
    return None


def pick_storyboard_image(project_dir: Path, node: dict) -> Path | None:
    media = node.get("media") or {}
    for key in ("storyboardImage",):
        p = resolve_media(project_dir, media.get(key))
        if p and p.exists():
            return p
    return None


def render_segment(
    ffmpeg: str,
    src_img: Path,
    out_mp4: Path,
    width: int,
    height: int,
    seconds: float,
    fps: int,
    zoom: float,
) -> None:
    ensure_parent(out_mp4)
    d_frames = int(seconds * fps)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"zoompan=z='min({zoom},1+0.00012*on)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={d_frames}:s={width}x{height}"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-i",
        str(src_img),
        "-f",
        "lavfi",
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-t",
        str(seconds),
        "-r",
        str(fps),
        "-vf",
        vf,
        "-shortest",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    if out_mp4.stat().st_size <= 0:
        raise RuntimeError(f"Rendered mp4 is empty: {out_mp4}")


def concat_segments(ffmpeg: str, segs: list[Path], out_mp4: Path) -> None:
    ensure_parent(out_mp4)
    concat_list = out_mp4.parent / (out_mp4.stem + ".concat.txt")
    concat_list.write_text("\n".join([f"file '{p.as_posix()}'" for p in segs]), encoding="utf-8")
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    if out_mp4.stat().st_size <= 0:
        raise RuntimeError(f"Concat mp4 is empty: {out_mp4}")


def main():
    if len(sys.argv) < 3:
        print(
            "Usage: python make_videos_from_images.py <project_dir> <story_json_path> [--only E0,E1,...] [--skip-existing]",
            file=sys.stderr,
        )
        sys.exit(2)

    project_dir = Path(sys.argv[1]).resolve()
    story_path = Path(sys.argv[2]).resolve()

    only_ids = None
    skip_existing = False
    i = 3
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--only" and i + 1 < len(sys.argv):
            only_ids = [x.strip() for x in sys.argv[i + 1].split(",") if x.strip()]
            i += 2
            continue
        if a == "--skip-existing":
            skip_existing = True
            i += 1
            continue
        i += 1

    story = json.loads(story_path.read_text(encoding="utf-8"))
    q = (story.get("meta") or {}).get("questionnaire") or {}
    width, height = get_aspect_size(q.get("aspect_ratio", "竖版9:16"))

    # Defaults
    default_duration = 10
    fps = 30
    open_seconds_default = 2.0

    try:
        import imageio_ffmpeg  # type: ignore

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise RuntimeError("Missing dependency: imageio-ffmpeg (pip install imageio-ffmpeg).") from e

    temp_dir = Path(__file__).resolve().parent / "_render_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)

    for node in story.get("nodes") or []:
        if only_ids and node.get("id") not in only_ids:
            continue
        media = node.get("media") or {}
        video_rel = media.get("video")
        if not video_rel:
            continue
        out_path = resolve_media(project_dir, video_rel)
        if not out_path:
            continue
        if skip_existing and out_path.exists() and out_path.stat().st_size > 0:
            print(f"[{node.get('id')}] SKIP (exists) -> {out_path}")
            continue

        duration = float(media.get("durationSeconds") or default_duration)
        open_seconds = min(open_seconds_default, max(1.0, duration * 0.25))
        rest_seconds = max(1.0, duration - open_seconds)

        scene_img = pick_scene_image(project_dir, story, node)
        storyboard_img = pick_storyboard_image(project_dir, node)

        if not scene_img and not storyboard_img:
            continue
        if not scene_img:
            scene_img = storyboard_img
        if not storyboard_img:
            storyboard_img = scene_img

        # Render segments
        seg1 = temp_dir / f"{node['id']}_a.mp4"
        seg2 = temp_dir / f"{node['id']}_b.mp4"
        render_segment(ffmpeg, scene_img, seg1, width, height, open_seconds, fps, zoom=1.02)
        render_segment(ffmpeg, storyboard_img, seg2, width, height, rest_seconds, fps, zoom=1.03)

        # Concat then copy to destination (avoid Chinese path write edge cases)
        temp_out = temp_dir / f"{node['id']}.mp4"
        concat_segments(ffmpeg, [seg1, seg2], temp_out)
        ensure_parent(out_path)
        # Robust copy: stream + fsync to avoid occasional 0-byte files on some systems
        tmp_dst = out_path.with_suffix(out_path.suffix + ".tmp")
        with open(temp_out, "rb") as src, open(tmp_dst, "wb") as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        tmp_dst.replace(out_path)
        if out_path.stat().st_size <= 0:
            raise RuntimeError(f"Final video is empty after copy: {out_path}")

        print(f"[{node['id']}] OK -> {out_path}")


if __name__ == "__main__":
    main()
