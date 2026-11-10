import math
import unittest
from unittest.mock import patch

import pico2d

from game import Game
from archive_story import CORRECT_BOOK


class ArchiveProgressTests(unittest.TestCase):
    def setUp(self):
        image = patch("pico2d.load_image")
        font = patch("pico2d.load_font")
        self.addCleanup(image.stop)
        self.addCleanup(font.stop)
        image.start().return_value.configure_mock(w=345, h=144)
        font.start()
        self.game = Game()

    def interact(self, x, y):
        self.game.reporter.x, self.game.reporter.y = x, y
        self.game.reporter.direction = "up"
        self.game.handle_key(pico2d.SDLK_e)

    def close(self):
        self.game.handle_key(pico2d.SDLK_ESCAPE)

    def test_uv_requires_tool_and_reveals_a_reopenable_record(self):
        self.game.handle_key(pico2d.SDLK_r)
        self.assertFalse(self.game.progress.uv_clue_read)
        self.interact(1240, 569)
        self.assertTrue(self.game.progress.uv_owned)
        self.assertTrue(self.game.guard.active)
        self.close()
        self.interact(835, 409)
        self.assertIn("map-note", self.game.journal.entries)
        self.close()
        self.interact(835, 409)
        self.assertEqual(self.game.reading_kind, "censored")
        self.game.handle_key(pico2d.SDLK_r)
        self.assertTrue(self.game.progress.uv_clue_read)
        self.assertIn("uv-clue", self.game.journal.entries)
        self.close()
        self.game.handle_key(pico2d.SDLK_j)
        self.assertTrue(self.game.journal_open)
        self.game.handle_key(pico2d.SDLK_j)
        self.interact(835, 409)
        self.assertEqual(self.game.reading_kind, "uv-revealed")

    def test_books_require_both_evidence_sources_and_correct_choice(self):
        self.interact(1240, 254)
        self.assertTrue(self.game.puzzle_open)
        self.game.selected_book = CORRECT_BOOK
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.progress.north_code_found)
        self.game.progress.catalogue_read = True
        self.game.room.map_clue_found = True
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.progress.north_code_found)
        self.game.progress.uv_clue_read = True
        for wrong in range(CORRECT_BOOK):
            self.game.selected_book = wrong
            self.game.handle_key(pico2d.SDLK_e)
            self.assertFalse(self.game.progress.north_code_found)
        self.game.selected_book = CORRECT_BOOK
        self.game.handle_key(pico2d.SDLK_e)
        self.assertTrue(self.game.progress.north_code_found)
        self.assertFalse(self.game.puzzle_open)
        self.assertIn("north-pass", self.game.journal.entries)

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

    def test_guard_checks_locker_if_he_saw_player_enter_it(self):
        self.game.guard.activate()
        self.game.guard.delay = 0
        self.game.guard.x, self.game.guard.y, self.game.guard.direction = 170, 680, "up"
        self.interact(170, 726)
        self.assertTrue(self.game.guard.known_locker)
        for _ in range(100):
            self.game.update(0.05, 0, 0)
            if self.game.caught:
                break
        self.assertTrue(self.game.caught)

    def test_capture_closes_reading_and_retry_preserves_evidence(self):
        self.game.progress.uv_owned = True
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
        self.assertTrue(self.game.progress.uv_owned)
        self.assertTrue(self.game.progress.catalogue_read)
        self.assertIn("test", self.game.journal.entries)
        self.assertEqual((self.game.reporter.x, self.game.reporter.y), tuple(self.game.room.spawn))


if __name__ == "__main__":
    unittest.main()
