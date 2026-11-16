import math
from collections import deque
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
        image.start().return_value.configure_mock(w=345, h=144)
        font.start()
        self.game = Game()

    def read_desk_note(self):
        self.game.reporter.x, self.game.reporter.y = 835, 409
        self.game.handle_key(pico2d.SDLK_e)
        if not self.game.flashlight_on:
            self.game.handle_key(pico2d.SDLK_r)
        self.assertTrue(self.game.room.map_clue_found)
        self.assertIsNotNone(self.game.reading)
        self.game.handle_key(pico2d.SDLK_ESCAPE)

    def find_map(self):
        self.read_desk_note()
        self.game.reporter.x, self.game.reporter.y = 430, 254
        self.game.handle_key(pico2d.SDLK_e)
        self.game.handle_key(pico2d.SDLK_ESCAPE)

    def test_map_requires_note_and_correct_shelf_and_is_collected_once(self):
        player = self.game.reporter
        player.x, player.y = 430, 254
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.room.map_collected)
        self.assertFalse(self.game.room.can_take_map(player))
        self.game.handle_key(pico2d.SDLK_ESCAPE)
        self.read_desk_note()
        player.x, player.y = 1240, 254
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.room.map_collected)
        self.game.handle_key(pico2d.SDLK_ESCAPE)
        player.x, player.y = 430, 254
        self.assertTrue(self.game.room.can_take_map(player))
        self.game.handle_key(pico2d.SDLK_e)
        self.assertTrue(self.game.room.map_collected)
        self.assertFalse(self.game.room.take_map(player))

    def test_interaction_requires_reachable_front_edge(self):
        player = self.game.reporter
        for x, y in [(835, 241), (835, 515), (620, 409), (835, 450)]:
            player.x, player.y = x, y
            self.assertIsNone(self.game.room.interaction(player))
            self.assertFalse(self.game.room.read_note(player))
        self.assertFalse(self.game.room.map_clue_found)
        player.x, player.y = 835, 409
        self.assertEqual(self.game.room.interaction(player).name, "reading-table")
        self.assertTrue(self.game.room.read_note(player))
        player.x, player.y = 430, 350
        self.assertFalse(self.game.room.take_map(player))
        player.x, player.y = 430, 200
        self.assertFalse(self.game.room.take_map(player))

    def test_looking_away_hides_interaction_and_prevents_investigation(self):
        player = self.game.reporter
        for position in [(835, 409), (430, 254)]:
            player.x, player.y = position
            for direction in ["left", "right", "down"]:
                player.direction = direction
                self.assertIsNone(self.game.room.interaction(player))
                self.game.handle_key(pico2d.SDLK_e)
                self.assertIsNone(self.game.reading)
            # A small step toward the object turns the actor without crossing it.
            self.game.update(0.01, 0, 1)
            self.assertIsNotNone(self.game.room.interaction(player))
            self.game.handle_key(pico2d.SDLK_e)
            self.assertIsNotNone(self.game.reading)
            self.game.handle_key(pico2d.SDLK_ESCAPE)

    def test_reading_blocks_movement_and_map_and_escape_closes_first(self):
        player = self.game.reporter
        player.x, player.y = 835, 409
        self.game.handle_key(pico2d.SDLK_e)
        position = player.x, player.y
        self.game.update(1, 1, 0)
        self.assertEqual(position, (player.x, player.y))
        self.game.handle_key(pico2d.SDLK_CAPSLOCK)
        self.assertFalse(self.game.map_open)
        self.assertIsNotNone(self.game.reading)
        self.assertTrue(self.game.handle_key(pico2d.SDLK_ESCAPE))
        self.assertIsNone(self.game.reading)
        self.game.handle_key(pico2d.SDLK_e)
        self.assertIsNotNone(self.game.reading)
        self.game.handle_key(pico2d.SDLK_e)
        self.assertIsNone(self.game.reading)

    def test_map_key_requires_pickup_and_escape_closes_it(self):
        self.game.handle_key(pico2d.SDLK_CAPSLOCK)
        self.assertFalse(self.game.map_open)
        self.find_map()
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
        table = next(item for item in self.game.room.furniture if item.name == "reading-table")
        player.update(2, 0, 1, self.game.room)
        self.assertLessEqual(player.y, table.bounds[1] - 9)
        self.assertFalse(self.game.room.blocks(player.x, player.y))

    def test_aisles_connect_pickup_shelves_and_north_door(self):
        room = self.game.room
        start = tuple(room.spawn)
        visited = {start}
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            for dx, dy in [(20, 0), (-20, 0), (0, 20), (0, -20)]:
                point = x + dx, y + dy
                if point not in visited and not room.blocks(*point):
                    visited.add(point)
                    queue.append(point)
        targets = [(835, 770)]
        targets.extend((item.x, item.y - 22) for item in room.furniture)
        for target in targets:
            self.assertTrue(any(math.dist(target, point) < 22 for point in visited), target)

    def test_actor_is_covered_behind_a_shelf_and_visible_in_front(self):
        room = self.game.room
        player = self.game.reporter
        order = []
        shelf = room.furniture[0]
        with (patch.object(room, "draw_background"), patch("pico2d.SDL_SetTextureColorMod"),
              patch.object(player, "draw", side_effect=lambda: order.append("player"))):
            patches = [
                patch.object(item, "draw", side_effect=lambda name=item.name: order.append(name))
                for item in room.furniture
            ]
            for replacement in patches:
                replacement.start()
                self.addCleanup(replacement.stop)
            player.y = shelf.bounds[3] + 20
            room.draw(player)
            self.assertLess(order.index("player"), order.index(shelf.name))
            order.clear()
            player.y = shelf.y - 20
            room.draw(player)
            self.assertGreater(order.index("player"), order.index(shelf.name))


if __name__ == "__main__":
    unittest.main()
