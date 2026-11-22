"""Follow-up investigation reached through the main campaign."""
import math
import random
import copy
from ctypes import byref, c_uint8

import pico2d as p

from gallery import Gallery
from direction import facing_for
from game import Game
from room import ASSETS, SCALE, InteractionPoint
from second_case import DEADLINE, TRANSFERS, SecondCase
from operation_scene import OperationScene
from effects import blackout_lighting
from ui import LIGHT, MUTED, frame, panel


class SecondRoom(Gallery):
    north_destination = return_destination = None
    CLUES = {"shift-log": "time", "door-log": "door"}
    STASHES = ("star-drawer", "gallery-map", "supplies")
    LABELS = {
        "shift-log": ("교대 메모", "회수 시각 조사"),
        "door-log": ("문 개폐 기록", "사용한 문 조사"),
        "seal-copy": ("승인 기록", "지시자 서명 확보"),
        "shipment-ledger": ("문서 회수 기록", "기록 대조"),
        "star-drawer": ("북동 보관함", "확인"),
        "gallery-map": ("남서 보관함", "확인"),
        "supplies": ("남동 보관함", "확인"),
        "emergency-key": ("폐기 전 남은 사본", "사본 확보"),
        "bell": ("호출종", "경비 유인"),
        "wall-locker": ("벽면 사물함", "숨기"),
        "escape-door": ("동쪽 출구", "경비 통과 후 탈출"),
        "south-passage": ("남쪽 정비 통로", "조용히 탈출"),
        "junction-box": ("정비 전원함", "조명 전원 차단 / 복구"),
    }

    def __init__(self, seed=None, target=None, *, previous=None):
        super().__init__(Game(seed=seed))
        if previous is not None:
            self.progress, self.journal, self.run_stats = previous.progress, previous.journal, previous.run_stats
            self.rehearsal = previous.rehearsal
            self.flashlight_on = previous.flashlight_on
            self.selected_slot = previous.selected_slot
        self.case2 = SecondCase(random.Random(seed).randrange(len(TRANSFERS))
                                if target is None else target)
        self.room.name = "감시회랑 · 증거 회수"
        self.room.map_collected = True
        self.choice = 0
        self.result = None
        self.echo_on = False
        self.echo_time = 0.0
        self.operation_scene = None
        self.arrival_pending = True
        self.blackout = False
        self.light_time = 0.0
        self.inspecting = False
        self.inspection_time = 0.0
        self.discovered = False
        self.original_stash = self.STASHES[self.case2.target]
        stash = self.targets[self.original_stash]
        self.inspection_position = (stash.x, stash.y - 46)
        self.recovery_ordered = False
        self.recovery_warning = False
        self.theft_grace = 0.0
        self.guard_trail = [(self.guard.x, self.guard.y)]
        self.room.draw_atmosphere = self.draw_atmosphere
        power_box = InteractionPoint("junction-box", 220, 552, 58, 60,
                                     p.load_image(str(ASSETS / "props/restoration-switch-cabinet.png")))
        self.room.stations.append(power_box)
        self.room.targets.append(power_box)
        self.targets[power_box.name] = power_box
        self.room.targets.append(self.room.south_passage)
        self.targets["south-passage"] = self.room.south_passage
        for item in self.room.targets:
            item.enabled = item.name in self.LABELS
        self.read("후속 취재 · 증거 회수", "경비가 증거를 회수하기 전에 원본을 확보해야 한다.",
                  "교대 메모와 문 개폐 기록을 대조하면 원본의 보관함을 알 수 있다.",
                  "정전으로 시간을 벌고, 문서를 챙긴 뒤에는 확인하러 오는 경비를 피한다.",
                  "원본을 놓쳐도 중앙 서가 하단의 사본으로 탈출할 수 있다.")

    @property
    def modal_open(self):
        return bool(super().modal_open or getattr(self, "operation_scene", None))

    def close_operation(self):
        if self.operation_scene is not None:
            self.operation_scene.close()
            self.operation_scene = None

    def start_operation(self, kind, position):
        self.close_operation()
        self.reporter.stop()
        self.operation_scene = OperationScene(kind, position)

    def handle_key(self, key):
        if self.operation_scene is not None:
            if key == p.SDLK_SPACE:
                self.close_operation()
            return True
        if key == p.SDLK_t and not (self.modal_open or self.stage_complete or self.caught):
            self.echo_on = not self.echo_on
            self.echo_time = 0.0
            return True
        return super().handle_key(key)

    def interaction_text(self, item):
        return self.LABELS[item.name]

    def objective(self):
        case = self.case2
        if {"original", "copy"} & case.evidence:
            if self.discovered:
                return "도난 발각 · 출구로 이동"
            if "original" in case.evidence:
                return "원본 확보 · 경비가 발견하기 전에 탈출"
            return "사본 확보 · 서명을 찾거나 출구로 이동"
        if not case.original_available:
            return "경비가 원본 회수 · 중앙 서가 하단에서 사본 확보"
        if self.recovery_ordered:
            return "경비가 회수하러 이동 중 · 먼저 원본을 확보하자"
        if case.identified:
            return f"원본 위치 · {self.LABELS[self.original_stash][0]}"
        return f"경비 회수 지시까지 {max(0, math.ceil(DEADLINE-case.elapsed))}초 · 기록 조사"

    def investigate(self):
        if self.operation_scene is not None:
            return
        item = self.room.interaction(self.reporter)
        if item is None:
            return
        key = item.name
        case = self.case2
        if key in self.CLUES:
            clue = self.CLUES[key]
            line = case.clue(clue)
            case.clues.add(clue)
            self.record(f"transfer-{clue}", self.LABELS[key][0], (line,))
            self.read(self.LABELS[key][0], line)
        elif key == "shipment-ledger":
            self.choice = 0
            self.open_special("transfer", "교대 메모와 문 개폐 기록을 대조한다.")
        elif key == "seal-copy":
            case.evidence.add("signature")
            self.record("case2-signature", "지시자 서명", ("원본의 반출을 승인한 별도 결재 기록이다.",))
            self.read("지시자 서명 확보", "반출 증거와 함께 기사에 사용할 수 있다.")
        elif key == "emergency-key":
            case.evidence.add("copy")
            self.notify("반출 사본 확보")
        elif key == "junction-box":
            self.blackout = not self.blackout
            if self.blackout:
                self.start_operation("blackout", (item.x, item.y))
                self.notify("정전 · 경비 시야 축소 / 문서 회수 지연")
            else:
                self.notify("조명 전원 복구")
        elif key in self.STASHES:
            if "original" in case.evidence and key == self.original_stash:
                self.notify("원본은 이미 확보했다.")
            elif key != self.original_stash:
                self.notify("이 보관함에는 원본이 없다.")
                self.noise((self.reporter.x, self.reporter.y))
            elif not case.original_available:
                self.notify("경비가 원본을 회수했다. 중앙 서가 하단에서 사본을 찾자.")
            else:
                case.evidence.add("original")
                self.theft_grace = 0.0 if self.recovery_ordered else 8.0
                self.record("case2-original", "원본 장부 확보", ("빈 보관함을 확인한 경비가 수색을 시작할 것이다.",))
                self.notify("원본 확보 · 경비가 접근 중이다. 자리를 벗어나자!" if self.recovery_ordered
                            else "원본 확보 · 8초 뒤 경비가 확인하러 온다. 자리를 벗어나자!")
        elif key == "wall-locker":
            self.hide_in_locker()
        elif key == "bell":
            super().investigate()
        elif key in ("escape-door", "south-passage"):
            self.try_escape(key)

    def try_escape(self, key):
        case = self.case2
        if not {"original", "copy"} & case.evidence:
            self.notify("원본이나 사본을 확보해야 한다.")
        elif key == "south-passage" and not case.identified:
            self.notify("문서 회수 기록을 대조해 정비 통로 통과 기록을 확인하자.")
        elif key == "escape-door" and case.checkpoint_wait is None:
            case.checkpoint_wait = 4.0
            self.reinforcement()
            self.reserve.investigate_sound((1506, 470), lure=True)
            self.read("동쪽 검문", "출입 기록이 남아 경비가 온다.",
                      "문은 4초 뒤 열린다. 경비를 피해 다시 문 앞에서 E를 누른다.")
        elif key == "escape-door" and case.checkpoint_wait > 0:
            self.notify(f"문 개방까지 {math.ceil(case.checkpoint_wait)}초")
        else:
            self.result = (case.headline, self.LABELS[key][0])
            self.complete("ending")

    def special_key(self, key):
        if self.special != "transfer":
            return
        if key in (p.SDLK_w, p.SDLK_UP, p.SDLK_s, p.SDLK_DOWN):
            self.choice = (self.choice + (-1 if key in (p.SDLK_w, p.SDLK_UP) else 1)) % len(TRANSFERS)
        elif key == p.SDLK_e:
            if self.case2.submit(self.choice):
                self.special = None
                label = self.LABELS[self.original_stash][0]
                self.record("case2-deduction", "보관함 확인", (label, "남쪽 정비 통로를 사용할 수 있다."))
                self.read("보관함 확인", f"원본 보관함은 {label}이다.", "남쪽 정비 통로도 이용할 수 있다.")
            elif len(self.case2.clues) < 2:
                self.prompt = "교대 메모와 문 개폐 기록을 모두 조사하자."
            else:
                self.prompt = "시각과 출입문이 모두 일치하는 행을 고르자."

    def update(self, dt, horizontal, vertical):
        if self.operation_scene is not None:
            self.light_time += dt
            if self.operation_scene.update(dt):
                self.close_operation()
            return
        if self.result is None and not self.caught:
            if not self.modal_open:
                if self.arrival_pending:
                    self.arrival_pending = False
                    self.start_operation("arrival", (self.guard.x, self.guard.y))
                    return
                self.light_time += dt
                self.echo_time += dt
                if self.case2.checkpoint_wait is not None:
                    self.case2.checkpoint_wait = max(0, self.case2.checkpoint_wait - dt)
                self.case2.elapsed += dt * (.72 if self.blackout else 1.0)
                if self.theft_grace > 0:
                    self.theft_grace = max(0, self.theft_grace - dt)
                if not self.recovery_warning and not self.recovery_ordered and self.case2.elapsed >= DEADLINE - 20:
                    self.recovery_warning = True
                    self.notify("경비 무전: 20초 뒤 문서 회수. 원본을 확보하자.")
                if not self.recovery_ordered and (
                        "original" in self.case2.evidence and self.theft_grace == 0
                        or self.case2.elapsed >= DEADLINE):
                    self.order_recovery()
            super().update(dt, horizontal, vertical)
            position = (self.guard.x, self.guard.y)
            if math.dist(self.guard_trail[-1], position) >= 14:
                self.guard_trail.append(position)
                self.guard_trail = self.guard_trail[-360:]
            if self.inspecting and not (self.modal_open or self.caught or self.discovered):
                checking = (self.guard.state == "search"
                            and self.guard.last_seen == self.inspection_position
                            and math.dist((self.guard.x, self.guard.y), self.inspection_position) < 70
                            and self.room.line_clear((self.guard.x, self.guard.y), self.inspection_position))
                if checking:
                    self.inspection_time += dt
                    if self.inspection_time >= 1.2:
                        self.inspecting = False
                        if "original" in self.case2.evidence:
                            self.discovered = True
                            self.campaign.alarm = True
                            self.reinforcement()
                            self.reserve.begin_search((1506, 470), duration=8)
                            self.guard.delay = 2.0
                            self.start_operation("missing", self.inspection_position)
                            self.notify("도난 발각 · 증원 경비가 동쪽 출구를 수색한다!")
                        else:
                            self.case2.recovered = True
                            self.guard.resume_route()
                            self.notify("경비가 원본을 회수했다. 중앙 서가 하단에서 사본을 찾자.")
                else:
                    self.inspection_time = 0.0

    def order_recovery(self):
        self.recovery_ordered = self.inspecting = True
        if self.guard.state != "chase":
            self.guard.remember_patrol()
            self.guard.begin_search(self.inspection_position, duration=12)
        self.notify("경비 무전: 보관함 확인하러 간다. 경비를 피해 이동하자.")

    def noise(self, position):
        super().noise(position)
        if self.inspecting and self.guard.hears(position, self.LOUD_NOISE_RADIUS):
            self.guard.hear(position, lure=True)

    def update_guards(self, dt):
        if self.inspecting and self.guard.state in ("patrol", "return") and self.guard.forced_sound <= 0:
            self.guard.begin_search(self.inspection_position, duration=12)
        for guard in self.guards:
            guard.RANGE = 205 if self.blackout else type(guard).RANGE
        return super().update_guards(dt)

    def draw_atmosphere(self, reporter, guards):
        if self.blackout:
            blackout_lighting(self.room, self.light_time, reporter, guards,
                              flashlight=self.flashlight_on)

    def draw_modal(self):
        if self.special != "transfer":
            return super().draw_modal()
        frame(300, 132, 680, 464)
        self.ui.heading.draw(640, 551, "문서 회수 기록 대조", LIGHT, "center")
        for i, key in enumerate(("time", "door")):
            line = self.case2.clue(key) if key in self.case2.clues else "아직 조사하지 않은 기록"
            self.ui.small.draw(347, 489 - 34 * i, line, MUTED)
        for i, row in enumerate(TRANSFERS):
            y = 380 - 54 * i
            frame(344, y - 20, 590, 42, (51, 57, 49) if i == self.choice else (26, 36, 39))
            destination = self.LABELS[self.STASHES[i]][0]
            self.ui.body.draw(365, y, f"{row.label} / {destination}", LIGHT)
        self.ui.small.draw(347, 198, self.prompt, LIGHT)
        self.ui.small.draw(347, 161, "W/S 선택  ·  E 확인  ·  Q 닫기", MUTED)
        return True

    def floor_effect(self):
        super().floor_effect()
        if self.echo_on:
            self.draw_echo()
        if self.inspecting:
            guard = self.guard
            label = "보관함 확인 중" if self.inspection_time else "문서 회수 중"
            self.ui.small.draw(guard.x * SCALE, guard.y * SCALE + 56, label, (221, 209, 170), "center")
        if self.case2.identified and self.case2.original_available and "original" not in self.case2.evidence:
            stash = self.targets[self.original_stash]
            x, y = stash.x * SCALE, stash.y * SCALE + 32
            bob = 3 * math.sin(self.light_time * 3)
            self.ui.small.draw(x, y + bob, "[원본]", (221, 209, 170), "center")

    def draw_echo(self):
        trail = self.guard_trail
        renderer = p.clear_canvas.__globals__["renderer"]
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
        for left, right in zip(trail, trail[1:]):
            ax, ay = round(left[0] * SCALE), 720 - round(left[1] * SCALE)
            bx, by = round(right[0] * SCALE), 720 - round(right[1] * SCALE)
            p.SDL_SetRenderDrawColor(renderer, 26, 225, 239, 70)
            for offset in (-2, -1, 0, 1, 2):
                p.SDL_RenderDrawLine(renderer, ax, ay + offset, bx, by + offset)
            p.SDL_SetRenderDrawColor(renderer, 152, 253, 255, 230)
            p.SDL_RenderDrawLine(renderer, ax, ay, bx, by)
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)
        glow = (120, 250, 247)
        for i, (x, y) in enumerate(trail):
            if i % 5 == 0:
                panel(round(x * SCALE) - 3, round(y * SCALE) - 3, 6, 6, glow, 155)
        if len(trail) > 1:
            index = (self.echo_time * 19) % (len(trail) - 1)
            a, b = trail[int(index):int(index) + 2]
            f = index % 1
            x, y = (round((v + (w - v) * f) * SCALE) for v, w in zip(a, b))
            panel(x - 11, y - 7, 22, 14, glow, 62)
            ghost = copy.copy(self.guard)
            ghost.x, ghost.y = x / SCALE, y / SCALE
            ghost.direction = facing_for(b[0] - a[0], b[1] - a[1])
            ghost.moving, ghost.distance = True, self.echo_time * 100
            texture = ghost.image.texture
            red, green, blue, alpha = (c_uint8() for _ in range(4))
            p.SDL_GetTextureColorMod(texture, byref(red), byref(green), byref(blue))
            p.SDL_GetTextureAlphaMod(texture, byref(alpha))
            try:
                p.SDL_SetTextureColorMod(texture, 72, 249, 255)
                p.SDL_SetTextureAlphaMod(texture, 130)
                ghost.draw()
            finally:
                p.SDL_SetTextureColorMod(texture, red.value, green.value, blue.value)
                p.SDL_SetTextureAlphaMod(texture, alpha.value)

    def draw(self):
        if self.operation_scene is not None:
            self.operation_scene.draw(self)
            return
        super().draw()
        if not (self.modal_open or self.stage_complete or self.caught):
            frame(506, 610, 268, 32, (12, 38, 47))
            self.ui.small.draw(640, 627, "T  경비 동선 재현 · 켜짐" if self.echo_on else "T  경비 동선 재현",
                               (152, 253, 255), "center")
            completed = (self.case2.identified or "original" in self.case2.evidence,
                         bool({"original", "copy"} & self.case2.evidence), False)
            labels = ("01  보관함 확인", "02  증거 확보", "03  탈출")
            for i, label in enumerate(labels):
                x = 390 + i * 172
                frame(x, 574, 164, 26, (19, 31, 35))
                self.ui.small.draw(x + 82, 588, label,
                                   (146, 192, 171) if completed[i] else MUTED, "center")
                if completed[i]:
                    panel(x + 5, 575, 154, 2, (110, 159, 137))
            if self.discovered:
                status = "현장 발각 · 수색 중"
            elif self.case2.recovered:
                status = "원본 회수됨 · 사본 확보"
            elif self.theft_grace > 0:
                status = f"현장 확인까지 {math.ceil(self.theft_grace)}초"
            elif self.recovery_ordered:
                status = "경비가 보관함으로 이동 중"
            else:
                remaining = max(0, math.ceil(DEADLINE - self.case2.elapsed))
                status = f"회수 지시  {remaining // 60:02}:{remaining % 60:02}"
            frame(24, 610, 258, 32, (17, 27, 36))
            self.ui.small.draw(153, 627, status, (213, 208, 186), "center")
            if self.blackout:
                frame(1016, 610, 240, 32, (17, 27, 36))
                self.ui.small.draw(1136, 627, "정전 · 경비 손전등 주의", (190, 207, 218), "center")

    def retry(self):
        self.close_operation()
        super().retry()
        self.echo_on = False
        if self.inspecting and not self.discovered:
            self.inspection_time = 0.0
            self.guard.begin_search(self.inspection_position, duration=12)
        if self.case2.checkpoint_wait is not None:
            self.case2.checkpoint_wait = None

    def handle_pointer(self, event):
        if self.operation_scene is not None:
            return
        super().handle_pointer(event)

    def draw_results(self):
        title, route = self.result
        panel(0, 0, 1280, 720, (22, 28, 28))
        panel(234, 134, 812, 452, (225, 214, 183))
        ink = (43, 43, 37)
        self.ui.heading.draw(640, 520, "새벽일보 · 후속 보도", ink, "center")
        self.ui.body.draw(640, 427, title, ink, "center")
        self.ui.body.draw(640, 342, f"탈출 경로: {route}", ink, "center")
        evidence = {"original": "원본 장부", "copy": "반출 사본", "signature": "지시자 서명"}
        found = " · ".join(label for key, label in evidence.items() if key in self.case2.evidence)
        self.ui.small.draw(640, 285, f"확보한 증거: {found}", ink, "center")
        self.ui.small.draw(640, 185, "Esc  타이틀로", ink, "center")

    def map_labels(self):
        return {"escape-door": "동쪽 출구", "wall-locker": "사물함", "south-passage": "정비 통로"}

    def map_hints(self):
        return {self.original_stash: "원본 보관함"} if self.case2.identified else {}
