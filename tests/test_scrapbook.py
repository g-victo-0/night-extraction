from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from ending_scene import EndingScene
from game import Game, RunStats
from gallery import Gallery
from menu import Application
from newspaper import KINDS, edition
from photo import Photo
from restoration import Restoration
from scrapbook import Scrapbook, export_page


class ScrapbookTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "scrapbook.json"

    def test_pages_are_kept_per_ending_and_survive_a_restart(self):
        book = Scrapbook(self.path)
        stats = RunStats(elapsed=125.7, retries=1)
        self.assertTrue(book.record(edition({"vault"}, 0, 1, 0), stats, 1))
        self.assertFalse(book.record(edition({"vault", "ledger"}, 3, 0, 0), RunStats(), 2))
        self.assertTrue(book.record(edition(set(), 0, 0, 0), stats, 0))
        again = Scrapbook(self.path)
        self.assertEqual(len(again), 2)
        half = again.pages["half"]
        self.assertEqual(half["count"], 2)
        self.assertEqual(half["evidence"], 2)
        self.assertTrue(half["verified"])
        self.assertEqual(again.pages["brief"]["elapsed"], 125)

    def test_pages_keep_their_photo_and_front_page_files(self):
        book = Scrapbook(self.path)
        book.record(edition({"vault"}, 0, 1, 0), RunStats(), 1, "run/photo-01.png", "run/front-page.png")
        self.assertEqual(Scrapbook(self.path).files(), ["run/photo-01.png", "run/front-page.png"])

    def test_export_copies_the_front_page_into_pictures(self):
        page = Path(self.path.parent) / "front-page.png"
        page.write_bytes(b"png")
        pictures = Path(self.path.parent) / "Pictures"
        with patch("scrapbook.pictures_folder", return_value=pictures):
            saved = export_page(str(page))
            self.assertIsNone(export_page(None))
            self.assertIsNone(export_page(str(pictures / "missing.png")))
        self.assertEqual(saved.parent, pictures)
        self.assertTrue(saved.name.startswith("새벽일보_"))
        self.assertEqual(saved.read_bytes(), b"png")

    def test_damaged_file_starts_an_empty_scrapbook(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(len(Scrapbook(self.path)), 0)
        self.path.write_text('{"unknown": {}, "scoop": "x"}', encoding="utf-8")
        self.assertEqual(len(Scrapbook(self.path)), 0)


class ScrapbookMenuTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.app = Application(SimpleNamespace(brightness=1))

    def test_title_opens_the_scrapbook_and_esc_returns(self):
        actions = [action for action, _ in self.app.title_choices()]
        self.assertEqual(actions, ["new_game", "scrapbook", "controls", "settings", "exit"])
        self.assertEqual(len(self.app.buttons()), len(self.app.choices()))
        self.app.selected = 1
        self.app.activate()
        self.assertEqual(self.app.screen, "scrapbook")
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_ESCAPE))
        self.assertEqual((self.app.screen, self.app.selected), ("title", 1))

    def test_reaching_the_ending_adds_the_edition_once(self):
        gallery = self.app.game = Gallery(Restoration(Game()))
        gallery.album.add(Photo("서고", "복원한 송금 전표", "transfer"))
        gallery.album.add(Photo("기밀문서고", "열린 금고 속 기밀문서", "vault"))
        self.app.show("play")
        gallery.next_room = "ending"
        gallery.stage_complete = True
        self.app.update(0, 0, 0)
        self.app.update(0, 0, 0)
        self.assertEqual(list(self.app.scrapbook.pages), ["core"])
        self.assertEqual(self.app.scrapbook.pages["core"]["count"], 1)
        self.assertIn("새 신문", gallery.scrapbook_result)
        self.assertIn(f"1/{len(KINDS)}", self.app.title_choices()[1][1])

    def test_skipping_or_saving_the_ending_without_a_renderer_does_not_crash(self):
        gallery = self.app.game = Gallery(Restoration(Game()))
        self.app.show("play")
        gate = gallery.targets["escape-door"]
        gallery.complete("ending")
        gallery.ending_scene = EndingScene(gallery, gate)
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_s))
        self.assertIn("저장하지 못했다", gallery.export_message)
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_SPACE))
        self.assertIsNone(gallery.ending_scene)
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_s))
        self.assertEqual(self.app.screen, "play")


if __name__ == "__main__":
    unittest.main()
