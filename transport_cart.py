"""A world-space evidence cart rendered in the room's existing pixel style."""
import math

from direction import DIRECTIONS
from room import SCALE
from ui import panel


class TransportCart:
    def __init__(self, courier):
        self.courier = courier
        self.loaded = True

    @property
    def position(self):
        dx, dy = DIRECTIONS[self.courier.direction]
        return self.courier.x + dx * 29, self.courier.y + dy * 29

    @property
    def y(self):
        return self.position[1]

    def draw(self):
        wx, wy = self.position
        x, y = round(wx * SCALE), round(wy * SCALE)
        bob = int(self.courier.moving and math.sin(self.courier.distance / 8) > 0)
        panel(x - 30, y - 9, 60, 11, (4, 10, 14), 125)
        for offset in (-22, 18):
            panel(x + offset, y - 5, 9, 12, (13, 24, 29))
            panel(x + offset + 2, y - 2, 4, 6, (112, 128, 128))
        panel(x - 31, y + 5 + bob, 62, 27, (49, 63, 67))
        panel(x - 28, y + 9 + bob, 56, 21, (104, 86, 56))
        panel(x - 31, y + 30 + bob, 62, 3, (205, 174, 105))
        for offset in (-31, 28):
            panel(x + offset, y + 5 + bob, 3, 42, (168, 144, 93))
        if self.loaded:
            for i in range(3):
                panel(x - 22 + i, y + 28 + i * 4 + bob, 43, 8, (183 + i * 13, 173 + i * 9, 140 + i * 8))
            panel(x - 3, y + 28 + bob, 5, 20, (150, 52, 40))
            panel(x - 18, y + 43 + bob, 14, 1, (92, 90, 73))
