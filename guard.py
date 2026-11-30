import json
import math
from pathlib import Path

import pico2d

from direction import DIRECTIONS, facing_for
from effects import flashlight_reaches_guard, light_fan
from navigation import Navigator
from player import Reporter
from room import SCALE


class SightGuard:
    RANGE = 310
    HALF_ANGLE = math.radians(40)
    PATROL_SPEED = 118
    CHASE_SPEED = 195
    SEARCH_SPEED = 130
    RETURN_SPEED = 120
    SCAN_DIRECTIONS = ("up", "right", "down", "left")
    SCAN_STEP = 0.85
    SCAN_DURATION = len(SCAN_DIRECTIONS) * SCAN_STEP
    SOUND_CHECK_TIME = 0.45
    ROUTE_STALL_LIMIT = 1.5
    REPATH_INTERVAL = 0.18
    CHASE_STALL_LIMIT = 0.65
    LOCKER_CHECK_TIME = 1.0
    LIGHT_NOTICE_TIME = .10
    LIGHT_LOOK_TIME = .72
    LIGHT_COOLDOWN = 1.55

    def __init__(self, room, route=None):
        assets = Path(__file__).parent / "assets/sprites"
        self.image = pico2d.load_image(str(assets / "sight-guard-motion-8way.png"))
        self.atlas = json.loads((assets / "sight-guard-motion-8way.json").read_text(encoding="utf-8"))
        self.navigator = Navigator(room)
        self.full_route = room.full_patrol if route is None else route
        self.route = room.patrol if route is None else route
        self.active = True
        self.reset()

    def reset(self):
        self.x, self.y = map(float, self.route[0])
        self.state, self.route_index = "patrol", 1
        next_x, next_y = self.route[1]
        self.direction = facing_for(next_x - self.x, next_y - self.y)
        self.suspicion = self.lost_time = self.search_time = 0.0
        self.search_duration = self.SCAN_DURATION
        self.search_stall = self.route_stall = self.locker_stall = self.chase_stall = 0.0
        self.forced_sound = 0.0
        self.light_exposure = self.light_look = self.light_cooldown = 0.0
        self.last_walkable = (self.x, self.y)
        self.patrol_resume = None
        self.path, self.path_goal = [], None
        self.repath = 0.0
        self.distance = 0.0
        self.gait_origin = 0.0
        self.still_time = 0.0
        self.moving = False
        self.delay = 1.5
        self.known_locker = False
        self.tracking_footprints = False
        self.last_seen = (self.x, self.y)

    def activate(self):
        self.active = True
        self.route = self.full_route
        self.reset()

    def respond_to_noise(self, position):
        if self.route != self.full_route:
            self.route = self.full_route
            if self.state == "patrol":
                self.route_index = min(range(len(self.route)),
                                       key=lambda i: math.dist((self.x, self.y), self.route[i]))
            self.route_index %= len(self.route)
        if self.state != "chase":
            self.remember_patrol()
            self.begin_search(position)
            self.delay = 1.0
            self.moving = False

    def hear(self, position, *, lure=False):
        if self.state == "chase" or (self.forced_sound > 0 and not lure):
            return
        if lure:
            self.forced_sound = 3.0
        if self.state == "search" and self.search_time == 0 and not lure:
            self.last_seen = position
        elif self.state in ("patrol", "return", "search") and (lure or self.state != "search"):
            self.remember_patrol()
            self.begin_search(position)

    def remember_patrol(self):
        if self.state == "patrol":
            self.patrol_resume = (self.x, self.y)

    def hears(self, position, radius):
        return self.active and math.dist((self.x, self.y), position) <= radius

    def investigate_sound(self, position, *, lure=False):
        if self.state in ("patrol", "return") or (lure and self.state == "search"):
            self.remember_patrol()
            self.begin_search(position, duration=self.SOUND_CHECK_TIME)

    def begin_search(self, position, *, duration=SCAN_DURATION):
        self.state, self.last_seen = "search", position
        self.search_time = self.search_stall = 0.0
        self.search_duration = duration
        self.path_goal = None
        self.light_look = 0.0
        self.tracking_footprints = False

    def resume_route(self):
        self.state = "return"
        self.route_stall = 0.0
        self.path_goal = None

    def can_see(self, player, room):
        return not player.hidden and self.can_see_point((player.x, player.y), room)

    def can_see_point(self, position, room):
        dx, dy = position[0] - self.x, position[1] - self.y
        distance = math.hypot(dx, dy)
        if distance > self.RANGE:
            return False
        if distance > 1:
            facing = DIRECTIONS[self.direction]
            if (dx * facing[0] + dy * facing[1]) / distance < math.cos(self.HALF_ANGLE):
                return False
        return room.line_clear((self.x, self.y), position)

    def notice_hiding(self, position):
        self.remember_patrol()
        self.known_locker = True
        self.begin_search(position, duration=self.LOCKER_CHECK_TIME)
        self.locker_stall = 0.0

    def move_to(self, goal, speed, dt):
        goal = tuple(goal)
        position = (self.x, self.y)
        self.repath -= dt
        # Keep a valid detour until the moving target has shifted enough to justify replanning.
        changed = self.path_goal != goal
        if self.path_goal is None or (changed and (self.repath <= 0 or
                                                   (not self.path and self.navigator.clear(position, goal)))):
            self.path = self.navigator.path(position, goal)
            self.path_goal = goal
            self.repath = self.REPATH_INTERVAL
        budget = speed * dt
        self.moving = False
        while self.path and budget > 0:
            target = self.path[0]
            dx, dy = target[0] - self.x, target[1] - self.y
            length = math.hypot(dx, dy)
            if length < 0.001:
                self.path.pop(0)
                continue
            step = min(length, budget, 6)
            nx, ny = self.x + dx / length * step, self.y + dy / length * step
            if not self.navigator.clear((self.x, self.y), (nx, ny)):
                if self.repath <= 0:
                    self.path_goal = None
                break
            self.face_motion(dx, dy)
            self.x, self.y = nx, ny
            self.last_walkable = (nx, ny)
            self.distance += step
            self.moving = True
            budget -= step
            if step >= length:
                self.path.pop(0)
        return (not self.path and math.dist((self.x, self.y), goal) < 1 and
                self.navigator.clear((self.x, self.y), goal))

    def face_motion(self, dx, dy):
        self.direction = facing_for(dx, dy, self.direction, margin=6)

    def update(self, dt, player, room, *, flashlight=False):
        self.moving = False
        if not self.active:
            return False
        self.forced_sound = max(0.0, self.forced_sound - dt)
        if room.blocks(self.x, self.y):
            # Recovery for a bad edited spawn or an already invalid position.
            if not room.blocks(*self.last_walkable):
                position = self.last_walkable
            else:
                position = self.navigator.closest_walkable((self.x, self.y))
            if position is None:
                return False
            self.x, self.y = self.last_walkable = position
            self.path_goal = None
        else:
            self.last_walkable = (self.x, self.y)
        captured = self.update_behavior(dt, player, room, flashlight=flashlight)
        if self.moving:
            self.still_time = 0.0
        else:
            self.still_time += dt
            if self.still_time >= 0.12:
                self.gait_origin = self.distance
        return captured

    def notice_flashlight(self, dt, player, room, flashlight):
        self.light_look = max(0.0, self.light_look - dt)
        self.light_cooldown = max(0.0, self.light_cooldown - dt)
        if not (flashlight and self.state in ("patrol", "return")
                and not self.known_locker and not self.forced_sound
                and flashlight_reaches_guard(player, self, room)):
            self.light_exposure = 0.0
            return
        previous = self.light_exposure
        self.light_exposure += dt
        if not self.light_cooldown and previous < self.LIGHT_NOTICE_TIME <= self.light_exposure:
            self.direction = facing_for(player.x - self.x, player.y - self.y)
            self.light_look = self.LIGHT_LOOK_TIME
            self.light_cooldown = self.LIGHT_COOLDOWN

    def update_behavior(self, dt, player, room, *, flashlight=False):
        if not self.active:
            return False
        if self.delay > 0:
            self.delay -= dt
            return False
        if (not player.hidden and math.dist((self.x, self.y), (player.x, player.y)) < 28
                and room.line_clear((self.x, self.y), (player.x, player.y))):
            return True
        self.notice_flashlight(dt, player, room, flashlight)
        visible = self.can_see(player, room)
        if visible:
            self.lost_time = 0.0
            self.suspicion = min(1.0, self.suspicion + dt / 0.9)
            if self.suspicion >= 1 and self.state != "chase":
                self.remember_patrol()
                self.state = "chase"
                self.light_look = 0.0
                self.tracking_footprints = False
                self.chase_stall = 0
                self.path_goal = None
            if self.state == "chase":
                self.last_seen = (player.x, player.y)
        else:
            self.suspicion = max(0.0, self.suspicion - dt * 0.7)
            self.lost_time += dt
        if self.known_locker:
            if not player.hidden:
                self.known_locker = False
            elif self.move_to(self.last_seen, self.CHASE_SPEED, dt):
                self.moving = False
                self.direction = "up"
                self.search_time += dt
                if self.search_time >= self.LOCKER_CHECK_TIME:
                    self.known_locker = False
                    self.suspicion = 0.0
                    self.resume_route()
                return False
            else:
                self.locker_stall = 0.0 if self.moving else self.locker_stall + dt
                if self.locker_stall >= self.ROUTE_STALL_LIMIT:
                    self.known_locker = False
                    self.begin_search(self.last_seen)
                return False
        if self.light_look > 0 and self.state in ("patrol", "return"):
            return False
        if self.state == "chase":
            self.move_to(self.last_seen, self.CHASE_SPEED, dt)
            if visible and math.dist((self.x, self.y), (player.x, player.y)) < 31:
                return True
            self.chase_stall = 0.0 if self.moving else self.chase_stall + dt
            if self.chase_stall >= self.CHASE_STALL_LIMIT:
                # A target may be visible through a gap too narrow for the guard's feet.
                self.suspicion = 0.0
                self.begin_search(self.last_seen)
            elif not visible and self.lost_time > 1:
                self.begin_search(self.last_seen)
        elif self.state == "search":
            # Hold the current look direction while confirming a sighting.
            self.search(dt, hold_facing=visible)
        elif self.state == "return":
            self.return_to_patrol(dt)
        elif not visible:
            self.patrol(dt)
        return False

    def search(self, dt, hold_facing=False):
        if self.search_time == 0:
            near = math.dist((self.x, self.y), self.last_seen) < 12
            arrived = (near and self.navigator.clear((self.x, self.y), self.last_seen)
                       or self.move_to(self.last_seen, self.SEARCH_SPEED, dt))
            self.search_stall = 0.0 if self.moving else self.search_stall + dt
            if not arrived and self.search_stall < 0.65:
                return
        self.moving = False
        if self.search_duration == self.SCAN_DURATION and (not hold_facing or self.search_time == 0):
            index = int(self.search_time / self.SCAN_STEP)
            self.direction = self.SCAN_DIRECTIONS[min(index, len(self.SCAN_DIRECTIONS) - 1)]
        self.search_time += dt
        if self.search_time >= self.search_duration:
            self.resume_route()

    def return_to_patrol(self, dt):
        target = self.patrol_resume if self.patrol_resume is not None else self.route[self.route_index]
        if self.move_to(target, self.RETURN_SPEED, dt):
            if self.patrol_resume is None:
                self.route_index = (self.route_index + 1) % len(self.route)
            self.patrol_resume = None
            self.route_stall = 0.0
            self.state = "patrol"
        else:
            self.route_stall = 0.0 if self.moving else self.route_stall + dt
            if self.route_stall >= self.ROUTE_STALL_LIMIT:
                if self.patrol_resume is None:
                    self.route_index = (self.route_index + 1) % len(self.route)
                self.patrol_resume = None
                self.route_stall = 0.0
                self.path_goal = None

    def patrol(self, dt):
        arrived = self.move_to(self.route[self.route_index], self.PATROL_SPEED, dt)
        self.route_stall = 0.0 if self.moving else self.route_stall + dt
        if self.route_stall >= 0.5 and not arrived and self.repath <= 0:
            self.path_goal = None
        if arrived or self.route_stall >= self.ROUTE_STALL_LIMIT:
            self.route_index = (self.route_index + 1) % len(self.route)
            self.route_stall = 0.0
            self.path_goal = None

    def draw_vision(self, room):
        dx, dy = DIRECTIONS[self.direction]
        color, opacity, rim = ((255, 129, 105), 120, 23) if self.state == "chase" else ((249, 226, 162), 94, 15)
        light_fan((self.x, self.y), math.atan2(dy, dx), self.HALF_ANGLE, self.RANGE,
                  room, color, opacity, rim_alpha=rim)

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
        cycle_distance = animation.get("cycleDistanceByDirection", {}).get(self.direction, animation["cycleDistance"])
        distance_per_frame = cycle_distance / animation["frameCount"]
        frame = int((self.distance - self.gait_origin) / distance_per_frame) % animation["frameCount"]
        return f"sight_guard.walk.{self.direction}.{frame}"
