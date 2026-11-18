"""A second, independent surveillance-gallery mission."""
import math
import random

import pico2d as p

from gallery import Gallery
from direction import facing_for
from game import Game
from navigation import Navigator
from guard import SightGuard
from room import SCALE
from second_case import DEADLINE, TRANSFERS, SecondCase
from ui import LIGHT, MUTED, frame, panel


class Courier(SightGuard):
    def __init__(self, room, destination):
        start = (370, 551)
        super().__init__(room, [start, destination])
        self.path = Navigator(room).path(start, destination)
        self.destination = destination
        self.arrived = False
        self.trail = [start]

    def walk(self, dt):
        budget = 45 * dt
        while self.path and budget > 0:
            x, y = self.path[0]
            distance = math.hypot(x - self.x, y - self.y)
            if distance < .001:
                self.path.pop(0)
                continue
            step = min(budget, distance)
            self.move_toward(x, y, step)
            budget -= step
            if step == distance:
                self.x, self.y = x, y
                self.path.pop(0)
        if not self.path:
            self.moving = False
            self.arrived = math.dist((self.x, self.y), self.destination) < 1

    def move_toward(self, x, y, step):
        distance = math.hypot(x - self.x, y - self.y)
        dx, dy = (x - self.x) * step / distance, (y - self.y) * step / distance
        self.direction = facing_for(dx, dy)
        self.x, self.y = self.x + dx, self.y + dy
        self.distance += step
        self.moving = True
        if math.dist(self.trail[-1], (self.x, self.y)) >= 14 or step == distance:
            self.trail.append((self.x, self.y))

class SecondRoom(Gallery):
    north_destination = return_destination = None
    CLUES = {"shift-log": "time", "door-log": "door"}
    STASHES = ("star-drawer", "gallery-map", "supplies")
    LABELS = {
        "shift-log": ("교대 메모", "반출 시각 조사"),
        "door-log": ("문 개폐 기록", "사용한 문 조사"),
        "seal-copy": ("승인 기록", "지시자 서명 확보"),
        "shipment-ledger": ("운반 장부", "기록 대조"),
        "star-drawer": ("북동 보관함", "확인"),
        "gallery-map": ("남서 보관함", "확인"),
        "supplies": ("남동 보관함", "확인"),
        "emergency-key": ("폐기 전 남은 사본", "사본 확보"),
        "bell": ("호출종", "경비 유인"),
        "wall-locker": ("벽면 사물함", "숨기"),
        "escape-door": ("동쪽 출구", "경비 통과 후 탈출"),
        "south-passage": ("남쪽 정비 통로", "조용히 탈출"),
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
        self.room.name = "감시회랑 · 두 번째 반출"
        self.room.map_collected = True
        self.choice = 0
        self.result = None
        self.echo_on = False
        self.echo_time = 0.0
        self.original_stash = self.STASHES[self.case2.target]
        stash = self.targets[self.original_stash]
        self.courier = Courier(self.room, (stash.x, stash.y - 46))
        assert self.courier.path
        self.room.extra_actors = [self.courier]
        self.room.targets.append(self.room.south_passage)
        self.targets["south-passage"] = self.room.south_passage
        for item in self.room.targets:
            item.enabled = item.name in self.LABELS
        self.read("후속 취재 · 두 번째 반출", "첫 문서에서 다음 반출 계획을 알아냈다. 밤이 끝나기 전에 돌아왔다.",
                  "직원이 곧 원본 장부를 옮긴다. T로 지나간 발자취를 다시 볼 수 있다.",
                  "원본이 사라져도 중앙 서가 하단에 사본이 남는다.",
                  "증거를 챙겨 동쪽 출구 또는 남쪽 정비 통로로 나간다.")

    def handle_key(self, key):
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
            return "서명을 더 찾거나 동쪽 출구 / 남쪽 정비 통로로 탈출"
        if not case.original_available:
            return "원본 반출 완료 · 중앙 서가 하단에서 사본 확보"
        if case.identified:
            return f"운반처 확인 · {self.LABELS[self.original_stash][0]}"
        return f"원본 반출까지 {math.ceil(DEADLINE-case.elapsed)}초 · 직원 미행 또는 기록 대조"

    def investigate(self):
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
        elif key in self.STASHES:
            if "original" in case.evidence and key == self.original_stash:
                self.notify("원본은 이미 확보했다.")
            elif key != self.original_stash:
                self.notify("이 보관함에는 원본이 없다.")
                self.noise((self.reporter.x, self.reporter.y))
            elif not case.original_available:
                self.notify("원본이 이미 반출됐다. 중앙 서가 하단에 사본이 남아 있다.")
            elif not self.courier.arrived:
                self.notify("아직 운반 직원이 도착하지 않았다.")
            else:
                case.evidence.add("original")
                self.notify("원본 장부 확보 · 경비가 빈 보관함을 수색한다")
                self.reinforcement()
                if self.hearing_guard:
                    self.hearing_guard.investigate_sound((self.reporter.x, self.reporter.y), lure=True)
                self.reserve.investigate_sound((1506, 470), lure=True)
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
            self.notify("운반 장부를 대조해 정비 통로 통과 기록을 확인하자.")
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
                self.record("case2-deduction", "운반처 확인", (label, "남쪽 정비 통로를 사용할 수 있다."))
                self.read("운반처 확인", f"원본 운반처는 {label}이다.", "남쪽 정비 통로도 이용할 수 있다.")
            elif len(self.case2.clues) < 2:
                self.prompt = "교대 메모와 문 개폐 기록을 모두 조사하자."
            else:
                self.prompt = "시각과 출입문이 모두 일치하는 행을 고르자."

    def update(self, dt, horizontal, vertical):
        if self.result is None and not self.caught:
            if not self.modal_open:
                self.echo_time += dt
                if self.case2.checkpoint_wait is not None:
                    self.case2.checkpoint_wait = max(0, self.case2.checkpoint_wait - dt)
                self.case2.elapsed += dt
                if self.case2.original_available:
                    self.courier.walk(dt)
                else:
                    self.room.extra_actors.clear()
            super().update(dt, horizontal, vertical)

    def draw_modal(self):
        if self.special != "transfer":
            return super().draw_modal()
        frame(300, 132, 680, 464)
        self.ui.heading.draw(640, 551, "운반 장부 대조", LIGHT, "center")
        for i, key in enumerate(("time", "door")):
            line = self.case2.clue(key) if key in self.case2.clues else "아직 조사하지 않은 기록"
            self.ui.small.draw(347, 489 - 34 * i, line, MUTED)
        for i, row in enumerate(TRANSFERS):
            y = 380 - 54 * i
            frame(344, y - 20, 590, 42, (51, 57, 49) if i == self.choice else (26, 36, 39))
            self.ui.body.draw(365, y, row.label, LIGHT)
        self.ui.small.draw(347, 198, self.prompt, LIGHT)
        self.ui.small.draw(347, 161, "W/S 선택  ·  E 확인  ·  Q 닫기", MUTED)
        return True

    def floor_effect(self):
        super().floor_effect()
        if self.echo_on:
            self.draw_echo()
        if self.room.extra_actors and "original" not in self.case2.evidence:
            c = self.courier
            self.ui.small.draw(c.x * SCALE, c.y * SCALE + 51, "운반 직원", LIGHT, "center")

    def draw_echo(self):
        trail = self.courier.trail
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
            panel(x - 6, y - 4, 12, 8, glow, 235)

    def draw(self):
        super().draw()
        if not (self.modal_open or self.stage_complete or self.caught):
            frame(506, 610, 268, 32, (12, 38, 47))
            self.ui.small.draw(640, 627, "T  반출 흔적 재현 · 켜짐" if self.echo_on else "T  반출 흔적 재현",
                               (152, 253, 255), "center")

    def retry(self):
        super().retry()
        self.echo_on = False
        if self.case2.checkpoint_wait is not None:
            self.case2.checkpoint_wait = None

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
        return {self.original_stash: "원본 운반처"} if self.case2.identified else {}
