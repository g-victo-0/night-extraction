"""Top-down rendering of the iron leaf at the gallery's east exit."""
from math import cos, radians, sin

import pico2d as p

from room import SCALE


def draw_east_gate(room, gate, opening=0.0):
    # The gallery artwork has a painted latch. Use the adjacent stone at the
    # threshold in both gameplay and the cut so the same leaf opens on screen.
    floor = room.image
    bottom, width, height = 422, 23, 104
    floor.clip_draw(1596, bottom, width, height,
                    (1571 + width / 2) * SCALE, (bottom + height / 2) * SCALE,
                    width * SCALE, height * SCALE)

    renderer = p.clear_canvas.__globals__["renderer"]
    angle = radians(79) * opening
    along_x, along_y = sin(angle), -cos(angle)
    across_x, across_y = cos(angle), sin(angle)
    pivot_x, pivot_y = gate.x + 2, gate.y + 53

    def vertex(distance, offset, color):
        x = pivot_x + along_x * distance + across_x * offset
        y = pivot_y + along_y * distance + across_y * offset
        return p.SDL_Vertex(p.SDL_FPoint(x * SCALE, 720 - y * SCALE),
                            p.SDL_Color(*color, 255), p.SDL_FPoint(0, 0))

    mesh = []

    def strip(start, end, left, right, color):
        a, b = vertex(start, left, color), vertex(start, right, color)
        c, d = vertex(end, left, color), vertex(end, right, color)
        mesh.extend((a, b, c, b, d, c))

    strip(0, 104, -4.5, 4.5, (27, 29, 28))
    strip(2, 102, -3.5, -1.5, (104, 94, 66))
    strip(2, 102, 0, 2, (64, 63, 50))
    strip(47, 55, -6, 6, (101, 67, 34))
    strip(48, 54, -5, -2.5, (223, 155, 63))
    strip(0, 8, 1, 4, (147, 117, 69))
    vertices = (p.SDL_Vertex * len(mesh))(*mesh)
    p.SDL_RenderGeometry(renderer, None, vertices, len(vertices), None, 0)
