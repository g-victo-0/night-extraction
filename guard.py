import json
import math
from pathlib import Path

import pico2d

from effects import DIRECTIONS, light_fan
from navigation import Navigator
from player import Reporter
from room import SCALE


class SightGuard:
    RANGE = 310
    HALF_ANGLE = math.radians(40)

    def __init__(self, room):
        assets = Path(__file__).parent / "assets/sprites"
        self.image = pico2d.load_image(str(assets / "sight-guard-motion.png"))
        self.atlas = json.loads((assets / "sight-guard-motion.json").read_text(encoding="utf-8"))
        self.navigator = Navigator(room)
        self.full_route = [(200, 700), (200, 380), (1480, 380), (1480, 700)]
        self.route = [(640, 700), (1040, 700)]
        self.active = True
        self.full_duty = False
        self.reset()

    def reset(self):
        self.x, self.y = map(float, self.route[0])
        self.direction = "down" if self.full_duty else "right"
        self.state, self.route_index = "patrol", 1
        self.suspicion = self.lost_time = self.search_time = 0.0
        self.path, self.path_goal = [], None
        self.repath = 0.0
        self.distance = 0.0
        self.gait_origin = 0.0
        self.still_time = 0.0
        self.moving = False
        self.delay = 1.5
        self.known_locker = False
        self.last_seen = (self.x, self.y)

    def activate(self):
        self.active = True
        self.full_duty = True
        self.route = list(self.full_route)
        self.reset()

    def respond_to_noise(self, position):
        # Keep the guard at his current location instead of spawning/resetting him.
        self.full_duty = True
        self.route = list(self.full_route)
        if self.state != "chase":
            self.state, self.last_seen = "search", position
            self.search_time = 0.0
            self.delay = 1.0
            self.path = []
            self.moving = False

    def can_see(self, player, room):
        if player.hidden:
            return False
        dx, dy = player.x - self.x, player.y - self.y
        distance = math.hypot(dx, dy)
        if distance > self.RANGE:
            return False
        if distance > 1:
            facing = DIRECTIONS[self.direction]
            if (dx * facing[0] + dy * facing[1]) / distance < math.cos(self.HALF_ANGLE):
                return False
        return room.line_clear((self.x, self.y), (player.x, player.y))

    def notice_hiding(self, position):
        self.known_locker = True
        self.last_seen = position
        self.state = "chase"
        self.search_time = 0.0
        self.path = []

    def move_to(self, goal, speed, dt):
        self.repath -= dt
        if self.path_goal != goal or self.repath <= 0:
            self.path = self.navigator.path((self.x, self.y), goal)
            self.path_goal = goal
            self.repath = 0.45
        budget = speed * dt
        self.moving = False
        while self.path and budget > 0:
            target = self.path[0]
            dx, dy = target[0] - self.x, target[1] - self.y
            length = math.hypot(dx, dy)
            if length < 1:
                self.path.pop(0)
                continue
            self.face_motion(dx, dy)
            step = min(length, budget, 6)
            nx, ny = self.x + dx / length * step, self.y + dy / length * step
            if self.navigator.room.blocks(nx, ny):
                self.path = []
                break
            self.x, self.y = nx, ny
            self.distance += step
            self.moving = True
            budget -= step
        return math.dist((self.x, self.y), goal) < 12

    def face_motion(self, dx, dy):
        # Retain the current axis around 45 degrees instead of flickering on tiny path corrections.
        fx, fy = DIRECTIONS[self.direction]
        if fx and dx * fx > 0 and abs(dx) >= abs(dy) * 0.85:
            return
        if fy and dy * fy > 0 and abs(dy) >= abs(dx) * 0.85:
            return
        self.direction = (("right" if dx > 0 else "left") if abs(dx) > abs(dy)
                          else ("up" if dy > 0 else "down"))

    def update(self, dt, player, room):
        self.moving = False
        captured = self.update_behavior(dt, player, room)
        if self.moving:
            self.still_time = 0.0
        else:
            self.still_time += dt
            if self.still_time >= 0.12:
                self.gait_origin = self.distance
        return captured

    def update_behavior(self, dt, player, room):
        if not self.active:
            return False
        if self.delay > 0:
            self.delay -= dt
            return False
        if not player.hidden and math.dist((self.x, self.y), (player.x, player.y)) < 28:
            return True
        visible = self.can_see(player, room)
        if visible:
            self.last_seen = (player.x, player.y)
            self.lost_time = 0.0
            self.suspicion = min(1.0, self.suspicion + dt / 0.9)
            if self.suspicion >= 1:
                self.state = "chase"
        else:
            self.suspicion = max(0.0, self.suspicion - dt * 0.7)
            self.lost_time += dt
        if self.known_locker:
            if not player.hidden:
                self.known_locker = False
            elif (math.dist((self.x, self.y), self.last_seen) < 12
                  or self.move_to(self.last_seen, 165, dt)):
                self.moving = False
                self.direction = "up"
                self.search_time += dt
                return self.search_time > 1.0
            return False
        if self.state == "chase":
            self.move_to(self.last_seen, 165, dt)
            if visible and math.dist((self.x, self.y), (player.x, player.y)) < 31:
                return True
            if not visible and self.lost_time > 1:
                self.state, self.search_time = "search", 0.0
        elif self.state == "search":
            if (math.dist((self.x, self.y), self.last_seen) < 12
                    or self.move_to(self.last_seen, 110, dt)):
                self.moving = False
                self.search_time += dt
                self.direction = ["up", "right", "down", "left"][int(self.search_time / 0.85) % 4]
                if self.search_time > 3.4:
                    self.state = "return"
                    self.route_index = min(range(len(self.route)), key=lambda i: math.dist((self.x, self.y), self.route[i]))
        elif self.state == "return":
            if self.move_to(self.route[self.route_index], 100, dt):
                self.state = "patrol"
                self.route_index = (self.route_index + 1) % len(self.route)
        elif visible:
            self.moving = False
        elif self.move_to(self.route[self.route_index], 95, dt):
            self.route_index = (self.route_index + 1) % len(self.route)
        return False

    def draw_vision(self, room):
        dx, dy = DIRECTIONS[self.direction]
        color = (255, 111, 83) if self.state == "chase" else (237, 210, 133)
        light_fan((self.x, self.y), math.atan2(dy, dx), self.HALF_ANGLE, self.RANGE, room, color, 23)

    def draw(self):
        Reporter.draw_shadow(self)
        data = self.atlas["frames"][self.sprite_key()]
        left, top, width, height = data["rect"]
        px, py = data["pivot"]
        self.image.clip_draw(left, self.image.h - top - height, width, height,
                             (self.x + width / 2 - px) * SCALE,
                             (self.y + py - height / 2) * SCALE, width * SCALE, height * SCALE)

    def sprite_key(self):
        if not self.moving:
            return f"sight_guard.idle.{self.direction}.0"
        animation = self.atlas["animations"]["walk"]
        distance_per_frame = animation["cycleDistance"] / animation["frameCount"]
        frame = int((self.distance - self.gait_origin) / distance_per_frame) % animation["frameCount"]
        return f"sight_guard.walk.{self.direction}.{frame}"
