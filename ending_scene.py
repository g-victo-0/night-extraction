"""The east gate escape and the reporter's first edition."""

from math import ceil

from effects import alarm_lighting
from escape_gate import draw_east_gate
from room import SCALE, WIDTH
from scene_camera import SceneCamera
from ui import INK, LIGHT, MUTED, PAPER, Text, panel


NIGHT = (10, 15, 18)
RUST = (126, 53, 37)


def ramp(time, start, end):
    progress = max(0.0, min(1.0, (time - start) / (end - start)))
    return progress * progress * (3 - 2 * progress)


class EndingScene:
    DURATION = 6.8
    GATE_READY = 1.27
    WORLD_CUT = 3.24
    CAMERA_LOOKAHEAD = 206

    def __init__(self, game, gate):
        self.game = game
        self.gate = gate
        self.camera = SceneCamera(right_extension=self.CAMERA_LOOKAHEAD)
        self.reporter = game.reporter
        self.start = self.reporter.x, self.reporter.y
        self.time = 0.0
        self.headline = Text(52)
        self.reporter.direction = "right"
        self.pursuers = [guard for guard in sorted(game.guards, key=lambda guard: guard.y)
                         if guard.active]
        for guard in game.guards:
            guard.moving = False

    def update(self, dt):
        self.time += dt
        align = ramp(self.time, 0.0, .46)
        approach_x = max(self.start[0], self.gate.x - 27)
        travel = max(0.0, min(1.0, (self.time - self.GATE_READY) / 1.72))
        x = self.start[0] + (approach_x - self.start[0]) * align + (WIDTH + 137 - approach_x) * travel
        y = self.start[1] + (self.gate.y - 14 - self.start[1]) * align
        dx, dy = x - self.reporter.x, y - self.reporter.y
        self.reporter.x, self.reporter.y = x, y
        if dx or dy:
            self.reporter.animate_travel(dx, dy)
        else:
            self.reporter.stop()
            self.reporter.direction = "right"
        if self.time < self.WORLD_CUT:
            for index, guard in enumerate(self.pursuers):
                delay = .84 + .12 * index
                step = min(dt, self.time - delay)
                if step > 0:
                    guard.move_to((self.gate.x - 132 - 20 * index,
                                   self.gate.y - 54 + 61 * index), 156, step)
        return self.time >= self.DURATION

    def draw(self):
        if self.time < self.WORLD_CUT:
            self.draw_escape()
        else:
            self.draw_edition()
        self.game.ui.small.draw(1244, 29, "Space  건너뛰기", MUTED, "right")

    def draw_escape(self):
        game = self.game
        settle = ramp(self.time, 0, .66)
        look_ahead = ramp(self.time, .1, .91)
        camera_x = self.gate.x * SCALE - 220 + self.CAMERA_LOOKAHEAD * look_ahead
        self.camera.draw(lambda: game.room.draw(self.reporter, *game.guards,
                                                floor_overlay=self.draw_exit_floor),
                         1.17 + .43 * settle, camera_x,
                         720 - (self.gate.y + 25) * SCALE)
        panel(0, 0, 1280, 58, NIGHT)
        panel(0, 662, 1280, 58, NIGHT)
        game.ui.small.draw(36, 29, "감시회랑  /  동쪽 비상문", LIGHT)
        panel(0, 0, 1280, 720, NIGHT, 255 * ramp(self.time, 2.56, self.WORLD_CUT))

    def draw_exit_floor(self):
        room = self.game.room
        stone = room.image
        tile = 40
        # Continue the corridor on the cutscene canvas so the camera can show both
        # sides of the hinge without revealing the edge of the normal play area.
        panel(1280, 0, self.CAMERA_LOOKAHEAD, 720, NIGHT)
        bottom, top = 410, 538
        for index in range(8):
            x = 1240 + 5 * index
            opacity = round(255 * ((index + 1) / 8) ** 2)
            panel(x, 0, 5, bottom * SCALE, NIGHT, opacity)
            panel(x, top * SCALE, 5, 720 - top * SCALE, NIGHT, opacity)
        for index in range(ceil(self.CAMERA_LOOKAHEAD / (tile * SCALE))):
            left = WIDTH + index * tile
            stone.clip_draw(stone.w - tile, bottom, tile, top - bottom, (left + tile / 2) * SCALE,
                            (bottom + top) * SCALE / 2, tile * SCALE + 1, (top - bottom) * SCALE)
            panel(left * SCALE, bottom * SCALE, tile * SCALE + 1, (top - bottom) * SCALE,
                  NIGHT, min(250, 25 + 34 * index))
        draw_east_gate(room, self.gate, ramp(self.time, .49, self.GATE_READY))
        if self.game.campaign.alarm:
            alarm_lighting(self.game.room, self.game.alarm_time + self.time)

    def draw_edition(self):
        ui = self.game.ui
        count = self.game.bonus_records()
        verified = count == 3
        panel(0, 0, 1280, 720, NIGHT)
        panel(258, 141, 780, 436, (4, 9, 12))
        panel(250, 151, 780, 436, PAPER)
        panel(286, 509, 708, 3, INK)
        panel(286, 501, 708, 1, INK)
        ui.small.draw(286, 545, "새벽판", RUST)
        ui.heading.draw(640, 546, "새벽일보", INK, "center")
        ui.small.draw(994, 545, "사회면", INK, "right")
        title = "기부금의 행방 드러나" if verified else "저택 비밀 장부 확보"
        lead = ("장부와 반출 기록을 대조해 기부금의 흐름을 확인했다." if verified else
                "취재진이 저택에서 입수한 장부를 분석하고 있다.")
        self.headline.draw(286, 432, title, INK)
        ui.body.draw(286, 364, lead, INK)
        panel(286, 317, 708, 1, (160, 135, 101))
        ui.small.draw(286, 273, "현장에서 입수한 자료", RUST)
        ui.body.draw(286, 233, f"기밀문서  /  보조 기록 {count}건", INK)
        fade = 1 - ramp(self.time, self.WORLD_CUT, self.WORLD_CUT + .48)
        panel(0, 0, 1280, 720, NIGHT, 255 * fade)

    def close(self):
        self.camera.close()
        self.reporter.stop()
