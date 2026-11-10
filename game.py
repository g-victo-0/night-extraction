import os
from pathlib import Path

import pico2d

from player import Reporter
from room import Archive, SCALE


def panel(x, y, width, height, color):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    pico2d.SDL_SetRenderDrawColor(renderer, *color, 255)
    rectangle = pico2d.SDL_Rect(round(x), round(720 - y - height), round(width), round(height))
    pico2d.SDL_RenderFillRect(renderer, rectangle)


class Game:
    def __init__(self):
        self.room = Archive()
        self.reporter = Reporter(self.room.spawn)
        font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf"
        self.font = pico2d.load_font(str(font), 20)
        self.heading = pico2d.load_font(str(font.with_name("malgunbd.ttf")), 25)
        self.map_open = False
        self.toast = ""
        self.toast_time = 0.0

    def notify(self, text):
        self.toast = text
        self.toast_time = 2.5

    def handle_key(self, key):
        if key == pico2d.SDLK_ESCAPE:
            if self.map_open:
                self.map_open = False
                return True
            return False
        if key == pico2d.SDLK_CAPSLOCK:
            if self.room.map_collected:
                self.map_open = not self.map_open
                self.reporter.stop()
            else:
                self.notify("먼저 바닥의 서고 지도를 챙겨 주세요.")
        elif key == pico2d.SDLK_e and not self.map_open:
            if self.room.take_map(self.reporter):
                self.notify("서고 지도 획득 · Caps Lock으로 확인")
        return True

    def update(self, dt, horizontal, vertical):
        self.toast_time = max(0, self.toast_time - dt)
        if not self.map_open:
            self.reporter.update(dt, horizontal, vertical, self.room)

    def draw_map(self):
        panel(208, 75, 864, 570, (15, 26, 29))
        self.heading.draw(244, 610, "서고 지도", (242, 225, 184))
        self.font.draw(800, 610, "Caps Lock / Esc 닫기", (170, 190, 182))
        factor = 760 / 1672
        x_offset, y_offset = 260, 136
        self.room.draw_overview(x_offset, y_offset, 760)
        panel(x_offset + self.reporter.x * factor - 5, y_offset + self.reporter.y * factor - 5,
              10, 10, (243, 211, 132))
        self.font.draw(608, 554, "북문", (242, 225, 184))
        self.font.draw(608, 168, "남문", (242, 225, 184))
        self.font.draw(244, 110, "금색 표시 · 현재 위치      책장과 벽 · 이동 불가", (242, 225, 184))

    def draw(self):
        self.room.draw(self.reporter)
        panel(12, 663, 190, 44, (17, 29, 32))
        self.heading.draw(25, 692, "서고", (242, 225, 184))
        if self.room.map_collected:
            self.font.draw(92, 690, "지도 보유", (153, 200, 181))
        if not self.room.map_collected and self.room.can_take_map(self.reporter):
            x, y = self.room.map_position
            panel(x * SCALE + 37, y * SCALE + 16, 163, 39, (17, 29, 32))
            self.font.draw(x * SCALE + 48, y * SCALE + 44, "E  지도 챙기기", (242, 225, 184))
        if self.toast_time > 0 and not self.map_open:
            panel(357, 24, 566, 43, (17, 29, 32))
            self.font.draw(378, 55, self.toast, (242, 225, 184))
        if self.map_open:
            self.draw_map()
