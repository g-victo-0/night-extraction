"""The surveillance gallery links the records puzzle to the escape route."""
import math

import pico2d as p

from campaign_clues import EVIDENCE_FIELDS, SEAL, SHIPMENTS, correct_evidence, matches_report
from campaign_room import Campaign, CampaignRoom
from ending_scene import EndingScene
from restoration import inside
from room import ASSETS, SCALE
from ui import LIGHT, MUTED, frame, heading_rule, panel


LABELS = {
    "shift-log": ("서쪽 서가", "교대 메모 읽기"),
    "door-log": ("중앙 서가", "문 개폐 기록 읽기"),
    "seal-copy": ("동쪽 서가", "봉인 사본 복원"),
    "shipment-ledger": ("야간 반출 장부", "기록 대조"),
    "star-drawer": ("별 표식 서랍", "서랍 조사"),
    "supplies": ("입구 보급함", "보급함 열기"),
    "gallery-map": ("입구 보관함", "도면 조사"),
    "bell": ("호출종", "종 울리기"),
    "emergency-key": ("중앙 서가 하단", "바닥 틈 조사"),
    "escape-door": ("동쪽 비상문", "비상문 열기"),
    "wall-locker": ("벽면 사물함", "숨기"),
    "north-door": ("북문 검문기", "승인서 제시"),
}
# Stroke positions are local to each of the three strips of the same digit.
STROKES = (
    ((13, 0, 13, 30), (37, 0, 37, 30)),
    ((13, 0, 13, 17), (13, 17, 42, 17), (37, 0, 37, 30)),
    ((37, 0, 37, 24),),
)
PIECES = (2, 0, 1)


class Gallery(CampaignRoom):
    def __init__(self, previous):
        super().__init__(previous, "gallery", Campaign())
        self.shift_seen = self.door_seen = self.seal_seen = False
        self.solved = self.permit = False
        self.check = "closed"
        self.check_time = 0
        self.shipment = 0
        self.evidence_focus = 0
        self.evidence_choices = [0, 1, 0]
        self.rotation = [True, False, True]
        self.slots = [None, None, None]
        self.drag = None
        self.seal_slot = 0
        self.keyboard_strip = False
        self.pointer = (0, 0)
        self.supplies_taken = False
        self.bell_wait = 0
        self.bell_sound = None
        self.ending_scene = None
        for name in ("emergency-key", "star-drawer"):
            self.targets[name].enabled = False
        self.notify("입구 왼쪽 보관함에 감시회랑 도면이 있다.")

    def come_back(self):
        self.stage_complete = self.caught = False
        self.next_room = None
        self.close_panels()
        self.room.north_door.open_amount = 1
        self.reporter.x, self.reporter.y = self.room.layout["returnSpawn"]
        self.reporter.direction = "down"
        self.reporter.hidden = False
        self.reporter.stop()
        self.returning = True
        self.targets["emergency-key"].enabled = self.campaign.key_hint and not self.campaign.key
        self.reinforcement()
        self.retry()
        for guard in self.guards:
            guard.delay = 2
        self.notify("기밀문서 확보 · 비상열쇠를 찾고 동쪽 문으로 나가자.")

    def close_panels(self):
        super().close_panels()
        self.drag = None

    def objective(self):
        if self.rehearsal:
            return "동쪽 비상문으로 탈출" if self.returning else "북문으로 기밀문서고 진입"
        if self.returning:
            if not self.campaign.key_hint:
                return "문서고 근무일지 확인"
            return "동쪽 비상문으로 탈출" if self.campaign.key else "중앙 서가 하단에서 비상열쇠 찾기"
        if not self.solved:
            if not all((self.shift_seen, self.door_seen, self.seal_seen)):
                found = sum((self.shift_seen, self.door_seen, self.seal_seen))
                return f"반출 증거 조사  {found} / 3"
            return "야간 장부에서 위장 반출 지목"
        if not self.permit:
            return "별 표식 서랍에서 승인서 회수"
        return {"closed": "북문에 승인서 제시", "waiting": "북문 옆 사물함에 숨어 검문 통과",
                "passed": "북문으로 진입"}[self.check]

    def interaction_text(self, item):
        if item.name == "north-door":
            if self.returning:
                return "기밀문서고", "문서고로 돌아가기"
            if self.rehearsal or self.check == "passed":
                return "북문", "문서고 진입"
            if self.check == "waiting":
                return "북문 검문기", "검문 상태 확인"
        return LABELS[item.name]

    def investigate(self):
        item = self.room.interaction(self.reporter)
        if not item:
            return
        name = item.name
        if name == "wall-locker":
            self.hide_in_locker()
        elif name == "gallery-map":
            self.room.map_collected = True
            self.read("감시회랑 도면", "서쪽 교대 메모, 중앙 출입문 기록, 동쪽 봉인 사본.",
                      "Caps Lock으로 확인한다. 청각 경비 근처에서는 Shift를 누르고 이동하자.")
        elif name == "shift-log":
            self.shift_seen = True
            lines = ("교대 기준은 20:00. 이후 허가되지 않은 수레 한 대가 지나갔다.",)
            self.record("gallery-shift", "교대 메모", lines)
            self.read("교대 메모", *lines)
        elif name == "door-log":
            self.door_seen = True
            lines = ("교대 뒤 운반용으로 열린 곳은 북문뿐이었다.", "동문은 고장 점검으로 잠겨 있었다.")
            self.record("gallery-doors", "문 개폐 기록", lines)
            self.read("문 개폐 기록", *lines)
        elif name == "seal-copy":
            if self.seal_seen:
                self.read("복원한 봉인 사본", f"봉인 번호의 마지막 자리: {SEAL}.")
            else:
                self.open_special("seal", "사본 세 조각의 선과 종이 경계를 잇는다.")
        elif name == "shipment-ledger":
            if self.solved:
                self.read("야간 반출 장부", "별 표식이 있는 거래를 지목했다. 동쪽의 별 표식 서랍을 확인하자.")
            else:
                self.open_special("ledger", "")
        elif name == "star-drawer":
            if self.permit:
                self.record("gallery-extra", "별 표식 봉투의 사본",
                            ("정상 운반 건의 승인번호를 위장 기록에 반복 사용한 흔적이다.",))
                self.read("별 표식 봉투의 사본", "봉투 안감에서 같은 승인번호가 찍힌 사본을 찾았다.",
                          "보조 기록으로 수첩에 보관했다.")
            else:
                self.permit = True
                self.record("gallery-pass", "북문 승인서", ("별 표식 서랍의 승인서. 북문에서 E로 제시한다.",))
                self.read("북문 승인서", "승인서를 확보했다. 북문에서 제시한 뒤 검문이 끝날 때까지 사물함에 숨자.")
        elif name == "north-door":
            self.checkpoint()
        elif name == "supplies":
            if self.supplies_taken:
                self.notify("보급함은 비어 있다.")
            else:
                self.supplies_taken = True
                self.campaign.ampoule = self.campaign.decoy = True
                self.noise((item.x, item.y - 30))
                self.notify("질주 앰풀과 소음탄 획득 · 2번 칸")
        elif name == "bell":
            if not self.bell_wait:
                self.noise((item.x, item.y - 30))
                self.play_bell()
                self.bell_wait = 8
                self.notify("호출종이 울렸다.")
            else:
                self.notify("종소리가 가라앉을 때까지 기다리자.")
        elif name == "emergency-key":
            self.campaign.key = True
            item.enabled = False
            self.record("escape-key", "비상열쇠", ("근무일지에 적힌 중앙 서가 하단에서 찾았다.",))
            self.notify("비상열쇠 확보 · 동쪽 비상문으로 이동")
        elif name == "escape-door":
            if self.campaign.documents and (self.rehearsal or self.campaign.key):
                self.complete("ending")
                self.ending_scene = EndingScene(self, item)
            else:
                self.read("동쪽 비상문", "잠겨 있다. 비상열쇠가 필요하다.")

    def play_bell(self):
        if not self.alarm_audio:
            return
        if self.bell_sound is None:
            try:
                self.bell_sound = p.load_wav(str(ASSETS / "sound/bell.wav"))
                self.bell_sound.set_volume(40)
            except (OSError, AttributeError):
                self.bell_sound = False
        if self.bell_sound:
            self.bell_sound.play()

    def checkpoint(self):
        if self.returning:
            self.complete("vault-return")
        elif self.rehearsal:
            self.complete("vault")
        elif not self.permit:
            self.read("북문 검문기", "기밀문서고 출입 승인서가 필요하다.")
        elif self.check == "passed":
            self.complete("vault")
        elif self.check == "waiting":
            self.notify("오른쪽 사물함에 숨고 경비가 지나갈 때까지 기다리자.")
        else:
            self.check = "waiting"
            self.check_time = 0
            self.guard.path_goal = None
            self.notify("검문 시작 · 오른쪽 사물함에 숨자.")

    def update_guards(self, dt):
        guard = self.guard
        checkpoint = (self.room.locker.x + 110, self.room.locker.y - 55)
        guard.inspection_target = checkpoint if self.check == "waiting" else None
        caught = super().update_guards(dt)
        if self.check == "waiting" and not caught:
            self.check_time += dt
            if (self.reporter.hidden and not any(g.known_locker for g in self.guards)
                    and guard.state == "patrol" and math.dist((guard.x, guard.y), checkpoint) < 3):
                self.check = "passed"
                self.notify("검문 완료 · 나와서 북문으로 이동")
            elif self.check_time > 22:
                self.check = "closed"
                self.notify("검문 시간이 지났다. 승인서를 다시 제시할 수 있다.")
        return caught

    def update(self, dt, horizontal, vertical):
        if self.ending_scene is not None:
            if self.ending_scene.update(dt):
                self.finish_ending()
            return
        self.bell_wait = max(0, self.bell_wait - dt)
        super().update(dt, horizontal, vertical)

    def finish_ending(self):
        self.ending_scene.close()
        self.ending_scene = None
        self.complete_time = 0.9

    def special_key(self, key):
        if self.special == "seal":
            if key == p.SDLK_e:
                self.check_seal()
            elif key in (p.SDLK_1, p.SDLK_2, p.SDLK_3):
                self.keyboard_strip = True
                index = key - p.SDLK_1
                piece = PIECES[index]
                if piece not in self.slots:
                    self.drag = piece if self.drag != piece else None
            elif key == p.SDLK_r and self.drag is not None:
                self.rotation[self.drag] = not self.rotation[self.drag]
            elif key in (p.SDLK_UP, p.SDLK_DOWN) and self.drag is not None:
                self.seal_slot = (self.seal_slot + (-1 if key == p.SDLK_UP else 1)) % len(self.slots)
            elif key == p.SDLK_SPACE:
                if self.drag is not None:
                    self.place_strip(self.seal_slot)
                elif self.slots[self.seal_slot] is not None:
                    self.keyboard_strip = True
                    self.drag = self.slots[self.seal_slot]
                    self.slots[self.seal_slot] = None
            return
        if key in (p.SDLK_w, p.SDLK_UP, p.SDLK_s, p.SDLK_DOWN):
            self.shipment = (self.shipment + (-1 if key in (p.SDLK_w, p.SDLK_UP) else 1)) % len(SHIPMENTS)
            self.prompt = ""
        elif key in (p.SDLK_a, p.SDLK_LEFT, p.SDLK_d, p.SDLK_RIGHT):
            self.evidence_focus = (self.evidence_focus + (-1 if key in (p.SDLK_a, p.SDLK_LEFT) else 1)) % 3
        elif key == p.SDLK_SPACE:
            self.change_evidence(self.evidence_focus)
        elif key == p.SDLK_e:
            if not all((self.shift_seen, self.door_seen, self.seal_seen)):
                self.prompt = "세 증거를 먼저 수첩에 모아야 한다."
            elif not correct_evidence(self.evidence_choices) or not matches_report(SHIPMENTS[self.shipment]):
                self.prompt = "세 증거를 함께 대조해 다시 판단하자."
            else:
                self.solved = True
                self.targets["star-drawer"].enabled = True
                self.special = None
                self.record("gallery-deduction", "위장 반출 확인", ("세 조건에 맞는 별 표식의 운반 기록을 찾았다.",))
                self.read("위장 반출 확인", "별 표식의 기록만 세 증거와 일치한다.", "별 표식 서랍을 조사하자.")

    def change_evidence(self, index):
        self.prompt = ""
        self.evidence_focus = index
        self.evidence_choices[index] = (self.evidence_choices[index] + 1) % len(EVIDENCE_FIELDS[index][1])

    def submit_box(self):
        return self.panel_x() + 34, 150, 108, 35

    def evidence_box(self, index):
        return self.panel_x() + 34 + 183 * index, 198, 174, 65

    def panel_x(self):
        return 24 if self.reporter.x > 835 else 646

    def seal_boxes(self):
        x = self.panel_x()
        return ([(x + 40, 280 + 48 * (2 - i), 125, 42) for i in range(3)],
                [(x + 387, 288 + 30 * (2 - i), 125, 30) for i in range(3)])

    def check_seal(self):
        if self.slots == [0, 1, 2] and not any(self.rotation):
            self.seal_seen = True
            self.special = None
            self.record("gallery-seal", "봉인 사본", (f"이어 붙인 봉인 번호의 끝자리는 {SEAL}.",))
            self.read("봉인 사본 복원", f"마지막 숫자는 {SEAL}. 수첩에 기록했다.")
        else:
            self.prompt = "끊긴 선과 뒤집힌 조각을 확인하자."

    def place_strip(self, slot):
        if self.drag in self.slots:
            self.slots[self.slots.index(self.drag)] = None
        self.slots[slot] = self.drag
        self.drag = None

    def handle_pointer(self, event):
        point = event.x, 719 - event.y
        if self.special == "ledger" and event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
            for i in range(len(SHIPMENTS)):
                if inside(point, (self.panel_x() + 34, 443 - i * 47, 542, 38)):
                    self.shipment = i
                    self.prompt = ""
                    return
            for i in range(len(EVIDENCE_FIELDS)):
                if inside(point, self.evidence_box(i)):
                    self.change_evidence(i)
                    return
            if inside(point, self.submit_box()):
                self.special_key(p.SDLK_e)
                return
        if self.special != "seal":
            return
        self.pointer = point
        self.keyboard_strip = False
        if event.type == p.SDL_MOUSEMOTION:
            return
        pieces, slots = self.seal_boxes()
        i = next((i for i, box in enumerate(pieces) if inside(self.pointer, box)
                  and PIECES[i] not in self.slots), None)
        j = next((i for i, box in enumerate(slots) if inside(self.pointer, box)), None)
        chosen = PIECES[i] if i is not None else (self.slots[j] if j is not None else None)
        if event.type == p.SDL_MOUSEBUTTONDOWN:
            if event.button == p.SDL_BUTTON_RIGHT and chosen is not None:
                self.rotation[chosen] = not self.rotation[chosen]
            elif event.button == p.SDL_BUTTON_LEFT:
                if chosen is not None:
                    self.drag = chosen
                elif inside(self.pointer, (self.panel_x() + 34, 231, 120, 38)):
                    self.check_seal()
        elif event.button == p.SDL_BUTTON_LEFT and self.drag is not None:
            if j is not None:
                self.place_strip(j)
            else:
                if self.drag in self.slots:
                    self.slots[self.slots.index(self.drag)] = None
                self.drag = None

    def draw_strip(self, box, piece):
        x, y, w, h = box
        panel(x, y, w, h, (178, 158, 116))
        panel(x + 2, y + 2, w - 4, h - 4, (212, 191, 147))
        for x0, y0, x1, y1 in STROKES[piece]:
            if self.rotation[piece]:
                x0, y0, x1, y1 = 48 - x0, 30 - y0, 48 - x1, 30 - y1
            panel(x + (w - 48) / 2 + min(x0, x1), y + (h - 30) / 2 + 30 - max(y0, y1),
                  max(3, abs(x1 - x0)), max(3, abs(y1 - y0)), (64, 47, 37))

    def draw_modal(self):
        if self.special == "seal":
            x = self.panel_x()
            frame(x, 183, 610, 338)
            self.ui.heading.draw(x + 34, 483, "봉인 사본")
            self.ui.small.draw(x + 576, 483, "Esc 닫기", MUTED, "right")
            heading_rule(x + 34, 465, 542)
            self.ui.small.draw(x + 34, 449, "끌어 놓기 · 우클릭으로 뒤집기", MUTED)
            self.ui.small.draw(x + 40, 430, "봉인 조각", MUTED)
            self.ui.small.draw(x + 34, 204, "1~3 조각 · R 회전 · 방향키로 칸 선택 · Space 놓기", MUTED)
            self.ui.small.draw(x + 449, 407, "복원 틀", MUTED, "center")
            pieces, slots = self.seal_boxes()
            for i, box in enumerate(pieces):
                if PIECES[i] not in self.slots and PIECES[i] != self.drag:
                    self.draw_strip(box, PIECES[i])
                self.ui.small.draw(box[0] + box[2] + 14, box[1] + box[3] / 2, str(i + 1), MUTED)
            frame(x + 383, 284, 133, 98, (32, 45, 43))
            for i, box in enumerate(slots):
                panel(*box, (62, 69, 52) if i == self.seal_slot else (43, 56, 51))
                panel(box[0], box[1], box[2], 1, (79, 84, 63))
                if self.slots[i] is not None and self.slots[i] != self.drag:
                    self.draw_strip(box, self.slots[i])
            frame(x + 34, 231, 120, 38)
            self.ui.small.draw(x + 94, 251, "E 확인", LIGHT, "center")
            self.ui.small.draw(x + 170, 251, self.prompt, MUTED)
            if self.drag is not None:
                px, py = self.pointer
                if self.keyboard_strip:
                    px, py = x + 284, 343
                self.draw_strip((px - 50, py - 24, 100, 48), self.drag)
            return True
        if self.special == "ledger":
            x = self.panel_x()
            frame(x, 129, 610, 463)
            self.ui.heading.draw(x + 34, 548, "야간 반출 장부")
            self.ui.small.draw(x + 576, 548, "J 수첩 / Esc 닫기", MUTED, "right")
            heading_rule(x + 34, 525, 542)
            for column, label in zip((90, 211, 330, 466), ("표식", "시각", "출입문", "봉인 끝자리")):
                self.ui.small.draw(x + column, 504, label, MUTED, "center")
            for i, row in enumerate(SHIPMENTS):
                y = 461 - i * 47
                panel(x + 34, y - 18, 542, 38, (50, 57, 46) if i == self.shipment else (26, 42, 42))
                for column, label in zip((90, 211, 330, 466), (row.mark, row.clock, row.gate, str(row.seal))):
                    self.ui.body.draw(x + column, y, label, LIGHT, "center")
            self.ui.small.draw(x + 34, 280, "장부에 붙일 증거", MUTED)
            for i, (label, choices, _) in enumerate(EVIDENCE_FIELDS):
                bx, by, bw, bh = self.evidence_box(i)
                frame(bx, by, bw, bh, (51, 57, 46) if i == self.evidence_focus else (26, 42, 42))
                self.ui.small.draw(bx + 12, by + 46, label, MUTED)
                self.ui.body.draw(bx + 12, by + 20, choices[self.evidence_choices[i]])
            frame(*self.submit_box(), (54, 61, 48))
            self.ui.small.draw(x + 88, 168, "E 제출", LIGHT, "center")
            help_text = self.prompt or "W/S 장부 · A/D 증거 선택 · Space 값 변경"
            self.ui.small.draw(x + 159, 168, help_text, MUTED)
            return True
        return super().draw_modal()

    def draw(self, show_guard_status=True):
        if self.ending_scene is not None:
            self.ending_scene.draw()
            return
        if self.next_room == "ending":
            panel(0, 0, 1280, 720, (10, 15, 18))
            self.draw_clear()
            return
        super().draw(show_guard_status)
        if show_guard_status and not (self.modal_open or self.stage_complete or self.caught):
            guard = self.hearing_guard
            x, y = guard.x * SCALE, guard.y * SCALE
            self.ui.small.draw(x, y - 16, "청각 경비", (177, 205, 222), "center")

    def map_labels(self):
        labels = {"north-door": "북문", "wall-locker": "사물함", "escape-door": "비상문",
                  "shift-log": "교대", "door-log": "문 기록", "seal-copy": "봉인"}
        if self.campaign.key_hint and not self.campaign.key:
            labels["emergency-key"] = "비상열쇠"
        return labels

    def bonus_records(self):
        return sum((self.progress.bonus_record, "gallery-extra" in self.journal.entries,
                    "vault-extra" in self.journal.entries))

    def draw_clear(self):
        if self.next_room != "ending":
            super().draw_clear()
            return
        panel(0, 0, 1280, 720, (7, 14, 18), 180)
        frame(292, 194, 696, 338)
        self.ui.small.draw(640, 480, "야간 반출  /  취재 종료", MUTED, "center")
        panel(411, 457, 458, 1, (161, 132, 80))
        self.ui.heading.draw(640, 423, "새벽 전에", LIGHT, "center")
        count = self.bonus_records()
        elapsed = int(self.run_stats.elapsed)
        stats = (("현장 시간", f"{elapsed // 60:02}:{elapsed % 60:02}"),
                 ("재시도", str(self.run_stats.retries)), ("보조 기록", f"{count} / 3"))
        for x, (label, value) in zip((458, 640, 822), stats):
            self.ui.small.draw(x, 320, label, MUTED, "center")
            self.ui.body.draw(x, 287, value, LIGHT, "center")
        closing = "세 기록을 교차 검증해 비리의 전모를 보도했다." if count == 3 else "기밀문서와 함께 저택을 빠져나왔다."
        self.ui.body.draw(640, 357, closing, LIGHT, "center")
        self.ui.small.draw(640, 227, "Esc  타이틀로", MUTED, "center")
