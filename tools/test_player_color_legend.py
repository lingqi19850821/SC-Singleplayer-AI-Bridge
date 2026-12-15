"""Offline public API checks for the slot legend, without running StarCraft."""

import unittest
from types import SimpleNamespace

from scapi.automatic_information import AutomaticInformation
from scapi.player_slots import project_player_color_legend, read_player_colors
from tools.test_player_slots import color_fixture, geometry


class PlayerColorLegendTests(unittest.TestCase):
    def test_conventional_names_describe_current_colors_after_slot_swap(self):
        base, fixture = color_fixture()

        def read_color_map(swap):
            def read(address, size):
                data = bytearray(fixture.read(address, size))
                table = address - base + 0x400000
                if table == 0x501B3E and swap:
                    data[0], data[2] = data[2], data[0]
                if table in (0x63C688, 0x6B35F0):
                    for index, color in ((18, [220, 25, 25]), (19, [173, 216, 230])):
                        data[index*4:index*4+3] = bytes(color)
                return data

            return read_player_colors(SimpleNamespace(read=read), base)

        for swap, expected in ((False, ("red", "light_blue")), (True, ("light_blue", "red"))):
            with self.subTest(swap=swap):
                legend = read_color_map(swap)
                first, own, third = legend["slots"][:3]
                self.assertEqual([first["player_slot"], own["player_slot"], third["player_slot"]], [1, 2, 3])
                self.assertEqual((first["map_color_name"], third["map_color_name"]), expected)
                self.assertEqual((first["minimap_color_name"], third["minimap_color_name"]), expected)
                self.assertEqual(own["minimap_color_name"], "green")
                self.assertNotEqual(own["map_rgb"], own["minimap_rgb"])
                self.assertIn("light blue", legend["display_rules"]["neutral_units"])
                # A light-blue player's row is still just a slot and its colors.
                self.assertFalse(any("neutral" in key for row in legend["slots"] for key in row))

    def test_rules_and_exact_colors_reach_operator_with_no_extra_color_reads(self):
        base, reader = color_fixture(mode=True)
        colors = read_player_colors(reader, base)
        self.assertEqual(reader.read.call_count, 8)
        records = []
        info = AutomaticInformation(SimpleNamespace(run_ref="legend", api=None), None, None)
        info._record(records, "minimap_geometry", geometry(colors))
        table = records[0]["result"]["player_colors"]
        self.assertEqual(table["slots"], colors["slots"])
        self.assertEqual(table["display_rules"], colors["display_rules"])
        self.assertEqual(set(table["display_rules"]), {"own_units", "neutral_units", "other_players"})
        for part in ("light blue", "defeated", "abandoned Terran add-ons"):
            self.assertIn(part, table["display_rules"]["neutral_units"])
        self.assertIn("regardless of their player slot", table["display_rules"]["own_units"])
        self.assertNotIn("display_overrides", table)
        self.assertEqual(table["mode"], "relation_colors")
        self.assertEqual([row["player_slot"] for row in table["slots"]], list(range(1, 13)))

    def test_missing_table_neither_borrows_an_old_slot_color_nor_guesses_an_owner(self):
        base, reader = color_fixture()
        first = read_player_colors(reader, base)
        first["display_rules"]["neutral_units"] = "changed by a consumer"
        current = read_player_colors(reader, base)
        self.assertIn("light blue", current["display_rules"]["neutral_units"])
        unavailable = read_player_colors(reader, None)
        self.assertEqual(unavailable["status"], "unavailable")
        self.assertNotIn("slots", unavailable)
        self.assertNotIn("slots", project_player_color_legend(geometry(unavailable))["player_colors"])


if __name__ == "__main__":
    unittest.main()
