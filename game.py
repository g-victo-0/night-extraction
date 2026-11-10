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
        self.reading = None
        self.map_open = False
        self.toast = ""
        self.toast_time = 0.0

    def notify(self, text):
        self.toast = text
        self.toast_time = 2.5

    def read(self, title, *lines):
        self.reading = (title, lines)
        self.reporter.stop()

    def investigate(self):
        item = self.room.interaction(self.reporter)
        if item is None:
            return
        if self.room.read_note(self.reporter):
            self.read(
                "누군가 남긴 쪽지",
                "길을 찾는 이에게.",
                "남문을 등지고 왼편, 가장 가까운 책장.",
                "아랫칸의 낡은 책 두 권 사이에",
                "이 서고의 길을 접어 두었다.",
            )
        elif self.room.take_map(self.reporter):
            self.read(
                "접힌 서고 지도",
                "책 사이를 더듬자 접힌 종이가 손에 걸린다.",
                "펼쳐 보니 서가와 출입문의 위치가 그려져 있다.",
                "서고 지도를 가방에 챙겼다.",
                "Caps Lock으로 지도를 확인할 수 있다.",
            )
        else:
            if self.room.map_collected:
                result = "더 챙길 만한 것은 보이지 않는다."
            elif self.room.map_clue_found:
                result = "쪽지에 적힌 책장은 다른 곳인 듯하다."
            else:
                result = "이 많은 책을 무작정 뒤질 수는 없겠다."
            self.read("책장 조사", "오래된 장부와 먼지 쌓인 책이 빼곡하다.", result)

    def handle_key(self, key):
        if self.reading is not None:
            if key in (pico2d.SDLK_ESCAPE, pico2d.SDLK_e):
                self.reading = None
            return True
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
                self.notify("서고의 지도를 아직 찾지 못했다.")
        elif key == pico2d.SDLK_e and not self.map_open:
            self.investigate()
        return True

    def update(self, dt, horizontal, vertical):
        self.toast_time = max(0, self.toast_time - dt)
        if not self.map_open and self.reading is None:
            self.reporter.update(dt, horizontal, vertical, self.room)

    def draw_reading(self):
        panel(650, 145, 606, 425, (111, 94, 62))
        panel(654, 149, 598, 417, (238, 228, 201))
        title, lines = self.reading
        self.heading.draw(684, 526, title, (40, 53, 48))
        panel(684, 492, 536, 2, (174, 153, 113))
        for index, line in enumerate(lines):
            self.font.draw(684, 447 - index * 49, line, (49, 52, 45))
        self.font.draw(684, 193, "E / Esc  접어 두기", (103, 91, 70))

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
        item = self.room.interaction(self.reporter)
        if item is not None and not self.map_open and self.reading is None:
            label = "E  글 자세히 보기" if item.name == "reading-table" else "E  책장 조사하기"
            x = max(12, min(1060, self.reporter.x * SCALE + 38))
            y = max(70, min(600, self.reporter.y * SCALE + 60))
            panel(x, y, 200, 39, (17, 29, 32))
            self.font.draw(x + 11, y + 28, label, (242, 225, 184))
        if self.toast_time > 0 and not self.map_open and self.reading is None:
            panel(357, 24, 566, 43, (17, 29, 32))
            self.font.draw(378, 55, self.toast, (242, 225, 184))
        if self.map_open:
            self.draw_map()
        if self.reading is not None:
            self.draw_reading()
