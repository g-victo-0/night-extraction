"""Pixel typography and measured layouts for the 1280 x 720 game canvas."""
from ctypes import byref, c_int
from functools import lru_cache
from pathlib import Path

import pico2d

from room import SCALE


INK = (33, 43, 43)
PAPER = (230, 218, 187)
LIGHT = (237, 224, 190)
MUTED = (158, 178, 171)
GOLD = (157, 127, 76)
DARK = (15, 27, 31)


def panel(x, y, width, height, color, alpha=255):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_SetRenderDrawColor(renderer, *color, round(alpha))
    rect = pico2d.SDL_Rect(round(x), round(720 - y - height), round(width), round(height))
    pico2d.SDL_RenderFillRect(renderer, rect)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)


def frame(x, y, width, height, fill=DARK, alpha=255):
    panel(x + 4, y - 4, width, height, (7, 14, 18), alpha)
    panel(x, y, width, height, (8, 15, 18), alpha)
    panel(x + 2, y + 2, width - 4, height - 4, GOLD, alpha)
    panel(x + 3, y + 3, width - 6, height - 6, fill, alpha)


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

    @lru_cache(maxsize=128)
    def image(self, text, color):
        renderer = pico2d.clear_canvas.__globals__["renderer"]
        surface = pico2d.TTF_RenderUTF8_Blended(self.face.font, text.encode("utf-8"), pico2d.SDL_Color(*color))
        if not surface:
            raise ValueError(f"Cannot render UI text: {text}")
        try:
            texture = pico2d.SDL_CreateTextureFromSurface(renderer, surface)
        finally:
            pico2d.SDL_FreeSurface(surface)
        if not texture:
            raise RuntimeError("Cannot create UI text texture")
        return pico2d.Image(texture)

    def draw(self, x, y, text, color=LIGHT, align="left", alpha=255):
        if not text:
            return
        width, _ = self.measure(text)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        image = self.image(text, color)
        image.opacify(alpha / 255)
        image.draw(round(x) + image.w / 2, round(y))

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

    def interaction_box(self, player, title, text, progress=1):
        width = max(self.small.measure(title)[0], self.small.measure(text)[0] + 38) + 24
        height = 62
        actor_x, actor_y = player.x * SCALE, player.y * SCALE
        # Choose the side with room for the full card; never cover the actor.
        right = actor_x + 36
        x = right if right + width <= 1256 else actor_x - width - 36
        x = max(24, x)
        y = max(92, min(620, actor_y + 15)) + (1 - progress) * 6
        return x, y, width, height

    def interaction(self, player, target, title, text, progress):
        progress = max(0, min(1, progress))
        eased = progress * progress * (3 - 2 * progress)
        alpha = round(255 * eased)
        if alpha <= 0:
            return
        self.focus(target, alpha)
        x, y, width, height = self.interaction_box(player, title, text, eased)
        frame(x, y, width, height, alpha=alpha)
        self.small.draw(x + 12, y + 46, title, MUTED, alpha=alpha)
        panel(x + 12, y + 11, 22, 23, (224, 210, 170), alpha)
        self.small.draw(x + 23, y + 23, "E", INK, "center", alpha=alpha)
        self.small.draw(x + 44, y + 23, text, alpha=alpha)
        # A short pointer joins the card to the character's shoulder.
        pointer_x = x - 5 if x > player.x * SCALE else x + width
        panel(pointer_x, y + 24, 5, 8, GOLD, alpha)

    def focus(self, target, alpha):
        left = (target.x - target.width / 2) * SCALE - 3
        bottom = target.y * SCALE - 2
        right = (target.x + target.width / 2) * SCALE + 3
        top = (target.y + target.height) * SCALE + 2
        # Small brass corners identify the object without washing out its art.
        for x, y, dx, dy in [(left, bottom, 1, 1), (right, bottom, -1, 1),
                              (left, top, 1, -1), (right, top, -1, -1)]:
            panel(x if dx > 0 else x - 9, y, 9, 1, LIGHT, alpha * 0.75)
            panel(x, y if dy > 0 else y - 9, 1, 9, LIGHT, alpha * 0.75)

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
