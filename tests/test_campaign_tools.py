from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from gallery import Gallery
from game import DOOR_OPEN_DURATION, FORWARD_DURATION, Game
from menu import Application
from restoration import Restoration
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
        item = next(item for item in game.room.targets if item.name == name)
        game.reporter.x, game.reporter.y = item.x, item.y - 38
        game.reporter.direction = "up"
        game.investigate()

    def key(self, key):
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=key))

    def test_one_press_transitions_each_forward_door_without_a_confirmation(self):
        archive = self.app.game = self.app.archive = Game()
        self.app.gallery = None
        archive.progress.north_code_found = True
        destinations = (Restoration, Gallery, Vault)
        for room_type in destinations:
            previous = self.app.game
            if isinstance(previous, Restoration):
                previous.progress.guard_badge = True
                previous.room.power = False
            elif isinstance(previous, Gallery):
                previous.permit = True
                previous.check = "passed"
            self.press_north(previous)
            self.assertTrue(previous.stage_complete)
            self.app.update(DOOR_OPEN_DURATION, 0, 0)
            self.assertIs(self.app.game, previous)
            self.assertEqual(previous.room.north_door.open_amount, 1)
            self.app.update(FORWARD_DURATION - DOOR_OPEN_DURATION + 0.01, 0, 0)
            self.assertIsInstance(self.app.game, room_type)
            self.assertEqual(self.app.game.toast_time, 0)

    def test_open_north_gates_allow_walk_through_when_revisited(self):
        archive = self.app.game = self.app.archive = Game()
        self.app.gallery = None
        archive.progress.north_code_found = True
        for room_type in (Restoration, Gallery, Vault):
            previous = self.app.game
            if isinstance(previous, Restoration):
                previous.progress.guard_badge = True
                previous.room.power = False
            elif isinstance(previous, Gallery):
                previous.permit = True
                previous.check = "passed"
            self.press_north(previous)
            self.app.update(FORWARD_DURATION, 0, 0)
            self.assertIsInstance(self.app.game, room_type)
        vault = self.app.game
        gallery, restoration = self.app.gallery, self.app.restoration
        for previous in (gallery, restoration, archive):
            room = self.app.game
            passage = room.room.south_passage
            room.reporter.x, room.reporter.y = passage.x, passage.y + 12
            for _ in range(10):
                self.app.update(.05, 0, -1)
                if self.app.game is previous:
                    break
            self.assertIs(self.app.game, previous)
            self.app.update(.05, 0, 0)
            self.assertIs(self.app.game, previous)
            self.assertTrue(previous.room.north_gate_open)
        for before, after in ((archive, restoration), (restoration, gallery), (gallery, vault)):
            door = before.room.north_door
            before.reporter.x, before.reporter.y = door.x, door.y - 37
            before.reporter.direction = "up"
            self.assertIsNone(before.room.interaction(before.reporter))
            for _ in range(6):
                self.app.update(.05, 0, 1)
                if self.app.game is after:
                    break
            self.assertIs(self.app.game, after)

    def test_walking_to_a_closed_north_gate_does_not_unlock_it(self):
        archive = self.app.game = self.app.archive = Game()
        archive.progress.north_code_found = True
        gate = archive.room.north_door
        archive.reporter.x, archive.reporter.y = gate.x, gate.y - 37
        for _ in range(6):
            self.app.update(.05, 0, 1)
        self.assertIs(self.app.game, archive)
        self.assertFalse(archive.stage_complete)
        self.assertFalse(archive.room.north_gate_open)

    def press_north(self, game):
        item = game.room.north_door
        game.reporter.x, game.reporter.y = item.x, item.y - 37
        game.reporter.direction = "up"
        self.key(p.SDLK_e)

    def test_vault_opens_before_releasing_documents_and_stays_open(self):
        vault = self.app.game = self.app.vault = Vault(self.gallery)
        vault.known = True
        self.press_north(vault)
        vault.entered = vault.code.copy()
        self.key(p.SDLK_e)
        self.assertTrue(vault.safe_open)
        self.assertFalse(vault.campaign.documents)
        self.key(p.SDLK_e)
        self.app.update(vault.SAFE_OPEN_DURATION / 2, 0, 0)
        self.assertFalse(vault.campaign.documents)
        self.assertAlmostEqual(vault.room.north_door.open_amount, 0.5)
        self.app.update(vault.SAFE_OPEN_DURATION / 2, 0, 0)
        self.assertTrue(vault.campaign.documents)
        self.assertFalse(vault.room.north_door.occupied)
        self.key(p.SDLK_SPACE)
        vault.reenter()
        self.assertEqual(vault.room.north_door.open_amount, 1)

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

    def test_gallery_requires_two_clues_and_the_matching_rubbing(self):
        gallery = self.gallery
        self.inspect(gallery, "shipment-ledger")
        for key in (p.SDLK_3, p.SDLK_SPACE, p.SDLK_e):
            self.key(key)
        self.assertFalse(gallery.solved)
        self.assertEqual(gallery.rubbing.stroke, 0)
        gallery.close_panels()
        for name in ("shift-log", "door-log"):
            self.inspect(gallery, name)
            gallery.close_panels()
        self.inspect(gallery, "shipment-ledger")
        self.key(p.SDLK_2)
        for _ in range(4):
            self.key(p.SDLK_SPACE)
        self.assertEqual(gallery.rubbing.stroke, 0)
        self.assertFalse(gallery.targets["star-drawer"].enabled)
        self.key(p.SDLK_3)
        for _ in range(4):
            self.key(p.SDLK_SPACE)
        self.assertTrue(gallery.rubbing.ready)
        self.assertFalse(gallery.solved)
        self.key(p.SDLK_e)
        self.assertTrue(gallery.solved)
        self.assertTrue(gallery.targets["star-drawer"].enabled)

    def test_workshop_only_cuts_power_after_tracing_the_whole_circuit(self):
        workshop = self.app.game = Restoration(self.gallery)
        self.inspect(workshop, "maintenance-note")
        workshop.close_panels()
        self.inspect(workshop, "switch")
        self.assertTrue(workshop.room.power)
        a = {1: p.SDLK_RIGHT, -1: p.SDLK_LEFT, 5: p.SDLK_DOWN, -5: p.SDLK_UP}
        path = (0, 5, 10, 11, 6, 1, 2, 3, 4, 9, 8, 13, 14, 19, 18, 17, 16, 21, 22, 23, 24)
        self.key(p.SDLK_RIGHT)
        self.key(p.SDLK_BACKSPACE)
        self.assertEqual(workshop.circuit.path, [0])
        for start, target in zip(path, path[1:]):
            self.assertTrue(workshop.room.power)
            self.key(a[target - start])
        self.assertFalse(workshop.room.power)
        self.assertTrue(workshop.circuit_open)
        self.app.update(workshop.circuit.COMPLETION_HOLD, 0, 0)
        self.assertFalse(workshop.circuit_open)
        self.assertIn("workshop-power", workshop.journal.entries)

    def test_fast_circuit_drag_fills_crossed_panels_without_jumping_a_blocker(self):
        workshop = self.app.game = Restoration(self.gallery)
        workshop.switch_known = True
        self.inspect(workshop, "switch")
        circuit = workshop.circuit

        def pointer(cell, event_type):
            x = circuit.LEFT + cell % 5 * circuit.CELL + circuit.CELL // 2
            y = circuit.TOP - cell // 5 * circuit.CELL - circuit.CELL // 2
            self.app.handle_event(SimpleNamespace(type=event_type, button=p.SDL_BUTTON_LEFT,
                                                  x=x, y=719-y))

        pointer(0, p.SDL_MOUSEBUTTONDOWN)
        pointer(2, p.SDL_MOUSEMOTION)
        self.assertEqual(circuit.path, [0, 1, 2])
        pointer(17, p.SDL_MOUSEMOTION)
        self.assertEqual(circuit.path, [0, 1, 2])
        pointer(2, p.SDL_MOUSEMOTION)
        pointer(4, p.SDL_MOUSEMOTION)
        pointer(24, p.SDL_MOUSEBUTTONUP)
        self.assertEqual(circuit.path, [0, 1, 2, 3, 4, 9, 14, 19])
        self.assertTrue(workshop.room.power)

    def test_gallery_checkpoint_can_finish_after_a_guard_watches_the_player_hide(self):
        gallery = self.gallery
        locker = gallery.room.locker
        gallery.permit = True
        gallery.check = "waiting"
        gallery.guard.delay = 0
        gallery.guard.x, gallery.guard.y = locker.x, locker.y - 100
        gallery.guard.direction = "up"
        self.inspect(gallery, "wall-locker")
        self.assertTrue(gallery.guard.known_locker)
        self.assertTrue(gallery.reporter.hidden)
        for _ in range(300):
            self.app.update(.05, 0, 0)
            self.assertEqual(self.app.screen, "play")
            if gallery.check == "passed":
                break
        self.assertEqual(gallery.check, "passed")
        self.assertFalse(gallery.guard.known_locker)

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
