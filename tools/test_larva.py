"""Offline brood counts and GUI actions. No installed game or live bridge.

SCAPI_TEST_TCC enables the x86 fixture. Set SCAPI_NATIVE_TEST_ROOT to a
writable scratch directory when Windows TEMP disallows compiler output.
"""

import os
from pathlib import Path
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scapi.actions import SelectionTicket
from scapi.automatic_information import AutomaticInformation
from scapi.larva import BroodChanged, read_broods
from scapi.panel_knowledge import PanelKnowledge
from scapi.player_runtime import ReadyRuntime
from scapi.stage5 import ButtonTicket, Stage5, State
from scapi.terrain import TERRAIN_MAGIC
from tools.stage5_client import Client


class TestBroods(unittest.TestCase):
    def setUp(self):
        api = self.api = Stage5.__new__(Stage5)
        api._pid, api._creation, api._epoch = 9, 134389552027987843, 8
        api._knowledge = PanelKnowledge('larva-fixture')
        self.addCleanup(api._knowledge.close)
        api._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()),
                                     profiles=lambda *_: {}, shielded=lambda _: False)
        self.state = dict(game_base=0x400000, epoch=8, active=1, completed_serial=7, serial=7,
                          state=3, operation=15, view_serial=7, view_address=0x800000, view_count=6,
                          width_tiles=96, height_tiles=96, executed_tick=99, raw_counter=27,
                          camera_x=0, camera_y=0, camera_max_x=2432, camera_max_y=2672,
                          terrain_bytes=104, terrain_address=0x810000, terrain_serial=2,
                          tile_pointer=1, target_serial=4, selection_generation=3, selection_count=1,
                          own_serial=6, own_address=0x900000, own_count=3, command_phase=0,
                          command_generation=5, command_address=0x860000, command_sample_serial=2,
                          cargo_count=0, queue_count=0, queue_serial=3, cargo_serial=9)
        api._client = SimpleNamespace(protocol_version=27, address=0x1000000, larva_address=0x820000,
                                      peek=self.state.copy, reader=SimpleNamespace(read=self.read))
        self.rows = [(131, 1), (132, 1), (133, 1), (35, 1), (131, 3), (7, 1)]
        self.counts = [(1, 0), (3, 3), (2, 1)]
        self.epoch, self.x, self.actions, self.outcome = 8, 20, [], 'ok'
        self.burrowed, self.handler, self.category = False, 0x47adf0, 1
        api._request = self.request
        self.runtime = ReadyRuntime.__new__(ReadyRuntime)
        self.runtime.api, self.runtime.buttons, self.runtime._ready = api, {}, lambda: True

    def request(self, op, x, y, epoch, selection=None, **kw):
        self.actions.append((op, x, y))
        self.assertEqual(epoch, 8)
        result = 'ok' if op == 'observe-view' else self.outcome
        if result is None:
            return None
        return dict(operation=op, result=result, serial=7, developer_after=self.state.copy())

    def read(self, address, size):
        if address == 0x800000:
            return b''.join(struct.pack('<Iii13IiiiI', 7, x, 10, relation, 0, 0, 0, index << 5,
                                        kind, 1, 0, 0, 0, 0, 0, 17 if index == 1 else 1, 0, x, 10, 0)
                            for index, (kind, relation) in enumerate(self.rows, 1)
                            for x in [self.x if kind == 35 else 10])
        if address == 0x810000:
            return (struct.pack('<17I', TERRAIN_MAGIC, 4, 104, 8, 27, 0, 0, 640, 400, 3, 4, 1, 1, 99, 0, 0, 0)
                    + struct.pack('<9I', 0, 0, 128, 0, 0, 0, 0, 0, 0))
        if address == 0x820000:
            return struct.pack('<5I', 0x31564C53, self.epoch, 7, 15, len(self.counts))
        if address == 0x820014:
            return b''.join(struct.pack('<2I', *row) for row in self.counts)
        if 0x6af898 <= address < 0x6af898 + 228 * 8:
            return struct.pack('<4h', 5, 5, 5, 5)
        if address == 0x830000:
            return struct.pack('<5I', 0x31564853, 8, 7, 15, 1)
        if address == 0x830014:
            return struct.pack('<IIiiI', 6, 4, 60, 70, 0)
        if address == 0x1000000 + State.own_serial.offset:
            return struct.pack('<I', 6)
        if address == 0x900000:
            return b''.join(struct.pack('<IIii13I', i, k, 80, 80, 2, 0x2000+k,
                                        0x80000000 if k == 7 else 0, *([0]*9), i)
                            for i, k in enumerate([73, 7, 35], 1))
        if address == 0x900000 + 1700*68 + 8:
            return struct.pack('<II', 215, 0x2080)
        if 0x2000 <= address < 0x2100:
            self.assertNotEqual(address, 0x2000 + 73)
            return str(address - 0x2000).encode().ljust(size, b'\0')
        if address == 0x1000000 + State.command_sample_serial.offset:
            return struct.pack('<I', 2)
        if address == 0x860000:
            return struct.pack('<8I', 1, 1, self.handler, 41, 0x2120, self.category, 0, 0).ljust(size, b'\0')
        if address == 0x68c9bc:
            return struct.pack('<H', 229)
        if address == 0x2120:
            return b'Morph'.ljust(size, b'\0')
        if address == 0x684940:
            return b''.join(struct.pack('<I', 0x5b2e68 + i*0x148)
                            for i in range(self.state['selection_count'])).ljust(size, b'\0')
        if address == 0x4f30c0:
            return struct.pack('<I', 1)
        if address in (0x5b2e68 + 0xdc, 0x5b2e68 + 0x148 + 0xdc):
            return bytes([0x10 if self.burrowed and address==0x5b2e68 + 0xdc else 0])
        if address in (0x5b2e68, 0x5b2e68 + 0x148):
            row = bytearray(size)
            row[0x4c], row[0x64], row[0xa5] = 1, 35 if self.state['selection_count']==1 else 41, 8
            return bytes(row)
        raise AssertionError((hex(address), size))

    def token(self, index):
        return self.api._knowledge.token('entity', f'lifetime:{index}')

    def test_counts_never_reveal_larva_positions_and_deltas_do_not_track_crawling(self):
        view = self.api.observe_view(unit_budget=6)
        a, b, c, child, enemy, worker = view['units']
        self.assertEqual([unit['larva_count'] for unit in (a, b, c)], [0, 1, 3])
        self.assertEqual(a['building_appearance']['construction_stage'], 'in_progress')
        self.assertNotIn('larva_count', enemy)
        self.assertFalse(set(child) & {'position', 'observed_point', 'tile_position', 'terrain_sample_position'})
        info = AutomaticInformation(SimpleNamespace(run_ref='demo', api=self.api), None, None)
        info._record([], 'observe_view', view)
        self.x += 8
        changes = []
        info._record(changes, 'observe_view', self.api._observe_units(unit_budget=6), units_only=True)
        self.assertEqual(changes, [])
        self.counts[0] = (1, 1)
        info._record(changes, 'observe_view', self.api._observe_units(unit_budget=6), units_only=True)
        self.assertEqual(changes[-1]['result']['set']['/units/'+self.token(1)+'/larva_count'], 1)
        self.counts = []
        self.assertNotIn('larva_count', self.api.observe_view(unit_budget=6)['units'][0])

    def test_incoherent_unknown_or_foreign_count_is_never_misdelivered(self):
        for invalid in [[(1, 3), (1, 2)], [(9, 0)], [(5, 2)], [(4, 1)], [(0, 0)], [(1, 1700)]]:
            self.counts = invalid
            self.assertEqual(self.api.observe_view(unit_budget=6)['status'], 'rejected')
        self.epoch = 7
        self.counts = [(1, 1)]
        self.assertEqual(self.api.observe_view(unit_budget=6)['status'], 'rejected')
        self.assertFalse(self.api.select_at(larva_of=self.token(1))['command_sent'])
        self.assertEqual({op for op, *_ in self.actions}, {'observe-view'})
        self.epoch = 8
        self.state['view_count'] = 1700
        self.counts = [(i, 0) for i in range(1, 1701)]
        self.assertEqual(len(read_broods(self.api._client, self.state)), 1700)
        self.counts.append((1701, 0))
        with self.assertRaises(BroodChanged):
            read_broods(self.api._client, self.state)
        with patch.object(self.api._client.reader, 'read', side_effect=[
                struct.pack('<5I', 0x31564C53, 8, 7, 15, 1), struct.pack('<2I', 1, 0), b'changed']):
            with self.assertRaises(BroodChanged):
                read_broods(self.api._client, self.state)

    def test_single_group_and_button_tickets_lead_to_command_card(self):
        self.assertEqual((Client.operations['select-larva'], Client.operations['same-larva']), (50, 51))
        with patch('secrets.randbits', return_value=17):
            selected = self.runtime.dispatch('select_at', {'larva_of': self.token(3)})
        self.assertEqual(self.actions, [('observe-view', 0, 0), ('select-larva', 3, 17)])
        self.assertEqual(selected['status'], 'selected')
        card = self.api.command_card(SelectionTicket(**selected['selection']), text_budget_bytes=100, encoding='cp1252')
        self.assertEqual(card['buttons'][0]['name'], 'Morph')
        self.state['selection_count'] = 12
        group = self.runtime.dispatch('select_same_type', {'larva': True})
        self.assertEqual(group['selection']['count'], 12)
        self.assertEqual(self.actions[-1], ('same-larva', 0, 0))
        self.state.update(selection_count=3, selection_generation=4)
        result = self.api.activate_button(ButtonTicket(9, self.api._creation, 8, 3, 1, 5, 1))
        self.assertEqual(result['selection']['generation'], 4)
        self.assertEqual(result['selection']['count'], 3)
        self.assertEqual(self.actions[-1], ('command-button', 0, 0))

    def test_group_temporary_card_and_target_modes_interrupt_learning_but_keep_buttons(self):
        self.state['selection_count'] = 2
        ticket = SelectionTicket(9, self.api._creation, 8, 3, 2)
        self.category = 3
        def read(tick):
            self.state['real_tick'] = tick
            card = self.api.command_card(ticket, text_budget_bytes=100, encoding='cp1252')
            self.assertTrue(card['buttons'][0]['enabled'])
            return self.api.consume_learned_group_card()
        self.assertIsNone(read(1))
        self.burrowed = True
        self.assertIsNone(read(2200))
        self.assertIsNone(read(4500))
        self.burrowed = False
        self.assertIsNone(read(5000))
        for phase in (2, 3):
            self.state['command_phase'] = phase
            self.assertIsNone(read(8000 * phase))
        self.state['command_phase'] = 0
        self.handler = 0x47ad80
        self.assertIsNone(read(27000))
        self.assertIsNone(read(30000))
        self.handler = 0x47adf0
        self.assertIsNone(read(30001))
        self.assertIsNone(read(32000))
        self.assertEqual(read(32001)['skills'], [{'slot': 1, 'name': 'Morph'}])

    def test_no_fallback_or_implicit_retry(self):
        for invalid in ({'x': 1}, {'y': 2}, {'entity_token': self.token(3)}, {'gathering': 'gas'}, {'add': True}):
            with self.assertRaises(ValueError):
                self.runtime.dispatch('select_at', {'larva_of': self.token(1), **invalid})
        for args in ({'larva': 1}, {'larva': True, 'x': 5}, {}, {'larva': False}):
            with self.assertRaises(ValueError):
                self.runtime.dispatch('select_same_type', args)
        self.assertEqual(self.actions, [])
        self.assertFalse(self.api.select_at(larva_of=self.token(5))['command_sent'])
        self.assertEqual(self.actions, [('observe-view', 0, 0)])
        for value, status in [('no_selectable_unit', 'rejected'), ('queue_unconfirmed', 'outcome_unknown'),
                              (None, 'outcome_unknown'), ('ok', 'outcome_unknown')]:
            self.outcome = value
            self.actions.clear()
            self.state['selection_count'] = 2
            result = self.api.select_at(larva_of=self.token(1))
            self.assertEqual(result['status'], status)
            self.assertFalse(result['automatic_retry'])
            self.assertEqual([op for op, *_ in self.actions], ['observe-view', 'select-larva'])

    def test_legacy_view_and_scv_position(self):
        self.api._client.larva_address = None
        self.assertFalse(self.api.select_at(larva_of=self.token(1))['command_sent'])
        self.assertFalse(self.api.select_same_type(larva=True)['command_sent'])
        self.assertFalse(self.actions)
        self.api._client.harvest_address = 0x830000
        view = self.api.observe_view(unit_budget=6)
        self.assertNotIn('larva_count', view['units'][0])
        worker = view['units'][-1]
        self.assertEqual(worker['position_basis'], 'construction_site')
        self.assertNotIn('tile_position', worker)
        self.assertEqual(self.api.select_same_type(1, 2)['status'], 'selected')
        self.assertEqual(self.actions[-1], ('same', 1, 2))

    def test_interceptors_excluded_without_shifting_foreign_item_rows(self):
        self.state['operation'] = 38
        def roster(budget):
            return self.api.own_units(unit_budget=budget, text_budget_bytes=500, encoding='cp1252')
        self.assertEqual(roster(1)['required_units'], 2)
        worker, larva = roster(2)['units']
        self.assertEqual(worker['carrying_mission_item']['name'], '128')
        self.assertNotIn('position', larva)
        self.assertNotIn(self.token(1), self.api.last_own_unit_eligibility)

    def test_old_dll_does_not_require_an_optional_export(self):
        client = Client.__new__(Client)
        def lookup(name, *_):
            if name == 'SCAPI_HarvestV1':
                return 2
            raise ValueError('missing mailbox export')
        with patch('tools.stage5_client.dll_export_rva', side_effect=lookup), \
             patch('scapi.visible_effects.dll_export_rva', side_effect=lookup):
            client._bind_optional_tables(100, 40000)
            self.assertIsNone(client.larva_address)
            self.assertIsNone(client.visible_effects_address)
            self.assertEqual(client.harvest_address, 102)


@unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'requires the existing x86 TinyCC')
class TestNativeLarva(unittest.TestCase):
    def test_dispatcher_optional_export_and_engine_boundaries(self):
        compiler = Path(os.environ['SCAPI_TEST_TCC']).resolve(strict=True)
        native = Path(__file__).resolve().parents[1] / 'native'
        scratch = os.environ.get('SCAPI_NATIVE_TEST_ROOT')
        with tempfile.TemporaryDirectory(prefix='scapi-larva-', dir=scratch) as folder:
            client = Client.__new__(Client)
            client.dll_path = Path(folder) / 'bridge.dll'
            exe = Path(folder) / 'brood.exe'
            for flags, dest, src in [(['-shared'], client.dll_path, 'stage5_bridge.c'),
                                      ([], exe, 'stage5_larva_fixture.c')]:
                build = subprocess.run([compiler, '-Wall', '-Werror', *flags, str(native / src), '-o', dest.name, '-luser32'],
                                       cwd=folder, capture_output=True, text=True, timeout=60)
                self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            raw = client.dll_path.read_bytes()
            pe = struct.unpack_from('<I', raw, 60)[0]
            image_size = struct.unpack_from('<I', raw, pe + 24 + 56)[0]
            client._bind_optional_tables(0x100000, image_size)
            self.assertTrue(0x100000 < client.larva_address < 0x100000 + image_size)
            self.assertIsNotNone(client.harvest_address)
            result = subprocess.run([exe], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('PASS: real request dispatcher', result.stdout)
