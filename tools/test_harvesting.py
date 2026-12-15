"""End-to-end decoding of synthetic data through the public observation paths."""

import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scapi.automatic_information import AutomaticInformation
from scapi.harvesting import HarvestChanged, read_assignments
from scapi.panel_knowledge import PanelKnowledge
from scapi.player_runtime import ReadyRuntime
from scapi.stage5 import Stage5, State
from scapi.terrain import TERRAIN_MAGIC
from scapi.wire_identity import encode_public_frame
from tools.stage5_client import Client


class WorkerObservations(unittest.TestCase):
    def setUp(self):
        stage = self.stage = Stage5.__new__(Stage5)
        stage._pid,stage._creation,stage._epoch = 11,134389552027987843,8
        stage._knowledge = PanelKnowledge('worker-observations')
        self.addCleanup(stage._knowledge.close)
        stage._rules = SimpleNamespace(own_completed_grades=lambda:(0,()),
                                       profiles=lambda *_:{},shielded=lambda _:False)
        self.rows = [(7,2),(41,2),(64,2),(106,3),(154,3),(111,3)]
        self.table = [(1,1,480,400,5),(2,2,352,336,4),(3,1,480,400,0),
                      (4,3,-1,-1,0),(5,3,-1,-1,0)]
        self.state = dict(game_base=0x400000,epoch=8,active=1,serial=7,completed_serial=7,state=3,
                          operation=38,own_count=len(self.rows),own_address=0x2000000,own_serial=12,
                          width_tiles=96,height_tiles=96,executed_tick=99,raw_counter=27,
                          view_address=0x800000,view_count=1,view_serial=6,
                          camera_x=0,camera_y=0,camera_max_x=2432,camera_max_y=2624,
                          terrain_bytes=104,terrain_address=0x810000,terrain_serial=2,
                          tile_pointer=1,target_serial=4,selection_generation=3,selection_count=1)
        self.x=30
        self.relation=1
        stage._client=SimpleNamespace(protocol_version=27,address=0x1000000,harvest_address=0x3000000,
                                      peek=lambda:self.state.copy(), reader=SimpleNamespace(read=self.read))
        self.requests=[]
        def request(name,x,y,epoch,**kwargs):
            self.requests.append((name,x,y,kwargs))
            return {'operation':name,'result':'ok','serial':7,'developer_after':self.state.copy()}
        stage._request=request
        self.auto=AutomaticInformation(SimpleNamespace(run_ref='current',api=stage),None,None)

    def read(self,addr,size):
        state=self.state
        if addr==self.stage._client.address+State.own_serial.offset:
            return struct.pack('<I',12)
        if addr==state['own_address']:
            return b''.join(struct.pack('<IIii13I',idx,kind,self.x if idx<4 else (488 if idx==4 else 40),80,flags,
                                         0x1000+kind,0,*([0]*9),idx)
                            for idx,(kind,flags) in enumerate(self.rows,1))
        if addr==state['view_address']:
            return struct.pack('<Iii13IiiiI',7,self.x,10,self.relation,0,0,0,32,7,1,0,0,0,0,0,0,0,
                               self.x+1,11,0)
        if addr==state['terrain_address']:
            return (struct.pack('<17I',TERRAIN_MAGIC,4,104,8,27,0,0,640,448,3,4,1,1,state['executed_tick'],1,0,0)
                    +struct.pack('<9I',0,0,128,0,0,0,0,0,0))
        if addr==0x3000000:
            return struct.pack('<5I',0x31564853,8,7,state['operation'],len(self.table))
        if addr==0x3000014:
            return b''.join(struct.pack('<IIiiI',*row) for row in self.table)
        if 0x1000<=addr<0x1100:
            return ('Type'+str(addr-0x1000)).encode().ljust(size,b'\0')
        self.assertTrue(0x6af898<=addr<0x6af898+8*228)
        return struct.pack('<4h',8,9,8,10)

    def roster(self):
        return self.stage.own_units(unit_budget=1700, text_budget_bytes=65536, encoding='cp1252')

    def test_roster_not_nearest_pinned_through_returns_and_release_after_reassignment(self):
        own = self.roster()
        a,b,c,near,far,building=own['units']
        self.assertEqual(near['gatherers'],{'mineral':0,'gas':1})
        self.assertEqual(far['gatherers'],{'mineral':1,'gas':0})
        self.assertEqual(own['unassigned_gatherers'],{'mineral':1,'gas':0})
        self.assertNotIn('gatherers',building)
        for row in (a,b,c):
            self.assertEqual(row['bounds_px'],[8,9,8,10])
            self.assertEqual(row['position_basis'],'gathering_site')
            self.assertNotIn('depot',row)
            self.assertFalse(self.stage.last_own_unit_eligibility[row['entity_token']])
        self.assertEqual(a['position'],{'x':480,'y':400})
        self.assertEqual(b['gathering'],'gas')
        self.auto._record([], 'own_units', own)
        for tick in range(1000,21000,1000):
            self.state['executed_tick']=tick
            self.x+=12
            records=[]
            self.auto._record(records,'own_units',self.roster())
            self.assertEqual(records,[])
        self.table[0]=(1,1,320,256,4)
        records=[]
        self.auto._record(records,'own_units',self.roster())
        change=records[-1]['result']['set']
        self.assertEqual(change['/units/'+a['entity_token']+'/position/x'],320)
        self.assertEqual(change['/units/'+near['entity_token']+'/gatherers/mineral'],1)
        self.assertEqual(change['/units/'+far['entity_token']+'/gatherers/mineral'],0)
        self.table.pop(0)
        self.table.pop(2)  # Second worker's receiving base is no longer eligible.
        fresh=self.roster()
        self.assertEqual(fresh['unassigned_gatherers'],{'mineral':1,'gas':1})
        self.assertNotIn('gatherers',fresh['units'][3])
        self.assertEqual(fresh['units'][0]['position'],{'x':self.x,'y':80})
        self.assertNotIn('gathering',fresh['units'][0])
        self.assertTrue(self.stage.last_own_unit_eligibility[a['entity_token']])
        records=[]
        self.auto._record(records,'own_units',fresh)
        self.assertIn('/units/'+a['entity_token']+'/position_basis',records[-1]['result']['remove'])

    def test_screen_preserves_meter_and_size_but_never_clicks_a_deposit_marker(self):
        self.state['operation']=15
        self.table=[(1,1,480,400,0)]
        view=self.stage.observe_view(unit_budget=1700)
        row=view['units'][0]
        self.assertEqual(row['gathering'],'mineral')
        self.assertEqual(row['position'],{'x':480,'y':400})
        self.assertEqual(row['bounds_px'],[8,9,8,10])
        for key in ('tile_position','observed_point','terrain_sample_position','stationary_s'):
            self.assertNotIn(key,row)
        self.auto._record([], 'observe_view',view)
        self.x=10
        self.state['executed_tick']=2088
        dynamic=self.stage._observe_units(unit_budget=1700)
        records=[]
        self.auto._record(records,'observe_view',dynamic,units_only=True)
        self.assertEqual(records,[])
        self.stage.selected_members_for_ticket=lambda *a,**kw:dict(owned=True,members=[row])
        selected=self.stage.select_at(entity_token=row['entity_token'])
        self.assertEqual(selected['status'],'selected')
        self.assertEqual(self.requests[-1][:3],('select',10,10))
        self.table=[(1,1,-1,-1,0)]
        self.assertIsNone(self.stage.observe_view(unit_budget=1)['units'][0]['position'])
        self.relation=3
        self.assertEqual(self.stage.observe_view(unit_budget=1)['status'],'rejected')
        self.table=[]
        enemy=self.stage.observe_view(unit_budget=1)['units'][0]
        self.assertNotIn('gathering',enemy)
        self.assertEqual(enemy['position'],{'x':11,'y':11})
        self.assertEqual(enemy['bounds_px'],[8,9,8,10])

    def test_failed_stale_and_uncorroborated_rows_cannot_disclose_data(self):
        valid=self.table[:]
        for value in [(0,1,3,3,0),(7,2,1,1,0),(3,1,10,10,0),(4,1,9,4,0),
                      (1,3,-1,-1,0),(1,0,30,50,0),(1,1,-1,12,0),(1,1,3072,60,0)]:
            self.table=[value,*valid[1:]]
            self.assertEqual(self.roster()['status'],'rejected',value)
        self.table=valid
        self.state['operation']=15
        self.assertEqual(self.roster()['status'],'rejected')
        self.state['operation']=38
        self.stage._client.harvest_address=None
        old=self.roster()
        self.assertNotIn('unassigned_gatherers',old)
        self.assertNotIn('gathering',old['units'][0])
        self.assertEqual(old['units'][0]['position'],{'x':30,'y':80})

    def test_complete_table_capacity_and_serial_guard(self):
        client=self.stage._client
        rows=[(index,1,40,80,0) for index in range(1,1701)]
        self.table=rows
        self.assertEqual(len(read_assignments(client,self.state,1700,38)),1700)
        with self.assertRaises(HarvestChanged):read_assignments(client,self.state,1699,38)
        self.table=rows+[(1701,1,0,0,0)]
        with self.assertRaises(HarvestChanged):read_assignments(client,self.state,1700,38)
        self.table=[rows[0]]
        header=self.read(0x3000000,20)
        entry=self.read(0x3000014,20)
        for response in ([header,entry,b'bad'], [header,entry[:-1]], [OSError('changed')]):
            client.reader.read=Mock(side_effect=response)
            with self.assertRaises(HarvestChanged):read_assignments(client,self.state,1,38)

    def test_public_action_dispatch_exclusive_filters_and_no_legacy_fallback(self):
        runtime=ReadyRuntime.__new__(ReadyRuntime)
        runtime._ready=lambda:True
        runtime.api=self.stage
        runtime.buttons={}
        self.assertEqual(Client.operations['select-gatherer'],49)
        for label,mode in (('mineral',1),('gas',2)):
            with patch('secrets.randbits',return_value=37):
                value=runtime.dispatch('select_at',{'gathering':label})
            self.assertEqual(self.requests[-1][:3],('select-gatherer',mode,37))
            self.assertEqual(value['status'],'selected')
            self.assertEqual(value['selection']['count'],1)
            wire=encode_public_frame({'type':'response','result':value})
            self.assertEqual(wire['result']['selection']['process_creation'],str(self.stage._creation))
        for args in ({'gathering':'both'},{'gathering':'mineral','add':True},
                     {'gathering':'gas','x':50,'y':80},{'gathering':'gas','entity_token':'entity:x'}):
            with self.assertRaises(ValueError):runtime.dispatch('select_at',args)
        self.assertEqual(len(self.requests),2)
        self.stage._client.harvest_address=None
        denied=runtime.dispatch('select_at',{'gathering':'gas'})
        self.assertFalse(denied['command_sent'])
        self.assertEqual(len(self.requests),2)
        for op,args in [('select_box',dict(x1=10,y1=20,x2=110,y2=120)),
                        ('select_at',dict(x=20,y=30)),('select_same_type',dict(x=15,y=18))]:
            self.assertEqual(runtime.dispatch(op,args)['status'],'selected')
        self.assertEqual(len(self.requests),5)

    def test_gathering_changes_refresh_without_guessing_from_actions_or_waiting_for_calm_scan(self):
        # Both a mineral worker and a gas worker are actually returning.
        # A third worker is waiting without a known receiver.
        self.revision=10
        client=self.stage._client
        client.harvest_revision=lambda:self.revision
        sent=[]
        auto=self.auto
        auto.runtime._ready=lambda:True
        auto.publish=lambda records,**kw:sent.extend(records)
        auto.configure({'view_wait_ms':500},calm_interval_ms=2000)
        records=[]
        initial=auto._read_roster(self.stage)
        auto._record(records,'own_units',initial)
        auto.publish(records)
        ids=[u['entity_token'] for u in initial['units']]
        sent.clear()
        def poll():
            auto.schedule.hint_at=0
            return auto.dynamic_step(blocked=True)
        # No new job yet, even if a move has been requested.
        self.x+=5
        self.assertIsNone(poll())
        self.assertFalse(sent)
        auto.delivery.next_due=float('inf')
        # The engine has now actually taken the mineral worker off the job.
        self.table.pop(0)
        self.revision+=1
        self.state['executed_tick']=120
        self.assertEqual(poll()['name'],'gatherer_change')
        self.assertEqual(len(sent),1)
        patch=sent.pop()['result']
        self.assertEqual(patch['set']['/units/'+ids[4]+'/gatherers/mineral'],0)
        self.assertEqual(patch['set']['/units/'+ids[0]+'/position/x'],self.x)
        self.assertIn('/units/'+ids[0]+'/gathering',patch['remove'])
        self.assertFalse(any(ids[3] in key for key in patch['set']))
        self.assertEqual(auto.last_own['units'][ids[3]]['gatherers']['gas'],1)
        self.table.pop(0)
        self.revision+=1
        self.state['pause']=1
        self.assertIsNone(poll())
        self.assertFalse(sent)
        self.state['pause']=0
        self.assertEqual(poll()['name'],'gatherer_change')
        self.assertEqual(sent.pop()['result']['set']['/units/'+ids[3]+'/gatherers/gas'],0)
        self.table.pop(0)
        self.revision+=1
        self.assertEqual(poll()['name'],'gatherer_change')
        self.assertEqual(sent.pop()['result']['set']['/unassigned_gatherers/mineral'],0)
        # No trigger propagates through a session change.
        self.revision+=1
        self.state['epoch']+=1
        self.assertIsNone(poll())
        self.assertFalse(sent)

    def test_revision_is_a_hint_and_must_not_be_an_assignment_or_a_receipt(self):
        client=Client.__new__(Client)
        self.assertIsNone(client.harvest_revision())
        client.harvest_address=0x3000000
        client.reader=Mock()
        client.reader.read.side_effect=[b'', OSError('unavailable'), struct.pack('<I',0xffffffff)]
        self.assertIsNone(client.harvest_revision())
        self.assertIsNone(client.harvest_revision())
        self.assertEqual(client.harvest_revision(),0xffffffff)
        client.reader.read.assert_called_with(client.harvest_address+34020,4)
        changes=iter((12,13,13))
        self.stage._client.harvest_revision=lambda:next(changes)
        self.auto.runtime._ready=lambda:True
        sent=[]
        self.auto.publish=lambda records,**kw:sent.extend(records)
        self.auto.configure({'view_wait_ms':500},calm_interval_ms=2000)
        records=[]
        self.auto._record(records,'own_units',self.auto._read_roster(self.stage))
        self.auto.publish(records)
        sent.clear()
        self.assertEqual(self.auto.dynamic_step(blocked=False)['name'],'gatherer_change')
        self.assertFalse(sent)

    def _selected_fixture(self, slots):
        self.auto.runtime.finished=self.auto.runtime.failed=False
        self.auto.publish=Mock()
        self.stage.resources=lambda:{'status':'observed','minerals':52,'gas':8}
        self.stage.resource_sites=lambda **kw:{'status':'unavailable'}
        self.auto.runtime.dispatch=lambda *args:{'status':'observed','buttons':[]}
        # In the ABI these pointers come from the GUI selection after the
        # engine's rectangle query. Their order is unrelated to census order.
        pool=0x5b2e68
        live=[pool+slot*0x148 for slot in slots]
        def selected_read(addr,n):
            if addr==0x684940:
                return struct.pack('<12I',*live,*([0]*(12-len(live))))
            if addr==0x4f30c0:return struct.pack('<I',1)
            for pointer in live:
                kind=self.rows[(pointer-pool)//0x148][0]
                values={pointer+0x4c:1,pointer+0xa5:0,pointer+0x64:kind,
                        pointer+8:34*256,pointer+0xdc:1,0x6abd38+kind*4:60*256,
                        0x6adb78+kind*2:0,0x6abb68+kind:0,0x6b0358+kind*4:0}
                if addr in values:return values[addr].to_bytes(n,'little')
            return self.read(addr,n)
        self.stage._client.reader.read=selected_read
        return live

    def test_same_worker_changes_jobs_before_feedback_without_reselecting(self):
        self._selected_fixture([0])
        self.revision=6
        self.stage._client.harvest_revision=lambda:self.revision
        old=self.roster()['units'][0]
        self.assertEqual(old['gathering'],'mineral')
        self.table[0]=(1,2,352,336,4)
        self.revision+=1
        self.state['executed_tick']=101
        selection=self.stage.select_at(gathering='gas')
        def feedback():
            message=self.auto.action_feedback({'op':'select_at','args':{'gathering':'gas'}},selection)
            self.assertTrue(message['selection']['fresh'])
            result=message['selection']['result']
            self.assertEqual(result['selection'],selection['selection'])
            row,=result['members']
            self.assertEqual(row['entity_token'],old['entity_token'])
            self.assertEqual(row['hp'],34)
            return row
        updated=feedback()
        self.assertEqual(updated['gathering'],'gas')
        self.assertEqual(updated['position'],{'x':352,'y':336})
        self.assertEqual(feedback(),updated)
        self.assertEqual([r[0] for r in self.requests].count('own-overview'),2)
        self.table[0]=(1,4,40,80,6)
        self.revision+=1
        builder=feedback()
        self.assertTrue(builder['constructing'])
        self.assertIn('construction_target',builder)
        self.assertNotIn('gathering',builder)
        self.table[0]=(1,5,-1,-1,0)
        self.revision+=1
        repair=feedback()
        self.assertTrue(repair['repairing'])
        self.assertNotIn('construction_target',repair)
        self.assertNotIn('constructing',repair)
        self.table.pop(0)
        self.revision+=1
        self.assertNotIn('repairing',feedback())
        self.assertEqual([r[0] for r in self.requests].count('select-gatherer'),1)

    def test_missing_worker_hint_falls_back_to_observation_not_a_job_guess(self):
        self._selected_fixture([0])
        self.stage._client.harvest_revision=lambda:None
        self.roster()
        self.table.pop(0)
        selection=self.stage.select_box(10,65,50,95)
        current=self.stage.selected_members_for_ticket(selection['selection'],reuse_own_snapshot=True)
        self.assertNotIn('gathering',current['members'][0])
        self.assertEqual([r[0] for r in self.requests].count('own-overview'),2)

    def test_legacy_selection_reuses_roster_without_worker_extension(self):
        self._selected_fixture([0])
        self.stage._client.harvest_address=None
        self.roster()
        selection=self.stage.select_box(10,65,50,95)
        current=self.stage.selected_members_for_ticket(selection['selection'],reuse_own_snapshot=True)
        worker,=current['members']
        self.assertNotIn('gathering',worker)
        self.assertEqual(worker['position'],{'x':30,'y':80})
        self.assertEqual([r[0] for r in self.requests].count('own-overview'),1)

    def test_rejected_refresh_does_not_validate_stale_worker_cache(self):
        self._selected_fixture([0])
        self.revision=0xffffffff
        self.stage._client.harvest_revision=lambda:self.revision
        self.roster()
        ticket=self.stage.select_box(10,65,50,95)['selection']
        self.revision=0
        self.table[0]=(1,2,352,336,4)
        self.state['operation']=15
        failed=self.stage.selected_members_for_ticket(ticket,reuse_own_snapshot=True)
        self.assertEqual(failed['reason'],'observation_changed_during_read')
        self.assertNotIn('members',failed)
        self.state['operation']=38
        current=self.stage.selected_members_for_ticket(ticket,reuse_own_snapshot=True)
        self.assertEqual(current['members'][0]['gathering'],'gas')
        self.assertEqual([r[0] for r in self.requests].count('own-overview'),3)
        self.state['epoch']+=1
        self.assertEqual(self.stage.selected_members_for_ticket(ticket,reuse_own_snapshot=True)['reason'],
                         'stale_epoch')

    def test_ordinary_mixed_box_uses_actual_members_even_when_not_in_position_patches(self):
        self.rows[2]=(0,2)  # Third row is a Marine in an ordinary mixed box.
        self.table.pop(2)
        self.state['selection_count']=2
        self.x=30
        census=self.roster()
        self.auto._record([], 'own_units', census)
        live=self._selected_fixture([2,0])
        def box(x1,x2):
            args=dict(x1=x1,y1=65,x2=x2,y2=95)
            result=self.stage.select_box(**args)
            self.assertEqual(result['selection']['count'],len(live))
            msg=self.auto.action_feedback({'op':'select_box','args':args},result)
            self.assertEqual(msg['status'],'ok',msg)
            selected=msg['selection']['result']
            self.assertEqual(selected['positions_observed_tick_ms'],99)
            return selected['members']
        members=box(10,50)
        self.assertEqual([m['entity_token'] for m in members],
                         [census['units'][j]['entity_token'] for j in (2,0)])
        self.assertEqual(members[1]['hp'],34)
        self.assertEqual(members[1]['gathering'],'mineral')
        self.assertEqual(members[1]['position'],{'x':480,'y':400})
        self.assertEqual(members[1]['bounds_px'],[8,9,8,10])
        self.assertNotIn('gathering',members[0])
        live.pop()
        self.state.update(selection_count=1,selection_generation=4)
        self.assertEqual(box(10,50),members[:1])
        live[:]=[0x5b2e68+0x148]
        self.state['selection_generation']=5
        self.assertEqual(box(150,210)[0]['gathering'],'gas')
        self.assertEqual([r[0] for r in self.requests].count('box'),3)
        self.assertNotIn('select-gatherer',[r[0] for r in self.requests])

    def test_no_match_is_not_an_ambiguous_click_and_neither_auto_retries(self):
        for value,expected in [('no_selectable_unit','rejected'),('queue_unconfirmed','outcome_unknown'),
                               (None,'outcome_unknown'),('ok','outcome_unknown')]:
            self.stage._request=Mock(return_value={'operation':'select-gatherer','result':value,
                'developer_after':self.state|{'selection_count':2}} if value else None)
            result=self.stage.select_at(gathering='gas')
            self.assertEqual(result['status'],expected)
            self.assertFalse(result['automatic_retry'])
            if expected=='rejected':
                self.assertFalse(result['command_sent'])
            self.stage._request.assert_called_once()
