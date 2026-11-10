import json
import math
from pathlib import Path

import pico2d

from room import HEIGHT, SCALE


class Reporter:
    SPEED = 220

    def __init__(self):
        assets = Path(__file__).parent / "assets/sprites"
        self.image = pico2d.load_image(str(assets / "reporter-motion.png"))
        self.atlas = json.loads((assets / "reporter-motion.json").read_text(encoding="utf-8"))
        self.x, self.y = 835.0, HEIGHT - 700.0
        self.direction = "up"
        self.walk_distance = 0.0
        self.moving = False
        self.frame = 0

    def update(self, dt, horizontal, vertical, room):
        length = math.hypot(horizontal, vertical)
        if length == 0:
            self.stop()
            return
        if horizontal:
            self.direction = "right" if horizontal > 0 else "left"
        else:
            self.direction = "up" if vertical > 0 else "down"
        dx = horizontal / length * self.SPEED * dt
        dy = vertical / length * self.SPEED * dt
        steps = max(1, math.ceil(max(abs(dx), abs(dy)) / 6))
        start = self.x, self.y
        for _ in range(steps):
            next_x = self.x + dx / steps
            if not room.blocks(next_x, self.y):
                self.x = next_x
            next_y = self.y + dy / steps
            if not room.blocks(self.x, next_y):
                self.y = next_y
        if (self.x, self.y) != start:
            self.moving = True
            self.walk_distance += math.dist(start, (self.x, self.y))
            self.frame = int(self.walk_distance / 24) % 4
        else:
            self.stop()

    def stop(self):
        self.moving = False
        self.walk_distance = 0.0
        self.frame = 0

    def draw(self):
        action = "walk" if self.moving else "idle"
        frame = self.frame if self.moving else 0
        name = f"reporter.{action}.{self.direction}.{frame}"
        data = self.atlas["frames"][name]
        left, top, width, height = data["rect"]
        pivot_x, pivot_y = data["pivot"]
        self.image.clip_draw(
            left, self.image.h - top - height, width, height,
            (self.x + width / 2 - pivot_x) * SCALE,
            (self.y + pivot_y - height / 2) * SCALE,
            width * SCALE, height * SCALE,
        )
