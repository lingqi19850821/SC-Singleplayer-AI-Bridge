"""Cross the real roster, building history, automatic patch and receipt paths."""

import unittest
from types import SimpleNamespace

from scapi.building_memory import BuildingMemory
from tools import test_harvesting as roster
from tools import test_observation_delivery as delivery


class GroundDelivery(unittest.TestCase):
    setUp = delivery.TestDelivery.setUp
    enqueue = delivery.TestDelivery.enqueue
    acknowledge = delivery.TestDelivery.acknowledge
    sample = delivery.TestDelivery.sample

    def observe(self, tick, remains):
        self.sample(tick, [], result=dict(status='observed', observed_tick_ms=tick, units=[],
                    terrain={'entity_identity':'scope_salted_entity_token'}, ground_remains=remains))
        self.acknowledge()
        self.assertEqual(self.confirmed['observe_view']['ground_remains'], remains)

    def test_empty_battlefield_same_shape_and_disappearance(self):
        remains = [{'kind':'hydralisk','x':12,'y':88}]*2
        self.observe(1, remains)
        count = len(self.records)
        self.observe(30, remains)
        self.assertEqual(len(self.records), count)
        self.observe(40, remains[:1])
        self.assertEqual(self.records[-1]['result']['set']['/ground_remains'], remains[:1])
        self.observe(44, [])
        self.assertEqual(self.records[-1]['result']['set']['/ground_remains'], [])
        self.assertEqual(self.confirmed['observe_view']['units'], {})

    def test_blind_gap_does_not_restore_ground_or_merge_old_run(self):
        remains = [{'kind':'large_building_rubble','x':130,'y':245}]
        self.observe(1, remains)
        self.sample(5, [], result={'status':'unavailable','reason':'paused'})
        self.acknowledge()
        view = self.confirmed['observe_view']
        self.assertEqual(view['temporal'], 'last_observed_not_current')
        self.assertNotIn('ground_remains', view)
        self.observe(11, remains)
        self.runtime.run_ref='b'
        self.observe(14, [])
        self.assertEqual(self.records[-1]['update'], 'replace')

    def test_enqueue_failure_retries_truth_without_acknowledging_old_scene(self):
        self.observe(1, [])
        self.fail_write=True
        with self.assertRaises(OSError):
            self.observe(2, [{'kind':'ghost_like','x':122,'y':4}])
        self.assertEqual(self.confirmed['observe_view']['ground_remains'], [])
        self.fail_write=False
        self.observe(3, [{'kind':'humanoid','x':122,'y':4}])

    def test_enemy_sightings_pages_clock_filter_and_slot_change(self):
        rows = [dict(identity=1, kind=156, owner=2, visual=214, x=288, y=200,
                     sequence=1, last_seen_tick_ms=99, currently_observed=True)]
        rows.append(dict(rows[0], identity=2, x=388, sequence=2))
        source=SimpleNamespace(next=1)
        def read():
            current=rows[:]
            return dict(epoch=1,write_seq=len(current),ack_seq=source.next,enabled=True,
                        fault=0,records=current[source.next-1:])
        source.read_batch=read
        source.ack=lambda n:setattr(source,'next',n)
        db=BuildingMemory(source,':memory:','match')
        self.addCleanup(db._memory_keeper.close)
        self.addCleanup(db.close)
        self.assertTrue(db.flush()['flushed'])
        limits=dict(limit=1,text_budget_bytes=2048)
        first=db.query(**limits)
        self.assertTrue(first['next_cursor'])
        old=first['buildings'][0]
        self.assertEqual((old['player_slot'],old['relation']),(3,'enemy'))
        self.assertFalse({'owner','kind','identity','name'}.intersection(old))
        self.assertEqual(db.query(cursor=first['next_cursor'],**limits)['buildings'][0]['last_seen_position']['x'],388)
        self.assertEqual(db.query(limit=1,text_budget_bytes=1)['status'],'larger_text_budget_required')
        self.assertEqual(db.query_kind(kind=156, name_for_kind=lambda k:'Pylon',**limits)['buildings'][0],
                         dict(old,name='Pylon'))
        advances={}
        def poll():
            since=advances.get('memory',0)
            page=db.query_changes(after_sequence=since,**limits)
            return self.auto._remembered_buildings_update(page,'memory',since,advances)['buildings']
        self.assertEqual(poll(), [old])
        self.assertEqual(len(poll()),1)
        rows.append(dict(rows[0],sequence=3,last_seen_tick_ms=123))
        self.assertTrue(db.flush()['flushed'])
        self.assertEqual(poll(),[])
        self.assertEqual(advances['memory'],3)  # last included observation
        self.assertEqual(source.next,4)          # exclusive native ACK
        rows.append(dict(rows[-1],sequence=4,owner=3))
        self.assertTrue(db.flush()['flushed'])
        self.assertEqual(poll(),[dict(old,last_seen_tick_ms=123,player_slot=4)])
        rows.append(dict(rows[-1],sequence=5,currently_observed=False))
        self.assertTrue(db.flush()['flushed'])
        self.assertEqual(poll(),[dict(old,last_seen_tick_ms=123,player_slot=4,currently_observed=False)])
        self.assertEqual(source.next,6)


class RosterMemory(unittest.TestCase):
    setUp = roster.WorkerObservations.setUp
    read = roster.WorkerObservations.read
    roster = roster.WorkerObservations.roster

    def test_classification_survives_no_work_card_and_incomplete_construction(self):
        self.rows[5]=(111, 1|2|8)
        own=self.roster()
        self.assertNotIn('building',own['units'][0])
        self.assertEqual([row['name'] for row in own['units'] if row.get('building')],
                         [row['name'] for row in own['units'][3:]])
        self.assertNotIn('work',own['units'][-1])
        records=[]
        self.auto._record(records,'own_units',own)
        rows=records[-1]['result']['units']
        self.assertEqual(sum(r.get('building') is True for r in rows.values()),3)
        self.assertEqual(rows[own['units'][-1]['entity_token']]['position'],{'x':40,'y':80})
