import random
import unittest
from unittest.mock import patch

import pico2d as p

from game import Game
from gallery import Gallery
from restoration import Restoration
from speech import CHATTER, COOLDOWN, LINES, SHOW_TIME, Speech
from vault import Vault


class SpeechTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.archive = Game()
        self.guard = self.archive.guard
        self.guard.delay = 0
        self.speech = Speech("서고", random.Random(1))

    def line(self, game=None, guard=None):
        game, guard = game or self.archive, guard or self.guard
        bubble = game.speech.bubbles.get(guard)
        return bubble and bubble.text

    def test_lines_stay_short_and_match_the_agreed_script(self):
        for mood, lines in LINES.values():
            self.assertIn(mood, ("alert", "doubt", "plain"))
            for line in lines:
                self.assertLessEqual(len(line), 8, line)
        everything = {line for _, lines in LINES.values() for line in lines}
        for removed in ("발소리?", "침입자!", "바람인가", "이쪽!", "막아!", "통로 지켜!", "안에 있나?", "비었군"):
            self.assertNotIn(removed, everything)
        self.assertIn("침입자다!", LINES["camera"][1])
        self.assertEqual(set(CHATTER), {"서고", "복원실", "감시회랑", "기밀문서고"})

    def test_state_changes_choose_the_line(self):
        guard = self.guard
        self.speech.observe([guard])
        guard.state = "search"
        self.speech.observe([guard])
        self.assertIn(self.speech.bubbles[guard].text, LINES["footstep"][1])
        guard.state = "chase"
        self.speech.observe([guard])
        self.assertIn(self.speech.bubbles[guard].text, LINES["chase"][1])
        self.assertEqual(self.speech.bubbles[guard].mood, "alert")
        self.speech.quiet[guard] = 0
        guard.state = "search"
        self.speech.observe([guard])
        self.assertIn(self.speech.bubbles[guard].text, LINES["lost"][1])

    def test_cooldown_blocks_chatter_but_not_alerts(self):
        self.assertTrue(self.speech.say(self.guard, "flash"))
        self.assertFalse(self.speech.say(self.guard, "clear"))
        self.assertTrue(self.speech.say(self.guard, "chase"))
        self.assertFalse(self.speech.say(self.guard, "flash"))
        self.speech.update(COOLDOWN + .1, [])
        self.assertTrue(self.speech.say(self.guard, "flash"))

    def test_bubbles_fade_after_their_time(self):
        self.speech.say(self.guard, "flash")
        self.speech.update(SHOW_TIME - .1, [self.guard])
        self.assertIn(self.guard, self.speech.bubbles)
        self.speech.update(.2, [self.guard])
        self.assertNotIn(self.guard, self.speech.bubbles)

    def test_patrolling_guards_mutter_now_and_then_but_not_during_an_alarm(self):
        self.guard.state = "patrol"
        self.speech.chatter = .1
        self.speech.update(.2, [self.guard], alarm=True)
        self.assertNotIn(self.guard, self.speech.bubbles)
        self.speech.update(.2, [self.guard])
        self.assertIn(self.speech.bubbles[self.guard].text, CHATTER["서고"])

    def test_flash_drawer_camera_and_vault_events_speak(self):
        game = self.archive
        self.guard.x, self.guard.y = game.reporter.x + 150, game.reporter.y
        game.take_photo()
        self.assertIn(self.line(), LINES["flash"][1] + LINES["flash_face"][1])
        game.speech.clear()
        game.camera_alarm()
        self.assertIn(self.line(), LINES["camera"][1])
        vault = Vault(Gallery(Restoration(game)))
        vault.reinforcement()
        vault.intro = type("Intro", (), {"close": lambda self: None})()
        vault.finish_intro()
        self.assertIn(self.line(vault, vault.reserve), LINES["vault"][1])

    def test_retry_clears_bubbles(self):
        self.archive.speech.say(self.guard, "chase")
        self.archive.retry()
        self.assertEqual(self.archive.speech.bubbles, {})


if __name__ == "__main__":
    unittest.main()
