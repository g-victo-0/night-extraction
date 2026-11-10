import os
import time
from pathlib import Path

import pico2d

from player import Reporter
from room import Archive


def main():
    pico2d.open_canvas(1280, 720, sync=True)
    try:
        room = Archive()
        reporter = Reporter()
        font_path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf"
        font = pico2d.load_font(str(font_path), 20)
        previous_time = time.perf_counter()
        running = True
        while running:
            for event in pico2d.get_events():
                if event.type == pico2d.SDL_QUIT:
                    running = False
                elif event.type == pico2d.SDL_KEYDOWN and event.key == pico2d.SDLK_ESCAPE:
                    running = False
            if not running:
                break
            current_time = time.perf_counter()
            dt = min(current_time - previous_time, 0.05)
            previous_time = current_time
            keyboard = pico2d.SDL_GetKeyboardState(None)
            horizontal = keyboard[pico2d.SDL_SCANCODE_D] - keyboard[pico2d.SDL_SCANCODE_A]
            vertical = keyboard[pico2d.SDL_SCANCODE_W] - keyboard[pico2d.SDL_SCANCODE_S]
            reporter.update(dt, horizontal, vertical, room)
            pico2d.clear_canvas()
            room.draw()
            reporter.draw()
            font.draw(20, 690, "서고 · WASD 이동", (243, 239, 229))
            font.draw(1160, 690, "Esc 종료", (243, 239, 229))
            pico2d.update_canvas()
    finally:
        pico2d.close_canvas()


if __name__ == "__main__":
    main()
