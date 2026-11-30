import math
import unittest
from unittest.mock import MagicMock, patch

import pico2d as p

from alarm_scene import AlarmScene
from game import Game
from gallery import Gallery
from restoration import Restoration
from security_camera import SecurityCamera
from vault import Vault


class SecurityCameraTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.vault = Vault(Gallery(Restoration(Game())))
        self.camera = self.vault.camera
        self.reporter = self.vault.reporter

    def place(self, x, y):
        self.reporter.x, self.reporter.y = x, y

    def sweep_times(self):
        return [SecurityCamera.PERIOD * n / 140 for n in range(140)]

    def visible_at_some_time(self):
        seen = []
        for time in self.sweep_times():
            self.camera.time = time
            seen.append(self.camera.sees(self.reporter, self.vault.room))
        return any(seen)

    def test_camera_watches_the_approach_but_not_the_safe_dial(self):
        safe = self.vault.room.north_door
        self.place(safe.x, safe.y - 38)
        self.assertFalse(self.visible_at_some_time())
        self.place(safe.x, safe.y - 120)
        self.assertTrue(self.visible_at_some_time())
        self.place(*self.vault.room.spawn)
        self.assertFalse(self.visible_at_some_time())

    def spot(self):
        safe = self.vault.room.north_door
        self.place(safe.x, safe.y - 120)
        for time in self.sweep_times():
            self.camera.time = time
            if self.camera.sees(self.reporter, self.vault.room):
                break
        self.camera.watch = SecurityCamera.SPOT_TIME - .01

    def test_staying_in_view_raises_an_alarm_that_draws_the_guards(self):
        self.spot()
        self.vault.update_guards(.02)
        self.assertGreater(self.camera.alert, 0)
        self.assertIn("camera", self.vault.journal.entries)
        self.assertTrue(any(guard.state == "search" for guard in self.vault.guards))
        self.assertEqual(self.vault.sound_at, (self.reporter.x, self.reporter.y))

    def test_rehearsal_still_sounds_the_alarm(self):
        self.spot()
        self.vault.rehearsal = True
        self.vault.update_guards(.02)
        self.assertGreater(self.camera.alert, 0)
        self.assertFalse(self.vault.caught)

    def test_moving_through_the_cone_for_a_moment_is_enough(self):
        self.spot()
        self.camera.watch = 0
        steps = round(SecurityCamera.SPOT_TIME / .02) + 1
        alarms = [self.camera.update(.02, self.reporter, self.vault.room) for _ in range(steps)]
        self.assertTrue(any(alarms))

    def test_hidden_reporter_is_not_spotted(self):
        self.spot()
        self.reporter.hidden = True
        self.camera.watch = SecurityCamera.SPOT_TIME - .01
        self.vault.update_guards(.02)
        self.assertEqual(self.camera.alert, 0)

    def test_alarm_has_a_cooldown(self):
        self.spot()
        self.assertTrue(self.camera.update(.02, self.reporter, self.vault.room))
        self.camera.alert = 0
        self.camera.watch = SecurityCamera.SPOT_TIME
        self.assertFalse(self.camera.update(.02, self.reporter, self.vault.room))


    def test_every_room_has_a_camera_that_alarms_away_from_the_entrance(self):
        archive = Game()
        workshop = Restoration(archive)
        gallery = Gallery(workshop)
        for game in (archive, workshop, gallery, self.vault):
            camera = game.camera
            self.assertIsNotNone(camera, type(game).__name__)
            self.camera, self.vault, self.reporter = camera, game, game.reporter
            self.place(*game.room.spawn)
            self.assertFalse(self.visible_at_some_time(), type(game).__name__)
            gate = game.room.north_door
            if game is not self.vault:
                self.place(gate.x, gate.y - 38)
                self.assertFalse(self.visible_at_some_time(), f"{type(game).__name__} north door")
            spot = self.spot_in_view(game)
            self.assertIsNotNone(spot, type(game).__name__)
            self.place(*spot)
            camera.watch = SecurityCamera.SPOT_TIME - .01
            game.update_guards(.02)
            self.assertGreater(camera.alert, 0, type(game).__name__)
            self.assertIn("camera", game.journal.entries)
            self.assertTrue(any(guard.state == "search" for guard in game.guards), type(game).__name__)
            game.retry()
            self.assertEqual(camera.alert, 0)

    def spot_in_view(self, game):
        camera = game.camera
        for distance in range(120, 300, 20):
            for time in self.sweep_times():
                camera.time = time
                x = camera.x + distance * math.cos(camera.angle)
                y = camera.y + distance * math.sin(camera.angle)
                if not game.room.blocks(x, y):
                    self.place(x, y)
                    if camera.sees(self.reporter, game.room):
                        return x, y
        return None


    def test_intruder_alarm_lights_the_screen_edges_until_the_escape(self):
        self.vault.ui = MagicMock()
        with patch("campaign_room.alarm_border") as border, patch.object(Game, "draw"),                 patch("campaign_room.frame"), patch("campaign_room.panel"):
            self.vault.draw()
            border.assert_not_called()
            self.vault.campaign.documents = self.vault.campaign.alarm = True
            self.vault.draw()
            border.assert_called_once()
            self.vault.caught = True
            self.vault.draw()
            border.assert_called_once()
        self.vault.caught = False
        self.vault.reinforcement()
        scene = AlarmScene(self.vault)
        scene.view = MagicMock()
        with patch("alarm_scene.alarm_border") as border, patch("alarm_scene.panel"):
            scene.draw()
            border.assert_not_called()
            scene.update(1.5)
            scene.draw()
            border.assert_called_once()

if __name__ == "__main__":
    unittest.main()
