"""Pixel typography and measured layouts for the 1280 x 720 game canvas."""
from ctypes import byref, c_int
from functools import lru_cache
from pathlib import Path

import pico2d


INK = (33, 43, 43)
PAPER = (230, 218, 187)
LIGHT = (237, 224, 190)
MUTED = (158, 178, 171)
GOLD = (157, 127, 76)
DARK = (15, 27, 31)


def panel(x, y, width, height, color):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    pico2d.SDL_SetRenderDrawColor(renderer, *color, 255)
    rect = pico2d.SDL_Rect(round(x), round(720 - y - height), round(width), round(height))
    pico2d.SDL_RenderFillRect(renderer, rect)


def frame(x, y, width, height, fill=DARK):
    panel(x + 4, y - 4, width, height, (7, 14, 18))
    panel(x, y, width, height, (8, 15, 18))
    panel(x + 2, y + 2, width - 4, height - 4, GOLD)
    panel(x + 3, y + 3, width - 6, height - 6, fill)


class Text:
    def __init__(self, size):
        path = Path(__file__).parent / "assets/fonts/neodgm.ttf"
        self.face = pico2d.load_font(str(path), size)

    @lru_cache(maxsize=2048)
    def measure(self, text):
        width, height = c_int(), c_int()
        if pico2d.TTF_SizeUTF8(self.face.font, text.encode("utf-8"), byref(width), byref(height)) != 0:
            raise ValueError(f"Cannot measure UI text: {text}")
        return width.value, height.value

    def draw(self, x, y, text, color=LIGHT, align="left"):
        if not text:
            return
        width, _ = self.measure(text)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        self.face.draw(round(x), round(y), text, color)

    def wrap(self, text, width):
        # Keep words together when possible, and break long Korean strings safely.
        rows, current = [], ""
        for word in text.split():
            candidate = f"{current} {word}" if current else word
            if self.measure(candidate)[0] <= width:
                current = candidate
                continue
            if current:
                rows.append(current)
            current = ""
            for char in word:
                if current and self.measure(current + char)[0] > width:
                    rows.append(current)
                    current = ""
                current += char
        if current:
            rows.append(current)
        return rows or [""]


class Interface:
    def __init__(self):
        self.small = Text(16)
        self.body = Text(24)
        self.heading = Text(32)

    def key(self, x, y, text):
        width = max(32, self.small.measure(text)[0] + 16)
        panel(x, y - 15, width, 30, (140, 120, 79))
        panel(x + 1, y - 13, width - 2, 28, (224, 210, 170))
        self.small.draw(x + width / 2, y + 1, text, INK, "center")
        return width

    def room_heading(self, has_map):
        width = 240 if has_map else 116
        frame(20, 650, width, 50)
        self.body.draw(38, 677, "서고")
        if has_map:
            panel(103, 664, 1, 24, GOLD)
            self.small.draw(121, 678, "지도 보유", (163, 198, 172))

    def interaction(self, text):
        width = self.body.measure(text)[0] + 104
        x = (1280 - width) / 2
        frame(x, 24, width, 56)
        self.key(x + 16, 52, "E")
        self.body.draw(x + 66, 53, text)

    def toast(self, text):
        width = self.body.measure(text)[0] + 48
        x = (1280 - width) / 2
        frame(x, 24, width, 56)
        self.body.draw(640, 53, text, align="center")

    def document_rows(self, paragraphs, width=500):
        rows, offset = [], 0
        for paragraph in paragraphs:
            for line in self.body.wrap(paragraph, width):
                rows.append((line, offset))
                offset += 34
            offset += 10
        return rows, max(0, offset - 10)

    def document(self, title, paragraphs, actor_x):
        rows, body_height = self.document_rows(paragraphs)
        height = max(380, body_height + 222)
        x = 24 if actor_x > 835 else 686
        y = (720 - height) / 2
        frame(x, y, 570, height, PAPER)
        panel(x + 26, y + height - 46, 4, 17, (127, 77, 51))
        self.small.draw(x + 42, y + height - 38, "발견한 기록", (119, 91, 58))
        self.heading.draw(x + 34, y + height - 84, title, INK)
        panel(x + 34, y + height - 115, 502, 1, (168, 144, 103))
        for line, offset in rows:
            self.body.draw(x + 34, y + height - 148 - offset, line, INK)
        panel(x + 34, y + 62, 502, 1, (168, 144, 103))
        key_width = self.key(x + 34, y + 33, "E / Esc")
        self.small.draw(x + 46 + key_width, y + 34, "접어 두기", (97, 81, 57))

    def map_label(self, x, y, text):
        width = self.small.measure(text)[0] + 18
        frame(x - width / 2, y - 13, width, 28)
        self.small.draw(x, y + 1, text, align="center")
