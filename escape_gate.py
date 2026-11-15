"""Render the east exit along the axis of the gallery wall."""
from room import SCALE
from ui import panel


def draw_east_gate(room, gate, opening=0.0):
    # Cover the painted door with the neighboring stone before drawing the leaves.
    bottom, width, height = 422, 23, 104
    room.image.clip_draw(1596, bottom, width, height,
                         (1571 + width / 2) * SCALE, (bottom + height / 2) * SCALE,
                         width * SCALE, height * SCALE)

    low, high = gate.y - 50, gate.y + 53
    center, rail = gate.y + 1, gate.x + 2

    def band(x, y, w, h, color):
        panel(x * SCALE, y * SCALE, w * SCALE, h * SCALE, color)

    band(rail - 4, low, 8, high - low, (22, 32, 32))
    band(rail + 1, low, 1, high - low, (72, 84, 75))
    for outer, direction in ((low, 1), (high, -1)):
        inside = center + (outer - center) * opening
        lo, hi = sorted((outer, inside))
        if hi - lo <= 1:
            continue
        band(rail - 5, lo, 10, hi - lo, (29, 33, 31))
        band(rail - 4, lo, 2, hi - lo, (118, 106, 73))
        band(rail + 2, lo, 2, hi - lo, (65, 67, 54))
        # Each handle travels with its leaf and disappears into its own jamb.
        grip = inside - direction * 5
        if lo + 3 <= grip <= hi - 3:
            band(rail - 6, grip - 3, 12, 6, (112, 76, 38))
            band(rail - 5, grip, 8, 2, (210, 151, 63))
    for y in (low - 2, high - 2):
        band(rail - 6, y, 12, 4, (76, 69, 49))
