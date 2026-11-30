import unittest
from unittest.mock import patch

import pico2d as p

from game import Game
from gallery import Gallery
from pathlib import Path
from tempfile import TemporaryDirectory

import photo
from photo import FILM, FLASH_RADIUS, Album, Photo
from restoration import Restoration
from vault import Vault


class PhotoTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.archive = Game()
        self.workshop = Restoration(self.archive)
        self.gallery = Gallery(self.workshop)
        self.vault = Vault(self.gallery)

    @staticmethod
    def face(game, name, distance=60, direction="up"):
        item = next(item for item in game.room.targets if item.name == name)
        game.reporter.x, game.reporter.y = item.x, item.y - distance
        game.reporter.direction = direction
        game.flashlight_on = True

    def shoot(self, game):
        game.handle_key(p.SDLK_f)
        return game.album.photos[-1]

    def test_every_room_has_evidence_once_its_puzzle_is_solved(self):
        cases = ((self.archive, "southeast-books", "transfer",
                  lambda: setattr(self.archive.progress, "north_code_found", True)),
                 (self.workshop, "switch", "circuit", lambda: setattr(self.workshop.room, "power", False)),
                 (self.gallery, "shipment-ledger", "ledger", lambda: setattr(self.gallery, "solved", True)),
                 (self.vault, "north-door", "vault", lambda: setattr(self.vault, "safe_open", True)))
        for game, target, key, solve in cases:
            self.face(game, target)
            self.assertIsNone(self.shoot(game).evidence, key)
            solve()
            photo = self.shoot(game)
            self.assertEqual(photo.evidence, key)
            self.assertIn(f"photo-{key}", game.journal.entries)
            self.assertIn("증거 사진", game.toast)
        self.assertIs(self.vault.album, self.archive.album)
        self.assertEqual(self.vault.album.evidence, {"transfer", "circuit", "ledger", "vault"})

    def test_dark_far_or_turned_away_shots_are_not_evidence(self):
        self.vault.safe_open = True
        self.face(self.vault, "north-door")
        self.vault.flashlight_on = False
        photo = self.shoot(self.vault)
        self.assertIsNone(photo.evidence)
        self.assertIn("어두워", photo.caption)
        self.face(self.vault, "north-door", direction="down")
        self.assertIsNone(self.shoot(self.vault).evidence)
        self.face(self.vault, "north-door", distance=500)
        self.assertIsNone(self.shoot(self.vault).evidence)

    def test_shot_plays_the_shutter_and_shows_a_preview(self):
        self.face(self.archive, "southeast-books")
        with patch.object(self.archive.feedback, "sound") as sound:
            self.shoot(self.archive)
        sound.assert_called_once_with("shutter")
        self.assertGreater(self.archive.photo_flash, 0)
        self.assertGreater(self.archive.photo_preview, 0)
        self.assertIs(self.archive.photo_pending, self.archive.last_photo)

    def test_no_photo_from_inside_a_locker(self):
        self.archive.reporter.hidden = True
        self.archive.handle_key(p.SDLK_f)
        self.assertEqual(self.archive.album.photos, [])

    def test_retake_replaces_evidence_and_front_page_orders_evidence_first(self):
        album = Album()
        album.add(Photo("서고", "a"))
        album.add(Photo("기밀문서고", "금고", "vault"))
        album.add(Photo("서고", "전표", "transfer"))
        album.add(Photo("기밀문서고", "금고 다시", "vault"))
        self.assertEqual([photo.caption for photo in album.front_page()], ["전표", "금고 다시", "a"])

    def test_notebook_entries_show_the_matching_evidence_photo(self):
        album = Album()
        self.assertIsNone(album.for_entry("deduction"))
        transfer = Photo("서고", "복원한 송금 전표", "transfer")
        album.add(Photo("서고", "a"))
        album.add(transfer)
        self.assertIs(album.for_entry("photo-transfer"), transfer)
        self.assertIs(album.for_entry("deduction"), transfer)
        self.assertIsNone(album.for_entry("documents"))
        self.assertIsNone(album.for_entry("purpose"))

    def test_solving_a_puzzle_points_out_the_scene_to_photograph(self):
        game = self.workshop
        game.guards = []
        self.assertEqual(game.pending_evidence(), {})
        game.room.power = False
        game.update(.01, 0, 0)
        self.assertEqual(game.pending_evidence(), {"switch": "circuit"})
        self.assertIn("F로 찍어", game.toast)
        game.toast = ""
        game.update(.01, 0, 0)
        self.assertEqual(game.toast, "")
        self.face(game, "switch")
        self.shoot(game)
        self.assertEqual(game.pending_evidence(), {})

    def test_tip_waits_until_the_reading_window_closes(self):
        game = self.gallery
        game.guards = []
        game.solved = True
        game.read("판독기 안쪽의 기록", "원판이 맞물렸다.")
        game.update(.01, 0, 0)
        self.assertNotIn("F로 찍어", game.toast)
        game.handle_key(p.SDLK_e)
        game.update(.01, 0, 0)
        self.assertIn("F로 찍어", game.toast)

    def test_film_runs_out_and_is_shared_between_rooms(self):
        self.face(self.archive, "southeast-books")
        for _ in range(FILM - 1):
            self.shoot(self.archive)
        self.face(self.vault, "north-door")
        self.shoot(self.vault)
        self.assertEqual(self.vault.album.film, 0)
        self.vault.handle_key(p.SDLK_f)
        self.assertEqual(len(self.vault.album.photos), FILM)
        self.assertIn("필름을 다 썼다", self.vault.toast)

    def test_flash_draws_guards_that_can_see_it(self):
        game = self.archive
        guard = game.guard
        guard.delay = 0
        guard.x, guard.y = game.reporter.x + 150, game.reporter.y
        self.assertTrue(game.room.line_clear((guard.x, guard.y), (game.reporter.x, game.reporter.y)))
        game.handle_key(p.SDLK_f)
        self.assertEqual(guard.state, "search")
        self.assertEqual(guard.last_seen, (game.reporter.x, game.reporter.y))
        self.assertIn("플래시", game.toast)

    def test_distant_guards_ignore_the_flash(self):
        game = self.archive
        guard = game.guard
        guard.delay = 0
        guard.x, guard.y = game.reporter.x + FLASH_RADIUS + 50, game.reporter.y
        game.handle_key(p.SDLK_f)
        self.assertNotEqual(guard.state, "search")
        self.assertNotIn("플래시", game.toast)


    def test_photo_files_live_in_one_folder_per_run_and_old_runs_are_pruned(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(photo.configure, None)
        root = Path(folder.name)
        photo.configure(root)
        album = Album()
        first, second = album.next_file(), album.next_file()
        self.assertEqual(Path(first).parent, root / album.run_id)
        self.assertNotEqual(first, second)
        for run in ("old-run", "kept-run"):
            (root / run).mkdir()
            (root / run / "photo-01.png").write_bytes(b"png")
        photo.prune([str(root / "kept-run" / "photo-01.png")])
        self.assertEqual(sorted(path.name for path in root.iterdir()), ["kept-run"])

    def test_missing_photo_file_draws_as_no_image(self):
        self.assertIsNone(Photo("서고", "a", file="Z:/missing/photo.png").picture())
        self.assertIsNone(Album().next_file())


if __name__ == "__main__":
    unittest.main()
