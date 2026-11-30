import unittest
from unittest.mock import patch

import pico2d as p

from game import Game
from gallery import Gallery
from newspaper import CLEAN_ESCAPE, EXPOSED, KIND_COLORS, KIND_LABELS, KINDS, edition
from photo import Photo
from restoration import Restoration


class NewspaperTests(unittest.TestCase):
    def test_evidence_photos_choose_the_headline_in_priority_order(self):
        cases = (
            ({"transfer", "circuit", "ledger", "vault"}, "scoop"),
            ({"transfer", "vault"}, "core"),
            ({"transfer", "ledger", "vault"}, "core"),
            ({"vault"}, "half"),
            ({"circuit", "ledger", "vault"}, "half"),
            ({"transfer"}, "disputed"),
            ({"transfer", "circuit", "ledger"}, "disputed"),
            (set(), "brief"),
        )
        for shots, kind in cases:
            with self.subTest(shots=shots):
                self.assertEqual(edition(shots, 0, 1, 1).kind, kind)

    def test_stealth_chooses_the_subheadline(self):
        self.assertEqual(edition(set(), 0, 0, 0).subhead, CLEAN_ESCAPE)
        self.assertIsNone(edition(set(), 0, 1, 0).subhead)
        self.assertIsNone(edition(set(), 0, 0, 2).subhead)
        self.assertEqual(edition(set(), 0, 0, 3).subhead, EXPOSED)
        self.assertEqual(edition(set(), 0, 5, 4).subhead, EXPOSED)

    def test_every_ending_has_its_own_result_title_and_colour(self):
        self.assertEqual(set(KIND_LABELS), set(KINDS))
        self.assertEqual(set(KIND_COLORS), set(KINDS))
        self.assertEqual(len(set(KIND_LABELS.values())), len(KINDS))

    def test_three_bonus_records_mark_the_story_as_cross_checked(self):
        self.assertTrue(edition(set(), 3, 0, 0).verified)
        self.assertFalse(edition(set(), 2, 0, 0).verified)


class GalleryEditionTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)

    def test_gallery_builds_the_edition_from_the_run(self):
        gallery = Gallery(Restoration(Game()))
        gallery.album.add(Photo("서고", "복원한 송금 전표", "transfer"))
        gallery.album.add(Photo("기밀문서고", "열린 금고 속 기밀문서", "vault"))
        gallery.run_stats.retries = 2
        gallery.guards = []
        gallery.reporter.x, gallery.reporter.y = gallery.camera.x - 150, gallery.camera.y - 120
        gallery.camera_alarm()
        page = gallery.edition()
        self.assertEqual(page.kind, "core")
        self.assertEqual(gallery.run_stats.camera_alarms, 1)
        self.assertIsNone(page.subhead)


if __name__ == "__main__":
    unittest.main()
