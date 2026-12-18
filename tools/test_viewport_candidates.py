"""Offline coverage of the single-capture operator viewport query."""
import json
import random
import sqlite3
import unittest
from unittest.mock import Mock, patch

from scapi.fog_appearance import FogAppearanceStore, learn_visible_buildings
from scapi.minimap_display import read_minimap_display, read_viewport_candidates


def point(x, y):
    return {"x": x, "y": y}


def terrain(x, y, visible=False):
    return dict(point(x, y), explored=True, currently_visible=visible)


class ViewportCandidates(unittest.TestCase):
    def setUp(self):
        self.rgb = bytearray(640 * 480 * 3)
        self.geometry = {"status": "available",
                         "map_image": {"left": 6, "top": 348, "width": 128, "height": 128},
                         "world_pixels": {"width_px": 4096, "height_px": 4096}}
        self.camera = {"x": 0, "y": 0, "width": 640, "height": 376}
        self.viewport = {"camera": self.camera, "confirm_current": lambda: True}
        self.capture = Mock(return_value={"status": "captured", "width": 640, "height": 480,
                                          "rgb": self.rgb})

    def paint(self, x, y, w=1, h=1, color=(12, 72, 204)):
        for dy in range(h):
            start = ((y + dy + 348) * 640 + x + 6) * 3
            self.rgb[start:start + w * 3] = bytes(color) * w

    def read(self, manual=False):
        query = read_minimap_display if manual else read_viewport_candidates
        return query("current", self.geometry, capture=self.capture, viewport=self.viewport)

    def test_two_diagonal_markers_at_the_exploration_boundary(self):
        self.camera.update(x=1216, y=3328)
        self.paint(48, 108, 2, 2)
        self.paint(46, 110, 2, 2)
        self.viewport["terrain_cells"] = [
            terrain(x + dx, y + dy) for x, y in ((1536, 3456), (1472, 3520))
            for dx, dy in ((0, 0), (32, 0), (0, 32))]
        with patch("scapi.minimap_display.encode_rgb_png", side_effect=AssertionError), \
                patch("scapi.fog_appearance.encode_rgb_png", side_effect=AssertionError):
            result = self.read()
        self.capture.assert_called_once_with("current")
        self.assertEqual(result["candidate_count"], 2)
        self.assertFalse(result["candidates_truncated"])
        self.assertNotIn("raster", json.dumps(result))
        rows = result["candidates"]
        self.assertEqual([r["screen_position"] for r in rows], [point(352, 160), point(288, 224)])
        for row in rows:
            self.assertEqual(row["terrain_observation"], "unknown")
            self.assertEqual(row["type_status"], "unknown")
            self.assertNotIn("visual_match", row)
            self.assertNotIn("name", row)
        manual = self.read(manual=True)
        self.assertEqual(manual["viewport_appearance"]["candidates"], rows)
        self.assertEqual(manual["raster"]["width"], 128)
        self.assertEqual(manual["viewport_appearance"]["raster"]["width"], 640)

    def test_one_pixel_overlap_on_every_side_and_exclusive_outer_edges(self):
        self.paint(3, 3)
        for x, y, count in ((127, 127, 1), (33, 33, 1), (127, 33, 1), (33, 127, 1),
                            (128, 127, 0), (32, 33, 0), (33, 32, 0), (127, 128, 0)):
            with self.subTest(x=x, y=y):
                self.camera.update(x=x, y=y, width=64, height=64)
                result = self.read()
                self.assertEqual(result["candidate_count"], count)
                if count:
                    c = result["candidates"][0]
                    sx, sy = max(96, x), max(96, y)
                    self.assertEqual(c["visible_bounds"], dict(left=sx, top=sy, right=sx+1, bottom=sy+1))
                    self.assertEqual(c["screen_position"], point(sx-x, sy-y))
                    self.assertEqual(c["type_status"], "unknown")

    def test_dense_frame_keeps_more_than_64_and_same_center_regions(self):
        # 80 disjoint dots on camera, with many equally salient dots sorted before them.
        self.camera.update(x=1024, y=1024)
        for y in range(40):
            for x in range(32, 52, 2):
                self.paint(x, y, color=(20, 75, 210) if y % 2 else (205, 25, 35))
        automatic = self.read()
        manual = self.read(manual=True)
        self.assertEqual(manual["marker_count"], 400)
        self.assertEqual(len(manual["markers"]), 400)
        self.assertFalse(manual["markers_truncated"])
        self.assertEqual(automatic["candidate_count"], 80)
        self.assertEqual(manual["viewport_appearance"]["candidates"], automatic["candidates"])
        self.rgb[:] = bytes(len(self.rgb))
        self.paint(34, 34, 3, 3)
        self.paint(35, 35, color=(207, 10, 50))
        a, b = self.read()["candidates"]
        self.assertEqual(a["world_position"], b["world_position"])
        self.assertNotEqual(a["pixel"], b["pixel"])

    def test_separate_remembered_positions_in_one_region_and_history_only(self):
        self.paint(4, 4, 2, 2)
        self.viewport["remembered_buildings"] = [
            {"last_seen_position": point(x, 150), "name": "old", "private": "never"}
            for x in (140, 168, 440, 640)]
        rows = self.read()["candidates"]
        self.assertEqual([c["world_position"]["x"] for c in rows], [140, 168, 440])
        self.assertTrue(all(c["position_source"] == "last_seen_building" for c in rows))
        self.assertNotIn("private", json.dumps(rows))
        self.assertNotIn("name", json.dumps(rows))
        self.assertNotIn("pixel", rows[-1])

    def test_spanning_dim_palette_region_requires_a_current_palette(self):
        color = [40, 50, 60]
        self.paint(3, 3, w=10, color=color)
        self.geometry["player_colors"] = {
            "status": "observed",
            "slots": [{"player_slot": slot, "minimap_rgb": color} for slot in range(1, 13)],
            "display_overrides": {"own_units": [0, 255, 0], "resources": [0, 255, 255],
                                  "camera_outline": [255, 255, 255]}}
        self.assertEqual(self.read()["candidate_count"], 1)
        stale = read_viewport_candidates("current", self.geometry, capture=self.capture,
                                         viewport=self.viewport, confirm_player_colors=lambda: None)
        self.assertEqual(stale["candidates"], [])

    def learn(self, x, y):
        self.store = FogAppearanceStore(":memory:")
        self.addCleanup(self.store.close)
        random_pixels = random.Random(709).randbytes(48 * 48 * 3)
        for j in range(48):
            i = ((y - 24 + j) * 640 + x - 24) * 3
            self.rgb[i:i+144] = random_pixels[j*144:(j+1)*144]
        self.viewport.update(appearance_store=self.store, allowed_names={"known"},
                             visible_buildings=[dict(name="known", appearance_token="token",
                                                     position=point(x, y))],
                             terrain_cells=[terrain(x // 32 * 32, y // 32 * 32, True)])
        self.assertEqual(learn_visible_buildings(self.rgb, 640, 480, self.viewport), [("token", "known")])
        self.viewport["visible_buildings"] = []

    def test_historical_center_match_and_rejection_of_ambiguous_or_unapproved_names(self):
        self.paint(4, 4, 2, 2)
        self.learn(160, 160)
        self.viewport["terrain_cells"] = [terrain(160, 160)]
        self.assertEqual(self.read()["candidates"][0]["visual_match"]["name"], "known")
        self.viewport["allowed_names"] = set()
        self.assertEqual(self.read()["candidates"][0]["type_status"], "unknown")
        self.viewport["allowed_names"] = {"known", "other"}
        self.store.remember([("other-token", "other", self.store.samples()[0][2])])
        self.assertNotIn("visual_match", self.read()["candidates"][0])

    def test_match_explored_part_when_center_unknown_but_never_in_black_or_unknown_only(self):
        self.paint(4, 4, 4, 4)
        self.learn(144, 144)
        self.viewport["terrain_cells"] = [terrain(128, 128)]
        with patch.object(self.store, "remember", side_effect=AssertionError):
            c = self.read()["candidates"][0]
        self.assertEqual(c["terrain_observation"], "unknown")
        self.assertEqual(c["type_status"], "visual_match")
        self.assertEqual(c["matched_screen_position"], point(144, 144))
        self.assertEqual(c["visual_match"]["name"], "known")
        self.assertEqual(self.read(manual=True)["viewport_appearance"]["candidates"], [c])
        self.viewport["terrain_cells"] = []
        self.assertNotIn("visual_match", self.read()["candidates"][0])
        self.viewport["terrain_cells"] = [terrain(128, 128)]
        self.rgb[:640*316*3] = bytes(640*316*3)
        self.assertNotIn("visual_match", self.read()["candidates"][0])

    def test_failed_or_changed_capture_and_unavailable_store(self):
        self.paint(3, 3)
        self.viewport["confirm_current"] = Mock(side_effect=[True, False])
        self.assertEqual(self.read()["reason"], "viewport_changed_during_read")
        self.viewport["confirm_current"] = lambda: True
        self.viewport["appearance_store"] = Mock()
        self.viewport["appearance_store"].samples.side_effect = sqlite3.OperationalError()
        result = self.read()
        self.assertEqual(result["appearance_store_status"], "unavailable")
        self.assertEqual(result["candidate_count"], 1)
        self.capture.side_effect = OSError("closed")
        self.assertEqual(self.read()["reason"], "game_frame_unavailable")
        self.capture.side_effect = None
        self.capture.return_value["rgb"] = b""
        self.assertEqual(self.read()["reason"], "logical_frame_unavailable")
        self.capture.return_value["rgb"] = self.rgb
        self.geometry.pop("world_pixels")
        self.assertEqual(self.read()["reason"], "minimap_world_scale_unavailable")
        self.assertEqual(self.read(manual=True)["status"], "observed")
        self.viewport.pop("confirm_current")
        self.capture.reset_mock()
        self.assertEqual(self.read()["status"], "unavailable")
        self.capture.assert_not_called()

    def test_empty_markers_and_mutation_of_the_camera_during_capture(self):
        empty = self.read()
        self.assertEqual(empty["status"], "observed")
        self.assertEqual(empty["candidates"], [])

        def move(_):
            self.camera["x"] += 32
            return self.capture.return_value

        self.capture.side_effect = move
        self.assertEqual(self.read()["reason"], "viewport_changed_during_read")

    def test_auto_query_does_not_learn_even_an_authorized_visible_building(self):
        self.paint(4, 4, 2, 2)
        self.learn(160, 160)
        self.viewport["visible_buildings"] = [
            dict(name="known", appearance_token="second", position=point(160, 160))]
        with patch.object(self.store, "remember", side_effect=AssertionError):
            row = self.read()["candidates"][0]
        self.assertEqual(row["terrain_observation"], "currently_visible")
        self.assertNotIn("visual_match", row)
        self.assertEqual(len(self.store.samples()), 1)
        self.read(manual=True)
        self.assertEqual(len(self.store.samples()), 2)
