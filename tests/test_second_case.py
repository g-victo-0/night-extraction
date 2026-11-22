from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from menu import Application
from gallery import Gallery
from game import Game
from navigation import Navigator
from second_case import DEADLINE, TRANSFERS, SecondCase
from second_room import SecondRoom


class SecondCaseTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)

    def key(self, app, key):
        return app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=key))

    def approach(self, room, name):
        item = room.targets[name]
        facing = getattr(item, "facing", "up")
        x, y = item.x, item.y
        if facing == "right":
            x -= 42
        else:
            y += 42 if facing == "down" else -42
        self.assertTrue(Navigator(room.room).path(room.room.spawn, (x, y)), name)
        room.reporter.x, room.reporter.y = x, y
        room.reporter.direction = facing
        self.assertIs(room.room.interaction(room.reporter), item)

    def test_every_transfer_has_a_unique_answer_and_a_reachable_stash(self):
        for index, transfer in enumerate(TRANSFERS):
            room = SecondRoom(target=index)
            case = room.case2
            self.assertFalse(case.submit(index))
            case.clues.update(("time", "door"))
            matches = [i for i, row in enumerate(TRANSFERS)
                       if (row.time, row.door) == (transfer.time, transfer.door)]
            self.assertEqual(matches, [index])
            self.assertFalse(case.submit((index + 1) % len(TRANSFERS)))
            self.assertTrue(case.submit(index))
            room.courier.walk(70)
            self.assertTrue(room.courier.arrived)
            self.approach(room, room.original_stash)

    def test_main_campaign_continues_into_followup_and_then_ends(self):
        app = Application(SimpleNamespace(brightness=1))
        self.assertEqual([action for action, _ in app.choices()],
                         ["new_game", "controls", "settings", "exit"])
        app.activate()
        archive = app.game
        self.assertIsInstance(archive, Game)
        gallery = app.game = app.gallery = Gallery(archive)
        gallery.campaign.documents = gallery.campaign.key = True
        self.approach(gallery, "escape-door")
        self.key(app, p.SDLK_e)
        self.assertIsNotNone(gallery.ending_scene)
        app.update(.1, 0, 0)
        self.assertIs(app.game, gallery)
        self.key(app, p.SDLK_SPACE)
        app.update(.02, 0, 0)
        room = app.game
        self.assertIsInstance(room, SecondRoom)
        self.assertIs(room.journal, gallery.journal)
        self.assertIs(room.run_stats, gallery.run_stats)
        self.key(app, p.SDLK_e)
        for target in ("shift-log", "door-log", "shipment-ledger"):
            self.approach(room, target)
            self.key(app, p.SDLK_e)
            if target != "shipment-ledger":
                self.key(app, p.SDLK_e)
        for _ in range(room.case2.target):
            self.key(app, p.SDLK_DOWN)
        self.key(app, p.SDLK_e)
        self.key(app, p.SDLK_e)
        self.assertTrue(room.case2.identified)
        room.courier.walk(70)
        for target in (room.original_stash, "seal-copy"):
            self.approach(room, target)
            self.key(app, p.SDLK_e)
        self.key(app, p.SDLK_e)
        self.approach(room, "south-passage")
        self.key(app, p.SDLK_e)
        self.assertEqual(room.result, ("비밀 거래와 지시자의 서명 확보", "남쪽 정비 통로"))
        self.key(app, p.SDLK_ESCAPE)
        self.assertEqual(app.screen, "title")

    def test_reconstruction_records_only_distance_already_walked(self):
        room = SecondRoom(target=1)
        room.close_panels()
        initial = room.courier.trail[:]
        self.assertEqual(len(initial), 1)
        room.handle_key(p.SDLK_t)
        self.assertTrue(room.echo_on)
        room.courier.walk(.8)
        self.assertGreater(len(room.courier.trail), 1)
        self.assertNotIn(room.courier.destination, room.courier.trail)
        room.courier.walk(70)
        self.assertEqual(room.courier.trail[-1], room.courier.destination)
        room.handle_key(p.SDLK_t)
        self.assertFalse(room.echo_on)

    def test_expired_original_leaves_a_copy_and_east_exit(self):
        room = SecondRoom(target=1)
        room.close_panels()
        room.case2.elapsed = DEADLINE
        self.approach(room, room.original_stash)
        room.investigate()
        self.assertNotIn("original", room.case2.evidence)
        self.approach(room, "emergency-key")
        room.investigate()
        self.approach(room, "escape-door")
        room.investigate()
        self.assertIsNone(room.result)
        self.assertIsNotNone(room.reserve)
        room.close_panels()
        room.investigate()
        self.assertIsNone(room.result)
        room.rehearsal = True
        room.arrival_pending = False
        for _ in range(41):
            room.update(.1, 0, 0)
        room.investigate()
        self.assertEqual(room.result, ("반출 사본 확보 · 지시자 확인 보류", "동쪽 출구"))

    def test_introduction_is_skippable_and_does_not_consume_deadline(self):
        app = Application(SimpleNamespace(brightness=1))
        room = app.game = SecondRoom(target=0)
        app.show("play")
        room.close_panels()
        app.update(.05, 0, 0)
        self.assertEqual(room.operation_scene.kind, "arrival")
        elapsed = room.case2.elapsed
        position = (room.reporter.x, room.reporter.y)
        app.update(1, 1, 0)
        self.assertEqual(room.case2.elapsed, elapsed)
        self.assertEqual((room.reporter.x, room.reporter.y), position)
        self.key(app, p.SDLK_ESCAPE)
        self.assertEqual(app.screen, "pause")
        time = room.operation_scene.time
        app.update(1, 0, 0)
        self.assertEqual(room.operation_scene.time, time)
        self.key(app, p.SDLK_ESCAPE)
        self.key(app, p.SDLK_SPACE)
        self.assertIsNone(room.operation_scene)

    def test_power_cabinet_changes_visibility_and_clock_then_restores_them(self):
        room = SecondRoom(target=1)
        room.rehearsal = True
        room.arrival_pending = False
        room.close_panels()
        self.approach(room, "junction-box")
        room.investigate()
        self.assertTrue(room.blackout)
        self.assertEqual(room.operation_scene.kind, "blackout")
        room.handle_key(p.SDLK_SPACE)
        room.update(.5, 0, 0)
        self.assertAlmostEqual(room.case2.elapsed, .36)
        self.assertTrue(all(g.RANGE == 205 for g in room.guards))
        room.investigate()
        self.assertFalse(room.blackout)
        room.update(.5, 0, 0)
        self.assertAlmostEqual(room.case2.elapsed, .86)
        self.assertTrue(all(g.RANGE == type(g).RANGE for g in room.guards))

    def test_empty_cart_is_inspected_before_guard_calls_reinforcements(self):
        room = SecondRoom(target=0)
        room.arrival_pending = False
        room.close_panels()
        room.courier.walk(70)
        self.approach(room, room.original_stash)
        room.investigate()
        self.assertFalse(room.cart.loaded)
        self.assertTrue(room.inspecting)
        self.assertFalse(room.discovered)
        self.assertIsNone(room.reserve)
        room.rehearsal = True
        room.guard.x, room.guard.y = room.courier.destination
        room.guard.delay = 10
        for _ in range(13):
            room.update(.1, 0, 0)
        self.assertTrue(room.discovered)
        self.assertTrue(room.campaign.alarm)
        self.assertIsNotNone(room.reserve)
        self.assertEqual(room.operation_scene.kind, "missing")
        self.assertEqual(room.reserve.last_seen, (1506, 470))

    def test_retry_resumes_unfinished_stash_inspection(self):
        room = SecondRoom(target=1)
        room.close_panels()
        room.courier.walk(70)
        self.approach(room, room.original_stash)
        room.investigate()
        room.inspection_time = .5
        room.caught = True
        room.retry()
        self.assertEqual(room.inspection_time, 0)
        self.assertEqual(room.guard.state, "search")
        self.assertEqual(room.guard.last_seen, room.courier.destination)
        self.assertFalse(room.cart.loaded)
