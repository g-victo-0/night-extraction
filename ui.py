"""Pixel typography and measured layouts for the 1280 x 720 game canvas."""
from ctypes import byref, c_int
from functools import lru_cache
from pathlib import Path

import pico2d

from room import SCALE
from ledger_case import SOURCE_NAMES, SOURCE_LABELS, clock
import math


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
        self.envelope_image = pico2d.load_image(str(assets / "items/evidence-envelope.png"))
        self.uv_image = pico2d.load_image(str(assets / "items/uv-torch.png"))
        self.ledger_image = pico2d.load_image(str(assets / "props/archive-ledgers.png"))

    def key(self, x, y, text):
        width = max(32, self.small.measure(text)[0] + 16)
        panel(x, y - 15, width, 30, (140, 120, 79))
        panel(x + 1, y - 13, width - 2, 28, (224, 210, 170))
        self.small.draw(x + width / 2, y + 1, text, INK, "center")
        return width

    def room_heading(self, has_map, name="서고"):
        label_width = max(83, self.body.measure(name)[0] + 36)
        width = label_width + (137 if has_map else 15)
        frame(20, 650, width, 50)
        self.body.draw(38, 677, name)
        if has_map:
            panel(20 + label_width, 664, 1, 24, GOLD)
            self.small.draw(38 + label_width, 678, "지도 보유", (163, 198, 172))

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
        if kind == "uv-note":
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
        if kind == "uv-note":
            panel(x + 36, y + 122, 410, 1, (202, 190, 202))
            panel(x + 36, y + 151, 338, 1, (202, 190, 202))
            self.small.draw(x + 36, y + 104, "보안 잉크 기록 · 일반광에서 보이지 않음", (129, 111, 137))
        elif kind == "uv-item":
            self.uv_image.draw(x + 510, y + height - 69, 58, 47)
        elif kind == "permit":
            self.envelope_image.draw(x + 498, y + height - 67, 72, 72)
        panel(x + 34, y + 62, 502, 1, (168, 144, 103))
        key_width = self.key(x + 34, y + 33, "E / Esc")
        self.small.draw(x + 46 + key_width, y + 34, "접어 두기", (97, 81, 57))
        if kind in ("uv-note", "uv-revealed"):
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

    def equipment(self, has_uv, slot, uv_on, utility=None, boost=0, quiet=False):
        if not has_uv:
            frame(20, 20, 184, 34)
            self.small.draw(32, 38, "조용히 걷기" if quiet else "Tab 가방   J 수첩", MUTED)
            return
        frame(20, 20, 330 if utility else 190, 91)
        self.small.draw(32, 94, "조용히 걷기" if quiet else "Tab 가방   J 수첩", MUTED)
        panel(32, 76, 166, 1, GOLD)
        self.uv_image.draw(47, 47, 34, 28)
        label = "1  UV 켜짐" if uv_on else "1  UV 키트"
        self.small.draw(73, 49, label, (193, 170, 234) if slot == 0 else MUTED)
        if utility:
            panel(201, 36, 1, 31, GOLD)
            self.small.draw(218, 49, "2  " + utility, LIGHT if slot == 1 else MUTED)
        elif slot == 1:
            self.small.draw(132, 49, "2  빈 칸", MUTED)
        if boost:
            panel(25, 26, round(172 * boost / 4), 3, (162, 207, 156))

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
        entries = list(journal.entries.values())
        start = max(0, min(selected - 3, len(entries) - 8))
        for visible, (title, _) in enumerate(entries[start:start + 8]):
            index = start + visible
            y = 544 - visible * 48
            if index == selected:
                panel(194, y - 19, 254, 38, (49, 65, 62))
            short = title
            while self.small.measure(short)[0] > 228:
                short = short[:-2] + "…"
            self.small.draw(206, y + 1, short, LIGHT if index == selected else MUTED)
        self.small.draw(206, 156, f"{start + 1:02d}-{min(start + 8, len(entries)):02d} / {len(entries):02d}", MUTED)
        title, paragraphs = journal.at(selected)
        self.body.draw(500, 544, title)
        self.small.draw(500, 510, f"기록 {selected + 1:02d} / {len(journal):02d}", MUTED)
        rows, _ = self.document_rows(paragraphs, 560)
        for line, offset in rows:
            self.body.draw(500, 462 - offset, line)
        self.small.draw(206, 110, "발견한 정보는 남아 있다. 경비 순찰은 멈추지 않는다.", MUTED)

    def bag(self, has_uv, selected, utility=None):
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
                self.small.draw(x + 129, 354, utility if slot == 1 and utility else "빈 장착 칸", MUTED, "center")
        self.small.draw(364, 190, "R  선택한 도구 사용 · UV는 소모되지 않는다.")

    def book_puzzle(self, case, view, selected, transfer, reason, message, actor_x, seen, bank_recorded, uv_on):
        x = 24 if actor_x > 835 else 596
        frame(x, 60, 660, 600)
        self.heading.draw(x + 32, 616, "송금 자료 대조" if view != "deduction" else "거래와 근거 지목")
        self.small.draw(x + 628, 616, "Esc 닫기", MUTED, "right")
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
        for row, line in enumerate(self.small.wrap(message, 590)):
            self.small.draw(x + 32, 150 - row * 20, line, (222, 186, 130))
        self.small.draw(x + 32, 92, footer, MUTED)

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

    def noise_ripple(self, x, y, remaining):
        renderer = pico2d.clear_canvas.__globals__["renderer"]
        progress = 1 - remaining / 1.5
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
        self.small.draw(640, 220, "E  복원실 진입      Esc  타이틀로", MUTED, "center")
