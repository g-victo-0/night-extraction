from dataclasses import dataclass

import pico2d

from archive_story import (ArchiveProgress, Journal, MAP_NOTE, CATALOGUE, UV_CLUE,
                           NORTH_PASS)
from ledger_case import LedgerCase, SOURCE_NAMES
from effects import uv_beam
from guard import SightGuard
from player import Reporter
from room import Archive
from ui import Interface, frame, panel


BACKTRACK_DESTINATIONS = ("archive-return", "restoration-return", "gallery-return")
BACKTRACK_DURATION = .25


@dataclass
class RunStats:
    elapsed: float = 0.0
    retries: int = 0


class Game:
    return_destination = None

    def __init__(self, seed=None, room=None):
        self.room = room if room is not None else Archive()
        self.reporter = Reporter(self.room.spawn)
        self.guard = SightGuard(self.room)
        self.guards = [self.guard]
        self.run_stats = RunStats()
        self.progress = ArchiveProgress()
        self.case = LedgerCase(seed)
        self.sources_seen = set()
        self.bank_uv_recorded = False
        self.book_view = "shelf"
        self.selected_transfer = self.selected_reason = 0
        self.noise_time = self.boost = 0.0
        self.journal = Journal()
        self.ui = Interface()
        self.reading = None
        self.reading_kind = None
        self.map_open = self.journal_open = self.bag_open = self.puzzle_open = False
        self.journal_index = self.selected_book = self.selected_slot = 0
        self.puzzle_message = "같은 거래의 기록을 대조해 조작된 전표와 근거를 찾자."
        self.uv_on = False
        self.rehearsal = False
        self.caught = self.stage_complete = False
        self.next_room = None
        self.capturing_guard = None
        self.capture_reason = ""
        self.complete_time = 0.0
        self.toast = ""
        self.toast_time = 0.0
        self.focus_name = None
        self.focus_time = 0.0
        self.hide_exit = None
        self.journal.add("purpose", "기자의 취재 메모", "기부금이 개인 회사로 흘러간다는 제보를 받았다.",
                         "자정에 남문이 잠겼다. 북쪽 복원실로 나갈 길을 찾아야 한다.",
                         "WASD 이동 · E 조사 · J 취재 수첩")

    @property
    def modal_open(self):
        return bool(self.reading or self.map_open or self.journal_open or self.bag_open or self.puzzle_open)

    def notify(self, text):
        self.toast, self.toast_time = text, 3.0

    def read(self, title, *lines, kind=None):
        self.reading, self.reading_kind = (title, lines), kind
        self.reporter.stop()
        self.focus_name, self.focus_time = None, 0.0
        self.toast_time = 0.0

    def record(self, key, title, paragraphs):
        self.journal.add(key, title, *paragraphs)
        self.journal_index = list(self.journal.entries).index(key)

    def reveal_uv(self):
        self.progress.uv_clue_read = True
        self.record("uv-clue", "제보자의 UV 메모", UV_CLUE)
        self.read("제보자의 UV 메모", *UV_CLUE, kind="uv-revealed")

    def use_item(self):
        if self.reporter.hidden:
            self.notify("사물함 안에서는 도구를 사용할 수 없다.")
            return
        if self.selected_slot != 0 or not self.progress.uv_owned:
            self.notify("Tab 가방에서 1번 UV를 선택하자." if self.progress.uv_owned
                        else "북동쪽 책장에서 UV 키트를 먼저 찾자.")
            if self.puzzle_open:
                self.puzzle_message = self.toast
            return
        self.uv_on = not self.uv_on
        if self.uv_on and self.reading_kind in ("uv-note", "uv-revealed"):
            self.reveal_uv()
        elif self.puzzle_open and self.book_view == "document" and self.selected_book == 3:
            if self.uv_on:
                self.observe_bank()
        elif not self.reading:
            self.notify("UV 켜짐 · 메모와 은행 사본의 여백을 비춰 보자." if self.uv_on else "UV 꺼짐")

    def hide_in_locker(self):
        position = (self.reporter.x, self.reporter.y)
        for guard in self.guards:
            if guard.active and guard.delay <= 0 and guard.can_see(self.reporter, self.room):
                guard.notice_hiding(position)
        self.hide_exit = position
        self.reporter.hidden = True
        self.reporter.stop()
        self.uv_on = False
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
                self.complete("restoration")
            else:
                self.read("잠긴 북문", "복원실로 이어지는 문이다. 승인번호가 필요하다.",
                          "열람대의 관리 문서에서 개방표의 행방을 찾아보자.")
        elif item.name == "reading-table":
            already_read = self.room.map_clue_found
            self.room.read_note(self.reporter)
            if not already_read:
                self.record("map-note", "회계 담당자의 지도 쪽지", MAP_NOTE)
                self.read("제보자의 쪽지", *MAP_NOTE)
            elif self.progress.uv_owned:
                if self.uv_on or self.progress.uv_clue_read:
                    self.reveal_uv()
                else:
                    self.read("제보자의 보안 메모", "회계 담당자가 기자에게 남긴 쪽지다.",
                              "중요한 내용은 UV 잉크로 적어 일반 조명에서 보이지 않는다.",
                              "UV를 비추면 형광 글씨를 읽을 수 있다.", kind="uv-note")
            else:
                self.record("map-note", "회계 담당자의 지도 쪽지", MAP_NOTE)
                self.read("제보자의 쪽지", *MAP_NOTE)
        elif self.room.take_map(self.reporter):
            self.room.searched_shelves.add(item.name)
            self.record("map", "서고 지도 발견", ("남문 왼편 책장에서 서고 지도를 찾았다.",
                        "지도 여백에는 ‘북동쪽 책장 · UV 보관함’이라고 적혀 있다.",
                        "Caps Lock으로 지도를 펼칠 수 있다."))
            self.read("접힌 서고 지도", "책 사이에서 접힌 서고 지도를 꺼냈다.",
                      "여백의 필기: 북동쪽 책장에 UV 키트를 보관함.", "Caps Lock으로 위치를 확인할 수 있다.")
        elif item.name == "northeast-books":
            if not self.progress.uv_owned:
                self.progress.uv_owned = True
                self.selected_slot = 0
                self.guard.respond_to_noise((1240, 569))
                self.noise_time = 1.5
                self.record("uv", "UV 키트 사용법", ("북동쪽 책장의 보관함에서 UV를 챙겼다.",
                            "1번 장착 칸에 넣었다. R로 켜고 끌 수 있다.",
                            "열람대의 제보 메모에 UV를 비춰 보자.",
                            "보관함 소리를 들은 경비가 접근한다. 책장으로 시야를 끊자."))
                self.read("UV 키트 획득", "희미한 자줏빛이 나는 조사 도구다.",
                          "1번 장착 칸에 넣었다. R로 켜고 끈다.",
                          "열람대의 제보 메모에 비춰 보자.",
                          "걸쇠가 소리를 냈다. 경비가 보관함을 확인하러 온다.", kind="uv-item")
            else:
                self.read("비어 있는 보관함", "UV 키트는 이미 가방에 챙겼다.", "Tab 가방 · 1번 선택 · R 사용")
        elif item.name == "northwest-books":
            if self.progress.catalogue_read and not self.progress.bonus_record:
                self.progress.bonus_record = True
                self.record("bonus", "보조 기록 1 · 실소유자 사본", self.case.ownership_note())
                self.read("수취 계좌의 실소유자", *self.case.ownership_note(), "보조 기록 1 / 3 확보")
            else:
                self.progress.catalogue_read = True
                self.record("catalogue", "서류 보관 안내", CATALOGUE)
                self.read("서류 보관 안내", *CATALOGUE, "정리표 뒤쪽에 계좌 실소유자 사본이 덧대어져 있다.")
        elif item.name == "southeast-books":
            self.puzzle_open = True
            self.reporter.stop()
            self.puzzle_message = "같은 거래의 기록을 대조해 조작된 전표와 근거를 찾자."
        else:
            self.room.searched_shelves.add(item.name)
            if self.room.map_collected:
                result = "더 챙길 만한 것은 보이지 않는다."
            elif self.room.map_clue_found:
                result = "쪽지에 적힌 책장은 다른 곳인 듯하다."
            else:
                result = "이 많은 책을 무작정 뒤질 수는 없겠다."
            self.read("책장 조사", "오래된 장부와 먼지 쌓인 책이 빼곡하다.", result)

    def observe_bank(self):
        self.bank_uv_recorded = True
        self.record("source-3", "은행 사본 · UV 판독", self.case.source_note(3, True))
        self.puzzle_message = "여백의 실제 수취계좌를 수첩에 기록했다."

    def open_book(self):
        self.book_view = "document"
        self.sources_seen.add(self.selected_book)
        self.record(f"source-{self.selected_book}", SOURCE_NAMES[self.selected_book],
                    self.case.source_note(self.selected_book, self.bank_uv_recorded))
        self.puzzle_message = "자료는 전표 번호와 업체 이름으로 연결된다."
        if self.selected_book == 3 and self.uv_on:
            self.observe_bank()

    def submit_deduction(self):
        if len(self.sources_seen) < 4 or not self.bank_uv_recorded:
            self.puzzle_message = "자료 네 철과 은행 사본의 UV 여백을 증빙으로 남기자."
            return
        if not self.case.adjudicate(self.selected_transfer, self.selected_reason):
            self.puzzle_message = "이 거래의 문제를 설명할 근거가 맞지 않는다. 자료를 다시 대조하자."
            return
        self.progress.north_code_found = True
        self.room.searched_shelves.add("southeast-books")
        self.record("deduction", "취재 판단 · 미승인 계좌 송금", self.case.conclusion(self.selected_transfer))
        self.record("north-pass", "제보자의 북문 개방표 · 0719", NORTH_PASS)
        self.puzzle_open = False
        self.read("제보자의 봉투", *NORTH_PASS, kind="permit")

    def handle_puzzle_key(self, key):
        previous = (self.selected_transfer, self.selected_reason)
        if key == pico2d.SDLK_ESCAPE:
            self.puzzle_open = False
        elif key == pico2d.SDLK_SPACE:
            self.book_view = "document" if self.book_view == "deduction" else "deduction"
            if self.book_view == "document":
                self.open_book()
        elif self.book_view == "deduction":
            if key in (pico2d.SDLK_UP, pico2d.SDLK_w):
                self.selected_transfer = (self.selected_transfer - 1) % 3
            elif key in (pico2d.SDLK_DOWN, pico2d.SDLK_s):
                self.selected_transfer = (self.selected_transfer + 1) % 3
            elif key in (pico2d.SDLK_LEFT, pico2d.SDLK_a):
                self.selected_reason = (self.selected_reason - 1) % len(self.case.reasons)
            elif key in (pico2d.SDLK_RIGHT, pico2d.SDLK_d):
                self.selected_reason = (self.selected_reason + 1) % len(self.case.reasons)
            elif pico2d.SDLK_1 <= key <= pico2d.SDLK_3:
                self.selected_transfer = key - pico2d.SDLK_1
            elif key == pico2d.SDLK_e:
                self.submit_deduction()
        else:
            if key in (pico2d.SDLK_LEFT, pico2d.SDLK_a):
                self.selected_book = (self.selected_book - 1) % 4
                if self.book_view == "document": self.open_book()
            elif key in (pico2d.SDLK_RIGHT, pico2d.SDLK_d):
                self.selected_book = (self.selected_book + 1) % 4
                if self.book_view == "document": self.open_book()
            elif pico2d.SDLK_1 <= key <= pico2d.SDLK_4:
                self.selected_book = key - pico2d.SDLK_1
                if self.book_view == "document": self.open_book()
            elif key == pico2d.SDLK_e:
                self.open_book()
            elif key == pico2d.SDLK_r and self.book_view == "document" and self.selected_book == 3:
                self.use_item()
        if previous != (self.selected_transfer, self.selected_reason):
            self.puzzle_message = "선택한 전표와 근거를 E로 제출한다."
        return True

    def close_panels(self):
        self.reading = self.reading_kind = None
        self.map_open = self.journal_open = self.bag_open = self.puzzle_open = False
        self.focus_name, self.focus_time = None, 0.0

    def complete(self, destination):
        self.stage_complete = True
        self.next_room = destination
        self.complete_time = 0.0
        self.reporter.stop()
        self.uv_on = False

    def resume_room(self, *, from_north=False):
        self.stage_complete = False
        self.next_room = None
        self.complete_time = 0.0
        self.retry()
        self.toast_time = 0.0
        if from_north:
            gate = self.room.north_door
            gate.open_amount = 1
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
        self.caught, self.uv_on = False, False
        self.boost = 0.0
        self.reporter.speed_multiplier = 1.0
        self.capturing_guard = None
        self.capture_reason = ""
        self.notify("서고 입구로 돌아왔다. 발견한 기록은 남아 있다.")

    def handle_key(self, key):
        if self.stage_complete:
            if key == pico2d.SDLK_r:
                self.__init__()
            return key != pico2d.SDLK_ESCAPE
        if self.caught:
            if key == pico2d.SDLK_e:
                self.retry()
            return key != pico2d.SDLK_ESCAPE
        if key == pico2d.SDLK_j:
            self.journal_open = not self.journal_open
            self.bag_open = self.map_open = False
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
            self.map_open = False
            self.reporter.stop()
            return True
        if self.bag_open:
            if key == pico2d.SDLK_ESCAPE:
                self.bag_open = False
            elif key in (pico2d.SDLK_1, pico2d.SDLK_2):
                self.selected_slot = key - pico2d.SDLK_1
            elif key == pico2d.SDLK_r:
                self.bag_open = False
                self.use_item()
            return True
        if self.reading is not None:
            if key in (pico2d.SDLK_ESCAPE, pico2d.SDLK_e):
                self.reading = self.reading_kind = None
            elif key in (pico2d.SDLK_1, pico2d.SDLK_2):
                self.selected_slot = key - pico2d.SDLK_1
            elif key == pico2d.SDLK_r and self.reading_kind in ("uv-note", "uv-revealed"):
                self.use_item()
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
            self.use_item()
        elif key in (pico2d.SDLK_1, pico2d.SDLK_2):
            self.selected_slot = key - pico2d.SDLK_1
        return True

    def objective(self):
        if self.rehearsal:
            return "북문으로 복원실 진입"
        if self.progress.north_code_found:
            return "북문에서 개방표 제시"
        if self.progress.catalogue_read and self.progress.uv_clue_read:
            return "남동쪽 자료철에서 송금 대조"
        if self.progress.uv_clue_read:
            return "서류와 은행 실계좌 대조"
        if self.progress.uv_owned:
            return "열람대 제보 메모에 UV 사용"
        if self.room.map_collected:
            return "북동쪽 책장에서 UV 찾기"
        if self.room.map_clue_found:
            return "쪽지의 단서로 지도 찾기"
        return "열람대의 쪽지 조사"

    def update(self, dt, horizontal, vertical):
        self.toast_time = max(0, self.toast_time - dt)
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
        if not self.modal_open and not self.reporter.hidden:
            start = self.reporter.x, self.reporter.y
            self.reporter.update(dt, horizontal, vertical, self.room)
            if self.return_destination and self.room.crossed_south_passage(start, (self.reporter.x, self.reporter.y)):
                self.complete(self.return_destination)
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

    def update_exit_animation(self):
        if self.next_room in ("restoration", "gallery", "vault", "vault-return"):
            door = self.room.north_door
            t = min(1, self.complete_time / 0.78)
            door.open_amount = max(door.open_amount, t * t * (3 - 2 * t))

    def fail(self, reason):
        self.caught = True
        self.capture_reason = reason
        self.close_panels()
        self.uv_on = False
        self.reporter.stop()

    def update_guards(self, dt):
        for guard in self.guards:
            if guard.update(dt, self.reporter, self.room) and not self.rehearsal:
                self.capturing_guard = guard
                return True
        return False

    def handle_pointer(self, event):
        pass

    def draw_map(self):
        frame(208, 75, 864, 570)
        self.ui.heading.draw(242, 610, "서고 지도")
        self.ui.small.draw(1036, 610, "Caps Lock / Q  닫기", align="right")
        factor = 760 / 1672
        x_offset, y_offset = 260, 136
        self.room.draw_overview(x_offset, y_offset, 760)
        point = (self.room.locker.x, self.room.locker.y - 22) if self.reporter.hidden else (self.reporter.x, self.reporter.y)
        panel(x_offset + point[0] * factor - 5, y_offset + point[1] * factor - 5, 10, 10, (243, 211, 132))
        self.ui.map_label(640, 551, "북문")
        self.ui.map_label(640, 166, "남문")
        self.ui.map_label(340, 478, "사물함")
        self.ui.small.draw(244, 108, "금색 표시  현재 위치", (234, 210, 148))
        self.ui.small.draw(1036, 108, "책장과 벽  이동 불가", align="right")

    def interaction_text(self, item):
        names = {"reading-table": "중앙 열람대", "wall-locker": "벽면 사물함", "north-door": "복원실 북문",
                 "northwest-books": "장부 정리표", "northeast-books": "UV 보관함", "southeast-books": "송금 자료철", "southwest-books": "서고 책장"}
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
            return names[item.name], "제보 메모 보기" if self.progress.uv_owned and self.room.map_clue_found else "글 자세히 보기"
        if item.name == "southeast-books":
            return names[item.name], "자료 대조하기"
        title = names[item.name]
        if item.name == self.room.map_shelf and self.room.map_collected:
            title = "책장 · 지도 발견"
        elif item.name in self.room.searched_shelves:
            title = "책장 · 조사함"
        return title, "책장 조사하기"

    def draw_clear(self):
        self.ui.stage_clear(self.progress.bonus_record)

    def draw_caught(self):
        self.ui.caught()

    def draw_modal(self):
        return False

    def draw_noise(self):
        if self.noise_time > 0:
            self.ui.noise_ripple(1240, 569, self.noise_time)

    def draw_equipment(self):
        self.ui.equipment(self.progress.uv_owned, self.selected_slot, self.uv_on, boost=self.boost,
                          quiet=self.reporter.quiet)

    def floor_effect(self):
        pass

    def draw(self):
        self.room.draw(self.reporter, *self.guards, floor_overlay=self.floor_effect)
        if self.uv_on and not self.reporter.hidden:
            uv_beam(self.reporter, self.room)
        self.draw_noise()
        if self.stage_complete:
            if self.next_room in BACKTRACK_DESTINATIONS:
                alpha = 255 * min(1, self.complete_time / BACKTRACK_DURATION)
                panel(0, 0, 1280, 720, (9, 14, 16), alpha)
            elif self.complete_time >= 0.9:
                self.draw_clear()
            return
        if self.caught:
            self.draw_caught()
            return
        if self.draw_modal():
            return
        if self.journal_open:
            self.ui.notebook(self.journal, self.journal_index, self.reporter.x)
            return
        if self.bag_open:
            self.ui.bag(self.progress.uv_owned, self.selected_slot)
            return
        if self.map_open:
            self.draw_map()
            return
        if self.reading is not None:
            title, lines = self.reading
            self.ui.document(title, lines, self.reporter.x, kind=self.reading_kind)
            return
        if self.puzzle_open:
            self.ui.book_puzzle(self.case, self.book_view, self.selected_book, self.selected_transfer,
                                self.selected_reason, self.puzzle_message, self.reporter.x,
                                self.sources_seen, self.bank_uv_recorded, self.uv_on)
            return
        self.ui.room_heading(self.room.map_collected, self.room.name)
        self.ui.objective(self.objective())
        self.draw_equipment()
        if self.toast_time > 0:
            self.ui.toast(self.toast)
        if self.reporter.hidden:
            self.ui.hidden_locker(self.room.locker)
            return
        item = self.room.interaction(self.reporter)
        if item is not None:
            title, label = self.interaction_text(item)
            progress = self.focus_time / 0.16 if self.focus_name == item.name else 0
            self.ui.interaction(self.reporter, item, title, label, progress)
