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

    def vertex(distance, offset, color, height=0):
        x = pivot_x + along_x * distance + across_x * offset
        y = pivot_y + along_y * distance + across_y * offset + height
        if x < gate.x + 15:
            y = min(y, pivot_y + 2)
        return p.SDL_Vertex(p.SDL_FPoint(x * SCALE, 720 - y * SCALE),
                            p.SDL_Color(*color, 255), p.SDL_FPoint(0, 0))

    mesh = []

    def quad(a, b, c, d):
        mesh.extend((a, b, c, b, d, c))

    def cap(start, end, left, right, height, color):
        quad(vertex(start, left, color, height), vertex(start, right, color, height),
             vertex(end, left, color, height), vertex(end, right, color, height))

    def face(start, end, bottom, top, color):
        quad(vertex(start, -3.5, color, bottom), vertex(start, -3.5, color, top),
             vertex(end, -3.5, color, bottom), vertex(end, -3.5, color, top))

    # Rails and uprights stand on the floor. Their visible face widens as the
    # leaf swings, while the far hinge stays fixed against the jamb.
    cap(1, 104, -4, 6, 0, (18, 26, 27))
    if opening > .04:
        face(1, 104, 2, 6, (43, 46, 40))
        for start in range(4, 101, 12):
            face(start, start + 3, 4, 26, (59, 60, 49))
            face(start, start + 1, 5, 24, (113, 107, 74))
        face(2, 6, 1, 28, (61, 59, 47))
        face(100, 104, 1, 28, (69, 65, 48))
        face(46, 55, 11, 18, (123, 79, 38))
        face(48, 53, 14, 16, (205, 149, 72))
    cap(0, 104, -4, 4, 27, (36, 38, 33))
    cap(2, 102, -3, -1, 28, (130, 116, 78))
    cap(0, 7, -4, 4, 29, (120, 98, 57))
    if opening <= .04:
        cap(47, 55, -6, 5, 2, (147, 92, 43))
    vertices = (p.SDL_Vertex * len(mesh))(*mesh)
    p.SDL_RenderGeometry(renderer, None, vertices, len(vertices), None, 0)
