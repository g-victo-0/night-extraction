import unittest
from unittest.mock import patch

import pico2d as p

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
        self.assertIn("vault-camera", self.vault.journal.entries)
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


if __name__ == "__main__":
    unittest.main()
