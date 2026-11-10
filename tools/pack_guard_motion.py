"""Crop generated animation cells and pack a pivot-aligned game atlas.

This only prepares existing generated art: it does not synthesize limbs or extra poses.
"""
import argparse
import json
from pathlib import Path

from PIL import Image


DIRECTIONS = ("down", "left", "right", "up")


def cells(path):
    image = Image.open(path).convert("RGBA")
    columns, rows = (9, 1) if image.width / image.height > 1.7 else (3, 3)
    result = []
    for index in range(9):
        column, row = index % columns, index // columns
        region = image.crop((round(column * image.width / columns), round(row * image.height / rows),
                             round((column + 1) * image.width / columns), round((row + 1) * image.height / rows)))
        bounds = region.getchannel("A").point(lambda a: 255 if a >= 32 else 0).getbbox()
        if bounds is None:
            raise ValueError(f"Empty animation cell {index} in {path}")
        result.append(region.crop(bounds))
    return result


def pack(sources, output):
    sheet = Image.new("RGBA", (1440, 640))
    frames, metrics = {}, {}
    for row, direction in enumerate(DIRECTIONS):
        source_poses = cells(sources[direction])
        # The front/back drawings contain two sets of matching key phases.
        # Interleave them so opposite-foot contacts land half a cycle apart.
        order = [0, 1, 5, 2, 6, 3, 7, 4, 8] if direction in ("down", "up") else list(range(9))
        poses = [source_poses[index] for index in order]
        target_heights = [90, 90, 89, 90, 91, 90, 89, 90, 91]
        heights = []
        for column, pose in enumerate(poses):
            # Correct small generation-size drift; retain a deliberate one-pixel gait bob.
            scale = target_heights[column] / pose.height
            head = pose.getchannel("A").crop((0, 0, pose.width, round(pose.height * 0.24)))
            cap = head.point(lambda a: 255 if a >= 160 else 0).getbbox()
            center = (cap[0] + cap[2]) / 2
            resized = pose.resize((round(pose.width * scale), round(pose.height * scale)), Image.Resampling.LANCZOS)
            x, y = round(80 - center * scale), 144 - resized.height
            if x < 0 or x + resized.width > 160 or y < 0:
                raise ValueError(f"Pose does not fit: {direction} {column}")
            sheet.alpha_composite(resized, (column * 160 + x, row * 160 + y))
            action, number = ("idle", 0) if column == 0 else ("walk", column - 1)
            frames[f"sight_guard.{action}.{direction}.{number}"] = {
                "rect": [column * 160, row * 160, 160, 160], "pivot": [80, 144]}
            heights.append(resized.height)
        metrics[direction] = {"source": sources[direction].name, "sourceOrder": order, "heights": heights}
    output.mkdir(parents=True, exist_ok=True)
    sheet.save(output / "sight-guard-motion.png")
    atlas = {"image": "sight-guard-motion.png", "size": [1440, 640], "cellSize": [160, 160],
             "origin": "top-left", "animations": {"idle": {"frameCount": 1},
             "walk": {"frameCount": 8, "cycleDistance": 72}}, "frames": frames}
    (output / "sight-guard-motion.json").write_text(json.dumps(atlas, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for direction in DIRECTIONS:
        parser.add_argument("--" + direction, type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "assets/sprites")
    arguments = parser.parse_args()
    pack({direction: getattr(arguments, direction) for direction in DIRECTIONS}, arguments.output)
