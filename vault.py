"""Sealed records vault. Documents and the escape key come from different places."""
import random

import pico2d as p

from campaign_clues import SYMBOLS
from campaign_room import CampaignRoom
from ui import DARK, LIGHT, MUTED, frame, panel


LABELS = {
    "uv-mark": ("남서쪽 정비함", "안쪽 조사"),
    "vault-map": ("입구 도면함", "도면 조사"),
    "lockbox": ("잠금 수납장", "출입증 제시"),
    "vault-bonus": ("보존 상자", "보조 기록 조사"),
    "south-passage": ("감시회랑", "남쪽 통로로 돌아가기"),
    "wall-locker": ("벽면 사물함", "숨기"),
    "north-door": ("기밀 금고", "봉인 해제"),
}


class Vault(CampaignRoom):
    def __init__(self, previous):
        super().__init__(previous, "vault", previous.campaign)
        self.code = random.sample(range(len(SYMBOLS)), 3)
        self.known = False
        self.entered = [0, 0, 0]
        self.position = 0
        self.notify("금고와 떨어진 곳에 봉인 단서가 남아 있다.")

    def reenter(self):
        self.stage_complete = self.caught = False
        self.next_room = None
        self.retry()

    def objective(self):
        if self.campaign.documents:
            return "남쪽 통로로 감시회랑 귀환" if self.campaign.key_hint else "북동쪽 수납장에서 근무일지 확인"
        return "북쪽 금고의 봉인 해제" if self.known else "남서쪽 정비함의 UV 단서 확인"

    def interaction_text(self, item):
        if item.name == "north-door" and self.campaign.documents:
            return "기밀 금고", "금고 확인"
        return LABELS[item.name]

    def reveal_mark(self):
        self.known = True
        code = "  ·  ".join(SYMBOLS[i] for i in self.code)
        self.record("vault-seal", "정비함의 봉인 표식", (code, "왼쪽부터 순서대로 금고에 입력한다."))
        self.read("UV로 드러난 표식", code, "왼쪽부터 차례로 금고에 입력한다.", kind="vault-mark")

    def handle_key(self, key):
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
            self.campaign.key_hint = True
            lines = ("비상열쇠는 감시회랑 중앙 서가 하단, 가운데 바닥 틈에 보관한다.",
                     "열쇠로 감시회랑 동쪽 비상문을 열 수 있다.")
            self.record("vault-duty", "경비 근무일지", lines)
            self.read("출입증 확인 · 경비 근무일지", *lines)
        elif name == "vault-bonus":
            self.record("vault-extra", "원본 보존 기록", ("이 원본은 교체된 송금 문서의 작성 일자를 확인해 준다.",))
            self.read("원본 보존 기록", "서류를 교체하기 전의 작성 일자가 남아 있다. 수첩에 기록했다.")
        elif name == "north-door":
            if self.campaign.documents:
                self.read("기밀 금고", "기밀문서는 이미 확보했다.")
            elif not self.known:
                self.read("기밀 금고", "세 자리의 봉인 표식이 필요하다.", "정비함의 단서를 확인하자.")
            else:
                self.open_special("vault", "A/D 자리 선택 · W/S 표식 변경 · E 확인")
        elif name == "south-passage":
            if self.campaign.documents:
                self.complete("gallery-return")
            else:
                self.notify("기밀문서를 확보한 뒤 돌아가자.")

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
            self.uv_on = False
            self.campaign.documents = self.campaign.alarm = True
            self.record("documents", "기밀문서 원본", ("기부금이 흘러간 계좌와 실제 지시자의 서명이 남아 있다.",))
            self.reinforcement()
            self.notify("기밀문서 확보 · 남쪽 통로로 돌아가자.")

    def draw_modal(self):
        if self.special != "vault":
            return super().draw_modal()
        x = 24 if self.reporter.x > 835 else 746
        frame(x, 216, 510, 311)
        self.ui.heading.draw(x + 32, 489, "기밀 금고")
        self.ui.small.draw(x + 478, 488, "J 수첩 / Esc 닫기", MUTED, "right")
        self.ui.small.draw(x + 32, 443, "정비함에서 확인한 세 표식을 입력한다.", MUTED)
        for i, code in enumerate(self.entered):
            left = x + 34 + i * 151
            frame(left, 316, 140, 88, (51, 57, 49) if i == self.position else DARK)
            self.ui.body.draw(left + 70, 360, SYMBOLS[code], LIGHT, "center")
        self.ui.small.draw(x + 32, 265, self.prompt, MUTED)
        return True

    def map_labels(self):
        return {"north-door": "금고", "wall-locker": "사물함", "uv-mark": "정비함",
                "lockbox": "근무일지", "south-passage": "감시회랑"}

    def draw_clear(self):
        frame(335, 235, 610, 247)
        self.ui.heading.draw(640, 425, "기밀문서 확보", align="center")
        self.ui.body.draw(640, 365, "감시회랑으로 돌아간다.", align="center")
        self.ui.small.draw(640, 290, "E  감시회랑 귀환    Esc  타이틀로", MUTED, "center")
