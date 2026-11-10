import math
import unittest
from unittest.mock import patch

import pico2d

from game import Game


class FirstRoomTests(unittest.TestCase):
    def setUp(self):
        image = patch("pico2d.load_image")
        font = patch("pico2d.load_font")
        self.addCleanup(image.stop)
        self.addCleanup(font.stop)
        image.start()
        font.start()
        self.game = Game()

    def test_map_requires_close_range_and_is_collected_once(self):
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.room.map_collected)
        self.game.reporter.x, self.game.reporter.y = 600, 251
        self.assertTrue(self.game.room.can_take_map(self.game.reporter))
        self.game.handle_key(pico2d.SDLK_e)
        self.assertTrue(self.game.room.map_collected)
        self.assertFalse(self.game.room.can_take_map(self.game.reporter))
        self.assertFalse(self.game.room.take_map(self.game.reporter))

    def test_map_cannot_be_taken_through_furniture(self):
        self.game.room.map_position = (700, 300)
        self.game.reporter.x, self.game.reporter.y = 640, 300
        self.assertFalse(self.game.room.take_map(self.game.reporter))

    def test_map_key_requires_pickup_and_escape_closes_it(self):
        self.game.handle_key(pico2d.SDLK_CAPSLOCK)
        self.assertFalse(self.game.map_open)
        self.game.reporter.x, self.game.reporter.y = 600, 251
        self.game.handle_key(pico2d.SDLK_e)
        self.game.handle_key(pico2d.SDLK_CAPSLOCK)
        self.assertTrue(self.game.map_open)
        position = self.game.reporter.x, self.game.reporter.y
        self.game.update(1, 1, 0)
        self.assertEqual(position, (self.game.reporter.x, self.game.reporter.y))
        self.assertTrue(self.game.handle_key(pico2d.SDLK_ESCAPE))
        self.assertFalse(self.game.map_open)
        self.assertFalse(self.game.handle_key(pico2d.SDLK_ESCAPE))

    def test_diagonal_and_straight_movement_have_equal_speed(self):
        player = self.game.reporter
        start = player.x, player.y
        player.update(0.1, 1, 0, self.game.room)
        straight = math.dist(start, (player.x, player.y))
        player.x, player.y = start
        player.update(0.1, 1, 1, self.game.room)
        self.assertAlmostEqual(straight, math.dist(start, (player.x, player.y)))

    def test_walking_cycles_all_four_frames_and_returns_to_idle(self):
        player = self.game.reporter
        player.x, player.y = 600, 450
        frames = set()
        for _ in range(20):
            player.update(0.025, 0, 1, self.game.room)
            frames.add(player.frame)
        self.assertEqual(frames, {0, 1, 2, 3})
        player.update(0.1, 0, 0, self.game.room)
        self.assertFalse(player.moving)
        self.assertEqual(player.frame, 0)

    def test_long_frame_does_not_cross_a_bookcase(self):
        player = self.game.reporter
        player.update(2, 0, 1, self.game.room)
        self.assertLessEqual(player.y, 267)
        self.assertFalse(self.game.room.blocks(player.x, player.y))


if __name__ == "__main__":
    unittest.main()
