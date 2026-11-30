from dataclasses import dataclass

import pico2d

from archive_story import (ArchiveProgress, Journal, MAP_NOTE, CATALOGUE, INFORMER_NOTE,
                           NORTH_PASS)
from ledger_case import LedgerCase
from paper_puzzle import PaperPiece, PaperPuzzle
from effects import flashlight_beam
from guard import SightGuard
from investigation_map import draw_investigation_map
from player import Reporter
from room import Archive
from ui import Interface, frame, panel
from game_feedback import Feedback
from hints import HINT_DELAY, HINT_KEY, HINT_TITLE, hint_for
from security_camera import SecurityCamera
from speech import COOLDOWN, Speech
from photo import EVIDENCE_TITLES, Album, object_particle, Photo, capture, flash_witnesses, judge, screen_rect


BACKTRACK_DESTINATIONS = ("archive-return", "restoration-return", "gallery-return")
BACKTRACK_DURATION = .25
FORWARD_DESTINATIONS = ("restoration", "gallery", "vault")
DOOR_OPEN_DURATION = .52
FORWARD_DURATION = .66


@dataclass
class RunStats:
    elapsed: float = 0.0
    retries: int = 0
    camera_alarms: int = 0


class Game:
    north_destination = "restoration"
    return_destination = None
    # One wall camera per room; a layout's "camera" entry overrides this placement.
    # Covers the northeast drawer, away from the route to the north door.
    CAMERA = {"position": [1330, 785], "facing": -125}

    def __init__(self, seed=None, room=None):
        self.room = room if room is not None else Archive()
        self.reporter = Reporter(self.room.spawn)
        self.guard = SightGuard(self.room)
        self.guards = [self.guard]
        self.speech = Speech(self.room.name)
        camera = self.room.layout.get("camera", self.CAMERA)
        self.camera = SecurityCamera(camera["position"], camera["facing"]) if camera else None
        self.run_stats = RunStats()
        self.album = Album()
        self.photo_pending = None
        self.last_photo = None
        self.photo_flash = self.photo_preview = 0.0
        self.progress = ArchiveProgress()
        self.case = LedgerCase(seed)
        transfer = self.case.records[self.case.anomalies()[0]]
        self.archive_paper = PaperPuzzle("찢어진 송금 전표", (
            PaperPiece("송금 전표", transfer.reference),
            PaperPiece("신청 거래처", transfer.vendor),
            PaperPiece("실수취 계좌", transfer.actual),
            PaperPiece("정정 승인", "승인 전 송금"),
        ), (2, 0, 3, 1))
        self.noise_time = self.boost = 0.0
        self.journal = Journal()
        self.ui = Interface()
        self.feedback = Feedback()
        self.reading = None
        self.reading_kind = None
        self.dark_document = None
        self.map_open = self.journal_open = self.bag_open = self.puzzle_open = False
        self.journal_index = 0
        self.flashlight_on = False
        self.rehearsal = False
        self.caught = self.stage_complete = False
        self.next_room = None
        self.capturing_guard = None
        self.capture_reason = ""
        self.complete_time = 0.0
        self.exit_start_time = 0.0
        self.toast = ""
        self.toast_time = 0.0
        self.focus_name = None
        self.focus_time = 0.0
        self.hide_exit = None
        self.return_pose = None
        self.hint_objective = None
        self.hint_clock = 0.0
        self.hinted = set()
        self.journal.add("purpose", "기자의 취재 메모", "기부금이 개인 회사로 흘러간다는 제보를 받았다.",
                         "자정에 남문이 잠겼다. 북쪽 복원실로 나갈 길을 찾아야 한다.",
                         "편집장: 기사에는 현장 사진이 필요하다. 구역마다 퍼즐을 풀면 드러나는 "
                         "결정적인 장면이 하나씩 있다. 손전등을 켜고 F로 찍어 와라.",
                         "WASD 이동 · E 조사 · R 손전등 · F 사진 · Space 아이템")

    @property
    def modal_open(self):
        return bool(self.reading or self.map_open or self.journal_open or self.bag_open or self.puzzle_open)

    def notify(self, text):
        self.toast, self.toast_time = text, 3.0

    def read(self, title, *lines, kind=None):
        self.feedback.sound("paper")
        self.reading, self.reading_kind = (title, lines), kind
        self.dark_document = None
        self.reporter.stop()
        self.focus_name, self.focus_time = None, 0.0
        self.toast_time = 0.0

    def record(self, key, title, paragraphs):
        if key not in self.journal.entries:
            self.feedback.record(key, title)
        self.journal.add(key, title, *paragraphs)
        self.journal_index = list(self.journal.entries).index(key)

    def read_by_light(self, title, reveal):
        if self.flashlight_on:
            reveal()
        else:
            self.read(title, "빛이 닿지 않아 글씨를 읽을 수 없다.", kind="dark-document")
            self.dark_document = reveal

    def read_map_note(self):
        self.room.read_note(self.reporter)
        self.record("map-note", "회계 담당자의 지도 쪽지", MAP_NOTE)
        self.read("제보자의 쪽지", *MAP_NOTE)

    def read_informer_note(self):
        self.progress.informer_read = True
        self.archive_paper.found.add(3)
        self.record("informer-note", "제보자의 후속 메모", INFORMER_NOTE)
        self.read("제보자의 후속 메모", *INFORMER_NOTE)

    @property
    def has_item(self):
        """The bag holds a single item slot; only the sprint ampoule can fill it."""
        return False

    def use_flashlight(self):
        if self.reporter.hidden:
            self.notify("사물함 안에서는 손전등을 켤 수 없다.")
            return
        self.toggle_flashlight()

    def use_item(self):
        self.notify("가방의 아이템 칸이 비어 있다.")

    def photo_subjects(self):
        """Targets that count as evidence right now, mapped to their evidence key."""
        return {"southeast-books": "transfer"} if self.progress.north_code_found else {}

    def pending_evidence(self):
        """Evidence targets that can be photographed now but have no photo yet."""
        return {name: key for name, key in self.photo_subjects().items() if key not in self.album.evidence}

    def tip_evidence(self):
        # Once per evidence, after the puzzle's own reading window has closed.
        if self.modal_open or self.rehearsal:
            return
        for key in self.pending_evidence().values():
            if key not in self.album.tipped:
                self.album.tipped.add(key)
                title = EVIDENCE_TITLES[key]
                self.notify(f"기사에 쓸 장면이 드러났다 · 손전등을 켜고 {title}{object_particle(title)} F로 찍어 두자.")

    def take_photo(self):
        if self.reporter.hidden:
            self.notify("사물함 안에서는 사진을 찍을 수 없다.")
            return
        if self.album.film <= 0:
            self.notify("필름을 다 썼다. 더 찍을 수 없다.")
            return
        self.album.film -= 1
        evidence, caption = judge(self)
        photo = Photo(self.room.name, caption, evidence)
        self.album.add(photo)
        self.photo_pending = self.last_photo = photo
        self.photo_flash, self.photo_preview = .35, 2.2
        self.feedback.sound("shutter")
        witnesses = flash_witnesses(self)
        position = (self.reporter.x, self.reporter.y)
        for guard in witnesses:
            # A guard looking straight at the flash knows it was a camera.
            self.speech.say(guard, "flash_face" if guard.can_see(self.reporter, self.room) else "flash")
            guard.hear(position, lure=True)
        warning = " · 플래시를 본 경비가 다가온다" if witnesses else ""
        film = f" · 필름 {self.album.film}장 남음"
        if evidence:
            self.record(f"photo-{evidence}", f"증거 사진 · {caption}",
                        (f"{self.room.name}에서 촬영했다.", "엔딩 신문 1면에 실릴 수 있다."))
            self.notify(f"찰칵 · 증거 사진 확보: {caption}{film}{warning}")
        elif caption.startswith("너무 어두워"):
            self.notify(f"찰칵 · 너무 어두워 알아볼 수 없다. R로 손전등을 켜고 다시 찍자.{film}{warning}")
        else:
            self.notify(f"찰칵 · 사진을 찍었지만 증거는 보이지 않는다.{film}{warning}")

    def toggle_flashlight(self):
        self.feedback.sound("switch")
        self.flashlight_on = not self.flashlight_on
        if self.flashlight_on and self.dark_document is not None:
            self.dark_document()
        elif self.puzzle_open and self.flashlight_on:
            self.reveal_transfer_piece()

    def hide_in_locker(self):
        position = (self.reporter.x, self.reporter.y)
        for guard in self.guards:
            if guard.active and guard.delay <= 0 and guard.can_see(self.reporter, self.room):
                guard.notice_hiding(position)
        self.hide_exit = position
        self.reporter.hidden = True
        self.reporter.stop()
        self.flashlight_on = False
        self.notify("사물함에 숨었다. E로 나올 수 있다.")

    def investigate(self):
        item = self.room.interaction(self.reporter)
        if item is None:
            return
        if item.name == "wall-locker":
            self.hide_in_locker()
        elif item.name == "south-locked":
            self.read("잠긴 남문", "자정에 잠긴 문이다. 북쪽 복원실로 갈 길을 찾아야 한다.")
        elif item.name == "north-door":
            if self.rehearsal or self.progress.north_code_found:
                self.complete(self.north_destination)
            else:
                self.read("잠긴 북문", "복원실로 이어지는 문이다. 승인번호가 필요하다.",
                          "열람대의 관리 문서에서 개방표의 행방을 찾아보자.")
        elif item.name == "reading-table":
            if not self.room.map_clue_found:
                self.read_by_light("열람대의 쪽지", self.read_map_note)
            elif self.progress.informer_read:
                self.read_informer_note()
            elif self.room.map_collected:
                self.read_by_light("열람대 아래 덧붙인 메모", self.read_informer_note)
            else:
                self.read("제보자의 쪽지", *MAP_NOTE)
        elif self.room.take_map(self.reporter):
            self.room.searched_shelves.add(item.name)
            self.record("map", "서고 지도 발견", ("남문 왼편 책장에서 서고 지도를 찾았다.",
                        "Caps Lock으로 지도를 펼칠 수 있다."))
            self.read("접힌 서고 지도", "책 사이에서 접힌 서고 지도를 꺼냈다.",
                      "Caps Lock으로 도면과 경비 순찰 경로를 확인한다.")
        elif item.name == "northeast-books":
            if item.name not in self.room.searched_shelves:
                self.room.searched_shelves.add(item.name)
                self.guard.respond_to_noise((1240, 569))
                self.speech.say(self.guard, "drawer")
                self.noise_time = 1.5
            self.read("북동쪽 서랍", "빈 봉투 몇 장이 남아 있다. 서랍 걸쇠가 달칵거린다.")
        elif item.name == "northwest-books":
            if self.progress.catalogue_read and not self.progress.bonus_record:
                self.progress.bonus_record = True
                self.record("bonus", "보조 기록 1 · 실소유자 사본", self.case.ownership_note())
                self.read("수취 계좌의 실소유자", *self.case.ownership_note(), "보조 기록 1 / 3 확보")
            else:
                self.progress.catalogue_read = True
                self.archive_paper.found.add(1)
                self.record("catalogue", "서류 보관 안내", CATALOGUE)
                self.read("서류 보관 안내", *CATALOGUE, "정리표 뒤쪽에 계좌 실소유자 사본이 덧대어져 있다.")
        elif item.name == "southeast-books":
            if self.progress.north_code_found:
                self.read("복원한 송금 전표", *self.case.conclusion(self.case.anomalies()[0]))
                return
            self.archive_paper.found.add(0)
            self.puzzle_open = True
            self.reporter.stop()
            if self.rehearsal:
                self.archive_paper.found.update(range(len(self.archive_paper.pieces)))
                self.archive_paper.slots[:] = range(len(self.archive_paper.pieces))
                self.archive_paper.cancel_pick()
            elif self.flashlight_on:
                self.reveal_transfer_piece()
        else:
            self.room.searched_shelves.add(item.name)
            if self.room.map_collected:
                result = "더 챙길 만한 것은 보이지 않는다."
            elif self.room.map_clue_found:
                result = "쪽지에 적힌 책장은 다른 곳인 듯하다."
            else:
                result = "이 많은 책을 무작정 뒤질 수는 없겠다."
            self.read("책장 조사", "오래된 장부와 먼지 쌓인 책이 빼곡하다.", result)

    def reveal_transfer_piece(self):
        if 2 not in self.archive_paper.found:
            self.archive_paper.found.add(2)
            transfer = self.case.records[self.case.anomalies()[0]]
            self.record("source-3", "은행 사본",
                        ("자료철 안쪽에 끼어 있던 찢긴 사본이다.", f"수취 계좌 {transfer.actual}"))

    def finish_archive_paper(self):
        if not (self.puzzle_open and self.archive_paper.solved):
            return
        self.progress.north_code_found = True
        self.room.searched_shelves.add("southeast-books")
        self.record("deduction", "복원한 송금 전표", self.case.conclusion(self.case.anomalies()[0]))
        self.record("north-pass", "제보자의 북문 개방표 · 0719", NORTH_PASS)
        self.puzzle_open = False
        self.read("제보자의 봉투", *NORTH_PASS, kind="permit")

    def handle_puzzle_key(self, key):
        if key == pico2d.SDLK_ESCAPE:
            self.puzzle_open = False
            self.archive_paper.cancel_pick()
        elif self.rehearsal and self.archive_paper.solved:
            if key == pico2d.SDLK_e:
                self.finish_archive_paper()
        elif key == pico2d.SDLK_r:
            self.toggle_flashlight()
        else:
            self.archive_paper.key(key)
            self.finish_archive_paper()
        return True

    def close_panels(self):
        self.reading = self.reading_kind = None
        self.dark_document = None
        self.map_open = self.journal_open = self.bag_open = self.puzzle_open = False
        self.archive_paper.cancel_pick()
        self.focus_name, self.focus_time = None, 0.0

    def complete(self, destination):
        if not self.stage_complete:
            self.feedback.sound("latch")
        if destination in FORWARD_DESTINATIONS + BACKTRACK_DESTINATIONS:
            self.return_pose = (self.reporter.x, self.reporter.y, self.reporter.direction)
        self.stage_complete = True
        self.next_room = destination
        self.exit_start_time = (FORWARD_DURATION - .15 if destination in FORWARD_DESTINATIONS
                                and self.room.north_gate_open else 0.0)
        self.complete_time = self.exit_start_time
        self.reporter.stop()

    def transition_ready(self):
        if self.next_room in FORWARD_DESTINATIONS:
            return self.complete_time >= FORWARD_DURATION
        if self.next_room in BACKTRACK_DESTINATIONS:
            return self.complete_time >= BACKTRACK_DURATION
        return False

    def resume_room(self, *, from_north=False):
        self.stage_complete = False
        self.next_room = None
        self.complete_time = 0.0
        self.retry()
        self.toast_time = 0.0
        if from_north:
            gate = self.room.north_door
            gate.open_amount = 1
        if self.return_pose is not None:
            self.reporter.x, self.reporter.y, self.reporter.direction = self.return_pose
        elif from_north:
            self.reporter.x, self.reporter.y = self.room.layout.get("returnSpawn", (gate.x, gate.y - 43))
            self.reporter.direction = "down"
        else:
            self.reporter.x, self.reporter.y = self.room.spawn
            self.reporter.direction = "up"

    def retry(self):
        if self.caught:
            self.run_stats.retries += 1
        self.close_panels()
        self.reporter.x, self.reporter.y = map(float, self.room.spawn)
        self.reporter.direction, self.reporter.hidden = "up", False
        self.reporter.stop()
        for guard in self.guards:
            guard.reset()
        self.caught, self.flashlight_on = False, False
        self.boost = 0.0
        self.reporter.speed_multiplier = 1.0
        self.capturing_guard = None
        self.capture_reason = ""
        if self.camera:
            self.camera.reset()
        self.speech.clear()
        self.notify("서고 입구로 돌아왔다. 발견한 기록은 남아 있다.")

    def handle_key(self, key):
        if self.stage_complete:
            return key != pico2d.SDLK_ESCAPE
        if self.caught:
            if key == pico2d.SDLK_e:
                self.retry()
            return key != pico2d.SDLK_ESCAPE
        if key == pico2d.SDLK_j:
            self.journal_open = not self.journal_open
            self.bag_open = self.map_open = self.puzzle_open = False
            self.archive_paper.cancel_pick()
            self.reporter.stop()
            return True
        if self.journal_open:
            if key == pico2d.SDLK_ESCAPE:
                self.journal_open = False
            elif key in (pico2d.SDLK_UP, pico2d.SDLK_w):
                self.journal_index = (self.journal_index - 1) % len(self.journal)
            elif key in (pico2d.SDLK_DOWN, pico2d.SDLK_s):
                self.journal_index = (self.journal_index + 1) % len(self.journal)
            return True
        if key == pico2d.SDLK_TAB:
            self.bag_open = not self.bag_open
            self.map_open = self.puzzle_open = False
            self.archive_paper.cancel_pick()
            self.reporter.stop()
            return True
        if self.bag_open:
            if key == pico2d.SDLK_ESCAPE:
                self.bag_open = False
            elif key == pico2d.SDLK_SPACE:
                self.bag_open = False
                self.use_item()
            return True
        if self.reading is not None:
            if key in (pico2d.SDLK_ESCAPE, pico2d.SDLK_e):
                self.reading = self.reading_kind = None
                self.dark_document = None
            elif key == pico2d.SDLK_r and self.dark_document is not None:
                self.use_flashlight()
            return True
        if self.puzzle_open:
            return self.handle_puzzle_key(key)
        if key == pico2d.SDLK_ESCAPE:
            if self.map_open:
                self.map_open = False
                return True
            return False
        if key == pico2d.SDLK_CAPSLOCK:
            if self.room.map_collected:
                self.map_open = not self.map_open
                self.reporter.stop()
            else:
                self.notify("서고의 지도를 아직 찾지 못했다.")
        elif key == pico2d.SDLK_e and not self.map_open:
            if self.reporter.hidden:
                self.reporter.hidden = False
                self.reporter.x, self.reporter.y = self.hide_exit
                self.notify("사물함에서 나왔다.")
            else:
                self.investigate()
        elif key == pico2d.SDLK_r and not self.map_open and not self.reporter.hidden:
            self.use_flashlight()
        elif key == pico2d.SDLK_SPACE and not self.map_open:
            self.use_item()
        elif key == pico2d.SDLK_f and not self.map_open:
            self.take_photo()
        return True

    def objective(self):
        if self.room.north_gate_open or self.rehearsal:
            return "북문으로 복원실 진입"
        if self.progress.north_code_found:
            return "북문에서 개방표 제시"
        if self.progress.informer_read:
            if len(self.archive_paper.found) < 4:
                return "찢어진 송금 전표 조각 찾기"
            return "송금 전표 조각 맞추기"
        if self.room.map_collected:
            return "열람대 아래 메모 읽기"
        if self.room.map_clue_found:
            return "쪽지의 단서로 지도 찾기"
        return "열람대의 쪽지 조사"

    def update(self, dt, horizontal, vertical):
        self.feedback.update(dt, self)
        self.toast_time = max(0, self.toast_time - dt)
        self.photo_flash = max(0.0, self.photo_flash - dt)
        self.photo_preview = max(0.0, self.photo_preview - dt)
        self.noise_time = max(0, self.noise_time - dt)
        if not self.caught:
            self.reporter.speed_multiplier = 1.4 if self.boost > 0 else 1.0
            self.boost = max(0.0, self.boost - dt)
        if self.stage_complete:
            self.complete_time += dt
            self.update_exit_animation()
            return
        if self.caught:
            return
        self.run_stats.elapsed += dt
        self.tip_evidence()
        self.update_hint(dt)
        if not self.modal_open and not self.reporter.hidden:
            start = self.reporter.x, self.reporter.y
            self.reporter.update(dt, horizontal, vertical, self.room)
            end = self.reporter.x, self.reporter.y
            self.feedback.movement(((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** .5,
                                   self.reporter)
            if self.north_destination and self.room.crossed_north_gate(start, end):
                self.complete(self.north_destination)
                self.return_pose = (*start, self.reporter.direction)
                return
            if self.return_destination and self.room.crossed_south_passage(start, end):
                self.complete(self.return_destination)
                self.return_pose = (*start, self.reporter.direction)
                return
        if self.update_guards(dt):
            self.fail("경비에게 발각됐다")
            return
        target = self.room.interaction(self.reporter) if not self.modal_open and not self.reporter.hidden else None
        name = target.name if target else None
        if name != self.focus_name:
            self.focus_name, self.focus_time = name, 0.0
        if target:
            self.focus_time = min(0.16, self.focus_time + dt)

    def update_hint(self, dt):
        if self.rehearsal:
            return
        objective = self.objective()
        if objective != self.hint_objective:
            self.hint_objective, self.hint_clock = objective, 0.0
            return
        self.hint_clock += dt
        if self.hint_clock < HINT_DELAY or objective in self.hinted:
            return
        lines = hint_for(objective)
        if lines is None:
            return
        self.hinted.add(objective)
        # Keep one hint page and move it to the end so it opens next to the newest records.
        self.journal.entries.pop(HINT_KEY, None)
        self.journal.add(HINT_KEY, HINT_TITLE, f"지금 할 일 · {objective}", *lines)
        self.journal_index = len(self.journal) - 1
        self.feedback.record(f"{HINT_KEY}:{objective}", HINT_TITLE)
        self.notify("한참 머물렀다 · J 수첩에 다음 단서를 정리해 두었다.")

    def update_exit_animation(self):
        if self.next_room in FORWARD_DESTINATIONS:
            door = self.room.north_door
            t = min(1, self.complete_time / DOOR_OPEN_DURATION)
            door.open_amount = max(door.open_amount, t * t * (3 - 2 * t))

    def fail(self, reason):
        self.caught = True
        self.capture_reason = reason
        self.close_panels()
        self.flashlight_on = False
        self.reporter.stop()

    def update_guards(self, dt):
        # The camera also runs in rehearsal: guards still cannot catch the reporter there.
        if self.camera and self.camera.update(dt, self.reporter, self.room):
            self.camera_alarm()
        flashlight = self.flashlight_on and not self.modal_open
        for guard in self.guards:
            if guard.update(dt, self.reporter, self.room, flashlight=flashlight) and not self.rehearsal:
                self.capturing_guard = guard
                return True
        self.speech.update(dt, self.guards, alarm=self.alarm_active)
        return False

    @property
    def alarm_active(self):
        return False

    def camera_alarm(self):
        position = (self.reporter.x, self.reporter.y)
        self.run_stats.camera_alarms += 1
        self.feedback.sound("alarm")
        active = [guard for guard in self.guards if guard.active]
        for guard in active:
            guard.hear(position, lure=True)
        if active:
            # One voice calls the alarm; the others just run.
            speaker = min(active, key=lambda guard: (guard.x - position[0]) ** 2 + (guard.y - position[1]) ** 2)
            self.speech.say(speaker, "camera")
            for guard in active:
                if guard is not speaker:
                    self.speech.quiet[guard] = COOLDOWN
        self.record("camera", "감시 카메라",
                    ("카메라 시야에 잠시라도 머물면 경보가 울리고 경비가 그 자리로 달려온다.",
                     "시야가 반대쪽으로 돌아간 틈에 지나가자. 사물함 안에서는 들키지 않는다."))
        self.notify("감시 카메라 경보 · 경비가 이쪽으로 온다")

    def draw_floor(self):
        self.floor_effect()
        if self.camera:
            self.camera.draw_vision(self.room)
            self.camera.draw()

    def handle_pointer(self, event):
        if self.handle_bag_click(event):
            return
        if self.puzzle_open:
            if self.rehearsal and self.archive_paper.solved:
                return
            self.archive_paper.pointer(event, self.reporter.x)
            self.finish_archive_paper()

    def handle_bag_click(self, event):
        if not (self.bag_open and not self.journal_open):
            return False
        return True

    def draw_map(self):
        draw_investigation_map(self)

    def map_labels(self):
        return {"north-door": "북문", "south-locked": "남문", "wall-locker": "사물함"}

    def map_hints(self):
        return {} if self.progress.bonus_record else {"northwest-books": "정리표에 숨긴 자료"}

    def interaction_text(self, item):
        names = {"reading-table": "중앙 열람대", "wall-locker": "벽면 사물함", "north-door": "복원실 북문",
                 "northwest-books": "장부 정리표", "northeast-books": "북동쪽 책장", "southeast-books": "송금 자료철", "southwest-books": "서고 책장"}
        if item.name == "wall-locker":
            return names[item.name], "숨기"
        if item.name == "south-locked":
            return "잠긴 남문", "문 살펴보기"
        if item.name == "north-door":
            if self.rehearsal:
                return names[item.name], "문 열기"
            return names[item.name], "개방표 제시" if self.progress.north_code_found else "문 살펴보기"
        if item.name == "northwest-books" and self.progress.catalogue_read and not self.progress.bonus_record:
            return "정리표 뒤쪽", "덧댄 서류 조사"
        if item.name == "reading-table":
            return names[item.name], "메모 보기" if self.room.map_collected else "글 자세히 보기"
        if item.name == "southeast-books":
            return names[item.name], "전표 복원하기"
        title = names[item.name]
        if item.name == self.room.map_shelf and self.room.map_collected:
            title = "책장 · 지도 발견"
        elif item.name in self.room.searched_shelves:
            title = "책장 · 조사함"
        return title, "책장 조사하기"

    def draw_photo_preview(self):
        photo = self.last_photo
        lift = min(1, (2.2 - self.photo_preview) / .25)
        alpha = 255 * min(1, self.photo_preview / .4)
        # Tilted about ten degrees, like a print tossed onto the desk.
        self.ui.polaroid(photo.picture(), photo.caption, 1146, 196 + 14 * lift, 10, alpha,
                         evidence=bool(photo.evidence))

    def draw_caught(self):
        self.ui.caught()

    def draw_modal(self):
        return False

    def draw_noise(self):
        if self.noise_time > 0:
            self.ui.noise_ripple(1240, 569, self.noise_time)

    def draw_equipment(self):
        self.ui.equipment(self.flashlight_on, self.has_item, self.boost, self.reporter.quiet,
                          evidence=len(self.album.evidence), film=self.album.film)

    def floor_effect(self):
        pass

    def draw(self):
        beam = flashlight_beam if self.flashlight_on and not self.reporter.hidden else None
        self.room.draw(self.reporter, *self.guards, flashlight=beam, floor_overlay=self.draw_floor)
        if self.photo_pending is not None:
            # Copy the frame before any HUD is drawn over it.
            photo = self.photo_pending
            photo.image, photo.file = capture(screen_rect(self.reporter), self.album.next_file())
            self.photo_pending = None
        if not (self.caught or self.stage_complete):
            self.speech.draw()
        if self.photo_flash:
            panel(0, 0, 1280, 720, (255, 252, 240), 230 * self.photo_flash / .35)
        if self.camera and not (self.caught or self.stage_complete):
            self.camera.draw_alarm()
        if not (self.modal_open or self.caught or self.stage_complete):
            self.feedback.draw_world(self)
        self.draw_noise()
        if self.stage_complete:
            if self.next_room in BACKTRACK_DESTINATIONS:
                alpha = 255 * min(1, self.complete_time / BACKTRACK_DURATION)
                panel(0, 0, 1280, 720, (9, 14, 16), alpha)
            return
        if self.caught:
            self.draw_caught()
            return
        if self.draw_modal():
            return
        if self.journal_open:
            key = list(self.journal.entries)[self.journal_index]
            self.ui.notebook(self.journal, self.journal_index, self.reporter.x, self.album.for_entry(key))
            return
        if self.bag_open:
            self.ui.bag(self.has_item)
            return
        if self.map_open:
            self.draw_map()
            return
        if self.reading is not None:
            title, lines = self.reading
            self.ui.document(title, lines, self.reporter.x, kind=self.reading_kind)
            return
        if self.puzzle_open:
            hint = ("모은 조각을 복원 틀에 맞춘다." if len(self.archive_paper.found) == 4
                    else "찢어진 송금 전표 조각을 더 찾아야 한다.")
            self.archive_paper.draw(self.ui, self.reporter.x, hint=hint)
            return
        self.ui.room_heading(self.room.map_collected, self.room.name)
        self.ui.objective(self.objective())
        self.draw_equipment()
        self.feedback.draw_hud(self)
        if self.toast_time > 0:
            self.ui.toast(self.toast)
        if self.photo_preview and self.last_photo is not None:
            self.draw_photo_preview()
        if self.reporter.hidden:
            self.ui.hidden_locker(self.room.locker)
            return
        item = self.room.interaction(self.reporter)
        if item is not None:
            title, label = self.interaction_text(item)
            progress = self.focus_time / 0.16 if self.focus_name == item.name else 0
            self.ui.interaction(self.reporter, item, title, label, progress,
                                photo_tip=item.name in self.pending_evidence())
