"""World-space lighting effects; no desktop input or external windows."""
import math

import pico2d

from room import SCALE
from direction import DIRECTIONS


def light_fan(origin, angle, half_angle, distance, room, color, alpha):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    angles = [angle - half_angle + 2 * half_angle * n / 32 for n in range(33)]
    points = [room.ray_end(origin, ray, distance) if room else
              (origin[0] + math.cos(ray) * distance, origin[1] + math.sin(ray) * distance)
              for ray in angles]
    def vertex(point, opacity):
        x, y = point
        return pico2d.SDL_Vertex(pico2d.SDL_FPoint(x * SCALE, 720 - y * SCALE),
                                 pico2d.SDL_Color(*color, opacity), pico2d.SDL_FPoint(0, 0))

    # Keep the cone's collision rays and fade the color toward its edges.
    center = vertex(origin, alpha)
    inner = []
    outer = []
    for index, (x, y) in enumerate(points):
        edge = min(index, len(points) - 1 - index, 4) / 4
        mid = (origin[0] + (x - origin[0]) * .66, origin[1] + (y - origin[1]) * .66)
        inner.append(vertex(mid, round(alpha * edge)))
        outer.append(vertex((x, y), 0))
    vertices = []
    for index in range(len(points) - 1):
        a, b = inner[index:index + 2]
        c, d = outer[index:index + 2]
        vertices.extend((center, a, b, a, c, d, a, d, b))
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


def diffuse_glow(x, y, radius, color, opacity):
    renderer = pico2d.clear_canvas.__globals__["renderer"]

    def vertex(dx, dy, alpha):
        return pico2d.SDL_Vertex(pico2d.SDL_FPoint((x + dx) * SCALE, 720 - (y + dy) * SCALE),
                                 pico2d.SDL_Color(*color, alpha), pico2d.SDL_FPoint(0, 0))

    angles = [i * math.tau / 24 for i in range(25)]
    edges = [(radius * math.cos(a), radius * .76 * math.sin(a)) for a in angles]
    center = vertex(0, 0, opacity)
    inner = [vertex(dx * .45, dy * .45, opacity // 3) for dx, dy in edges]
    outer = [vertex(dx, dy, 0) for dx, dy in edges]
    triangles = []
    for a, b, c, d in zip(inner, inner[1:], outer, outer[1:]):
        triangles.extend((center, a, b, a, c, d, a, d, b))
    vertices = (pico2d.SDL_Vertex * len(triangles))(*triangles)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_RenderGeometry(renderer, None, vertices, len(vertices), None, 0)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)


def alarm_lighting(room, elapsed, strength=1):
    """Cast the alarm lights from the doorway jambs onto the nearby floor."""
    gate = room.north_door
    south = next((station for station in room.stations if station.name == "south-passage"), None)
    doors = [(gate.x, min(gate.y + 18, 815), -1)]
    if south is not None:
        doors.append((south.x, south.y + 8, 1))
    for index, (x, y, direction) in enumerate(doors):
        pulse = .5 + .5 * math.cos(elapsed * math.tau / 1.45 + index * .65)
        opacity = round((31 + 66 * pulse) * strength)
        for side in (-1, 1):
            lamp_x = x + side * 81
            diffuse_glow(lamp_x, y + direction * 28, 115, (233, 112, 55), opacity)
            diffuse_glow(lamp_x, y, 28, (255, 180, 95), opacity)
