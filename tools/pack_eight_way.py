"""Pack the existing cardinal art with the two diagonal master rows."""
import json
from pathlib import Path

from PIL import Image


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "sprites"
CARDINAL = ("down", "left", "right", "up")
DIAGONAL = ("down-right", "down-left", "up-right", "up-left")
CELL = 160
PIVOT = (80, 144)
GUARD_DOWN_POSES = (2, 0, 1, None, 4, 5, 4, None)


def pack(actor, stem, count, height, distance):
    atlas = json.loads((ASSETS / f"{stem}.json").read_text(encoding="utf-8"))
    old = Image.open(ASSETS / atlas["image"]).convert("RGBA")
    source = Image.open(ASSETS / "sources" / f"{stem}-diagonal.png").convert("RGBA")
    sheet = Image.new("RGBA", ((count + 1) * CELL, 8 * CELL))
    sheet.alpha_composite(old)
    frames = atlas["frames"]
    for offset, direction in enumerate(DIAGONAL):
        row = offset + len(CARDINAL)
        master_row, mirrored = divmod(offset, 2)
        for column in range(count + 1):
            # Sample the same gait phases as the corresponding cardinal cycle.
            source_column = 0 if not column else 1 + (column - 1) * 8 // count
            pose = source.crop((round(source_column * source.width / 9), round(master_row * source.height / 2),
                                round((source_column + 1) * source.width / 9),
                                round((master_row + 1) * source.height / 2)))
            alpha = pose.getchannel("A")
            bounds = alpha.point(lambda a: 255 if a >= 32 else 0).getbbox()
            if bounds is None:
                raise ValueError(f"Missing pose in {stem}, row {master_row}, column {source_column}")
            pose = pose.crop(bounds)
            if mirrored:
                pose = pose.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            hair = pose.getchannel("A").crop((0, 0, pose.width, round(pose.height * 0.24)))
            cap = hair.point(lambda a: 255 if a >= 160 else 0).getbbox()
            scale = (height + (1 if column in (3, 7) else 0)) / pose.height
            pose = pose.resize((round(pose.width * scale), round(pose.height * scale)), Image.Resampling.LANCZOS)
            head_center = (cap[0] + cap[2]) * 0.5 * scale
            x, y = round(PIVOT[0] - head_center), PIVOT[1] - pose.height
            if not (0 <= x <= CELL - pose.width and 0 <= y):
                raise ValueError(f"Pose exceeds a cell: {stem}, {direction}, {column}")
            sheet.alpha_composite(pose, (column * CELL + x, row * CELL + y))
            key = f"{actor}.idle.{direction}.0" if not column else f"{actor}.walk.{direction}.{column - 1}"
            frames[key] = {"rect": [column * CELL, row * CELL, CELL, CELL], "pivot": list(PIVOT)}
    atlas.update(image=f"{stem}-8way.png", size=list(sheet.size),
                 animations={"idle": {"frameCount": 1},
                             "walk": {"frameCount": count, "cycleDistance": distance}})
    if actor == "sight_guard":
        # The front-facing source repeats the same leading boot across several cells.
        # Use a passing pose between steps and give one two-step cycle more distance.
        prefix = "sight_guard.walk.down."
        source_poses = [frames[prefix + str(i)] for i in range(count)]
        passing_pose = frames["sight_guard.idle.down.0"]
        for i, source_index in enumerate(GUARD_DOWN_POSES):
            frames[prefix + str(i)] = passing_pose if source_index is None else source_poses[source_index]
        atlas["animations"]["walk"]["cycleDistanceByDirection"] = {"down": 112}
    sheet.save(ASSETS / atlas["image"])
    (ASSETS / f"{stem}-8way.json").write_text(json.dumps(atlas, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    pack("reporter", "reporter-motion", 4, 95, 86)
    pack("sight_guard", "sight-guard-motion", 8, 90, 72)
