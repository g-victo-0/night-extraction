"""Shared late campaign gameplay, detection and alarm feedback."""
from dataclasses import dataclass
import math

import pico2d as p

from direction import DIRECTIONS
from game import Game
from guard import SightGuard
from room import Archive, SCALE
from ui import DARK, LIGHT, MUTED, frame, panel


@dataclass
class Campaign:
    alarm: bool = False
    documents: bool = False
    key_hint: bool = False
    key: bool = False
    ampoule: bool = False
    decoy: bool = False


class CampaignRoom(Game):
    def __init__(self, previous, layout, campaign):
        super().__init__(room=Archive(layout))
        self.progress = previous.progress
        self.run_stats = previous.run_stats
        self.journal = previous.journal
        self.campaign = campaign
        self.special = None
        self.prompt = ""
        self.next_room = None
        self.alarm_time = self.noise_time = self.boost = 0.0
        self.sound_at = None
        self.alarm_audio = True
        self.returning = False
        self.hearing_guard = None
        self.reserve = None
        if self.room.layout.get("hearingPatrol"):
            self.hearing_guard = SightGuard(self.room, self.room.layout["hearingPatrol"])
            self.guards.append(self.hearing_guard)
        self.targets = {item.name: item for item in self.room.targets}

    @property
    def modal_open(self):
        return bool(super().modal_open or self.special)

    def close_panels(self):
        super().close_panels()
        self.special = None

    def retry(self):
        super().retry()
        if self.returning:
            self.reporter.x, self.reporter.y = self.room.layout["returnSpawn"]
            self.reporter.direction = "down"
        self.boost = 0
        self.notify(f"{self.room.name}에서 다시 시도한다. 확보한 기록과 물건은 그대로다.")

    def reinforcement(self):
        if self.reserve is None:
            self.reserve = SightGuard(self.room, self.room.layout["reservePatrol"])
            self.reserve.delay = 2
            self.guards.append(self.reserve)

    def noise(self, position):
        self.sound_at, self.noise_time = position, 3
        if self.hearing_guard:
            self.hearing_guard.hear(position, lure=True)
        if self.reserve:
            x, y = position
            # A second responder checks the other side of the sound source.
            for offset in (-55, 55):
                flank = (x + offset, y + 24)
                if self.room.movement_clear(position, flank):
                    self.reserve.hear(flank, lure=True)
                    break

    def utility_label(self):
        if self.campaign.ampoule:
            return "질주 앰풀"
        if self.campaign.decoy:
            return "소음탄"
        return "빈 장착 칸"

    def use_item(self):
        if self.selected_slot == 0:
            super().use_item()
        elif self.reporter.hidden or self.reading:
            self.notify("이 상태에서는 사용할 수 없다.")
        elif self.campaign.ampoule:
            self.campaign.ampoule = False
            self.boost = 4
            self.notify("질주 · 4초간 이동 속도 증가")
        elif self.campaign.decoy:
            dx, dy = DIRECTIONS[self.reporter.direction]
            pos = self.reporter.x, self.reporter.y
            distance = 0
            for step in range(20, 221, 20):
                end = pos[0] + dx * step, pos[1] + dy * step
                if not self.room.movement_clear(pos, end):
                    break
                distance = step
            if distance < 40:
                self.notify("앞이 막혀 있다.")
                return
            self.campaign.decoy = False
            self.noise((pos[0] + dx * distance, pos[1] + dy * distance))
        else:
            self.notify("2번 장착 칸은 비어 있다.")

    def update_exit_animation(self):
        if self.next_room in ("vault", "vault-return"):
            super().update_exit_animation()

    def update_guards(self, dt):
        guard = self.hearing_guard
        player = self.reporter
        hearing_range = 60 if player.quiet else 158
        if guard and player.moving and not player.hidden and not self.modal_open:
            position = (player.x, player.y)
            origin = (guard.x, guard.y)
            if math.dist(origin, position) < hearing_range and self.room.line_clear(origin, position):
                guard.hear(position)
        return super().update_guards(dt)

    def update(self, dt, horizontal, vertical):
        if not self.caught:
            self.boost = max(0, self.boost - dt)
        self.reporter.speed_multiplier = 1.4 if self.boost else 1
        if self.campaign.alarm and not self.stage_complete:
            self.alarm_time += dt
        super().update(dt, horizontal, vertical)

    def handle_key(self, key):
        if self.stage_complete:
            return key != p.SDLK_ESCAPE
        if self.special:
            if key == p.SDLK_ESCAPE:
                self.special = None
            elif key == p.SDLK_j and self.special != "seal":
                self.special = None
                return super().handle_key(key)
            else:
                self.special_key(key)
            return True
        return super().handle_key(key)

    def special_key(self, key):
        pass

    def open_special(self, name, prompt):
        self.special, self.prompt = name, prompt
        self.reporter.stop()

    def complete(self, destination):
        self.stage_complete = True
        self.complete_time = 0
        self.next_room = destination
        self.reporter.stop()
        self.uv_on = False

    def draw_map(self):
        frame(208, 75, 864, 570)
        self.ui.heading.draw(242, 610, self.room.name + " 도면")
        self.ui.small.draw(1036, 610, "Caps Lock / Esc 닫기", align="right")
        x, y, width = 260, 136, 760
        factor = width / 1672
        self.room.draw_overview(x, y, width)
        for name, label in self.map_labels().items():
            item = self.targets[name]
            self.ui.map_label(x + item.x * factor, y + item.y * factor + 13, label)
        panel(x + self.reporter.x * factor - 4, y + self.reporter.y * factor - 4, 8, 8, (245, 207, 123))
        self.ui.small.draw(244, 108, "금색 표시 · 내 위치", MUTED)

    def map_labels(self):
        return {"north-door": "북쪽", "wall-locker": "사물함"}

    def draw_modal(self):
        if self.bag_open and not self.journal_open:
            self.ui.bag(self.progress.uv_owned, self.selected_slot, self.utility_label())
            return True
        return False

    def draw_noise(self):
        if self.sound_at and self.noise_time > 0:
            x, y = self.sound_at
            self.ui.noise_ripple(x, y, self.noise_time, duration=3)

    def draw_equipment(self):
        self.ui.equipment(self.progress.uv_owned, self.selected_slot, self.uv_on,
                          self.utility_label(), self.boost, self.reporter.quiet)

    def draw(self, show_guard_status=True):
        super().draw(show_guard_status)
        if self.campaign.alarm and not self.stage_complete:
            strength = 25 + 18 * (1 + math.sin(self.alarm_time * 6))
            for x, y, w, h in ((0, 0, 14, 720), (1266, 0, 14, 720),
                               (0, 0, 1280, 14), (0, 706, 1280, 14)):
                panel(x, y, w, h, (199, 42, 31), strength + 36)
            for x in (565, 714):
                for radius in range(21, 3, -3):
                    panel(x - radius, 651 - radius, 2 * radius, 2 * radius,
                          (234, 47, 25), strength * (22 - radius) / 75)
                panel(x - 5, 647, 10, 9, (168, 46, 29), 150 + strength)
                panel(x - 3, 650, 6, 4, (255, 165, 100), 110 + strength)
            frame(544, 667, 192, 35, (74, 26, 26))
            self.ui.small.draw(640, 685, "침입자 발생", (255, 190, 158), "center")

    def draw_clear(self):
        frame(320, 235, 640, 250)
        self.ui.heading.draw(640, 427, self.room.name + " 통과", align="center")
        self.ui.body.draw(640, 363, "북문 너머 기밀문서고", align="center")
        self.ui.small.draw(640, 290, "E  기밀문서고 진입    Esc  타이틀로", MUTED, "center")
