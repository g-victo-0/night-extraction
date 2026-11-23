"""Presentation and feedback for the four original rooms; no new game mode."""
from collections import deque
from dataclasses import dataclass
import math
from pathlib import Path

import pico2d as p

from room import SCALE
from ui import LIGHT, MUTED, frame, panel


CHAPTERS = ("서고", "복원실", "감시회랑", "기밀문서고")
SUBTITLES = ("흩어진 전표에서 출구를 찾는다", "전원을 끊고 출입증을 복원한다",
             "순찰 사이로 승인 기록을 추적한다", "기밀문서를 확보하고 살아서 돌아간다")


@dataclass
class Notice:
    title: str
    kind: str = "취재 수첩에 기록"
    time: float = 0.0


class Feedback:
    def __init__(self):
        self.time = 0.0
        self.entry_time = 0.0
        self.objective = None
        self.objective_time = 0.0
        self.pending = deque()
        self.notice = None
        self.recorded = set()
        self.step_distance = 0.0
        self.step_pulse = 0.0
        self.sounds = {}

    def sound(self, name):
        # Unit tests and map tools do not create an audio device.
        if not p.SDL_WasInit(p.SDL_INIT_AUDIO):
            return
        if name not in self.sounds:
            try:
                sound = p.load_wav(str(Path(__file__).parent / "assets/sound" / (name + ".wav")))
                sound.set_volume(22 if name != "footstep" else 9)
                self.sounds[name] = sound
            except (OSError, AttributeError, RuntimeError):
                self.sounds[name] = None
        if self.sounds[name]:
            self.sounds[name].play()

    def record(self, key, title):
        if key in self.recorded:
            return
        self.recorded.add(key)
        self.pending.append(Notice(title))

    def update(self, dt, game):
        if game.modal_open or game.caught or game.stage_complete:
            return
        self.time += dt
        self.entry_time += dt
        objective = game.objective()
        if self.objective is not None and objective != self.objective:
            self.objective_time = 2.2
        self.objective = objective
        self.objective_time = max(0, self.objective_time - dt)
        if self.notice is None and self.pending:
            self.notice = self.pending.popleft()
            self.sound("discovery")
        if self.notice:
            self.notice.time += dt
            if self.notice.time >= 3.2:
                self.notice = None
        self.step_pulse = max(0, self.step_pulse - dt)

    def movement(self, distance, player):
        if not distance:
            return
        self.step_distance += distance
        if self.step_distance >= 58:
            self.step_distance %= 58
            self.step_pulse = .42
            if not player.quiet:
                self.sound("footstep")

    @staticmethod
    def progress(game):
        if game.room.name == "서고":
            return "송금 전표", len(game.archive_paper.found), 4
        if game.room.name == "복원실":
            return "전원 / 조각 / 출입증", sum((not game.room.power,
                                               len(game.fragments) == 2, game.badge)), 3
        if game.room.name == "감시회랑":
            if game.returning:
                return "문서 / 열쇠 / 비상문", sum((game.campaign.documents,
                                                   game.campaign.key, game.stage_complete)), 3
            return "기록 / 원판 / 승인서", sum((len(game.dial.found) == 2,
                                                 game.solved, game.permit)), 3
        return "봉인표 / 금고 / 문서", sum((game.known, game.safe_open,
                                             game.campaign.documents)), 3

    def draw_world(self, game):
        """Show real suspicion and search states at each guard's position."""
        for guard in game.guards:
            if not guard.active:
                continue
            value = max(0, min(1, guard.suspicion))
            state = guard.state
            if value <= .02 and state not in ("search", "chase"):
                continue
            x, y = guard.x * SCALE, guard.y * SCALE + 59
            color = (234, 174, 104) if state == "chase" else (213, 207, 164)
            label = "추격" if state == "chase" else "수색" if state == "search" else "의심"
            panel(x - 24, y - 3, 48, 5, (14, 23, 29), 225)
            panel(x - 23, y - 2, 46 * (1 if state == "chase" else value), 3, color, 240)
            game.ui.small.draw(x, y + 12, label, color, "center")

        if self.step_pulse and game.reporter.moving and not game.reporter.hidden:
            renderer = p.clear_canvas.__globals__["renderer"]
            t = 1 - self.step_pulse / .42
            radius = (10 + 15 * t) * (.55 if game.reporter.quiet else 1)
            alpha = round(65 * (1 - t))
            p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
            p.SDL_SetRenderDrawColor(renderer, 183, 199, 192, alpha)
            points = [p.SDL_Point(round(game.reporter.x * SCALE + math.cos(i * math.tau / 32) * radius),
                                  round(720 - game.reporter.y * SCALE + math.sin(i * math.tau / 32) * radius * .45))
                      for i in range(33)]
            p.SDL_RenderDrawLines(renderer, (p.SDL_Point * len(points))(*points), len(points))
            p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)

    def draw_hud(self, game):
        ui = game.ui
        chapter = CHAPTERS.index(game.room.name) if game.room.name in CHAPTERS else 0
        # A small route under the room heading, rather than a second objective panel.
        panel(22, 608, 334, 34, (13, 23, 29), 220)
        for i, label in enumerate(CHAPTERS):
            x = 24 + 83 * i
            color = (222, 204, 161) if i == chapter else (110, 133, 132)
            panel(x, 636, 73, 2, color, 225 if i == chapter else 80)
            ui.small.draw(x + 36, 623, label, color, "center")

        player = game.reporter
        chasing = any(g.active and g.state == "chase" for g in game.guards)
        suspicious = any(g.active and g.suspicion > .1 for g in game.guards)
        searching = any(g.active and g.state == "search" for g in game.guards)
        if player.hidden:
            status, hint, color = "은신 중", "경비가 떠날 때까지 기다리기", (156, 197, 176)
        elif chasing:
            status, hint, color = "추격 중", "책장으로 시야를 끊으세요", (234, 174, 104)
        elif suspicious:
            status, hint, color = "시선 감지", "빛의 범위에서 벗어나세요", (223, 207, 157)
        elif searching:
            status, hint, color = "주변 수색", "Shift 조용히 이동", (203, 200, 169)
        else:
            status = "조용히 이동" if player.quiet else "이동 중" if player.moving else "주변 관찰"
            hint, color = "Shift 조용히 이동", (151, 180, 177)
        frame(1006, 24, 250, 64, (15, 25, 31), 230)
        panel(1019, 62, 4, 8, color)
        ui.small.draw(1033, 66, status, color)
        ui.small.draw(1020, 44, hint, MUTED)
        if self.objective_time > 0:
            ui.small.draw(1245, 643, "목표 갱신", (167, 204, 180), "right",
                          alpha=round(255 * min(1, self.objective_time)))
        label, count, total = self.progress(game)
        width = min(420, ui.small.measure(label)[0] + total * 22 + 30)
        left = 1256 - width
        frame(left, 610, width, 28, (15, 25, 31), 215)
        ui.small.draw(left + 12, 625, label, MUTED)
        for i in range(total):
            panel(1240 - total * 19 + i * 19, 621, 13, 5,
                  (175, 199, 164) if i < count else (51, 68, 70))

        if self.notice is not None:
            notice = self.notice
            alpha = round(255 * min(1, notice.time / .16, (3.2 - notice.time) / .35))
            x = 1256 - 336 + (1 - min(1, notice.time / .2)) * 18
            frame(x, 530, 336, 64, (18, 30, 34), alpha=alpha)
            panel(x + 12, 545, 3, 33, (157, 184, 156), alpha)
            ui.small.draw(x + 27, 572, notice.kind, (157, 184, 156), alpha=alpha)
            ui.small.draw(x + 27, 550, ui.small.fit(notice.title, 293), LIGHT, alpha=alpha)
        elif self.entry_time < 2.8:
            alpha = round(230 * min(1, self.entry_time / .3, (2.8 - self.entry_time) / .55))
            frame(392, 546, 496, 65, (14, 24, 29), alpha=alpha)
            ui.small.draw(640, 590, f"{chapter + 1:02}  {game.room.name}", (218, 199, 158), "center", alpha=alpha)
            ui.small.draw(640, 565, SUBTITLES[chapter], MUTED, "center", alpha=alpha)
