"""A wall camera that sweeps left and right and calls the guards when it spots the reporter."""
import math

from effects import light_fan
from room import SCALE
from ui import panel


class SecurityCamera:
    RANGE = 330
    HALF_ANGLE = math.radians(18)
    SWEEP = math.radians(35)
    PERIOD = 7.0
    SPOT_TIME = .35
    ALERT_TIME = 2.4
    COOLDOWN = 4.0

    def __init__(self, position, facing):
        self.x, self.y = position
        self.facing = math.radians(facing)
        self.time = 0.0
        self.watch = 0.0
        self.alert = 0.0
        self.cooldown = 0.0

    def reset(self):
        self.watch = self.alert = self.cooldown = 0.0

    @property
    def angle(self):
        # Ease at both ends so the camera seems to pause before turning back.
        return self.facing + self.SWEEP * math.sin(self.time * math.tau / self.PERIOD)

    def sees(self, player, room):
        if player.hidden:
            return False
        dx, dy = player.x - self.x, player.y - self.y
        distance = math.hypot(dx, dy)
        if distance > self.RANGE or distance < 1:
            return False
        if (dx * math.cos(self.angle) + dy * math.sin(self.angle)) / distance < math.cos(self.HALF_ANGLE):
            return False
        return room.line_clear((self.x, self.y), (player.x, player.y))

    def update(self, dt, player, room):
        """Advance the sweep. Return True on the frame the camera raises an alert."""
        self.alert = max(0.0, self.alert - dt)
        self.cooldown = max(0.0, self.cooldown - dt)
        if self.alert:
            # Hold on the reporter's last position while the alarm sounds.
            return False
        self.time += dt
        if not self.cooldown and self.sees(player, room):
            self.watch += dt
        else:
            self.watch = max(0.0, self.watch - dt)
        if self.watch < self.SPOT_TIME:
            return False
        self.watch = 0.0
        self.alert, self.cooldown = self.ALERT_TIME, self.COOLDOWN
        return True

    def draw_vision(self, room):
        if self.alert:
            pulse = .5 + .5 * math.sin(self.alert * 14)
            color, alpha, rim = (255, 96, 82), round(90 + 50 * pulse), 30
        else:
            warning = self.watch / self.SPOT_TIME
            color = (round(132 + 120 * warning), round(206 - 90 * warning), round(232 - 140 * warning))
            alpha, rim = round(62 + 40 * warning), 14
        light_fan((self.x, self.y), self.angle, self.HALF_ANGLE, self.RANGE, room, color, alpha, rim_alpha=rim)

    def draw_alarm(self):
        """Pulse the screen edges red while the alarm sounds."""
        if not self.alert:
            return
        alpha = round(70 + 60 * math.sin(self.alert * 14))
        for inset in range(6):
            fade = alpha * (1 - inset / 6)
            panel(0, 720 - 8 - inset * 8, 1280, 8, (200, 40, 32), fade)
            panel(0, inset * 8, 1280, 8, (200, 40, 32), fade)
            panel(inset * 8, 0, 8, 720, (200, 40, 32), fade)
            panel(1280 - 8 - inset * 8, 0, 8, 720, (200, 40, 32), fade)

    def draw(self):
        x, y = self.x * SCALE, self.y * SCALE
        panel(x - 9, y + 6, 18, 6, (44, 52, 56))
        dx, dy = math.cos(self.angle), math.sin(self.angle)
        for step in range(5):
            panel(x + dx * step * 3 - 5, y + dy * step * 3 - 3, 10, 7, (70, 80, 84) if step < 4 else (28, 33, 36))
        blink = self.alert or (self.time % 1.2) < .2
        panel(x - 2, y + 7, 4, 4, (238, 82, 66) if blink else (92, 40, 36))
