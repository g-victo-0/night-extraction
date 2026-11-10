from pathlib import Path

import pico2d


WIDTH = 1672
HEIGHT = 941
SCALE = 1280 / WIDTH


class Archive:
    def __init__(self):
        image_path = Path(__file__).parent / "assets/maps/archive.png"
        self.image = pico2d.load_image(str(image_path))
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
