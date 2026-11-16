"""Four-piece document restoration shared by the archive and gallery."""
from dataclasses import dataclass

import pico2d as p

from ui import INK, LIGHT, MUTED, frame, heading_rule, panel


@dataclass(frozen=True)
class PaperPiece:
    heading: str
    text: str
    source: str


def contains(box, point):
    x, y, width, height = box
    return x <= point[0] < x + width and y <= point[1] < y + height


class PaperPuzzle:
    # A printed line across each seam gives every pair a visible joining point.
    SEAMS = (
        (0, 1, 54, (143, 82, 57), False),
        (2, 3, 24, (87, 103, 94), False),
        (0, 2, 42, (127, 96, 58), True),
        (1, 3, 85, (112, 66, 58), True),
    )
    FILLS = ((229, 211, 175), (233, 217, 184), (225, 207, 169), (232, 214, 177))
    WIDTH, HEIGHT = 129, 86

    def __init__(self, title, pieces, tray_order):
        self.title = title
        self.pieces = tuple(pieces)
        self.tray_order = tray_order
        self.slots = [None] * len(self.pieces)
        self.found = set()
        self.focus = 0
        self.held = None
        self.drag_point = None

    @property
    def solved(self):
        return self.slots == list(range(len(self.pieces)))

    @staticmethod
    def panel_x(actor_x):
        return 24 if actor_x > 835 else 632

    def boxes(self, x):
        tray = [(x + 24 + i % 2 * 137, 343 - i // 2 * 96, self.WIDTH, self.HEIGHT)
                for i in range(4)]
        board = [(x + 316 + i % 2 * 131, 343 - i // 2 * 88, self.WIDTH, self.HEIGHT)
                 for i in range(4)]
        return tray, board

    def cancel_pick(self):
        self.held = self.drag_point = None

    def place(self, slot):
        if self.held not in self.found:
            return
        if self.held in self.slots:
            self.slots[self.slots.index(self.held)] = None
        self.slots[slot] = self.held
        self.cancel_pick()

    def key(self, key):
        if p.SDLK_1 <= key <= p.SDLK_4:
            piece = self.tray_order[key - p.SDLK_1]
            if piece in self.found:
                self.held = piece
                self.drag_point = None
        elif key in (p.SDLK_a, p.SDLK_LEFT):
            self.focus &= 2
        elif key in (p.SDLK_d, p.SDLK_RIGHT):
            self.focus |= 1
        elif key in (p.SDLK_w, p.SDLK_UP):
            self.focus &= 1
        elif key in (p.SDLK_s, p.SDLK_DOWN):
            self.focus |= 2
        elif key in (p.SDLK_SPACE, p.SDLK_e):
            if self.held is not None:
                self.place(self.focus)
            else:
                self.held = self.slots[self.focus]

    def pointer(self, event, actor_x):
        point = event.x, 719 - event.y
        tray, board = self.boxes(self.panel_x(actor_x))
        if event.type == p.SDL_MOUSEMOTION:
            if self.drag_point is not None:
                self.drag_point = point
            return
        if event.button != p.SDL_BUTTON_LEFT:
            return
        slot = next((i for i, box in enumerate(board) if contains(box, point)), None)
        if event.type == p.SDL_MOUSEBUTTONUP:
            if self.drag_point is not None and slot is not None:
                self.place(slot)
            self.drag_point = None
        elif event.type == p.SDL_MOUSEBUTTONDOWN:
            if slot is not None:
                self.focus = slot
                if self.held is not None and self.held != self.slots[slot]:
                    self.place(slot)
                elif self.slots[slot] is not None:
                    self.held, self.drag_point = self.slots[slot], point
                    # Picking a tile out leaves its slot available for a replacement.
                    self.slots[slot] = None
            else:
                for piece, box in zip(self.tray_order, tray):
                    if piece in self.found and piece not in self.slots and contains(box, point):
                        self.held, self.drag_point = piece, point
                        break

    def draw_piece(self, ui, piece, box, selected=False):
        x, y, w, h = box
        panel(x + 2, y - 2, w, h, (9, 14, 14), 130)
        panel(x, y, w, h, self.FILLS[piece])
        panel(x + 10, y + 40, w - 20, 1, (164, 144, 102))
        if selected:
            panel(x, y + h - 3, w, 3, (104, 146, 132))
        for first, second, offset, color, vertical in self.SEAMS:
            if piece not in (first, second):
                continue
            if vertical:
                panel(x + offset, y if piece == first else y + h - 9, 3, 9, color)
            else:
                panel(x + w - 10 if piece == first else x, y + offset, 10, 3, color)
        note = self.pieces[piece]
        ui.small.draw(x + 14, y + 63, ui.small.fit(note.heading, w - 28), INK)
        ui.small.draw(x + 14, y + 23, ui.small.fit(note.text, w - 28), INK)

    def draw(self, ui, actor_x, *, hint):
        x = self.panel_x(actor_x)
        frame(x, 159, 610, 390)
        ui.heading.draw(x + 24, 513, self.title)
        ui.small.draw(x + 582, 511, "Q 닫기", MUTED, "right")
        heading_rule(x + 24, 488, 562)
        ui.small.draw(x + 24, 465, "조각 가장자리에서 끊긴 선을 이어 붙인다.", MUTED)
        ui.small.draw(x + 24, 444, f"조각  {len(self.found)} / 4", LIGHT)
        ui.small.draw(x + 316, 444, "복원 틀", LIGHT)
        tray, board = self.boxes(x)
        for number, (piece, box) in enumerate(zip(self.tray_order, tray), 1):
            bx, by, bw, bh = box
            if piece in self.found and piece not in self.slots and not (piece == self.held and self.drag_point):
                self.draw_piece(ui, piece, box, piece == self.held)
                ui.small.draw(bx + bw - 8, by + bh - 10, str(number), INK, "right")
            else:
                panel(*box, (26, 38, 40))
                text = "배치함" if piece in self.slots else self.pieces[piece].source
                if piece != self.held:
                    ui.small.draw(bx + bw / 2, by + bh / 2, text, MUTED, "center")
        for index, box in enumerate(board):
            bx, by, bw, bh = box
            panel(*box, (52, 65, 61) if index == self.focus else (35, 47, 48))
            if self.slots[index] is not None:
                self.draw_piece(ui, self.slots[index], box, self.slots[index] == self.held)
            if index == self.focus:
                panel(bx, by - 1, bw, 2, (160, 169, 125))
        if self.drag_point and self.held is not None:
            px, py = self.drag_point
            self.draw_piece(ui, self.held, (px - self.WIDTH / 2, py - self.HEIGHT / 2, self.WIDTH, self.HEIGHT))
        status = "조각의 선이 끊긴 곳을 다시 확인하자." if all(piece is not None for piece in self.slots) else hint
        ui.small.draw(x + 24, 217, status, LIGHT)
        ui.small.draw(x + 24, 184, "끌어서 놓기  /  1~4 선택 · 방향키 이동 · Space 놓기", MUTED)
