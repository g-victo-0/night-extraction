from pathlib import Path
import json
import math

import pico2d

from map_geometry import FOOT_HALF_DEPTH, FOOT_HALF_WIDTH, feet_cross, feet_overlap, footprint, object_size


WIDTH = 1672
HEIGHT = 941
SCALE = 1280 / WIDTH
ASSETS = Path(__file__).parent / "assets"
NIGHT_TINT = (78, 93, 116)
FURNITURE_TINT = (155, 160, 171)
LIT_FURNITURE_TINT = (230, 221, 201)


def draw_tinted(image, tint, draw):
    pico2d.SDL_SetTextureColorMod(image.texture, *tint)
    try:
        draw()
    finally:
        pico2d.SDL_SetTextureColorMod(image.texture, 255, 255, 255)


class Furniture:
    def __init__(self, data, image):
        self.name = data["id"]
        self.image = image
        self.x, self.y = data["position"]
        self.width, self.height = object_size(data, image.w, image.h)
        self.bounds = footprint(data)

    def draw(self, scale=SCALE, offset_x=0, offset_y=0):
        self.image.draw(
            offset_x + self.x * scale,
            offset_y + (self.y + self.height / 2) * scale,
            self.width * scale, self.height * scale,
        )


class InteractionPoint:
    def __init__(self, name, x, y, width, height, image=None):
        self.name, self.x, self.y = name, x, y
        self.width, self.height, self.image = width, height, image
        self.open_amount = 0.0

    def draw(self, scale=SCALE, offset_x=0, offset_y=0):
        if self.image:
            self.image.draw(offset_x + self.x * scale,
                            offset_y + (self.y + self.height / 2) * scale,
                            self.width * scale, self.height * scale)


class SlidingGate(InteractionPoint):
    def draw(self, scale=SCALE, offset_x=0, offset_y=0):
        if not self.image:
            return
        if not self.open_amount:
            super().draw(scale, offset_x, offset_y)
            return
        image = self.image
        span = self.width * scale / image.w
        height = self.height * scale / image.h
        left = offset_x + (self.x - self.width / 2) * scale
        foot = offset_y + self.y * scale
        # The arch stays in place. Only the lower leaves move behind the jambs.
        leaf_height = round(image.h * .72)
        image.clip_draw(0, leaf_height, image.w, image.h - leaf_height,
                        left + image.w * span / 2, foot + (image.h + leaf_height) * height / 2,
                        image.w * span, (image.h - leaf_height) * height)
        middle = image.w // 2
        for start, end, side in ((0, middle, -1), (middle, image.w, 1)):
            shift = round((end - start) * self.open_amount)
            source = start + shift if side < 0 else start
            width = end - start - shift
            if width:
                x = left + (source + side * shift + width / 2) * span
                image.clip_draw(source, 0, width, leaf_height,
                                x, foot + leaf_height * height / 2,
                                width * span, leaf_height * height)


class Archive:
    def __init__(self, layout_name="archive", layout=None):
        self.layout = layout if layout is not None else json.loads(
            (ASSETS / "maps" / f"{layout_name}-layout.json").read_text(encoding="utf-8"))
        self.image = pico2d.load_image(str(ASSETS / "maps" / self.layout["background"]))
        self.name = self.layout["name"]
        self.spawn = self.layout["spawn"]
        self.map_shelf = self.layout.get("mapShelf")
        self.map_clue_found = False
        self.map_collected = False
        self.searched_shelves = set()
        self.bounds = self.layout["floorBounds"]
        self.furniture = []
        images = {}
        for data in self.layout["furniture"]:
            filename = data["image"]
            if filename not in images:
                images[filename] = pico2d.load_image(str(ASSETS / "props" / filename))
            self.furniture.append(Furniture(data, images[filename]))
        self.obstacles = self.layout["fixedObstacles"] + [item.bounds for item in self.furniture]
        self.locker = self.load_point("wall-locker", self.layout["locker"])
        self.north_door = self.make_north_door()
        self.stations = [self.load_point(data["id"], data) for data in self.layout.get("stations", [])]
        self.south_passage = next((point for point in self.stations if point.name == "south-passage"), None)
        interactable = [item for item, data in zip(self.furniture, self.layout["furniture"])
                        if data.get("interaction", True)]
        self.targets = [*interactable, self.locker, self.north_door,
                        *(point for point in self.stations if point is not self.south_passage)]
        self.obstacles.extend(footprint(data) for data in (
            self.layout["locker"], *self.layout.get("stations", [])) if "footprint" in data)
        self.targets.sort(key=lambda item: item.y)
        self.patrol = self.layout["patrol"]
        self.full_patrol = self.layout.get("fullPatrol", self.patrol)

    def make_north_door(self):
        return self.load_point("north-door", self.layout["exit"], SlidingGate)

    @staticmethod
    def load_point(name, data, point_type=InteractionPoint):
        image = pico2d.load_image(str(ASSETS / "props" / data["image"])) if "image" in data else None
        point = point_type(name, *data["position"], *data["size"], image)
        point.facing = data.get("facing", "up")
        return point

    def draw_floor_details(self):
        pass

    def scene_items(self):
        return [self.north_door, self.locker, *self.furniture, *self.stations]

    @property
    def north_gate_open(self):
        door = self.north_door
        return isinstance(door, SlidingGate) and door.open_amount >= 1

    def interaction(self, player):
        if self.blocks(player.x, player.y):
            return None
        for item in self.targets:
            if getattr(item, "enabled", True) is False:
                continue
            if item is self.north_door and self.north_gate_open:
                continue
            facing = getattr(item, "facing", "up")
            if player.direction != facing:
                continue
            if facing == "right":
                if (abs(player.y - item.y) <= item.height / 2
                        and 10 <= item.x - player.x <= 64
                        and self.line_clear((player.x, player.y), (min(item.x - 1, self.bounds[2]), player.y))):
                    return item
            else:
                sign = 1 if facing == "up" else -1
                if abs(player.x - item.x) <= item.width / 2 and 10 <= sign * (item.y - player.y) <= 64:
                    front = (player.x, max(self.bounds[1], min(item.y - sign, self.bounds[3])))
                    if self.line_clear((player.x, player.y), front):
                        return item
        return None

    def read_note(self, player):
        item = self.interaction(player)
        if item is None or item.name != "reading-table":
            return False
        self.map_clue_found = True
        return True

    def point_blocked(self, x, y):
        left, bottom, right, top = self.bounds
        if not (left <= x <= right and bottom <= y <= top):
            return True
        return any(left <= x <= right and bottom <= y <= top
                   for left, bottom, right, top in self.obstacles)

    def line_clear(self, start, end):
        steps = max(1, math.ceil(math.dist(start, end) / 10))
        return all(not self.point_blocked(start[0] + (end[0] - start[0]) * n / steps,
                                          start[1] + (end[1] - start[1]) * n / steps)
                   for n in range(1, steps + 1))

    def ray_end(self, start, angle, distance):
        for length in range(8, round(distance) + 1, 8):
            point = start[0] + math.cos(angle) * length, start[1] + math.sin(angle) * length
            if self.point_blocked(*point):
                return point
        return start[0] + math.cos(angle) * distance, start[1] + math.sin(angle) * distance

    def can_take_map(self, player):
        item = self.interaction(player)
        return (self.map_clue_found and not self.map_collected
                and item is not None and item.name == self.map_shelf)

    def take_map(self, player):
        if not self.can_take_map(player):
            return False
        self.map_collected = True
        return True

    def blocks(self, x, y):
        # Collide with the feet so the sprite can stand in front of furniture.
        min_x, min_y, max_x, max_y = self.bounds
        if not (min_x + FOOT_HALF_WIDTH <= x <= max_x - FOOT_HALF_WIDTH
                and min_y + FOOT_HALF_DEPTH <= y <= max_y - FOOT_HALF_DEPTH):
            return True
        return any(feet_overlap(x, y, rect) for rect in self.obstacles)

    def movement_clear(self, start, end):
        if self.blocks(*start) or self.blocks(*end):
            return False
        x, y = start
        dx, dy = end[0] - x, end[1] - y
        return not any(feet_cross(x, y, dx, dy, rect) for rect in self.obstacles)

    def crossed_north_gate(self, start, end):
        if not self.north_gate_open:
            return False
        gate = self.north_door
        # Leave space before the collision boundary for a full movement step.
        threshold = min(gate.y - 20, self.bounds[3] - FOOT_HALF_DEPTH - 17)
        if not start[1] <= threshold < end[1]:
            return False
        fraction = (threshold - start[1]) / (end[1] - start[1])
        crossing_x = start[0] + (end[0] - start[0]) * fraction
        return abs(crossing_x - gate.x) <= gate.width / 2 - FOOT_HALF_WIDTH

    def crossed_south_passage(self, start, end):
        passage = self.south_passage
        if passage is None or not end[1] < passage.y <= start[1]:
            return False
        fraction = (start[1] - passage.y) / (start[1] - end[1])
        crossing_x = start[0] + (end[0] - start[0]) * fraction
        return abs(crossing_x - passage.x) <= passage.width / 2

    def draw_background(self):
        draw_tinted(self.image, NIGHT_TINT,
                    lambda: self.image.draw(640, HEIGHT * SCALE / 2, WIDTH * SCALE, HEIGHT * SCALE))

    def draw(self, reporter, *guards, flashlight=None, floor_overlay=None):
        self.draw_background()
        if flashlight is not None:
            flashlight(reporter, self)
        self.draw_floor_details()
        if floor_overlay is not None:
            floor_overlay()
        for guard in guards:
            if guard.active:
                guard.draw_vision(self)
        # Draw north objects first. A south object then covers the actor behind it.
        actors = [] if reporter.hidden else [reporter]
        actors.extend(guard for guard in guards if guard.active)
        actors.extend(getattr(self, "extra_actors", ()))
        objects = self.scene_items()
        lit = self.interaction(reporter) if flashlight is not None else None
        for item in sorted([*objects, *actors], key=lambda item: item.y, reverse=True):
            if item not in objects or item.image is None:
                item.draw()
                continue
            focused = lit and abs(item.x - lit.x) < 64 and abs(item.y - lit.y) < 80
            draw_tinted(item.image, LIT_FURNITURE_TINT if focused else FURNITURE_TINT, item.draw)
        atmosphere = getattr(self, "draw_atmosphere", None)
        if atmosphere is not None:
            atmosphere(reporter, guards)

    def draw_overview(self, offset_x, offset_y, width):
        scale = width / WIDTH
        self.image.draw(offset_x + width / 2, offset_y + HEIGHT * scale / 2, width, HEIGHT * scale)
        for item in sorted(self.scene_items(), key=lambda item: item.y, reverse=True):
            item.draw(scale, offset_x, offset_y)
