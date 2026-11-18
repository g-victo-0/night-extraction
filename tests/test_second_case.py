from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pico2d as p

from menu import Application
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

    def test_original_and_signature_can_escape_through_maintenance_route(self):
        app = Application(SimpleNamespace(brightness=1))
        app.selected = next(i for i, row in enumerate(app.choices()) if row[0] == "second_case")
        app.activate()
        room = app.game
        self.assertIsInstance(room, SecondRoom)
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
        for _ in range(41):
            room.update(.1, 0, 0)
        room.investigate()
        self.assertEqual(room.result, ("반출 사본 확보 · 지시자 확인 보류", "동쪽 출구"))
