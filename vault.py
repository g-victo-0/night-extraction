"""Sealed records vault. Documents and the escape key come from different places."""
import math
import random

import pico2d as p

from alarm_scene import AlarmScene
from campaign_clues import SYMBOLS
from campaign_room import CampaignRoom
from ui import DARK, LIGHT, MUTED, frame, heading_rule
from vault_gate import VaultRoom


LABELS = {
    "uv-mark": ("남서쪽 정비함", "안쪽 조사"),
    "vault-map": ("입구 도면함", "도면 조사"),
    "lockbox": ("잠금 수납장", "출입증 제시"),
    "vault-bonus": ("보존 상자", "보조 기록 조사"),
    "wall-locker": ("벽면 사물함", "숨기"),
    "north-door": ("기밀 금고", "봉인 해제"),
}


class Vault(CampaignRoom):
    north_destination = None
    return_destination = "gallery-return"
    SAFE_OPEN_DURATION = .62
    ALARM_BADGE_X = 384

    def __init__(self, previous):
        super().__init__(previous, VaultRoom(), previous.campaign)
        self.room.north_door.envelope = self.ui.envelope_image
        self.code = random.sample(range(len(SYMBOLS)), 3)
        self.known = False
        self.safe_open = False
        self.safe_time = 0.0
        self.collect_when_open = False
        self.entered = [0, 0, 0]
        self.position = 0
        self.intro = None
        self.notify("금고와 떨어진 곳에 봉인 단서가 남아 있다.")

    @property
    def modal_open(self):
        return bool(self.intro or super().modal_open)

    def finish_intro(self):
        self.intro.close()
        self.intro = None
        for guard in self.guards:
            guard.delay = .45
            guard.path_goal = None
            guard.moving = False
        self.reporter.direction = "down"
        message = ("남쪽 통로로 돌아가자." if self.rehearsal or self.campaign.key_hint else
                   "북동쪽 수납장의 근무일지를 확인하자.")
        self.notify(message)

    def update(self, dt, horizontal, vertical):
        if self.intro is None:
            if self.safe_open and self.safe_time < self.SAFE_OPEN_DURATION:
                self.safe_time = min(self.SAFE_OPEN_DURATION, self.safe_time + dt)
                t = self.safe_time / self.SAFE_OPEN_DURATION
                self.room.north_door.open_amount = t * t * (3 - 2 * t)
                if t == 1 and self.collect_when_open:
                    self.collect_when_open = False
                    if (not self.modal_open and not self.reporter.hidden
                            and self.room.interaction(self.reporter) is self.room.north_door):
                        self.take_documents()
                        return
            super().update(dt, horizontal, vertical)
            return
        self.alarm_time += dt
        if self.intro.update(dt):
            self.finish_intro()

    def draw(self):
        if self.intro is None:
            super().draw()
        else:
            self.intro.draw()

    def reenter(self):
        self.resume_room()

    def close_panels(self):
        super().close_panels()
        self.collect_when_open = False

    def objective(self):
        if self.rehearsal:
            return "남쪽 통로로 감시회랑 귀환" if self.campaign.documents else "북쪽 금고에서 기밀문서 회수"
        if self.campaign.documents:
            return "남쪽 통로로 감시회랑 귀환" if self.campaign.key_hint else "북동쪽 수납장에서 근무일지 확인"
        if self.safe_open:
            return "북쪽 금고에서 기밀문서 회수"
        return "북쪽 금고의 봉인 해제" if self.known else "남서쪽 정비함의 UV 단서 확인"

    def interaction_text(self, item):
        if item.name == "north-door" and self.campaign.documents:
            return "기밀 금고", "금고 확인"
        if item.name == "north-door" and (self.rehearsal or self.safe_open):
            return "열린 금고" if self.safe_open else "기밀 금고", "기밀문서 회수"
        return LABELS[item.name]

    def reveal_mark(self):
        self.known = True
        code = "  ·  ".join(SYMBOLS[i] for i in self.code)
        self.record("vault-seal", "정비함의 봉인 표식", (code, "왼쪽부터 순서대로 금고에 입력한다."))
        self.read("UV로 드러난 표식", code, "왼쪽부터 차례로 금고에 입력한다.", kind="vault-mark")

    def handle_key(self, key):
        if self.intro is not None:
            if key == p.SDLK_SPACE:
                remaining = self.intro.DURATION - self.intro.time
                self.intro.update(remaining)
                self.alarm_time += remaining
                self.finish_intro()
            return True
        if self.reading_kind == "vault-mark" and not (self.journal_open or self.bag_open) and key == p.SDLK_r:
            self.use_item()
            return True
        return super().handle_key(key)

    def use_item(self):
        if self.reading_kind == "vault-mark" and self.selected_slot == 0 and self.progress.uv_owned:
            self.uv_on = not self.uv_on
            if self.uv_on:
                self.reveal_mark()
            return
        super().use_item()

    def investigate(self):
        item = self.room.interaction(self.reporter)
        if not item:
            return
        name = item.name
        if name == "wall-locker":
            self.hide_in_locker()
        elif name == "vault-map":
            self.room.map_collected = True
            self.read("기밀문서고 도면", "북쪽은 금고, 북동쪽은 경비용 수납장이다.", "Caps Lock으로 도면을 확인한다.")
        elif name == "uv-mark":
            if self.uv_on or self.known:
                self.reveal_mark()
            else:
                self.read("정비함 안쪽", "희미한 잉크 흔적이 있다. UV 키트를 선택한 뒤 R로 비춘다.", kind="vault-mark")
        elif name == "lockbox":
            if self.progress.guard_badge or self.rehearsal:
                self.campaign.key_hint = True
                lines = ("비상열쇠는 감시회랑 중앙 서가 하단, 가운데 바닥 틈에 보관한다.",
                         "열쇠로 감시회랑 동쪽 비상문을 열 수 있다.")
                self.record("vault-duty", "경비 근무일지", lines)
                self.read("출입증 확인 · 경비 근무일지", *lines)
            else:
                self.read("잠긴 수납장", "복원실에서 조립한 경비 출입증이 필요하다.")
        elif name == "vault-bonus":
            self.record("vault-extra", "원본 보존 기록", ("이 원본은 교체된 송금 문서의 작성 일자를 확인해 준다.",))
            self.read("원본 보존 기록", "서류를 교체하기 전의 작성 일자가 남아 있다. 수첩에 기록했다.")
        elif name == "north-door":
            if self.campaign.documents:
                self.read("기밀 금고", "기밀문서는 이미 확보했다.")
            elif self.rehearsal or self.safe_open:
                self.safe_open = True
                if self.room.north_door.open_amount >= 1:
                    self.take_documents()
                else:
                    self.collect_when_open = True
            elif not self.known:
                self.read("기밀 금고", "세 자리의 봉인 표식이 필요하다.", "정비함의 단서를 확인하자.")
            else:
                self.open_special("vault", "세 표식의 순서를 맞춘다.")

    def special_key(self, key):
        if key in (p.SDLK_a, p.SDLK_LEFT, p.SDLK_d, p.SDLK_RIGHT):
            self.position = (self.position + (-1 if key in (p.SDLK_a, p.SDLK_LEFT) else 1)) % 3
        elif key in (p.SDLK_w, p.SDLK_UP, p.SDLK_s, p.SDLK_DOWN):
            shift = 1 if key in (p.SDLK_w, p.SDLK_UP) else -1
            self.entered[self.position] = (self.entered[self.position] + shift) % len(SYMBOLS)
        elif key == p.SDLK_e:
            if self.entered != self.code:
                self.prompt = "봉인이 풀리지 않는다. 수첩의 표식 순서를 확인하자."
                return
            self.special = None
            self.safe_open = True
            self.uv_on = False
            self.notify("봉인이 풀렸다 · E로 기밀문서 회수")

    def take_documents(self):
        self.reporter.stop()
        self.campaign.documents = self.campaign.alarm = True
        self.room.north_door.occupied = False
        self.record("documents", "기밀문서 원본", ("기부금이 흘러간 계좌와 실제 지시자의 서명이 남아 있다.",))
        self.reinforcement()
        self.intro = AlarmScene(self)

    def dial_layout(self):
        x = 24 if self.reporter.x > 835 else 746
        return x, [(x + 34 + i * 151, 310, 140, 98) for i in range(3)]

    def handle_pointer(self, event):
        if self.intro is not None or self.handle_bag_click(event):
            return
        if self.special != "vault" or event.type != p.SDL_MOUSEBUTTONDOWN:
            return
        x, boxes = self.dial_layout()
        point = event.x, 719 - event.y
        for i, (left, bottom, width, height) in enumerate(boxes):
            if left <= point[0] < left + width and bottom <= point[1] < bottom + height:
                if event.button in (p.SDL_BUTTON_LEFT, p.SDL_BUTTON_RIGHT):
                    self.position = i
                    self.special_key(p.SDLK_w if event.button == p.SDL_BUTTON_LEFT else p.SDLK_s)
                return
        if event.button == p.SDL_BUTTON_LEFT and x + 32 <= point[0] < x + 158 and 237 <= point[1] < 275:
            self.special_key(p.SDLK_e)

    @staticmethod
    def draw_symbol(cx, cy, index):
        def ellipse(rx, ry, dx=0, start=0, end=math.tau):
            return [(cx + dx + rx * math.cos(start + (end-start) * i / 24),
                     cy + ry * math.sin(start + (end-start) * i / 24)) for i in range(25)]
        if index == 0:
            outer = ellipse(15, 17, 0, .91, 5.38)
            inner = [(cx + 11 * math.cos(t), cy + 15 * math.sin(t))
                     for t in [5.25 - 3.85 * i / 24 for i in range(25)]]
            outlines = [outer + inner + [outer[0]]]
        elif index == 1:
            outlines = [ellipse(20, 10), ellipse(6, 6)]
        elif index == 2:
            outlines = [ellipse(7, 7, -10), [(cx-3,cy),(cx+19,cy),(cx+19,cy-8)],
                        [(cx+12,cy),(cx+12,cy-6)]]
        else:
            star = [(cx + (17 if i % 2 == 0 else 7) * math.sin(i * math.pi / 5),
                     cy + (17 if i % 2 == 0 else 7) * math.cos(i * math.pi / 5)) for i in range(11)]
            outlines = [star]
        renderer = p.clear_canvas.__globals__["renderer"]
        p.SDL_SetRenderDrawColor(renderer, 231, 193, 122, 255)
        for line in outlines:
            for offset in (0, 1):
                vertices = (p.SDL_Point * len(line))(
                    *(p.SDL_Point(round(px)+offset, 720-round(py)) for px, py in line))
                p.SDL_RenderDrawLines(renderer, vertices, len(vertices))

    def draw_modal(self):
        if self.special != "vault":
            return super().draw_modal()
        x, boxes = self.dial_layout()
        frame(x, 201, 510, 331)
        self.ui.heading.draw(x + 32, 489, "기밀 금고")
        self.ui.small.draw(x + 478, 488, "J 수첩 / Q 닫기", MUTED, "right")
        heading_rule(x + 32, 466, 446)
        self.ui.small.draw(x + 32, 443, "정비함에서 확인한 세 표식을 입력한다.", MUTED)
        for i, (left, bottom, width, height) in enumerate(boxes):
            frame(left, bottom, width, height, (51, 57, 49) if i == self.position else DARK)
            self.draw_symbol(left + 70, bottom + 61, self.entered[i])
            self.ui.small.draw(left + 70, bottom + 21, SYMBOLS[self.entered[i]], LIGHT, "center")
        frame(x + 32, 237, 126, 38)
        self.ui.small.draw(x + 95, 256, "E 봉인 해제", LIGHT, "center")
        self.ui.small.draw(x + 174, 256, self.prompt, MUTED)
        self.ui.small.draw(x + 32, 218, "A/D 자리 선택 · W/S 또는 클릭으로 변경", MUTED)
        return True

    def map_labels(self):
        return {"north-door": "금고", "wall-locker": "사물함", "lockbox": "잠금 수납장"}

    def map_hints(self):
        return {} if self.known else {"uv-mark": "정비함 조사"}
