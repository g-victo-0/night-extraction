from pathlib import Path
import json
import math

import pico2d


WIDTH = 1672
HEIGHT = 941
SCALE = 1280 / WIDTH
ASSETS = Path(__file__).parent / "assets"


class Furniture:
    def __init__(self, data, image):
        self.name = data["id"]
        self.image = image
        self.x, self.y = data["position"]
        self.width = data["width"]
        self.height = image.h * self.width / image.w
        width, depth = data["footprint"]
        self.bounds = (self.x - width / 2, self.y, self.x + width / 2, self.y + depth)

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
        if self.image and self.open_amount < 1:
            self.image.draw(offset_x + self.x * scale,
                            offset_y + (self.y + self.height / 2 + self.open_amount * self.height) * scale,
                            self.width * scale, self.height * scale)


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
        self.north_door = self.load_point("north-door", self.layout["exit"])
        self.stations = [self.load_point(data["id"], data) for data in self.layout.get("stations", [])]
        self.targets = [*self.furniture, self.locker, self.north_door, *self.stations]
        for data in [self.layout["locker"], *self.layout.get("stations", [])]:
            if "footprint" in data:
                x, y = data["position"]
                x += data.get("footprintOffset", 0)
                width, depth = data["footprint"]
                self.obstacles.append((x - width / 2, y, x + width / 2, y + depth))
        self.patrol = self.layout["patrol"]
        self.full_patrol = self.layout["fullPatrol"]

    @staticmethod
    def load_point(name, data):
        image = pico2d.load_image(str(ASSETS / "props" / data["image"])) if "image" in data else None
        return InteractionPoint(name, *data["position"], *data["size"], image)

    def draw_floor(self):
        self.draw_background()

    def scene_items(self):
        return [self.north_door, self.locker, *self.furniture, *self.stations]

    def interaction(self, player):
        # Only the reachable front edge can be investigated, never the back or sides.
        if player.direction != "up" or self.blocks(player.x, player.y):
            return None
        for item in self.targets:
            if abs(player.x - item.x) <= item.width / 2 and 10 <= item.y - player.y <= 64:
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
        left, bottom, right, top = x - 13, y - 9, x + 13, y + 9
        min_x, min_y, max_x, max_y = self.bounds
        if left < min_x or right > max_x or bottom < min_y or top > max_y:
            return True
        return any(
            left < wall_right and right > wall_left
            and bottom < wall_top and top > wall_bottom
            for wall_left, wall_bottom, wall_right, wall_top in self.obstacles
        )

    def draw_background(self):
        self.image.draw(640, HEIGHT * SCALE / 2, WIDTH * SCALE, HEIGHT * SCALE)

    def draw(self, reporter, guard=None):
        self.draw_floor()
        if guard is not None and guard.active:
            guard.draw_vision(self)
        # Draw north objects first. A south object then covers the actor behind it.
        actors = [] if reporter.hidden else [reporter]
        if guard is not None and guard.active:
            actors.append(guard)
        for item in sorted([*self.scene_items(), *actors], key=lambda item: item.y, reverse=True):
            item.draw()

    def draw_overview(self, offset_x, offset_y, width):
        scale = width / WIDTH
        self.image.draw(offset_x + width / 2, offset_y + HEIGHT * scale / 2, width, HEIGHT * scale)
        for item in sorted(self.scene_items(), key=lambda item: item.y, reverse=True):
            item.draw(scale, offset_x, offset_y)
