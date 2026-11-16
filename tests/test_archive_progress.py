import math
import unittest
from unittest.mock import patch

import pico2d

from game import Game


class ArchiveProgressTests(unittest.TestCase):
    def setUp(self):
        image = patch("pico2d.load_image")
        font = patch("pico2d.load_font")
        self.addCleanup(image.stop)
        self.addCleanup(font.stop)
        image.start().return_value.configure_mock(w=345, h=144)
        font.start()
        self.game = Game(seed=7)

    def interact(self, x, y):
        self.game.reporter.x, self.game.reporter.y = x, y
        self.game.reporter.direction = "up"
        self.game.handle_key(pico2d.SDLK_e)

    def close(self):
        self.game.handle_key(pico2d.SDLK_ESCAPE)

    def test_dark_documents_require_the_flashlight_and_remain_in_notebook(self):
        self.interact(835, 409)
        self.assertEqual(self.game.reading_kind, "dark-document")
        self.assertFalse(self.game.room.map_clue_found)
        self.game.handle_key(pico2d.SDLK_2)
        self.game.handle_key(pico2d.SDLK_r)
        self.assertFalse(self.game.room.map_clue_found)
        self.game.handle_key(pico2d.SDLK_1)
        self.game.handle_key(pico2d.SDLK_r)
        self.assertTrue(self.game.room.map_clue_found)
        self.assertIn("map-note", self.game.journal.entries)
        self.close()
        self.interact(430, 254)
        self.close()
        self.game.handle_key(pico2d.SDLK_r)
        self.interact(835, 409)
        self.assertEqual(self.game.reading_kind, "dark-document")
        self.game.handle_key(pico2d.SDLK_r)
        self.assertTrue(self.game.progress.informer_read)
        self.assertIn("informer-note", self.game.journal.entries)
        self.close()
        self.game.handle_key(pico2d.SDLK_j)
        self.assertTrue(self.game.journal_open)
        self.game.handle_key(pico2d.SDLK_j)
        self.interact(835, 409)
        self.assertEqual(self.game.reading[0], "제보자의 후속 메모")

    def test_archive_pieces_require_investigation_and_light(self):
        self.interact(1240, 254)
        paper = self.game.archive_paper
        self.assertEqual(paper.found, {0})
        self.game.handle_key(pico2d.SDLK_r)
        self.assertEqual(paper.found, {0, 2})
        self.close()
        self.interact(430, 569)
        self.close()
        self.game.read_informer_note()
        self.close()
        self.interact(1240, 254)
        self.game.handle_key(pico2d.SDLK_r)
        self.assertEqual(paper.found, {0, 1, 2, 3})
        for index in range(4):
            piece_button = pico2d.SDLK_1 + paper.tray_order.index(index)
            self.game.handle_key(piece_button)
            self.game.handle_key(pico2d.SDLK_RIGHT if index % 2 else pico2d.SDLK_LEFT)
            self.game.handle_key(pico2d.SDLK_DOWN if index // 2 else pico2d.SDLK_UP)
            self.game.handle_key(pico2d.SDLK_SPACE)
        self.assertTrue(self.game.progress.north_code_found)
        self.assertFalse(self.game.puzzle_open)
        self.assertIn("deduction", self.game.journal.entries)
        self.assertIn("north-pass", self.game.journal.entries)

    def test_swapped_fragments_do_not_open_the_north_gate(self):
        self.interact(1240, 254)
        paper = self.game.archive_paper
        paper.found.update(range(4))
        for slot, piece in enumerate((1, 0, 2, 3)):
            paper.held = piece
            paper.place(slot)
        self.game.finish_archive_paper()
        self.assertFalse(self.game.progress.north_code_found)
        self.assertNotIn("deduction", self.game.journal.entries)

    def test_drawer_noise_changes_guard_goal_without_teleporting_him(self):
        guard = self.game.guard
        self.assertTrue(guard.active)
        before = guard.x, guard.y
        route = guard.route
        next_waypoint = guard.route_index
        self.interact(1240, 569)
        self.assertEqual((guard.x, guard.y), before)
        self.assertEqual(guard.route, route)
        self.assertEqual(guard.route_index, next_waypoint)
        self.assertEqual(guard.state, "search")
        self.assertEqual(guard.last_seen, (1240, 569))

    def test_intro_patrol_leaves_time_to_read_first_note(self):
        self.interact(835, 409)
        guard = self.game.guard
        positions = []
        for _ in range(1200):
            self.game.update(0.05, 0, 0)
            positions.append((guard.x, guard.y))
        self.assertFalse(self.game.caught)
        self.assertIsNotNone(self.game.reading)
        xs, ys = zip(*positions)
        self.assertLess(min(xs), 180)
        self.assertGreater(max(xs), 1450)
        self.assertLess(min(ys), 220)
        self.assertGreater(max(ys), 725)
        self.assertTrue(all(not self.game.room.blocks(x, y) for x, y in positions))

    def test_retry_keeps_found_and_placed_fragments(self):
        paper = self.game.archive_paper
        self.interact(1240, 254)
        self.game.handle_key(pico2d.SDLK_r)
        paper.held = 0
        paper.place(0)
        paper.held = 2
        self.game.retry()
        self.assertEqual(paper.found, {0, 2})
        self.assertEqual(paper.slots[0], 0)
        self.assertIsNone(paper.held)
        self.assertIn("source-3", self.game.journal.entries)

    def test_door_needs_pass_and_bonus_is_optional(self):
        self.interact(835, 770)
        self.assertFalse(self.game.stage_complete)
        self.close()
        self.game.progress.north_code_found = True
        self.interact(835, 770)
        self.assertTrue(self.game.stage_complete)
        self.assertFalse(self.game.progress.bonus_record)
        self.game.update(1, 0, 0)
        self.assertEqual(self.game.room.north_door.open_amount, 1)

    def test_bonus_and_notebook_are_not_duplicated_by_repeated_searches(self):
        self.interact(430, 569)
        self.assertTrue(self.game.progress.catalogue_read)
        self.assertFalse(self.game.progress.bonus_record)
        self.close()
        self.interact(430, 569)
        self.assertTrue(self.game.progress.bonus_record)
        self.close()
        count = len(self.game.journal)
        self.interact(430, 569)
        self.assertEqual(len(self.game.journal), count)

    def test_reading_and_puzzles_stop_player_but_guard_keeps_patrolling(self):
        self.game.guard.activate()
        self.game.guard.delay = 0
        self.game.puzzle_open = True
        player_start = self.game.reporter.x, self.game.reporter.y
        guard_start = self.game.guard.x, self.game.guard.y
        self.game.update(0.1, 1, 0)
        self.assertEqual(player_start, (self.game.reporter.x, self.game.reporter.y))
        self.assertNotEqual(guard_start, (self.game.guard.x, self.game.guard.y))

    def test_bookcases_occlude_vision_and_hidden_player_is_not_visible(self):
        guard, player, room = self.game.guard, self.game.reporter, self.game.room
        guard.x, guard.y, guard.direction = 430, 700, "down"
        player.x, player.y = 430, 550
        self.assertFalse(guard.can_see(player, room))
        guard.x, guard.y = 700, 700
        player.x, player.y = 700, 620
        self.assertTrue(guard.can_see(player, room))
        guard.direction = "up"
        self.assertFalse(guard.can_see(player, room))
        guard.direction = "down"
        player.hidden = True
        self.assertFalse(guard.can_see(player, room))

    def test_touching_guard_is_detected_even_when_he_is_looking_away(self):
        guard = self.game.guard
        guard.activate()
        guard.delay = 0
        guard.x, guard.y, guard.direction = 835, 390, "left"
        self.game.reporter.x, self.game.reporter.y = 850, 390
        self.assertFalse(guard.can_see(self.game.reporter, self.game.room))
        self.assertTrue(guard.update(0.02, self.game.reporter, self.game.room))

    def test_guard_navigates_around_bookcase_without_entering_it(self):
        guard, room = self.game.guard, self.game.room
        guard.activate()
        guard.delay = 0
        guard.x, guard.y = 430, 700
        guard.state, guard.last_seen = "chase", (430, 500)
        self.game.reporter.hidden = True
        nearest = float("inf")
        for _ in range(200):
            guard.update(0.05, self.game.reporter, room)
            self.assertFalse(room.blocks(guard.x, guard.y))
            nearest = min(nearest, math.dist((guard.x, guard.y), (430, 500)))
        self.assertLess(nearest, 15)

    def test_unseen_locker_hides_player_and_can_be_exited(self):
        self.game.guard.activate()
        self.game.guard.delay = 0
        self.game.guard.x, self.game.guard.y = 1480, 700
        self.interact(170, 726)
        self.assertTrue(self.game.reporter.hidden)
        for _ in range(80):
            self.game.update(0.05, 1, 0)
        self.assertFalse(self.game.caught)
        self.assertEqual((self.game.reporter.x, self.game.reporter.y), (170, 726))
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.reporter.hidden)
        self.assertFalse(self.game.room.blocks(self.game.reporter.x, self.game.reporter.y))

    def test_watched_locker_is_safe_while_guard_checks_and_leaves(self):
        game = self.game
        guard = game.guard
        guard.delay = 0
        guard.x, guard.y, guard.direction = 170, 680, "up"
        guard.state = "chase"
        self.interact(170, 726)
        self.assertTrue(guard.known_locker)
        self.assertEqual(guard.state, "search")
        self.assertTrue(game.reporter.hidden)
        for _ in range(80):
            game.update(0.05, 0, 0)
            self.assertFalse(game.caught)
        self.assertFalse(guard.known_locker)
        self.assertIn(guard.state, ("return", "patrol"))
        self.assertGreater(math.dist((guard.x, guard.y), (170, 726)), 35)

    def test_leaving_the_locker_while_a_guard_is_at_the_door_can_trigger_capture(self):
        game = self.game
        guard = game.guard
        guard.delay = 0
        guard.x, guard.y, guard.direction = 170, 680, "up"
        self.interact(170, 726)
        for _ in range(10):
            game.update(0.05, 0, 0)
        self.assertTrue(guard.known_locker)
        self.assertFalse(game.caught)
        game.handle_key(pico2d.SDLK_e)
        self.assertFalse(game.reporter.hidden)
        game.update(0.05, 0, 0)
        self.assertTrue(game.caught)

    def test_capture_closes_reading_and_retry_preserves_evidence(self):
        self.game.flashlight_on = True
        self.game.progress.catalogue_read = True
        self.game.record("test", "보관된 기록", ("기록 유지",))
        self.game.guard.activate()
        self.game.guard.delay = 0
        self.game.guard.x, self.game.guard.y, self.game.guard.direction = 700, 409, "right"
        self.interact(835, 409)
        for _ in range(100):
            self.game.update(0.05, 0, 0)
            if self.game.caught:
                break
        self.assertTrue(self.game.caught)
        self.assertIsNone(self.game.reading)
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.caught)
        self.assertFalse(self.game.flashlight_on)
        self.assertTrue(self.game.progress.catalogue_read)
        self.assertIn("test", self.game.journal.entries)
        self.assertEqual((self.game.reporter.x, self.game.reporter.y), tuple(self.game.room.spawn))


if __name__ == "__main__":
    unittest.main()
