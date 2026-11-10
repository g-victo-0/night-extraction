"""Pixel typography and measured layouts for the 1280 x 720 game canvas."""
from ctypes import byref, c_int
from functools import lru_cache
from pathlib import Path

import pico2d

from room import SCALE
from archive_story import BOOKS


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
        assets = Path(__file__).parent / "assets"
        self.uv_image = pico2d.load_image(str(assets / "items/uv-torch.png"))
        self.ledger_image = pico2d.load_image(str(assets / "props/archive-ledgers.png"))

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

    def document(self, title, paragraphs, actor_x, kind=None):
        rows, body_height = self.document_rows(paragraphs)
        if kind == "censored":
            body_height += 74
        height = max(380, body_height + 222)
        x = 24 if actor_x > 835 else 686
        y = (720 - height) / 2
        paper = (226, 215, 229) if kind == "uv-revealed" else PAPER
        frame(x, y, 570, height, paper)
        panel(x + 26, y + height - 46, 4, 17, (127, 77, 51))
        self.small.draw(x + 42, y + height - 38, "발견한 기록", (119, 91, 58))
        self.heading.draw(x + 34, y + height - 84, title, INK)
        panel(x + 34, y + height - 115, 502, 1, (168, 144, 103))
        for line, offset in rows:
            self.body.draw(x + 34, y + height - 148 - offset, line,
                           (77, 47, 112) if kind == "uv-revealed" else INK)
        if kind == "censored":
            panel(x + 36, y + 110, 410, 18, (31, 34, 32))
            panel(x + 36, y + 141, 338, 18, (31, 34, 32))
        elif kind == "uv-item":
            self.uv_image.draw(x + 510, y + height - 69, 58, 47)
        panel(x + 34, y + 62, 502, 1, (168, 144, 103))
        key_width = self.key(x + 34, y + 33, "E / Esc")
        self.small.draw(x + 46 + key_width, y + 34, "접어 두기", (97, 81, 57))
        if kind in ("censored", "uv-revealed"):
            self.small.draw(x + 536, y + 34, "R  UV 비추기", (92, 58, 119), "right")

    def map_label(self, x, y, text):
        width = self.small.measure(text)[0] + 18
        frame(x - width / 2, y - 13, width, 28)
        self.small.draw(x, y + 1, text, align="center")

    def objective(self, text):
        label = "목표  " + text
        width = self.small.measure(label)[0] + 28
        frame(1258 - width, 666, width, 34)
        self.small.draw(1244, 684, label, LIGHT, "right")

    def equipment(self, has_uv, slot, uv_on):
        if not has_uv:
            frame(20, 20, 184, 34)
            self.small.draw(32, 38, "Tab 가방   J 수첩", MUTED)
            return
        frame(20, 20, 190, 91)
        self.small.draw(32, 94, "Tab 가방   J 수첩", MUTED)
        panel(32, 76, 166, 1, GOLD)
        self.uv_image.draw(47, 47, 34, 28)
        label = "1  UV 켜짐" if uv_on else "1  UV 키트"
        self.small.draw(73, 49, label, (193, 170, 234) if slot == 0 else MUTED)
        if slot == 1:
            self.small.draw(222, 49, "2  빈 칸", MUTED)

    def guard_status(self, guard):
        if not guard.active or (guard.state == "patrol" and guard.suspicion < 0.05):
            return
        x, y = guard.x * SCALE, guard.y * SCALE + 92
        if y + 23 > 650:
            y = guard.y * SCALE - 28
        text = {"patrol": "의심", "chase": "추격", "search": "수색", "return": "복귀"}[guard.state]
        color = (238, 134, 106) if guard.state == "chase" else LIGHT
        self.small.draw(x, min(697, y + 15), text, color, "center")
        if guard.suspicion > 0:
            panel(x - 20, min(675, y - 4), 40, 4, DARK)
            panel(x - 20, min(675, y - 4), 40 * guard.suspicion, 4, color)

    def hidden_locker(self, locker):
        x, y = locker.x * SCALE + 38, locker.y * SCALE - 50
        frame(x, y, 166, 60)
        self.small.draw(x + 12, y + 43, "사물함 안", (163, 198, 172))
        self.key(x + 12, y + 19, "E")
        self.small.draw(x + 56, y + 20, "나오기")

    def notebook(self, journal, selected):
        frame(172, 72, 936, 576)
        self.heading.draw(206, 608, "취재 수첩")
        self.small.draw(1072, 608, "W / S 선택   J / Esc 닫기", MUTED, "right")
        panel(470, 136, 1, 417, GOLD)
        for index, (title, _) in enumerate(journal.entries.values()):
            y = 544 - index * 48
            if index == selected:
                panel(194, y - 19, 254, 38, (49, 65, 62))
            short = title
            while self.small.measure(short)[0] > 228:
                short = short[:-2] + "…"
            self.small.draw(206, y + 1, short, LIGHT if index == selected else MUTED)
        title, paragraphs = journal.at(selected)
        self.body.draw(500, 544, title)
        self.small.draw(500, 510, f"기록 {selected + 1:02d} / {len(journal):02d}", MUTED)
        rows, _ = self.document_rows(paragraphs, 560)
        for line, offset in rows:
            self.body.draw(500, 462 - offset, line)
        self.small.draw(206, 110, "발견한 정보는 남아 있다. 경비 순찰은 멈추지 않는다.", MUTED)

    def bag(self, has_uv, selected):
        frame(330, 120, 620, 480)
        self.heading.draw(364, 554, "가방")
        self.small.draw(916, 554, "Tab / Esc 닫기", MUTED, "right")
        self.small.draw(364, 508, "사용 아이템 2칸 · 1 / 2로 선택", MUTED)
        for slot, x in enumerate([364, 658]):
            frame(x, 244, 258, 226, (40, 51, 49) if slot == selected else DARK)
            if slot == selected:
                panel(x + 2, 245, 254, 3, LIGHT)
            self.key(x + 16, 442, str(slot + 1))
            if slot == 0 and has_uv:
                self.uv_image.draw(x + 129, 362, 106, 87)
                self.body.draw(x + 129, 284, "UV 키트", align="center")
            else:
                self.small.draw(x + 129, 354, "빈 장착 칸", MUTED, "center")
        self.small.draw(364, 190, "R  선택한 도구 사용 · UV는 소모되지 않는다.")

    def book_puzzle(self, selected, message, actor_x, catalogue, uv_clue):
        x = 24 if actor_x > 835 else 596
        frame(x, 60, 660, 600)
        self.heading.draw(x + 32, 616, "결산 장부 대조")
        self.small.draw(x + 32, 578, "A / D 또는 1~4 선택   E 확인   J 수첩", MUTED)
        left, width = x + 50, 560
        self.ledger_image.draw(left + width / 2, 392, width, 293)
        for index, book in enumerate(BOOKS):
            center = left + (0.2 + index * 0.2) * width
            self.small.draw(center, 550, str(index + 1), LIGHT, "center")
            self.small.draw(center, 442, book["period"], INK, "center")
            self.small.draw(center, 420, "결산본", INK, "center")
            self.body.draw(center, 329, book["stamp"], INK, "center")
            if index == selected:
                for edge in (center - 51, center + 51):
                    panel(edge, 260, 1, 271, LIGHT)
                panel(center - 51, 260, 103, 2, LIGHT)
                panel(center - 51, 530, 103, 2, LIGHT)
        choice = BOOKS[selected]
        self.small.draw(x + 32, 218, f"선택  {selected + 1}번 · {choice['color']} · {choice['period']} · {choice['stamp']}")
        self.small.draw(x + 32, 186, "정리표 " + ("확인" if catalogue else "미확인") + "  /  UV 문서 " + ("확인" if uv_clue else "미확인"), MUTED)
        for i, line in enumerate(self.small.wrap(message, 590)):
            self.small.draw(x + 32, 150 - i * 20, line, (222, 186, 130))
        self.small.draw(x + 628, 92, "Esc 닫기", MUTED, "right")

    def caught(self):
        panel(0, 0, 1280, 720, (108, 25, 21), 70)
        frame(370, 240, 540, 240)
        self.heading.draw(640, 424, "경비에게 발각됐다", (239, 154, 126), "center")
        self.small.draw(640, 368, "발견한 물건과 취재 기록은 보존된다.", MUTED, "center")
        self.body.draw(640, 294, "E  입구에서 다시 시도", align="center")

    def stage_clear(self, bonus):
        panel(0, 0, 1280, 720, (7, 14, 20), 155)
        frame(280, 170, 720, 380)
        self.small.draw(640, 510, "첫 번째 구역 · 서고", MUTED, "center")
        self.heading.draw(640, 458, "서고를 벗어났다", align="center")
        self.body.draw(640, 398, "복원실의 기계음이 벽 너머로 들린다.", align="center")
        self.small.draw(640, 330, "북문 개방표 확보 · 보조 기록 " + ("1" if bonus else "0") + " / 3", (174, 204, 181), "center")
        self.small.draw(640, 220, "R  서고 다시 하기      Esc  종료", MUTED, "center")
