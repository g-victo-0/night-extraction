"""Collision-aware navigation shared by the guard and background play-throughs."""
import heapq
import math


class Navigator:
    STEP = 20

    def __init__(self, room):
        self.room = room
        left, bottom, right, top = room.bounds
        step = self.STEP
        self.nodes = {
            (x, y) for x in range(math.ceil(left / step) * step, int(right), step)
            for y in range(math.ceil(bottom / step) * step, int(top), step)
            if not room.blocks(x, y)
        }
        self.edges = {}
        self._patrol_route = None
        self._patrol_legs = ()

    def patrol_legs(self, route):
        waypoints = tuple(map(tuple, route))
        if waypoints != self._patrol_route:
            self._patrol_route = waypoints
            self._patrol_legs = tuple(
                (start, *self.path(start, end))
                for start, end in zip(waypoints, waypoints[1:] + waypoints[:1])
                if start != end and not self.room.blocks(*start)
            )
        return self._patrol_legs

    def closest_walkable(self, position):
        return min((point for point in self.nodes if not self.room.blocks(*point)),
                   key=lambda point: (math.dist(point, position), point), default=None)

    def clear(self, start, end):
        return self.room.movement_clear(start, end)

    def neighbors(self, current):
        if current not in self.edges:
            x, y = current
            step = self.STEP
            candidates = ((x + step, y), (x - step, y), (x, y + step), (x, y - step))
            self.edges[current] = tuple(point for point in candidates
                                        if point in self.nodes and self.clear(current, point))
        return self.edges[current]

    def path(self, start, end, smooth=True):
        if smooth and self.clear(start, end):
            return [end]
        first = next((point for point in sorted(self.nodes, key=lambda p: (math.dist(p, start), p))
                      if self.clear(start, point)), None)
        if first is None:
            return []

        frontier = [(math.dist(first, end), 0, first)]
        costs, previous = {first: 0}, {}
        closest = first
        best_distance = math.dist(first, end)
        found = False
        while frontier:
            _, cost, current = heapq.heappop(frontier)
            if cost != costs[current]:
                continue
            distance = math.dist(current, end)
            if distance < best_distance:
                closest, best_distance = current, distance
            if distance <= self.STEP * 1.5 and self.clear(current, end):
                closest, found = current, True
                break
            for point in self.neighbors(current):
                new_cost = cost + self.STEP
                if new_cost < costs.get(point, math.inf):
                    costs[point], previous[point] = new_cost, current
                    heapq.heappush(frontier, (new_cost + math.dist(point, end), new_cost, point))

        # If the target is inside furniture, search from the nearest reachable tile.
        path = [closest]
        while path[-1] != first:
            path.append(previous[path[-1]])
        path.reverse()
        if found and path[-1] != end:
            path.append(end)
        if not smooth:
            return path

        smoothed, anchor, index = [], start, 0
        while index < len(path):
            farthest = next(candidate for candidate in range(len(path) - 1, index - 1, -1)
                            if self.clear(anchor, path[candidate]))
            anchor = path[farthest]
            smoothed.append(anchor)
            index = farthest + 1
        return smoothed
