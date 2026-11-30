"""The east gate escape and the reporter's first edition."""

import math
from math import ceil

import pico2d

from effects import alarm_lighting
from photo import read_pixels, save_png
from escape_gate import draw_east_gate
from room import SCALE, WIDTH
from scene_camera import SceneCamera
from ui import INK, LIGHT, MUTED, PAPER, Text, panel


NIGHT = (10, 15, 18)
RUST = (126, 53, 37)


def ramp(time, start, end):
    progress = max(0.0, min(1.0, (time - start) / (end - start)))
    return progress * progress * (3 - 2 * progress)


class EndingScene:
    DURATION = 7.4
    GATE_READY = 1.27
    WORLD_CUT = 3.24
    CAMERA_LOOKAHEAD = 206
    SPIN = .85
    # The paper and its shadow, in bottom-left canvas coordinates.
    PAGE_RECT = (246, 137, 792, 454)

    def __init__(self, game, gate):
        self.game = game
        self.gate = gate
        self.camera = SceneCamera(right_extension=self.CAMERA_LOOKAHEAD)
        self.reporter = game.reporter
        self.start = self.reporter.x, self.reporter.y
        self.time = 0.0
        self.headline = Text(38)
        self.page = None
        self.page_failed = False
        self.reporter.direction = "right"
        self.pursuers = [guard for guard in sorted(game.guards, key=lambda guard: guard.y)
                         if guard.active]
        for guard in game.guards:
            guard.moving = False

    def update(self, dt):
        if self.time < self.WORLD_CUT <= self.time + dt:
            self.game.feedback.sound("press")
        self.time += dt
        align = ramp(self.time, 0.0, .46)
        approach_x = max(self.start[0], self.gate.x - 27)
        travel = max(0.0, min(1.0, (self.time - self.GATE_READY) / 1.72))
        x = self.start[0] + (approach_x - self.start[0]) * align + (WIDTH + 137 - approach_x) * travel
        y = self.start[1] + (self.gate.y - 14 - self.start[1]) * align
        dx, dy = x - self.reporter.x, y - self.reporter.y
        self.reporter.x, self.reporter.y = x, y
        if dx or dy:
            self.reporter.animate_travel(dx, dy)
        else:
            self.reporter.stop()
            self.reporter.direction = "right"
        if self.time < self.WORLD_CUT:
            for index, guard in enumerate(self.pursuers):
                delay = .84 + .12 * index
                step = min(dt, self.time - delay)
                if step > 0:
                    guard.move_to((self.gate.x - 132 - 20 * index,
                                   self.gate.y - 54 + 61 * index), 156, step)
        return self.time >= self.DURATION

    def draw(self):
        if self.time < self.WORLD_CUT:
            self.draw_escape()
        else:
            self.draw_edition()
            self.game.ui.small.draw(36, 29, "S  1면을 사진 폴더에 저장", MUTED)
            message = getattr(self.game, "export_message", "")
            if message:
                self.game.ui.small.draw(640, 29, message, LIGHT, "center")
        self.game.ui.small.draw(1244, 29, "Space  건너뛰기", MUTED, "right")

    def draw_escape(self):
        game = self.game
        settle = ramp(self.time, 0, .66)
        look_ahead = ramp(self.time, .1, .91)
        camera_x = self.gate.x * SCALE - 220 + self.CAMERA_LOOKAHEAD * look_ahead
        self.camera.draw(lambda: game.room.draw(self.reporter, *game.guards,
                                                floor_overlay=self.draw_exit_floor),
                         1.17 + .43 * settle, camera_x,
                         720 - (self.gate.y + 25) * SCALE)
        panel(0, 0, 1280, 58, NIGHT)
        panel(0, 662, 1280, 58, NIGHT)
        game.ui.small.draw(36, 29, "감시회랑  /  동쪽 비상문", LIGHT)
        panel(0, 0, 1280, 720, NIGHT, 255 * ramp(self.time, 2.56, self.WORLD_CUT))

    def draw_exit_floor(self):
        room = self.game.room
        stone = room.image
        tile = 40
        # Continue the corridor on the cutscene canvas so the camera can show both
        # sides of the hinge without revealing the edge of the normal play area.
        panel(1280, 0, self.CAMERA_LOOKAHEAD, 720, NIGHT)
        bottom, top = 410, 538
        for index in range(8):
            x = 1240 + 5 * index
            opacity = round(255 * ((index + 1) / 8) ** 2)
            panel(x, 0, 5, bottom * SCALE, NIGHT, opacity)
            panel(x, top * SCALE, 5, 720 - top * SCALE, NIGHT, opacity)
        for index in range(ceil(self.CAMERA_LOOKAHEAD / (tile * SCALE))):
            left = WIDTH + index * tile
            stone.clip_draw(stone.w - tile, bottom, tile, top - bottom, (left + tile / 2) * SCALE,
                            (bottom + top) * SCALE / 2, tile * SCALE + 1, (top - bottom) * SCALE)
            panel(left * SCALE, bottom * SCALE, tile * SCALE + 1, (top - bottom) * SCALE,
                  NIGHT, min(250, 25 + 34 * index))
        draw_east_gate(room, self.gate, ramp(self.time, .49, self.GATE_READY))
        if self.game.campaign.alarm:
            alarm_lighting(self.game.room, self.game.alarm_time + self.time)

    def ensure_page(self):
        """Draw the front page once into its own texture and keep a PNG copy for the scrapbook."""
        if self.page is not None or self.page_failed:
            return self.page
        renderer = pico2d.clear_canvas.__globals__.get("renderer")
        target = renderer and pico2d.SDL_CreateTexture(renderer, pico2d.SDL_PIXELFORMAT_ABGR8888,
                                                       pico2d.SDL_TEXTUREACCESS_TARGET, 1280, 720)
        if not target:
            self.page_failed = True
            return None
        previous = pico2d.SDL_GetRenderTarget(renderer)
        if pico2d.SDL_SetRenderTarget(renderer, target) != 0:
            pico2d.SDL_DestroyTexture(target)
            self.page_failed = True
            return None
        try:
            pico2d.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
            pico2d.SDL_RenderClear(renderer)
            self.draw_page()
            folder = self.game.album.folder
            area = read_pixels(self.PAGE_RECT) if folder is not None else None
            if area is not None and save_png(*area, folder / "front-page.png"):
                self.game.front_page_file = str(folder / "front-page.png")
        finally:
            pico2d.SDL_SetRenderTarget(renderer, previous)
        pico2d.SDL_SetTextureBlendMode(target, pico2d.SDL_BLENDMODE_BLEND)
        self.page = pico2d.Image(target)
        return self.page

    def draw_edition(self):
        panel(0, 0, 1280, 720, NIGHT)
        page = self.ensure_page()
        if page is None:
            self.draw_page()
            return
        # The page spins in from the press and lands with a small bounce.
        time = self.time - self.WORLD_CUT
        progress = min(1.0, time / self.SPIN)
        settle = 1 - (1 - progress) ** 3
        angle = (1 - settle) * math.tau * 2.25
        scale = .06 + .94 * settle
        bounce = 0.0
        if time > self.SPIN:
            after = time - self.SPIN
            bounce = 8 * math.exp(-after * 12) * math.sin(after * 55)
        page.composite_draw(angle, "", 640, 360 + bounce, 1280 * scale, 720 * scale)
        if time > self.SPIN:
            panel(0, 0, 1280, 720, (255, 248, 230), 120 * max(0.0, 1 - (time - self.SPIN) / .18))

    def draw_page(self):
        ui = self.game.ui
        page = self.game.edition()
        count = self.game.bonus_records()
        panel(258, 141, 780, 436, (4, 9, 12))
        panel(250, 151, 780, 436, PAPER)
        panel(286, 509, 708, 3, INK)
        panel(286, 501, 708, 1, INK)
        ui.small.draw(286, 545, "새벽판", RUST)
        ui.heading.draw(640, 546, "새벽일보", INK, "center")
        ui.small.draw(994, 545, "사회면", INK, "right")
        rows = self.headline_rows(page.headline)
        top = 476 if len(rows) == 2 else 462
        for index, row in enumerate(rows):
            self.headline.draw(286, top - 42 * index, row, INK)
        y = top - 42 * len(rows) - 6
        if page.subhead:
            ui.small.draw(286, y, page.subhead, RUST)
            y -= 26
        for row in ui.small.wrap(page.lead, 708)[:2]:
            ui.small.draw(286, y, row, INK)
            y -= 21
        photos = self.game.album.front_page()
        source = f"현장 사진 {len(photos)}장  /  기밀문서  /  보조 기록 {count}건"
        if page.verified:
            source += "  ·  교차 검증"
        ui.small.draw(286, 322, source, RUST)
        panel(286, 309, 708, 1, (160, 135, 101))
        self.draw_photos(photos)

    def headline_rows(self, text, width=708):
        if self.headline.measure(text)[0] <= width:
            return [text]
        # Break after the comma or ellipsis, where a newspaper headline would.
        for mark in ("… ", ", "):
            if mark in text:
                first, rest = text.split(mark, 1)
                return [first + mark.strip(), rest]
        return self.headline.wrap(text, width)[:2]

    def draw_photos(self, photos):
        ui = self.game.ui
        if not photos:
            panel(286, 180, 708, 116, (205, 189, 156))
            ui.small.draw(640, 238, "실을 수 있는 현장 사진이 없다", (112, 98, 76), "center")
            return
        width, height, gap = 224, 112, 18
        for index, photo in enumerate(photos):
            x = 286 + index * (width + gap)
            panel(x - 3, 180, width + 6, height + 6, INK)
            image = photo.picture()
            if image is not None:
                image.draw(x + width / 2, 183 + height / 2, width, height)
            else:
                panel(x, 183, width, height, (58, 60, 58))
                ui.small.draw(x + width / 2, 183 + height / 2, "사진 원본 없음", PAPER, "center")
            if photo.evidence:
                panel(x + 6, 183 + height - 24, 46, 18, RUST)
                ui.small.draw(x + 29, 183 + height - 15, "증거", PAPER, "center")
            ui.small.draw(x + width / 2, 163, ui.small.fit(photo.caption, width), INK, "center")

    def close(self):
        self.page = None
        self.camera.close()
        self.reporter.stop()
