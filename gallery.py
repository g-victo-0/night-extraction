"""The surveillance gallery links the records puzzle to the escape route."""
import math

import pico2d as p

from paper_puzzle import PaperPiece, PaperPuzzle
from campaign_room import Campaign, CampaignRoom
from ending_scene import EndingScene
from escape_gate import draw_east_gate
from room import ASSETS
from ui import LIGHT, MUTED, frame, panel


LABELS = {
    "shift-log": ("서쪽 서가", "교대 메모 읽기"),
    "door-log": ("중앙 서가", "문 개폐 기록 읽기"),
    "seal-copy": ("동쪽 서가", "봉인 조각 찾기"),
    "shipment-ledger": ("야간 반출 장부", "장부 조립하기"),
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
    return_destination = "restoration-return"

    def __init__(self, previous):
        super().__init__(previous, "gallery", Campaign())
        self.ledger_paper = PaperPuzzle("찢어진 반출 장부", (
            PaperPiece("반출 장부", "야간 운반 건", "중앙 장부"),
            PaperPiece("교대 메모", "교대 후 통과", "서쪽 서가"),
            PaperPiece("출입문 기록", "북문 개방", "중앙 서가"),
            PaperPiece("봉인 사본", "별 표식", "동쪽 서가"),
        ), (1, 3, 0, 2))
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

    def close_panels(self):
        super().close_panels()
        self.ledger_paper.cancel_pick()

    def objective(self):
        if self.rehearsal:
            return "동쪽 비상문으로 탈출" if self.returning else "북문으로 기밀문서고 진입"
        if self.returning:
            if not self.campaign.key_hint:
                return "문서고 근무일지 확인"
            return "동쪽 비상문으로 탈출" if self.campaign.key else "중앙 서가 하단에서 비상열쇠 찾기"
        if not self.solved:
            found = len(self.ledger_paper.found)
            return "야간 장부 조립하기" if found == 4 else f"반출 장부 조각 모으기  {found} / 4"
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
                      "Caps Lock으로 확인한다. 발소리를 줄이려면 Shift를 누른 채 걷자.")
        elif name == "shift-log":
            self.ledger_paper.found.add(1)
            lines = ("교대가 끝난 뒤 허가 없이 수레가 한 대 지나갔다.", "메모 뒤에 반출 장부 조각이 붙어 있다.")
            self.record("gallery-shift", "교대 메모", lines)
            self.read("교대 메모", *lines)
        elif name == "door-log":
            self.ledger_paper.found.add(2)
            lines = ("교대 뒤 운반용으로 열린 곳은 북문뿐이었다.", "기록 사이에 끼워진 반출 장부 조각을 챙겼다.")
            self.record("gallery-doors", "문 개폐 기록", lines)
            self.read("문 개폐 기록", *lines)
        elif name == "seal-copy":
            self.ledger_paper.found.add(3)
            lines = ("서가에 떨어진 봉인 사본에서 반출 장부 조각을 찾았다.", "찢긴 가장자리에는 별 표식이 남아 있다.")
            self.record("gallery-seal", "봉인 사본", lines)
            self.read("봉인 사본", *lines)
        elif name == "shipment-ledger":
            if self.solved:
                self.read("야간 반출 장부", "별 표식이 있는 기록을 복원했다. 동쪽의 별 표식 서랍을 확인하자.")
            else:
                self.ledger_paper.found.add(0)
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

    def handle_key(self, key):
        if self.special == "ledger" and key in (p.SDLK_ESCAPE, p.SDLK_j):
            self.ledger_paper.cancel_pick()
        return super().handle_key(key)

    def special_key(self, key):
        if self.special == "ledger":
            self.ledger_paper.key(key)
            self.finish_ledger_paper()

    def finish_ledger_paper(self):
        if self.special != "ledger" or not self.ledger_paper.solved:
            return
        self.solved = True
        self.targets["star-drawer"].enabled = True
        self.special = None
        self.record("gallery-deduction", "복원한 반출 장부", ("교대 후 북문을 지난 수레에 별 표식이 붙어 있었다.",))
        self.read("복원한 반출 장부", "허가 없이 북문을 지난 수레에는 별 표식이 있었다.",
                  "동쪽의 별 표식 서랍에서 북문 승인서를 찾자.")

    def handle_pointer(self, event):
        if self.handle_bag_click(event):
            return
        if self.special == "ledger":
            self.ledger_paper.pointer(event, self.reporter.x)
            self.finish_ledger_paper()

    def draw_modal(self):
        if self.special == "ledger":
            hint = ("조각 네 개를 맞추면 반출 기록을 읽을 수 있다." if len(self.ledger_paper.found) == 4
                    else "빈칸에 적힌 서가를 조사해 남은 조각을 찾자.")
            self.ledger_paper.draw(self.ui, self.reporter.x, hint=hint)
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
            self.draw_clear()
            return
        super().draw()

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
