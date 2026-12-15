"""Campaign panel regression tests. UI memory and outbox are isolated."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from scapi.actions import SelectionTicket
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
from scapi.automatic_panel import decode_completed
from scapi.panel_card import (BASIC_ACTIONS, PanelText, TextBudgetRequired,
                              selected_own_types, visible_egg_hatch)
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage4 import Stage4, _needs_learning, selected_panel_result
from scapi.stage5 import Stage5
from tools.stage5_client import Client, State


def sample(kind, owned=True, ready=True, visual=0):
    return dict(panel_type=kind,panel_available=1,panel_owned=owned,panel_owner=0 if owned else 1,
                panel_armor_level=0,panel_armor_base=2,panel_armor_bonus=0,panel_armor_upgrade_id=0,
                panel_ground_upgrade_id=61,panel_air_upgrade_id=61,panel_ground_weapon=130,
                panel_air_weapon=130,panel_hp=150,panel_max_hp=200,panel_has_health=1,panel_visual=visual,
                panel_rescuable=0,panel_has_energy=0,panel_has_shields=0,panel_name_address=0,
                game_base=0x400000,details_ready=ready,selection_count=1,selection_generation=1,
                epoch=1,camera_x=0,camera_y=0,details_started_tick=12,details_active=1,completed_serial=1)


class Memory:
    def __init__(self):
        self.data=bytearray(0x300000)

    def put(self,address,fmt,*values):
        struct.pack_into('<'+fmt,self.data,address-0x400000,*values)

    def read(self,address,count):
        return bytes(self.data[address-0x400000:address-0x400000+count])

    def egg(self,kind,percent):
        actor=0x5b2e68
        self.put(0x684940,'I',actor)
        self.put(0x68d2f8,'I',actor)
        self.put(actor+0x64,'H',36)
        self.put(actor+0x98,'H',kind)
        self.put(0x68ca6c,'B',10)
        self.put(0x68ca68,'I',0x500000)
        self.put(0x500042,'I',0x500100)
        self.put(0x500100,'I',0x500200)
        self.put(0x500118,'I4xH2xH',8,16,percent)
        self.put(0x500218,'I4xH2xHI',8,17,2,0x500300)
        self.put(0x500304,'3H',kind,3,kind)
        self.put(0x68d344,'I',0x501000)
        self.put(0x501000,'H',500)
        self.put(0x501000+2*(kind+1),'H',1100)
        self.put(0x501000+1100,'12s',b'Drone' if kind==41 else b'Zergling')


class CampaignLearning(unittest.TestCase):
    def setUp(self):
        api=self.api=Stage5.__new__(Stage5)
        api._pid,api._creation,api._epoch=33,134389552027987843,1
        api._client=SimpleNamespace(address=888,protocol_version=Client.protocol_version)
        self.scope=f'{api._pid}:{api._creation}:{api._client.address}:{api._epoch}'
        api._knowledge=self.k=self.enterContext(closing(PanelKnowledge(self.scope)))
        self.runtime=SimpleNamespace(run_ref='one',api=api)
        self.auto=AutomaticInformation(self.runtime,None,None)
        self.empty={'basic_commands':[],'skills':[]}
        self.normal={'basic_commands':[{'slot':1,'name':'Move','enabled':True}],
                     'skills':[{'slot':9,'name':'Burrow'}]}

    def learn(self,state,card=None,**options):
        result=selected_panel_result({'result':'ok','developer_after':state},self.k,card,**options)
        records=[]
        self.auto._record(records,'selected_panel',result)
        return result['panel'],records

    def detail(self,kind):
        return self.k.client_learning_detail(self.k.token('type',kind))

    def test_foreign_completes_only_stats_and_first_owned_dwell_completes_card(self):
        for kind in (35,36,41,162):
            with self.subTest(kind=kind):
                self.assertTrue(_needs_learning(self.k,kind,owned=False))
                panel,_=self.learn(sample(kind,False))
                self.assertNotIn('fully_known',panel)
                self.assertFalse(_needs_learning(self.k,kind,owned=False))
                self.assertTrue(_needs_learning(self.k,kind,owned=True))
                self.assertEqual(self.detail(kind)['learning_status'],'partial_learned')
                self.assertNotIn('fully_known',self.learn(sample(kind,ready=False),self.empty)[0])
                self.assertTrue(self.learn(sample(kind),self.empty)[0]['fully_known'])
                self.assertFalse(_needs_learning(self.k,kind,owned=True))
                self.assertEqual(self.detail(kind)['learning_status'],'fully_known')
        for kind in (73,85):
            self.assertFalse(_needs_learning(self.k,kind,owned=True))
            self.assertFalse(self.k.needs_learning(kind,owned=False))

    def test_larva_and_egg_once_plain_cancel_and_repeated_enabled_changes(self):
        for kind,name in [(35,'Morph'),(36,'ESC - Cancel Morph')]:
            card={'basic_commands':[{'slot':9,'name':name,'enabled':True}], 'skills':[]}
            if kind==35:card['production_options']=[{'slot':1,'name':'Morph to Drone'}]
            first,records=self.learn(sample(kind),card)
            self.assertTrue(first['fully_known'])
            marker=self.detail(kind)['learned']['marked_fully_known_at_utc']
            self.assertIn('knowledge_updates',[row['source'] for row in records])
            card['basic_commands'][0]['enabled']=False
            current,rows=self.learn(sample(kind),card)
            self.assertNotIn('knowledge_updates',[row['source'] for row in rows])
            self.assertEqual(marker,self.detail(kind)['learned']['marked_fully_known_at_utc'])
            self.assertNotIn('temporary_card',current)
            self.assertFalse(self.k.needs_learning(kind,owned=True))

    def test_burrow_submenu_and_unpowered_do_not_replace_regular_card(self):
        self.assertIn(0x47af40,BASIC_ACTIONS)
        self.learn(sample(41),self.normal)
        previous=self.detail(41)
        facts=self.k.reference_facts(self.k.token('type',41),'selected_panel',owner_token=self.k.token('owner',0))
        caps=self.k.unit_capabilities(41)
        for label in ('Unburrow','ESC - Cancel'):
            temporary={'basic_commands':[{'slot':9,'name':label}],'skills':[]}
            panel,records=self.learn(sample(41,visual=0x10000),temporary)
            self.assertTrue(panel['temporary_card'] and panel['fully_known'])
            self.assertEqual(panel['basic_commands'],temporary['basic_commands'])
            self.assertEqual(self.detail(41),previous)
            self.assertEqual(self.k.unit_capabilities(41),caps)
            self.assertNotIn('knowledge_updates',[row['source'] for row in records])
        self.assertEqual(self.k.reference_facts(self.k.token('type',41),'selected_panel',
                         owner_token=self.k.token('owner',0)),facts)
        self.assertTrue(self.learn(sample(41),self.normal)[0]['fully_known'])
        self.assertNotIn('fully_known',self.learn(sample(162),self.empty,status_text='Unpowered')[0])
        catalog={row['token']:row for row in self.k.client_learning_catalog()['entries']}
        self.assertEqual(catalog[self.k.token('type',162)]['learning_status'],'partial_learned')
        self.assertTrue(self.k.needs_learning(162,owned=True))
        self.assertNotIn('fully_known',self.learn(sample(162,ready=False),self.empty)[0])
        self.assertTrue(self.learn(sample(162),self.empty)[0]['fully_known'])
        self.assertTrue(self.learn(sample(162),self.empty,status_text='Unpowered')[0]['fully_known'])
        self.assertFalse(self.k.needs_learning(162,owned=True))

    def test_incomplete_missing_card_and_legacy_stats_are_not_owned_completion(self):
        self.assertNotIn('fully_known',self.learn(sample(162,visual=0x30000),self.empty)[0])
        self.assertFalse(self.k.is_owned_card_known(162))
        self.assertNotIn('fully_known',self.learn(sample(162))[0])
        self.assertTrue(self.k.is_stats_known(162))
        self.assertFalse(self.k.is_owned_card_known(162))
        self.k.db.execute('INSERT INTO learned_unit_fully_known_v1 VALUES (?,?)',(111,'legacy'))
        self.assertEqual(self.detail(111)['learning_status'],'partial_learned')
        self.assertTrue(self.k.needs_learning(111,owned=True))
        self.k.skills(111,[],learn=True)
        self.assertEqual(self.detail(111)['learning_status'],'fully_known')
        self.assertFalse(self.k.needs_learning(111,owned=True))

    def test_group_burrow_and_normal_two_second_label_learning(self):
        memory=Memory();second=0x5b2e68+0x148
        memory.put(0x684940,'II',0x5b2e68,second)
        memory.put(0x5b2e68+0x64,'H',41);memory.put(second+0x64,'H',41)
        state=dict(game_base=0x400000,selection_count=2,selection_generation=1,epoch=1,active=True)
        for tick,burrowed in [(0,True),(2000,True),(2010,False),(4009,False),(4010,False)]:
            memory.put(second+0xdc,'B',16 if burrowed else 0)
            kinds,stamp=selected_own_types(memory,state)
            state['real_tick']=tick
            self.api._observe_group_command_card(state,kinds,stamp,[(9,'Test label')],[],[])
            self.assertEqual(bool(self.k.known_skill_name(kinds,9,'Test label')),tick>=4010)
            self.assertFalse(self.k.is_owned_card_known(41))

    def test_live_panel_hatch_target_progress_first_tick_and_selection_replacement(self):
        memory=Memory();self.api._client.reader=memory
        state=sample(36,ready=False)
        self.api._client.peek=lambda:state.copy()
        self.api._rules=SimpleNamespace(own_completed_grades=lambda:(0,(0,)*61),
                                       profiles=lambda *_:{'armor':{'base':2}})
        def request(op,x,y,epoch,selection):
            return {'result':'ok','developer_after':state.copy()}
        self.api._request=request
        def panel():
            ticket=SelectionTicket(33,self.api._creation,1,state['selection_generation'],1)
            result=Stage4.selected_panel(self.api,ticket,text_budget_bytes=512,encoding='cp1252')
            self.assertEqual(result['status'],'observed')
            rows=[]
            self.auto._record(rows,'selected_panel',result)
            return result['panel']
        for kind,percent,name in [(41,0,'Drone'),(37,100,'Zergling')]:
            state['selection_generation']+=1
            memory.egg(kind,percent)
            observed=panel()
            self.assertEqual(observed['hp']['current'],150)
            self.assertEqual(observed['hatching_target'],name)
            self.assertEqual(observed['work_progress']['percent'],percent)
            self.assertNotIn('fully_known',observed)
        memory.put(0x5b2e68+0x98,'H',41)
        self.assertNotIn('hatching_target',panel())
        memory.put(0x5b2e68+0x64,'H',35)
        state['panel_type']=35
        self.assertNotIn('work_progress',panel())
        memory.put(0x5b2e68+0x64,'H',37)
        state['panel_type']=37
        self.assertNotIn('hatching_target',panel())

    def test_egg_visibility_map_override_malformed_and_budget_guards(self):
        memory=Memory();memory.egg(41,50)
        def read(state=None,budget=512):
            return visible_egg_hatch(memory,state or sample(36),PanelText(memory,budget,'cp1252'))
        self.assertEqual(read(sample(36,False)),(None,None))
        self.assertEqual(read(dict(sample(36),selection_count=2)),(None,None))
        memory.put(0x6af170+2*41,'H',1)
        memory.put(0x63ca94,'I',0x503000)
        memory.put(0x503000,'HH12s',1,4,b'Scenario')
        self.assertEqual(read()[0],'Scenario')
        with self.assertRaises(TextBudgetRequired):read(budget=2)
        memory.put(0x500124,'H',101)
        with self.assertRaises(RuntimeError):read()
        memory.put(0x500124,'H',7)
        memory.put(0x500218,'I',0)
        self.assertEqual(read(),(None,None))
        memory.put(0x500100,'I',0x500100)
        with self.assertRaises(RuntimeError):read()

    @unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'),'set SCAPI_TEST_TCC for x86 capture')
    def test_native_snapshots_through_host_drain_and_durable_outbox_with_failed_handoff(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory(dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT'))))
        exe=folder/'fixture.exe'
        source=Path(__file__).with_name('test_campaign_learning_native.c').resolve()
        subprocess.run([os.environ['SCAPI_TEST_TCC'],'-Wall','-Werror',source,'-o',exe,'-luser32'],
                       cwd=folder,check=True,timeout=30)
        subprocess.run([exe],cwd=folder,check=True,timeout=10)
        box=DeliveryOutbox(self.enterContext(closing(sqlite3.connect(':memory:'))),'isolated')
        fail=True
        def publish(records,**options):
            if fail:raise RuntimeError('isolated outbox failure')
            effects={'public_results':[{'op':r['source'],'result':r['result']} for r in records]}
            box.enqueue({'type':'information','run_ref':'one','records':records},effects,**options)
        auto=AutomaticInformation(self.runtime,box,publish)
        ack=0
        def write(offset,raw):
            nonlocal ack
            self.assertEqual(offset,State.auto_panel_ack.offset)
            ack,=struct.unpack('<I',raw)
            self.assertEqual(self.k.pending_observations()['pending'],1)
        client=self.api._client
        client._write=write
        for seq,file in enumerate(('egg-1','egg-2','unpowered','powered','unpowered-again'),1):
            raw=(folder/(file+'.bin')).read_bytes()
            self.assertEqual(decode_completed(raw,encoding='cp1252')['sequence'],seq)
            client.reader=SimpleNamespace(read=lambda addr,n:raw[:n])
            client.peek=lambda:dict(auto_panel_fault=0,auto_panel_sequence=seq,auto_panel_ack=ack,
                                    auto_panel_address=10,auto_panel_bytes=len(raw))
            if fail:
                with self.assertRaisesRegex(RuntimeError,'isolated outbox failure'):auto.flush_learning()
                self.assertEqual(self.k.pending_observations()['pending'],1)
                self.assertTrue(self.k.pending_reference_notices())
                fail=False
            auto.flush_learning()
            self.assertEqual(ack,seq)
            self.assertEqual(self.k.pending_observations()['pending'],0)
            self.assertFalse(self.k.pending_reference_notices())
            if seq==3:
                self.assertEqual(self.detail(162)['learning_status'],'partial_learned')
                self.assertTrue(self.k.needs_learning(162,owned=True))
                self.assertIsNone(self.k.unit_capabilities(162))
            elif seq>=4:
                self.assertFalse(self.k.needs_learning(162,owned=True))
        records=[record for key,msg,_,received in box.pending() for record in msg['records']]
        panels=[r['result']['panel'] for r in records if r['source']=='selected_panel']
        self.assertEqual(len(panels),5)
        self.assertEqual([(p['hatching_target'],p['work_progress']['percent']) for p in panels[:2]],
                         [('Drone',32),('Zergling',89)])
        self.assertTrue(all(p['hp']=={'current':150} for p in panels))
        self.assertEqual(panels[2]['status_text'],'Unpowered')
        self.assertNotIn('fully_known',panels[2])
        self.assertTrue(panels[3]['fully_known'] and panels[4]['fully_known'])
        token=self.k.token('type',36)
        notices=[n for r in records if r['source']=='knowledge_updates' for n in r['result']['entries']]
        self.assertEqual(sum(n['token']==token for n in notices),1)
        facts=self.k.reference_facts(token,'selected_panel',owner_token=self.k.token('owner',0))
        self.assertEqual(facts['hp'],{'maximum':200})
        self.assertNotIn('hatching_target',facts)
        self.assertNotIn('work_progress',facts)
        self.assertTrue(self.k.is_owned_card_known(36))
        for key,msg,_,received in box.pending():
            self.assertFalse(received)
            box.receive(key);box.processed(key)
        self.assertFalse(box.has_pending())


if __name__=='__main__':unittest.main()
