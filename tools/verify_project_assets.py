import json
import subprocess
import sys
from pathlib import Path


def resolve(project_dir: Path, rel: str | None) -> Path | None:
    if not rel:
        return None
    return (project_dir / rel).resolve()


def ffprobe_ok(path: Path) -> bool:
    try:
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        return False


def main():
    if len(sys.argv) < 3:
        print("Usage: python verify_project_assets.py <project_dir> <story_json_path>", file=sys.stderr)
        sys.exit(2)

    project_dir = Path(sys.argv[1]).resolve()
    story_path = Path(sys.argv[2]).resolve()
    if not story_path.exists():
        print(f"ERROR: story.json not found: {story_path}", file=sys.stderr)
        sys.exit(2)

    story = json.loads(story_path.read_text(encoding="utf-8"))
    nodes = story.get("nodes") or []
    errors: list[str] = []

    # Check referenced videos
    for node in nodes:
        node_id = node.get("id", "UNK")
        media = node.get("media") or {}
        v_rel = media.get("video")
        if not v_rel:
            # allowed (missing video), but should be explicit in UX
            continue
        v = resolve(project_dir, v_rel)
        if not v or not v.exists():
            errors.append(f"[{node_id}] missing video: {v_rel}")
            continue
        if v.stat().st_size <= 0:
            errors.append(f"[{node_id}] video is empty (0 bytes): {v_rel}")
            continue
        if not ffprobe_ok(v):
            errors.append(f"[{node_id}] ffprobe failed (file may be corrupted): {v_rel}")

    # Check file:// cache bust hazard in game.html
    game_html = project_dir / "game.html"
    if game_html.exists():
        html = game_html.read_text(encoding="utf-8", errors="ignore")
        if "?v=" in html and "location.protocol === 'file:'" not in html:
            errors.append("game.html may append '?v=' under file://; this can break local playback.")

    if errors:
        print("ASSET VERIFY: FAILED")
        for e in errors:
            print(" - " + e)
        sys.exit(1)

    print("ASSET VERIFY: OK")


if __name__ == "__main__":
    main()

