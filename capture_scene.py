"""A short capture cut drawn in the actual room before the retry menu."""
import math

from direction import facing_for
from room import SCALE
from scene_camera import SceneCamera
from ui import LIGHT, MUTED, panel


class CaptureScene:
    def __init__(self, game):
        self.game = game
        self.camera = SceneCamera()
        self.time = 0
        self.guard = game.capturing_guard
        self.duration = 1.85 if self.guard else 1.20
        self.reporter = game.reporter
        if self.guard and not self.reporter.hidden:
            dx = self.guard.x - self.reporter.x
            dy = self.guard.y - self.reporter.y
            self.reporter.direction = facing_for(dx, dy, self.reporter.direction)
            self.guard.direction = facing_for(-dx, -dy, self.guard.direction)
            distance = math.hypot(dx, dy)
            if distance > 35:
                self.approach = (self.reporter.x + dx * 35 / distance,
                                 self.reporter.y + dy * 35 / distance)
            else:
                self.approach = None
        else:
            self.approach = None

    def update(self, dt):
        self.time += dt
        if self.approach and self.time < .62:
            self.guard.move_to(self.approach, 120, dt)
        elif self.guard:
            self.guard.moving = False
        return self.time >= self.duration

    def draw(self):
        actor = self.game.room.locker if self.reporter.hidden else self.reporter
        x, y = actor.x, actor.y
        if self.guard:
            x = (2 * x + self.guard.x) / 3
            y = (2 * y + self.guard.y) / 3
        ease = min(1, self.time / .62)
        ease = ease * ease * (3 - 2 * ease)
        zoom = 1 + .65 * ease
        self.camera.draw(lambda: self.game.room.draw(self.reporter, *self.game.guards),
                         zoom, x * SCALE, 720 - (y + 45) * SCALE)
        flash = 54 * max(0, 1 - self.time / .30)
        fade = 225 * max(0, min(1, (self.time - (self.duration - .52)) / .52))
        panel(0, 0, 1280, 720, (155, 25, 22), 20 + flash)
        panel(0, 0, 1280, 720, (8, 11, 16), fade)
        bars = round(65 * ease)
        panel(0, 0, 1280, bars, (8, 11, 16))
        panel(0, 720 - bars, 1280, bars, (8, 11, 16))
        if bars >= 37:
            self.game.ui.body.draw(640, 32, self.game.capture_reason, LIGHT, "center")
            self.game.ui.small.draw(1248, 29, "Space 건너뛰기", MUTED, "right")

    def close(self):
        self.camera.close()
