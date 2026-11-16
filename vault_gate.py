"""Render the vault's baked-in steel leaf as a hinged door over a recessed interior."""
import math

import pico2d as p

from room import Archive, InteractionPoint, SCALE


class VaultGate(InteractionPoint):
    # The steel leaf in vault-floor.png, measured from the lower-left sill.
    SOURCE_X, SOURCE_Y = 775, 796
    CONTOUR = ((0, 0), (130, 0), (130, 101), (117, 110), (101, 116),
               (81, 124), (59, 126), (37, 121), (17, 113), (0, 102))

    def __init__(self, *args):
        super().__init__(*args)
        self.envelope = None
        self.occupied = True

    def draw(self, scale=SCALE, offset_x=0, offset_y=0):
        if self.open_amount <= 0:
            return
        renderer = p.clear_canvas.__globals__["renderer"]
        left = offset_x + (self.x - 60) * scale
        bottom = offset_y + (self.y - 1) * scale

        def point(x, y):
            return p.SDL_FPoint(left + x * scale, 720 - (bottom + y * scale))

        def fan(coords, vertex, texture=None):
            vertices = [vertex(x, y) for x, y in coords]
            triangles = [part for i in range(1, len(vertices) - 1)
                         for part in (vertices[0], vertices[i], vertices[i + 1])]
            array = (p.SDL_Vertex * len(triangles))(*triangles)
            p.SDL_RenderGeometry(renderer, texture, array, len(array), None, 0)

        def fill(coords, color):
            fan(coords, lambda x, y: p.SDL_Vertex(point(x, y), p.SDL_Color(*color, 255), p.SDL_FPoint()))

        def recess(x, y):
            depth = 1 - y / 126
            color = (round(12 + 18 * depth), round(19 + 24 * depth), round(26 + 26 * depth), 255)
            return p.SDL_Vertex(point(x, y), p.SDL_Color(*color), p.SDL_FPoint())

        fan(self.CONTOUR, recess)
        fill(((0, 0), (15, 16), (15, 99), (0, 102)), (34, 45, 52))
        fill(((130, 0), (111, 16), (111, 99), (130, 101)), (18, 27, 35))
        fill(((0, 0), (130, 0), (111, 16), (15, 16)), (45, 61, 70))
        fill(((3, 2), (128, 2), (124, 5), (7, 5)), (81, 94, 98))
        fill(((15, 57), (111, 57), (115, 51), (11, 51)), (52, 64, 69))
        fill(((11, 51), (115, 51), (115, 47), (11, 47)), (20, 28, 33))
        fill(((16, 54), (105, 54), (105, 53), (16, 53)), (79, 87, 84))
        if self.occupied and self.envelope:
            self.envelope.draw(left + 39 * scale, bottom + 68 * scale, 38 * scale, 32 * scale)

        # Keep the right hinge fixed while the photographed face turns edge-on.
        angle = self.open_amount * 1.38
        width = math.cos(angle)
        foreshorten = math.sin(angle)

        def steel(x, y):
            distance = (130 - x) / 130
            u = (self.SOURCE_X + x) / self.image.w
            v = (self.image.h - self.SOURCE_Y - y) / self.image.h
            shade = round(255 - 35 * foreshorten)
            return p.SDL_Vertex(point(130 - (130 - x) * width, y - 7 * foreshorten * distance),
                                p.SDL_Color(shade, shade, shade, 255), p.SDL_FPoint(u, v))

        fan(self.CONTOUR, steel, self.image.texture)


class VaultRoom(Archive):
    def __init__(self):
        super().__init__("vault")

    def make_north_door(self):
        data = self.layout["exit"]
        gate = VaultGate("north-door", *data["position"], *data["size"], self.image)
        gate.facing = data.get("facing", "up")
        return gate
