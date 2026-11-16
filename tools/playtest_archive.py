"""Play the first stage through its own movement/key handlers in a private SDL canvas.

No desktop input, window activation, or visible game window is used.
Pillow is needed only to export review screenshots, not to run the game.
"""
import argparse
import ctypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pico2d as p
from PIL import Image

from game import Game
from navigation import Navigator


class Replay:
    def __init__(self, output, ffmpeg):
        self.output = output
        output.mkdir(parents=True, exist_ok=True)
        p.open_canvas(1280, 720)
        self.context = p.clear_canvas.__globals__
        if not self.context["renderer"]:
            self.context["renderer"] = p.SDL_CreateRenderer(self.context["window"], -1, p.SDL_RENDERER_SOFTWARE)
        self.game = Game(seed=7)
        self.nav = Navigator(self.game.room)
        self.elapsed = self.next_frame = 0.0
        self.steps = self.frames = 0
        self.events = []
        self.encoder = None
        if ffmpeg:
            self.encoder = subprocess.Popen(
                [str(ffmpeg), "-y", "-loglevel", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
                 "-video_size", "1280x720", "-framerate", "10", "-i", "pipe:0", "-an", "-c:v", "libx264",
                 "-crf", "24", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                 str(output / "archive-stage1-playthrough.mp4")],
                stdin=subprocess.PIPE, stderr=(output / "encoder.log").open("wb"),
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

    def pixels(self):
        p.clear_canvas()
        self.game.draw()
        buffer = (ctypes.c_ubyte * (1280 * 720 * 3))()
        if p.SDL_RenderReadPixels(self.context["renderer"], None, p.SDL_PIXELFORMAT_RGB24, buffer, 1280 * 3) != 0:
            raise RuntimeError("Cannot capture game renderer")
        return bytes(buffer)

    def step(self, dt=0.02, horizontal=0, vertical=0):
        self.game.update(dt, horizontal, vertical)
        self.elapsed += dt
        self.steps += 1
        if not self.game.reporter.hidden:
            assert not self.game.room.blocks(self.game.reporter.x, self.game.reporter.y), "Actor entered furniture"
        if self.game.guard.active:
            assert not self.game.room.blocks(self.game.guard.x, self.game.guard.y), "Guard entered furniture"
        assert not self.game.caught, f"Caught during replay at {self.elapsed:.1f}s"
        if self.elapsed >= self.next_frame:
            pixels = self.pixels()
            if self.encoder:
                self.encoder.stdin.write(pixels)
            self.frames += 1
            self.next_frame += 0.1

    def hold(self, seconds):
        for _ in range(math.ceil(seconds / 0.02)):
            self.step()

    def press(self, key):
        assert self.game.handle_key(key)
        self.step()

    def drag(self, source, target):
        def send(event_type, box):
            x, y, width, height = box
            self.game.handle_pointer(SimpleNamespace(type=event_type, button=p.SDL_BUTTON_LEFT,
                                                     x=int(x + width / 2), y=719 - int(y + height / 2)))
            self.step()
        send(p.SDL_MOUSEBUTTONDOWN, source)
        send(p.SDL_MOUSEMOTION, target)
        send(p.SDL_MOUSEBUTTONUP, target)

    def snap(self, name):
        Image.frombytes("RGB", (1280, 720), self.pixels()).save(self.output / f"{name}.png")
        event = {"scene": name, "seconds": round(self.elapsed, 2),
                 "player": [round(self.game.reporter.x, 1), round(self.game.reporter.y, 1)],
                 "guard": [round(self.game.guard.x, 1), round(self.game.guard.y, 1), self.game.guard.state]}
        self.events.append(event)
        print(name, f"{self.elapsed:.1f}s", flush=True)

    def walk_to(self, end):
        assert not self.game.modal_open and not self.game.reporter.hidden
        player = self.game.reporter
        path = self.nav.path((player.x, player.y), end, smooth=False)
        assert path, f"No route to {end}"
        for target in path:
            stuck = 0
            while math.dist((player.x, player.y), target) > 0.3:
                dx, dy = target[0] - player.x, target[1] - player.y
                horizontal = math.copysign(1, dx) if abs(dx) > 0.15 else 0
                vertical = math.copysign(1, dy) if abs(dy) > 0.15 else 0
                if horizontal and vertical:
                    dt = min(0.02, min(abs(dx), abs(dy)) / (player.SPEED / math.sqrt(2)))
                else:
                    dt = min(0.02, max(abs(dx), abs(dy)) / player.SPEED)
                before = player.x, player.y
                self.step(dt, horizontal, vertical)
                stuck = stuck + 1 if math.dist(before, (player.x, player.y)) < 0.01 else 0
                assert stuck < 8, f"Movement blocked: {before} -> {target}"

    def investigate(self, position):
        self.walk_to(position)
        self.step(0.004, 0, 1)
        assert self.game.room.interaction(self.game.reporter), position
        self.press(p.SDLK_e)

    def until(self, condition, timeout=50):
        end = self.elapsed + timeout
        while not condition():
            assert self.elapsed < end, "Guard did not reach expected patrol phase"
            self.step()

    def run(self):
        self.snap("01-start")
        self.investigate((835, 409)); self.snap("02-unlit-note")
        assert not self.game.room.map_clue_found
        self.press(p.SDLK_r); self.hold(2); self.snap("02-note"); self.press(p.SDLK_ESCAPE)
        assert self.game.room.map_clue_found and self.game.flashlight_on
        self.investigate((430, 254)); self.hold(2); self.snap("03-map-found"); self.press(p.SDLK_ESCAPE)
        self.press(p.SDLK_CAPSLOCK); self.hold(1); self.snap("04-map"); self.press(p.SDLK_CAPSLOCK)
        self.investigate((430, 569)); self.hold(2); self.snap("05-catalogue"); self.press(p.SDLK_ESCAPE)
        self.press(p.SDLK_e); self.hold(2); self.snap("06-bonus"); self.press(p.SDLK_ESCAPE)
        self.investigate((1240, 569)); self.hold(2); self.snap("07-noisy-drawer"); self.press(p.SDLK_ESCAPE)
        # Leave on the opposite side from the guard approaching the noisy cupboard.
        self.walk_to((1450, 569))
        self.walk_to((1450, 380))
        self.walk_to((200, 380))
        self.investigate((170, 726))
        assert self.game.reporter.hidden and not self.game.guard.known_locker
        self.snap("08-hidden")
        guard = self.game.guard
        self.until(lambda: guard.state == "patrol" and 235 < guard.x < 365
                   and guard.y > 720 and guard.direction == "right")
        self.snap("09-patrol-passes-locker")
        self.press(p.SDLK_j); self.snap("10-notebook-in-locker"); self.press(p.SDLK_j)
        self.until(lambda: guard.state == "patrol" and guard.y < 500
                   and guard.x > 1430 and guard.direction == "down")
        self.press(p.SDLK_e)
        self.investigate((970, 409)); self.snap("11-informer-note")
        self.press(p.SDLK_1); self.press(p.SDLK_r); self.hold(1.5); self.snap("12-lit-note")
        assert self.game.progress.informer_read
        self.press(p.SDLK_ESCAPE)
        self.press(p.SDLK_r)
        self.investigate((1240, 254)); self.snap("13-torn-slip")
        puzzle = self.game.archive_paper
        assert puzzle.found == {0, 1, 3}
        self.press(p.SDLK_r)
        assert len(puzzle.found) == 4
        self.snap("14-all-pieces")
        tray, board = puzzle.boxes(puzzle.panel_x(self.game.reporter.x))
        self.drag(tray[puzzle.tray_order.index(0)], board[1])
        assert puzzle.slots[1] == 0 and not self.game.progress.north_code_found
        self.drag(board[1], board[0])
        for index in (1, 2):
            self.drag(tray[puzzle.tray_order.index(index)], board[index])
        self.snap("18-slip-partial")
        self.drag(tray[puzzle.tray_order.index(3)], board[3])
        self.hold(2); self.snap("19-north-pass")
        assert self.game.progress.north_code_found
        self.press(p.SDLK_ESCAPE)
        self.investigate((835, 770)); self.hold(1.2); self.snap("20-stage-clear")
        assert self.game.stage_complete and self.game.progress.bonus_record
        report = {"completed": True, "simulated_seconds": round(self.elapsed, 2), "updates": self.steps,
                  "rendered_frames": self.frames, "notes": len(self.game.journal),
                  "desktop_input_used": False, "case_seed": self.game.case.seed, "events": self.events}
        (self.output / "playthrough.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report

    def close(self):
        if self.encoder:
            self.encoder.stdin.close()
            if self.encoder.wait(timeout=45) != 0:
                raise RuntimeError("Video encoding failed; see encoder.log")
        p.close_canvas()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ffmpeg", type=Path)
    args = parser.parse_args()
    replay = Replay(args.output, args.ffmpeg)
    try:
        report = replay.run()
        print(json.dumps(report, ensure_ascii=True))
    finally:
        replay.close()
