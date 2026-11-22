"""Short, skippable views of events that actually happened in the room."""
import math

from scene_camera import SceneCamera
from ui import LIGHT, MUTED, panel


class OperationScene:
    DURATION = 2.8

    def __init__(self, kind, position):
        self.kind, self.position = kind, position
        self.time = 0.0
        self.camera = SceneCamera()

    def update(self, dt):
        self.time = min(self.DURATION, self.time + dt)
        return self.time >= self.DURATION

    def draw(self, game):
        from room import SCALE
        title, caption = {
            "arrival": ("증거가 사라지기 전에", "기록을 대조해 원본을 찾고, 경비의 회수보다 먼저 움직인다."),
            "missing": ("원본이 사라졌다", "보관함 수색과 동쪽 출구 검문이 시작된다."),
            "blackout": ("정비 전원 차단", "어둠 속에서 경비의 손전등을 피해 이동한다."),
        }[self.kind]
        x, y = self.position
        pulse = math.sin(math.pi * self.time / self.DURATION)
        self.camera.draw(lambda: game.room.draw(
            game.reporter, *game.guards, floor_overlay=game.floor_effect),
            1.12 + .13 * pulse, x * SCALE, 720 - y * SCALE)
        panel(0, 0, 1280, 93, (6, 13, 18), 245)
        panel(0, 657, 1280, 63, (6, 13, 18), 245)
        game.ui.heading.draw(640, 688, title, LIGHT, "center")
        game.ui.body.draw(640, 55, caption, LIGHT, "center")
        game.ui.small.draw(1226, 20, "Space 건너뛰기", MUTED, "right")

    def close(self):
        self.camera.close()
