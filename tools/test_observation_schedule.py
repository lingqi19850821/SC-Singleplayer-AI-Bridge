"""Timing policy and guarded unit-only decoding from synthetic ABI 27 buffers."""

from types import SimpleNamespace
import struct
import unittest
from unittest.mock import patch

from scapi.automatic_information import AutomaticInformation
from scapi.observation_schedule import ObservationSchedule, later_tick
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage5 import Stage5
from scapi.terrain import TERRAIN_MAGIC


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.plan = ObservationSchedule(.5, 2, 10)
        self.state = dict(active=1, tile_pointer=1, epoch=1, state=3,
                          camera_x=8, camera_y=0, selection_generation=2,
                          selection_count=1, cargo_serial=1)
        self.plan.inspect(self.state,0)

    def test_recent_action_without_enemy_and_cargo_hints(self):
        sched = self.plan
        sched.action(2)
        self.assertEqual(sched.choose(2, selected=False, blocked=True, scan_due=False),'observe_units')
        self.assertIsNone(sched.choose(2.05, selected=False, blocked=True, scan_due=False))
        self.assertFalse(sched.inspect(dict(self.state,raw_counter=42,own_serial=206),2.1))
        self.assertEqual(sched.active_until,12)
        self.assertTrue(sched.inspect(dict(self.state,cargo_serial=2),3))
        self.assertEqual(sched.active_until,13)
        for t in range(4,16):
            self.assertFalse(sched.inspect(dict(self.state,cargo_serial=2,raw_counter=t,view_serial=t),t))
        self.assertIsNone(sched.choose(15, selected=True, blocked=False, scan_due=False))
        self.assertGreater(sched.wait(15,selected=False,blocked=False),0)

    def test_activity_and_delivery_windows_are_separate_and_just_movement_cannot_renew_them(self):
        sched = self.plan
        sched.action(3)
        self.assertEqual(sched.view_interval(3.5),.1)
        self.assertEqual(sched.position_interval(3.5),.3)
        self.assertEqual(sched.position_interval(3.61),2)
        self.assertEqual(sched.view_interval(3.61),.5)
        self.assertEqual(sched.active_until,13)
        sched.wake(4)
        self.assertEqual(sched.position_interval(5.9),.3)
        self.assertEqual(sched.position_interval(6.1),2)

    def test_independent_census_resources_and_grid_with_periodic_verification(self):
        sched = self.plan
        sched.action(1)
        self.assertEqual(sched.plan(1), (True,True,True))
        self.assertEqual(sched.plan(1.51), (False,True,False))
        self.assertEqual(sched.plan(1.62), (False,False,True))
        self.assertTrue(sched.plan(3)[0])
        self.assertTrue(sched.inspect(dict(self.state,camera_x=0),3.1))
        self.assertTrue(sched.plan(3.1)[0])
        self.assertEqual(sched.plan(3.11,force=True), (True,True,True))
        self.assertEqual(sched.plan(20), (True,True,True))
        self.assertEqual(sched.plan(21), (False,False,False))
        self.assertEqual(sched.plan(22), (True,True,True))

    def test_measured_cost_and_control_guard_before_one_chain_slice(self):
        sched = self.plan
        self.assertFalse(sched.fits(.334))
        sched.measured(.041)
        self.assertFalse(sched.fits(.09))
        self.assertTrue(sched.fits(.3))
        sched.measured(.19)
        self.assertFalse(sched.fits(.334))
        sched.inspect(dict(self.state,epoch=2),.3)
        self.assertFalse(sched.fits(1))
        for reason in ['pause','menu_open','control_locked','state']:
            sched.inspect(self.state|{reason:1},.35)
            self.assertIsNone(sched.choose(.36,selected=True,blocked=False,scan_due=False))
            self.assertGreater(sched.wait(.36,selected=True,blocked=False),0)

    def test_hot_reads_cannot_starve_full_scan_or_invent_unselected_values(self):
        sched = self.plan
        sched.wake(0)
        work=[sched.choose(n*.201, selected=True,blocked=False,scan_due=True) for n in range(20)]
        self.assertIn('current_selection',work)
        self.assertIn('observe_units',work)
        self.assertGreaterEqual(work.count(None),10)
        for n in range(20):
            self.assertNotEqual(sched.choose(5+n*.101,selected=False,blocked=False,scan_due=False),'current_selection')

    def test_unsigned_same_clock_strict_after(self):
        for observed,finished in [(11,10),(3,4294967290),(0,4294967295)]:
            self.assertTrue(later_tick(observed,finished))
            self.assertFalse(later_tick(finished,observed))
        for v in (7,6,None,False,2**32,-1,7+2**31):
            self.assertFalse(later_tick(v,7))


class ViewportTests(unittest.TestCase):
    def setUp(self):
        api = Stage5.__new__(Stage5)
        api._pid,api._creation,api._epoch = 23,134389552027987843,3
        api._knowledge = PanelKnowledge('light-decoding')
        self.addCleanup(api._knowledge.close)
        api._rules = SimpleNamespace(own_completed_grades=lambda:(0,()), profiles=lambda *_:{},
                                     shielded=lambda _:False)
        self.state = dict(game_base=0x400000, epoch=3, active=1, state=3, serial=4,
                          completed_serial=4, raw_counter=27, executed_tick=115,
                          view_address=0x800000, view_count=1, view_serial=6,
                          camera_x=0, camera_y=0, camera_max_x=2432, camera_max_y=2624,
                          tile_pointer=3, width_tiles=96, height_tiles=96,
                          terrain_bytes=104, terrain_address=0x810000,terrain_serial=2,
                          target_serial=4,selection_generation=3)
        self.flags=128
        self.header = [TERRAIN_MAGIC,4,104,3,27,0,0,640,448,3,4,1,1,115,1,0,0]
        self.unit = struct.pack('<Iii13IiiiI',5,12,12,3,0,0,0,32,5,1,0,0,0,0,0,0,0,13,13,0)
        def read(addr,size):
            if addr == self.state['view_address']:
                return self.unit
            if addr == self.state['terrain_address']:
                return struct.pack('<17I',*self.header)+struct.pack('<9I',0,0,self.flags,0,0,0,0,0,0)
            self.assertEqual(addr,0x6af898+5*8)
            return struct.pack('<4h',16,16,15,15)
        api._client = SimpleNamespace(protocol_version=27,peek=lambda:self.state.copy(),
                                      reader=SimpleNamespace(read=read))
        self.ops=[]
        def request(op,*args,**kwargs):
            self.ops.append((op,kwargs))
            return dict(serial=4,result='ok',developer_after=self.state.copy())
        api._request=request
        self.api=api

    def test_same_epoch_frame_and_unit_facts_no_cell_expansion_or_grid_write(self):
        api=self.api
        full=api.observe_view(unit_budget=1700)
        self.assertEqual(len(full['terrain']['cells']),1)
        with patch('scapi.terrain_semantics.terrain_label',side_effect=AssertionError('decoded grid')):
            light=api._observe_units(unit_budget=1700,timeout=.12)
        self.assertNotIn('cells',light['terrain'])
        self.assertEqual(self.ops,[('observe-view',{}),('observe-view',{'timeout':.12})])
        auto=AutomaticInformation(SimpleNamespace(api=api,run_ref='s'),None,None)
        records=[]
        auto._record(records,'observe_view',full)
        self.assertEqual(next(iter(auto.last_view['units'].values()))['bounds_px'],[16,16,15,15])
        records=[]
        with patch.object(type(api._knowledge.terrain_reference),'observe',side_effect=AssertionError('wrote grid')):
            auto._record(records,'observe_view',light,units_only=True)
        self.assertFalse(any(r['source'] in ('observe_view','terrain_updates','screen_terrain') for r in records),records)

    def test_unit_refresh_keeps_true_and_false_placement_power_until_the_actual_target_ends(self):
        self.flags=128|1|2|32|64
        auto=AutomaticInformation(SimpleNamespace(api=self.api,run_ref='s'),None,None)
        auto._record([],'observe_view',self.api.observe_view(unit_budget=1700))
        field='placement_power_observation'
        self.assertIs(auto.last_view['terrain'][field]['cells'][0]['power'],True)
        def read():
            changes=[]
            with patch('scapi.terrain_semantics.terrain_label',side_effect=AssertionError('expanded cells')):
                view=self.api._observe_units(unit_budget=1700)
                auto._record(changes,'observe_view',view,units_only=True)
            self.assertFalse(any(r['source']=='screen_terrain' for r in changes))
            return [r['result'] for r in changes if r['source']=='observe_view']
        self.assertEqual(read(),[])
        path='/terrain/'+field
        self.flags&=~64
        self.header[13]=self.state['executed_tick']=131
        self.assertIs(read()[0]['set'][path+'/cells/0/power'],False)
        self.assertEqual(auto.last_view['terrain'][field]['observed_tick_ms'],131)
        self.assertEqual(read(),[])
        self.flags&=~32
        self.header[10]=self.state['target_serial']=5
        self.assertIn(path,read()[0]['remove'])
        self.assertNotIn(field,auto.last_view['terrain'])
        self.flags|=1<<25
        with self.assertRaisesRegex(RuntimeError,'unsupported terrain flags'):
            read()

    def test_unready_camera_change_frame_mismatch_and_corrupt_layout(self):
        self.header[12]=0
        self.assertEqual(self.api._observe_units(unit_budget=1)['status'],'observation_not_ready')
        self.header[12]=1
        for idx in (4,5):
            self.header[idx]+=1
            self.assertEqual(self.api._observe_units(unit_budget=1)['reason'],'observation_changed_during_read')
            self.header[idx]-=1
        self.header[11]=2
        with self.assertRaisesRegex(RuntimeError,'invalid terrain observation count'):
            self.api._observe_units(unit_budget=1)
