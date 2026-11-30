"""Short-lived footprints on the restoration floor, visible to its patrol guard."""
from dataclasses import dataclass
import math
import random

import pico2d as p

from room import SCALE
from ui import panel


@dataclass
class Footprint:
    index: int
    trail: int
    position: tuple
    motion: tuple
    side: int
    born: float


class DustTrail:
    LIFE = 9.0
    STEP = 25

    def __init__(self, bounds):
        self.bounds = bounds
        left, bottom, right, top = bounds
        randomizer = random.Random(68)
        self.grains = [(randomizer.uniform(left, right), randomizer.uniform(bottom, top), randomizer.randrange(14, 54))
                       for _ in range(130)]
        self.reset()

    def reset(self):
        self.time = 0.0
        self.trail = 0
        self.mark_index = 0
        self.inside = False
        self.remainder = 0.0
        self.side = 1
        self.marks = []
        self.following = None
        self.checked = set()

    def contains(self, point):
        x, y = point
        left, bottom, right, top = self.bounds
        return left <= x <= right and bottom <= y <= top

    def advance(self, dt, start, end):
        self.time += dt
        self.marks[:] = [mark for mark in self.marks if self.time - mark.born < self.LIFE]
        self.checked.intersection_update(mark.trail for mark in self.marks)
        if not self.contains(end):
            self.inside = False
            return
        distance = math.dist(start, end)
        if distance == 0:
            return
        dx, dy = (end[0] - start[0]) / distance, (end[1] - start[1]) / distance
        if not self.inside or not self.contains(start):
            self.trail += 1
            self.inside = True
            self.remainder = 0
            self.leave_mark(end, (dx, dy))
            return
        step = self.STEP - self.remainder
        while step <= distance:
            self.leave_mark((start[0] + dx * step, start[1] + dy * step), (dx, dy))
            step += self.STEP
        self.remainder = (self.remainder + distance) % self.STEP

    def leave_mark(self, position, motion):
        self.marks.append(Footprint(self.mark_index, self.trail, position, motion, self.side, self.time))
        self.mark_index += 1
        self.side *= -1

    def update_guard(self, guard, room):
        if not guard.active or guard.delay > 0:
            return
        if self.following is not None:
            target = self.following
            if guard.state == "search" and guard.last_seen == target.position:
                return
            self.following = None
            guard.tracking_footprints = False
            if guard.state != "return" or math.dist((guard.x, guard.y), target.position) > 24:
                return
            next_mark = next((mark for mark in self.marks if mark.trail == target.trail
                              and mark.index == target.index + 1), None)
            if next_mark is not None:
                self.follow(guard, next_mark)
            return
        if guard.state not in ("patrol", "return") or guard.light_look > 0 or guard.forced_sound:
            return
        for mark in self.marks:
            if mark.trail not in self.checked and guard.can_see_point(mark.position, room):
                guard.remember_patrol()
                self.checked.add(mark.trail)
                self.follow(guard, mark)
                break

    def follow(self, guard, mark):
        self.following = mark
        guard.begin_search(mark.position, duration=.23)
        guard.tracking_footprints = True

    def draw(self):
        for x, y, alpha in self.grains:
            panel(x * SCALE, y * SCALE, 2, 1, (182, 166, 131), alpha)
        if not self.marks:
            return
        renderer = p.clear_canvas.__globals__["renderer"]
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_BLEND)
        for mark in self.marks:
            x, y = mark.position
            dx, dy = mark.motion
            x -= dy * mark.side * 7
            y += dx * mark.side * 7
            opacity = round(225 * min(1, (self.LIFE - (self.time - mark.born)) / 2))
            p.SDL_SetRenderDrawColor(renderer, 189, 173, 128, opacity)
            for forward, half in ((-7, 2), (-6, 3), (-5, 2), (-1, 3), (0, 4), (1, 4),
                                  (2, 4), (3, 4), (4, 3), (5, 3), (6, 2)):
                fx, fy = x + dx * forward, y + dy * forward
                p.SDL_RenderDrawLine(renderer, round((fx - dy * half) * SCALE), 720 - round((fy + dx * half) * SCALE),
                                     round((fx + dy * half) * SCALE), 720 - round((fy - dx * half) * SCALE))
        p.SDL_SetRenderDrawBlendMode(renderer, p.SDL_BLENDMODE_NONE)
