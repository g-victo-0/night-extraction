from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from game import Game
from gallery import Gallery
from menu import Application
from restoration import Restoration
from vault import Vault


class RoomPositionTests(TestCase):
    def setUp(self):
        for function in ("load_image", "load_font"):
            loader = patch("pico2d." + function)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.app = Application(SimpleNamespace(brightness=1))
        self.app.activate()
        self.app.game.rehearsal = True

    def forward(self, destination):
        room = self.app.game
        gate = room.room.north_door
        room.reporter.x, room.reporter.y = gate.x, gate.y - 42
        room.reporter.direction = "left"
        pose = (room.reporter.x, room.reporter.y, room.reporter.direction)
        room.complete(destination)
        self.app.advance()
        return room, pose

    def test_round_trip_restores_each_rooms_departure_position(self):
        archive, archive_pose = self.forward("restoration")
        restoration, restoration_pose = self.forward("gallery")
        gallery, gallery_pose = self.forward("vault")
        vault = self.app.game
        self.assertIsInstance(vault, Vault)
        saved = {archive: archive_pose, restoration: restoration_pose, gallery: gallery_pose}
        for destination, expected in (("gallery-return", gallery),
                                      ("restoration-return", restoration),
                                      ("archive-return", archive)):
            room = self.app.game
            passage = room.room.south_passage
            room.reporter.x, room.reporter.y = passage.x + 7, passage.y + 35
            room.reporter.direction = "down"
            room.complete(destination)
            self.app.advance()
            self.assertIs(self.app.game, expected)
            self.assertEqual((expected.reporter.x, expected.reporter.y, expected.reporter.direction), saved[expected])
            self.assertFalse(expected.room.blocks(expected.reporter.x, expected.reporter.y))
        for destination, expected in (("restoration", restoration), ("gallery", gallery),
                                      ("vault", vault)):
            self.app.game.complete(destination)
            self.app.advance()
            self.assertIs(self.app.game, expected)
            self.assertEqual(expected.reporter.direction, "down")
            self.assertEqual(expected.reporter.y, expected.room.south_passage.y + 35)
            self.app.update(.05, 0, 0)
            self.assertIs(self.app.game, expected)

    def test_crossing_keeps_last_position_inside_the_room(self):
        self.forward("restoration")
        room = self.app.game
        passage = room.room.south_passage
        room.reporter.x, room.reporter.y = passage.x, passage.y + 8
        room.reporter.direction = "down"
        start = (room.reporter.x, room.reporter.y)
        room.update(.1, 0, -1)
        self.assertEqual(room.next_room, "archive-return")
        self.assertEqual(room.return_pose[:2], start)
        self.app.advance()
        self.app.game.complete("restoration")
        self.app.advance()
        self.assertEqual((room.reporter.x, room.reporter.y), start)
        self.app.update(.05, 0, 0)
        self.assertIs(self.app.game, room)

    def test_capture_retry_and_new_game_still_start_at_checkpoint(self):
        room, _ = self.forward("restoration")
        room.caught = True
        room.retry()
        self.assertEqual((room.reporter.x, room.reporter.y), tuple(room.room.spawn))
        self.app.reset_to_title()
        self.app.activate()
        self.assertIsNone(self.app.game.return_pose)

    def test_alarm_return_keeps_previous_gallery_pose(self):
        self.forward("restoration")
        self.forward("gallery")
        gallery, pose = self.forward("vault")
        gallery.campaign.documents = True
        self.app.game.complete("gallery-return")
        self.app.advance()
        self.assertTrue(gallery.returning)
        self.assertIsNotNone(gallery.reserve)
        self.assertEqual((gallery.reporter.x, gallery.reporter.y, gallery.reporter.direction), pose)
