"""An illuminated tile-routing puzzle for the restoration breaker."""
import math

import pico2d as p

from ui import LIGHT, MUTED, panel


class PowerTrace:
    START, END = 0, 24
    CELLS = frozenset(range(25)) - {7, 12, 15, 20}
    CELL = 58
    REHEARSAL_PATH = (0, 5, 10, 11, 6, 1, 2, 3, 4, 9, 8, 13, 14, 19, 18, 17, 16, 21, 22, 23, 24)
    LEFT, TOP = 495, 501
    COMPLETION_HOLD = .68
    DIRECTIONS = {p.SDLK_w: (0, -1), p.SDLK_UP: (0, -1), p.SDLK_s: (0, 1), p.SDLK_DOWN: (0, 1),
                  p.SDLK_a: (-1, 0), p.SDLK_LEFT: (-1, 0), p.SDLK_d: (1, 0), p.SDLK_RIGHT: (1, 0)}

    def __init__(self):
        self.path = [self.START]
        self.cursor = None
        self.status = ""

    @property
    def solved(self):
        return self.path[-1] == self.END

    def select(self, cell):
        if cell not in self.CELLS or self.solved:
            return
        here = self.path[-1]
        if abs(here % 5 - cell % 5) + abs(here // 5 - cell // 5) != 1:
            return
        if len(self.path) > 1 and cell == self.path[-2]:
            self.path.pop()
            self.status = ""
        elif cell in self.path:
            self.status = "이미 켠 칸입니다."
        elif cell == self.END and len(self.path) != len(self.CELLS) - 1:
            self.status = "회색 패널을 모두 켜고 마지막에 코어로 들어가세요."
        else:
            self.path.append(cell)
            self.status = ""

    def key(self, key):
        self.cursor = None
        if self.solved:
            return
        if key == p.SDLK_r:
            self.path[:] = [self.START]
            self.status = ""
        elif key == p.SDLK_BACKSPACE and len(self.path) > 1:
            self.path.pop()
            self.status = ""
        elif key in self.DIRECTIONS:
            dx, dy = self.DIRECTIONS[key]
            x, y = self.path[-1] % 5 + dx, self.path[-1] // 5 + dy
            if 0 <= x < 5 and 0 <= y < 5:
                self.select(y * 5 + x)

    @classmethod
    def cell_at(cls, point):
        px, py = point
        col, row = math.floor((px - cls.LEFT) / cls.CELL), math.floor((cls.TOP - py) / cls.CELL)
        return row * 5 + col if 0 <= col < 5 and 0 <= row < 5 else None

    def drag_to(self, point):
        ax, ay = self.cursor
        dx, dy = point[0] - ax, point[1] - ay
        count = max(1, math.ceil(math.hypot(dx, dy) / 3))
        last = self.cell_at(self.cursor)
        for i in range(1, count + 1):
            cell = self.cell_at((ax + i * dx / count, ay + i * dy / count))
            if cell != last:
                if last == self.path[-1]:
                    self.select(cell)
                last = cell
        self.cursor = point

    def pointer(self, event):
        point = event.x, 719 - event.y
        if event.type == p.SDL_MOUSEMOTION:
            if self.cursor is not None:
                self.drag_to(point)
        elif event.button == p.SDL_BUTTON_LEFT:
            if event.type == p.SDL_MOUSEBUTTONDOWN:
                cell = self.cell_at(point)
                self.select(cell)
                self.cursor = point if cell == self.path[-1] else None
            else:
                if self.cursor is not None:
                    self.drag_to(point)
                self.cursor = None

    @staticmethod
    def polygon(renderer, points, color):
        vertices = [p.SDL_Vertex(p.SDL_FPoint(x, 720 - y), p.SDL_Color(*color, 255), p.SDL_FPoint())
                    for x, y in points]
        mesh = [v for i in range(1, len(vertices) - 1) for v in (vertices[0], vertices[i], vertices[i + 1])]
        p.SDL_RenderGeometry(renderer, None, (p.SDL_Vertex * len(mesh))(*mesh), len(mesh), None, 0)

    @classmethod
    def clipped_tile(cls, renderer, x, y, size, cut, color):
        points = [(x + cut, y), (x + size - cut, y), (x + size, y + cut),
                  (x + size, y + size - cut), (x + size - cut, y + size),
                  (x + cut, y + size), (x, y + size - cut), (x, y + cut)]
        cls.polygon(renderer, points, color)

    def draw(self, ui, *, surge=None):
        panel(0, 0, 1280, 720, (5, 15, 25), 230)
        cyan = (99, 217, 235)
        for i in range(14):
            pad = 15 - i
            panel(476 - pad, 195 - pad, 328 + 2 * pad, 324 + 2 * pad, cyan, 3)
        panel(476, 195, 328, 324, (64, 151, 169))
        panel(478, 197, 324, 320, (10, 25, 35))
        for x in (471, 796):
            for y in (190, 514):
                panel(x, y, 13, 2, cyan)
                panel(x if x == 471 else x + 11, y if y == 190 else y - 10, 2, 12, cyan)

        renderer = p.clear_canvas.__globals__["renderer"]
        visited = set(self.path)
        active = self.path[-1]
        for cell in range(25):
            x = self.LEFT + cell % 5 * self.CELL + 3
            y = self.TOP - (cell // 5 + 1) * self.CELL + 3
            if cell not in self.CELLS:
                rim, body = (41, 95, 115), (30, 66, 82)
            elif cell in visited:
                rim, body = (232, 190, 85), (130, 105, 52)
            else:
                rim, body = (91, 111, 117), (48, 65, 72)
            if cell == active:
                self.clipped_tile(renderer, x - 2, y - 2, 56, 9, cyan)
                if self.cursor is not None:
                    body = (154, 122, 55)
            self.clipped_tile(renderer, x, y, 52, 8, rim)
            self.clipped_tile(renderer, x + 2, y + 2, 48, 7, body)
            panel(x + 9, y + 44, 33, 1, rim, 135)
            if cell in (self.START, self.END):
                cx, cy = x + 26, y + 29
                gold = (255, 223, 115) if cell in visited or cell == self.START else (188, 153, 80)
                self.polygon(renderer, ((cx, cy + 12), (cx + 12, cy), (cx, cy - 12), (cx - 12, cy)), gold)
                self.polygon(renderer, ((cx, cy + 8), (cx + 8, cy), (cx, cy - 8), (cx - 8, cy)), body)
                if cell == self.START:
                    panel(cx - 2, cy, 4, 13, gold)
                else:
                    self.polygon(renderer, ((cx, cy + 5), (cx + 5, cy), (cx, cy - 5), (cx - 5, cy)), gold)
                ui.small.draw(cx, y + 10, "시작" if cell == self.START else "코어", LIGHT, "center")

        count = len(self.path) - 1 - (self.END in visited)
        ui.heading.draw(640, 605, "차단기 전력 연결", LIGHT, "center")
        ui.small.draw(640, 571, "시작에서 회색 패널을 전부 켜고 코어까지 이동하세요.", MUTED, "center")
        ui.body.draw(640, 543, f"{count:02d} / {len(self.CELLS) - 2:02d}", cyan, "center")
        panel(365, 172, 550, 1, (61, 99, 113))
        status = "전원 차단 중" if surge is not None else self.status
        ui.small.draw(640, 147, status or "클릭·드래그 / 방향키   R 초기화   Q 닫기",
                      (252, 208, 124) if status else MUTED, "center")
        if surge is not None:
            self.draw_surge(surge)
        elif self.solved:
            panel(389, 332, 502, 56, (10, 37, 51), 239)
            panel(389, 386, 502, 1, cyan)
            panel(389, 332, 502, 1, cyan)
            ui.heading.draw(640, 360, self.status or "회로 연결 완료", (162, 239, 241), "center")

    def draw_surge(self, progress):
        points = [(self.LEFT + (cell % 5 + .5) * self.CELL,
                   self.TOP - (cell // 5 + .5) * self.CELL) for cell in self.path]
        head = min(1, progress / .8) * (len(points) - 1)
        fade = min(1, (1 - progress) * 8)
        for i, ((x, y), (end_x, end_y)) in enumerate(zip(points, points[1:])):
            length = max(0, min(1, head - i))
            if not length:
                break
            end_x, end_y = x + (end_x - x) * length, y + (end_y - y) * length
            glow = max(.18, 1 - (head - i) / 6) * fade
            panel(min(x, end_x) - 4, min(y, end_y) - 4,
                  abs(end_x - x) + 8, abs(end_y - y) + 8, (92, 199, 218), 178 * glow)
            panel(min(x, end_x) - 1, min(y, end_y) - 1,
                  abs(end_x - x) + 2, abs(end_y - y) + 2, (225, 248, 240), 245 * glow)
