"""Unit vectors and facing sectors for the eight character directions."""
import math


DIRECTIONS = {
    "right": (1, 0), "up-right": (1, 1), "up": (0, 1), "up-left": (-1, 1),
    "left": (-1, 0), "down-left": (-1, -1), "down": (0, -1), "down-right": (1, -1),
}
DIRECTIONS = {name: (x / math.hypot(x, y), y / math.hypot(x, y)) for name, (x, y) in DIRECTIONS.items()}


def facing_for(dx, dy, previous=None, margin=0):
    length = math.hypot(dx, dy)
    if not length:
        return previous or "up"
    if previous:
        x, y = DIRECTIONS[previous]
        if (dx * x + dy * y) / length >= math.cos(math.radians(22.5 + margin)):
            return previous
    return max(DIRECTIONS, key=lambda name: dx * DIRECTIONS[name][0] + dy * DIRECTIONS[name][1])
