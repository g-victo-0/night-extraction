import math
import unittest
from unittest.mock import patch

import pico2d

from game import Game
from ledger_case import SOURCE_NAMES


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
        self.assertEqual(self.game.reading_kind, "uv-note")
        self.game.handle_key(pico2d.SDLK_r)
        self.assertTrue(self.game.progress.uv_clue_read)
        self.assertIn("uv-clue", self.game.journal.entries)
        self.close()
        self.game.handle_key(pico2d.SDLK_j)
        self.assertTrue(self.game.journal_open)
        self.game.handle_key(pico2d.SDLK_j)
        self.interact(835, 409)
        self.assertEqual(self.game.reading_kind, "uv-revealed")

    def test_books_are_readable_before_hint_and_claim_needs_real_evidence(self):
        self.interact(1240, 254)
        self.assertTrue(self.game.puzzle_open)
        for index in range(4):
            self.game.handle_key(pico2d.SDLK_1 + index)
            self.game.handle_key(pico2d.SDLK_e)
            self.assertEqual(self.game.book_view, "document")
            self.assertIn(index, self.game.sources_seen)
            self.assertIn(f"source-{index}", self.game.journal.entries)
        self.game.selected_transfer = self.game.case.anomalies()[0]
        self.game.selected_reason = next(i for i, r in enumerate(self.game.case.reasons) if r[0] == "approval")
        self.game.handle_key(pico2d.SDLK_SPACE)
        self.game.handle_key(pico2d.SDLK_e)
        self.assertFalse(self.game.progress.north_code_found)
        self.game.progress.uv_owned = True
        self.game.handle_key(pico2d.SDLK_SPACE)
        self.game.handle_key(pico2d.SDLK_4)
        self.game.handle_key(pico2d.SDLK_r)
        self.assertTrue(self.game.bank_uv_recorded)
        self.game.handle_key(pico2d.SDLK_SPACE)
        self.game.handle_key(pico2d.SDLK_e)
        self.assertTrue(self.game.progress.north_code_found)
        self.assertFalse(self.game.puzzle_open)
        self.assertIn("deduction", self.game.journal.entries)
        self.assertIn("north-pass", self.game.journal.entries)

    def test_correct_transaction_with_wrong_explanation_is_not_accepted(self):
        self.game.sources_seen = {0, 1, 2, 3}
        self.game.bank_uv_recorded = True
        self.game.selected_transfer = self.game.case.anomalies()[0]
        self.game.selected_reason = next(i for i, r in enumerate(self.game.case.reasons) if r[0] != "approval")
        self.game.submit_deduction()
        self.assertFalse(self.game.progress.north_code_found)
        self.assertNotIn("deduction", self.game.journal.entries)

    def test_uv_noise_changes_guard_goal_without_teleporting_him(self):
        guard = self.game.guard
        self.assertTrue(guard.active)
        before = guard.x, guard.y
        self.interact(1240, 569)
        self.assertEqual((guard.x, guard.y), before)
        self.assertEqual(guard.state, "search")
        self.assertEqual(guard.last_seen, (1240, 569))

    def test_intro_patrol_leaves_time_to_read_first_note(self):
        self.interact(835, 409)
        for _ in range(1200):
            self.game.update(0.05, 0, 0)
        self.assertFalse(self.game.caught)
        self.assertIsNotNone(self.game.reading)
        self.assertFalse(self.game.guard.full_duty)
        self.assertGreater(self.game.guard.y, 650)

    def test_retry_keeps_case_and_selected_paper_trail(self):
        seed = self.game.case.seed
        self.game.progress.uv_owned = True
        self.game.puzzle_open = True
        self.game.selected_book = 3
        self.game.open_book()
        self.game.observe_bank()
        self.game.retry()
        self.assertEqual(self.game.case.seed, seed)
        self.assertEqual(self.game.selected_book, 3)
        self.assertTrue(self.game.bank_uv_recorded)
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

    def test_guard_leaves_checked_locker_in_rehearsal(self):
        game = self.game
        game.rehearsal = True
        guard = game.guard
        guard.activate()
        guard.delay = 0
        guard.x, guard.y, guard.direction = 170, 680, "up"
        self.interact(170, 726)
        self.assertTrue(guard.known_locker)
        self.assertTrue(game.reporter.hidden)
        for _ in range(60):
            game.update(0.05, 0, 0)
        self.assertFalse(game.caught)
        self.assertFalse(guard.known_locker)
        self.assertIn(guard.state, ("return", "patrol"))
        self.assertGreater(math.dist((guard.x, guard.y), (170, 726)), 35)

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
