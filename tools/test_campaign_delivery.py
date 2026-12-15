"""Cross the production viewport, own roster, patch and delivery-ack boundaries offline."""

import struct
import unittest
from unittest.mock import Mock

from scapi.automatic_information import AutomaticInformation, _view_patch
from scapi.harvesting import HarvestChanged, read_assignments
from scapi.high_speed import interceptor_summary
from scapi.player_runtime import ReadyRuntime
from scapi.tips import TipsRuntime
from tools import test_harvesting as fixtures


class CampaignDelivery(unittest.TestCase):
    setUp = fixtures.WorkerObservations.setUp
    read = fixtures.WorkerObservations.read
    roster = fixtures.WorkerObservations.roster

    def test_builder_link_keeps_own_and_visible_positions_quiet_until_release(self):
        self.table = [(1, 4, 40, 80, 6)]
        own = self.roster()
        worker, site = own['units'][0], own['units'][5]
        self.assertEqual(site['builder'], worker['entity_token'])
        self.assertEqual(site['entity_token'], worker['construction_target'])
        self.assertEqual(worker['position'], site['position'])
        self.assertTrue(worker['constructing'])
        self.assertFalse(self.stage.last_own_unit_eligibility[worker['entity_token']])
        self.assertEqual(own['unassigned_gatherers'], {'mineral': 0, 'gas': 0})
        self.x = 57
        self.assertEqual(self.roster()['units'][0], worker)
        self.state['operation'] = 15
        self.table = [(1, 4, 40, 80, 0)]
        screen = self.stage.observe_view(unit_budget=1)
        row = screen['units'][0]
        self.assertEqual(row['position_basis'], 'construction_site')
        self.assertEqual(row['position'], site['position'])
        for field in ('observed_point', 'terrain_sample_position', 'tile_position', 'stationary_s'):
            self.assertNotIn(field, row)
        self.auto._record([], 'observe_view', screen)
        self.x = 61
        self.state['executed_tick'] += 20000
        records = []
        self.auto._record(records, 'observe_view', self.stage._observe_units(unit_budget=1), units_only=True)
        self.assertEqual(records, [])
        self.stage.selected_members_for_ticket = lambda *a, **kw: dict(owned=True, members=[row])
        self.assertEqual(self.stage.select_at(entity_token=row['entity_token'])['status'], 'selected')
        self.assertEqual(self.requests[-1][:3], ('select', 61, 10))
        self.table = []
        self.state['operation'] = 38
        free = self.roster()['units']
        self.assertNotIn('constructing', free[0])
        self.assertNotIn('builder', free[5])
        self.assertEqual(free[0]['position'], {'x': 61, 'y': 80})

    def test_repair_end_removes_only_one_flag_no_completion_inference(self):
        self.rows[1] = (7, 2)
        self.table = [(1, 5, -1, -1, 0), (2, 5, -1, -1, 0)]
        before = self.roster()
        self.assertTrue(all(row['repairing'] for row in before['units'][:2]))
        self.assertEqual(self.roster(), before)
        self.table.pop(0)
        after = self.roster()
        self.assertEqual(_view_patch(before, after), {'set': {}, 'remove': ['/units/0/repairing']})
        self.assertTrue(after['units'][1]['repairing'])
        self.state['operation'] = 15
        self.table = [(1, 5, -1, -1, 0)]
        worker = self.stage.observe_view(unit_budget=1)['units'][0]
        self.assertTrue(worker['repairing'])
        self.assertEqual(worker['position_basis'], 'unit_center')
        self.assertNotIn('gathering', worker)
        self.assertNotIn('idle', worker)

    def test_inconsistent_work_rows_do_not_mix_jobs_or_suppress_new_positions(self):
        for row in [(1, 4, 10, 10, 0), (1, 5, -1, -1, 6), (1, 5, 10, 10, 0)]:
            self.table = [row]
            with self.assertRaises(HarvestChanged):
                read_assignments(self.stage._client, self.state, 6, 38)
        for row in [(1, 4, 40, 80, 99), (2, 4, 40, 80, 6), (2, 5, -1, -1, 0)]:
            self.table = [row]
            self.assertEqual(self.roster()['status'], 'rejected')

    def test_legal_fast_units_are_distinguished_before_delivery(self):
        self.state['operation'] = 15
        self.table = []
        def set_kind(kind):
            def read(addr, size):
                raw = self.read(addr, size)
                if addr == self.state['view_address']:
                    raw = raw[:32] + struct.pack('<I', kind) + raw[36:]
                return raw
            self.stage._client.reader.read = read
        set_kind(73)
        self.relation = 3
        first = self.stage.observe_view(unit_budget=1)
        self.assertEqual(first['units'], [])
        self.assertEqual(first['interceptors'], {'enemy': {'count': 1, 'cells': [1]}})
        self.x += 10
        self.assertEqual(first, self.stage.observe_view(unit_budget=1))
        self.rows[0] = (73, 2)
        self.state['operation'] = 38
        own = self.roster()
        self.assertEqual(len(own['units']), 5)
        self.assertNotIn('Type73', str(own))
        self.state['operation'] = 15
        set_kind(85)
        self.relation = 1
        one = self.stage.observe_view(unit_budget=1)['units'][0]
        self.x += 8
        two = self.stage.observe_view(unit_budget=1)['units'][0]
        self.assertEqual(one['projectile'], 'scarab')
        self.assertEqual(two['position']['x'] - one['position']['x'], 8)
        self.assertNotIn('unlearned', one)
        self.assertFalse({'target', 'lifetime', 'hit', 'expiry'} & one.keys())

    def test_interceptors_use_no_coordinates_or_reconstructed_total(self):
        rows = [dict(relation='enemy', screen_x=x, screen_y=y)
                for y in (0, 150, 447) for x in (0, 214, 639)]
        rows += [dict(relation='own', screen_x=426, screen_y=298),
                 dict(relation='enemy', screen_x=213, screen_y=149)]
        result = interceptor_summary(rows, self.state)
        self.assertEqual(result, {'own': {'count': 1, 'cells': [5]},
                                  'enemy': {'count': 10, 'cells': list(range(1, 10))}})
        self.assertEqual(result, interceptor_summary(reversed(rows), self.state))
        crowded = interceptor_summary([rows[0]] * 1700, self.state)
        self.assertEqual(crowded, {'enemy': {'count': 1700, 'cells': [1]}})
        self.assertEqual(interceptor_summary([], self.state), {})

    def test_grid_boundaries_and_nonstandard_viewport(self):
        # 640 x 448 is intentionally not divisible by three.
        def grid(x, y):
            return interceptor_summary([dict(relation='own', screen_x=x, screen_y=y)], self.state)
        for x, y, cell in [(213,149,1), (214,149,2), (426,150,5), (427,298,6),
                           (0,299,7), (639,447,9)]:
            self.assertEqual(grid(x, y), {'own': {'count':1, 'cells':[cell]}})
        for x, y in [(-1,0), (0,-1), (640,0), (0,448)]:
            self.assertIsNone(grid(x, y))
        self.state.update(camera_max_x=3072-600, camera_max_y=3072-360)
        self.assertEqual(grid(200,120)['own']['cells'], [5])
        self.assertEqual(grid(400,240)['own']['cells'], [9])

    def test_viewport_grid_patches_ignore_motion_in_cell_and_clear_on_exit(self):
        self.state.update(operation=15, camera_x=80, camera_y=64)
        self.table = []
        self.relation = 3
        x, y, kind = 81, 65, 73
        def read(addr, size):
            raw = self.read(addr, size)
            if addr == self.state['view_address']:
                raw = raw[:4] + struct.pack('<ii', x, y) + raw[12:32] + struct.pack('<I', kind) + raw[36:]
            elif addr == self.state['terrain_address']:
                # The scene and terrain header must describe the same camera.
                raw = raw[:20] + struct.pack('<II', self.state['camera_x'], self.state['camera_y']) + raw[28:]
            return raw
        self.stage._client.reader.read = read
        def sample():
            self.state['executed_tick'] += 100
            records = []
            result = self.stage._observe_units(unit_budget=1)
            self.assertEqual(result['status'], 'observed', result)
            self.auto._record(records, 'observe_view', result, units_only=True)
            return [r['result'] for r in records if r['source']=='observe_view']
        self.assertEqual(sample()[0]['interceptors']['enemy'], {'count':1, 'cells':[1]})
        x, y = 293, 213
        self.assertEqual(sample(), [])
        x, y = 294, 214
        self.assertEqual(sample()[0]['set']['/interceptors/enemy/cells/0'], 5)
        y = 363
        self.assertEqual(sample()[0]['set']['/interceptors/enemy/cells/0'], 8)
        self.state.update(camera_x=240, camera_y=300)
        self.assertEqual(sample()[0]['set']['/interceptors/enemy/cells/0'], 1)
        x = 239
        self.assertEqual(self.stage._observe_units(unit_budget=1),
                         {'status': 'rejected', 'reason': 'observation_changed_during_read'})
        self.state['view_count'] = 0
        self.assertIn('/interceptors/enemy', sample()[0]['remove'])
        self.assertEqual(sample(), [])

    def test_tips_only_follow_acknowledged_public_evidence_once(self):
        rt = ReadyRuntime.__new__(ReadyRuntime)
        rt.api, rt._delivery_sequence, rt.run_ref = self.stage, 0, 'run'
        rt.tips = TipsRuntime(self.stage._knowledge, profile_id='test')
        def offered():
            page = rt.tips.pending(limit=100, text_budget_bytes=65536)
            return [item['id'] for item in page['items'] if item['source_kind'] == 'api_guidance']
        def deliver(**extra):
            rt.after_public_delivery(dict(status='observed', **extra), 'observe_view')
        deliver(units=[{'name': 'Protoss Carrier'}, {'projectile': 'scarab'}])
        fighters = {'enemy': {'count': 2, 'cells': [3, 9]}}
        deliver(interceptors=fighters, temporal='last_observed_not_current')
        self.assertEqual(offered(), [])
        deliver(interceptors=fighters, units={'a': {'relation': 'own', 'larva_count': 0},
                                              'b': {'visible_states': ['irradiated']}})
        self.assertCountEqual(offered(), ['API-INTERCEPTORS', 'API-LARVA', 'API-IRRADIATED'])
        rt.tips.acknowledge(offered())
        deliver(interceptors=fighters)
        self.assertEqual(offered(), [])
        entry = rt.tips.reference_read(tip_id='API-INTERCEPTORS')
        self.assertEqual(entry['status'], 'ok')
        self.assertIn('3x3 screen cells', entry['entry']['text'])

    def test_temporary_card_facts_do_not_replace_regular_capabilities(self):
        remember = self.stage._knowledge.remember_public_reference = Mock(return_value=None)
        panel = dict(type_token='type:1', temporary_card=True, skills=['Burrow'], basic_commands=[],
                     production_options=[], build_options_status='unknown', hatching_target='Drone',
                     work_progress={'percent': 73}, hp={'maximum': 200, 'current': 180})
        result = self.auto._reference_projection([], 'selected_panel', {'status':'observed','panel':panel})
        self.assertEqual(result['panel']['hatching_target'], 'Drone')
        self.assertEqual(remember.call_args.args[2], {'hp': {'maximum': 200}})
        self.assertTrue(AutomaticInformation._selection_requested(
            {'op':'activate_button'}, {'selection': {'count':3}}))
        self.assertFalse(AutomaticInformation._selection_requested({'op':'activate_button'}, {}))

    def test_unavailable_view_does_not_reassert_combat_effects(self):
        self.state['operation'] = 15
        self.table = []
        view = self.stage.observe_view(unit_budget=1)
        view['units'][0]['visible_states'] = ['stasis_field', 'plagued', 'burrowed']
        view['visible_effects'] = [{'kind': 'dark_swarm'}]
        view['interceptors'] = {'enemy': {'count': 1, 'cells': [6]}}
        self.auto._record([], 'observe_view', view)
        self.auto._record([], 'observe_view', {'status':'rejected', 'reason':'busy'})
        history = self.auto.last_view
        self.assertEqual(history['temporal'], 'last_observed_not_current')
        self.assertNotIn('visible_effects', history)
        self.assertNotIn('interceptors', history)
        self.assertEqual(next(iter(history['units'].values()))['visible_states'], [])
