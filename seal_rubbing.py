"""Identify a shipment from two witness records, then rub its stamped imprint."""
import math

import pico2d as p

from ui import INK, LIGHT, MUTED, frame, heading_rule, panel


class SealRubbing:
    SIZE = 600
    RECORDS = (("교대 전", "북문"), ("교대 후", "동문"), ("교대 후", "북문"))
    MATCH = ("교대 후", "북문")
    REQUIRED_STROKE = 280

    def __init__(self):
        self.found = set()
        self.selection = None
        self.stroke = 0.0
        self.dragging = False
        self.last_point = None

    @property
    def has_clues(self):
        return self.found == {0, 1}

    @property
    def correct_record(self):
        return self.selection is not None and self.RECORDS[self.selection] == self.MATCH

    @property
    def ready(self):
        return self.has_clues and self.correct_record and self.stroke >= self.REQUIRED_STROKE

    def cancel_drag(self):
        self.dragging, self.last_point = False, None

    def key(self, key):
        if p.SDLK_1 <= key <= p.SDLK_3:
            self.selection = key - p.SDLK_1
        elif key in (p.SDLK_UP, p.SDLK_DOWN):
            step = -1 if key == p.SDLK_UP else 1
            self.selection = 0 if self.selection is None else (self.selection + step) % 3
        elif key == p.SDLK_SPACE:
            self.rub(76)

    def rub(self, length):
        if self.has_clues and self.correct_record:
            self.stroke = min(self.REQUIRED_STROKE, self.stroke + length)

    @staticmethod
    def card(x, index):
        return x + 30, 398 - 56 * index, 206, 46

    @staticmethod
    def paper(x):
        return x + 267, 270, 299, 174

    @staticmethod
    def hit(point, box):
        x, y, w, h = box
        return x <= point[0] < x + w and y <= point[1] < y + h

    def pointer(self, event, x):
        point = event.x, 719 - event.y
        on_paper = self.hit(point, self.paper(x))
        if event.type == p.SDL_MOUSEMOTION:
            if self.dragging:
                if on_paper and self.last_point:
                    self.rub(math.dist(self.last_point, point))
                self.last_point = point if on_paper else None
            return False
        if event.button != p.SDL_BUTTON_LEFT:
            return False
        if event.type == p.SDL_MOUSEBUTTONUP:
            self.cancel_drag()
            return False
        if self.hit(point, (x + 267, 217, 299, 33)):
            return True
        if on_paper:
            self.dragging, self.last_point = True, point
        else:
            for index in range(len(self.RECORDS)):
                if self.hit(point, self.card(x, index)):
                    self.selection = index
                    break
        return False

    def guidance(self):
        if not self.has_clues:
            return "교대 메모와 문 개폐 기록을 먼저 읽어야 한다."
        if self.selection is None:
            return "두 단서에 모두 맞는 기록을 고르세요."
        timing, gate = self.RECORDS[self.selection]
        if timing != self.MATCH[0]:
            return "이 기록은 교대 전입니다. 교대 후 기록을 찾으세요."
        if gate != self.MATCH[1]:
            return "이 기록은 동문입니다. 북문 기록을 찾으세요."
        if self.ready:
            return "별 도장이 드러났다. 확인하면 위치를 기록한다."
        return "오른쪽 종이를 누른 채 좌우로 문질러 보세요."

    @staticmethod
    def draw_stamp(x, y, opacity):
        renderer = p.clear_canvas.__globals__["renderer"]
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
        p.SDL_SetRenderDrawColor(renderer, 106, 59, 54, opacity)
        for radius in (44, 47):
            ring = (p.SDL_Point * 37)(*(p.SDL_Point(round(x + radius * math.cos(i * math.tau / 36)),
                                                      round(720 - y - radius * math.sin(i * math.tau / 36)))
                                        for i in range(37)))
            p.SDL_RenderDrawLines(renderer, ring, len(ring))
        star = (p.SDL_Point * 11)(*(p.SDL_Point(round(x + (27 if i % 2 == 0 else 12) * math.sin(i * math.pi / 5)),
                                                 round(720 - y - (27 if i % 2 == 0 else 12) * math.cos(i * math.pi / 5)))
                                     for i in range(11)))
        p.SDL_RenderDrawLines(renderer, star, len(star))
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)

    def draw(self, ui, x):
        frame(x, 146, self.SIZE, 427)
        ui.heading.draw(x + 30, 537, "반출 도장 탁본")
        ui.small.draw(x + 570, 536, "J 수첩  /  Q 닫기", MUTED, "right")
        heading_rule(x + 30, 511, 536)
        ui.small.draw(x + 30, 478, "교대 메모   " + ("교대 후" if 0 in self.found else "미확인"),
                      LIGHT if 0 in self.found else MUTED)
        ui.small.draw(x + 286, 478, "문 개폐 기록   " + ("북문" if 1 in self.found else "미확인"),
                      LIGHT if 1 in self.found else MUTED)
        for index, (timing, gate) in enumerate(self.RECORDS):
            bx, by, w, h = self.card(x, index)
            active = index == self.selection
            frame(bx, by, w, h, (54, 82, 68) if active else (32, 45, 46))
            ui.small.draw(bx + 15, by + 23, str(index + 1), (161, 217, 178) if active else MUTED)
            ui.body.draw(bx + 48, by + 23, timing)
            ui.small.draw(bx + 183, by + 23, gate, LIGHT, "right")

        px, py, pw, ph = self.paper(x)
        frame(px, py, pw, ph, (225, 210, 173))
        progress = self.stroke / self.REQUIRED_STROKE if self.correct_record else 0.0
        cx = px + pw / 2
        if self.has_clues and self.correct_record:
            for i in range(int(progress * 38)):
                dx = (i * 29) % 103 - 51
                dy = (i * 47) % 96 - 48
                panel(cx + dx, py + 96 + dy, 10 + i % 9, 1, (112, 86, 68), 75)
            if progress:
                self.draw_stamp(cx, py + 96, round(progress * 255))
            if not progress:
                ui.small.draw(cx, py + 101, "이곳을 문질러 도장 확인", INK, "center")
            panel(px + 27, py + 23, pw - 54, 4, (170, 153, 120))
            if progress:
                panel(px + 27, py + 23, round((pw - 54) * progress), 4, (111, 71, 58))
        else:
            message = "일치하는 기록을 고르세요." if self.has_clues else "먼저 두 기록을 조사하세요."
            ui.small.draw(cx, py + 96, message, INK, "center")

        if self.ready:
            frame(x + 267, 217, 299, 33, (58, 84, 68))
            ui.small.draw(cx, 234, "E  별 도장 확인", LIGHT, "center")
        ui.small.draw(x + 30, 193, self.guidance(), LIGHT)
        ui.small.draw(x + 30, 166, "1~3 기록 선택   마우스로 문지르기 / Space", MUTED)
