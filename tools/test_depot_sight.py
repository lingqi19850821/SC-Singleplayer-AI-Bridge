"""The public roster and delivery path with a timed depot companion on ABI 27."""

import struct
import unittest
from unittest.mock import patch

from tools import test_harvesting as legacy
from tools.stage5_client import Client
from scapi.stage5 import Stage5
from scapi.actions import SelectionTicket


def exact(identity, tick, mineral, gas):
    return (identity, 2, tick, mineral, gas, 0, tick, 1)


def rough(identity, tick, floor, previous=None):
    if previous:
        return (identity, 1, tick, previous[3], previous[4], floor, previous[2], 1)
    return (identity, 1, tick, 0, 0, floor, 0, 0)


def unseen(identity):
    return (identity, 0, 0, 0, 0, 0, 0, 0)


def visible(identity):
    return (*unseen(identity)[:-1], 2)


class DepotObservations(unittest.TestCase):
    roster = legacy.WorkerObservations.roster
    _selected_fixture = legacy.WorkerObservations._selected_fixture
    ADDRESS = 0x3200000

    def setUp(self):
        legacy.WorkerObservations.setUp(self)
        self.stage._client.depot_sight_address = self.ADDRESS
        self.sights = [unseen(4), unseen(5), visible(1)]
        self.magic = 0x31534453

    def read(self, address, size):
        if address == self.ADDRESS:
            return struct.pack('<5I', self.magic, 8, 7, 38, len(self.sights))
        if address == self.ADDRESS + 20:
            return b''.join(struct.pack('<8I', *row) for row in self.sights)
        return legacy.WorkerObservations.read(self, address, size)

    def test_snapshot_does_not_count_the_live_private_assignments(self):
        old = exact(4, 2000, 17, 4)
        original = self.roster()
        self.assertNotIn('unassigned_gatherers', original)
        self.assertEqual(original['units'][3]['gatherers'], {'status': 'unknown'})
        self.sights[0] = rough(4, 1000, 20)
        self.assertEqual(self.roster()['units'][3]['gatherers'],
                         {'total_at_least': 20, 'observed_tick_ms': 1000})
        self.sights[0] = old
        precise = self.roster()['units'][3]['gatherers']
        self.assertEqual(precise, {'mineral': 17, 'gas': 4, 'observed_tick_ms': 2000})
        self.sights[:2] = [rough(4, 4200, 30, old), exact(5, 4400, 0, 0)]
        units = self.roster()['units']
        self.assertEqual(units[3]['gatherers'],
                         {'total_at_least': 30, 'observed_tick_ms': 4200, 'last_exact': precise})
        self.assertEqual(units[4]['gatherers'], {'mineral': 0, 'gas': 0, 'observed_tick_ms': 4400})

    def test_broken_companion_cannot_substitute_live_counts_or_damage_last_observation(self):
        self.sights[0] = exact(4, 99, 3, 0)
        baseline = self.roster()
        valid = self.sights.copy()
        self.magic = 0
        self.assertEqual(self.roster()['status'], 'rejected')
        self.magic = 0x31534453
        for rows in [valid[:-2], valid + [valid[0]], valid + [visible(6)], [rough(4, 111, 21), unseen(5)],
                     [exact(4, 112, 1701, 0), unseen(5)], [unseen(5), unseen(6)]]:
            with self.subTest(rows=rows):
                self.sights = rows
                self.assertEqual(self.roster()['reason'], 'observation_changed_during_read')
        self.sights = valid
        self.assertEqual(self.roster(), baseline)

    def test_offscreen_handoff_to_another_patch_and_exhaustion_stay_private(self):
        initial = self.roster()
        worker = initial['units'][0]
        self.assertEqual(worker['gathering'], 'mineral')
        self.assertNotIn('gathering', initial['units'][1])
        self.auto._record([], 'own_units', initial)
        self.sights.pop()
        self.table[0] = (1, 1, 388, 224, 4)
        self.state['executed_tick'] += 1000
        self.assertEqual(self.roster()['units'][0], worker)
        self.table.pop(0)
        self.state['executed_tick'] += 20000
        records = []
        later = self.roster()
        self.assertEqual(later['units'][0], worker)
        self.auto._record(records, 'own_units', later)
        self.assertFalse(records)
        self.sights.append(visible(1))
        refreshed = self.roster()['units'][0]
        self.assertNotIn('gathering', refreshed)
        self.assertEqual(refreshed['position'], {'x': self.x, 'y': 80})

    def test_visible_worker_and_depot_selection_keep_distinct_observation_rules(self):
        self._selected_fixture([0, 3])
        self.state['selection_count'] = 2
        ticket = dict(pid=11, process_creation=self.stage._creation, epoch=8, generation=3, count=2)
        self.stage._client.harvest_revision = lambda: self.state['executed_tick']
        self.roster()
        self.table[0] = (1, 2, 352, 336, 4)
        self.state['executed_tick'] += 10
        selected = self.stage.selected_members_for_ticket(ticket, reuse_own_snapshot=True)
        worker, base = selected['members']
        self.assertEqual(worker['gathering'], 'gas')
        self.assertEqual(worker['hp'], 34)
        self.assertEqual(base['gatherers'], {'status': 'unknown'})
        self.assertNotIn('harvest_zones', base)

    def test_busy_mailbox_and_static_worker_do_not_prevent_next_threshold(self):
        revision = 1
        self.stage._client.harvest_revision = lambda: revision
        self.auto.runtime._ready = lambda: True
        self.auto.configure({'view_wait_ms': 500}, calm_interval_ms=2000)
        sent = []
        self.auto.publish = lambda records, **kw: sent.extend(records)
        self.auto._record([], 'own_units', self.auto._read_roster(self.stage))
        key = self.stage._last_own_by_identity[4]['entity_token']
        for row, expected in [(rough(4, 1000, 20), 'total_at_least'), (exact(4, 2000, 17, 4), 'gas')]:
            self.sights[0] = row
            revision += 1
            self.state['executed_tick'] = row[2]
            self.auto.schedule.hint_at = 0
            self.assertEqual(self.auto.dynamic_step(blocked=True)['name'], 'gatherer_change')
            self.assertIn(f'/units/{key}/gatherers/{expected}', sent.pop()['result']['set'])
        self.assertFalse(sent)
        self.auto.schedule.hint_at = 0
        self.assertIsNone(self.auto.dynamic_step(blocked=True))

    def test_reassignment_construction_and_worker_retirement(self):
        self.roster()
        self.sights.pop()
        self.table[0] = (1, 4, 40, 80, 6)
        current = self.roster()['units']
        self.assertTrue(current[0]['constructing'])
        self.assertEqual(current[5]['builder'], current[0]['entity_token'])
        self.assertNotIn('gathering', current[0])
        self.table = []
        self.sights = []
        self.rows = []
        self.state['own_count'] = 0
        self.assertEqual(self.roster()['units'], [])

    def test_legacy_export_lookup_and_table_boundary(self):
        client = Client.__new__(Client)
        def export(name, *_):
            if name == 'SCAPI_HarvestV1':
                return 100
            if name == 'SCAPI_DepotSightV1':
                return 35000
            raise ValueError('missing mailbox export')
        with patch('tools.stage5_client.dll_export_rva', side_effect=export), \
                patch('scapi.visible_effects.dll_export_rva', side_effect=export):
            client._bind_optional_tables(200, 100000)
            self.assertEqual(client.depot_sight_address, 35200)
            with self.assertRaises(ValueError):
                client._bind_optional_tables(200, 35000 + 20 + 1700*32 - 1)
        self.stage._client.depot_sight_address = None
        self.assertEqual(self.roster()['unassigned_gatherers'], {'mineral': 1, 'gas': 0})

    def _order_fixture(self):
        selected = self._selected_fixture([0])
        self.stage._client.request = lambda op, *args, **kw: {
            'operation': op, 'result': 'ok', 'serial': self.state['serial'],
            'developer_after': self.state.copy()}
        self.state.update(command_phase=4, scene_frame_count=1)
        self.roster()
        self.sights.pop()
        return selected, SelectionTicket(11, self.stage._creation, 8, 3, 1)

    def test_direct_reassignment_is_bound_to_command_selection_before_chain_tail(self):
        selected, ticket = self._order_fixture()
        self.stage._request = Stage5._request.__get__(self.stage)
        self.assertEqual(self.stage.move_minimap(ticket, 8, 8)['status'], 'enqueued')
        # The chain selects somebody else before it asks for member feedback.
        selected[0] += 0x148
        self.state.update(selection_generation=4, scene_frame_count=2)
        self.table.pop(0)
        self.assertNotIn('gathering', self.roster()['units'][0])

    def test_new_job_and_same_kind_reassignment_need_an_actual_transition(self):
        self.table.pop(0)
        _, ticket = self._order_fixture()
        self.stage._request = Stage5._request.__get__(self.stage)
        self.stage.right_click(ticket, 480, 400)
        self.assertNotIn('gathering', self.roster()['units'][0])
        self.state['scene_frame_count'] += 1
        self.table.insert(0, (1, 1, 480, 400, 5))
        self.assertEqual(self.roster()['units'][0]['gathering'], 'mineral')
        self.stage.right_click(ticket, 416, 400)
        self.state['scene_frame_count'] += 1
        self.table[0] = (1, 1, 416, 400, 5)
        self.assertEqual(self.roster()['units'][0]['position'], {'x': 416, 'y': 400})

    def test_queued_order_cannot_reveal_later_offscreen_exhaustion(self):
        _, ticket = self._order_fixture()
        selected = self.stage.selected_members_for_ticket(ticket)
        self.assertTrue(selected['owned'])
        self.stage._request = Stage5._request.__get__(self.stage)
        self.stage.move_minimap(ticket, 8, 8, queued=True)
        self.state['scene_frame_count'] += 2
        self.roster()
        self.table.pop(0)
        self.assertEqual(self.roster()['units'][0]['gathering'], 'mineral')

    def test_command_alone_does_not_publish_an_existing_hidden_job(self):
        _, ticket = self._order_fixture()
        # An automatic switch happened before the player issued the move.
        self.table[0] = (1, 1, 704, 224, 5)
        old = self.roster()['units'][0]
        self.stage._request = Stage5._request.__get__(self.stage)
        self.stage.move_minimap(ticket, 8, 8)
        self.assertEqual(self.roster()['units'][0], old)
        self.table.pop(0)
        self.state['scene_frame_count'] += 1
        self.assertNotIn('gathering', self.roster()['units'][0])

    def test_optional_selection_read_failure_cannot_lose_a_known_order_receipt(self):
        _, ticket = self._order_fixture()
        self.stage._request = Stage5._request.__get__(self.stage)
        with patch.object(self.stage._client, 'peek', side_effect=ValueError('fixture invalidated')):
            result = self.stage.move_minimap(ticket, 8, 8)
        self.assertEqual(result, {'status': 'enqueued'})
        self.assertEqual(self.stage._worker_memory.retasked, {})

    def test_visible_site_change_is_not_lost_to_unchanged_job_revision(self):
        self._selected_fixture([0])
        self.stage._client.harvest_revision = lambda: 10
        ticket = SelectionTicket(11, self.stage._creation, 8, 3, 1)
        first = self.stage.selected_members_for_ticket(ticket)
        self.assertEqual(first['members'][0]['position']['x'], 480)
        self.table[0] = (1, 1, 720, 400, 5)
        self.state['operation'] = 15
        jobs = self.table
        self.table = [(1, 1, 720, 400, 0)]
        self.stage.observe_view(unit_budget=1700)
        self.table = jobs
        self.state['operation'] = 38
        second = self.stage.selected_members_for_ticket(ticket, reuse_own_snapshot=True)
        self.assertEqual(second['members'][0]['position']['x'], 720)
        self.assertEqual(second['members'][0]['hp'], 34)

    def test_visible_worker_updates_between_rosters_but_does_not_refresh_totals(self):
        self.roster()
        self.sights.pop()
        self.state['operation'] = 15
        self.table = [(1, 2, 640, 192, 0)]
        self.assertEqual(self.stage.observe_view(unit_budget=1700)['units'][0]['gathering'], 'gas')
        self.state['operation'] = 38
        self.table = [(4, 3, -1, -1, 0), (5, 3, -1, -1, 0)]
        latest = self.roster()['units']
        self.assertEqual(latest[0]['gathering'], 'gas')
        self.assertEqual(latest[3]['gatherers'], {'status': 'unknown'})
        self.state['tile_pointer'] += 1
        self.assertNotIn('gathering', self.roster()['units'][0])

    def test_no_offscreen_depletion_signal_through_transport_geometry(self):
        key = self.stage._knowledge.token('resource_site', 'mineral:480:400')
        site = dict(site_token=key, resource_kind='mineral', form='mineral_field', relation='neutral',
                    position={'x': 480, 'y': 400}, footprint=dict(left=448, top=384, right=512, bottom=416))
        def observe(tick, x, sites):
            self.state.update(operation=48, view_serial=7, executed_tick=tick, camera_x=x,
                              camera_y=192, camera_max_y=2688)
            self.stage._resource_visibility = dict(
                epoch=8, tick=tick, frame=27, width=96, height=96, selection_generation=3,
                selection_count=1, census_serial=7, complete=True, bits=bytes([255])*1152,
                scope='current_operable_viewport', camera=dict(x=x, y=192, width=640, height=384))
            snapshot = dict(status='observed', scope='current_player_vision', observed_tick_ms=tick,
                            sites=sites)
            self.auto._record_resource_sites([], snapshot)
            self.state['operation'] = 38
            return self.roster()['units'][4]

        before = observe(100, 0, [site])
        self.assertIn('mineral', before['harvest_zones'])
        self.sights.pop()
        self.table.pop(0)
        self.assertEqual(observe(200, 800, []), before)
        self.assertNotIn('harvest_zones', observe(300, 0, []))
