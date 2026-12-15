"""Run from the API root. SCAPI_TEST_TCC enables the isolated x86 tests."""

import os
from pathlib import Path
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from scapi.panel_knowledge import PanelKnowledge
from scapi.stage4 import Stage4, _visible_spell_states
from scapi.visible_effects import EffectsChanged, read_visible_effects
from tools.stage5_client import Client


def state():
    return dict(epoch=4, serial=17, view_serial=17, completed_serial=17, operation=15,
                camera_x=32, camera_y=32, camera_max_x=1408, camera_max_y=1672,
                width_tiles=64, height_tiles=64, view_count=0, executed_tick=317)


def packet(rows):
    return (struct.pack('<6I', 0x31454653, 4, 17, 32, 32, len(rows))
            + b''.join(struct.pack('<5I', *row) for row in rows))


class Snapshot:
    visible_effects_address = 0x2000
    protocol_version = 27

    def __init__(self, data):
        self.data = data
        self.reader = self
        self.state = state()
        self.view = b''

    def peek(self):
        return dict(self.state)

    def read(self, address, length):
        if address == 0x5000:
            return self.view
        offset = address - self.visible_effects_address
        return self.data[offset:offset + length]


def stage(case, snapshot):
    api = Stage4.__new__(Stage4)
    api._knowledge = PanelKnowledge('visible-effects-fixture')
    case.addCleanup(api._knowledge.close)
    api._client = snapshot
    api._epoch = 4
    api._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()),
                                 profiles=lambda *_: {}, shielded=lambda _: False)
    api._request = lambda *a: {'result': 'ok', 'developer_after': snapshot.peek()}
    return api


class TestVisibleEffects(unittest.TestCase):
    def test_empty_ground_overlap_disappearance_and_unsupported(self):
        row = (1, 32, 32, 671, 407)
        snapshot = Snapshot(packet([row, row, (2, 671, 407, 671, 407)]))
        api = stage(self, snapshot)
        view = api.observe_view(unit_budget=1)
        self.assertEqual(view['units'], [])
        self.assertEqual([area['kind'] for area in view['visible_effects']],
                         ['dark_swarm', 'dark_swarm', 'psionic_storm'])
        self.assertEqual(view['visible_effects'][0], {'kind': 'dark_swarm', 'visible_bounds_px':
                         {'left': 32, 'top': 32, 'right': 671, 'bottom': 407}})
        snapshot.data = packet([])
        self.assertEqual(api.observe_view(unit_budget=1)['visible_effects'], [])
        snapshot.visible_effects_address = None
        self.assertNotIn('visible_effects', api.observe_view(unit_budget=1))

    def test_spell_bits_old_shields_and_private_fields(self):
        self.assertEqual(_visible_spell_states(0x87ffffff),
                         ['locked_down', 'irradiated', 'defensive_matrix'])
        self.assertEqual(_visible_spell_states(0x98030000), ['stasis_field', 'plagued'])
        self.assertIsNone(_visible_spell_states(0x00ffffff))
        self.assertIsNone(_visible_spell_states(0xa0000000))
        snapshot = Snapshot(packet([]))
        snapshot.state.update(view_address=0x5000, view_count=2)
        snapshot.view = b''.join(struct.pack('<Iii13IiiiI', 9, 60, 81, 3, 0, bits, 0, 0,
                                 kind, 1, 0, 0, 0, 0, 0, 1, 0, -1, -1, 0)
                                 for kind, bits in ((85, 0x80000000), (5, 0x9f000000)))
        api = stage(self, snapshot)
        api._view_attachment = lambda r: {'status': 'observed', 'terrain': {'cells': []}}
        scarab, unit = api.observe_view(unit_budget=2)['units']
        self.assertEqual(scarab['projectile'], 'scarab')
        self.assertNotIn('unlearned', scarab)
        self.assertEqual(unit['visible_states'],
                         ['locked_down', 'irradiated', 'defensive_matrix', 'stasis_field', 'plagued'])
        click = api._read_view(2, 65536, 'cp1252', api._view_attachment, for_click=True)
        self.assertEqual(click['units'], [unit])
        self.assertNotIn('visible_effects', click)

    def test_epoch_operation_camera_serial_corruption_and_clipping(self):
        row = (1, 33, 33, 80, 80)
        good = packet([row])
        for key in ('epoch', 'serial', 'completed_serial', 'view_serial', 'camera_x', 'camera_y', 'operation'):
            with self.subTest(key=key), self.assertRaises(EffectsChanged):
                read_visible_effects(Snapshot(good), dict(state(), **{key: 99}))
        for bad in ((3, 32, 32, 33, 33), (2, 31, 32, 40, 40), (2, 32, 31, 40, 40),
                    (1, 40, 32, 39, 33), (1, 32, 32, 672, 40), (1, 32, 32, 33, 408)):
            with self.subTest(row=bad), self.assertRaises(EffectsChanged):
                read_visible_effects(Snapshot(packet([row, bad])), state())
        self.assertEqual(len(read_visible_effects(Snapshot(packet([row]*2500)), state())), 2500)
        for invalid in (b'', b'!' + good[1:], good[:-1], packet([row]*2501)):
            with self.assertRaises(EffectsChanged):
                read_visible_effects(Snapshot(invalid), state())

    def test_torn_read_rejected_in_public_view(self):
        snapshot = Snapshot(packet([(1, 32, 32, 33, 33)]))
        read = snapshot.read

        def race(address, length):
            data = read(address, length)
            if address == snapshot.visible_effects_address:
                snapshot.data = packet([])
            return data

        snapshot.read = race
        self.assertEqual(stage(self, snapshot).observe_view(unit_budget=1),
                         {'status': 'rejected', 'reason': 'observation_changed_during_read'})


@unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC to x86 TinyCC')
class TestNativeEffects(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='scapi-effects-',
                                                  dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT'))
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.native = Path(__file__).resolve().parents[1] / 'native'
        self.compiler = Path(os.environ['SCAPI_TEST_TCC']).resolve(strict=True)

    def command(self, *args):
        result = subprocess.run(args, cwd=self.path, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_native_draw_list_to_python(self):
        exe = self.path / 'draw.exe'
        self.command(self.compiler, '-Wall', '-Werror', '-o', exe,
                     self.native / 'stage4_visible_effects_fixture.c', '-luser32')
        output = self.command(exe)
        self.assertEqual(output.count('PASS:'), 3)
        data = (self.path / 'areas.bin').read_bytes()
        view = stage(self, Snapshot(data)).observe_view(unit_budget=1)
        self.assertEqual(view['visible_effects'], [
            {'kind': kind, 'visible_bounds_px': {'left': 32, 'top': 64, 'right': 34, 'bottom': 65}}
            for kind in ('dark_swarm', 'psionic_storm')])

    def test_bind_real_pe_and_legacy_export_absence(self):
        client = Client.__new__(Client)
        for name, flags in (('current', []), ('diagnostic', ['-DSCAPI_VISIBLE_PHASE_CANDIDATE']),
                            ('legacy', ['-DSCAPI_VisibleEffectsV1=fixture_no_effect_export'])):
            client.dll_path = self.path / (name + '.dll')
            self.command(self.compiler, '-Wall', '-Werror', '-shared', *flags, self.native / 'stage5_bridge.c',
                         '-o', client.dll_path, '-luser32')
            raw = client.dll_path.read_bytes()
            pe = struct.unpack_from('<I', raw, 60)[0]
            size = struct.unpack_from('<I', raw, pe + 24 + 56)[0]
            client._bind_optional_tables(0x1000000, size)
            if name == 'legacy':
                self.assertIsNone(client.visible_effects_address)
            else:
                address = client.visible_effects_address
                self.assertGreater(address, 0x1000000)
                with self.assertRaisesRegex(ValueError, 'effect table outside DLL'):
                    client._bind_optional_tables(0x1000000, address - 0x1000000 + 50023)


if __name__ == '__main__':
    unittest.main()
