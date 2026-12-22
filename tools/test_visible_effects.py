"""Run from the API root. SCAPI_TEST_TCC enables the isolated x86 tests."""

import os
from pathlib import Path
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from scapi.panel_knowledge import PanelKnowledge
from scapi.panel_rules import PanelRules
from scapi.stage4 import Stage4, _visible_spell_states
from scapi.stage5 import Stage5
from scapi.terrain import TERRAIN_MAGIC
from scapi.visible_effects import EffectsChanged, read_ground_remains, read_visible_effects
from tools.stage5_client import Client


def state():
    return dict(epoch=4, serial=17, view_serial=17, completed_serial=17, operation=15,
                camera_x=32, camera_y=32, camera_max_x=1408, camera_max_y=1672,
                width_tiles=64, height_tiles=64, view_count=0, executed_tick=317,
                state=3, raw_counter=42, tile_pointer=101, selection_generation=1, target_serial=1,
                terrain_serial=2, terrain_bytes=104, terrain_address=0x30000)


def packet(rows):
    return (struct.pack('<6I', 0x31454653, 4, 17, 32, 32, len(rows))
            + b''.join(struct.pack('<5I', *row) for row in rows))


def ground_packet(rows):
    return (struct.pack('<6I', 0x31524753, 4, 17, 32, 32, len(rows))
            + b''.join(struct.pack('<3I', *row) for row in rows))


class Snapshot:
    visible_effects_address = 0x2000
    protocol_version = 27

    def __init__(self, data, ground=None):
        self.data = data
        if ground is not None:
            self.ground_remains_address = 0x20000
            self.ground = ground
        self.reader = self
        self.state = state()
        self.view = b''

    def peek(self):
        return dict(self.state)

    def read(self, address, length):
        if address == self.state['terrain_address']:
            return (struct.pack('<17I', TERRAIN_MAGIC, 4, 104, 4, 42, 32, 32, 640, 376,
                                1, 1, 1, 1, 317, 0, 0, 0)
                    + struct.pack('<9I', 1, 1, 128, 0, 0, 0, 0, 0, 0))
        if address == 0x5000:
            return self.view
        if address in (0x20000, 0x20018):
            offset = address - self.ground_remains_address
            return self.ground[offset:offset + length]
        offset = address - self.visible_effects_address
        return self.data[offset:offset + length]


def stage(case, snapshot, cls=Stage4):
    api = cls.__new__(cls)
    api._knowledge = PanelKnowledge('visible-effects-fixture')
    case.addCleanup(api._knowledge.close)
    api._client = snapshot
    api._epoch = 4
    api._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()),
                                 profiles=lambda *_: {}, shielded=lambda _: False)
    api._request = lambda *a: {'result': 'ok', 'serial': snapshot.state['serial'], 'developer_after': snapshot.peek()}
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
        for bad in ((4, 32, 32, 33, 33), (3, 32, 32, 33, 408), (2, 31, 32, 40, 40), (2, 32, 31, 40, 40),
                    (1, 40, 32, 39, 33), (1, 32, 32, 672, 40), (1, 32, 32, 33, 408)):
            with self.subTest(row=bad), self.assertRaises(EffectsChanged):
                read_visible_effects(Snapshot(packet([row, bad])), state())
        self.assertEqual(len(read_visible_effects(Snapshot(packet([row]*2500)), state())), 2500)
        for invalid in (b'', b'!' + good[1:], good[:-1], packet([row]*2501)):
            with self.assertRaises(EffectsChanged):
                read_visible_effects(Snapshot(invalid), state())

    def test_recall_is_a_snapshot_only_and_requires_current_camera_and_epoch(self):
        row = (3, 671, 407, 671, 407)
        snapshot = Snapshot(packet([row] * 2500))
        api = stage(self, snapshot, Stage5)
        effects = api._observe_units(unit_budget=1)['visible_effects']
        self.assertEqual(len(effects), 2500)
        self.assertEqual(effects[-1], {'kind': 'recall', 'visible_bounds_px':
                         {'left': 671, 'top': 407, 'right': 671, 'bottom': 407}})
        for key in ('epoch', 'serial', 'completed_serial', 'view_serial', 'camera_x', 'camera_y', 'operation'):
            with self.subTest(key=key), self.assertRaises(EffectsChanged):
                read_visible_effects(snapshot, dict(state(), **{key: 99}))
        snapshot.data = packet([row] * 2501)
        with self.assertRaises(EffectsChanged):
            read_visible_effects(snapshot, state())
        click = api._read_viewport(1, None, 65536, 'cp1252', for_click=True)
        self.assertNotIn('visible_effects', click)
        self.assertEqual(click['units'], [])
        snapshot.data = packet([])
        self.assertEqual(api._observe_units(unit_budget=1)['visible_effects'], [])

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


class TestGroundRemains(unittest.TestCase):
    def test_current_host_and_full_view_keep_duplicates_clear_and_skip_clicks(self):
        rows = [(14, 671, 407), (11, 32, 32), (11, 32, 32), (2, 32, 32)]
        snapshot = Snapshot(packet([]), ground_packet(rows))
        snapshot.state['tile_pointer'] = 101
        api = stage(self, snapshot, Stage5)
        api._view_attachment = lambda reply, budget, *, units_only: {'status': 'observed'}
        expected = [{'kind': 'defiler', 'x': 32, 'y': 32},
                    {'kind': 'humanoid', 'x': 32, 'y': 32},
                    {'kind': 'humanoid', 'x': 32, 'y': 32},
                    {'kind': 'small_building_rubble', 'x': 671, 'y': 407}]
        view = api.observe_view(unit_budget=1)
        self.assertEqual(view['ground_remains'], expected)
        self.assertEqual(view['units'], [])
        self.assertEqual(view['visible_effects'], [])
        snapshot.ground = ground_packet(rows[::-1])
        self.assertEqual(api._observe_units(unit_budget=1)['ground_remains'], expected)
        snapshot.ground = b''
        click = api._read_viewport(1, None, 65536, 'cp1252', for_click=True)
        self.assertEqual(click['status'], 'observed')
        self.assertNotIn('ground_remains', click)
        self.assertEqual(click['units'], [])
        snapshot.ground = ground_packet([])
        self.assertEqual(api.observe_view(unit_budget=1)['ground_remains'], [])
        del snapshot.ground_remains_address
        legacy = api.observe_view(unit_budget=1)
        self.assertNotIn('ground_remains', legacy)
        self.assertEqual(legacy['visible_effects'], [])

    def test_malformed_outside_stale_and_torn_ground_rows_reject_observation(self):
        row = (11, 33, 33)
        good = ground_packet([row])
        snapshot = Snapshot(packet([]), good)
        for key in ('epoch', 'serial', 'completed_serial', 'view_serial', 'camera_x', 'camera_y', 'operation'):
            with self.subTest(key=key), self.assertRaises(EffectsChanged):
                read_ground_remains(snapshot, dict(state(), **{key: 99}))
        api = stage(self, snapshot)
        rejected = {'status': 'rejected', 'reason': 'observation_changed_during_read'}
        for bad in ((0, 32, 32), (16, 32, 32), (10, 31, 32), (3, 32, 31),
                    (3, 672, 32), (4, 32, 408), (4, 0xffffffff, 32)):
            with self.subTest(row=bad):
                snapshot.ground = ground_packet([row, bad])
                self.assertEqual(api.observe_view(unit_budget=1), rejected)
        snapshot.ground = ground_packet([row]*2500)
        self.assertEqual(len(api.observe_view(unit_budget=1)['ground_remains']), 2500)
        for invalid in (b'', packet([]), good[:-1], ground_packet([row]*2501)):
            snapshot.ground = invalid
            self.assertEqual(api.observe_view(unit_budget=1), rejected)
        snapshot.ground = good
        read = snapshot.read

        def race(address, length):
            data = read(address, length)
            if address == snapshot.ground_remains_address:
                snapshot.ground = ground_packet([])
            return data

        snapshot.read = race
        self.assertEqual(api.observe_view(unit_budget=1), rejected)
        self.assertEqual(api.observe_view(unit_budget=1)['ground_remains'], [])

    def test_allied_neutral_buildings_use_current_relocated_flags_only(self):
        snapshot = Snapshot(packet([]))
        rows = [(2, 106), (4, 106), (1, 106), (3, 106), (2, 5), (4, 5),
                (2, 110), (4, 149), (4, 157), (4, 176), (4, 177), (4, 178), (4, 188),
                (4, 115), (2, 116), (3, 117), (1, 118)]
        snapshot.state.update(view_address=0x5000, view_count=len(rows))
        snapshot.view = b''.join(struct.pack('<Iii13IiiiI', 9, 60, 81, rel, 0, 0, 0, 0,
                                 kind, 1, 0, 0, 0, 0, 0, 1, 0, -1, -1, 0)
                                 for rel, kind in rows)
        api = stage(self, snapshot)
        api._view_attachment = lambda r: {'status': 'observed', 'terrain': {'cells': []}}
        reads = []
        flags = {106: 1, 5: 0, 110: 0x2001, 149: 0x2001, 157: 0x2001}

        def read(address, size):
            self.assertEqual(size, 4)
            kind, offset = divmod(address - 0x8b0358, 4)
            self.assertEqual(offset, 0)
            reads.append(kind)
            if kind == 115:
                return b'\x01'
            if kind == 116:
                raise OSError('unavailable')
            return struct.pack('<I', flags[kind])

        api._rules.read = PanelRules(SimpleNamespace(read=read), 0x600000).read
        units = api.observe_view(unit_budget=len(rows))['units']
        self.assertEqual(reads, [106, 5, 110, 149, 157, 115, 116])
        for i, unit in enumerate(units):
            if i in (0, 1, 6, 7, 8):
                self.assertIs(unit['building'], True)
            else:
                self.assertNotIn('building', unit)
        reads.clear()
        clicked = api._read_view(len(rows), 65536, 'cp1252', api._view_attachment, for_click=True)
        self.assertFalse(any('building' in u for u in clicked['units']))
        self.assertEqual(reads, [])
        flags[106] = 0
        self.assertNotIn('building', api.observe_view(unit_budget=len(rows))['units'][0])
        snapshot.protocol_version = 26
        reads.clear()
        self.assertFalse(any('building' in u for u in api.observe_view(unit_budget=len(rows))['units']))
        self.assertEqual(reads, [])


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
        self.assertEqual(output.count('PASS:'), 5)
        snapshot = Snapshot((self.path / 'recall.bin').read_bytes())
        api = stage(self, snapshot, Stage5)
        current = api.observe_view(unit_budget=1)
        self.assertEqual(current['units'], [])
        self.assertEqual(current['visible_effects'], api._observe_units(unit_budget=1)['visible_effects'])
        self.assertEqual(current['visible_effects'], [
            {'kind': kind, 'visible_bounds_px': {'left': 32, 'top': 64, 'right': 34, 'bottom': 65}}
            for kind in ('recall', 'recall', 'psionic_storm', 'dark_swarm')])
        snapshot.data = (self.path / 'expired.bin').read_bytes()
        snapshot.state.update(serial=18, completed_serial=18, view_serial=18)
        self.assertEqual(api._observe_units(unit_budget=1)['visible_effects'], [])
        data = (self.path / 'areas.bin').read_bytes()
        view = stage(self, Snapshot(data)).observe_view(unit_budget=1)
        self.assertEqual(view['visible_effects'], [
            {'kind': kind, 'visible_bounds_px': {'left': 32, 'top': 64, 'right': 34, 'bottom': 65}}
            for kind in ('dark_swarm', 'psionic_storm')])
        snapshot = Snapshot((self.path / 'overlap.bin').read_bytes(), (self.path / 'remains.bin').read_bytes())
        view = stage(self, snapshot).observe_view(unit_budget=1)
        self.assertEqual(view['units'], [])
        self.assertEqual([row['kind'] for row in view['visible_effects']], ['psionic_storm'])
        kinds = ('broodling defiler drone egg hydralisk larva ultralisk zergling '
                 'dragoon ghost_like humanoid lurker medic').split()
        kinds += ['small_building_rubble'] * 3 + ['large_building_rubble'] * 3
        expected = [{'kind': kind, 'x': 67 + i, 'y': 64} for i, kind in enumerate(kinds)]
        expected.insert(10, dict(expected[10]))
        self.assertEqual(view['ground_remains'], expected)

    def test_bind_real_pe_and_legacy_export_absence(self):
        client = Client.__new__(Client)
        no_ground = '-DSCAPI_GroundRemainsV1=fixture_no_ground_export'
        no_effects = '-DSCAPI_VisibleEffectsV1=fixture_no_effect_export'
        for name, flags in (('current', []), ('diagnostic', ['-DSCAPI_VISIBLE_PHASE_CANDIDATE']),
                            ('effects_only', [no_ground]), ('ground_only', [no_effects]),
                            ('legacy', [no_effects, no_ground])):
            client.dll_path = self.path / (name + '.dll')
            self.command(self.compiler, '-Wall', '-Werror', '-shared', *flags, self.native / 'stage5_bridge.c',
                         '-o', client.dll_path, '-luser32')
            raw = client.dll_path.read_bytes()
            pe = struct.unpack_from('<I', raw, 60)[0]
            size = struct.unpack_from('<I', raw, pe + 24 + 56)[0]
            client._bind_optional_tables(0x1000000, size)
            if no_ground in flags:
                self.assertIsNone(client.ground_remains_address)
            else:
                ground = client.ground_remains_address
                self.assertGreater(ground, 0x1000000)
            if no_effects in flags:
                self.assertIsNone(client.visible_effects_address)
                if no_ground not in flags:
                    with self.assertRaisesRegex(ValueError, 'ground remains table outside DLL'):
                        client._bind_optional_tables(0x1000000, ground - 0x1000000 + 30023)
            else:
                address = client.visible_effects_address
                self.assertGreater(address, 0x1000000)
                with self.assertRaisesRegex(ValueError, 'effect table outside DLL'):
                    client._bind_optional_tables(0x1000000, address - 0x1000000 + 50023)


if __name__ == '__main__':
    unittest.main()
