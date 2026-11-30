import unittest
from unittest.mock import patch

import pico2d as p

from game import Game
from gallery import Gallery
from photo import Album, Photo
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


if __name__ == "__main__":
    unittest.main()
