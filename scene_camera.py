"""Render a world view through the game's top-down cutscene camera."""
import pico2d as p


class SceneCamera:
    def __init__(self, right_extension=0):
        self.target = None
        self.width = 1280 + right_extension

    def draw(self, world, zoom, x, y):
        renderer = p.clear_canvas.__globals__["renderer"]
        if self.target is None:
            self.target = p.SDL_CreateTexture(renderer, p.SDL_PIXELFORMAT_RGBA8888,
                                              p.SDL_TEXTUREACCESS_TARGET, self.width, 720)
        previous = p.SDL_GetRenderTarget(renderer)
        if not self.target or p.SDL_SetRenderTarget(renderer, self.target) != 0:
            world()
            return
        try:
            p.clear_canvas()
            world()
        finally:
            p.SDL_SetRenderTarget(renderer, previous)
        w, h = round(1280 / zoom), round(720 / zoom)
        source = p.SDL_Rect(round(max(0, min(self.width - w, x - w / 2))),
                            round(max(0, min(720 - h, y - h / 2))), w, h)
        p.SDL_RenderCopy(renderer, self.target, source, None)

    def close(self):
        if self.target:
            p.SDL_DestroyTexture(self.target)
            self.target = None
