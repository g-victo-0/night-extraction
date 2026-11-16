"""The surveillance gallery links the records puzzle to the escape route."""
import math

import pico2d as p

from seal_stencil import SealStencil
from campaign_room import Campaign, CampaignRoom
from ending_scene import EndingScene
from escape_gate import draw_east_gate
from room import ASSETS, Archive
from ui import LIGHT, MUTED, frame, panel


LABELS = {
    "shift-log": ("서쪽 서가", "교대 메모 읽기"),
    "door-log": ("중앙 서가", "문 개폐 기록 읽기"),
    "seal-copy": ("동쪽 서가", "봉인 사본 확인"),
    "shipment-ledger": ("야간 반출 장부", "도장 검증하기"),
    "star-drawer": ("별 표식 서랍", "서랍 조사"),
    "supplies": ("입구 보급함", "보급함 열기"),
    "gallery-map": ("입구 보관함", "도면 조사"),
    "bell": ("호출종", "종 울리기"),
    "emergency-key": ("중앙 서가 하단", "바닥 틈 조사"),
    "escape-door": ("동쪽 비상문", "비상문 열기"),
    "wall-locker": ("벽면 사물함", "숨기"),
    "north-door": ("북문 검문기", "승인서 제시"),
}


class Gallery(CampaignRoom):
    north_destination = "vault"
    return_destination = "restoration-return"

    def __init__(self, previous):
        super().__init__(previous, Archive("gallery"), Campaign())
        self.stencil = SealStencil()
        self.solved = self.permit = False
        self.check = "closed"
        self.check_time = 0
        self.supplies_taken = False
        self.bell_wait = 0
        self.bell_sound = None
        self.ending_scene = None
        for name in ("emergency-key", "star-drawer"):
            self.targets[name].enabled = False
        self.notify("입구 왼쪽 보관함에 감시회랑 도면이 있다.")

    def come_back(self):
        if not self.campaign.documents:
            self.resume_room(from_north=True)
            return
        self.returning = True
        self.targets["emergency-key"].enabled = self.campaign.key_hint and not self.campaign.key
        self.reinforcement()
        self.resume_room(from_north=True)
        for guard in self.guards:
            guard.delay = 2
        self.notify("기밀문서 확보 · 비상열쇠를 찾고 동쪽 문으로 나가자.")

    def objective(self):
        if self.rehearsal:
            return "동쪽 비상문으로 탈출" if self.returning else "북문으로 기밀문서고 진입"
        if self.returning:
            if not self.campaign.key_hint:
                return "문서고 근무일지 확인"
            return "동쪽 비상문으로 탈출" if self.campaign.key else "중앙 서가 하단에서 비상열쇠 찾기"
        if self.room.north_gate_open:
            return "북문으로 기밀문서고 진입"
        if not self.solved:
            found = len(self.stencil.found)
            return "야간 장부에서 도장 검증하기" if found == 3 else f"검증 표식 조사  {found} / 3"
        if not self.permit:
            return "별 표식 서랍에서 승인서 회수"
        return {"closed": "북문에 승인서 제시", "waiting": "북문 옆 사물함에 숨어 검문 통과",
                "passed": "북문으로 진입"}[self.check]

    def interaction_text(self, item):
        if item.name == "north-door":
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
            self.read("감시회랑 도면", "누군가 서쪽 서가에 메모를 붙여 두었다.",
                      "Caps Lock으로 확인한다. 발소리를 줄이려면 Shift를 누른 채 걷자.")
        elif name == "shift-log":
            self.stencil.found.add(0)
            lines = ("교대 직후 수레 한 대가 무단 통과했다.", "검증판 1번 창은 교대 확인 도장의 원형 자국에 맞춘다.")
            self.record("gallery-shift", "교대 메모", lines)
            self.read("교대 메모", *lines)
        elif name == "door-log":
            self.stencil.found.add(1)
            lines = ("교대 뒤 운반용으로 열린 곳은 북문뿐이었다.", "검증판 2번 창에는 북문 도장의 사각형이 들어간다.")
            self.record("gallery-doors", "문 개폐 기록", lines)
            self.read("문 개폐 기록", *lines)
        elif name == "seal-copy":
            self.stencil.found.add(2)
            lines = ("검증판 3번 창은 봉인 사본의 삼각형에 맞춘다.", "세 확인 자국을 겹치면 원래 반출 도장이 드러난다.")
            self.record("gallery-seal", "봉인 사본", lines)
            self.read("봉인 사본", *lines)
        elif name == "shipment-ledger":
            if self.solved:
                self.read("야간 반출 장부", "별 모양 반출 도장을 확인했다. 동쪽의 별 표식 서랍을 조사하자.")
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
                self.notify("질주 앰풀과 소음탄 획득 · Tab으로 교체")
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
        if self.bell_sound is None:
            try:
                self.bell_sound = p.load_wav(str(ASSETS / "sound/bell.wav"))
                self.bell_sound.set_volume(40)
            except (OSError, AttributeError):
                self.bell_sound = False
        if self.bell_sound:
            self.bell_sound.play()

    def checkpoint(self):
        if self.rehearsal:
            self.complete(self.north_destination)
        elif not self.permit:
            self.read("북문 검문기", "기밀문서고 출입 승인서가 필요하다.")
        elif self.check == "passed":
            self.complete(self.north_destination)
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

    def stencil_x(self):
        return 24 if self.reporter.x > 835 else 1256 - self.stencil.SIZE

    def special_key(self, key):
        if self.special == "ledger":
            if key == p.SDLK_e:
                self.verify_stencil()
            else:
                self.stencil.key(key)
                self.prompt = ""

    def verify_stencil(self):
        if len(self.stencil.found) < 3:
            self.prompt = "서가에서 검증 표식 세 개를 확인해야 한다."
            return
        if not self.stencil.aligned:
            self.prompt = "검증판의 방향이나 위치를 바꿔 보자."
            return
        self.solved = True
        self.targets["star-drawer"].enabled = True
        self.special = None
        self.record("gallery-deduction", "별 도장 반출 기록", ("교대 후 북문을 지난 수레에 별 도장이 찍혀 있었다.",))
        self.read("별 도장 반출 기록", "허가 없이 북문을 지난 수레에는 별 도장이 찍혀 있었다.",
                  "동쪽의 별 표식 서랍에서 북문 승인서를 찾자.")

    def handle_pointer(self, event):
        if self.handle_bag_click(event):
            return
        if self.special == "ledger" and event.type == p.SDL_MOUSEBUTTONDOWN:
            if self.stencil.pointer(event, self.stencil_x()):
                self.verify_stencil()
            else:
                self.prompt = ""

    def draw_modal(self):
        if self.special == "ledger":
            self.stencil.draw(self.ui, self.stencil_x(), self.prompt)
            return True
        return super().draw_modal()

    def floor_effect(self):
        draw_east_gate(self.room, self.targets["escape-door"])
        super().floor_effect()

    def draw(self):
        if self.ending_scene is not None:
            self.ending_scene.draw()
            return
        if self.next_room == "ending":
            panel(0, 0, 1280, 720, (10, 15, 18))
            self.draw_results()
            return
        super().draw()

    def map_labels(self):
        labels = {"north-door": "북문", "wall-locker": "사물함", "escape-door": "비상문"}
        if self.campaign.key_hint and not self.campaign.key:
            labels["emergency-key"] = "비상열쇠"
        return labels

    def map_hints(self):
        return {"shift-log": "서가에 붙은 메모"} if 0 not in self.stencil.found else {}

    def bonus_records(self):
        return sum((self.progress.bonus_record, "gallery-extra" in self.journal.entries,
                    "vault-extra" in self.journal.entries))

    def draw_results(self):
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
