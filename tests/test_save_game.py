from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from gallery import Gallery
from menu import Application
from photo import Photo
from restoration import Restoration
from save_game import SaveSlot
from vault import Vault


class SaveGameTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "save.json"

    def application(self):
        return Application(SimpleNamespace(brightness=1), SaveSlot(self.path))

    @staticmethod
    def move(app, destination):
        if destination in ("restoration", "gallery", "vault"):
            app.game.room.north_door.open_amount = 1
        app.game.complete(destination)
        app.advance()

    def start(self, app):
        app.selected = 0
        app.activate()
        app.finish_title_transition()

    def test_title_offers_continue_only_after_a_room_entry(self):
        app = self.application()
        self.assertEqual(app.title_choices()[0][0], "new_game")
        self.start(app)
        self.assertFalse(self.path.exists())
        self.move(app, "restoration")
        self.assertTrue(self.path.exists())
        app.reset_to_title()
        self.assertEqual([action for action, _ in app.title_choices()][:2], ["continue", "new_game"])
        self.assertEqual(len(app.buttons()), len(app.choices()))

    def test_continue_rebuilds_progress_from_the_last_room_entrance(self):
        app = self.application()
        self.start(app)
        archive = app.game
        archive.progress.north_code_found = archive.progress.bonus_record = True
        archive.room.map_collected = True
        archive.run_stats.retries = 2
        self.move(app, "restoration")
        workshop = app.game
        workshop.fragments.update((0, 1))
        workshop.fitted.update((0, 1))
        workshop.progress.guard_badge = True
        workshop.switch_known, workshop.room.power = True, False
        workshop.room.north_door.open_amount = 1
        self.move(app, "gallery")
        gallery = app.game
        gallery.dial.found.update((0, 1))
        gallery.reveal_drawer()
        gallery.permit = gallery.supplies_taken = gallery.campaign.ampoule = True
        gallery.record("gallery-extra", "별 표식 봉투의 사본", ("사본",))
        gallery.room.north_door.open_amount = 1
        self.move(app, "vault")
        vault = app.game
        vault.seal.found.update((0, 1, 2))
        vault.known = vault.safe_open = True
        vault.campaign.documents = vault.campaign.alarm = vault.campaign.key_hint = True
        vault.album.add(Photo("기밀문서고", "열린 금고 속 기밀문서", "vault"))
        self.move(app, "gallery-return")
        code = list(vault.code)
        journal = list(app.game.journal.entries)

        loaded = self.application()
        self.assertTrue(loaded.can_continue)
        loaded.selected = 0
        loaded.activate()
        self.assertEqual(loaded.screen, "play")
        game = loaded.game
        self.assertIsInstance(game, Gallery)
        self.assertIsInstance(loaded.restoration, Restoration)
        self.assertIsInstance(loaded.vault, Vault)
        self.assertIs(game.progress, loaded.archive.progress)
        self.assertTrue(game.progress.north_code_found and game.progress.guard_badge)
        self.assertEqual(game.run_stats.retries, 2)
        self.assertEqual(list(game.journal.entries), journal)
        self.assertFalse(loaded.restoration.room.power)
        self.assertTrue(loaded.archive.room.north_gate_open and loaded.restoration.room.north_gate_open)
        self.assertTrue(game.solved and game.permit and game.targets["star-drawer"].enabled)
        self.assertTrue(game.returning and game.reserve is not None)
        self.assertTrue(game.targets["emergency-key"].enabled)
        self.assertTrue(game.campaign.documents and game.campaign.ampoule)
        self.assertIs(loaded.vault.campaign, game.campaign)
        self.assertEqual(loaded.vault.code, code)
        self.assertTrue(loaded.vault.safe_open and loaded.vault.known)
        self.assertEqual(game.bonus_records(), 2)
        self.assertEqual(game.album.evidence, {"vault"})
        self.assertIs(loaded.restoration.album, game.album)

    def test_new_game_and_ending_remove_the_checkpoint(self):
        app = self.application()
        self.start(app)
        self.move(app, "restoration")
        app.reset_to_title()
        app.selected = 1
        app.activate()
        self.assertFalse(self.path.exists())
        self.assertFalse(app.can_continue)

        self.move(app, "restoration")
        app.game.next_room = "ending"
        app.update(0, 0, 0)
        self.assertFalse(self.path.exists())

    def test_damaged_save_returns_to_a_fresh_title(self):
        self.path.write_text('{"version": 1, "entry": "vault"}', encoding="utf-8")
        app = self.application()
        app.selected = 0
        app.activate()
        self.assertEqual(app.screen, "title")
        self.assertFalse(app.can_continue)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
