import time

import pico2d

from game import Game


def main():
    pico2d.open_canvas(1280, 720, sync=True)
    try:
        game = Game()
        previous_time = time.perf_counter()
        running = True
        while running:
            for event in pico2d.get_events():
                if event.type == pico2d.SDL_QUIT:
                    running = False
                    break
                elif event.type == pico2d.SDL_KEYDOWN:
                    running = game.handle_key(event.key)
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
            game.update(dt, horizontal, vertical)
            pico2d.clear_canvas()
            game.draw()
            pico2d.update_canvas()
    finally:
        pico2d.close_canvas()


if __name__ == "__main__":
    main()
