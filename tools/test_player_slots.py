"""Offline checks for player slot projection and the current minimap color path."""

from copy import deepcopy
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from scapi.automatic_information import AutomaticInformation
from scapi.minimap_display import extract_minimap_display, read_minimap_display
from scapi.panel_knowledge import PanelKnowledge
from scapi.player_slots import public_player_slot, read_player_colors
from scapi.stage4 import Stage4


WIDTH, HEIGHT = 640, 480
MAP_RGB = (178, 62, 240)
DISPLAY_RGB = (64, 42, 96)
SHARED_RGB = (248, 140, 20)
RESOURCE_RGB = (64, 210, 233)
OWN_RGB = (32, 232, 28)
ALERT_RGB = (250, 35, 22)
MARKER_FIELDS = {"pixel", "rgb", "appearance", "pixel_bounds", "world_bounds", "pixel_count",
                 "surrounding_pixels", "surrounding_dark_pixels"}


def color_fixture(*, mode=False, attack=False, gamma=100):
    colors = bytes((18, 17, 19, 20, 20, 21, 22, 23, 24, 25, 26, 27))
    ui = bytearray(26)
    ui[17], ui[18], ui[20], ui[25] = 41, 42, 43, 44
    minimap_mode = bytes([mode, 0, 0, 0, attack, 0, 0, 0, attack])
    palette = bytearray(256 * 4)
    for index, value in {
        0: (255, 255, 255), 18: (20, 65, 165), 19: DISPLAY_RGB, 20: SHARED_RGB,
        21: RESOURCE_RGB, 22: ALERT_RGB, 41: (240, 220, 28), 42: OWN_RGB,
        43: ALERT_RGB, 44: RESOURCE_RGB,
    }.items():
        palette[index * 4:index * 4 + 3] = bytes(value)
    map_palette = bytearray(palette)
    map_palette[19 * 4:19 * 4 + 3] = bytes(MAP_RGB)
    ally_row = bytes((0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
    game_base = 0x480000
    data = {0x501B3E: colors, 0x63C688: map_palette, 0x6B35F0: palette,
            0x4F30C0: struct.pack("<I", 1), 0x65087C: minimap_mode,
            0x6B3DF0: ui, 0x50D39C + 12: ally_row, 0x4FE6C8: struct.pack("<I", gamma)}

    def read(address, size):
        value = data[address - game_base + 0x400000]
        if len(value) != size:
            raise OSError("fixture read outside the color table")
        return bytes(value)

    return game_base, SimpleNamespace(read=Mock(side_effect=read))


def geometry(player_colors):
    return {"status": "available", "map_image": {"left": 20, "top": 350, "width": 32, "height": 16},
            "world_pixels": {"width_px": 1024, "height_px": 512}, "player_colors": player_colors}


def paint(frame, x, y, width, height, color):
    for row in range(y, y + height):
        start = (row * WIDTH + x) * 3
        frame[start:start + width * 3] = bytes(color) * width


class MinimapPlayerColorTests(unittest.TestCase):
    def test_reads_actual_map_and_display_palette_with_no_unit_scan(self):
        game_base, reader = color_fixture()
        colors = read_player_colors(reader, game_base)
        self.assertEqual(colors["own_player_slot"], 2)
        self.assertEqual(colors["mode"], "player_colors")
        self.assertEqual(colors["slots"][0]["map_rgb"], [20, 65, 165])
        self.assertEqual(colors["slots"][1]["minimap_rgb"], list(OWN_RGB))
        slot = colors["slots"][2]
        self.assertEqual(slot["player_slot"], 3)
        self.assertEqual(slot["map_rgb"], list(MAP_RGB))
        self.assertEqual(slot["minimap_rgb"], list(DISPLAY_RGB))
        self.assertEqual(slot["minimap_color_source"], "player_color")
        self.assertEqual(len(colors["slots"]), 12)
        self.assertEqual(reader.read.call_count, 7)
        self.assertLess(sum(call.args[1] for call in reader.read.call_args_list), 2200)

    def test_real_geometry_entry_preserves_legacy_geometry_and_current_palette(self):
        base, reader = color_fixture()
        state = {"active": 1, "epoch": 8, "minimap_left": 20, "minimap_top": 350,
                 "minimap_width": 32, "minimap_height": 16, "minimap_scale": 32,
                 "width_tiles": 32, "height_tiles": 16, "tile_pointer": 0x540000}
        api = Stage4.__new__(Stage4)
        api._epoch = 8
        api._client = SimpleNamespace(reader=reader, peek=Mock(side_effect=lambda: state))
        api._request = lambda *_: {"result": "ok", "developer_after": state}
        legacy = api.minimap_geometry()
        self.assertNotIn("player_colors", legacy)
        state["game_base"] = base
        current = api.minimap_geometry()
        self.assertEqual(current.pop("player_colors")["own_player_slot"], 2)
        self.assertEqual(current, legacy)
        api._client.peek.side_effect = [state, {**state, "epoch": 9, "tile_pointer": 0x640000}]
        changed = api.minimap_geometry()
        self.assertEqual(changed.pop("player_colors")["reason"], "player_color_observation_changed")
        self.assertEqual(changed, legacy)

    def test_gamma_changes_display_rgb_and_keeps_configured_map_rgb(self):
        game_base, reader = color_fixture(gamma=120)
        colors = read_player_colors(reader, game_base)
        self.assertEqual(colors["slots"][2]["map_rgb"], list(MAP_RGB))
        self.assertEqual(colors["slots"][2]["minimap_rgb"], [84, 60, 116])

    def test_automatic_legend_deduplicates_flashing_overrides(self):
        game_base, reader = color_fixture()
        before = geometry(read_player_colors(reader, game_base))
        info = AutomaticInformation(SimpleNamespace(run_ref="slot-fixture", api=None), None, None)
        records = []
        info._record(records, "minimap_geometry", before)
        self.assertEqual(records[0]["source"], "minimap_geometry")
        self.assertEqual(records[0]["result"]["player_colors"]["own_player_slot"], 2)
        self.assertNotIn("display_overrides", records[0]["result"]["player_colors"])
        self.assertIn("display_overrides", before["player_colors"])
        after = deepcopy(before)
        after["player_colors"]["display_overrides"]["own_attack_alert"] = list(ALERT_RGB)
        records = []
        info._record(records, "minimap_geometry", after)
        self.assertEqual(records, [])

    def test_markers_are_only_pixel_regions_even_for_shared_and_override_colors(self):
        game_base, reader = color_fixture(attack=True)
        player_colors = read_player_colors(reader, game_base)
        frame = bytearray(WIDTH * HEIGHT * 3)
        paint(frame, 20, 350, 32, 16, (75, 75, 75))
        for x, color in enumerate((DISPLAY_RGB, SHARED_RGB, RESOURCE_RGB, OWN_RGB, ALERT_RGB), 0):
            paint(frame, 22 + 5 * x, 354, 2, 2, color)
        paint(frame, 47, 354, 2, 2, (62, 42, 96))
        result = extract_minimap_display(frame, WIDTH, HEIGHT, geometry(player_colors))
        marks = {tuple(row["rgb"]): row for row in result["markers"]}
        self.assertEqual(set(marks), {DISPLAY_RGB, SHARED_RGB, RESOURCE_RGB, OWN_RGB, ALERT_RGB})
        self.assertEqual(result["marker_count"], 5)
        self.assertFalse(result["markers_truncated"])
        self.assertEqual(result["player_colors"], player_colors)
        for row in marks.values():
            self.assertEqual(set(row), MARKER_FIELDS)
        self.assertEqual(marks[DISPLAY_RGB], {
            "pixel": {"x": 23, "y": 355}, "rgb": list(DISPLAY_RGB), "appearance": "palette_color_region",
            "pixel_bounds": {"left": 22, "top": 354, "right": 24, "bottom": 356},
            "world_bounds": {"left": 64, "top": 128, "right": 128, "bottom": 192},
            "pixel_count": 4, "surrounding_pixels": 32, "surrounding_dark_pixels": 0,
        })

    def test_relation_mode_maps_by_rendered_relation_and_does_not_force_one_slot(self):
        game_base, reader = color_fixture(mode=True)
        player_colors = read_player_colors(reader, game_base)
        self.assertEqual(player_colors["mode"], "relation_colors")
        self.assertEqual(player_colors["slots"][2]["map_rgb"], list(MAP_RGB))
        self.assertEqual(player_colors["slots"][2]["minimap_rgb"], list(ALERT_RGB))
        frame = bytearray(WIDTH * HEIGHT * 3)
        paint(frame, 27, 354, 2, 2, ALERT_RGB)
        result = extract_minimap_display(frame, WIDTH, HEIGHT, geometry(player_colors))
        self.assertEqual(result["player_colors"], player_colors)
        self.assertEqual(result["markers"][0]["rgb"], list(ALERT_RGB))
        self.assertEqual(set(result["markers"][0]), MARKER_FIELDS)

    def test_unreadable_or_changed_palette_keeps_raster_and_drops_legend(self):
        game_base, reader = color_fixture()
        player_colors = read_player_colors(reader, game_base)
        reader.read.side_effect = OSError("former target exited")
        self.assertEqual(read_player_colors(reader, game_base)["status"], "unavailable")
        frame = bytearray(WIDTH * HEIGHT * 3)
        paint(frame, 20, 350, 32, 16, (75, 75, 75))
        paint(frame, 27, 354, 2, 2, DISPLAY_RGB)
        paint(frame, 36, 354, 2, 2, ALERT_RGB)
        sample = {"status": "captured", "width": WIDTH, "height": HEIGHT, "rgb": frame}
        palette_after = deepcopy(player_colors)
        palette_after["slots"][2]["minimap_rgb"] = [55, 66, 77]
        observed = read_minimap_display({}, geometry(player_colors), capture=lambda _: sample,
            confirm_player_colors=lambda: player_colors)
        changed = read_minimap_display({}, geometry(player_colors), capture=lambda _: sample,
            confirm_player_colors=lambda: palette_after)
        unreadable = read_minimap_display({}, geometry(player_colors), capture=lambda _: sample,
            confirm_player_colors=Mock(side_effect=OSError("former target exited")))
        self.assertEqual(observed["player_colors"], player_colors)
        self.assertEqual(observed["raster"], changed["raster"])
        self.assertEqual(changed, unreadable)
        self.assertEqual(changed["player_colors"], {"status": "unavailable",
                         "reason": "player_colors_changed_during_capture"})
        self.assertEqual({tuple(row["rgb"]) for row in observed["markers"]}, {DISPLAY_RGB, ALERT_RGB})
        self.assertEqual([row["rgb"] for row in changed["markers"]], [list(ALERT_RGB)])
        self.assertEqual(set(changed["markers"][0]), MARKER_FIELDS)


class VisiblePlayerSlotTests(unittest.TestCase):
    def test_legal_view_and_automatic_replace_patch_use_owner_slot(self):
        stage = Stage4.__new__(Stage4)
        stage._epoch = 8
        stage._pid = 11
        stage._creation = 12
        stage._knowledge = PanelKnowledge("slot-fixture")
        self.addCleanup(stage._knowledge.close)
        stage._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()), profiles=lambda *_: {},
                                       shielded=lambda _: False)
        stage._reused_weapons = lambda _: ({}, [])
        stage._view_stamp = {"epoch": stage._epoch, "view_count": 1, "view_address": 0x1000000,
                             "camera_x": 0, "camera_y": 0, "view_serial": 3, "completed_serial": 3,
                             "executed_tick": 101}

        def memory(owner):
            return struct.pack("<Iii13Ii", 6, 32, 64, 3, 0, 0, 0, 0, 0, owner, 0, 0, 0, 0, 0, 0, 0)

        reader = SimpleNamespace(read=Mock(return_value=memory(2)))
        stage._client = SimpleNamespace(reader=reader, peek=lambda: stage._view_stamp)
        stage._request = lambda *_: {"result": "ok", "developer_after": stage._view_stamp}
        info = AutomaticInformation(SimpleNamespace(run_ref="slot-fixture", api=stage), None, None)
        first = stage.observe_view(unit_budget=1)
        self.assertEqual(first["units"][0]["player_slot"], 3)
        self.assertIn("owner_token", first["units"][0])
        records = []
        info._record(records, "observe_view", first)
        wire = next(record for record in records if record["source"] == "observe_view")
        self.assertEqual(wire["update"], "replace")
        self.assertEqual(wire["result"]["units"][0]["player_slot"], 3)
        reader.read.return_value = memory(11)
        records = []
        info._record(records, "observe_view", stage.observe_view(unit_budget=1))
        wire = next(record for record in records if record["source"] == "observe_view")
        self.assertEqual(wire["update"], "patch")
        self.assertEqual(wire["result"]["set"]["/units/0/player_slot"], 12)
        self.assertEqual(public_player_slot(0), 1)
        for invalid in (True, -1, 12, None, "1"):
            self.assertIsNone(public_player_slot(invalid))
