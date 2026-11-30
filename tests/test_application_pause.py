from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from menu import Application


class ApplicationPauseTests(unittest.TestCase):
    def setUp(self):
        images = patch("pico2d.load_image")
        images.start().return_value.configure_mock(w=345, h=144)
        self.addCleanup(images.stop)
        fonts = patch("pico2d.load_font")
        fonts.start()
        self.addCleanup(fonts.stop)
        self.app = Application(SimpleNamespace(brightness=1))
        self.assertEqual(self.app.choices()[0][1], "게임 시작")
        self.key(p.SDLK_RETURN)

    def key(self, key):
        self.assertTrue(self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=key)))

    def test_escape_freezes_play_and_leaves_open_document_in_place(self):
        game = self.app.game
        game.read("기록", "열어 둔 문서")
        before = (game.run_stats.elapsed, game.guard.delay, game.reporter.x, game.reporter.y)
        self.key(p.SDLK_ESCAPE)
        self.assertEqual(self.app.screen, "pause")
        self.app.update(2, 1, 1)
        self.assertEqual((game.run_stats.elapsed, game.guard.delay, game.reporter.x, game.reporter.y), before)
        self.key(p.SDLK_ESCAPE)
        self.assertEqual(self.app.screen, "play")
        self.assertIsNotNone(game.reading)
        self.key(p.SDLK_q)
        self.assertIsNone(game.reading)
        self.app.update(.05, 0, 0)
        self.assertGreater(game.run_stats.elapsed, before[0])

    def test_title_discards_run_and_restart_builds_a_new_archive(self):
        old = self.app.game
        old.flashlight_on = True
        old.rehearsal = True
        old.record("test", "이전 판", ("남겨 둔 기록",))
        self.key(p.SDLK_ESCAPE)
        self.app.selected = 3
        self.key(p.SDLK_RETURN)
        self.assertEqual(self.app.choices()[0][1], "다시 하기")
        self.assertIsNone(self.app.game)
        self.key(p.SDLK_RETURN)
        self.assertIsNot(self.app.game, old)
        self.assertEqual(self.app.game.room.name, "서고")
        self.assertFalse(self.app.game.rehearsal)
        self.assertFalse(self.app.game.flashlight_on)
        self.assertNotIn("test", self.app.game.journal.entries)

    def test_title_patrol_and_start_share_the_scene_without_delaying_controls(self):
        self.app.reset_to_title()
        guard = self.app.title_guard
        start = (guard.x, guard.y)
        for _ in range(400):
            self.app.update(.05, 0, 0)
        self.assertNotEqual((guard.x, guard.y), start)
        self.assertEqual(guard.y, self.app.backdrop.patrol[0][1])
        self.key(p.SDLK_RETURN)
        game = self.app.game
        self.assertIs(game.room, self.app.backdrop)
        self.assertIs(game.guard, guard)
        self.assertEqual((game.reporter.x, game.reporter.y), (self.app.title_reporter.x, self.app.title_reporter.y))
        self.app.update(.05, 0, 1)
        self.assertGreater(game.reporter.y, self.app.title_reporter.y)
        self.assertIsNotNone(self.app.title_transition)
        for _ in range(20):
            self.app.update(.05, 0, 0)
        self.assertIsNone(self.app.title_transition)

    def test_capture_scene_can_be_paused_and_resumed(self):
        self.app.game.fail("발각")
        self.app.update(.02, 0, 0)
        self.assertEqual(self.app.screen, "capture")
        scene = self.app.capture
        self.key(p.SDLK_ESCAPE)
        self.assertEqual(self.app.screen, "pause")
        self.app.update(3, 0, 0)
        self.assertEqual(scene.time, 0)
        self.key(p.SDLK_RETURN)
        self.assertEqual(self.app.screen, "capture")
        self.key(p.SDLK_SPACE)
        self.assertEqual(self.app.screen, "game_over")

    def test_failure_menu_clicks_retry_and_title_on_both_sides(self):
        for position, button_index in ((1200, 0), (200, 1)):
            game = self.app.game
            game.reporter.x = position
            game.fail("경비에게 발각됐다")
            self.app.update(.02, 0, 0)
            self.key(p.SDLK_SPACE)
            self.assertEqual(self.app.screen, "game_over")
            x, y, width, height = self.app.buttons()[button_index]
            self.assertEqual(x < 640, position > 640)
            self.app.handle_event(SimpleNamespace(type=p.SDL_MOUSEBUTTONDOWN, button=p.SDL_BUTTON_LEFT,
                                                  x=x + width // 2, y=719 - y - height // 2))
            if button_index == 0:
                self.assertEqual(self.app.screen, "play")
                self.assertIs(self.app.game, game)
                self.assertFalse(game.caught)
            else:
                self.assertEqual(self.app.screen, "title")
                self.assertIsNone(self.app.game)
