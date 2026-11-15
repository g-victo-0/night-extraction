import json
import math
from pathlib import Path

import pico2d

from room import SCALE
from direction import facing_for


class Reporter:
    SPEED = 220
    QUIET_SPEED = 0.56

    def __init__(self, spawn):
        assets = Path(__file__).parent / "assets/sprites"
        self.image = pico2d.load_image(str(assets / "reporter-motion-8way.png"))
        self.atlas = json.loads((assets / "reporter-motion-8way.json").read_text(encoding="utf-8"))
        self.x, self.y = map(float, spawn)
        self.direction = "up"
        self.walk_distance = 0.0
        self.moving = False
        self.frame = 0
        self.speed_multiplier = 1.0
        self.quiet = False
        self.hidden = False

    def update(self, dt, horizontal, vertical, room):
        length = math.hypot(horizontal, vertical)
        if length == 0:
            self.stop()
            return
        speed = self.SPEED * self.speed_multiplier * (self.QUIET_SPEED if self.quiet else 1)
        dx, dy = horizontal / length * speed * dt, vertical / length * speed * dt
        start = self.x, self.y
        destination = self.x + dx, self.y + dy
        if room.movement_clear(start, destination):
            self.x, self.y = destination
        else:
            # Slide on a free axis when the diagonal crosses an obstacle.
            next_x = self.x + dx, self.y
            if dx and room.movement_clear((self.x, self.y), next_x):
                self.x, self.y = next_x
            next_y = self.x, self.y + dy
            if dy and room.movement_clear((self.x, self.y), next_y):
                self.x, self.y = next_y

        moved_x, moved_y = self.x - start[0], self.y - start[1]
        if moved_x or moved_y:
            self.animate_travel(moved_x, moved_y)
        else:
            self.direction = facing_for(horizontal, vertical)
            self.stop()

    def animate_travel(self, dx, dy):
        self.direction = facing_for(dx, dy)
        self.moving = True
        self.walk_distance += math.hypot(dx, dy)
        walk = self.atlas["animations"]["walk"]
        stride = walk["cycleDistance"] / walk["frameCount"]
        self.frame = int(self.walk_distance / stride) % walk["frameCount"]

    def sprite_key(self):
        action = "walk" if self.moving else "idle"
        return f"reporter.{action}.{self.direction}.{self.frame if self.moving else 0}"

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
        data = self.atlas["frames"][self.sprite_key()]
        left, top, width, height = data["rect"]
        pivot_x, pivot_y = data["pivot"]
        self.image.clip_draw(
            left, self.image.h - top - height, width, height,
            (self.x + width / 2 - pivot_x) * SCALE,
            (self.y + pivot_y - height / 2) * SCALE,
            width * SCALE, height * SCALE,
        )
