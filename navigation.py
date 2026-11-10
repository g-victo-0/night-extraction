"""Collision-aware navigation shared by the guard and background play-throughs."""
import heapq
import math


class Navigator:
    STEP = 20

    def __init__(self, room):
        self.room = room
        left, bottom, right, top = room.bounds
        self.nodes = {
            (x, y) for x in range(math.ceil(left / 20) * 20, int(right), 20)
            for y in range(math.ceil(bottom / 20) * 20, int(top), 20)
            if not room.blocks(x, y)
        }

    def clear(self, start, end):
        steps = max(1, math.ceil(math.dist(start, end) / 6))
        return all(not self.room.blocks(start[0] + (end[0] - start[0]) * n / steps,
                                        start[1] + (end[1] - start[1]) * n / steps)
                   for n in range(steps + 1))

    def path(self, start, end, smooth=True):
        if smooth and self.clear(start, end):
            return [end]
        first = min(self.nodes, key=lambda p: math.dist(p, start))
        goal = min(self.nodes, key=lambda p: math.dist(p, end))
        frontier = [(0, first)]
        costs, previous = {first: 0}, {}
        while frontier:
            _, current = heapq.heappop(frontier)
            if current == goal:
                break
            for dx, dy in [(20, 0), (-20, 0), (0, 20), (0, -20)]:
                point = current[0] + dx, current[1] + dy
                new_cost = costs[current] + 20
                if point in self.nodes and new_cost < costs.get(point, float("inf")):
                    costs[point], previous[point] = new_cost, current
                    heapq.heappush(frontier, (new_cost + math.dist(point, goal), point))
        if goal not in costs:
            return []
        path, current = [goal], goal
        while current != first:
            current = previous[current]
            path.append(current)
        path.reverse()
        if self.clear(goal, end):
            path.append(end)
        if not smooth:
            return path
        # Remove grid zigzags while retaining the same walkable corridor.
        smoothed, anchor, index = [], start, 0
        while index < len(path):
            farthest = index
            for candidate in range(index, len(path)):
                if self.clear(anchor, path[candidate]):
                    farthest = candidate
            anchor = path[farthest]
            smoothed.append(anchor)
            index = farthest + 1
        return smoothed
