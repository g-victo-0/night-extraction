from pathlib import Path
import json

import pico2d


WIDTH = 1672
HEIGHT = 941
SCALE = 1280 / WIDTH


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


class Archive:
    def __init__(self):
        assets = Path(__file__).parent / "assets"
        image_path = assets / "maps/archive-floor.png"
        self.image = pico2d.load_image(str(image_path))
        self.layout = json.loads((assets / "maps/archive-layout.json").read_text(encoding="utf-8"))
        self.spawn = self.layout["spawn"]
        self.map_shelf = self.layout["mapShelf"]
        self.map_clue_found = False
        self.map_collected = False
        self.searched_shelves = set()
        self.bounds = self.layout["floorBounds"]
        self.furniture = []
        images = {}
        for data in self.layout["furniture"]:
            filename = data["image"]
            if filename not in images:
                images[filename] = pico2d.load_image(str(assets / "props" / filename))
            self.furniture.append(Furniture(data, images[filename]))
        self.obstacles = self.layout["fixedObstacles"] + [item.bounds for item in self.furniture]

    def interaction(self, player):
        # Only the reachable front edge can be investigated, never the back or sides.
        if player.direction != "up" or self.blocks(player.x, player.y):
            return None
        for item in self.furniture:
            if abs(player.x - item.x) <= item.width / 2 and 10 <= item.y - player.y <= 64:
                return item
        return None

    def read_note(self, player):
        item = self.interaction(player)
        if item is None or item.name != "reading-table":
            return False
        self.map_clue_found = True
        return True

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

    def draw(self, reporter):
        self.draw_background()
        # Draw north objects first. A south object then covers the actor behind it.
        for item in sorted([*self.furniture, reporter], key=lambda item: item.y, reverse=True):
            item.draw()

    def draw_overview(self, offset_x, offset_y, width):
        scale = width / WIDTH
        self.image.draw(offset_x + width / 2, offset_y + HEIGHT * scale / 2, width, HEIGHT * scale)
        for item in sorted(self.furniture, key=lambda item: item.y, reverse=True):
            item.draw(scale, offset_x, offset_y)
