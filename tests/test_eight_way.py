import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from direction import DIRECTIONS
from gallery import Gallery
from game import Game
from player import Reporter
from room import Archive


class EightWayTests(unittest.TestCase):
    def setUp(self):
        images = patch("pico2d.load_image")
        images.start().return_value.configure_mock(w=345, h=144)
        self.addCleanup(images.stop)
        fonts = patch("pico2d.load_font")
        fonts.start()
        self.addCleanup(fonts.stop)
        self.open_floor = SimpleNamespace(movement_clear=lambda start, end: True)

    def test_reporter_moves_and_draws_all_eight_directions_at_equal_speed(self):
        for direction, vector in DIRECTIONS.items():
            with self.subTest(direction=direction):
                player = Reporter((800, 420))
                frames = set()
                for _ in range(24):
                    player.update(.02, *vector, self.open_floor)
                    frames.add(player.sprite_key())
                self.assertAlmostEqual(math.dist((player.x, player.y), (800, 420)), 105.6)
                self.assertEqual(frames, {f"reporter.walk.{direction}.{i}" for i in range(4)})
                self.assertTrue(frames <= player.atlas["frames"].keys())
                player.update(.02, 0, 0, self.open_floor)
                self.assertEqual(player.sprite_key(), f"reporter.idle.{direction}.0")

    def test_wall_slide_faces_actual_travel_and_stays_out_of_obstacle(self):
        room = Archive()
        room.obstacles = [(300, 300, 400, 400)]
        player = Reporter((287, 350))
        player.update(.05, 1, 1, room)
        self.assertEqual(player.direction, "up")
        self.assertEqual(player.x, 287)
        self.assertFalse(room.blocks(player.x, player.y))

    def test_diagonal_vision_uses_a_unit_vector(self):
        game = Game()
        guard = game.guard
        guard.x, guard.y, guard.direction = 700, 670, "up-right"
        self.assertTrue(guard.can_see(SimpleNamespace(x=780, y=750, hidden=False), game.room))
        self.assertFalse(guard.can_see(SimpleNamespace(x=795, y=670, hidden=False), game.room))

    def test_quiet_walk_reduces_speed_and_hearing_range(self):
        gallery = Gallery(Game())
        player = gallery.reporter
        guard = gallery.hearing_guard
        player.x, player.y = 1070, 330
        guard.x, guard.y = 1190, 330
        gallery.guard.active = False
        player.quiet = True
        gallery.update(.05, 1, 0)
        self.assertAlmostEqual(player.x - 1070, player.SPEED * player.QUIET_SPEED * .05)
        self.assertEqual(guard.state, "patrol")
        player.quiet = False
        gallery.update(.05, 1, 0)
        self.assertEqual(guard.state, "search")
