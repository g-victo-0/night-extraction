from pathlib import Path
import math

import pico2d


WIDTH = 1672
HEIGHT = 941
SCALE = 1280 / WIDTH


class Archive:
    def __init__(self):
        assets = Path(__file__).parent / "assets"
        image_path = assets / "maps/archive-floor.png"
        self.image = pico2d.load_image(str(image_path))
        self.map_image = pico2d.load_image(str(assets / "items/archive-map.png"))
        self.map_position = (630, HEIGHT - 690)
        self.map_collected = False
        self.bounds = (90, HEIGHT - 740, 1582, HEIGHT - 160)
        # The planning map records furniture from the top-left corner.
        furniture = [
            (365, 230, 145, 435),
            (1165, 230, 145, 435),
            (665, 230, 345, 125),
            (665, 540, 345, 125),
            (154, 172, 48, 20),
        ]
        self.obstacles = [
            (x, HEIGHT - y - height, x + width, HEIGHT - y)
            for x, y, width, height in furniture
        ]

    def can_take_map(self, player):
        if self.map_collected or math.dist((player.x, player.y), self.map_position) > 64:
            return False
        # Check the short path as well as distance, to avoid interaction through furniture.
        for step in range(1, 5):
            x = player.x + (self.map_position[0] - player.x) * step / 4
            y = player.y + (self.map_position[1] - player.y) * step / 4
            if self.blocks(x, y):
                return False
        return True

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

    def draw(self):
        self.image.draw(640, 360, 1280, 720)
        if not self.map_collected:
            x, y = self.map_position
            self.map_image.draw(x * SCALE, y * SCALE, 38, 28)
