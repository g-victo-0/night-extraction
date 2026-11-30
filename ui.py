"""Pixel typography and measured layouts for the 1280 x 720 game canvas."""
from ctypes import byref, c_int
from functools import lru_cache
from pathlib import Path

import pico2d

from room import SCALE
import math


INK = (43, 39, 32)
PAPER = (223, 207, 173)
LIGHT = (239, 225, 195)
MUTED = (170, 184, 176)
GOLD = (148, 119, 69)
DARK = (17, 27, 30)
ALARM_RED = (200, 40, 32)


def panel(x, y, width, height, color, alpha=255):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_SetRenderDrawColor(renderer, *color, round(alpha))
    rect = pico2d.SDL_Rect(round(x), round(720 - y - height), round(width), round(height))
    pico2d.SDL_RenderFillRect(renderer, rect)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)


def alarm_border(alpha):
    """Red glow along the screen edges, used when the reporter is detected."""
    if alpha <= 0:
        return
    for inset in range(6):
        fade = alpha * (1 - inset / 6)
        panel(0, 720 - 8 - inset * 8, 1280, 8, ALARM_RED, fade)
        panel(0, inset * 8, 1280, 8, ALARM_RED, fade)
        panel(inset * 8, 0, 8, 720, ALARM_RED, fade)
        panel(1280 - 8 - inset * 8, 0, 8, 720, ALARM_RED, fade)


def rotated_rect(cx, cy, width, height, rad, color, alpha=255, dx=0, dy=0):
    """Fill a rectangle turned by rad (counter-clockwise) around (cx, cy), offset in its own axes."""
    cos, sin = math.cos(rad), math.sin(rad)
    ox, oy = cx + dx * cos - dy * sin, cy + dx * sin + dy * cos
    corners = [(ox + x * cos - y * sin, oy + x * sin + y * cos)
               for x, y in ((-width / 2, -height / 2), (width / 2, -height / 2),
                            (width / 2, height / 2), (-width / 2, height / 2))]
    color = pico2d.SDL_Color(*color, max(0, min(255, round(alpha))))
    points = [pico2d.SDL_Vertex(pico2d.SDL_FPoint(x, 720 - y), color, pico2d.SDL_FPoint()) for x, y in corners]
    vertices = (pico2d.SDL_Vertex * 6)(*(points[i] for i in (0, 1, 2, 0, 2, 3)))
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_RenderGeometry(renderer, None, vertices, 6, None, 0)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)


def frame(x, y, width, height, fill=DARK, alpha=255):
    panel(x + 4, y - 5, width, height, (5, 10, 13), alpha * .74)
    panel(x, y, width, height, fill, alpha)
    panel(x, y + height - 1, width, 1, GOLD, alpha * .72)
    panel(x, y, width, 1, (74, 83, 76), alpha * .85)
    for edge in (x, x + width - 1):
        panel(edge, y + 1, 1, height - 2, (78, 87, 79), alpha * .66)


def heading_rule(x, y, width):
    panel(x, y, width, 1, (70, 82, 76))
    panel(x, y, min(32, width), 1, GOLD)


class Text:
    def __init__(self, size, path=None):
        path = path or Path(__file__).parent / "assets/fonts/neodgm.ttf"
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

    def fit(self, text, width):
        if self.measure(text)[0] <= width:
            return text
        trimmed = text
        while trimmed and self.measure(trimmed + "…")[0] > width:
            trimmed = trimmed[:-1]
        return trimmed.rstrip() + "…"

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
    BAG_SLOT_X = (364, 658)
    BAG_SLOT_Y = 244
    BAG_SLOT_WIDTH = 258
    BAG_SLOT_HEIGHT = 226

    def __init__(self):
        self.small = Text(16)
        self.body = Text(24)
        self.heading = Text(32)
        self.document_body = Text(22)
        assets = Path(__file__).parent / "assets"
        self.envelope_image = pico2d.load_image(str(assets / "items/evidence-envelope.png"))
        self.flashlight_image = pico2d.load_image(str(assets / "items/flashlight.png"))
        self.ampoule_image = pico2d.load_image(str(assets / "items/sprint-ampoule.png"))

    @staticmethod
    def item_icon(icon, x, y, width, height):
        factor = min(width / icon.w, height / icon.h)
        icon.draw(x, y, icon.w * factor, icon.h * factor)

    def key(self, x, y, text, *, paper=False):
        width = max(28, self.small.measure(text)[0] + 14)
        panel(x, y - 12, width, 24, (126, 105, 69) if paper else (78, 84, 72))
        panel(x + 1, y - 10, width - 2, 21, (242, 224, 189) if paper else (39, 51, 49))
        self.small.draw(x + width / 2, y + 1, text, INK if paper else LIGHT, "center")
        return width

    def room_heading(self, has_map, name="서고"):
        width = self.body.measure(name)[0] + 32
        map_width = 94 if has_map else 0
        frame(22, 654, width + map_width, 43)
        self.body.draw(38, 676, name)
        if has_map:
            panel(21 + width, 666, 1, 18, (70, 82, 76))
            self.small.draw(30 + width, 676, "지도 보유", (175, 204, 178))

    def interaction_box(self, player, title, text, progress=1):
        width = max(self.small.measure(title)[0] + 44, self.small.measure(text)[0] + 54)
        height = 48
        actor_x, actor_y = player.x * SCALE, player.y * SCALE
        right = actor_x + 34
        x = right if right + width <= 1256 else actor_x - width - 34
        y = max(104, min(601, actor_y + 19)) + (1 - progress) * 3
        return max(24, x), y, width, height

    def interaction(self, player, target, title, text, progress, *, photo_tip=False):
        progress = max(0, min(1, progress))
        eased = progress * progress * (3 - 2 * progress)
        alpha = round(255 * eased)
        if alpha <= 0:
            return
        self.focus(target, alpha * 0.65)
        x, y, width, height = self.interaction_box(player, title, text, eased)
        frame(x, y, width, height, alpha=alpha)
        panel(x + 9, y + 12, 22, 24, (233, 211, 163), alpha)
        self.small.draw(x + 20, y + 24, "E", INK, "center", alpha=alpha)
        self.small.draw(x + 39, y + 35, title, MUTED, alpha=alpha)
        self.small.draw(x + 39, y + 15, text, LIGHT, alpha=alpha)
        if photo_tip:
            # A red tab above the prompt marks a scene the story still needs a photo of.
            tip = "증거 사진 찍기"
            tab = self.small.measure(tip)[0] + 46
            panel(x, y + height + 4, tab, 24, (150, 46, 34), alpha)
            panel(x + 6, y + height + 7, 20, 18, (246, 230, 205), alpha)
            self.small.draw(x + 16, y + height + 16, "F", INK, "center", alpha=alpha)
            self.small.draw(x + 34, y + height + 16, tip, (246, 230, 205), alpha=alpha)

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
        rows = self.small.wrap(text, 570)
        width = max(self.small.measure(row)[0] for row in rows) + 36
        height = 18 * len(rows) + 14
        x = (1280 - width) / 2
        y = 124
        frame(x, y, width, height, (27, 35, 36))
        panel(x + 1, y + 6, 2, height - 12, GOLD)
        for index, row in enumerate(rows):
            self.small.draw(x + 18, y + height - 15 - 18 * index, row)

    def document_rows(self, paragraphs, width):
        rows, offset = [], 0
        for paragraph in paragraphs:
            for line in self.document_body.wrap(paragraph, width):
                rows.append((line, offset))
                offset += 30
            offset += 8
        return rows, max(0, offset - 8)

    def document(self, title, paragraphs, actor_x, kind=None):
        width = 542
        rows, body_height = self.document_rows(paragraphs, width - 72)
        height = max(210, 126 + body_height)
        x = 36 if actor_x > 835 else 704
        y = (720 - height) / 2
        top = y + height
        dark = kind == "dark-document"
        paper = (31, 35, 37) if dark else (232, 219, 186)
        edge = (79, 82, 75) if dark else (138, 116, 88)
        ink = MUTED if dark else (48, 43, 34)
        panel(x + 8, y - 8, width, height, (5, 10, 13), 168)
        panel(x, y, width, height, edge)
        panel(x + 1, y + 1, width - 2, height - 2, paper)
        panel(x + 10, y + 12, 1, height - 24, edge, 100)
        panel(x + 36, top - 63, width - 72, 1, edge)
        icon = self.envelope_image if kind == "permit" else None
        title_width = width - 72 - (52 if icon else 0)
        self.heading.draw(x + 36, top - 34, self.heading.fit(title, title_width), LIGHT if dark else INK)
        if icon:
            self.item_icon(icon, x + width - 53, top - 33, 42, 37)
        for line, offset in rows:
            self.document_body.draw(x + 36, top - 89 - offset, line, ink)
        panel(x + 36, y + 43, width - 72, 1, edge, 150)
        self.small.draw(x + 36, y + 21, "E / Q  닫기", ink)
        if dark:
            self.small.draw(x + width - 36, y + 21, "R  손전등 켜기", LIGHT, "right")

    def map_label(self, x, y, text, *, color=LIGHT):
        width = self.small.measure(text)[0] + 18
        frame(x - width / 2, y - 13, width, 28)
        self.small.draw(x, y + 1, text, color, "center")

    def objective(self, text):
        label = "목표  " + text
        width = self.small.measure(label)[0] + 28
        frame(1258 - width, 666, width, 34)
        self.small.draw(1244, 684, label, LIGHT, "right")

    def equipment(self, flashlight_on, has_item=False, boost=0, quiet=False, *, evidence=0, film=8):
        frame(20, 20, 528, 91)
        self.small.draw(32, 94, "조용히 걷기" if quiet else "Tab 가방   J 수첩", MUTED)
        panel(32, 76, 166, 1, GOLD)
        self.item_icon(self.flashlight_image, 47, 47, 34, 28)
        self.small.draw(70, 49, "R 켜짐" if flashlight_on else "R 손전등", LIGHT if flashlight_on else MUTED)
        panel(178, 36, 1, 31, GOLD)
        self.camera_icon(201, 48)
        self.small.draw(223, 49, f"F 증거 {evidence}/4", LIGHT if evidence else MUTED)
        self.small.draw(323, 49, f"필름 {film}", LIGHT if film else (226, 128, 104))
        panel(392, 36, 1, 31, GOLD)
        if has_item:
            self.item_icon(self.ampoule_image, 410, 48, 28, 33)
            self.small.draw(428, 49, "Space 앰풀", LIGHT)
        else:
            self.small.draw(408, 49, "아이템 없음", MUTED)
        if boost:
            panel(25, 26, round(172 * boost / 4), 3, (162, 207, 156))

    @staticmethod
    def camera_icon(x, y):
        panel(x - 13, y - 9, 26, 17, (36, 38, 38))
        panel(x - 12, y - 8, 24, 15, (92, 96, 92))
        panel(x - 8, y + 7, 7, 4, (92, 96, 92))
        panel(x - 5, y - 5, 10, 10, (28, 30, 32))
        panel(x - 3, y - 3, 6, 6, (126, 178, 196))
        panel(x + 7, y + 3, 3, 2, (238, 222, 170))

    def polaroid(self, image, caption, cx, cy, degrees, alpha=255, *, evidence=False,
                 width=210, height=172, tape=False):
        """A tilted instant photo: white border, the captured image, a caption and an evidence stamp."""
        rad = math.radians(degrees)
        cos, sin = math.cos(rad), math.sin(rad)

        def at(dx, dy):
            return cx + dx * cos - dy * sin, cy + dx * sin + dy * cos

        photo_width, photo_height = width - 16, height - 42
        photo_dy = height / 2 - 8 - photo_height / 2
        rotated_rect(cx, cy, width, height, rad, (5, 10, 13), alpha * .55, 5, -5)
        rotated_rect(cx, cy, width, height, rad, (238, 232, 216), alpha)
        rotated_rect(cx, cy, photo_width, photo_height, rad, (24, 28, 30), alpha, 0, photo_dy)
        if image is not None:
            image.opacify(alpha / 255)
            image.composite_draw(rad, "", *at(0, photo_dy), photo_width, photo_height)
            image.opacify(1)
        if evidence:
            stamp = (-photo_width / 2 + 29, photo_dy + photo_height / 2 - 15)
            rotated_rect(cx, cy, 46, 18, rad, (150, 46, 34), alpha, *stamp)
            self.rotated_text("증거", (246, 230, 205), *at(*stamp), rad, alpha)
        label = self.small.fit(caption, width - 20)
        self.rotated_text(label, INK if evidence else (96, 92, 84), *at(0, -height / 2 + 17), rad, alpha)
        if tape:
            # Strips across the two top corners, angled a little against the photo.
            for side in (-1, 1):
                rotated_rect(*at(side * (width / 2 - 12), height / 2 - 6), 46, 16,
                             rad - side * .6, (226, 214, 170), alpha * .72)

    def rotated_text(self, text, color, x, y, rad, alpha=255):
        if not text:
            return
        image = self.small.image(text, color)
        image.opacify(alpha / 255)
        image.composite_draw(rad, "", x, y, image.w, image.h)
        image.opacify(1)

    def hidden_locker(self, locker):
        x, y = locker.x * SCALE + 38, locker.y * SCALE - 50
        frame(x, y, 166, 60)
        self.small.draw(x + 12, y + 43, "사물함 안", (163, 198, 172))
        self.key(x + 12, y + 19, "E")
        self.small.draw(x + 56, y + 20, "나오기")

    def notebook(self, journal, selected, actor_x=835, photo=None):
        x = 24 if actor_x > 835 else 650
        frame(x, 68, 606, 584)
        self.heading.draw(x + 26, 612, "취재 수첩")
        self.small.draw(x + 579, 611, "W/S 선택 · J / Q 닫기", MUTED, "right")
        heading_rule(x + 26, 580, 554)
        entries = list(journal.entries.values())
        start = max(0, min(selected - 3, len(entries) - 8))
        panel(x + 18, 137, 170, 423, (21, 34, 36))
        for visible, (title, _) in enumerate(entries[start:start + 8]):
            index = start + visible
            y = 536 - visible * 46
            if index == selected:
                panel(x + 18, y - 17, 170, 34, (49, 62, 57))
                panel(x + 18, y - 17, 2, 34, GOLD)
            self.small.draw(x + 30, y, self.small.fit(title, 144), LIGHT if index == selected else MUTED)
        self.small.draw(x + 30, 156, f"{start + 1:02d}-{min(start + 8, len(entries)):02d} / {len(entries):02d}", MUTED)
        title, paragraphs = journal.at(selected)
        self.body.draw(x + 205, 539, self.body.fit(title, 374))
        self.small.draw(x + 205, 508, f"{selected + 1:02d} / {len(journal):02d}", MUTED)
        heading_rule(x + 205, 488, 374)
        offset = 0
        for paragraph in paragraphs:
            for line in self.small.wrap(paragraph, 374):
                self.small.draw(x + 205, 460 - offset, line)
                offset += 24
            offset += 11
        if photo is not None:
            # Tape the evidence photo under the note, as in a reporter's notebook.
            text_bottom = 460 - offset
            scale = max(.62, min(1, (text_bottom - 150) / 190))
            self.polaroid(photo.picture(), photo.caption, x + 392, text_bottom - 14 - 86 * scale, -4,
                          evidence=True, width=210 * scale, height=172 * scale, tape=True)
        heading_rule(x + 26, 119, 554)
        self.small.draw(x + 26, 95, "경비 순찰 중", MUTED)

    def bag(self, has_item=False):
        frame(330, 120, 620, 480)
        self.heading.draw(364, 554, "가방")
        self.small.draw(916, 554, "Tab / Q 닫기", MUTED, "right")
        heading_rule(364, 532, 552)
        self.small.draw(364, 505, "손전등은 항상 들고 있다. 아이템은 한 개만 넣을 수 있다.", MUTED)
        left, right = self.BAG_SLOT_X
        frame(left, self.BAG_SLOT_Y, self.BAG_SLOT_WIDTH, self.BAG_SLOT_HEIGHT, DARK)
        self.small.draw(left + 16, 452, "항상 휴대", MUTED)
        self.item_icon(self.flashlight_image, left + 129, 362, 106, 87)
        self.body.draw(left + 129, 284, "손전등", align="center")
        self.key(left + 16, 262, "R")
        frame(right, self.BAG_SLOT_Y, self.BAG_SLOT_WIDTH, self.BAG_SLOT_HEIGHT,
              (40, 51, 49) if has_item else DARK)
        self.small.draw(right + 16, 452, "아이템 칸", MUTED)
        if has_item:
            panel(right + 2, 245, 254, 3, LIGHT)
            self.item_icon(self.ampoule_image, right + 129, 362, 85, 91)
            self.body.draw(right + 129, 284, "질주 앰풀", align="center")
            self.key(right + 16, 262, "Space")
        else:
            self.small.draw(right + 129, 354, "비어 있음", MUTED, "center")
        self.small.draw(364, 190, "R  손전등 켜기/끄기   /   Space  아이템 사용")

    def noise_ripple(self, x, y, remaining, duration=1.5):
        renderer = pico2d.clear_canvas.__globals__["renderer"]
        progress = 1 - max(0, min(1, remaining / duration))
        radius = 14 + 66 * progress
        points = (pico2d.SDL_Point * 49)(*[
            pico2d.SDL_Point(round(x * SCALE + math.cos(n * math.tau / 48) * radius),
                            round(720 - y * SCALE + math.sin(n * math.tau / 48) * radius / 2))
            for n in range(49)])
        pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
        pico2d.SDL_SetRenderDrawColor(renderer, 231, 182, 116, round(140 * (1 - progress)))
        pico2d.SDL_RenderDrawLines(renderer, points, len(points))
        pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)

    def caught(self, reason="경비에게 발각됐다"):
        panel(0, 0, 1280, 720, (108, 25, 21), 70)
        frame(370, 240, 540, 240)
        self.heading.draw(640, 424, reason, (239, 154, 126), "center")
        self.small.draw(640, 368, "발견한 물건과 취재 기록은 보존된다.", MUTED, "center")
        self.body.draw(640, 294, "E  입구에서 다시 시도", align="center")
