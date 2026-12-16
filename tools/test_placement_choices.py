"""Offline projection of ordinary and dual-footprint placement in the same action path."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scapi.automatic_information import AutomaticInformation
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage5 import TargetTicket
from scapi.terrain import _GRID_HEADER, _decode_placement_grid


class PlacementChoices(unittest.TestCase):
    def setUp(self):
        self.ticket = dict(pid=18, process_creation=134389552027987844, epoch=2, generation=7, count=1)
        self.target = dict(self.ticket, target_generation=11, queued_order=0)
        self.knowledge = PanelKnowledge('test')
        self.addCleanup(self.knowledge.db.close)
        self.member = dict(name='Factory', type_token=self.knowledge.token('type', 113), position={'x':64, 'y':48})
        self.selected = dict(selection=self.ticket, owned=True, members=[self.member])
        self.state = dict(epoch=2, camera_x=0, camera_y=0, width_tiles=64, height_tiles=64,
                          camera_max_x=1408, camera_max_y=1664, selection_generation=7, selection_count=1,
                          target_serial=11)
        self.api = SimpleNamespace(_client=SimpleNamespace(peek=self.state.copy),
                                   _knowledge=self.knowledge, _pid=18, _creation=self.ticket['process_creation'],
                                   _epoch=2, placement_grid=Mock())
        self.output = []
        self.runtime = SimpleNamespace(api=self.api, finished=False, failed=False, run_ref='current:1',
                                      dispatch=Mock(return_value={'status':'observed', 'mode':'placing'}))
        self.auto = AutomaticInformation(self.runtime, None, self.output.extend)
        self.auto.remember_target(dict(status='target_required', target=self.target, mode='placing'))

    def grid(self, *, addon=True, green=(0, 3)):
        cols, rows = 20, 12
        n = cols * rows
        raw = _GRID_HEADER.pack(0x31475053, 1, _GRID_HEADER.size+2*n, 2, 44, self.state['camera_x'], 0,
                                640, 384, 7, 11, 99, self.state['camera_x']//32, 0, cols, rows, 128, 96,
                                128 if addon else 0, 32 if addon else 0, int(addon),
                                *((64,64,128,32) if addon else (0,0,0,0)))
        raw += bytes(0 if i in green else 4 for i in range(n)) + bytes([2])*n
        return _decode_placement_grid(raw, self.state, TargetTicket(**self.target))

    def feedback(self, grid, op='activate_button'):
        self.api.placement_grid.return_value = grid
        result = dict(status='target_required' if op=='activate_button' else 'applied', selection=self.ticket)
        return self.auto.action_feedback({'op':op},result)

    def test_same_grid_keeps_all_legal_starts_and_never_picks_one(self):
        for addon in (False, True):
            for green in ((0,3),(3,),(),(0,)):
                with self.subTest(addon=addon, green=green):
                    grid = self.grid(addon=addon, green=green)
                    fb = self.feedback(grid)
                    self.assertEqual(fb['status'], 'ok')
                    delivered = fb['placement_grid']
                    self.assertEqual(delivered['grid'], grid['grid'])
                    self.assertEqual(delivered['counts']['G'], len(green))
                    self.assertNotIn('aligned_to_parent', delivered)
                    self.assertNotIn('engine_click_point', delivered)
                    self.assertEqual('addon_footprint' in delivered, addon)
                    self.assertFalse(delivered['command_issued'])
                    self.assertEqual(fb['target'], self.target)
        self.assertTrue(all(call.args[0]=='command_card' for call in self.runtime.dispatch.call_args_list))

    def test_grid_updates_after_pan_and_keeps_only_observed_geometry(self):
        self.auto._cache_feedback('current_selection', self.selected)
        self.feedback(self.grid())
        self.state['camera_x'] = 320
        result = self.feedback(self.grid(green=(2,)), 'camera')
        self.assertEqual(result['placement_grid']['grid_origin']['x'], 320)
        self.assertEqual(result['placement_grid']['engine_click_offset'], {'x':128,'y':32})
        self.assertEqual(self.api.placement_grid.call_count, 2)
        _, footprint = self.knowledge._building_footprint_material(113)
        self.assertEqual(footprint['addon']['offset_tiles'], {'dx':4,'dy':1})
        self.assertEqual(footprint['width_px'],128)
        self.assertNotIn('grid_origin',footprint)
        self.assertNotIn('legal_starts',footprint)

    def test_late_selection_must_match_full_ticket_to_learn(self):
        self.feedback(self.grid())
        for field in self.ticket:
            wrong = dict(self.ticket, **{field:self.ticket[field]+1})
            self.auto._cache_feedback('current_selection', dict(self.selected,selection=wrong))
        self.auto._cache_feedback('current_selection', dict(self.selected,owned=False))
        self.assertFalse(self.knowledge.has_current_scope_building_footprint(113))
        self.auto._cache_feedback('current_selection',self.selected)
        self.assertTrue(self.knowledge.has_current_scope_building_footprint(113))

    def test_expired_target_cannot_teach_a_replacement(self):
        self.feedback(self.grid())
        self.auto.remember_target(dict(status='target_required',mode='placing',
                                       target=dict(self.target,target_generation=12)))
        self.auto._cache_feedback('current_selection',self.selected)
        self.assertFalse(self.knowledge.has_current_scope_building_footprint(113))
        self.runtime.dispatch.return_value={'status':'observed','mode':'ready'}
        self.assertNotIn('placement_grid',self.feedback(self.grid()))
        self.assertFalse(self.knowledge.has_current_scope_building_footprint(113))

    def test_incomplete_observation_preserves_grid_without_teaching(self):
        self.auto._cache_feedback('current_selection',self.selected)
        grid=self.grid()
        del grid['observed_frame']
        self.assertEqual(self.feedback(grid)['placement_grid']['grid'],grid['grid'])
        self.assertFalse(self.knowledge.has_current_scope_building_footprint(113))
        self.api._creation+=1
        self.assertEqual(self.feedback(self.grid())['status'],'ok')
        self.assertFalse(self.knowledge.has_current_scope_building_footprint(113))

    def test_explicit_target_still_validates_its_own_click_once(self):
        self.runtime.dispatch.return_value={'status':'ok','camera':{'x':0,'y':0},'command_issued':False}
        result=self.auto.preview_command({'op':'target_at','args':{'target':self.target,'x':224,'y':32}})
        self.assertEqual(result['status'],'ok')
        self.runtime.dispatch.assert_called_once_with('placement_preview',
            {'ticket':self.target,'x':224,'y':32,'anchor':'engine_anchor'})
        self.assertEqual(self.output[0]['source'],'placement_preview')

    def test_busy_and_unknown_never_trigger_a_site_search_or_replay(self):
        self.feedback({'status':'rejected','reason':'busy'})
        self.assertFalse(self.runtime.failed)
        self.runtime.dispatch.reset_mock()
        fb=self.feedback({'status':'outcome_unknown'})
        self.assertTrue(self.runtime.failed)
        self.assertEqual(fb['status'],'outcome_unknown')
        self.runtime.dispatch.assert_not_called()
        self.assertEqual(self.api.placement_grid.call_count,2)

    def test_no_background_recommendation_for_pending_addon(self):
        api=self.api
        rt=self.runtime
        rt.lifecycle=SimpleNamespace(status=lambda:{'phase':'playing'})
        rt._ready=lambda:True
        api.control_state=api.session=api.minimap_geometry=api.resources=lambda:{'status':'observed'}
        api.current_selection=lambda **kw:self.selected
        api.build_sites=Mock(return_value={'status':'observed','entries':[{'token':'build_sites:abc','revision':1}]})
        api.observe_view=lambda **kw:{'status':'observed','terrain':{
            'status':'observed','camera':{'x':0,'y':0,'width':640,'height':384},
            'epoch':2,'selection_generation':7,'target_generation':11,
            'placement_addon_offset':{'x':128,'y':32},
            'cells':[{'x':0,'y':0,'currently_visible':True}]}}
        api.building_memory_status=lambda:{'status':'observed'}
        with patch.object(self.auto,'flush_learning'), patch.object(self.auto,'_read_roster',
                return_value={'status':'observed','units':[]}), patch.object(self.auto,'_record_learned_capabilities'):
            scan = self.auto._scan(force=True)
            stages = []
            for stage in scan:
                stages.append(stage)
                if stage=='building_memory_status':
                    break
            records=self.auto._scan_records
            scan.close()
        self.assertIn('observe_view',stages)
        self.assertNotIn('addon_placement',stages)
        self.assertEqual([r['result'] for r in records if r['source']=='build_sites'],[api.build_sites.return_value])
        self.assertNotIn('placement_preview',[call.args[0] for call in rt.dispatch.call_args_list])

    def test_old_alerts_drop_victim_identity_without_mutation_or_merging(self):
        event = dict(kind='own_under_attack',location_alert=True,offscreen=True,
                     minimap_pixel={'x':8,'y':11},victim_entity_token='entity:old',victim_type_name='Drone')
        old = dict(events=[dict(event,sequence=n) for n in (8,9)],next_cursor=9)
        page = self.auto.event_page(old)
        self.assertEqual(page['next_cursor'],9)
        self.assertEqual([row['sequence'] for row in page['events']],[8,9])
        self.assertTrue(all('victim_entity_token' not in row and row['victim_type_name']=='Drone'
                            for row in page['events']))
        self.assertIn('victim_entity_token',old['events'][0])
