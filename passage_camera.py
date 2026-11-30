"""Follow the reporter through the door without changing either room's saved position."""

from copy import copy

from effects import flashlight_beam
from room import SCALE
from scene_camera import SceneCamera
from ui import panel


def ease(value):
    value = max(0, min(1, value))
    return value * value * (3 - 2 * value)


class PassageCamera:
    ARRIVAL_DURATION = .46

    def __init__(self):
        self.camera = SceneCamera()
        self.arrival_time = None

    def arrive(self):
        self.arrival_time = 0.0

    def update(self, dt):
        if self.arrival_time is not None:
            self.arrival_time += dt
            if self.arrival_time >= self.ARRIVAL_DURATION:
                self.close()

    def close(self):
        self.arrival_time = None
        self.camera.close()

    def draw_world(self, game, reporter, zoom, darkness):
        beam = flashlight_beam if game.flashlight_on and not reporter.hidden else None
        self.camera.draw(lambda: game.room.draw(reporter, *game.guards, flashlight=beam,
                                               floor_overlay=game.floor_effect),
                         zoom, reporter.x * SCALE, 720 - (reporter.y + 36) * SCALE)
        if darkness > 0:
            panel(0, 0, 1280, 720, (9, 14, 18), 255 * darkness)

    def draw_departure(self, game, *, north, duration):
        door = game.room.north_door if north else game.room.south_passage
        progress = (game.complete_time - game.exit_start_time) / (duration - game.exit_start_time)
        # Wait for a visible gap on a newly opening door before stepping through it.
        walk_start = .40 if north and game.exit_start_time == 0 else 0
        walk = ease((progress - walk_start) / (1 - walk_start))
        reporter = copy(game.reporter)
        dx = (door.x - reporter.x) * walk
        dy = (door.y + (24 if north else -26) - reporter.y) * walk
        reporter.x += dx
        reporter.y += dy
        if walk > 0:
            reporter.animate_travel(dx, dy)
        reporter.direction = "up" if north else "down"
        self.draw_world(game, reporter, 1 + .29 * ease(progress), ease((progress - .72) / .28))

    def draw_arrival(self, game):
        progress = self.arrival_time / self.ARRIVAL_DURATION
        self.draw_world(game, game.reporter, 1 + .29 * (1 - ease(progress)), 1 - ease(progress * 2.6))
