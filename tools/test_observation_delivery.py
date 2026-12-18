"""Offline full state -> immutable SQLite -> independently applied model receipts."""

from copy import deepcopy
import sqlite3
from types import SimpleNamespace
import unittest

from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
from scapi.stage5 import Stage5


TOKEN = 'entity:0123456789abcdef'


def unit(x=1, y=2, **extra):
    return dict(entity_token=TOKEN, name='observed', type_token='type:test',
                position={'x':x, 'y':y}, position_basis='unit_center',
                relation='enemy', movement_domain='ground', bounds_px=[8,9,8,10],
                visible_states=[]) | extra


def apply(base, record):
    if record['update'] == 'replace':
        return deepcopy(record['result'])
    result = deepcopy(base)
    change = record['result']
    for path in [*change['remove'], *change['set']]:
        *keys, key = path[1:].split('/')
        node = result
        for child in keys:
            node = node[int(child) if isinstance(node, list) else child]
        if path in change['remove']:
            del node[key]
        else:
            node[int(key) if isinstance(node, list) else key] = deepcopy(change['set'][path])
    return result


class TestDelivery(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.outbox = DeliveryOutbox(self.db, 'profile')
        self.now = 0.0
        self.state = dict(epoch=1, active=1, tile_pointer=10, width_tiles=128, height_tiles=128)
        api = SimpleNamespace(_client=SimpleNamespace(peek=lambda: self.state.copy()),
                              _pid=2, _epoch=1, _creation=134389552027987844,
                              _observe_units=lambda **kw: None)
        self.runtime = SimpleNamespace(run_ref='a', api=api)
        self.records = []
        self.confirmed = {}
        self.fail_write = False
        self.auto = AutomaticInformation(self.runtime, self.outbox, self.enqueue)
        self.auto.configure({'view_wait_ms':500}, calm_interval_ms=2000)
        self.delivery = self.auto.delivery
        self.delivery._clock = lambda:self.now

    def enqueue(self, rows, **kwargs):
        if self.fail_write:
            raise OSError('fixture disk error')
        wire = [{k:v for k,v in r.items() if k != '_delivery_result'} for r in rows]
        effects = {'public_results':[dict(op=r['source'],result=r.get('_delivery_result',r['result'])) for r in rows]}
        self.outbox.enqueue({'type':'information','records':wire}, effects, **kwargs)
        self.records.extend(deepcopy(wire))

    def acknowledge(self):
        for index, message, effects, received in self.outbox.pending():
            self.assertFalse(received)
            for record, effect in zip(message['records'], effects['public_results'], strict=True):
                source = record['source']
                if source in ('observe_view','own_units'):
                    current = apply(self.confirmed.get(source), record)
                    self.assertEqual(current, effect['result'])
                    self.confirmed[source] = current
            self.outbox.receive(index)
            self.outbox.processed(index)

    def sample(self, tick, rows, source='observe_view', result=None):
        self.now = tick / 1000
        changes = []
        current = dict(status='observed', observed_tick_ms=tick, units=deepcopy(rows))
        if source == 'observe_view':
            current['terrain'] = {'entity_identity':'scope_salted_entity_token'}
        self.auto._record(changes, source, result or current)
        return self.auto.publish(changes)

    def roster_and_selection(self, tick, *, health=10, shields=20, energy=75, gen=1, offset=0):
        self.now = tick/1000
        owned = unit(x=tick, relation='own')
        records = []
        self.auto._record(records, 'own_units',
                          dict(status='observed', observed_tick_ms=tick, units=[owned]))
        selected = dict(selection=dict(pid=2,epoch=1,process_creation=self.runtime.api._creation,
                                       generation=gen,count=1),owned=True,
                        positions_observed_tick_ms=tick+offset,
                        members=[owned | dict(hp=health,shields=shields,energy=energy)])
        self.auto._record(records, 'current_selection', selected)
        return self.auto.publish(records)

    def test_matching_census_and_pure_selection_movement_share_the_latest_tick(self):
        self.roster_and_selection(1)
        self.acknowledge()
        for tick in range(2, 120):
            self.assertFalse(self.roster_and_selection(tick))
        self.assertEqual(len(self.delivery.pending), 2)
        self.assertEqual(len(self.records), 2)
        self.assertTrue(self.delivery.flush(boundary=True))
        rows = self.outbox.pending()[0][1]['records']
        self.assertEqual([r['source'] for r in rows], ['own_units','current_selection'])
        self.assertEqual(rows[0]['result']['set']['/observed_tick_ms'],119)
        self.assertEqual(rows[1]['result']['positions_observed_tick_ms'],119)
        self.assertEqual(rows[1]['result']['members'][0]['position']['x'],119)
        self.acknowledge()
        self.assertEqual(self.confirmed['own_units'],self.auto.last_own)

    def test_health_shields_energy_ticket_and_unpaired_clocks_never_wait_for_motion(self):
        self.roster_and_selection(1)
        self.acknowledge()
        for n,opts in enumerate([dict(energy=0),dict(energy=0,shields=21),
                                  dict(energy=0,shields=21,health=11),
                                  dict(energy=0,shields=21,health=11,gen=2),
                                  dict(energy=0,shields=21,health=11,gen=2,offset=-1)],2):
            self.assertTrue(self.roster_and_selection(n,**opts))
            self.assertEqual(self.records[-1]['source'],'current_selection')
            self.assertNotIn('current_selection',self.delivery.pending)
            self.assertEqual(self.records[-1]['result']['members'][0]['energy'],0)
            self.acknowledge()

    def test_before_action_drops_only_unsent_position_ticket_and_permits_refetch(self):
        self.roster_and_selection(1)
        self.acknowledge()
        self.assertFalse(self.roster_and_selection(50))
        self.auto.flush_partial(before_action=True)
        self.assertEqual(list(self.delivery.pending),['own_units'])
        self.assertNotIn('current_selection',self.auto.last)
        self.delivery.flush(boundary=True)
        self.assertEqual(self.records[-1]['source'],'own_units')
        self.acknowledge()
        self.auto.feedback_revision+=1
        self.assertTrue(self.roster_and_selection(50))
        self.assertEqual(self.records[-1]['feedback_revision'],1)
        self.assertEqual(self.records[-1]['source'],'current_selection')

    def test_fighter_redistribution_uses_normal_position_clock_and_event_barrier(self):
        def sample(tick,left):
            groups={} if not left else {'enemy':{'count':8,'cells':[5,6],
                'cell_counts':[0,0,0,0,left,8-left,0,0,0]}}
            return self.sample(tick,[],result=dict(status='observed',observed_tick_ms=tick,
                units=[],interceptors=groups,terrain={'entity_identity':'scope_salted_entity_token'}))
        self.assertTrue(sample(100,7))
        self.acknowledge()
        self.assertFalse(sample(110,4))
        self.assertFalse(sample(130,1))
        self.assertEqual(len(self.records),1)
        self.auto.publish([dict(source='events',update='append',result={
            'events':[{'kind':'own_under_attack','sequence':1}]})])
        self.assertEqual([r['source'] for r in self.records],['observe_view','observe_view','events'])
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view']['interceptors']['enemy']['cell_counts'][4:6],[1,7])
        self.assertTrue(sample(150,0))
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view']['interceptors'],{})
        self.assertTrue(sample(200,4))
        self.acknowledge()

    def test_fighter_heading_coalesces_but_count_and_visibility_are_durable(self):
        def send(tick,total,heading=None):
            group=dict(count=total,cells=[5],cell_counts=[0,0,0,0,total,0,0,0,0])
            if heading:group['trend']=heading
            return self.sample(tick,[],result=dict(status='observed',observed_tick_ms=tick,
                units=[],interceptors={'enemy':group},terrain={'entity_identity':'scope_salted_entity_token'}))
        self.assertTrue(send(0,8))
        for i in range(1,101):
            self.assertFalse(send(i,8,'E' if i%2 else 'W'))
        self.assertEqual(len(self.records),1)
        self.acknowledge()
        self.now=3
        self.assertTrue(self.delivery.flush())
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view']['interceptors']['enemy']['trend'],'W')
        self.assertTrue(send(3010,7,'E'))
        self.acknowledge()
        self.assertFalse(send(3020,7))
        self.now=6
        self.delivery.flush()
        self.acknowledge()
        self.assertNotIn('trend',self.confirmed['observe_view']['interceptors']['enemy'])
        self.fail_write=True
        with self.assertRaises(OSError):
            send(6010,6)
        self.fail_write=False
        self.assertTrue(send(6020,6))
        self.assertEqual(self.records[-1]['update'],'replace')
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view']['interceptors']['enemy']['count'],6)

    def test_long_ack_freezes_wire_not_observation_and_preserves_last_motion(self):
        self.sample(0,[unit()])
        original = self.outbox.pending()
        for n in range(1, 151):
            self.sample(n*100, [unit(1+n,2+n*2)])
        self.assertEqual(original, self.outbox.pending())
        self.assertEqual(self.confirmed, {})
        self.assertEqual(self.outbox.public_high_water(), 1)
        self.assertEqual(len(self.delivery.pending),1)
        self.assertEqual(self.auto.last_view['observed_tick_ms'],15000)
        self.assertEqual(self.delivery.queued['observe_view']['observed_tick_ms'],0)
        with self.assertRaises(ValueError):
            self.outbox.receive('1', [{'index':0,'source':'observe_view','feedback_revision':1}])
        self.acknowledge()
        self.assertTrue(self.delivery.flush())
        self.assertEqual(self.confirmed['observe_view']['observed_tick_ms'],0)
        self.assertEqual(self.outbox.public_high_water(),2)
        self.assertNotIn('bounds_px',str(self.records[-1]))
        self.acknowledge()
        row = self.confirmed['observe_view']['units'][TOKEN]
        self.assertEqual(row['position'],{'x':151,'y':302})
        self.assertEqual(row['motion'],{'dx':1,'dy':2,'dt_ms':100,'dir':'SE'})
        self.sample(15100, [unit(151,302)])
        self.assertFalse(self.delivery.flush())
        self.now += .3
        self.assertTrue(self.delivery.flush())
        self.acknowledge()
        self.assertNotIn('motion',self.confirmed['observe_view']['units'][TOKEN])

    def test_event_barrier_fifo_lossless_effect_visibility_and_reacquisition(self):
        self.sample(0,[unit()])
        self.sample(100,[unit(20)])
        self.sample(200,[unit(30)])
        alert = {'source':'events','update':'append','result':{'events':[
            {'kind':'own_under_attack','sequence':j} for j in (1,2,3)]}}
        self.auto.publish([alert], advances={'events:a':3})
        self.assertEqual(self.outbox.cursor('events:a'),3)
        self.assertEqual([r['source'] for r in self.records],['observe_view','observe_view','events'])
        self.sample(225,[unit(32, visible_states=['irradiated'])])
        self.sample(250,[unit(40)])
        self.sample(260,[])
        self.sample(270,[unit(99)])
        self.assertIn('irradiated',str(self.records[3]))
        self.assertIn('/units/'+TOKEN,self.records[-2]['result']['remove'])
        self.assertNotIn('motion',self.records[-1]['result']['set']['/units/'+TOKEN])
        self.assertEqual(self.records[2], alert)
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view'],self.auto.last_view)

    def test_ownership_anchor_type_epoch_and_transient_gap_break_vectors(self):
        self.sample(0,[unit()])
        for n,change in enumerate([{'owner_token':'different'}, {'type_token':'morph'},
                                  {'position_basis':'observed_visible_point'},
                                  {'relation':'allied'}, {'movement_domain':'air'}],1):
            self.sample(n*100,[unit(10+n,**change)])
            self.assertNotIn('motion',self.auto.last_view['units'][TOKEN])
        self.sample(600,[unit(22)])
        self.sample(700,[unit(23)])
        self.sample(710,[],result={'status':'rejected','reason':'busy'})
        self.assertEqual(self.auto.last_view['temporal'],'last_observed_not_current')
        self.assertNotIn('motion',self.auto.last_view['units'][TOKEN])
        self.sample(720,[unit(120)])
        self.assertNotIn('motion',self.auto.last_view['units'][TOKEN])
        self.runtime.api._epoch = self.state['epoch'] = 2
        self.sample(740,[unit(151)])
        self.assertEqual(self.records[-1]['update'],'replace')
        self.assertNotIn('motion',self.auto.last_view['units'][TOKEN])
        self.acknowledge()

    def test_dynamic_non_position_failure_republishes_even_when_only_time_changes(self):
        def view(*, unit_budget, text_budget_bytes, encoding):
            return dict(status='observed', observed_tick_ms=self.tick,
                        terrain={'entity_identity':'scope_salted_entity_token'},
                        units=[unit(relation='own',larva_count=self.larvae)])
        self.runtime.api._observe_units=view
        self.tick,self.larvae=10,1
        self.auto._observe_dynamic_view()
        self.acknowledge()
        self.tick,self.larvae=20,2
        self.fail_write=True
        with self.assertRaises(OSError):
            self.auto._observe_dynamic_view()
        self.assertFalse(self.outbox.has_pending())
        self.assertEqual(self.delivery.queued['observe_view']['units'][TOKEN]['larva_count'],1)
        self.fail_write=False
        self.tick=30
        self.auto._observe_dynamic_view()
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view']['units'][TOKEN]['larva_count'],2)
        self.assertEqual(self.confirmed['observe_view']['observed_tick_ms'],30)
        self.tick=40
        self.auto._observe_dynamic_view()
        self.assertFalse(self.outbox.has_pending())
        self.larvae=3
        self.auto._observe_dynamic_view()
        self.assertEqual(self.records[-1]['update'],'patch')
        self.acknowledge()

    def test_failed_new_roster_cannot_be_the_base_for_the_next_patch(self):
        self.sample(0,[unit(relation='own',gathering='gas')],'own_units')
        self.acknowledge()
        self.fail_write=True
        with self.assertRaises(OSError):
            self.sample(100,[unit(relation='own',repairing=True)],'own_units')
        self.fail_write=False
        self.sample(200,[unit(relation='own',repairing=True,hp=29)],'own_units')
        self.acknowledge()
        self.assertEqual(self.confirmed['own_units'],self.auto.last_own)

    def test_lost_publisher_return_does_not_replay_old_motion_or_selection(self):
        self.roster_and_selection(1)
        self.acknowledge()
        self.assertFalse(self.roster_and_selection(50))
        def committed_then_failed(rows, **kwargs):
            self.enqueue(rows, **kwargs)
            raise OSError('lost publisher reply')
        self.delivery._publish=committed_then_failed
        with self.assertRaises(OSError):
            self.roster_and_selection(60,health=9,gen=2)
        self.acknowledge()
        self.delivery._publish=self.enqueue
        self.assertFalse(self.delivery.flush(boundary=True))
        self.assertFalse(self.outbox.has_pending())
        self.roster_and_selection(70,health=9,gen=2)
        self.acknowledge()
        self.assertEqual(self.confirmed['own_units'],self.auto.last_own)
        self.assertEqual(self.records[-1]['result']['selection']['generation'],2)
        self.assertFalse(self.delivery.needs_snapshot)

    def test_reconfigure_keeps_queued_positions_and_applies_all_new_intervals(self):
        self.sample(0,[unit(relation='own')])
        self.acknowledge()
        self.sample(20,[unit(x=10,relation='own')])
        self.assertIn('observe_view',self.delivery.pending)
        self.auto.schedule.action(1)
        self.auto.configure({'view_wait_ms':1000},calm_interval_ms=5000,combat_hold_seconds=0)
        self.assertIs(self.auto.delivery,self.delivery)
        self.assertIn('observe_view',self.delivery.pending)
        self.auto.schedule.action(2)
        self.assertEqual(self.auto.schedule.view_interval(2),1)
        self.assertEqual(self.delivery.interval(2),5)
        self.assertEqual(self.auto.schedule.plan(2),(True,True,True))
        self.assertEqual(self.auto.schedule.plan(4),(False,False,False))
        self.assertEqual(self.auto.schedule.plan(7),(True,True,True))
        self.delivery.flush(boundary=True)
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view'],self.auto.last_view)
        with self.assertRaises(ValueError):
            self.auto.configure({'view_wait_ms':2000},calm_interval_ms=6000,screen_terrain_diff_cells_threshold=-1)
        self.assertEqual((self.auto.period,self.auto.calm_period,self.delivery.interval(8)),(1,5,5))
        self.auto.configure({'view_wait_ms':750},calm_interval_ms=0,combat_hold_seconds=1)
        self.auto.schedule.action(9)
        self.assertEqual(self.delivery.interval(9),.3)
        self.assertEqual(self.delivery.interval(11),.75)

    def test_runtime_guide_allows_camera_motion_but_preserves_selection_reset(self):
        learning=Stage5.control_guide()['learning']
        self.assertIn('Moving the camera alone',learning)
        self.assertIn('same single-selection panel',learning)
        self.assertIn('Changed selection',learning)
        self.assertNotIn('Changed selection, camera',learning)

    def test_queued_and_pending_do_not_advance_on_failed_enqueue(self):
        self.sample(0,[unit()])
        self.acknowledge()
        self.sample(30,[unit(12)])
        self.now = .7
        self.fail_write = True
        with self.assertRaises(OSError):
            self.delivery.flush()
        self.assertEqual(self.delivery.queued['observe_view']['observed_tick_ms'],0)
        self.assertEqual(self.delivery.pending['observe_view']['observed_tick_ms'],30)
        self.assertFalse(self.outbox.has_pending())
        self.fail_write = False
        self.sample(710,[unit(12,22)])
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view'],self.auto.last_view)

    def test_own_return_to_origin_and_transport_boundary(self):
        own = lambda x: unit(x,relation='own')
        self.sample(0,[own(3)],'own_units')
        self.acknowledge()
        self.sample(50,[own(8)],'own_units')
        self.sample(80,[own(3)],'own_units')
        self.now = .4
        self.assertFalse(self.delivery.flush())
        self.assertFalse(self.outbox.has_pending())
        self.sample(500,[own(7)|{'position_basis':'carrier'}],'own_units')
        self.sample(550,[own(7)],'own_units')
        self.assertEqual(len(self.outbox.pending()),2)
        self.acknowledge()
        self.assertEqual(self.confirmed['own_units'],self.auto.last_own)

    def test_learning_duplicate_does_not_consume_a_pending_world_change(self):
        self.sample(0,[unit()])
        self.acknowledge()
        learning = {'source':'learned_observation','update':'append','result':{'observation_id':'a'}}
        self.auto.publish([learning],handoff_receipts=['a'])
        self.assertFalse(self.outbox.has_pending_non_learning())
        self.sample(40,[unit(40)])
        self.now = .4
        self.auto.publish([learning],handoff_receipts=['a'])
        self.assertEqual(len(self.delivery.pending),1)
        self.assertTrue(self.delivery.flush())
        self.assertEqual(len(self.outbox.pending()),2)
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view'],self.auto.last_view)
