"""The restoration room's single-stroke circuit."""
import pico2d as p

from ui import LIGHT, MUTED, frame, heading_rule, panel


class PowerTrace:
    START, END = 0, 24
    CELLS = frozenset(range(25)) - {7, 12, 15, 20}
    CELL = 49
    SIZE = 600
    DIRECTIONS = {p.SDLK_w: (0,-1), p.SDLK_UP: (0,-1), p.SDLK_s: (0,1), p.SDLK_DOWN: (0,1),
                  p.SDLK_a: (-1,0), p.SDLK_LEFT: (-1,0), p.SDLK_d: (1,0), p.SDLK_RIGHT: (1,0)}

    def __init__(self):
        self.path = [self.START]
        self.dragging = False
        self.status = ""

    @property
    def solved(self):
        return self.path[-1] == self.END and len(self.path) == len(self.CELLS)

    def select(self, cell):
        if cell not in self.CELLS or self.solved:
            return
        here = self.path[-1]
        distance = abs(here % 5 - cell % 5) + abs(here // 5 - cell // 5)
        if distance != 1:
            return
        if len(self.path) > 1 and cell == self.path[-2]:
            self.path.pop()
            self.status = ""
        elif cell in self.path:
            self.status = "이미 지난 칸이다."
        elif cell == self.END and len(self.path) != len(self.CELLS) - 1:
            self.status = "회색 칸을 모두 지나야 한다."
        else:
            self.path.append(cell)
            self.status = ""

    def key(self, key):
        if key == p.SDLK_r:
            self.path[:] = [self.START]
            self.status = ""
        elif key == p.SDLK_BACKSPACE and len(self.path) > 1:
            self.path.pop()
            self.status = ""
        elif key in self.DIRECTIONS:
            dx, dy = self.DIRECTIONS[key]
            x, y = self.path[-1] % 5 + dx, self.path[-1] // 5 + dy
            if 0 <= x < 5 and 0 <= y < 5:
                self.select(y * 5 + x)

    def cell_at(self, px, py, x):
        col, row = (px - (x + 36)) // self.CELL, (470 - py) // self.CELL
        return row * 5 + col if 0 <= col < 5 and 0 <= row < 5 else None

    def trace_to(self, cell):
        if cell not in self.CELLS:
            return
        here = self.path[-1]
        if here == cell:
            return
        if cell % 5 == here % 5:
            stride = 5 if cell > here else -5
        elif cell // 5 == here // 5:
            stride = 1 if cell > here else -1
        else:
            return
        for point in range(here + stride, cell + stride, stride):
            previous = self.path[-1]
            self.select(point)
            if previous == self.path[-1]:
                break

    def pointer(self, event, x):
        cell = self.cell_at(event.x, 719 - event.y, x)
        if event.type == p.SDL_MOUSEMOTION:
            if self.dragging:
                self.trace_to(cell)
        elif event.button == p.SDL_BUTTON_LEFT:
            if event.type == p.SDL_MOUSEBUTTONDOWN:
                self.dragging = cell in self.CELLS
                self.select(cell)
            else:
                if self.dragging:
                    self.trace_to(cell)
                self.dragging = False

    def draw(self, ui, x):
        frame(x, 151, self.SIZE, 415)
        ui.heading.draw(x + 35, 531, "복원실 차단기")
        ui.small.draw(x + 562, 529, "Q 닫기", MUTED, "right")
        heading_rule(x + 36, 503, 528)
        green = (134, 216, 173)
        occupied = set(self.path)

        def cell_corner(cell):
            return x + 36 + cell % 5 * self.CELL, 470 - (cell // 5 + 1) * self.CELL

        for cell in range(25):
            cx, cy = cell_corner(cell)
            color = (33, 48, 49)
            if cell in self.CELLS:
                color = (68, 76, 77)
            if cell in occupied:
                color = (52, 87, 75)
            if cell == self.END:
                color = (118, 91, 55)
            panel(cx + 2, cy + 2, 45, 45, color)
        for a, b in zip(self.path, self.path[1:]):
            ax, ay = cell_corner(a)
            bx, by = cell_corner(b)
            panel(min(ax, bx) + 21, min(ay, by) + 21, abs(bx - ax) + 7, abs(by - ay) + 7, green)
        for cell, label in ((self.START, "시작"), (self.END, "도착")):
            cx, cy = cell_corner(cell)
            panel(cx + 4, cy + 15, 41, 19, (61, 87, 76) if cell == self.START else (118, 91, 55))
            ui.small.draw(cx + 24, cy + 24, label, LIGHT, "center")
        if len(self.path) > 1:
            cx, cy = cell_corner(self.path[-1])
            panel(cx + 19, cy + 19, 11, 11, (185, 243, 200))

        tx = x + 317
        ui.body.draw(tx, 457, f"회색 칸  {len(self.path) - 1 - (self.END in self.path)} / {len(self.CELLS) - 2}", green)
        for i, line in enumerate(("시작에서 선을 긋고", "회색 칸을 한 번씩 지나", "마지막에 도착 칸을 잇는다.")):
            ui.small.draw(tx, 403 - i * 27, line, LIGHT)
        ui.small.draw(tx, 280, self.status or "직전 칸으로 되돌릴 수 있다.", MUTED)
        heading_rule(x + 36, 202, 528)
        ui.small.draw(x + 36, 177, "드래그 / 방향키    Backspace 한 칸 취소    R 초기화", MUTED)
