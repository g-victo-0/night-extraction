"""Draw the collected room plan, scheduled patrols, and selected investigation hints."""
from functools import lru_cache
import math

import pico2d as p

from room import HEIGHT, WIDTH
from ui import MUTED, frame, panel


LEFT, BOTTOM, SIZE = 260, 136, 760
SCALE = SIZE / WIDTH
PATROL = (133, 216, 223)
HEARING = (213, 175, 245)
RESERVE = (239, 155, 112)
CLUE = (163, 223, 195)
PLAYER = (250, 219, 141)
OUTLINE = (20, 31, 38)
CAMERA = (126, 196, 236)
PHOTO = (240, 164, 140)
CAMERA_ALERT = (246, 98, 82)


def project(point):
    x, y = point
    return LEFT + x * SCALE, BOTTOM + y * SCALE


def patrol_layers(game):
    candidates = ((game.guard, PATROL, "기본 순찰"),
                  (getattr(game, "hearing_guard", None), HEARING, "청각 경비 순찰"),
                  (getattr(game, "reserve", None), RESERVE, "증원 순찰"))
    return [(guard, color, label) for guard, color, label in candidates if guard is not None and guard.active]


def triangle(vertices, color, *points):
    for x, y in points:
        vertices.append(p.SDL_Vertex(p.SDL_FPoint(x, 720 - y), p.SDL_Color(*color), p.SDL_FPoint()))


def disc(vertices, center, radius, color, sides=16):
    x, y = center
    ring = [(x + radius * math.cos(i * math.tau / sides),
             y + radius * math.sin(i * math.tau / sides)) for i in range(sides)]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        triangle(vertices, color, center, a, b)


def ribbon(vertices, start, end, width, color):
    ax, ay = start
    bx, by = end
    length = math.dist(start, end)
    if not length:
        return
    nx, ny = -(by - ay) * width / (2 * length), (bx - ax) * width / (2 * length)
    a, b = (ax + nx, ay + ny), (ax - nx, ay - ny)
    c, d = (bx + nx, by + ny), (bx - nx, by - ny)
    triangle(vertices, color, a, b, c)
    triangle(vertices, color, c, b, d)
    disc(vertices, start, width / 2, color, sides=8)
    disc(vertices, end, width / 2, color, sides=8)


def interpolate(start, end, ratio):
    return (start[0] + (end[0] - start[0]) * ratio,
            start[1] + (end[1] - start[1]) * ratio)


def dashes(start, end):
    length = math.dist(start, end)
    if length < 13:
        yield start, end
        return
    count = max(1, round(length / 17))
    for i in range(count):
        yield interpolate(start, end, (i + .15) / count), interpolate(start, end, (i + .85) / count)


@lru_cache(maxsize=32)
def patrol_mesh(legs, color, dashed):
    halo, border, line, arrows = [], [], [], []
    for leg in legs:
        points = tuple(map(project, leg))
        segments = [(a, b) for a, b in zip(points, points[1:]) if a != b]
        if not segments:
            continue
        for a, b in segments:
            if dashed:
                for start, end in dashes(a, b):
                    ribbon(border, start, end, 4.5, (*OUTLINE, 235))
                    ribbon(line, start, end, 2, (*color, 230))
            else:
                ribbon(halo, a, b, 11, (*color, 46))
                ribbon(border, a, b, 6, (*OUTLINE, 238))
                ribbon(line, a, b, 2.8, (*color, 246))

        a, b = max(segments, key=lambda segment: math.dist(*segment))
        length = math.dist(a, b)
        if length < 55:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        x, y = interpolate(a, b, .61)
        disc(arrows, (x, y), 8.5 if dashed else 9.5, (*color, 250))
        disc(arrows, (x, y), 7 if dashed else 8, (*OUTLINE, 255))
        triangle(arrows, (*color, 255),
                 (x + 4.8 * ux, y + 4.8 * uy),
                 (x - 3.5 * ux - 3.4 * uy, y - 3.5 * uy + 3.4 * ux),
                 (x - 3.5 * ux + 3.4 * uy, y - 3.5 * uy - 3.4 * ux))

    return tuple((p.SDL_Vertex * len(layer))(*layer) for layer in (halo + border + line, arrows))


def draw_patrols(patrols, primary):
    renderer = p.clear_canvas.__globals__["renderer"]
    meshes = [patrol_mesh(guard.navigator.patrol_legs(guard.route), color, guard is not primary)
              for guard, color, _ in patrols]
    p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
    for layer in (0, 1):
        for mesh in meshes:
            vertices = mesh[layer]
            if vertices:
                p.SDL_RenderGeometry(renderer, None, vertices, len(vertices), None, 0)
    p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)


def camera_fan(vertices, camera, room, start, end, color, steps):
    origin = (camera.x, camera.y)
    edge = [project(room.ray_end(origin, start + (end - start) * i / steps, camera.RANGE))
            for i in range(steps + 1)]
    center = project(origin)
    for a, b in zip(edge, edge[1:]):
        triangle(vertices, color, center, a, b)


def draw_camera(game):
    """Show the whole sweep faintly and the camera's current view on top of it."""
    camera = getattr(game, "camera", None)
    if camera is None:
        return False
    sweep = camera.SWEEP + camera.HALF_ANGLE
    color = CAMERA_ALERT if camera.alert else CAMERA
    vertices = []
    camera_fan(vertices, camera, game.room, camera.facing - sweep, camera.facing + sweep, (*CAMERA, 42), 28)
    camera_fan(vertices, camera, game.room, camera.angle - camera.HALF_ANGLE,
               camera.angle + camera.HALF_ANGLE, (*color, 130), 10)
    center = project((camera.x, camera.y))
    disc(vertices, center, 7, (*OUTLINE, 255))
    disc(vertices, center, 5, (*color, 255))
    renderer = p.clear_canvas.__globals__["renderer"]
    array = (p.SDL_Vertex * len(vertices))(*vertices)
    p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
    p.SDL_RenderGeometry(renderer, None, array, len(array), None, 0)
    p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)
    return True


def draw_investigation_map(game):
    room, ui = game.room, game.ui
    frame(208, 75, 864, 570)
    ui.heading.draw(242, 610, room.name + " 지도")
    ui.small.draw(1036, 610, "Caps Lock / Q 닫기", align="right")
    panel(LEFT - 1, BOTTOM - 1, SIZE + 2, HEIGHT * SCALE + 2, (51, 70, 73))
    room.draw_overview(LEFT, BOTTOM, SIZE)
    panel(LEFT, BOTTOM, SIZE, HEIGHT * SCALE, (6, 13, 19), 76)

    hazards = room.layout.get("hazards", ())
    if hazards:
        hazard_color = (237, 102, 77) if room.power else (94, 167, 146)
        for left, bottom, right, top in hazards:
            x, y = project((left, bottom))
            panel(x, y, (right - left) * SCALE, (top - bottom) * SCALE, hazard_color, 172)

    has_camera = draw_camera(game)
    patrols = patrol_layers(game)
    draw_patrols(patrols, game.guard)

    targets = {item.name: item for item in room.targets}
    landmarks = game.map_labels()
    if room.south_passage:
        targets["south-passage"] = room.south_passage
        landmarks = {**landmarks, "south-passage": "이전 구역"}
    for name, text in landmarks.items():
        item = targets[name]
        x, y = project((item.x, item.y))
        ui.map_label(x, y + (-8 if name == "south-passage" else 13), text)
    hints = game.map_hints()
    for name, text in hints.items():
        item = targets[name]
        x, y = project((item.x, item.y + item.height / 2))
        ui.map_label(x, y, "?  " + text, color=CLUE)
    for name in game.pending_evidence():
        item = targets[name]
        x, y = project((item.x, item.y + item.height / 2))
        ui.map_label(x, y + (26 if name in hints else 0), "F  증거 사진", color=PHOTO)

    reporter = game.reporter
    point = (room.locker.x, room.locker.y - 22) if reporter.hidden else (reporter.x, reporter.y)
    x, y = project(point)
    panel(x - 6, y - 6, 12, 12, OUTLINE)
    panel(x - 4, y - 4, 8, 8, PLAYER)

    for index, (_, color, label) in enumerate(patrols):
        x = 244 + index * 200
        if index == 0:
            panel(x, 114, 16, 3, color)
        else:
            panel(x, 115, 6, 2, color)
            panel(x + 9, 115, 6, 2, color)
        ui.small.draw(x + 23, 116, label, color)

    panel(244, 91, 8, 8, PLAYER)
    ui.small.draw(261, 95, "내 위치", PLAYER)
    if hints:
        ui.small.draw(370, 95, "?  조사 단서", CLUE)
    if has_camera:
        panel(500, 91, 8, 8, CAMERA)
        ui.small.draw(517, 95, "카메라 감시 범위", CAMERA)
    if hazards:
        text = "함정 작동 중" if room.power else "함정 전원 차단"
        ui.small.draw(1036, 116, text, hazard_color, "right")
    ui.small.draw(1036, 95, "화살표  순찰 방향", MUTED, "right")
