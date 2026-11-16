from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from gallery import Gallery
from game import Game
from menu import Application
from vault import Vault


class CampaignToolsTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.app = Application(SimpleNamespace(brightness=1))
        self.gallery = self.app.gallery = self.app.game = Gallery(Game())
        self.app.show("play")
        self.gallery.progress.uv_owned = True
        self.inspect(self.gallery, "supplies")

    @staticmethod
    def inspect(game, name):
        item = game.targets[name]
        game.reporter.x, game.reporter.y = item.x, item.y - 38
        game.reporter.direction = "up"
        game.investigate()

    def key(self, key):
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=key))

    def test_inventory_switches_without_consuming_and_keeps_selection_in_next_room(self):
        gallery = self.gallery
        self.key(p.SDLK_TAB)
        self.key(p.SDLK_d)
        self.assertEqual(gallery.equipped_utility(), "decoy")
        self.app.handle_event(SimpleNamespace(type=p.SDL_MOUSEBUTTONDOWN,
                                              button=p.SDL_BUTTON_LEFT, x=724, y=359))
        self.assertEqual(gallery.equipped_utility(), "ampoule")
        self.key(p.SDLK_d)
        self.assertEqual(gallery.utility_items(), ("ampoule", "decoy"))
        self.key(p.SDLK_q)
        gallery.complete("vault")
        self.app.advance()
        vault = self.app.game
        self.assertIsInstance(vault, Vault)
        self.assertEqual(vault.equipped_utility(), "decoy")
        self.assertEqual(vault.selected_slot, 1)
        vault.complete("gallery-return")
        self.app.advance()
        self.assertEqual(self.app.game.equipped_utility(), "decoy")

    def test_decoy_can_be_used_first_and_sounds_only_on_landing(self):
        gallery = self.gallery
        self.key(p.SDLK_TAB)
        self.key(p.SDLK_d)
        self.key(p.SDLK_q)
        gallery.reporter.direction = "right"
        with (patch.object(gallery, "noise") as sound,
              patch.object(gallery, "play_decoy_impact") as impact):
            self.key(p.SDLK_r)
            self.assertEqual(gallery.utility_items(), ("ampoule",))
            target = gallery.decoy_throw.target
            gallery.update(0.1, 0, 0)
            sound.assert_not_called()
            impact.assert_not_called()
            gallery.update(0.3, 0, 0)
            sound.assert_called_once_with(target)
            impact.assert_called_once_with()
        self.key(p.SDLK_r)
        self.assertEqual(gallery.boost, 4)
        self.assertEqual(gallery.utility_items(), ())
        self.assertTrue(gallery.progress.uv_owned)

    def test_ampoule_can_be_used_first_and_boost_survives_a_room_change(self):
        gallery = self.gallery
        self.key(p.SDLK_2)
        self.key(p.SDLK_r)
        self.assertEqual(gallery.utility_items(), ("decoy",))
        self.assertEqual(gallery.equipped_utility(), "decoy")
        gallery.update(1, 0, 0)
        gallery.complete("vault")
        self.app.advance()
        vault = self.app.game
        self.assertAlmostEqual(vault.boost, 3)
        vault.update(0.1, 0, 0)
        self.assertEqual(vault.reporter.speed_multiplier, 1.4)
        self.assertEqual(vault.equipped_utility(), "decoy")

    def test_blocked_throw_preserves_the_decoy(self):
        gallery = self.gallery
        gallery.equip_utility("decoy")
        with patch.object(gallery.room, "movement_clear", return_value=False):
            gallery.use_item()
        self.assertEqual(gallery.utility_items(), ("ampoule", "decoy"))
        self.assertIsNone(gallery.decoy_throw)

    def test_gallery_ledger_unlocks_drawer_only_after_all_four_pieces_are_assembled(self):
        gallery = self.gallery
        self.inspect(gallery, "shipment-ledger")
        paper = gallery.ledger_paper
        self.assertEqual(paper.found, {0})
        self.assertFalse(gallery.targets["star-drawer"].enabled)
        gallery.close_panels()
        for name in ("shift-log", "door-log", "seal-copy"):
            self.inspect(gallery, name)
            gallery.close_panels()
        self.inspect(gallery, "shipment-ledger")
        self.assertEqual(paper.found, set(range(4)))
        tray, board = paper.boxes(paper.panel_x(gallery.reporter.x))
        for slot, piece in enumerate((0, 1, 3, 2)):
            for event_type, box in ((p.SDL_MOUSEBUTTONDOWN, tray[paper.tray_order.index(piece)]),
                                    (p.SDL_MOUSEBUTTONUP, board[slot])):
                x, y, w, h = box
                self.app.handle_event(SimpleNamespace(type=event_type, button=p.SDL_BUTTON_LEFT,
                                                      x=int(x + w / 2), y=719 - int(y + h / 2)))
        self.assertFalse(gallery.solved)
        self.assertFalse(gallery.targets["star-drawer"].enabled)
        self.key(p.SDLK_1 + paper.tray_order.index(2))
        paper.focus = 2
        self.key(p.SDLK_SPACE)
        self.key(p.SDLK_1 + paper.tray_order.index(3))
        paper.focus = 3
        self.key(p.SDLK_SPACE)
        self.assertTrue(gallery.solved)
        self.assertTrue(gallery.targets["star-drawer"].enabled)

    def test_vault_lockbox_requires_the_badge_in_normal_play(self):
        vault = Vault(self.gallery)
        self.inspect(vault, "lockbox")
        self.assertFalse(vault.campaign.key_hint)
        self.assertNotIn("vault-duty", vault.journal.entries)
        vault.close_panels()
        vault.progress.guard_badge = True
        self.inspect(vault, "lockbox")
        self.assertTrue(vault.campaign.key_hint)
        self.assertIn("vault-duty", vault.journal.entries)
