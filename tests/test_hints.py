import unittest
from unittest.mock import patch

import pico2d as p

from game import Game
from gallery import Gallery
from hints import HINT_DELAY, HINT_KEY, hint_for
from restoration import Restoration
from vault import Vault


class HintTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.game = Game()
        self.game.guards = []

    def wait(self, seconds, game=None):
        game = game or self.game
        for _ in range(round(seconds)):
            game.update(1, 0, 0)

    def test_hint_appears_after_staying_on_one_objective(self):
        self.wait(HINT_DELAY - 2)
        self.assertNotIn(HINT_KEY, self.game.journal.entries)
        self.wait(3)
        title, lines = self.game.journal.entries[HINT_KEY]
        self.assertIn("열람대의 쪽지 조사", lines[0])
        self.assertEqual(list(self.game.journal.entries)[-1], HINT_KEY)
        self.assertEqual(self.game.journal_index, len(self.game.journal) - 1)
        self.assertGreater(self.game.toast_time, 0)

    def test_progress_restarts_the_timer_and_replaces_the_hint(self):
        self.wait(HINT_DELAY - 10)
        self.game.room.map_clue_found = True
        self.wait(15)
        self.assertNotIn(HINT_KEY, self.game.journal.entries)
        self.wait(HINT_DELAY)
        self.game.room.map_collected = True
        self.game.record("map", "서고 지도 발견", ("지도",))
        self.wait(HINT_DELAY + 2)
        hints = [key for key in self.game.journal.entries if key == HINT_KEY]
        self.assertEqual(hints, [HINT_KEY])
        self.assertIn("열람대 아래 메모 읽기", self.game.journal.entries[HINT_KEY][1][0])
        self.assertEqual(list(self.game.journal.entries)[-1], HINT_KEY)

    def test_rehearsal_does_not_add_hints(self):
        self.game.rehearsal = True
        self.wait(HINT_DELAY + 5)
        self.assertNotIn(HINT_KEY, self.game.journal.entries)

    def test_every_room_objective_has_a_hint(self):
        workshop = Restoration(self.game)
        gallery = Gallery(workshop)
        vault = Vault(gallery)
        objectives = {self.game.objective(), workshop.objective(), gallery.objective(), vault.objective()}
        self.game.room.map_clue_found = True
        objectives.add(self.game.objective())
        self.game.room.map_collected = True
        objectives.add(self.game.objective())
        self.game.progress.informer_read = True
        objectives.add(self.game.objective())
        self.game.archive_paper.found.update(range(4))
        objectives.add(self.game.objective())
        self.game.progress.north_code_found = True
        objectives.add(self.game.objective())
        workshop.switch_known = True
        objectives.add(workshop.objective())
        workshop.room.power = False
        objectives.add(workshop.objective())
        workshop.fragments.add(0)
        objectives.add(workshop.objective())
        workshop.fragments.add(1)
        objectives.add(workshop.objective())
        workshop.progress.guard_badge = True
        objectives.add(workshop.objective())
        gallery.dial.found.update((0, 1))
        objectives.add(gallery.objective())
        gallery.solved = True
        objectives.add(gallery.objective())
        gallery.permit = True
        objectives.add(gallery.objective())
        vault.known = True
        objectives.add(vault.objective())
        vault.safe_open = True
        objectives.add(vault.objective())
        vault.campaign.documents = True
        objectives.add(vault.objective())
        gallery.returning = True
        objectives.add(gallery.objective())
        vault.campaign.key_hint = True
        objectives.update((gallery.objective(), vault.objective()))
        gallery.campaign.key = True
        objectives.add(gallery.objective())
        missing = [objective for objective in objectives if hint_for(objective) is None]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
