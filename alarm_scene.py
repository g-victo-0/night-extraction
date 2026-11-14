"""In-engine alarm cut. Actors stay in the room when control returns."""
import math
from pathlib import Path

import pico2d as p

from room import SCALE
from ui import LIGHT, MUTED, panel


class AlarmScene:
    DURATION = 3.8
    RUN_START = 1.35
    ENTRANCE = (835, 126)
    RESERVE_GOAL = (1120, 331)
    PARTNER_GOAL = (650, 715)

    def __init__(self, vault):
        self.vault = vault
        self.time = 0.0
        self.target = None
        self.audio = None
        self.cue_played = False
        guard = vault.reserve
        guard.x, guard.y = self.ENTRANCE
        guard.direction = "up"
        guard.path_goal = None
        self.goal = self.RESERVE_GOAL
        if vault.room.blocks(*self.ENTRANCE) or vault.room.blocks(*self.goal):
            # Keep edited maps playable if the entry corridor has been moved.
            guard.reset()
            self.goal = guard.route[1]

    def update(self, dt, play_audio=True):
        previous = self.time
        self.time = min(self.DURATION, self.time + dt)
        if self.time >= self.RUN_START and not self.cue_played:
            self.cue_played = True
            if self.vault.alarm_audio and play_audio:
                try:
                    self.audio = p.load_wav(str(Path(__file__).parent / "assets/sound/alarm-entry.wav"))
                    self.audio.set_volume(40)
                    self.audio.play()
                except (OSError, AttributeError):
                    self.audio = None
        run_dt = self.time - max(previous, self.RUN_START)
        if run_dt > 0:
            self.vault.reserve.move_to(self.goal, 253, run_dt)
            partner = self.vault.guard
            if not self.vault.room.blocks(*self.PARTNER_GOAL):
                partner.move_to(self.PARTNER_GOAL, 209, run_dt)
        return self.time >= self.DURATION

    def camera(self):
        t = self.time
        if t < .98:
            player = self.vault.reporter
            return 1.67 + .13 * t, player.x * SCALE, 89
        if t < 2.87:
            guard = self.vault.reserve
            return 1.55, guard.x * SCALE, 720 - guard.y * SCALE - 50
        fraction = min(1.0, (t - 2.87) / (self.DURATION - 2.87))
        ease = fraction * fraction * (3 - 2 * fraction)
        return 1 + .43 * (1 - ease), 640, 240

    def draw(self):
        renderer = p.clear_canvas.__globals__["renderer"]
        if self.target is None:
            self.target = p.SDL_CreateTexture(renderer, p.SDL_PIXELFORMAT_RGBA8888,
                                               p.SDL_TEXTUREACCESS_TARGET, 1280, 720)
        previous = p.SDL_GetRenderTarget(renderer)
        if self.target and p.SDL_SetRenderTarget(renderer, self.target) == 0:
            try:
                p.clear_canvas()
                self.vault.room.draw(self.vault.reporter, *self.vault.guards)
            finally:
                p.SDL_SetRenderTarget(renderer, previous)
            zoom, x, y = self.camera()
            w, h = round(1280 / zoom), round(720 / zoom)
            source = p.SDL_Rect(round(max(0, min(1280 - w, x - w / 2))),
                                round(max(0, min(720 - h, y - h / 2))), w, h)
            p.SDL_RenderCopy(renderer, self.target, source, None)
        else:
            self.vault.room.draw(self.vault.reporter, *self.vault.guards)

        t = self.time
        if t >= .98:
            pulse = (1 + math.cos((t - .98) * math.tau / 1.15)) / 2
            fade = min(1, (self.DURATION - t) / .35)
            panel(0, 0, 1280, 720, (155, 18, 13), (15 + 49 * pulse) * fade)
        bars = round(75 * min(1, max(0, (self.DURATION - t) * 4)))
        panel(0, 0, 1280, bars, (6, 9, 13))
        panel(0, 720 - bars, 1280, bars, (6, 9, 13))
        if t < .98:
            self.vault.ui.envelope_image.draw(482, 41, 51, 51)
        if t < 1.63:
            text = "기밀문서 확보" if t < .98 else "침입자 발생"
            color = LIGHT if t < .98 else (249, 167, 137)
            self.vault.ui.heading.draw(640, 43, text, color, "center")
        elif t < 3.35:
            self.vault.ui.body.draw(640, 43, "남쪽 통로  /  증원 도착", LIGHT, "center")
        if bars > 45:
            self.vault.ui.small.draw(1246, 31, "Space 건너뛰기", MUTED, "right")

    def close(self):
        if self.target:
            p.SDL_DestroyTexture(self.target)
            self.target = None
