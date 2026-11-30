"""The surveillance gallery links the records puzzle to the escape route."""
import pico2d as p

from seal_dial import SealDial
from campaign_room import Campaign, CampaignRoom
from ending_scene import EndingScene
from escape_gate import draw_east_gate
from newspaper import KIND_COLORS, KIND_LABELS, KINDS, edition
from room import Archive
from ui import LIGHT, MUTED, frame, panel


LABELS = {
    "shift-log": ("서쪽 서가", "교대 메모 읽기"),
    "door-log": ("중앙 서가", "문 개폐 기록 읽기"),
    "seal-copy": ("동쪽 서가", "판독기 사용 메모 읽기"),
    "shipment-ledger": ("야간 반출 장부", "인장 판독기 조작"),
    "star-drawer": ("별 표식 서랍", "서랍 조사"),
    "supplies": ("입구 보급함", "보급함 열기"),
    "gallery-map": ("입구 보관함", "도면 조사"),
    "bell": ("호출종", "종 울리기"),
    "emergency-key": ("중앙 서가 하단", "바닥 틈 조사"),
    "escape-door": ("동쪽 비상문", "비상문 열기"),
    "wall-locker": ("벽면 사물함", "숨기"),
    "north-door": ("기밀문서고 북문", "문 살펴보기"),
}


class Gallery(CampaignRoom):
    north_destination = "vault"
    return_destination = "restoration-return"
    # Sweeps the star drawer on the east side.
    CAMERA = {"position": [1300, 795], "facing": -120}

    def __init__(self, previous):
        super().__init__(previous, Archive("gallery"), Campaign())
        self.dial = SealDial()
        self.solved = self.permit = False
        self.supplies_taken = False
        self.bell_wait = 0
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
            found = len(self.dial.found)
            return "장부 옆 인장 판독기 맞추기" if found == 2 else f"교대 메모와 문 개폐 기록 조사  {found} / 2"
        if not self.permit:
            return "별 표식 서랍에서 승인서 회수"
        return "북문에 승인서 제시"

    def interaction_text(self, item):
        if item.name == "north-door" and (self.rehearsal or self.permit):
            return "기밀문서고 북문", "문 열기" if self.rehearsal else "승인서 제시"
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
            self.read_by_light("경비 교대 메모", self.read_shift_log)
        elif name == "door-log":
            self.dial.found.add(1)
            lines = ("교대 뒤 수레가 지난 곳은 북문뿐이었다.", "북문 통과 인장은 안쪽 원판의 종 표식을 사용한다.")
            self.record("gallery-doors", "문 개폐 기록", lines)
            self.read("문 개폐 기록", *lines)
        elif name == "seal-copy":
            lines = ("판독기의 바깥 원판을 돌리면 가운데 원판이 한 칸 반대로 따라 돈다.",
                     "바깥쪽부터 맞추면 이미 맞춘 기호를 다시 돌릴 일이 없다.")
            self.record("gallery-seal", "판독기 사용 메모", lines)
            self.read("판독기 사용 메모", *lines)
        elif name == "shipment-ledger":
            if self.solved:
                self.read("야간 반출 장부", "판독기 안쪽에서 별 표식을 확인했다. 동쪽의 별 표식 서랍을 조사하자.")
            else:
                self.open_special("seal-dial", "")
                if self.rehearsal:
                    self.dial.prepare_rehearsal()
        elif name == "star-drawer":
            if self.permit:
                self.record("gallery-extra", "별 표식 봉투의 사본",
                            ("정상 운반 건의 승인번호를 위장 기록에 반복 사용한 흔적이다.",))
                self.read("별 표식 봉투의 사본", "봉투 안감에서 같은 승인번호가 찍힌 사본을 찾았다.",
                          "보조 기록으로 수첩에 보관했다.")
            else:
                self.permit = True
                self.record("gallery-pass", "북문 승인서", ("별 표식 서랍의 승인서. 북문에서 E로 제시한다.",))
                self.read("북문 승인서", "승인서를 확보했다. 북문 앞에서 E로 제시하면 기밀문서고로 들어간다.")
        elif name == "north-door":
            if self.rehearsal or self.permit:
                self.complete(self.north_destination)
            else:
                self.read("기밀문서고 북문", "기밀문서고 출입 승인서가 필요하다.")
        elif name == "supplies":
            if self.supplies_taken:
                self.notify("보급함은 비어 있다.")
            else:
                self.supplies_taken = True
                self.campaign.ampoule = True
                self.noise((item.x, item.y - 30))
                self.notify("질주 앰풀 획득 · Space로 사용")
        elif name == "bell":
            if not self.bell_wait:
                self.noise((item.x, item.y - 30))
                for guard in self.guards:
                    if guard.state == "search":
                        self.speech.say(guard, "bell")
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

    def read_shift_log(self):
        self.dial.found.add(0)
        lines = ("교대 직후 수레를 내보낸 담당자가 이 메모를 남겼다.",
                 "오늘 인장의 바깥 원판은 달, 가운데 원판은 열쇠로 맞춘다.")
        self.record("gallery-shift", "교대 메모", lines)
        self.read("교대 메모", *lines)

    def play_bell(self):
        self.feedback.sound("bell")

    def update(self, dt, horizontal, vertical):
        if self.ending_scene is not None:
            if self.ending_scene.update(dt):
                self.finish_ending()
            return
        self.bell_wait = max(0, self.bell_wait - dt)
        if self.special == "seal-dial":
            self.dial.update(dt)
            if self.dial.opening == self.dial.OPEN_DURATION:
                self.special = None
                if self.rehearsal:
                    self.permit = True
                    self.record("gallery-pass", "북문 승인서", ("리허설에서 확보한 승인서다.",))
                    self.read("북문 승인서", "인장 확인 완료. 북문 앞에서 E를 누르면 다음 구역으로 이동한다.")
                else:
                    self.read("판독기 안쪽의 기록", "원판이 맞물리며 작은 뚜껑이 열렸다.",
                              "안쪽 기록에 찍힌 표식은 별. 동쪽의 별 표식 서랍을 조사하자.")
        super().update(dt, horizontal, vertical)

    def finish_ending(self):
        # Make sure the front page exists for the scrapbook and the S key, even when skipped.
        self.ending_scene.ensure_page()
        self.ending_scene.close()
        self.ending_scene = None
        self.complete_time = 0.9

    def dial_x(self):
        return 24 if self.reporter.x > 835 else 1256 - self.dial.WIDTH

    def special_key(self, key):
        if self.special == "seal-dial" and not self.solved:
            if key == p.SDLK_e:
                if self.dial.submit():
                    self.reveal_drawer()
            elif not self.rehearsal:
                self.dial.key(key)

    def reveal_drawer(self):
        self.solved = True
        self.targets["star-drawer"].enabled = True
        self.dial.opening = 0.0
        self.record("gallery-deduction", "별 표식 반출 기록",
                    ("판독기 안에서 교대 후 북문을 지난 수레의 기록을 찾아냈다.", "찾을 서랍에는 별이 새겨져 있다."))

    def handle_pointer(self, event):
        if self.handle_bag_click(event):
            return
        if self.special == "seal-dial" and self.rehearsal:
            return
        if self.special == "seal-dial" and not self.solved and self.dial.pointer(event, self.dial_x()):
            self.reveal_drawer()

    def draw_modal(self):
        if self.special == "seal-dial":
            self.dial.draw(self.ui, self.dial_x())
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

    def photo_subjects(self):
        return {"shipment-ledger": "ledger"} if self.solved else {}

    def map_labels(self):
        labels = {"north-door": "북문", "wall-locker": "사물함", "escape-door": "비상문"}
        if self.campaign.key_hint and not self.campaign.key:
            labels["emergency-key"] = "비상열쇠"
        return labels

    def map_hints(self):
        return {"shift-log": "서가에 붙은 메모"} if 0 not in self.dial.found else {}

    def bonus_records(self):
        return sum((self.progress.bonus_record, "gallery-extra" in self.journal.entries,
                    "vault-extra" in self.journal.entries))

    def edition(self):
        return edition(self.album.evidence, self.bonus_records(),
                       self.run_stats.retries, self.run_stats.camera_alarms)

    def draw_results(self):
        panel(0, 0, 1280, 720, (7, 14, 18), 180)
        frame(292, 194, 696, 338)
        page = self.edition()
        number = KINDS.index(page.kind) + 1
        self.ui.small.draw(640, 480, f"야간 반출  /  취재 종료  ·  엔딩 {number} / {len(KINDS)}", MUTED, "center")
        panel(411, 457, 458, 1, (161, 132, 80))
        # The title names the ending the photos earned, so each result reads differently.
        self.ui.heading.draw(640, 423, KIND_LABELS[page.kind], KIND_COLORS[page.kind], "center")
        count = self.bonus_records()
        elapsed = int(self.run_stats.elapsed)
        stats = (("현장 시간", f"{elapsed // 60:02}:{elapsed % 60:02}"),
                 ("재시도", str(self.run_stats.retries)), ("보조 기록", f"{count} / 3"),
                 ("증거 사진", f"{len(self.album.evidence)} / 4"))
        for x, (label, value) in zip((403, 561, 719, 877), stats):
            self.ui.small.draw(x, 320, label, MUTED, "center")
            self.ui.body.draw(x, 287, value, LIGHT, "center")
        self.ui.body.draw(640, 357, self.ui.body.fit(page.headline, 640), LIGHT, "center")
        result = getattr(self, "scrapbook_result", None)
        if result:
            self.ui.small.draw(640, 252, result, (231, 196, 128), "center")
        self.ui.small.draw(640, 227, "Esc  타이틀로", MUTED, "center")
