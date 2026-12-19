"""Observed and learned upgrade levels are two independent pieces of evidence."""

import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage4 import Stage4, selected_panel_result
from tools.test_campaign_learning import sample


def profiles(kind):
    attack = dict(format=1, weapon=46 if kind == 44 else 48, group=12,
                  base=20 if kind == 44 else 9, increment=2 if kind == 44 else 1)
    result = {'armor': dict(format=1, group=4, base=2 if kind == 44 else 0, increment=1, extra=0),
              'ground_attack': attack}
    if kind == 43:
        result['air_attack'] = dict(attack)
    return result


def completed(attack, armor):
    grades = [0] * 61
    grades[12], grades[4] = attack, armor
    return 3, tuple(grades)


class OwnUpgradeGrades(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.dbfile = self.directory / 'panel.sqlite3'
        self.k = self.enterContext(closing(PanelKnowledge('game', self.dbfile)))
        self.api = Stage4.__new__(Stage4)
        self.api._knowledge = self.k
        self.api._pid, self.api._creation, self.api._epoch = 11, 42, 1
        self.api._client = SimpleNamespace(peek=lambda: {'epoch': 1, 'state': 3})
        self.snapshot = completed(2, 1)
        self.api._rules = SimpleNamespace(own_completed_grades=lambda: self.snapshot)
        self.outbox = DeliveryOutbox(self.enterContext(closing(sqlite3.connect(':memory:'))), 'game')
        self.runtime = SimpleNamespace(api=self.api, run_ref='current')
        self.auto = AutomaticInformation(self.runtime, self.outbox, None)
        self.k.remember_name(44, 'Zerg Guardian')
        self.k.remember_name(43, 'Zerg Mutalisk')
        self.k.commit()

    def learn(self, kind, channel, level, base, bonus, rule=None):
        self.k.learn(kind, channel, dict(upgrade=level, base=base, bonus=bonus),
                     rule or profiles(kind)[channel])
        self.k.commit()

    def view(self, kind=44, owner=3, rules=None):
        rules = rules or profiles(kind)
        groups = {ch: rule['group'] for ch, rule in rules.items()}
        self.api._sync_own_grades(self.snapshot)
        row = self.k.project(kind, owner, groups, rules)
        row['relation'] = 'own' if owner == 3 else 'enemy'
        self.k.commit()
        records = []
        dynamic = self.auto._reference_projection(records, 'observe_view',
            {'status': 'observed', 'units': [row]})['units'][0]
        return dynamic, records

    def read(self, kind=44):
        name = self.k.name(kind)
        token = self.k.token('type', kind)
        result = self.k.reference_read(name=name)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result, self.k.reference_read(token=token))
        return result['entry']

    def test_guardian_preserves_last_numbers_without_calling_them_current(self):
        self.learn(44, 'ground_attack', 0, 20, 0)
        self.learn(44, 'armor', 0, 2, 0)
        live, records = self.view()
        self.assertEqual((live['ground_attack_upgrade'], live['armor_upgrade']), (2, 1))
        self.assertNotIn('details', live)
        entry = self.read()
        stored = entry['sources']['observe_view:' + live['owner_token']]['facts']['details']
        self.assertEqual(stored['ground_attack'], dict(upgrade=0, base=20, bonus=0))
        self.assertEqual(stored['armor'], dict(upgrade=0, base=2, bonus=0))
        self.assertEqual(entry['own_upgrades'], dict(owner_token=live['owner_token'],
                         ground_attack_upgrade=2, armor_upgrade=1))
        self.assertEqual(records[-1]['result']['entries'][-1]['revision'], entry['revision'])
        self.learn(44, 'armor', 1, 2, 1)
        self.view()
        self.assertEqual(self.read()['own_upgrades']['details'], {'armor': dict(upgrade=1, base=2, bonus=1)})
        self.learn(44, 'ground_attack', 2, 20, 4)
        self.view()
        self.assertEqual(self.read()['own_upgrades']['details']['ground_attack'],
                         dict(upgrade=2, base=20, bonus=4))

    def test_mutalisk_offscreen_completion_before_next_view(self):
        self.snapshot = completed(1, 1)
        for ch in ('ground_attack', 'air_attack'):
            self.learn(43, ch, 1, 9, 1)
        self.learn(43, 'armor', 1, 0, 1)
        self.view(43)
        old = self.read(43)
        self.k.ack_reference_notices([n['identity'] for n in self.k.pending_reference_notices()])
        self.snapshot = completed(2, 1)
        events = dict(status='ok', events=[{'kind':'upgrade_completed','sequence':4}])
        records = []
        self.auto._record(records, 'events', events, append=True)
        entry = self.read(43)
        self.assertNotEqual(entry['revision'], old['revision'])
        grades = entry['own_upgrades']
        self.assertEqual((grades['ground_attack_upgrade'], grades['air_attack_upgrade']), (2, 2))
        self.assertEqual(grades['details'], {'armor':dict(upgrade=1,base=0,bonus=1)})
        self.assertEqual(entry['sources'], old['sources'])
        self.assertEqual(len(self.k.pending_reference_notices()), 1)
        self.assertEqual(self.k.pending_reference_notices()[0]['entry']['revision'],entry['revision'])
        self.auto._record([], 'events', events, append=True)
        self.assertEqual(self.read(43), entry)
        self.assertEqual(len(self.k.pending_reference_notices()), 1)

    def test_prior_and_future_grades_only_unlock_exact_profiles(self):
        for level in (0, 1, 2):
            self.learn(44, 'ground_attack', level, 20, level*2)
        self.learn(44, 'armor', 1, 2, 1)
        self.snapshot = completed(0, 0)
        self.view()
        self.assertEqual(self.read()['own_upgrades']['details'], {
            'ground_attack':dict(base=20,bonus=0,upgrade=0)})
        self.api._sync_own_grades(completed(2, 1))
        self.assertEqual(self.read()['own_upgrades']['details']['ground_attack']['bonus'],4)
        self.api._sync_own_grades(completed(1, 1))
        self.assertEqual(self.read()['own_upgrades']['details']['ground_attack']['bonus'],2)
        alternate = profiles(44)
        alternate['ground_attack']['increment'] = 7
        self.snapshot = completed(1, 1)
        self.view(rules=alternate)
        self.assertNotIn('ground_attack', self.read()['own_upgrades']['details'])
        self.assertNotIn('increment',json.dumps(self.read()))
        self.view()
        self.assertEqual(self.read()['own_upgrades']['details']['ground_attack']['bonus'],2)

    def test_offscreen_sibling_does_not_share_numbers_or_other_owners(self):
        self.snapshot = completed(0, 0)
        self.learn(43, 'ground_attack', 2, 9, 2)
        self.learn(44, 'ground_attack', 0, 20, 0)
        self.view(43)
        self.view()
        self.k.observe_grade(1,12,0)
        self.view(owner=1)
        prior = self.read()
        foreign_key = 'observe_view:' + self.k.token('owner',1)
        self.assertIn(foreign_key, prior['sources'])
        self.snapshot = completed(2, 1)
        self.view(43)
        self.assertEqual(self.read()['sources'][foreign_key],prior['sources'][foreign_key])
        self.assertEqual(self.k.grade(1,12),0)
        self.assertEqual(self.read()['own_upgrades']['ground_attack_upgrade'],2)
        self.assertNotIn('details',self.read()['own_upgrades'])
        self.assertEqual(self.read(43)['own_upgrades']['details']['ground_attack']['bonus'],2)

    def test_unknown_and_other_players_never_claim_own_levels(self):
        self.learn(44, 'ground_attack', 0, 20, 0)
        row = self.k.project(44, 1, {'ground_attack':12}, profiles(44))
        self.assertEqual(row['ground_attack_upgrade'],0)
        self.assertNotIn('details',row)
        self.k.observe_grade(1,12,0)
        self.view(owner=1)
        self.assertNotIn('own_upgrades',self.read())
        with self.k.observation_scope('another run'):
            self.assertEqual(self.k.reference_read(name='Zerg Guardian')['status'],'not_learned')
            self.assertIsNone(self.k.grade(3,12))
        self.assertEqual(self.k.grade(3,12),2)

    def test_previous_selection_marker_is_not_current_mastery(self):
        self.snapshot = completed(0,0)
        self.learn(44,'armor',0,2,0)
        self.learn(44,'ground_attack',0,20,0)
        self.k.mark_fully_known(44)
        view,_ = self.view()
        token = view['knowledge_token']
        owner = view['owner_token']
        src = 'selected_panel:' + owner
        self.k.remember_public_reference(token,'selected_panel',{'fully_known':True,
            'hp':{'maximum':150},'basic_commands':[{'slot':1,'name':'Move'}]},
            name='Zerg Guardian',owner_token=owner,merge_static=True)
        old = self.read()['sources'][src]
        self.assertTrue(self.k.reference_read()['entries'][0]['fully_known'])
        self.assertFalse(self.k.needs_learning(44,owned=True))
        self.api._sync_own_grades(completed(2,1))
        self.assertTrue(self.k.needs_learning(44,owned=True))
        self.assertNotIn('fully_known',self.k.reference_read()['entries'][0])
        after = self.read()['sources'][src]
        self.assertNotIn('fully_known',after['facts'])
        self.assertEqual(after['observed_at_utc'],old['observed_at_utc'])
        self.assertEqual(after['facts']['hp'],{'maximum':150})
        self.assertEqual(after['facts']['basic_commands'],old['facts']['basic_commands'])
        self.learn(44,'armor',1,2,1)
        self.assertTrue(self.k.needs_learning(44,owned=True))
        self.learn(44,'ground_attack',2,20,4)
        self.assertTrue(self.read()['sources'][src]['facts']['fully_known'])
        self.assertFalse(self.k.needs_learning(44,owned=True))

    def test_new_level_without_history_never_exposes_base(self):
        _,records = self.view()
        current = self.read()['own_upgrades']
        self.assertNotIn('details',current)
        self.assertTrue(records)
        self.assertFalse({'base','bonus','increment','weapon','group'} & set(current))
        self.assertFalse(self.k.db.execute('SELECT count(*) FROM learned_panel_v2').fetchone()[0])

    def test_selected_panel_and_late_completed_observation(self):
        self.learn(44,'armor',0,2,0)
        self.learn(44,'ground_attack',0,20,0)
        self.view()
        def panel(level,ready):
            data=sample(44,ready=ready)
            data.update(panel_owner=3,panel_armor_upgrade_id=4,panel_armor_level=1,panel_armor_bonus=1,
                        panel_ground_weapon=46,panel_ground_upgrade_id=12,panel_ground_level=level,
                        panel_ground_base=20,panel_ground_bonus=level*2)
            return selected_panel_result({'result':'ok','developer_after':data},self.k,
                        {'basic_commands':[],'skills':[]},profiles(44))['panel']
        early=panel(2,False)
        self.assertEqual(early['ground_attack_upgrade'],2)
        self.assertEqual(early['details']['ground_attack']['upgrade'],0)
        self.assertNotIn('fully_known',early)
        panel(1,True)
        self.assertEqual(self.k.grade(3,12),2)
        self.assertNotIn('ground_attack',self.read()['own_upgrades']['details'])
        panel(2,True)
        self.assertEqual(self.read()['own_upgrades']['details']['ground_attack']['bonus'],4)
        self.assertEqual(panel(2,False)['details']['ground_attack']['bonus'],4)

    def test_rollback_and_reopen_preserve_one_pending_revision(self):
        self.snapshot=completed(1,1)
        self.view()
        self.k.ack_reference_notices([n['identity'] for n in self.k.pending_reference_notices()])
        old=self.read()
        self.snapshot=completed(2,1)
        self.k.db.execute("""CREATE TEMP TRIGGER fail_notice BEFORE INSERT ON pending_public_reference_notice_v1
                              BEGIN SELECT RAISE(ABORT, 'notice failed'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError,'notice failed'):
            self.api.refresh_own_grades()
        self.assertEqual(self.read(),old)
        self.assertEqual(self.k.grade(3,12),1)
        self.k.db.execute('DROP TRIGGER fail_notice')
        self.assertTrue(self.api.refresh_own_grades())
        fresh=self.read()
        self.assertNotEqual(old['revision'],fresh['revision'])
        pending=self.k.pending_reference_notices()
        self.assertEqual(len(pending),1)
        with closing(PanelKnowledge('game', self.dbfile)) as other:
            self.assertEqual(other.reference_read(token=fresh['token'])['entry'],fresh)
            other.notice_run_ref='current'
            other.sync_own_grades(*self.snapshot)
            other.commit()
            self.assertEqual(other.pending_reference_notices(),pending)
        with self.assertRaisesRegex(RuntimeError,'offline'):
            self.auto.flush_reference_notices(lambda records: (_ for _ in ()).throw(RuntimeError('offline')))
        self.assertEqual(self.k.pending_reference_notices(),pending)
        def publish(records):
            self.outbox.enqueue({'type':'information','run_ref':'current','records':records},
                {'public_results':[{'op':r['source'],'result':r['result']} for r in records]})
        self.auto.flush_reference_notices(publish)
        self.auto.flush_reference_notices(publish)
        self.assertFalse(self.k.pending_reference_notices())
        self.assertEqual(len(list(self.outbox.pending())),1)

    def test_mismatched_epoch_or_unstable_grades_never_publish(self):
        self.snapshot=completed(1,1)
        self.view()
        old=self.read()
        self.snapshot=completed(2,1)
        self.api._client.peek=lambda:dict(epoch=2,state=3)
        self.assertFalse(self.api.refresh_own_grades())
        self.api._client.peek=lambda:dict(epoch=1,state=3)
        versions=iter([self.snapshot,completed(3,1)])
        self.api._rules.own_completed_grades=lambda:next(versions)
        self.assertFalse(self.api.refresh_own_grades())
        self.assertEqual(self.read(),old)

    def test_real_view_decode_then_empty_camera_without_selection(self):
        from struct import pack
        from scapi.panel_rules import PanelRules
        from tools.test_campaign_learning import Memory
        memory=Memory()
        memory.put(0x4f30c0,'I',3)
        memory.put(0x6ae500+44,'B',2)
        memory.put(0x6b00a0+44,'B',4)
        memory.put(0x6b1988+46,'B',12)
        memory.put(0x6b0e28+46,'B',1)
        memory.put(0x6b1e30+46*2,'H',20)
        memory.put(0x6b16e8+46*2,'H',2)
        state=dict(game_base=0x400000,epoch=1,view_address=0x800000,view_count=1,
                   camera_x=0,camera_y=0,width_tiles=96,height_tiles=96,
                   view_serial=3,completed_serial=4,executed_tick=500)
        row=pack('<Iii13IiiiI',144,50,80,1,0,0,0,32,44,3,12,61,4,46,130,1,0,50,80,1)
        def read(addr,size):
            if addr==state['view_address']:
                self.assertEqual(size,len(row))
                return row
            return memory.read(addr,size)
        self.api._client=SimpleNamespace(protocol_version=27,reader=SimpleNamespace(read=read),
                                         peek=state.copy)
        self.api._request=lambda *args: {'result':'ok','developer_after':state.copy()}
        self.api._view_attachment=lambda _:{'status':'observed','terrain':{
            'cells':[], 'entity_identity':'scope_salted_entity_token'}}
        self.api._rules=PanelRules(memory,0x400000)
        self.learn(44,'ground_attack',0,20,0)
        self.learn(44,'armor',1,2,1)
        memory.put(0x50d018+3*46+4,'B',1)
        first=self.api.observe_view(unit_budget=1)
        self.assertEqual(first['units'][0]['ground_attack_upgrade'],0)
        self.auto._record([], 'observe_view', first)
        old=self.read()
        self.assertEqual(old['own_upgrades']['details']['ground_attack']['upgrade'],0)
        self.k.ack_reference_notices([n['identity'] for n in self.k.pending_reference_notices()])
        state.update(view_count=0,executed_tick=700)
        memory.put(0x50d018+3*46+12,'B',2)
        self.k.db.execute("CREATE TEMP TRIGGER reject_notice BEFORE INSERT ON pending_public_reference_notice_v1 BEGIN SELECT RAISE(ABORT, 'bad notice'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError,'bad notice'):
            self.api.observe_view(unit_budget=1)
        self.assertEqual(self.read(),old)
        self.k.db.execute('DROP TRIGGER reject_notice')
        self.assertEqual(self.api.observe_view(unit_budget=1)['units'],[])
        self.assertEqual(len(self.k.pending_reference_notices()),1)
        latest=self.read()
        self.assertEqual(latest['own_upgrades']['ground_attack_upgrade'],2)
        self.assertEqual(latest['own_upgrades']['details']['armor']['bonus'],1)
        self.assertNotIn('ground_attack',latest['own_upgrades']['details'])
        self.assertEqual(old['sources'],latest['sources'])

    def test_completed_upgrade_reaches_later_roster_without_view(self):
        from scapi.panel_rules import PanelRules
        from tools.test_campaign_learning import Memory
        from tools import test_harvesting as roster_fixture
        fixture=roster_fixture.WorkerObservations()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.rows=[(44,2)]
        fixture.table=[]
        fixture.state['own_count']=1
        memory=Memory()
        memory.put(0x4f30c0,'I',3)
        memory.put(0x6ae418+44,'B',46)
        memory.put(0x6ada90+44,'B',130)
        memory.put(0x6b00a0+44,'B',4)
        memory.put(0x6b1988+46,'B',12)
        memory.put(0x6b0e28+46,'B',1)
        memory.put(0x6b1e30+46*2,'H',20)
        memory.put(0x6b16e8+46*2,'H',2)
        memory.put(0x50d018+3*46+12,'B',2)
        memory.put(0x50d018+3*46+4,'B',1)
        fixture.stage._rules=PanelRules(memory,0x400000)
        k=fixture.stage._knowledge
        k.learn(44,'ground_attack',dict(base=20,bonus=4,upgrade=2),profiles(44)['ground_attack'])
        k.commit()
        fixture.stage._sync_own_grades(completed(2,1))
        self.assertEqual(k.reference_read(name='Type44')['status'],'not_learned')
        unit=fixture.roster()['units'][0]
        ref=k.reference_read(token=unit['type_token'])['entry']
        current=ref['own_upgrades']
        self.assertEqual(current['ground_attack_upgrade'],2)
        self.assertEqual(current['armor_upgrade'],1)
        self.assertNotIn('air_attack_upgrade',current)
        self.assertEqual(current['details']['ground_attack'],dict(base=20,bonus=4,upgrade=2))
        self.assertNotIn('armor',current['details'])
        self.assertEqual(k.reference_read(name='Type44')['entry'],ref)
        self.assertEqual(fixture.requests[0][0],'own-overview')
        k.mark_fully_known(44)
        self.assertNotIn('unlearned',fixture.roster()['units'][0])
        memory.put(0x50d018+3*46+12,'B',3)
        self.assertTrue(fixture.roster()['units'][0]['unlearned'])

    def test_same_page_alert_and_waiting_control_paths(self):
        self.snapshot=completed(0,0)
        self.view()
        self.snapshot=completed(2,1)
        result=[]
        def emit(records, **kwargs):
            result.append((self.read()['own_upgrades']['ground_attack_upgrade'],records))
        self.auto.publish=emit
        page=dict(events=[dict(kind='upgrade_completed',sequence=5),
                          dict(kind='own_under_attack',sequence=6,offscreen=True,location_alert=True)],
                  next_cursor=6,last_sequence=6,has_more=False)
        self.runtime.events=SimpleNamespace(read=lambda **kwargs:page,head=lambda:{'last_sequence':6})
        self.assertTrue(self.auto.publish_location_alert_page(page))
        self.assertEqual(result[-1][0],2)
        self.assertTrue(any(r['source']=='events' for r in result[-1][1]))
        self.snapshot=completed(3,1)
        self.auto.pump_events_only()
        self.assertEqual(result[-1][0],2)
        self.auto.pump_events_only(refresh_grades=True)
        self.assertEqual(result[-1][0],3)

    def test_shared_exact_reuse_isolated_scope_and_zero(self):
        shared=self.directory/'shared.db'
        with closing(PanelKnowledge('earlier', shared_path=shared)) as writer:
            writer.learn(44, 'ground_attack',dict(upgrade=0,base=20,bonus=0),profiles(44)['ground_attack'])
            writer.learn(44, 'ground_attack',dict(upgrade=2,base=20,bonus=4),profiles(44)['ground_attack'])
            writer.commit()
        for mode in ('official_standard','isolated_scope'):
            with self.subTest(mode=mode), closing(PanelKnowledge('next', shared_path=shared,knowledge_mode=mode)) as k:
                k.remember_name(44,'Zerg Guardian')
                self.assertIsNone(k.grade(3,12))
                for level in (2,0):
                    k.sync_own_grades(*completed(level,1))
                    k.project(44,3,{'ground_attack':12},profiles(44))
                    k.commit()
                    result=k.reference_read(name='Zerg Guardian')['entry']['own_upgrades']
                    self.assertEqual(result['ground_attack_upgrade'],level)
                    if mode=='official_standard':
                        self.assertEqual(result['details']['ground_attack']['bonus'],level*2)
                    else:
                        self.assertNotIn('details',result)

    def test_late_panel_cannot_rebind_current_map_values_even_after_reopen(self):
        from unittest.mock import patch
        from scapi.automatic_panel import drain_completed
        api=self.api
        api._client=SimpleNamespace(protocol_version=27,address=88,
            reader=SimpleNamespace(read=lambda address,size: bytes(size)),
            peek=lambda:dict(auto_panel_fault=0,auto_panel_sequence=1,auto_panel_ack=0,
                             auto_panel_address=9,auto_panel_bytes=128),
            _write=lambda address,b:None)
        scope=f'{api._pid}:{api._creation}:88:1'
        api._knowledge=k=self.enterContext(closing(PanelKnowledge(scope,self.dbfile)))
        k.remember_name(44,'Zerg Guardian')
        newer=profiles(44)
        newer['ground_attack']['increment']=7
        k.sync_own_grades(*completed(2,1))
        k.observe_own_profiles(44,3,newer)
        k.commit()
        data=sample(44,ready=True)
        data.update(panel_owner=3,panel_armor_upgrade_id=4,panel_armor_level=1,panel_armor_bonus=1,
                    panel_ground_weapon=46,panel_ground_upgrade_id=12,panel_ground_level=2,
                    panel_ground_base=20,panel_ground_bonus=4)
        decoded=dict(sequence=1,tick=99,state=data,card=None,profiles=profiles(44),
                     weapon_names={},weapon_evidence={},incomplete_building=False,
                     status_text=None,work_progress=None,name='Zerg Guardian',build_options_status=None,
                     build_options=None,hatching_target=None,card_status='unavailable')
        with patch('scapi.automatic_panel.decode_completed',return_value=decoded):
            drain_completed(api,encoding='cp1252')
        self.assertEqual(k.pending_observations()['pending'],1)
        self.assertTrue(k.matches(44,'ground_attack',dict(base=20,bonus=4,upgrade=2),
                                  profiles(44)['ground_attack']))
        for store in (k,self.enterContext(closing(PanelKnowledge(scope,self.dbfile)))):
            store.sync_own_grades(*completed(2,1))
            self.assertEqual(store.profiles(44,3)['ground_attack'],newer['ground_attack'])
            current=store.reference_read(name='Zerg Guardian')['entry']['own_upgrades']
            self.assertEqual(current['ground_attack_upgrade'],2)
            self.assertNotIn('ground_attack',current.get('details',{}))

    def test_concurrent_reader_sees_both_new_grade_and_notice_or_neither(self):
        from threading import Event, Thread
        self.snapshot=completed(1,1)
        self.view()
        self.k.ack_reference_notices([row['identity'] for row in self.k.pending_reference_notices()])
        previous=self.read()['revision']
        token=self.k.token('type',44)
        ready,run,seen=Event(),Event(),Event()
        observed=[]
        def reader():
            with closing(sqlite3.connect(self.dbfile)) as db:
                db.execute('PRAGMA query_only=ON')
                ready.set()
                if not run.wait(5):
                    return
                payload,count=db.execute("""SELECT payload,
                    (SELECT COUNT(*) FROM pending_public_reference_notice_v1 WHERE scope='game')
                    FROM public_reference_v1 WHERE scope='game' AND token=?""",(token,)).fetchone()
                observed.append((json.loads(payload)['revision'],count))
                seen.set()
        t=Thread(target=reader)
        t.start()
        self.addCleanup(t.join,5)
        self.assertTrue(ready.wait(5))
        with self.k.transaction():
            self.api._sync_own_grades(completed(2,1))
            run.set()
            self.assertTrue(seen.wait(5))
            self.assertEqual(observed,[(previous,0)])
        current=self.read()
        self.assertNotEqual(current['revision'],previous)
        self.assertEqual([row['entry']['revision'] for row in self.k.pending_reference_notices()],
                         [current['revision']])

    def test_no_research_start_or_grade_churn_creates_notices(self):
        self.snapshot=completed(1,1)
        self.view()
        old=self.read()
        self.k.ack_reference_notices([n['identity'] for n in self.k.pending_reference_notices()])
        self.snapshot=completed(2,1)
        self.auto._record([], 'events', dict(events=[{'kind':'research_completed'}]),append=True)
        self.assertEqual(self.read(),old)
        self.snapshot=completed(1,1)
        writes=self.k.db.total_changes
        for _ in range(100):
            self.assertTrue(self.api.refresh_own_grades())
            self.view()
        self.assertEqual(self.k.db.total_changes,writes)
        self.assertEqual(self.k.pending_reference_notices(),[])
        self.assertEqual(self.read(),old)
