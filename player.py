import json
import math
from pathlib import Path

import pico2d

from room import SCALE


class Reporter:
    SPEED = 220

    def __init__(self, spawn):
        assets = Path(__file__).parent / "assets/sprites"
        self.image = pico2d.load_image(str(assets / "reporter-motion.png"))
        self.atlas = json.loads((assets / "reporter-motion.json").read_text(encoding="utf-8"))
        self.x, self.y = map(float, spawn)
        self.direction = "up"
        self.walk_distance = 0.0
        self.moving = False
        self.frame = 0
        self.speed_multiplier = 1.0
        self.hidden = False

    def update(self, dt, horizontal, vertical, room):
        length = math.hypot(horizontal, vertical)
        if length == 0:
            self.stop()
            return
        if horizontal:
            self.direction = "right" if horizontal > 0 else "left"
        else:
            self.direction = "up" if vertical > 0 else "down"
        dx = horizontal / length * self.SPEED * self.speed_multiplier * dt
        dy = vertical / length * self.SPEED * self.speed_multiplier * dt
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

    def draw_shadow(self):
        renderer = pico2d.clear_canvas.__globals__["renderer"]
        x, y = round(self.x * SCALE), round(720 - self.y * SCALE + 1)
        pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
        pico2d.SDL_SetRenderDrawColor(renderer, 4, 10, 16, 75)
        for row in range(-3, 4):
            radius = round(14 * math.sqrt(max(0, 1 - (row / 4) ** 2)))
            pico2d.SDL_RenderDrawLine(renderer, x - radius, y + row, x + radius, y + row)
        pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)

    def draw(self):
        self.draw_shadow()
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
