"""Line up the ledger's rotating inspection plate with its three registration marks."""
import math

import pico2d as p

from ui import LIGHT, MUTED, frame, heading_rule, panel


class SealStencil:
    SIZE = 592
    CELL = 47
    MARKS = ("원", "사각", "삼각")
    BOARD = (
        ("원", "", "사각", "", "삼각"),
        ("", "삼각", "", "원", ""),
        ("사각", "", "원", "사각", ""),
        ("", "사각", "", "", "삼각"),
        ("삼각", "", "", "원", "사각"),
    )
    HOLES = ((0, 0), (1, 0), (0, 2))

    def __init__(self):
        self.found = set()
        self.position = (2, 2)
        self.turns = 0

    def holes(self, turns=None):
        turns = self.turns if turns is None else turns
        offsets = self.HOLES
        for _ in range(turns):
            offsets = tuple((-y, x) for x, y in offsets)
        return offsets

    def covered(self, position=None, turns=None):
        col, row = self.position if position is None else position
        return [(col + x, row + y) for x, y in self.holes(turns)]

    def set_plate(self, position, turn=None):
        if all(0 <= col < 5 and 0 <= row < 5 for col, row in self.covered(position, turn)):
            self.position = position
            if turn is not None:
                self.turns = turn

    def rotate(self):
        turn = (self.turns + 1) % 4
        offsets = self.holes(turn)
        col, row = self.position
        position = (min(max(col, -min(x for x, y in offsets)), 4 - max(x for x, y in offsets)),
                    min(max(row, -min(y for x, y in offsets)), 4 - max(y for x, y in offsets)))
        self.set_plate(position, turn)

    @property
    def aligned(self):
        return len(self.found) == 3 and tuple(self.BOARD[row][col] for col, row in self.covered()) == self.MARKS

    def key(self, key):
        x, y = self.position
        if key in (p.SDLK_w, p.SDLK_UP):
            self.set_plate((x, y - 1))
        elif key in (p.SDLK_s, p.SDLK_DOWN):
            self.set_plate((x, y + 1))
        elif key in (p.SDLK_a, p.SDLK_LEFT):
            self.set_plate((x - 1, y))
        elif key in (p.SDLK_d, p.SDLK_RIGHT):
            self.set_plate((x + 1, y))
        elif key == p.SDLK_r:
            self.rotate()

    def pointer(self, event, x):
        if event.type != p.SDL_MOUSEBUTTONDOWN:
            return False
        px, py = event.x, 719 - event.y
        if event.button == p.SDL_BUTTON_RIGHT and x + 35 <= px < x + 270 and 228 <= py <= 463:
            self.rotate()
        if event.button == p.SDL_BUTTON_LEFT:
            if x + 318 <= px < x + 480 and 248 <= py < 285:
                return True
            if x + 35 <= px < x + 270 and 228 <= py <= 463:
                self.set_plate(((px - x - 35) // self.CELL, (463 - py) // self.CELL))
        return False

    @staticmethod
    def draw_mark(mark, x, y, color):
        if not mark:
            return
        if mark == "원":
            shape = [(x + 10 * math.cos(i * math.tau / 16), y + 10 * math.sin(i * math.tau / 16))
                     for i in range(17)]
        elif mark == "사각":
            shape = [(x - 9, y - 9), (x + 9, y - 9), (x + 9, y + 9), (x - 9, y + 9), (x - 9, y - 9)]
        else:
            shape = [(x - 11, y - 8), (x + 11, y - 8), (x, y + 11), (x - 11, y - 8)]
        renderer = p.clear_canvas.__globals__["renderer"]
        p.SDL_SetRenderDrawColor(renderer, *color, 255)
        for dx, dy in ((0, 0), (1, 1)):
            points = (p.SDL_Point * len(shape))(
                *(p.SDL_Point(round(px) + dx, 720 - round(py) - dy) for px, py in shape))
            p.SDL_RenderDrawLines(renderer, points, len(points))

    def draw(self, ui, x, status):
        frame(x, 151, self.SIZE, 415)
        ui.heading.draw(x + 34, 530, "반출 도장 검증")
        ui.small.draw(x + 555, 529, "J 수첩  /  Q 닫기", MUTED, "right")
        heading_rule(x + 35, 503, 522)
        dark_ink = (59, 53, 47)
        teal = (145, 216, 190)
        dull = (99, 102, 91)
        fill = (204, 190, 150)
        covered = self.covered()
        holes = {point: i for i, point in enumerate(covered)}

        def cell(col, row):
            return x + 35 + col * self.CELL, 463 - (row + 1) * self.CELL

        for row, marks in enumerate(self.BOARD):
            for col, mark in enumerate(marks):
                cx, cy = cell(col, row)
                panel(cx + 1, cy + 1, 45, 45, fill)
                self.draw_mark(mark, cx + 23, cy + 23, dark_ink)
        minx, maxx = min(c for c, r in covered), max(c for c, r in covered)
        miny, maxy = min(r for c, r in covered), max(r for c, r in covered)
        for row in range(miny, maxy + 1):
            for col in range(minx, maxx + 1):
                cx, cy = cell(col, row)
                index = holes.get((col, row))
                if index is None:
                    panel(cx, cy, 47, 47, (28, 53, 51), 192)
                else:
                    panel(cx + 1, cy + 1, 45, 45, teal if index in self.found and self.MARKS[index] == self.BOARD[row][col] else dull)
                    panel(cx + 3, cy + 3, 41, 41, fill)
                    self.draw_mark(self.BOARD[row][col], cx + 22, cy + 25, dark_ink)
                    ui.small.draw(cx + 42, cy + 11, str(index + 1), dark_ink, "right")
        bx = x + 318
        ui.small.draw(bx, 455, "번호별로 기록에 적힌 도장을 맞춘다.", LIGHT)
        for i, (source, mark) in enumerate(zip(("교대 메모", "출입문 기록", "봉인 사본"), self.MARKS)):
            y = 418 - i * 33
            color = teal if i in self.found else MUTED
            ui.small.draw(bx, y, str(i + 1), color)
            if i in self.found:
                self.draw_mark(mark, bx + 37, y, color)
            else:
                panel(bx + 34, y - 1, 6, 2, color)
            ui.small.draw(bx + 62, y, source, color)
        frame(bx, 248, 162, 37, (52, 72, 62))
        ui.small.draw(bx + 81, 267, "E  도장 확인", LIGHT, "center")
        heading_rule(x + 35, 217, 522)
        ui.small.draw(x + 35, 197, status or "세 위치의 표식이 모두 맞아야 한다.", LIGHT)
        ui.small.draw(x + 35, 174, "클릭 / 방향키로 이동    R / 우클릭으로 회전", MUTED)
