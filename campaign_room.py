"""Shared late campaign gameplay, detection and alarm feedback."""
from dataclasses import dataclass
from math import tau

import pico2d as p

from direction import DIRECTIONS
from effects import alarm_lighting
from game import Game
from guard import SightGuard
from room import ASSETS, Archive, SCALE
from ui import DARK, LIGHT, MUTED, frame, panel


@dataclass
class Campaign:
    alarm: bool = False
    documents: bool = False
    key_hint: bool = False
    key: bool = False
    ampoule: bool = False
    decoy: bool = False
    equipped_utility: str | None = None


@dataclass
class DecoyThrow:
    start: tuple[float, float]
    target: tuple[float, float]
    elapsed: float = 0.0


class CampaignRoom(Game):
    FOOTSTEP_RADIUS = 158
    QUIET_FOOTSTEP_RADIUS = 60
    LOUD_NOISE_RADIUS = 425
    DECOY_FLIGHT_TIME = 0.38

    def __init__(self, previous, layout, campaign):
        super().__init__(room=Archive(layout))
        self.progress = previous.progress
        self.run_stats = previous.run_stats
        self.journal = previous.journal
        self.campaign = campaign
        self.special = None
        self.prompt = ""
        self.alarm_time = 0.0
        self.sound_at = None
        self.decoy_throw = None
        self.decoy_sound = None
        self.returning = False
        self.hearing_guard = None
        self.footsteps_audible = False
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
        self.sound_at, self.noise_time = None, 0.0
        self.decoy_throw = None
        self.footsteps_audible = False
        self.notify(f"{self.room.name}에서 다시 시도한다. 확보한 기록과 물건은 그대로다.")

    def reinforcement(self):
        if self.reserve is None:
            self.reserve = SightGuard(self.room, self.room.layout["reservePatrol"])
            self.reserve.delay = 2
            self.guards.append(self.reserve)

    def noise(self, position):
        self.sound_at, self.noise_time = position, 3
        if self.hearing_guard and self.hearing_guard.hears(position, self.LOUD_NOISE_RADIUS):
            self.hearing_guard.investigate_sound(position, lure=True)
        if self.reserve:
            x, y = position
            # A second responder checks the other side of the sound source.
            for offset in (-55, 55):
                flank = (x + offset, y + 24)
                if self.room.movement_clear(position, flank):
                    self.reserve.hear(flank, lure=True)
                    break

    def utility_items(self):
        return tuple(item for item in ("ampoule", "decoy") if getattr(self.campaign, item))

    def equipped_utility(self):
        items = self.utility_items()
        if self.campaign.equipped_utility in items:
            return self.campaign.equipped_utility
        return items[0] if items else None

    def equip_utility(self, item):
        if item in self.utility_items():
            self.campaign.equipped_utility = item
            self.selected_slot = 1

    def use_item(self):
        if self.selected_slot == 0:
            return super().use_item()
        if self.reporter.hidden or self.reading:
            self.notify("이 상태에서는 사용할 수 없다.")
            return
        item = self.equipped_utility()
        if item == "ampoule":
            self.campaign.ampoule = False
            self.boost = 4
            self.notify("질주 · 4초간 이동 속도 증가")
        elif item == "decoy":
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
            self.decoy_throw = DecoyThrow(pos, (pos[0] + dx * distance, pos[1] + dy * distance))
        else:
            self.notify("2번 장착 칸은 비어 있다.")

    def update_guards(self, dt):
        guard = self.hearing_guard
        player = self.reporter
        if guard:
            position = (player.x, player.y)
            radius = self.QUIET_FOOTSTEP_RADIUS if player.quiet else self.FOOTSTEP_RADIUS
            audible = (player.moving and not player.hidden and not self.modal_open
                       and guard.hears(position, radius))
            if audible and not self.footsteps_audible:
                guard.investigate_sound(position)
            self.footsteps_audible = audible
        return super().update_guards(dt)

    def update(self, dt, horizontal, vertical):
        if self.campaign.alarm and not self.stage_complete:
            self.alarm_time += dt
        if self.decoy_throw and not (self.caught or self.stage_complete):
            self.decoy_throw.elapsed += dt
            if self.decoy_throw.elapsed >= self.DECOY_FLIGHT_TIME:
                self.noise(self.decoy_throw.target)
                self.play_decoy_impact()
                self.decoy_throw = None
        super().update(dt, horizontal, vertical)

    def play_decoy_impact(self):
        if self.decoy_sound is None:
            try:
                self.decoy_sound = p.load_wav(str(ASSETS / "sound/decoy-impact.wav"))
                self.decoy_sound.set_volume(35)
            except OSError:
                return
        self.decoy_sound.play()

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
        if self.bag_open and not self.journal_open and key in (p.SDLK_a, p.SDLK_LEFT, p.SDLK_d, p.SDLK_RIGHT):
            items = self.utility_items()
            if items:
                self.equip_utility(items[0 if key in (p.SDLK_a, p.SDLK_LEFT) else -1])
            return True
        return super().handle_key(key)

    def handle_bag_click(self, event):
        if not (self.bag_open and not self.journal_open and not self.special):
            return False
        if event.type == p.SDL_MOUSEBUTTONDOWN and event.button == p.SDL_BUTTON_LEFT:
            hit = self.ui.bag_choice(event.x, 719 - event.y, self.utility_items())
            if hit is not None:
                self.selected_slot, item = hit
                if item:
                    self.equip_utility(item)
        return True

    def special_key(self, key):
        pass

    def open_special(self, name, prompt):
        self.special, self.prompt = name, prompt
        self.reporter.stop()

    def draw_map(self):
        frame(208, 75, 864, 570)
        self.ui.heading.draw(242, 610, self.room.name + " 도면")
        self.ui.small.draw(1036, 610, "Caps Lock / Q 닫기", align="right")
        x, y, width = 260, 136, 760
        factor = width / 1672
        self.room.draw_overview(x, y, width)
        for name, label in self.map_labels().items():
            item = self.targets[name]
            self.ui.map_label(x + item.x * factor, y + item.y * factor + 13, label)
        passage = self.room.south_passage
        if passage:
            self.ui.map_label(x + passage.x * factor, y + passage.y * factor, "이전 구역")
        panel(x + self.reporter.x * factor - 4, y + self.reporter.y * factor - 4, 8, 8, (245, 207, 123))
        self.ui.small.draw(244, 108, "금색 표시 · 내 위치", MUTED)

    def map_labels(self):
        return {"north-door": "북쪽", "wall-locker": "사물함"}

    def draw_modal(self):
        if self.bag_open and not self.journal_open:
            self.ui.bag(self.progress.uv_owned, self.selected_slot, self.utility_items(), self.equipped_utility())
            return True
        return False

    def draw_noise(self):
        if self.sound_at and self.noise_time > 0:
            x, y = self.sound_at
            self.ui.noise_ripple(x, y, self.noise_time, duration=3)
        if self.decoy_throw:
            throw = self.decoy_throw
            t = min(1, throw.elapsed / self.DECOY_FLIGHT_TIME)
            x = throw.start[0] + (throw.target[0] - throw.start[0]) * t
            y = throw.start[1] + (throw.target[1] - throw.start[1]) * t
            lift = 15 * (1 - t) + 108 * t * (1 - t)
            _, icon = self.ui.utility_items["decoy"]
            self.ui.item_icon(icon, x * SCALE, (y + lift) * SCALE, 30, 30, angle=t * tau)

    def draw_equipment(self):
        self.ui.equipment(self.progress.uv_owned, self.selected_slot, self.uv_on,
                          self.equipped_utility(), self.boost, self.reporter.quiet, show_utility=True)

    def floor_effect(self):
        if self.campaign.alarm:
            alarm_lighting(self.room, self.alarm_time)

    def draw(self):
        super().draw()
        if self.campaign.alarm and not self.stage_complete:
            frame(559, 669, 162, 29, (35, 27, 24))
            panel(569, 680, 4, 6, (193, 104, 65))
            self.ui.small.draw(648, 684, "침입자 발생", (231, 173, 125), "center")

    def draw_clear(self):
        frame(320, 235, 640, 250)
        self.ui.heading.draw(640, 427, self.room.name + " 통과", align="center")
        self.ui.body.draw(640, 363, "북문 너머 기밀문서고", align="center")
        self.ui.small.draw(640, 290, "E  기밀문서고 진입    Esc  일시정지", MUTED, "center")
