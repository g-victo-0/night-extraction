"""World-space lighting effects; no desktop input or external windows."""
import math

import pico2d

from room import SCALE


DIRECTIONS = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}


def light_fan(origin, angle, half_angle, distance, room, color, alpha):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    angles = [angle - half_angle + 2 * half_angle * n / 32 for n in range(33)]
    points = [room.ray_end(origin, ray, distance) if room else
              (origin[0] + math.cos(ray) * distance, origin[1] + math.sin(ray) * distance)
              for ray in angles]
    vertices = []
    for first, second in zip(points, points[1:]):
        for x, y in [origin, first, second]:
            vertices.append(pico2d.SDL_Vertex(
                pico2d.SDL_FPoint(x * SCALE, 720 - y * SCALE),
                pico2d.SDL_Color(*color, alpha), pico2d.SDL_FPoint(0, 0)))
    array = (pico2d.SDL_Vertex * len(vertices))(*vertices)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_RenderGeometry(renderer, None, array, len(vertices), None, 0)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)


def uv_beam(player, room):
    dx, dy = DIRECTIONS[player.direction]
    origin = player.x + dx * 19, player.y + 43 + dy * 8
    # At arm's reach the beam falls on the object's upper surface, not its floor footprint.
    target = room.interaction(player)
    if target is not None:
        light_fan(origin, math.atan2(dy, dx), math.radians(23), 90, None, (153, 108, 255), 58)
    else:
        origin = player.x + dx * 18, player.y + dy * 18
        light_fan(origin, math.atan2(dy, dx), math.radians(23), 175, room, (153, 108, 255), 58)
