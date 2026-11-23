from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from game import Game
from game_feedback import Feedback
from gallery import Gallery
from menu import Application
from restoration import Restoration
from vault import Vault


class MainGameFeedbackTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)

    def test_original_escape_ends_without_starting_another_game(self):
        app = Application(SimpleNamespace(brightness=1))
        app.activate()
        gallery = app.game = Gallery(app.game)
        gallery.campaign.documents = gallery.campaign.key = True
        gate = gallery.targets["escape-door"]
        gallery.reporter.x, gallery.reporter.y = gate.x - 38, gate.y
        gallery.reporter.direction = "right"
        gallery.investigate()
        self.assertIsNotNone(gallery.ending_scene)
        gallery.finish_ending()
        app.update(.05, 0, 0)
        self.assertIs(app.game, gallery)
        self.assertTrue(gallery.stage_complete)
        self.assertEqual(gallery.next_room, "ending")

    def test_new_records_queue_once_and_wait_until_reading_closes(self):
        game = Game()
        game.record("test", "취재 기록", ("기록 내용",))
        game.record("test", "취재 기록", ("다시 읽기",))
        self.assertEqual(len(game.feedback.pending), 1)
        game.read("문서", "내용")
        game.feedback.update(5, game)
        self.assertIsNone(game.feedback.notice)
        game.close_panels()
        game.feedback.update(.1, game)
        self.assertEqual(game.feedback.notice.title, "취재 기록")
        game.feedback.update(3.2, game)
        self.assertIsNone(game.feedback.notice)

    def test_objective_update_tracks_real_puzzle_progress(self):
        game = Game()
        game.feedback.update(.1, game)
        game.progress.north_code_found = True
        game.feedback.update(.1, game)
        self.assertGreater(game.feedback.objective_time, 0)
        game.feedback.update(3, game)
        self.assertEqual(game.feedback.objective_time, 0)

    def test_progress_is_tied_to_each_of_the_four_original_rooms(self):
        archive = Game()
        archive.archive_paper.found.update((0, 1))
        self.assertEqual(Feedback.progress(archive)[1:], (2, 4))
        workshop = Restoration(archive)
        workshop.room.power = False
        workshop.fragments.update((0, 1))
        self.assertEqual(Feedback.progress(workshop)[1:], (2, 3))
        workshop.assembly_open = True
        workshop.fit_piece(0)
        workshop.fit_piece(1)
        self.assertEqual(Feedback.progress(workshop)[1:], (3, 3))
        gallery = Gallery(workshop)
        gallery.dial.found.update((0, 1))
        self.assertEqual(Feedback.progress(gallery)[1:], (1, 3))
        vault = Vault(gallery)
        vault.known = vault.safe_open = vault.campaign.documents = True
        self.assertEqual(Feedback.progress(vault)[1:], (3, 3))
        gallery.returning = True
        gallery.campaign.key = True
        self.assertEqual(Feedback.progress(gallery)[1:], (2, 3))

    def test_quiet_steps_reduce_visual_pulse_and_do_not_play_normal_step_sound(self):
        feedback = Feedback()
        player = SimpleNamespace(quiet=True)
        with patch.object(feedback, "sound") as sound:
            feedback.movement(60, player)
            sound.assert_not_called()
            self.assertGreater(feedback.step_pulse, 0)
            player.quiet = False
            feedback.movement(60, player)
            sound.assert_called_once_with("footstep")

    def test_pausing_does_not_consume_feedback_or_entry_animations(self):
        app = Application(SimpleNamespace(brightness=1))
        app.activate()
        app.game.record("test", "기록", ("내용",))
        app.game.feedback.update(.1, app.game)
        before = app.game.feedback.notice.time
        app.pause()
        app.update(3, 1, 0)
        self.assertEqual(app.game.feedback.notice.time, before)
