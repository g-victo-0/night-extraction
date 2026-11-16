"""Draw the collected room plan, scheduled patrols, and selected investigation hints."""
import math

import pico2d as p

from room import HEIGHT, WIDTH
from ui import MUTED, frame, panel


LEFT, BOTTOM, SIZE = 260, 136, 760
SCALE = SIZE / WIDTH
PATROL = (136, 204, 241)
HEARING = (213, 175, 245)
RESERVE = (239, 155, 112)
CLUE = (163, 223, 195)
PLAYER = (250, 219, 141)
OUTLINE = (20, 31, 38)


def project(point):
    x, y = point
    return LEFT + x * SCALE, BOTTOM + y * SCALE


def patrol_layers(game):
    candidates = ((game.guard, PATROL, "기본 순찰"),
                  (getattr(game, "hearing_guard", None), HEARING, "청각 경비 순찰"),
                  (getattr(game, "reserve", None), RESERVE, "증원 순찰"))
    return [(guard, color, label) for guard, color, label in candidates if guard is not None and guard.active]


def stroke(renderer, points, color):
    vertices = (p.SDL_Point * len(points))(*(p.SDL_Point(round(x), 720 - round(y)) for x, y in points))
    p.SDL_SetRenderDrawColor(renderer, *color, 255)
    p.SDL_RenderDrawLines(renderer, vertices, len(vertices))


def route_stroke(renderer, points, color):
    for dx, dy in ((-1, 0), (0, -1), (2, 0), (0, 2)):
        stroke(renderer, [(x + dx, y + dy) for x, y in points], OUTLINE)
    stroke(renderer, points, color)
    stroke(renderer, [(x + 1, y + 1) for x, y in points], color)


def draw_patrol(guard, color, dashed):
    renderer = p.clear_canvas.__globals__["renderer"]
    for leg in guard.navigator.patrol_legs(guard.route):
        points = tuple(map(project, leg))
        segments = list(zip(points, points[1:]))
        if not segments:
            continue
        if dashed:
            for a, b in segments:
                length = math.dist(a, b)
                for start in range(0, int(length), 14):
                    end = min(start + 8, length)
                    dash = [(a[0] + (b[0] - a[0]) * t / length,
                             a[1] + (b[1] - a[1]) * t / length) for t in (start, end)]
                    route_stroke(renderer, dash, color)
        else:
            route_stroke(renderer, points, color)

        a, b = max(segments, key=lambda segment: math.dist(*segment))
        length = math.dist(a, b)
        if length < 25:
            continue
        dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        x, y = a[0] + (b[0] - a[0]) * .63, a[1] + (b[1] - a[1]) * .63
        arrow = [(x - 7 * dx - 4 * dy, y - 7 * dy + 4 * dx), (x, y),
                 (x - 7 * dx + 4 * dy, y - 7 * dy - 4 * dx)]
        route_stroke(renderer, arrow, color)


def draw_investigation_map(game):
    room, ui = game.room, game.ui
    frame(208, 75, 864, 570)
    ui.heading.draw(242, 610, room.name + " 지도")
    ui.small.draw(1036, 610, "Caps Lock / Q 닫기", align="right")
    room.draw_overview(LEFT, BOTTOM, SIZE)
    panel(LEFT, BOTTOM, SIZE, HEIGHT * SCALE, (8, 15, 20), 60)

    hazards = room.layout.get("hazards", ())
    if hazards:
        hazard_color = (237, 102, 77) if room.power else (94, 167, 146)
        for left, bottom, right, top in hazards:
            x, y = project((left, bottom))
            panel(x, y, (right - left) * SCALE, (top - bottom) * SCALE, hazard_color, 172)

    patrols = patrol_layers(game)
    for guard, color, _ in patrols:
        draw_patrol(guard, color, dashed=guard is not game.guard)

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

    reporter = game.reporter
    point = (room.locker.x, room.locker.y - 22) if reporter.hidden else (reporter.x, reporter.y)
    x, y = project(point)
    panel(x - 6, y - 6, 12, 12, OUTLINE)
    panel(x - 4, y - 4, 8, 8, PLAYER)

    for index, (_, color, label) in enumerate(patrols):
        x = 244 + index * 200
        if index == 0:
            panel(x, 115, 15, 2, color)
        else:
            panel(x, 115, 6, 2, color)
            panel(x + 9, 115, 6, 2, color)
        ui.small.draw(x + 23, 116, label, color)

    panel(244, 91, 8, 8, PLAYER)
    ui.small.draw(261, 95, "내 위치", PLAYER)
    if hints:
        ui.small.draw(370, 95, "?  조사 단서", CLUE)
    if hazards:
        text = "함정 작동 중" if room.power else "함정 전원 차단"
        ui.small.draw(1036, 116, text, hazard_color, "right")
    ui.small.draw(1036, 95, "화살표  순찰 방향", MUTED, "right")
