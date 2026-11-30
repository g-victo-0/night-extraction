"""A three-ring mechanical seal reader for the gallery."""
from ctypes import c_int
import math

import pico2d as p

from ui import LIGHT, MUTED, frame, heading_rule, panel


BRASS = (184, 147, 94)
IVORY = (235, 218, 181)
MARKS = ("문", "달", "별", "열쇠", "종", "눈")
MARK_LINES = {
    "문": (((-6, -7), (-6, 7), (6, 7), (6, -7), (-6, -7)), ((1, 0), (3, 0))),
    "달": (((4, 8), (-2, 7), (-6, 4), (-7, -2), (-4, -6), (1, -8),
            (6, -5), (2, -5), (-1, -1), (-1, 4), (4, 8)),),
    "별": (tuple(((8 if i % 2 == 0 else 3) * math.sin(i * math.pi / 5),
                   (8 if i % 2 == 0 else 3) * math.cos(i * math.pi / 5)) for i in range(11)),),
    "열쇠": (((0, 3), (-4, 6), (-8, 3), (-8, -1), (-4, -4), (0, -1), (0, 3)),
             ((0, 0), (8, 0), (8, -3)), ((5, 0), (5, -3))),
    "종": (((-7, -4), (-5, 0), (-4, 5), (0, 7), (4, 5), (5, 0), (7, -4), (-7, -4)),
           ((-2, -7), (2, -7))),
    "눈": (((-8, 0), (-4, 4), (0, 5), (4, 4), (8, 0), (4, -4), (0, -5), (-4, -4), (-8, 0)),
           ((0, 2), (2, 0), (0, -2), (-2, 0), (0, 2))),
}


def draw_mark(renderer, mark, x, y, color, scale=1):
    p.SDL_SetRenderDrawColor(renderer, *color, 255)
    for stroke in MARK_LINES[mark]:
        points = (p.SDL_Point * len(stroke))(*(
            p.SDL_Point(round(x + dx * scale), round(720 - y - dy * scale)) for dx, dy in stroke))
        p.SDL_RenderDrawLines(renderer, points, len(points))


def disk(renderer, x, y, radius, color):
    vertices = [p.SDL_Vertex(p.SDL_FPoint(x, 720 - y), p.SDL_Color(*color, 255), p.SDL_FPoint(0, 0))]
    for i in range(48):
        a = i * math.tau / 48
        point = p.SDL_FPoint(x + radius * math.cos(a), 720 - y + radius * math.sin(a))
        vertices.append(p.SDL_Vertex(point, p.SDL_Color(*color, 255), p.SDL_FPoint(0, 0)))
    mesh = (p.SDL_Vertex * len(vertices))(*vertices)
    indices = (c_int * 144)(*(j for i in range(48) for j in (0, i + 1, (i + 1) % 48 + 1)))
    p.SDL_RenderGeometry(renderer, None, mesh, len(vertices), indices, len(indices))


class SealDial:
    WIDTH = 598
    RADII = (129, 94, 59)
    CENTER = (166, 352)
    START = (1, 4, 5)
    TARGET = ("달", "열쇠", "종")
    OPEN_DURATION = .58

    def __init__(self):
        self.found = set()
        self.opening = None
        self.reset()

    def reset(self):
        self.offsets = list(self.START)
        self.display_offsets = list(self.START)
        self.selected = 0
        self.message = ""

    @property
    def ready(self):
        return self.found == {0, 1} and tuple(MARKS[-n % len(MARKS)] for n in self.offsets) == self.TARGET

    def prepare_rehearsal(self):
        self.found.update((0, 1))
        self.offsets[:] = [-MARKS.index(mark) % len(MARKS) for mark in self.TARGET]
        self.display_offsets[:] = self.offsets
        self.message = "인장 배치 완료 · E 확인"

    def turn(self, amount):
        self.offsets[self.selected] += amount
        if self.selected == 0:
            self.offsets[1] -= amount
        self.message = ""

    def update(self, dt):
        for i, target in enumerate(self.offsets):
            delta = target - self.display_offsets[i]
            self.display_offsets[i] += max(-dt * 10, min(dt * 10, delta))
        if self.opening is not None:
            self.opening = min(self.OPEN_DURATION, self.opening + dt)

    def submit(self):
        if self.found != {0, 1}:
            self.message = "서가의 교대 메모와 문 개폐 기록을 더 조사하자."
        elif not self.ready:
            self.message = "위쪽 눈금 세 개를 기록과 대조해 보자."
        return self.ready

    def key(self, key):
        if key in (p.SDLK_a, p.SDLK_LEFT, p.SDLK_d, p.SDLK_RIGHT):
            self.selected = (self.selected + (-1 if key in (p.SDLK_a, p.SDLK_LEFT) else 1)) % 3
        elif key in (p.SDLK_SPACE, p.SDLK_w, p.SDLK_UP):
            self.turn(1)
        elif key in (p.SDLK_s, p.SDLK_DOWN):
            self.turn(-1)
        elif key == p.SDLK_r:
            self.reset()

    def pointer(self, event, x):
        if event.type != p.SDL_MOUSEBUTTONDOWN or event.button not in (p.SDL_BUTTON_LEFT, p.SDL_BUTTON_RIGHT):
            return False
        px, py = event.x - x, 719 - event.y
        if event.button == p.SDL_BUTTON_LEFT and 133 <= py < 166:
            if 301 <= px < 402:
                self.reset()
            elif 414 <= px < 570:
                return self.submit()
        radius = math.dist((px, py), self.CENTER)
        if 24 <= radius <= self.RADII[0]:
            self.selected = sum(radius <= rim for rim in self.RADII[1:])
            self.turn(1 if event.button == p.SDL_BUTTON_LEFT else -1)
        return False

    def draw_rings(self, x):
        renderer = p.clear_canvas.__globals__["renderer"]
        cx, cy = x + self.CENTER[0], self.CENTER[1]
        disk(renderer, cx, cy - 3, 136, (12, 19, 20))
        disk(renderer, cx, cy, 133, (106, 78, 48))
        for i, outer in enumerate(self.RADII):
            active = i == self.selected
            disk(renderer, cx, cy, outer, BRASS if active else (96, 78, 56))
            disk(renderer, cx, cy, outer - 2, (65, 57, 46) if active else (46, 43, 38))
            for tick in range(36):
                a = tick * math.tau / 36
                length = outer - 6
                panel(cx + length * math.sin(a) - 1, cy + length * math.cos(a) - 1, 2, 2,
                      BRASS if tick == 0 else (120, 103, 76))
            for j, mark in enumerate(MARKS):
                turn = j + self.display_offsets[i]
                a = turn * math.tau / len(MARKS)
                bright = math.cos(a) > .999
                r = outer - 19
                draw_mark(renderer, mark, cx + r * math.sin(a), cy + r * math.cos(a),
                          IVORY if bright else (175, 157, 124))
        disk(renderer, cx, cy, 24, (119, 92, 60))
        disk(renderer, cx, cy, 21, (37, 39, 35))
        if self.opening is None:
            panel(cx - 6, cy - 2, 12, 4, BRASS)
        else:
            progress = min(1, self.opening / .32)
            draw_mark(renderer, "별", cx, cy, IVORY, progress)
            for side in (-1, 1):
                panel(cx + side * (5 + progress * 12) - 4, cy - 2, 8, 4, BRASS)
        panel(cx - 1, cy + 120, 2, 16, IVORY)
        panel(cx - 4, cy + 132, 8, 3, IVORY)

    def draw(self, ui, x):
        frame(x, 107, self.WIDTH, 500)
        ui.heading.draw(x + 26, 573, "반출 인장 판독기")
        ui.small.draw(x + 571, 573, "J 수첩  /  Q 닫기", MUTED, "right")
        heading_rule(x + 26, 548, 546)
        ui.small.draw(x + 27, 524, "위쪽 눈금에 바깥 원판부터 기호를 맞춘다.", LIGHT)
        self.draw_rings(x)

        renderer = p.clear_canvas.__globals__["renderer"]
        for i, label in enumerate(("바깥 원판", "가운데 원판", "안쪽 원판")):
            y = 451 - i * 59
            visible = (0 if i < 2 else 1) in self.found
            active = i == self.selected
            frame(x + 321, y - 21, 250, 48, (51, 53, 43) if active else (31, 43, 43))
            if active:
                panel(x + 321, y - 20, 2, 46, BRASS)
            ui.small.draw(x + 334, y + 13, label, LIGHT)
            clue = "교대 메모" if i < 2 else "문 개폐 기록"
            ui.small.draw(x + 334, y - 7, clue, MUTED)
            if visible:
                mark = self.TARGET[i]
                draw_mark(renderer, mark, x + 496, y + 2, IVORY)
                ui.small.draw(x + 552, y + 2, mark, IVORY, "right")
            else:
                ui.small.draw(x + 552, y + 2, "미확인", MUTED, "right")

        ui.small.draw(x + 321, 267, "바깥 원판을 돌리면 가운데가", IVORY)
        ui.small.draw(x + 321, 243, "반대 방향으로 한 칸 움직인다.", MUTED)
        heading_rule(x + 27, 207, 544)
        status = "안쪽 덮개가 열렸다." if self.opening is not None else self.message
        if status:
            ui.small.draw(x + 27, 187, status, IVORY)
        ui.small.draw(x + 27, 153, "A/D 선택  ·  W/S 회전", MUTED)
        ui.small.draw(x + 27, 130, "원판 왼쪽/오른쪽 클릭 회전", MUTED)
        frame(x + 301, 133, 101, 33, (38, 50, 49))
        ui.small.draw(x + 351, 150, "R 초기화", MUTED, "center")
        frame(x + 414, 133, 156, 33, (61, 72, 58))
        ui.small.draw(x + 492, 150, "E 인장 확인", LIGHT, "center")
