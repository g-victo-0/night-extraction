"""Restoration room: isolate the traps, then rebuild a guard's badge."""
import math

import pico2d as p

from dust_trail import DustTrail
from game import Game
from map_geometry import feet_overlap
from power_trace import PowerTrace
from room import Archive, SCALE
from ui import DARK, GOLD, LIGHT, MUTED, frame, heading_rule, panel
from effects import blackout_lighting, flashlight_beam
from passage_camera import ease
from scene_camera import SceneCamera

NOTES = (
    "차단기의 시작점부터 모든 회색 단자를 지나 도착점에 이을 것.",
    "정비 중에는 함정 전원을 차단하고 퇴실 전까지 복구하지 말 것.",
    "차단 장치는 남서쪽 수납장 안. 이쪽 바닥 통로로 접근한다.",
    "출입증 부품은 입구 오른쪽 수납장과 왼쪽 건조대에 나눠 보관한다.",
)
LABELS = {
    "maintenance-note": ("입구 정비 문서", "정비 기록 읽기"),
    "intake-cabinet": ("입구 수납장", "안쪽 조사"),
    "switch": ("정비 수납장", "수납장 조사"),
    "workbench": ("중앙 작업대", "작업대 조사"),
    "drying-bench": ("왼쪽 건조대", "건조 중인 물건 확인"),
    "conservation-bench": ("오른쪽 보존대", "인계 기록 읽기"),
    "wall-locker": ("벽면 사물함", "숨기"),
    "north-door": ("감시회랑 북문", "리더 확인"),
}
CARD_SLOTS = ((975, 361, 90, 88), (975, 273, 90, 88))
PIECE_SLOTS = ((724, 373, 142, 76), (724, 275, 142, 76))
FRAGMENT_SOURCES = {"intake-cabinet": 0, "drying-bench": 1}
FRAGMENT_CLUES = (
    "입구 오른쪽 수납장에 사진이 붙은 윗조각을 넣어 두었다.",
    "왼쪽 건조대에 바코드가 찍힌 아랫조각을 말려 두었다.",
)


def inside(point, box):
    x, y = point
    left, bottom, width, height = box
    return left <= x < left + width and bottom <= y < bottom + height


class Workshop(Archive):
    def __init__(self):
        super().__init__("restoration")
        self.power = True
        self.pulse = 0.0
        self.dust = DustTrail(self.layout["dust"])
        self.shutdown_progress = 1.0
        switch = next(item for item in self.stations if item.name == "switch")
        self.breaker_position = switch.x, switch.y
        self.nearest_trap = min(self.trap_distance(max(left, min(right, switch.x)),
                                                   max(bottom, min(top, switch.y)))
                                for left, bottom, right, top in self.layout["hazards"])
        self.farthest_trap = max(self.trap_distance(x, y) for left, bottom, right, top in self.layout["hazards"]
                                 for x in (left, right) for y in (bottom, top))

    def trap_distance(self, x, y):
        switch_x, switch_y = self.breaker_position
        return math.hypot(x - switch_x, y - switch_y)

    def trap_light(self, x, y):
        if self.power:
            return 1.0
        # Sweep from the breaker outward, leaving only the dim inactive indicator.
        fraction = (self.trap_distance(x, y) - self.nearest_trap) / (self.farthest_trap - self.nearest_trap)
        return 1 - ease((self.shutdown_progress - .83 * fraction) / .17)

    def trap_at(self, x, y):
        return self.power and any(feet_overlap(x, y, rect) for rect in self.layout["hazards"])

    def draw_atmosphere(self, reporter, guards):
        if not self.power and self.shutdown_progress > 0:
            blackout_lighting(self, self.pulse, reporter, guards, strength=ease(self.shutdown_progress))

    def draw_floor_details(self):
        self.dust.draw()
        for left, bottom, right, top in self.layout["hazards"]:
            x, y, w, h = (left * SCALE, bottom * SCALE, (right - left) * SCALE, (top - bottom) * SCALE)
            panel(x, y, w, h, (18, 24, 24))
            if w < 12 or h < 15:
                panel(x, y, w, h, (76, 126, 112), 180)
                light = self.trap_light((left + right) / 2, (bottom + top) / 2)
                panel(x, y, w, h, (228, 102, 53), 180 * light)
                continue
            count = max(1, round(w / 42))
            cell = w / count
            for i in range(count):
                start = x + cell * i
                panel(start + 1, y + 1, cell - 2, h - 2, (79, 78, 64))
                panel(start + 3, y + 4, cell - 6, h - 7, (20, 25, 24))
                for bar in range(1, 5):
                    rail = start + cell * bar / 5
                    panel(rail, y + 7, 3, h - 14, (68, 72, 64))
                    panel(rail, y + 7, 1, h - 14, (108, 106, 83))
                light = self.trap_light((start + cell / 2) / SCALE, (bottom + top) / 2)
                panel(start + 4, y + 2, 4, 2, (76, 126, 112))
                if light:
                    panel(start + 4, y + 2, 4, 2, (228, 102, 53), 255 * light)
                    panel(start + 3, y + h - 5, cell - 6, 2, (228, 102, 53),
                          light * (150 + 55 * math.sin(self.pulse * 5)))


class Restoration(Game):
    north_destination = "gallery"
    return_destination = "archive-return"
    SHUTDOWN_WAVE = .88
    SHUTDOWN_VIEW = 1.20
    # Watches the conservation bench in the northeast, clear of the north door.
    CAMERA = {"position": [1300, 795], "facing": -100}

    def __init__(self, previous):
        super().__init__(room=Workshop())
        self.progress = previous.progress
        self.run_stats = previous.run_stats
        self.journal = previous.journal
        self.album = previous.album
        entry = ("서고 북문을 지나 복원실에 들어왔다." if previous.rehearsal
                 else "서고에서 확보한 북문 개방표로 복원실에 들어왔다.")
        self.record("restoration-entry", "복원실 진입",
                    (entry,
                     "감시회랑으로 가려면 경비 출입증과 안전한 통로가 필요하다."))
        self.fragments = set()
        self.fitted = set()
        self.switch_known = False
        self.circuit = PowerTrace()
        self.circuit_open = False
        self.shutdown_time = None
        self.shutdown_camera = SceneCamera()
        self.assembly_open = False
        self.dragged = None
        self.pointer = (0, 0)
        self.notice = ""
        self.notify("남쪽 통로로 들어왔다. 왼쪽의 정비 문서를 살펴보자.")

    @property
    def modal_open(self):
        return super().modal_open or self.circuit_open or self.assembly_open or self.shutdown_time is not None

    @property
    def badge(self):
        return self.progress.guard_badge

    def close_panels(self):
        super().close_panels()
        self.finish_shutdown()
        self.circuit_open = False
        self.circuit.cursor = None
        self.assembly_open = False
        self.dragged = None

    def retry(self):
        super().retry()
        self.room.dust.reset()
        self.notify("복원실 입구로 돌아왔다. 조사한 내용은 남아 있다.")

    def objective(self):
        if self.room.north_gate_open or self.rehearsal:
            return "북문으로 감시회랑 진입"
        if not self.switch_known:
            return "입구 정비 문서 조사"
        if self.room.power:
            return "남서쪽 정비 수납장에서 전원 차단"
        if len(self.fragments) < 2:
            location = "입구 오른쪽 수납장" if 0 not in self.fragments else "왼쪽 건조대"
            return f"{location} 조사 · 출입증 {len(self.fragments)}/2"
        if not self.badge:
            return "중앙 작업대에서 출입증 조립"
        return "북문에서 출입증 제시"

    def interaction_text(self, item):
        title, label = LABELS[item.name]
        if item.name == "switch" and self.switch_known:
            label = "회로 연결" if self.room.power else "차단 상태 확인"
        if item.name == "north-door":
            if self.rehearsal:
                label = "문 열기"
            elif self.badge:
                label = "출입증 제시"
        if item.name in FRAGMENT_SOURCES and FRAGMENT_SOURCES[item.name] in self.fragments:
            label = "보관 기록 다시 보기"
        if item.name == "workbench" and len(self.fragments) == 2 and not self.badge:
            label = "출입증 조립"
        return title, label

    def obtain(self, index):
        half = "위쪽" if index == 0 else "아래쪽"
        title = f"출입증 {half} 조각"
        if index in self.fragments:
            self.read(title, "이미 회수했다.", FRAGMENT_CLUES[index])
            return
        self.fragments.add(index)
        next_step = ("두 조각을 모았다. 중앙 작업대에서 출입증을 조립하자."
                     if len(self.fragments) == 2 else FRAGMENT_CLUES[1 - index])
        self.record(f"badge-{index}", title, (FRAGMENT_CLUES[index], "중앙 작업대의 틀에 끼운다."))
        discovery = ("수납장 봉투에서 사진이 붙은 조각을 찾았다." if index == 0
                     else "건조대의 압지 아래에서 바코드 조각을 찾았다.")
        self.read(title, discovery, next_step)

    def fit_piece(self, index):
        if not self.assembly_open or index not in self.fragments - self.fitted:
            return
        self.fitted.add(index)
        if len(self.fitted) == 2:
            self.progress.guard_badge = True
            self.record("guard-badge", "경비 출입증", ("중앙 작업대에서 조립했다. 북문 리더에 제시한다.",))

    def investigate(self):
        item = self.room.interaction(self.reporter)
        if item is None:
            return
        if item.name == "maintenance-note":
            self.switch_known = self.room.map_collected = True
            self.record("maintenance", "복원실 정비 문서", NOTES)
            self.read("복원실 정비 문서", "정비 기록과 복원실 도면을 발견했다. Caps Lock으로 도면을 펼친다.", *NOTES)
        elif item.name in FRAGMENT_SOURCES:
            self.obtain(FRAGMENT_SOURCES[item.name])
        elif item.name == "conservation-bench":
            self.record("badge-transfer", "보존대 인계 기록", FRAGMENT_CLUES)
            self.read("보존대 인계 기록", *FRAGMENT_CLUES, "회수 후 중앙 작업대에서 조립할 것.")
        elif item.name == "workbench":
            if self.rehearsal:
                self.fragments.update((0, 1))
                self.assembly_open = True
                self.reporter.stop()
                for index in (0, 1):
                    self.fit_piece(index)
            elif self.badge:
                self.read("중앙 작업대", "출입증 조립을 마쳤다. 북문 리더에 제시하자.")
            elif len(self.fragments) < 2:
                clues = [clue for i, clue in enumerate(FRAGMENT_CLUES) if i not in self.fragments]
                self.read("중앙 작업대", "출입증의 위아래 조각을 맞추는 틀이 놓여 있다.", *clues)
            else:
                self.reporter.stop()
                self.assembly_open = True
        elif item.name == "switch":
            if self.rehearsal and self.room.power:
                self.reporter.stop()
                self.circuit_open = True
                self.circuit.path[:] = self.circuit.REHEARSAL_PATH
                self.circuit.cursor = None
                self.circuit.status = "회로 연결 완료 · E 확인"
            elif not self.switch_known and self.room.power:
                self.read("정비 수납장", "정비 표시가 붙은 잠긴 수납장이다.", "입구에 정비 기록이 있을 것 같다.")
            elif not self.room.power:
                self.notify("복원실 함정 전원은 차단된 상태다.")
            else:
                self.reporter.stop()
                self.circuit_open = True
        elif item.name == "wall-locker":
            self.hide_in_locker()
        elif item.name == "north-door":
            if self.rehearsal or (self.badge and not self.room.power):
                self.complete(self.north_destination)
            else:
                self.read("감시회랑 북문", "완성한 경비 출입증이 필요하다." if not self.badge else
                          "함정 전원을 차단한 상태에서 진입해야 한다.")

    def finish_circuit(self):
        if not (self.circuit_open and self.circuit.solved and self.room.power):
            return
        self.circuit.cursor = None
        self.room.power = False
        self.room.shutdown_progress = 0.0
        self.shutdown_time = 0.0
        self.reporter.stop()
        self.feedback.sound("switch")
        self.notify("전원 차단 · 복원실 함정이 모두 꺼졌다.")
        self.record("workshop-power", "복원실 전원 차단", ("우회 회로를 연결해 이 방의 함정을 차단했다.",))

    def finish_shutdown(self):
        if self.shutdown_time is not None:
            self.shutdown_time = None
            self.circuit_open = False
            self.room.shutdown_progress = 1.0
        self.shutdown_camera.close()

    def handle_key(self, key):
        if self.shutdown_time is not None:
            if key in (p.SDLK_SPACE, p.SDLK_ESCAPE):
                self.finish_shutdown()
            return True
        if self.assembly_open:
            if key == p.SDLK_ESCAPE or (key == p.SDLK_e and self.badge):
                self.assembly_open = False
                self.dragged = None
            elif key == p.SDLK_e and self.dragged is None:
                remaining = self.fragments - self.fitted
                if remaining:
                    self.fit_piece(min(remaining))
            return True
        if self.circuit_open:
            if key == p.SDLK_ESCAPE:
                self.circuit_open = False
                self.circuit.cursor = None
            elif self.rehearsal and self.circuit.solved:
                if key == p.SDLK_e:
                    self.finish_circuit()
                    self.circuit_open = False
            else:
                self.circuit.key(key)
                self.finish_circuit()
            return True
        if key in (p.SDLK_TAB, p.SDLK_ESCAPE):
            self.dragged = None
        if self.stage_complete:
            return key != p.SDLK_ESCAPE
        return super().handle_key(key)

    def handle_pointer(self, event):
        if self.shutdown_time is not None:
            return
        if self.handle_bag_click(event):
            return
        if self.circuit_open:
            if self.rehearsal and self.circuit.solved:
                return
            self.circuit.pointer(event)
            self.finish_circuit()
            return
        point = event.x, 719 - event.y
        self.pointer = point
        if event.type == p.SDL_MOUSEMOTION:
            return
        if event.button != p.SDL_BUTTON_LEFT:
            return
        if not self.assembly_open:
            return
        if event.type == p.SDL_MOUSEBUTTONDOWN:
            self.dragged = next((i for i, box in enumerate(PIECE_SLOTS)
                                 if inside(point, box) and i in self.fragments - self.fitted), None)
        elif self.dragged is not None:
            if inside(point, CARD_SLOTS[self.dragged]):
                self.fit_piece(self.dragged)
            self.dragged = None

    def update(self, dt, horizontal, vertical):
        if self.shutdown_time is not None:
            self.shutdown_time += dt
            room_time = self.shutdown_time - self.circuit.COMPLETION_HOLD
            if room_time >= 0:
                self.circuit_open = False
                self.room.shutdown_progress = min(1, room_time / self.SHUTDOWN_WAVE)
            if room_time >= self.SHUTDOWN_VIEW:
                self.finish_shutdown()
            return
        self.room.pulse += dt
        before = self.reporter.x, self.reporter.y
        super().update(dt, horizontal, vertical)
        self.room.dust.advance(dt, before, (self.reporter.x, self.reporter.y))
        if not (self.rehearsal or self.caught or self.stage_complete or self.reporter.hidden):
            if self.room.trap_at(self.reporter.x, self.reporter.y):
                self.notice = "함정이 작동했다"
                self.fail(self.notice)
            else:
                self.notice = ""

    def update_guards(self, dt):
        self.room.dust.update_guard(self.guard, self.room)
        return super().update_guards(dt)

    def photo_subjects(self):
        return {"switch": "circuit"} if not self.room.power else {}

    def map_labels(self):
        return {"north-door": "북문", "wall-locker": "사물함",
                "switch": "차단기", "workbench": "조립 작업대"}

    def map_hints(self):
        return {"intake-cabinet": "입구 수납장 점검"} if 0 not in self.fragments else {}

    def draw_piece(self, x, y, width, height, index):
        panel(x, y, width, height, (184, 176, 144))
        panel(x + 3, y + 3, width - 6, height - 6, (45, 63, 60))
        if index == 0:
            panel(x + width / 2 - 14, y + height - 13, 28, 4, (185, 171, 131))
            panel(x + 12, y + 12, 22, 27, (129, 154, 136))
            self.ui.small.draw(x + width - 13, y + 25, "경비", LIGHT, "right")
        else:
            panel(x + 12, y + 19, width - 24, 13, (173, 166, 134))
            for i in range(5):
                panel(x + 16 + i * 8, y + 20, 2 + i % 2, 11, DARK)

    def draw_assembly(self):
        frame(152, 105, 976, 510)
        self.ui.heading.draw(186, 568, "중앙 작업대")
        self.ui.small.draw(1094, 570, "Q 닫기", MUTED, "right")
        heading_rule(186, 547, 908)
        self.ui.body.draw(187, 511, "출입증 복원")
        self.ui.small.draw(187, 452, "사진이 붙은 조각은 위쪽 칸에 놓는다.", MUTED)
        self.ui.small.draw(187, 417, "바코드가 찍힌 조각은 아래쪽 칸에 놓는다.", MUTED)
        self.ui.small.draw(187, 350, "마우스로 끌어 놓거나 E를 눌러 끼운다.", LIGHT)
        panel(671, 232, 1, 289, GOLD)
        self.ui.body.draw(724, 521, "경비 출입증")
        self.ui.small.draw(724, 479, "북문 리더에 제시한다." if self.badge else "조각을 끼울 틀", MUTED)
        if self.badge:
            frame(975, 273, 90, 176, (45, 63, 60))
            panel(1006, 428, 28, 4, GOLD)
            panel(997, 363, 46, 42, (129, 154, 136))
            self.ui.small.draw(1020, 334, "경비", LIGHT, "center")
            panel(991, 299, 58, 15, (173, 166, 134))
            for i in range(9):
                panel(996 + i * 5, 300, 2 + i % 2, 13, DARK)
        else:
            for i, box in enumerate(CARD_SLOTS):
                x, y, w, h = box
                frame(*box, (30, 43, 44))
                if i in self.fitted:
                    self.draw_piece(x + 2, y + 1, w - 4, h - 2, i)
                else:
                    self.ui.small.draw(x + w / 2, y + h / 2, ("위쪽", "아래쪽")[i], MUTED, "center")
        for i, box in enumerate(PIECE_SLOTS):
            x, y, w, h = box
            if i in self.fragments - self.fitted and i != self.dragged:
                self.draw_piece(x, y, w, h, i)
        self.ui.small.draw(724, 227, "출입증 조립 완료" if self.badge else f"조립한 조각  {len(self.fitted)} / 2",
                           LIGHT if self.badge else MUTED)
        if self.badge:
            self.ui.small.draw(187, 155, "E  작업대 닫기", LIGHT)
        if self.dragged is not None:
            self.draw_piece(self.pointer[0] - 56, self.pointer[1] - 32, 112, 64, self.dragged)

    def draw_modal(self):
        if self.shutdown_time is not None:
            self.circuit.draw(self.ui, surge=self.shutdown_time / self.circuit.COMPLETION_HOLD)
            return True
        if self.circuit_open:
            self.circuit.draw(self.ui)
            return True
        if self.assembly_open:
            self.draw_assembly()
            return True
        return False

    def draw(self):
        if self.shutdown_time is None or self.shutdown_time < self.circuit.COMPLETION_HOLD:
            super().draw()
            return
        time = self.shutdown_time - self.circuit.COMPLETION_HOLD
        focus = ease(time / .36) * (1 - ease((time - .83) / .37))
        switch_x, switch_y = self.room.breaker_position
        x = 640 + (switch_x * SCALE - 640) * focus * .42
        y = 360 + (280 - switch_y * SCALE) * focus
        beam = flashlight_beam if self.flashlight_on else None
        self.shutdown_camera.draw(lambda: self.room.draw(self.reporter, *self.guards, flashlight=beam,
                                                        floor_overlay=self.draw_floor),
                                  1 + .10 * focus, x, y)
        self.ui.small.draw(1248, 28, "Space 건너뛰기", MUTED, "right")

    def draw_caught(self):
        self.ui.caught(self.notice or "경비에게 발각됐다")
