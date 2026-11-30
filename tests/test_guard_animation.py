import unittest
import json
from pathlib import Path
import struct
from unittest.mock import patch

from game import Game


class GuardAnimationTests(unittest.TestCase):
    def setUp(self):
        images = patch("pico2d.load_image")
        fonts = patch("pico2d.load_font")
        self.addCleanup(images.stop)
        self.addCleanup(fonts.stop)
        images.start().return_value.configure_mock(w=345, h=144)
        fonts.start()
        self.game = Game(seed=7)
        self.game.reporter.hidden = True

    def test_actual_movement_uses_eight_frames_in_each_direction(self):
        guard = self.game.guard
        paths = {"right": ((700, 700), (950, 700)), "left": ((950, 700), (700, 700)),
                 "up": ((640, 390), (640, 570)), "down": ((640, 570), (640, 390))}
        for direction, (start, end) in paths.items():
            guard.x, guard.y = start
            guard.direction = direction
            guard.distance = guard.gait_origin = 0
            guard.path, guard.path_goal = [], None
            frames = set()
            for _ in range(65):
                guard.move_to(end, 95, 0.02)
                self.assertFalse(self.game.room.blocks(guard.x, guard.y))
                key = guard.sprite_key()
                self.assertIn(f"walk.{direction}.", key)
                frames.add(int(key.rsplit(".", 1)[1]))
            self.assertEqual(frames, set(range(8)), direction)

    def test_delay_and_suspicion_use_idle_instead_of_frozen_walking_pose(self):
        guard = self.game.guard
        guard.x, guard.y, guard.direction = 700, 700, "right"
        guard.moving, guard.distance, guard.delay = True, 23, 1
        guard.update(0.02, self.game.reporter, self.game.room)
        self.assertEqual(guard.sprite_key(), "sight_guard.idle.right.0")
        guard.delay = 0
        self.game.reporter.hidden = False
        self.game.reporter.x, self.game.reporter.y = 900, 700
        guard.update(0.02, self.game.reporter, self.game.room)
        self.assertGreater(guard.suspicion, 0)
        self.assertEqual(guard.sprite_key(), "sight_guard.idle.right.0")

    def test_flashlight_turns_a_patrolling_guard_before_regular_detection(self):
        game = self.game
        guard = game.guard
        game.reporter.hidden = False
        game.reporter.x, game.reporter.y, game.reporter.direction = 700, 700, "right"
        guard.x, guard.y, guard.direction = 950, 700, "right"
        guard.delay = 0
        game.flashlight_on = True
        for _ in range(3):
            game.update(.05, 0, 0)
        self.assertEqual(guard.direction, "left")
        self.assertFalse(guard.moving)
        self.assertGreater(guard.light_look, 0)
        self.assertEqual(guard.state, "patrol")
        for _ in range(22):
            game.update(.05, 0, 0)
        self.assertEqual(guard.state, "chase")

    def test_flashlight_does_not_alert_guard_through_a_bookshelf(self):
        guard = self.game.guard
        self.game.reporter.hidden = False
        self.game.reporter.x, self.game.reporter.y = 430, 500
        self.game.reporter.direction = "up"
        guard.x, guard.y = 430, 680
        self.assertFalse(self.game.room.line_clear((430, 500), (430, 680)))
        guard.notice_flashlight(.2, self.game.reporter, self.game.room, True)
        self.assertEqual(guard.light_look, 0)

    def test_cadence_depends_on_distance_not_number_of_updates(self):
        guard = self.game.guard
        results = []
        for timestep, count in [(0.01, 80), (0.04, 20)]:
            guard.x, guard.y, guard.direction = 700, 700, "right"
            guard.distance = guard.gait_origin = 0
            guard.path, guard.path_goal = [], None
            for _ in range(count):
                guard.move_to((1000, 700), 95, timestep)
            results.append((guard.distance, guard.sprite_key()))
        self.assertAlmostEqual(results[0][0], results[1][0])
        self.assertEqual(results[0][1], results[1][1])

    def test_downward_stride_covers_more_ground_and_passes_between_contacts(self):
        guard = self.game.guard
        guard.moving = True
        guard.distance = 10
        guard.direction = "right"
        self.assertTrue(guard.sprite_key().endswith(".1"))
        guard.direction = "down"
        self.assertTrue(guard.sprite_key().endswith(".0"))
        frames = guard.atlas["frames"]
        idle = frames["sight_guard.idle.down.0"]["rect"]
        for distance in (42, 98):
            guard.distance = distance
            self.assertEqual(frames[guard.sprite_key()]["rect"], idle)

    def test_small_diagonal_corrections_do_not_flip_facing_each_frame(self):
        guard = self.game.guard
        guard.direction = "right"
        for dx, dy in [(10, 11), (11, 10), (10, 10.5), (10.5, 10)]:
            guard.face_motion(dx, dy)
            self.assertEqual(guard.direction, "up-right")
        guard.face_motion(2, 10)
        self.assertEqual(guard.direction, "up")
        guard.face_motion(-10, 1)
        self.assertEqual(guard.direction, "left")

    def test_atlas_rectangles_and_frame_keys_match_exported_png(self):
        assets = Path(__file__).resolve().parents[1] / "assets/sprites"
        atlas = json.loads((assets / "sight-guard-motion-8way.json").read_text(encoding="utf-8"))
        header = (assets / atlas["image"]).read_bytes()[:24]
        self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", header[16:24])
        self.assertEqual([width, height], atlas["size"])
        self.assertEqual(len(atlas["frames"]), 72)
        for direction in ("down", "left", "right", "up", "down-left", "down-right", "up-left", "up-right"):
            expected = [f"sight_guard.idle.{direction}.0"]
            expected += [f"sight_guard.walk.{direction}.{frame}" for frame in range(8)]
            for key in expected:
                frame = atlas["frames"][key]
                x, y, w, h = frame["rect"]
                self.assertTrue(0 <= x < x + w <= width)
                self.assertTrue(0 <= y < y + h <= height)
                self.assertEqual(frame["pivot"], [80, 144])

    def test_searching_near_last_position_stands_still_while_looking_around(self):
        guard = self.game.guard
        guard.x, guard.y, guard.direction = 700, 700, "right"
        guard.delay, guard.state, guard.last_seen = 0, "search", (710, 700)
        for _ in range(20):
            guard.update(0.02, self.game.reporter, self.game.room)
            self.assertEqual((guard.x, guard.y), (700, 700))
            self.assertIn(".idle.", guard.sprite_key())
        self.assertGreater(guard.search_time, 0)


if __name__ == "__main__":
    unittest.main()
