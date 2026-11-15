"""Pixel typography and measured layouts for the 1280 x 720 game canvas."""
from ctypes import byref, c_int
from functools import lru_cache
from pathlib import Path

import pico2d

from room import SCALE
from ledger_case import SOURCE_NAMES, SOURCE_LABELS, clock
import math


INK = (43, 39, 32)
PAPER = (223, 207, 173)
LIGHT = (239, 225, 195)
MUTED = (170, 184, 176)
GOLD = (148, 119, 69)
DARK = (17, 27, 30)


def panel(x, y, width, height, color, alpha=255):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_SetRenderDrawColor(renderer, *color, round(alpha))
    rect = pico2d.SDL_Rect(round(x), round(720 - y - height), round(width), round(height))
    pico2d.SDL_RenderFillRect(renderer, rect)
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
        assets = Path(__file__).parent / "assets"
        self.envelope_image = pico2d.load_image(str(assets / "items/evidence-envelope.png"))
        self.uv_image = pico2d.load_image(str(assets / "items/uv-torch.png"))
        self.utility_items = {
            "ampoule": ("질주 앰풀", pico2d.load_image(str(assets / "items/sprint-ampoule.png"))),
            "decoy": ("소음탄", pico2d.load_image(str(assets / "items/noise-decoy.png"))),
        }
        self.ledger_image = pico2d.load_image(str(assets / "props/archive-ledgers.png"))

    @staticmethod
    def item_icon(icon, x, y, width, height, *, angle=0):
        factor = min(width / icon.w, height / icon.h)
        size = icon.w * factor, icon.h * factor
        if angle:
            icon.composite_draw(angle, "", x, y, *size)
        else:
            icon.draw(x, y, *size)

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

    def interaction(self, player, target, title, text, progress):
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
        frame(x, 27, width, height, (27, 35, 36))
        panel(x + 1, 33, 2, height - 12, GOLD)
        for index, row in enumerate(rows):
            self.small.draw(x + 18, 27 + height - 15 - 18 * index, row)

    def document_rows(self, paragraphs, width=500):
        rows, offset = [], 0
        for paragraph in paragraphs:
            for line in self.body.wrap(paragraph, width):
                rows.append((line, offset))
                offset += 34
            offset += 10
        return rows, max(0, offset - 10)

    def document(self, title, paragraphs, actor_x, kind=None):
        width = 536
        rows, body_height = self.document_rows(paragraphs, width - 68)
        has_uv_rule = kind == "uv-note"
        height = max(300, 152 + body_height + (52 if has_uv_rule else 0))
        x = 34 if actor_x > 835 else 710
        y = (720 - height) / 2
        top = y + height
        uv = kind in ("uv-revealed", "vault-mark")
        paper = (224, 213, 225) if uv else PAPER
        frame(x, y, width, height, paper)
        panel(x + 6, y + 7, 1, height - 14, (168, 142, 103))
        panel(x + 24, top - 26, 21, 2, (149, 90, 66))
        self.small.draw(x + 53, top - 25, "취재 기록", (104, 77, 60))
        icon_space = 58 if kind in ("uv-item", "permit") else 0
        shown_title = self.heading.fit(title, width - 68 - icon_space)
        self.heading.draw(x + 32, top - 62, shown_title, INK)
        panel(x + 32, top - 85, width - 64, 1, (168, 144, 103))
        for line, offset in rows:
            self.body.draw(x + 32, top - 113 - offset, line,
                           (73, 47, 97) if uv else INK)
        if has_uv_rule:
            self.small.draw(x + 32, y + 63, "일반광에선 보이지 않는 잉크", (96, 72, 98))
        elif kind == "uv-item":
            self.uv_image.draw(x + 480, top - 53, 49, 40)
        elif kind == "permit":
            self.envelope_image.draw(x + 480, top - 51, 48, 48)
        panel(x + 32, y + 45, width - 64, 1, (168, 144, 103))
        key_width = self.key(x + 32, y + 23, "E / Q", paper=True)
        self.small.draw(x + 41 + key_width, y + 23, "닫기", (81, 65, 48))
        if kind in ("uv-note", "uv-revealed", "vault-mark"):
            self.small.draw(x + width - 32, y + 23, "R  UV", (87, 52, 111), "right")

    def map_label(self, x, y, text):
        width = self.small.measure(text)[0] + 18
        frame(x - width / 2, y - 13, width, 28)
        self.small.draw(x, y + 1, text, align="center")

    def objective(self, text):
        label = "목표  " + text
        width = self.small.measure(label)[0] + 28
        frame(1258 - width, 666, width, 34)
        self.small.draw(1244, 684, label, LIGHT, "right")

    def equipment(self, has_uv, slot, uv_on, utility=None, boost=0, quiet=False, *, show_utility=False):
        if not has_uv and not show_utility:
            frame(20, 20, 184, 34)
            self.small.draw(32, 38, "조용히 걷기" if quiet else "Tab 가방   J 수첩", MUTED)
            return
        frame(20, 20, 330 if show_utility else 190, 91)
        self.small.draw(32, 94, "조용히 걷기" if quiet else "Tab 가방   J 수첩", MUTED)
        panel(32, 76, 166, 1, GOLD)
        if has_uv:
            self.item_icon(self.uv_image, 47, 47, 34, 28)
            label = "1  UV 켜짐" if uv_on else "1  UV 키트"
            self.small.draw(73, 49, label, (193, 170, 234) if slot == 0 else MUTED)
        else:
            self.small.draw(32, 49, "1  빈 칸", MUTED)
        if show_utility:
            panel(201, 36, 1, 31, GOLD)
            if utility:
                label, icon = self.utility_items[utility]
                self.item_icon(icon, 225, 48, 28, 33)
                self.small.draw(248, 49, "2  " + label, LIGHT if slot == 1 else MUTED)
            else:
                self.small.draw(218, 49, "2  빈 칸", MUTED)
        elif slot == 1:
            self.small.draw(132, 49, "2  빈 칸", MUTED)
        if boost:
            panel(25, 26, round(172 * boost / 4), 3, (162, 207, 156))

    def hidden_locker(self, locker):
        x, y = locker.x * SCALE + 38, locker.y * SCALE - 50
        frame(x, y, 166, 60)
        self.small.draw(x + 12, y + 43, "사물함 안", (163, 198, 172))
        self.key(x + 12, y + 19, "E")
        self.small.draw(x + 56, y + 20, "나오기")

    def notebook(self, journal, selected, actor_x=835):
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
        heading_rule(x + 26, 119, 554)
        self.small.draw(x + 26, 95, "경비 순찰 중", MUTED)

    @classmethod
    def bag_choice(cls, x, y, utilities):
        if not cls.BAG_SLOT_Y <= y < cls.BAG_SLOT_Y + cls.BAG_SLOT_HEIGHT:
            return None
        for slot, left in enumerate(cls.BAG_SLOT_X):
            if left <= x < left + cls.BAG_SLOT_WIDTH:
                if slot == 0 or not utilities:
                    return slot, None
                index = int(len(utilities) == 2 and x >= left + cls.BAG_SLOT_WIDTH / 2)
                return slot, utilities[index]
        return None

    def bag(self, has_uv, selected, utilities=(), equipped_utility=None):
        frame(330, 120, 620, 480)
        self.heading.draw(364, 554, "가방")
        self.small.draw(916, 554, "Tab / Q 닫기", MUTED, "right")
        heading_rule(364, 532, 552)
        self.small.draw(364, 505, "1 / 2  장착 칸 선택", MUTED)
        if len(utilities) == 2:
            self.small.draw(916, 505, "A / D 또는 클릭  2번 도구 교체", MUTED, "right")
        for slot, x in enumerate(self.BAG_SLOT_X):
            frame(x, self.BAG_SLOT_Y, self.BAG_SLOT_WIDTH, self.BAG_SLOT_HEIGHT,
                  (40, 51, 49) if slot == selected else DARK)
            if slot == selected:
                panel(x + 2, 245, 254, 3, LIGHT)
            self.key(x + 16, 442, str(slot + 1))
            if slot == 0 and has_uv:
                self.item_icon(self.uv_image, x + 129, 362, 106, 87)
                self.body.draw(x + 129, 284, "UV 키트", align="center")
            elif slot == 1 and utilities:
                if len(utilities) == 2:
                    panel(x + 129, 270, 1, 143, (66, 80, 73))
                for i, item in enumerate(utilities):
                    label, icon = self.utility_items[item]
                    center = x + (65 + 129 * i if len(utilities) == 2 else 129)
                    equipped = item == equipped_utility
                    self.small.draw(center, 415, "장착 중" if equipped else "보관 중",
                                    LIGHT if equipped else MUTED, "center")
                    self.item_icon(icon, center, 361, 85, 91)
                    self.small.draw(center, 286, label, LIGHT if equipped else MUTED, "center")
            else:
                self.small.draw(x + 129, 354, "빈 장착 칸", MUTED, "center")
        self.small.draw(364, 190, "R  선택한 도구 사용 · UV는 소모되지 않는다.")

    def book_puzzle(self, case, view, selected, transfer, reason, message, actor_x, seen, bank_recorded, uv_on):
        x = 24 if actor_x > 835 else 596
        frame(x, 60, 660, 600)
        self.heading.draw(x + 32, 616, "송금 자료 대조" if view != "deduction" else "거래와 근거 지목")
        self.small.draw(x + 628, 616, "Q 닫기", MUTED, "right")
        heading_rule(x + 32, 596, 596)
        if view == "shelf":
            self.small.draw(x + 32, 578, "A / D 또는 1~4 선택   E 펼치기   J 수첩", MUTED)
            left, width = x + 50, 560
            self.ledger_image.draw(left + width / 2, 392, width, 293)
            for index, label in enumerate(SOURCE_LABELS):
                center = left + (0.2 + index * 0.2) * width
                self.small.draw(center, 550, str(index + 1), LIGHT, "center")
                self.small.draw(center, 442, label[0], INK, "center")
                self.small.draw(center, 420, label[1], INK, "center")
                self.small.draw(center, 329, f"{index + 1:02d}", INK, "center")
                if index == selected:
                    for edge in (center - 51, center + 51):
                        panel(edge, 260, 1, 271, LIGHT)
                    panel(center - 51, 260, 103, 2, LIGHT)
                    panel(center - 51, 530, 103, 2, LIGHT)
            self.small.draw(x + 32, 218, f"선택  {selected + 1}번 · {SOURCE_NAMES[selected]}")
            self.small.draw(x + 32, 186, f"기록한 자료 {len(seen)} / 4 · UV 여백 " + ("판독함" if bank_recorded else "미판독"), MUTED)
            footer = "Space  거래와 근거 지목"
        elif view == "document":
            self.small.draw(x + 32, 578, "1 집행   2 거래처   3 정정   4 은행", MUTED)
            self.body.draw(x + 32, 539, SOURCE_NAMES[selected])
            self.small.draw(x + 604, 540, "계좌는 끝 4자리", MUTED, "right")
            self.case_document(x, case, selected, uv_on, bank_recorded)
            footer = "A / D 자료 전환   Space 판정   J 수첩"
            if selected == 3:
                footer = "R UV 비추기   Space 판정   J 수첩"
        else:
            self.small.draw(x + 32, 578, "W / S 또는 1~3 전표 선택   A / D 근거 선택", MUTED)
            self.small.draw(x + 32, 535, "전표", MUTED)
            self.small.draw(x + 130, 535, "수취 업체", MUTED)
            self.small.draw(x + 604, 535, "송금 시각", MUTED, "right")
            for index, record in enumerate(case.records):
                y = 475 - index * 66
                panel(x + 26, y - 25, 608, 52, (53, 70, 65) if index == transfer else (25, 39, 41))
                if index == transfer:
                    panel(x + 26, y - 25, 3, 52, LIGHT)
                self.body.draw(x + 38, y + 1, record.reference)
                self.body.draw(x + 130, y + 1, record.vendor)
                self.body.draw(x + 604, y + 1, clock(record.paid_at), align="right")
            self.small.draw(x + 32, 285, f"선택한 주장  {reason + 1} / {len(case.reasons)}", MUTED)
            for row, line in enumerate(self.body.wrap(case.reasons[reason][1], 590)):
                self.body.draw(x + 32, 245 - row * 34, line)
            footer = "E 근거 제출   Space 자료로 돌아가기   J 수첩"
        for row, line in enumerate(self.small.wrap(message, 590)[:2]):
            self.small.draw(x + 32, 154 - row * 20, line, (222, 186, 130))
        heading_rule(x + 32, 113, 596)
        self.small.draw(x + 32, 91, footer, MUTED)

    def case_document(self, x, case, source, uv_on, bank_recorded):
        records = case.records
        if source in (0, 3):
            self.small.draw(x + 36, 500, "전표", MUTED)
            self.small.draw(x + 130 if source == 0 else x + 360, 500,
                            "수취 업체" if source == 0 else "송금액(만원)", MUTED,
                            "left" if source == 0 else "right")
            self.small.draw(x + 604, 500, "금액 / 시각" if source == 0 else "실제 수취계좌", MUTED, "right")
            order = range(3) if source == 0 else case.bank_order
            for row, index in enumerate(order):
                record = records[index]
                y = 454 - row * 76
                panel(x + 26, y - 27, 608, 54, (25, 39, 41))
                self.body.draw(x + 36, y + 1, record.reference)
                if source == 0:
                    self.body.draw(x + 130, y + 1, record.vendor)
                    self.small.draw(x + 604, y + 1, f"{record.amount}만 / {clock(record.paid_at)}", align="right")
                else:
                    self.body.draw(x + 360, y + 1, str(record.amount), align="right")
                    self.body.draw(x + 604, y + 1, record.actual if uv_on else "----",
                                   (194, 162, 236) if uv_on else MUTED, "right")
            caption = "금액이 맞는다고 수취 계좌까지 맞는 것은 아니다."
            if source == 3:
                caption = "판독한 계좌는 수첩에 남아 있다." if bank_recorded else "실계좌는 제보자가 UV 잉크로 여백에 적었다."
        elif source == 1:
            self.small.draw(x + 36, 500, "등록된 거래처", MUTED)
            self.small.draw(x + 604, 500, "최초 등록 계좌", MUTED, "right")
            for row, record in enumerate(sorted(records, key=lambda r: r.vendor)):
                y = 454 - row * 76
                panel(x + 26, y - 27, 608, 54, (25, 39, 41))
                self.body.draw(x + 36, y + 1, record.vendor)
                self.body.draw(x + 604, y + 1, record.registered, align="right")
            caption = "계좌 변경은 승인된 시각부터 효력이 생긴다."
        else:
            self.small.draw(x + 36, 500, "업체 / 계좌 변경", MUTED)
            self.small.draw(x + 394, 500, "접수", MUTED, "right")
            self.small.draw(x + 604, 500, "승인", MUTED, "right")
            for row, record in enumerate(reversed(records)):
                y = 454 - row * 76
                panel(x + 26, y - 29, 608, 62, (25, 39, 41))
                self.body.draw(x + 36, y + 12, record.vendor)
                text = f"신청 계좌 {record.changed}" if record.changed else "변경 없음"
                self.small.draw(x + 36, y - 14, text, MUTED)
                self.body.draw(x + 394, y + 1, clock(record.requested_at), align="right")
                self.body.draw(x + 604, y + 1, clock(record.approved_at), align="right")
            caption = "접수만 된 신청은 아직 승인된 변경이 아니다."
        for row, line in enumerate(self.small.wrap(caption, 590)):
            self.small.draw(x + 32, 236 - row * 21, line, MUTED)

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

    def stage_clear(self, bonus):
        panel(0, 0, 1280, 720, (7, 14, 20), 155)
        frame(280, 170, 720, 380)
        self.small.draw(640, 510, "첫 번째 구역 · 서고", MUTED, "center")
        self.heading.draw(640, 458, "서고를 벗어났다", align="center")
        self.body.draw(640, 398, "북문 너머로 복원실이 보인다.", align="center")
        self.small.draw(640, 330, "북문 개방표 확보 · 보조 기록 " + ("1" if bonus else "0") + " / 3", (174, 204, 181), "center")
        self.small.draw(640, 220, "E  복원실 진입      Esc  일시정지", MUTED, "center")
