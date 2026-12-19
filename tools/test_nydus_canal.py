"""Read synthetic x86 census rows with the public API. No game is started."""
from contextlib import closing
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from scapi.panel_knowledge import PanelKnowledge
from scapi.stage5 import Stage5, State


@unittest.skipUnless(os.environ.get("SCAPI_TEST_TCC"), "set SCAPI_TEST_TCC to x86 TinyCC")
class TestNydusCanal(unittest.TestCase):
    def test_own_pairs_are_mutual_and_local_to_a_single_census(self):
        source = Path(__file__).resolve().parents[1] / "native/nydus_canal_fixture.c"
        folder = Path(self.enterContext(TemporaryDirectory(dir=os.environ.get("SCAPI_NATIVE_TEST_ROOT"))))
        exe = folder / "nydus.exe"
        subprocess.run([os.environ["SCAPI_TEST_TCC"], "-Wall", "-Werror", source, "-o", exe, "-luser32"],
                       cwd=folder, check=True, timeout=30)
        subprocess.run([exe], cwd=folder, check=True, timeout=15, capture_output=True)
        api = Stage5.__new__(Stage5)
        api._epoch = 8
        api._knowledge = self.enterContext(closing(PanelKnowledge("canal-sample")))
        api._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()),
                                     profiles=lambda *_: {}, shielded=lambda _: False)
        state = dict(game_base=0x400000, epoch=8, serial=7, completed_serial=7, state=3,
                     own_address=0x2000000, own_serial=12, width_tiles=128, height_tiles=128,
                     executed_tick=100)
        api._request = lambda *_: {"result": "ok", "serial": 7}

        def read(address, size):
            if address == api._client.address + State.own_serial.offset:
                return struct.pack("<I", state["own_serial"])
            if address == state["own_address"]:
                self.assertEqual(size, len(raw))
                return raw
            if address in (0x1000 + 134, 0x1000 + 111):
                return (b"Nydus Canal" if address == 0x1000 + 134 else b"Barracks").ljust(size, b"\0")
            if address in (0x6af898 + 134*8, 0x6af898 + 111*8):
                return struct.pack("<4h", 32, 32, 31, 31)
            raise AssertionError((address, size))

        api._client = SimpleNamespace(protocol_version=27, address=0x1000000,
                                      peek=state.copy, reader=SimpleNamespace(read=read))
        raw = b""

        def roster(data):
            nonlocal raw
            raw = data
            state["own_count"], remainder = divmod(len(raw), 68)
            self.assertEqual(remainder, 0)
            state["executed_tick"] += 200
            return api.own_units(unit_budget=1700, text_budget_bytes=65536, encoding="cp1252")["units"]

        def check(name, pairs):
            rows = roster((folder / (name + ".bin")).read_bytes())
            links = {a: b for x, y in pairs for a, b in ((x, y), (y, x))}
            for i, row in enumerate(rows):
                if row["name"] != "Nydus Canal":
                    self.assertNotIn("nydus_peer", row)
                    continue
                expected = rows[links[i]]["entity_token"] if i in links else None
                self.assertEqual(row["nydus_peer"], expected, (name, i))
            return rows

        linked = check("linked", [(0, 3), (1, 2)])
        self.assertEqual(len(linked), 6)
        old = bytearray(raw)
        for offset in range(24, len(old), 68):
            struct.pack_into("<I", old, offset, 0)
        self.assertTrue(all("nydus_peer" not in row for row in roster(old)))
        for label in ("growing", "one_way", "invalid", "foreign", "gone", "rebuild"):
            rows = check(label, [(1, 2)])
        self.assertEqual(rows[3]["position"], linked[3]["position"])
        self.assertNotEqual(rows[3]["entity_token"], linked[3]["entity_token"])
        check("relink", [(1, 2), (3, 4)])
        check("rewire", [(0, 1), (2, 4)])
        self.assertEqual(len(check("full", [(i, 1699-i) for i in range(850)])), 1700)
