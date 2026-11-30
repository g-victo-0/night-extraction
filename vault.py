"""Sealed records vault. Documents and the escape key come from different places."""
import math
import random

import pico2d as p

from alarm_scene import AlarmScene
from campaign_clues import SYMBOLS
from campaign_room import CampaignRoom
from seal_inspection import SealInspection
from security_camera import SecurityCamera
from ui import DARK, LIGHT, MUTED, frame, heading_rule
from vault_gate import VaultRoom


LABELS = {
    "seal-mark": ("남서쪽 정비함", "안쪽 조사"),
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
    # Mounted east of the safe. It sweeps the approach but leaves the dial itself in a blind spot.
    CAMERA = {"position": [1000, 795], "facing": -110}

    def __init__(self, previous):
        super().__init__(previous, VaultRoom(), previous.campaign)
        self.room.north_door.envelope = self.ui.envelope_image
        self.code = random.sample(range(len(SYMBOLS)), 3)
        self.known = False
        self.seal = SealInspection()
        self.safe_open = False
        self.safe_time = 0.0
        self.collect_when_open = False
        self.entered = [0, 0, 0]
        self.position = 0
        self.intro = None
        camera = self.room.layout.get("camera", self.CAMERA)
        self.camera = SecurityCamera(camera["position"], camera["facing"])
        self.notify("금고와 떨어진 곳에 봉인 단서가 남아 있다. 금고 앞의 감시 카메라를 조심하자.")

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
            if not (self.stage_complete or self.caught):
                self.camera.draw_alarm()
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
        return "북쪽 금고의 봉인 해제" if self.known else "남서쪽 정비함의 봉인표 찾기"

    def interaction_text(self, item):
        if item.name == "north-door" and self.campaign.documents:
            return "기밀 금고", "금고 확인"
        if item.name == "north-door" and self.safe_open:
            return "열린 금고" if self.safe_open else "기밀 금고", "기밀문서 회수"
        return LABELS[item.name]

    def scan_seal(self):
        if self.seal.scan(self.flashlight_on):
            self.known = len(self.seal.found) == len(self.code)
            code = "  ·  ".join(self.seal.labels(self.code))
            self.record("vault-seal", "정비함의 봉인 표식", (code, "왼쪽부터 순서대로 금고에 입력한다."))
            if self.known:
                self.feedback.sound("discovery")

    def handle_key(self, key):
        if self.intro is not None:
            if key == p.SDLK_SPACE:
                remaining = self.intro.DURATION - self.intro.time
                self.intro.update(remaining)
                self.alarm_time += remaining
                self.finish_intro()
            return True
        return super().handle_key(key)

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
        elif name == "seal-mark":
            self.seal.reset_light()
            self.open_special("seal-inspection", "")
            self.feedback.sound("paper")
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
            elif self.safe_open:
                if self.room.north_door.open_amount >= 1:
                    self.take_documents()
                else:
                    self.collect_when_open = True
            elif self.rehearsal:
                self.entered[:] = self.code
                self.open_special("vault", "표식 배치 완료 · E 확인")
            elif not self.known:
                self.read("기밀 금고", "세 자리의 봉인 표식이 필요하다.", "정비함의 단서를 확인하자.")
            else:
                self.open_special("vault", "세 표식의 순서를 맞춘다.")

    def special_key(self, key):
        if self.special == "seal-inspection":
            if key in (p.SDLK_1, p.SDLK_2):
                self.selected_slot = key - p.SDLK_1
            elif key == p.SDLK_r and self.selected_slot == 0:
                self.toggle_flashlight()
            elif key in (p.SDLK_a, p.SDLK_LEFT, p.SDLK_d, p.SDLK_RIGHT):
                self.seal.move(-1 if key in (p.SDLK_a, p.SDLK_LEFT) else 1)
            elif key == p.SDLK_e and self.known:
                self.special = None
            self.scan_seal()
            return
        if self.rehearsal and key != p.SDLK_e:
            return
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
            self.notify("봉인이 풀렸다 · E로 기밀문서 회수")

    def update_guards(self, dt):
        # The camera also runs in rehearsal: guards still cannot catch the reporter there.
        if self.camera.update(dt, self.reporter, self.room):
            self.camera_alarm()
        return super().update_guards(dt)

    def camera_alarm(self):
        position = (self.reporter.x, self.reporter.y)
        self.feedback.sound("alarm")
        self.sound_at, self.noise_time = position, 3
        for guard in self.guards:
            if guard.active:
                guard.hear(position, lure=True)
        self.record("vault-camera", "금고 앞 감시 카메라",
                    ("카메라 시야에 오래 머물면 경보가 울리고 경비가 그 자리로 달려온다.",
                     "시야가 반대쪽으로 돌아간 틈에 지나가자."))
        self.notify("감시 카메라 경보 · 경비가 이쪽으로 온다")

    def floor_effect(self):
        super().floor_effect()
        self.camera.draw_vision(self.room)
        self.camera.draw()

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
        if self.special == "seal-inspection":
            self.seal.light = event.x, 719 - event.y
            self.scan_seal()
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
    def draw_symbol(cx, cy, index, *, shade=(231, 193, 122), light=None):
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
        if light is not None:
            p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
            for line in outlines:
                for (x, y), (end_x, end_y) in zip(line, line[1:]):
                    alpha = light((x + end_x) / 2, (y + end_y) / 2)
                    if alpha:
                        p.SDL_SetRenderDrawColor(renderer, *shade, alpha)
                        for offset in (0, 1):
                            p.SDL_RenderDrawLine(renderer, round(x) + offset, 720 - round(y),
                                                 round(end_x) + offset, 720 - round(end_y))
            p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)
            return
        p.SDL_SetRenderDrawColor(renderer, *shade, 255)
        for line in outlines:
            for offset in (0, 1):
                vertices = (p.SDL_Point * len(line))(
                    *(p.SDL_Point(round(px)+offset, 720-round(py)) for px, py in line))
                p.SDL_RenderDrawLines(renderer, vertices, len(vertices))

    def draw_modal(self):
        if self.special == "seal-inspection":
            self.seal.draw(self.ui, self.code, self.flashlight_on, self.draw_symbol)
            return True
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
        return {} if self.known else {"seal-mark": "정비함 조사"}
