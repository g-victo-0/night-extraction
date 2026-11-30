"""World-space lighting effects; no desktop input or external windows."""
from ctypes import byref
import math

import pico2d

from room import HEIGHT, SCALE, WIDTH
from direction import DIRECTIONS


FLASHLIGHT_RANGE = 355
FLASHLIGHT_HALF_ANGLE = math.radians(32)
FLASHLIGHT_EDGE = math.cos(FLASHLIGHT_HALF_ANGLE)


def flashlight_reaches_guard(player, guard, room):
    if player.hidden:
        return False
    origin = player.x, player.y
    if math.dist(origin, (guard.x, guard.y)) > FLASHLIGHT_RANGE + 34:
        return False
    fx, fy = DIRECTIONS[player.direction]
    feet = (guard.x, guard.y)
    # The guard can notice light on nearby floor, provided it is on their side of the shelf.
    for offset in (0, -34, 34):
        point = guard.x - fy * offset, guard.y + fx * offset
        dx, dy = point[0] - origin[0], point[1] - origin[1]
        distance = math.hypot(dx, dy)
        if (0 < distance <= FLASHLIGHT_RANGE and dx * fx + dy * fy >= distance * FLASHLIGHT_EDGE
                and room.line_clear(origin, point) and (not offset or room.line_clear(point, feet))):
            return True
    return False


def light_fan(origin, angle, half_angle, distance, room, color, alpha, *, rim_alpha=0, texture=None):
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    angles = [angle - half_angle + 2 * half_angle * n / 32 for n in range(33)]
    points = [room.ray_end(origin, ray, distance) if room else
              (origin[0] + math.cos(ray) * distance, origin[1] + math.sin(ray) * distance)
              for ray in angles]
    def vertex(point, opacity):
        x, y = point
        u = max(0, min(1, x / WIDTH))
        v = max(0, min(1, 1 - y / HEIGHT))
        return pico2d.SDL_Vertex(pico2d.SDL_FPoint(x * SCALE, 720 - y * SCALE),
                                 pico2d.SDL_Color(*color, opacity), pico2d.SDL_FPoint(u, v))

    # Keep the cone's collision rays and fade the color toward its edges.
    center = vertex(origin, alpha)
    inner = []
    outer = []
    for index, (x, y) in enumerate(points):
        edge = min(index, len(points) - 1 - index, 4) / 4
        mid = (origin[0] + (x - origin[0]) * .66, origin[1] + (y - origin[1]) * .66)
        inner.append(vertex(mid, round(alpha * edge)))
        outer.append(vertex((x, y), round(rim_alpha * edge)))
    vertices = []
    for index in range(len(points) - 1):
        a, b = inner[index:index + 2]
        c, d = outer[index:index + 2]
        vertices.extend((center, a, b, a, c, d, a, d, b))
    array = (pico2d.SDL_Vertex * len(vertices))(*vertices)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_BLEND)
    pico2d.SDL_RenderGeometry(renderer, texture, array, len(vertices), None, 0)
    pico2d.SDL_SetRenderDrawBlendMode(renderer, pico2d.SDL_BLENDMODE_NONE)


def flashlight_beam(player, room):
    dx, dy = DIRECTIONS[player.direction]
    origin = player.x, player.y
    angle = math.atan2(dy, dx)
    half_angle = FLASHLIGHT_HALF_ANGLE
    # Draw the lit tiles again through the cone so their original detail comes through.
    texture = room.image.texture
    previous_blend = pico2d.SDL_BlendMode()
    pico2d.SDL_GetTextureBlendMode(texture, byref(previous_blend))
    pico2d.SDL_SetTextureBlendMode(texture, pico2d.SDL_BLENDMODE_BLEND)
    try:
        light_fan(origin, angle, half_angle, FLASHLIGHT_RANGE, room, (255, 249, 230), 244, texture=texture)
    finally:
        pico2d.SDL_SetTextureBlendMode(texture, previous_blend.value)
    light_fan(origin, angle, half_angle, FLASHLIGHT_RANGE, room, (252, 237, 204), 34)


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
    south = room.south_passage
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


def blackout_lighting(room, elapsed, reporter, guards, *, flashlight=False, strength=1):
    """Use restrained moonlit darkness and warm, moving searchlights."""
    from ui import panel
    panel(0, 0, 1280, 720, (8, 15, 27), 112 * strength)
    for guard in guards:
        if guard.active:
            dx, dy = DIRECTIONS[guard.direction]
            light_fan((guard.x, guard.y), math.atan2(dy, dx), math.radians(19),
                      min(240, guard.RANGE), room, (242, 232, 207), round(78 * strength), rim_alpha=0)
    if flashlight and not reporter.hidden:
        dx, dy = DIRECTIONS[reporter.direction]
        light_fan((reporter.x, reporter.y), math.atan2(dy, dx), math.radians(30),
                  310, room, (209, 224, 235), 48, rim_alpha=0)
