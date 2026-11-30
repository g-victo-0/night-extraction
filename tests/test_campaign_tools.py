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
        self.inspect(self.gallery, "supplies")

    @staticmethod
    def inspect(game, name):
        item = next(item for item in game.room.targets if item.name == name)
        game.reporter.x, game.reporter.y = item.x, item.y - 38
        game.reporter.direction = "up"
        game.investigate()

    def key(self, key):
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=key))

    def test_rehearsal_puzzles_show_the_solution_before_confirmation(self):
        archive = self.app.game = Game()
        self.key(p.SDLK_F1)
        self.inspect(archive, "southeast-books")
        self.assertTrue(archive.archive_paper.solved and archive.puzzle_open)
        self.assertFalse(archive.progress.north_code_found)
        self.key(p.SDLK_e)
        self.assertTrue(archive.progress.north_code_found)

        workshop = self.app.game = Restoration(archive)
        workshop.rehearsal = True
        self.inspect(workshop, "switch")
        self.assertTrue(workshop.room.power and workshop.circuit_open)
        route = workshop.circuit.path
        self.assertEqual(set(route), workshop.circuit.CELLS)
        self.assertEqual(len(route), len(set(route)))
        for start, end in zip(route, route[1:]):
            self.assertEqual(abs(start % 5 - end % 5) + abs(start // 5 - end // 5), 1)
        workshop.update(1, 0, 0)
        self.assertTrue(workshop.circuit_open)
        self.key(p.SDLK_e)
        self.assertFalse(workshop.room.power or workshop.circuit_open)
        self.assertIsNotNone(workshop.shutdown_time)
        self.key(p.SDLK_SPACE)
        self.assertIsNone(workshop.shutdown_time)
        self.assertEqual(workshop.room.shutdown_progress, 1)
        self.inspect(workshop, "workbench")
        self.assertTrue(workshop.badge and workshop.assembly_open)
        self.key(p.SDLK_e)
        self.assertFalse(workshop.assembly_open)

        gallery = self.app.game = Gallery(workshop)
        gallery.rehearsal = True
        self.inspect(gallery, "shipment-ledger")
        self.assertTrue(gallery.dial.ready)
        self.assertFalse(gallery.permit)
        self.key(p.SDLK_e)
        gallery.update(1, 0, 0)
        self.assertTrue(gallery.permit)

        vault = self.app.game = Vault(gallery)
        vault.rehearsal = True
        self.inspect(vault, "north-door")
        self.assertEqual(vault.entered, vault.code)
        self.assertFalse(vault.safe_open)
        self.key(p.SDLK_e)
        self.assertTrue(vault.safe_open)
        self.assertFalse(vault.campaign.documents)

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

    def test_flashlight_and_ampoule_use_separate_slots_across_rooms(self):
        gallery = self.gallery
        self.key(p.SDLK_r)
        self.assertTrue(gallery.flashlight_on)
        self.key(p.SDLK_TAB)
        self.app.handle_event(SimpleNamespace(type=p.SDL_MOUSEBUTTONDOWN,
                                              button=p.SDL_BUTTON_LEFT, x=724, y=359))
        self.assertEqual(gallery.selected_slot, 1)
        self.assertTrue(gallery.campaign.ampoule)
        self.key(p.SDLK_q)
        gallery.complete("vault")
        self.app.advance()
        vault = self.app.game
        self.assertIsInstance(vault, Vault)
        self.assertEqual(vault.selected_slot, 1)
        self.assertTrue(vault.flashlight_on)
        vault.complete("gallery-return")
        self.app.advance()
        self.assertTrue(self.app.game.campaign.ampoule)
        self.assertTrue(self.app.game.flashlight_on)

    def test_ampoule_is_consumed_and_boost_survives_a_room_change(self):
        gallery = self.gallery
        self.key(p.SDLK_2)
        self.key(p.SDLK_r)
        self.assertFalse(gallery.campaign.ampoule)
        self.assertFalse(gallery.flashlight_on)
        gallery.update(1, 0, 0)
        self.key(p.SDLK_r)
        self.assertAlmostEqual(gallery.boost, 3)
        gallery.complete("vault")
        self.app.advance()
        vault = self.app.game
        self.assertAlmostEqual(vault.boost, 3)
        vault.update(0.1, 0, 0)
        self.assertEqual(vault.reporter.speed_multiplier, 1.4)

    def test_vault_seal_records_only_marks_scanned_with_the_flashlight(self):
        vault = self.app.game = self.app.vault = Vault(self.gallery)
        self.key(p.SDLK_2)
        self.inspect(vault, "seal-mark")
        self.assertFalse(vault.known)
        self.key(p.SDLK_r)
        self.assertFalse(vault.known)
        self.assertTrue(vault.campaign.ampoule)
        self.key(p.SDLK_d)
        self.assertFalse(vault.seal.found)
        self.assertNotIn("vault-seal", vault.journal.entries)
        self.key(p.SDLK_1)
        self.key(p.SDLK_r)
        self.assertEqual(vault.seal.found, {0})
        self.assertFalse(vault.known)
        self.assertIn("미확인", vault.journal.entries["vault-seal"][1][0])
        self.key(p.SDLK_q)
        self.inspect(vault, "seal-mark")
        self.assertEqual(vault.seal.found, {0})
        for x in vault.seal.MARK_X[1:]:
            vault.handle_pointer(SimpleNamespace(type=p.SDL_MOUSEMOTION, x=x, y=719-vault.seal.MARK_Y))
        self.assertTrue(vault.known)
        self.assertNotIn("미확인", vault.journal.entries["vault-seal"][1][0])
        self.key(p.SDLK_e)
        self.assertIsNone(vault.special)

    def test_gallery_requires_two_clues_and_the_three_matching_rings(self):
        gallery = self.gallery
        self.inspect(gallery, "shipment-ledger")
        for key in (p.SDLK_s, p.SDLK_s, p.SDLK_d, p.SDLK_s, p.SDLK_s, p.SDLK_s,
                    p.SDLK_d, p.SDLK_s, p.SDLK_s, p.SDLK_s, p.SDLK_e):
            self.key(key)
        self.assertFalse(gallery.solved)
        self.assertEqual(tuple(n % 6 for n in gallery.dial.offsets), (5, 3, 2))
        self.assertFalse(gallery.dial.ready)
        gallery.close_panels()
        self.inspect(gallery, "shift-log")
        self.assertNotIn("gallery-shift", gallery.journal.entries)
        self.key(p.SDLK_r)
        self.assertIn("gallery-shift", gallery.journal.entries)
        gallery.close_panels()
        self.inspect(gallery, "door-log")
        gallery.close_panels()
        self.inspect(gallery, "shipment-ledger")
        self.assertTrue(gallery.dial.ready)
        self.key(p.SDLK_a)
        self.key(p.SDLK_a)
        self.key(p.SDLK_w)
        self.assertEqual(tuple(n % 6 for n in gallery.dial.offsets), (0, 2, 2))
        self.key(p.SDLK_e)
        self.assertFalse(gallery.targets["star-drawer"].enabled)
        self.key(p.SDLK_s)
        self.assertTrue(gallery.dial.ready)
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
        start = (workshop.reporter.x, workshop.reporter.y)
        self.app.update(workshop.SHUTDOWN_WAVE / 2, 1, 0)
        self.assertEqual((workshop.reporter.x, workshop.reporter.y), start)
        self.assertLess(workshop.room.trap_light(560, 414), workshop.room.trap_light(1500, 414))
        self.assertFalse(workshop.room.trap_at(560, 414))
        self.app.update(workshop.SHUTDOWN_VIEW, 0, 0)
        self.assertIsNone(workshop.shutdown_time)
        self.assertEqual(workshop.room.trap_light(1500, 414), 0)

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

    def test_gallery_permit_opens_north_door_without_waiting_for_a_guard(self):
        gallery = self.gallery
        gallery.guard.active = False
        self.press_north(gallery)
        self.assertFalse(gallery.stage_complete)
        self.assertIsNotNone(gallery.reading)
        gallery.close_panels()
        gallery.permit = True
        self.press_north(gallery)
        self.assertTrue(gallery.stage_complete)
        self.assertFalse(gallery.reporter.hidden)
        self.assertIsNone(gallery.reading)
        self.app.update(FORWARD_DURATION, 0, 0)
        self.assertIsInstance(self.app.game, Vault)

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
