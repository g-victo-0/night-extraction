import time

import pico2d

from menu import Application
from save_game import SaveSlot, default_path
from scrapbook import Scrapbook, default_path as scrapbook_path
import photo
from soundscape import close_effects


def main():
    pico2d.open_canvas(1280, 720, sync=True)
    photo.configure(scrapbook_path().parent / "photos")
    app = None
    try:
        app = Application(save_slot=SaveSlot(default_path()), scrapbook=Scrapbook(scrapbook_path()))
        previous_time = time.perf_counter()
        running = True
        while running:
            for event in pico2d.get_events():
                running = app.handle_event(event)
                if not running:
                    break
            if not running:
                break
            current_time = time.perf_counter()
            dt = min(current_time - previous_time, 0.05)
            previous_time = current_time
            keyboard = pico2d.SDL_GetKeyboardState(None)
            horizontal = keyboard[pico2d.SDL_SCANCODE_D] - keyboard[pico2d.SDL_SCANCODE_A]
            vertical = keyboard[pico2d.SDL_SCANCODE_W] - keyboard[pico2d.SDL_SCANCODE_S]
            quiet = bool(keyboard[pico2d.SDL_SCANCODE_LSHIFT] or keyboard[pico2d.SDL_SCANCODE_RSHIFT])
            app.update(dt, horizontal, vertical, quiet=quiet)
            pico2d.clear_canvas()
            app.draw()
            pico2d.update_canvas()
    finally:
        if app is not None:
            app.close_cinematics()
            app.audio.close()
        close_effects()
        pico2d.close_canvas()


if __name__ == "__main__":
    main()
