"""Inspect the vault's paper seal under a movable flashlight."""
from ctypes import byref
import math

import pico2d as p

from campaign_clues import SYMBOLS
from ui import LIGHT, MUTED, frame, heading_rule, panel


class SealInspection:
    PAPER = (306, 267, 668, 200)
    MARK_X = (452, 640, 828)
    MARK_Y = 367
    RADIUS = 96

    def __init__(self):
        self.found = set()
        self.reset_light()

    def reset_light(self):
        self.light = 342, self.MARK_Y

    def move(self, step):
        x, _ = self.light
        if step < 0:
            target = next((mark for mark in reversed(self.MARK_X) if mark < x - 2), self.MARK_X[0])
        else:
            target = next((mark for mark in self.MARK_X if mark > x + 2), self.MARK_X[-1])
        self.light = target, self.MARK_Y

    def scan(self, lit):
        if not lit:
            return False
        before = len(self.found)
        self.found.update(i for i, x in enumerate(self.MARK_X)
                          if math.dist(self.light, (x, self.MARK_Y)) <= 56)
        return len(self.found) != before

    def labels(self, code):
        return [SYMBOLS[code[i]] if i in self.found else "미확인" for i in range(len(self.MARK_X))]

    def stroke_alpha(self, x, y):
        return round(255 * max(0, min(1, (self.RADIUS - math.dist(self.light, (x, y))) / 30)))

    def draw_beam(self, renderer):
        x, y = self.light

        def vertex(px, py, alpha):
            return p.SDL_Vertex(p.SDL_FPoint(px, 720 - py), p.SDL_Color(232, 214, 164, alpha), p.SDL_FPoint())

        center = vertex(x, y, 235)
        inner, edge = [], []
        for i in range(33):
            angle = math.tau * i / 32
            dx, dy = self.RADIUS * math.cos(angle), self.RADIUS * math.sin(angle)
            inner.append(vertex(x + dx * .60, y + dy * .60, 200))
            edge.append(vertex(x + dx, y + dy, 0))
        vertices = []
        for a, b, c, d in zip(inner, inner[1:], edge, edge[1:]):
            vertices.extend((center, a, b, a, c, d, a, d, b))
        mesh = (p.SDL_Vertex * len(vertices))(*vertices)
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
        p.SDL_RenderGeometry(renderer, None, mesh, len(mesh), None, 0)
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)

    def draw(self, ui, code, lit, draw_symbol):
        panel(0, 0, 1280, 720, (8, 14, 19), 166)
        frame(268, 164, 744, 392, (25, 34, 35))
        ui.heading.draw(306, 513, "정비함 봉인표")
        ui.small.draw(974, 512, "Q 닫기", MUTED, "right")
        heading_rule(306, 483, 668)
        x, y, width, height = self.PAPER
        panel(x + 4, y - 5, width, height, (9, 16, 17))
        panel(x, y, width, height, (105, 100, 77))
        panel(x + 2, y + 2, width - 4, height - 4, (53, 54, 45))
        for index in range(9):
            panel(x + 12, y + 18 + index * 20, width - 24, 1, (134, 125, 95), 26)
        for i, mark_x in enumerate(self.MARK_X):
            panel(mark_x - 22, self.MARK_Y - 38, 44, 1, (88, 87, 71))
            ui.small.draw(mark_x, self.MARK_Y - 62, str(i + 1), (136, 130, 101), "center")
        if lit:
            renderer = p.clear_canvas.__globals__["renderer"]
            previous = p.SDL_Rect()
            was_clipped = p.SDL_RenderIsClipEnabled(renderer)
            p.SDL_RenderGetClipRect(renderer, byref(previous))
            clip = p.SDL_Rect(x + 2, 720 - y - height + 2, width - 4, height - 4)
            p.SDL_RenderSetClipRect(renderer, byref(clip))
            try:
                self.draw_beam(renderer)
                for mark_x, symbol in zip(self.MARK_X, code):
                    draw_symbol(mark_x, self.MARK_Y, symbol, shade=(47, 39, 27), light=self.stroke_alpha)
            finally:
                p.SDL_RenderSetClipRect(renderer, byref(previous) if was_clipped else None)
        ui.small.draw(306, 229, "수첩 기록", MUTED)
        for index, label in enumerate(self.labels(code)):
            mark_x = self.MARK_X[index]
            ui.small.draw(mark_x, 229, f"{index + 1}  {label}", LIGHT if index in self.found else MUTED, "center")
        if len(self.found) == len(self.MARK_X):
            hint = "세 표식 기록 완료 · 왼쪽부터 금고에 입력 · E 닫기"
        elif lit:
            hint = "마우스 또는 A/D로 빛을 옮겨 표식을 확인"
        else:
            hint = "1 손전등 선택 · R 켜기"
        ui.small.draw(640, 192, hint, LIGHT, "center")
