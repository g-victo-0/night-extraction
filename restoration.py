"""Restoration room: isolate the traps, then rebuild a guard's badge."""
import math

import pico2d as p

from game import Game
from map_geometry import feet_overlap
from room import Archive, SCALE
from ui import DARK, GOLD, LIGHT, MUTED, frame, panel

SYMBOLS = ("원", "삼각", "사각")
NOTES = (
    "왼쪽은 꼭짓점이 셋인 표시, 오른쪽은 모서리가 없는 표시.",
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

    def draw_background(self):
        super().draw_background()
        # Keep the doorway posts and continue the room's floor through the opening.
        left, bottom, width, height = 778, 148, 116, 79
        self.image.clip_draw(left, 246, width, height,
                             (left + width / 2) * SCALE, (bottom + height / 2) * SCALE,
                             width * SCALE, height * SCALE)

    def trap_at(self, x, y):
        return self.power and any(feet_overlap(x, y, rect) for rect in self.layout["hazards"])

    def draw_floor(self):
        super().draw_floor()
        for left, bottom, right, top in self.layout["hazards"]:
            x, y, w, h = (left * SCALE, bottom * SCALE, (right - left) * SCALE, (top - bottom) * SCALE)
            light = (228, 102, 53) if self.power else (76, 126, 112)
            panel(x, y, w, h, (18, 24, 24))
            if w < 12 or h < 15:
                panel(x, y, w, h, light, 180)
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
                panel(start + 4, y + 2, 4, 2, light)
                if self.power:
                    panel(start + 3, y + h - 5, cell - 6, 2, light, 150 + 55 * math.sin(self.pulse * 5))


class Restoration(Game):
    def __init__(self, previous):
        super().__init__(room=Workshop())
        self.progress = previous.progress
        self.run_stats = previous.run_stats
        self.journal = previous.journal
        self.record("restoration-entry", "복원실 진입",
                    ("서고에서 확보한 북문 개방표로 복원실에 들어왔다.",
                     "감시회랑으로 가려면 경비 출입증과 안전한 통로가 필요하다."))
        self.fragments = set()
        self.fitted = set()
        self.badge = False
        self.switch_known = False
        self.cover_open = False
        self.dials = [0, 0]
        self.dial_index = 0
        self.dial_open = False
        self.assembly_open = False
        self.dial_message = ""
        self.dragged = None
        self.pointer = (0, 0)
        self.notice = ""
        self.notify("남쪽 통로로 들어왔다. 왼쪽의 정비 문서를 살펴보자.")

    @property
    def modal_open(self):
        return super().modal_open or self.dial_open or self.assembly_open

    def close_panels(self):
        super().close_panels()
        self.dial_open = False
        self.assembly_open = False
        self.dragged = None

    def retry(self):
        super().retry()
        self.notify("복원실 입구로 돌아왔다. 조사한 내용은 남아 있다.")

    def objective(self):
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
        if item.name == "switch" and self.cover_open and self.room.power:
            label = "함정 전원 차단"
        if item.name == "north-door" and self.badge:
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
            self.badge = True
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
            if self.badge:
                self.read("중앙 작업대", "출입증 조립을 마쳤다. 북문 리더에 제시하자.")
            elif len(self.fragments) < 2:
                clues = [clue for i, clue in enumerate(FRAGMENT_CLUES) if i not in self.fragments]
                self.read("중앙 작업대", "출입증의 위아래 조각을 맞추는 틀이 놓여 있다.", *clues)
            else:
                self.reporter.stop()
                self.assembly_open = True
        elif item.name == "switch":
            if not self.switch_known:
                self.read("정비 수납장", "정비 표시가 붙은 잠긴 수납장이다.", "입구에 정비 기록이 있을 것 같다.")
            elif not self.room.power:
                self.notify("복원실 함정 전원은 차단된 상태다.")
            elif self.cover_open:
                self.room.power = False
                self.notify("전원 차단 · 복원실 함정이 모두 꺼졌다.")
                self.record("workshop-power", "함정 전원 차단", ("이번 판 동안 복원실 함정이 꺼진다.",))
            else:
                self.reporter.stop()
                self.dial_message = "정비 문서에 적힌 두 표식을 맞춘다."
                self.dial_open = True
        elif item.name == "wall-locker":
            self.hide_in_locker()
        elif item.name == "north-door":
            if self.badge and not self.room.power:
                self.stage_complete = True
                self.reporter.stop()
                self.uv_on = False
            else:
                self.read("감시회랑 북문", "완성한 경비 출입증이 필요하다." if not self.badge else
                          "함정 전원을 차단한 상태에서 진입해야 한다.")

    def check_dials(self):
        if self.dials == [1, 0]:
            self.dial_open = False
            self.cover_open = True
            self.notify("덮개를 열었다. E로 차단기를 내린다.")
        else:
            self.dial_message = "잠금이 풀리지 않는다. 정비 기록을 확인하자."

    def handle_key(self, key):
        if self.assembly_open:
            if key == p.SDLK_ESCAPE or (key == p.SDLK_e and self.badge):
                self.assembly_open = False
                self.dragged = None
            elif key == p.SDLK_e and self.dragged is None:
                remaining = self.fragments - self.fitted
                if remaining:
                    self.fit_piece(min(remaining))
            return True
        if self.dial_open:
            if key == p.SDLK_ESCAPE:
                self.dial_open = False
            elif key in (p.SDLK_a, p.SDLK_LEFT, p.SDLK_d, p.SDLK_RIGHT):
                self.dial_index = 1 - self.dial_index
            elif key in (p.SDLK_w, p.SDLK_UP, p.SDLK_s, p.SDLK_DOWN):
                self.dials[self.dial_index] = (self.dials[self.dial_index] + 1) % len(SYMBOLS)
            elif key == p.SDLK_e:
                self.check_dials()
            return True
        if key in (p.SDLK_TAB, p.SDLK_ESCAPE):
            self.dragged = None
        if self.stage_complete:
            return key != p.SDLK_ESCAPE
        return super().handle_key(key)

    def handle_pointer(self, event):
        point = event.x, 719 - event.y
        self.pointer = point
        if event.type == p.SDL_MOUSEMOTION:
            return
        if event.button != p.SDL_BUTTON_LEFT:
            return
        if self.dial_open and event.type == p.SDL_MOUSEBUTTONDOWN:
            x = self.panel_x(440)
            for i in range(2):
                if inside(point, (x + 34 + 190 * i, 327, 176, 88)):
                    self.dial_index = i
                    self.dials[i] = (self.dials[i] + 1) % len(SYMBOLS)
            if inside(point, (x + 34, 241, 174, 40)):
                self.check_dials()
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

    def panel_x(self, width):
        return 24 if self.reporter.x > 835 else 1256 - width

    def update(self, dt, horizontal, vertical):
        self.room.pulse += dt
        super().update(dt, horizontal, vertical)
        if not self.caught and not self.stage_complete and not self.reporter.hidden:
            if self.room.trap_at(self.reporter.x, self.reporter.y):
                self.caught = True
                self.close_panels()
                self.uv_on = False
                self.reporter.stop()
                self.notice = "함정이 작동했다"
            else:
                self.notice = ""

    def draw_map(self):
        frame(208, 75, 864, 570)
        self.ui.heading.draw(242, 610, "복원실 도면")
        self.ui.small.draw(1036, 610, "Caps Lock / Esc 닫기", align="right")
        x, y, width = 260, 136, 760
        scale = width / 1672
        self.room.draw_overview(x, y, width)
        for l, b, r, t in self.room.layout["hazards"]:
            panel(x + l * scale, y + b * scale, (r-l) * scale, (t-b) * scale,
                  (224, 93, 61) if self.room.power else (89, 179, 148), 195)
        labels = {"switch": "차단기", "workbench": "조립 작업대"}
        if 0 not in self.fragments:
            labels["intake-cabinet"] = "입구 수납장"
        if 1 not in self.fragments:
            labels["drying-bench"] = "건조대"
        for item in self.room.targets:
            if item.name in labels:
                self.ui.map_label(x + item.x * scale, y + (item.y + 34) * scale, labels[item.name])
        self.ui.map_label(x + self.room.spawn[0] * scale, y + 32, "서고에서 온 길")
        panel(x + self.reporter.x * scale - 4, y + self.reporter.y * scale - 4, 8, 8, (245, 207, 123))
        self.ui.small.draw(244, 108, "붉은 띠: 작동 중인 함정" if self.room.power else "녹색 띠: 차단된 함정", MUTED)
        self.ui.small.draw(1036, 108, "금색 표시: 내 위치", align="right")

    def draw_dials(self):
        x = self.panel_x(440)
        frame(x, 207, 440, 313)
        self.ui.heading.draw(x + 32, 480, "차단기 덮개")
        self.ui.small.draw(x + 405, 479, "Esc 닫기", MUTED, "right")
        for i in range(2):
            left = x + 34 + 190 * i
            frame(left, 327, 176, 88, (49, 55, 47) if i == self.dial_index else DARK)
            self.ui.small.draw(left + 88, 392, "왼쪽" if i == 0 else "오른쪽", MUTED, "center")
            self.draw_symbol(left + 88, 355, self.dials[i])
        self.ui.small.draw(x + 34, 305, self.dial_message)
        frame(x + 34, 241, 174, 40)
        self.ui.small.draw(x + 121, 262, "E / 클릭 확인", LIGHT, "center")
        self.ui.small.draw(x + 34, 224, "클릭 또는 A/D 선택 · W/S 돌리기", MUTED)

    def draw_symbol(self, x, y, index):
        if index == 0:
            points = [(x + 13 * math.cos(i * math.tau / 20), y + 13 * math.sin(i * math.tau / 20))
                      for i in range(21)]
        elif index == 1:
            points = [(x, y + 14), (x - 14, y - 11), (x + 14, y - 11), (x, y + 14)]
        else:
            points = [(x - 12, y - 12), (x - 12, y + 12), (x + 12, y + 12),
                      (x + 12, y - 12), (x - 12, y - 12)]
        renderer = p.clear_canvas.__globals__["renderer"]
        p.SDL_SetRenderDrawColor(renderer, *LIGHT, 255)
        for offset in (0, 1):
            vertices = (p.SDL_Point * len(points))(
                *(p.SDL_Point(round(px) + offset, 720 - round(py)) for px, py in points))
            p.SDL_RenderDrawLines(renderer, vertices, len(vertices))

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
        self.ui.small.draw(1094, 570, "Esc 닫기", MUTED, "right")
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
        if self.dial_open:
            self.draw_dials()
            return True
        if self.assembly_open:
            self.draw_assembly()
            return True
        return False

    def draw(self, show_guard_status=True):
        super().draw(show_guard_status)
        if self.modal_open or self.caught or self.stage_complete or self.reporter.hidden:
            return
        if (self.toast_time <= 0 and self.reporter.y < 215
                and abs(self.reporter.x - self.room.spawn[0]) < 100):
            self.ui.map_label(self.room.spawn[0] * SCALE, 30, "서고에서 온 통로")
        hints = {"maintenance-note": "정비 문서"} if not self.switch_known else {}
        if self.switch_known:
            if self.room.power:
                hints["switch"] = "차단기"
            for source, index in FRAGMENT_SOURCES.items():
                if index not in self.fragments:
                    hints[source] = "조사"
            if len(self.fragments) == 2 and not self.badge:
                hints["workbench"] = "출입증 조립"
        for item in self.room.targets:
            if (item.name in hints and item.name != self.focus_name
                    and math.dist((item.x, item.y), (self.reporter.x, self.reporter.y)) < 260):
                self.ui.map_label(item.x * SCALE, (item.y + item.height + 16) * SCALE, hints[item.name])

    def draw_caught(self):
        self.ui.caught(self.notice or "경비에게 발각됐다")

    def draw_clear(self):
        frame(300, 223, 680, 274)
        self.ui.heading.draw(640, 431, "복원실을 통과했다", align="center")
        self.ui.body.draw(640, 370, "출입증 확인 · 감시회랑 북문 개방", align="center")
        self.ui.small.draw(640, 322, "북문 너머로 감시회랑이 이어진다.", MUTED, "center")
        self.ui.small.draw(640, 266, "E  감시회랑 진입     Esc  타이틀로", MUTED, "center")
