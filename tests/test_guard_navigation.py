import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from guard import SightGuard
from game import Game
from restoration import Restoration, Workshop
from room import Archive


class GuardNavigationTests(unittest.TestCase):
    def setUp(self):
        images = patch("pico2d.load_image")
        images.start().return_value.configure_mock(w=345, h=144)
        self.addCleanup(images.stop)
        self.room = Workshop()
        self.guard = SightGuard(self.room)
        self.guard.delay = 0
        self.player = SimpleNamespace(hidden=True, x=835, y=246)

    def step(self, dt=0.05):
        guard = self.guard
        captured = guard.update(dt, self.player, self.room)
        self.assertFalse(self.room.blocks(guard.x, guard.y))
        return captured

    def test_workshop_guard_follows_prints_only_to_edge_of_dust(self):
        with patch("pico2d.load_font"):
            game = Restoration(Game())
        player, guard = game.reporter, game.guard
        player.x, player.y, player.direction = 1180, 248, "right"
        guard.x, guard.y, guard.direction = 1460, 465, "down"
        guard.delay, guard.route_index = 2.2, 2
        followed = set()
        for frame in range(120):
            horizontal = 1 if 5 <= frame < 23 else -1 if 30 <= frame < 62 else 0
            vertical = -1 if 23 <= frame < 30 else 0
            game.update(.06, horizontal, vertical)
            if game.room.dust.following is not None:
                followed.add(game.room.dust.following.index)
        dust = game.room.dust
        self.assertFalse(game.caught)
        self.assertFalse(dust.contains((player.x, player.y)))
        self.assertTrue(all(dust.contains(mark.position) for mark in dust.marks))
        self.assertGreater(len(followed), 1)
        self.assertEqual(max(followed), dust.marks[-1].index)
        self.assertIsNone(dust.following)
        self.assertIn(guard.state, ("return", "patrol"))

    def test_patrol_completes_two_rectangles_without_stalling(self):
        points = self.room.patrol
        self.assertEqual(len(points), 4)
        self.assertEqual(len({x for x, _ in points}), 2)
        self.assertEqual(len({y for _, y in points}), 2)
        route = []
        for _ in range(1600):
            index = self.guard.route_index
            self.step()
            if self.guard.route_index != index:
                position = (self.guard.x, self.guard.y)
                self.assertLess(math.dist(position, points[index]), 1)
                route.append(index)
                if len(route) == 8:
                    break
        self.assertEqual(route, [1, 2, 3, 0] * 2)

    def test_lost_target_is_searched_in_four_directions_then_original_position(self):
        guard = self.guard
        guard.x, guard.y = 835, 610
        guard.direction = "down"
        # First trigger the normal sighting path on the north side of the workbench.
        self.player = SimpleNamespace(hidden=False, x=835, y=572)
        for _ in range(30):
            self.step()
            if guard.state == "chase":
                break
        self.assertEqual(guard.state, "chase")
        original = guard.patrol_resume
        next_index = guard.route_index
        self.player.hidden = True
        # Simulate loss after a pursuit around the workbench has already started.
        guard.x, guard.y = 835, 430
        guard.path_goal = None
        guard.lost_time = 1.1
        self.step()

        seen = []
        scan_position = None
        for _ in range(650):
            self.assertFalse(self.step())
            if guard.state == "search" and guard.search_time:
                if scan_position is None:
                    scan_position = (guard.x, guard.y)
                self.assertEqual((guard.x, guard.y), scan_position)
                if not seen or seen[-1] != guard.direction:
                    seen.append(guard.direction)
            if guard.state == "patrol":
                break
        self.assertEqual(seen, ["up", "right", "down", "left"])
        self.assertLess(math.dist(scan_position, (835, 572)), 12)
        self.assertEqual(guard.state, "patrol")
        self.assertLess(math.dist((guard.x, guard.y), original), 1)
        self.assertEqual(guard.route_index, next_index)

    def test_search_can_find_player_again_while_turning(self):
        guard = self.guard
        guard.x, guard.y = 835, 640
        guard.begin_search((835, 640))
        self.player = SimpleNamespace(hidden=False, x=970, y=640)
        for _ in range(65):
            self.step()
            if guard.state == "chase":
                break
        self.assertEqual(guard.state, "chase")
        self.assertEqual(guard.last_seen, (970, 640))

    def test_unreachable_target_ends_at_reachable_side_of_workbench(self):
        navigator = self.guard.navigator
        start, blocked = (835, 425), (835, 510)
        self.assertTrue(self.room.blocks(*blocked))
        path = navigator.path(start, blocked)
        self.assertTrue(path)
        self.assertLess(math.dist(path[-1], blocked), 70)
        for a, b in zip([start, *path], path):
            self.assertTrue(navigator.clear(a, b))

    def test_path_detects_short_diagonal_graze_even_with_clear_endpoints(self):
        room = Archive()
        room.obstacles = [(300, 300, 400, 400)]
        a, b = (286, 308), (301, 290)
        self.assertFalse(room.blocks(*a))
        self.assertFalse(room.blocks(*b))
        self.assertFalse(room.movement_clear(a, b))
        self.assertTrue(room.movement_clear((287, 310), (287, 420)))


    def test_guard_recovers_from_an_invalid_position_without_staying_in_the_wall(self):
        self.guard.update(.05, self.player, self.room)
        anchor = (self.guard.x, self.guard.y)
        self.guard.x, self.guard.y = 835, 510
        self.assertTrue(self.room.blocks(835, 510))
        dt = 0.05
        self.step(dt)
        self.assertLessEqual(math.dist((self.guard.x, self.guard.y), anchor),
                             self.guard.PATROL_SPEED * dt + 1e-6)
        for _ in range(30):
            self.step()
        self.assertGreater(math.dist((self.guard.x, self.guard.y), anchor), 100)

    def test_blocked_chase_enters_a_bounded_search(self):
        self.guard.x, self.guard.y, self.guard.direction = 835, 430, "up"
        self.guard.state = "chase"
        self.guard.last_seen = (835, 510)
        self.guard.suspicion = 1
        with patch.object(self.guard, "can_see", return_value=True):
            with patch.object(self.guard.navigator, "path", return_value=[]):
                for _ in range(20):
                    self.step()
                    if self.guard.state == "search":
                        break
        self.assertEqual(self.guard.state, "search")
        self.assertLess(self.guard.suspicion, 1)

    def test_lure_is_not_overwritten_by_a_passers_footsteps(self):
        self.guard.hear((311, 410), lure=True)
        self.guard.hear((510, 510))
        self.assertEqual(self.guard.last_seen, (311, 410))
