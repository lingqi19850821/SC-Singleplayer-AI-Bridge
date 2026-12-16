"""Offline tests of location alerts from the native ring to the delivery outbox."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from scapi.automatic_information import AutomaticInformation, DeliveryOutbox, PAGE_ROWS
from scapi.events import EventLog, ATTACK_LOCATION
from scapi.panel_knowledge import PanelKnowledge
from tools.stage4_event_journal import Event, Journal


def alert(sequence, payload, color=0x80000000):
    return Event(sequence, 1, 100, ATTACK_LOCATION, 70 | (350 << 10), 640 | (624 << 16), color, payload)


class OffscreenVictim(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory(dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT'))))
        self.knowledge = self.enterContext(closing(PanelKnowledge('offline')))
        self.knowledge.remember_name(106, 'Command Center')
        self.knowledge.commit()

    def journal(self, rows, *, bound=True):
        path = self.folder / 'events.db'
        with closing(Journal(path)) as journal:
            run = journal.start_run(1)
            journal.append(run, rows)
        log = self.enterContext(EventLog(path, run, encoding='cp1252'))
        if bound:
            log.bind_weapon_knowledge(self.knowledge)
        return log

    def delivered(self, rows):
        events = self.journal(rows)
        db = self.enterContext(closing(sqlite3.connect(':memory:')))
        box = DeliveryOutbox(db, 'offline')
        def publish(records, *, advances):
            box.enqueue({'type':'information', 'run_ref':'game', 'records':records}, advances=advances)
        auto = AutomaticInformation(SimpleNamespace(run_ref='game',events=events), box, publish)
        self.assertFalse(auto.poll_attack_locations(lambda:False))
        delivered = []
        while auto.poll_attack_locations(lambda:True):
            [(key, message, _, received)] = list(box.pending())
            self.assertFalse(received)
            for record in message['records']:
                if record['source']=='events':
                    delivered.extend(record['result']['events'])
            box.receive(key)
            box.processed(key)
        self.assertFalse(box.has_pending())
        self.assertEqual(len(delivered), len(rows))
        return delivered

    @unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC for native fixture')
    def test_native_same_cell_first_hits_independent_repeats_slot_reuse_and_wrap(self):
        from tools.stage4_event_collector import decode_slot
        source = Path(__file__).resolve().parents[1] / 'native/stage5_offscreen_victim_fixture.c'
        exe = self.folder / 'victims.exe'
        subprocess.run([os.environ['SCAPI_TEST_TCC'], '-Wall', '-Werror', source, '-o', exe, '-luser32'],
                       cwd=self.folder, check=True, timeout=30)
        subprocess.run([exe], cwd=self.folder, check=True, timeout=10)
        raw = (self.folder / 'slots.bin').read_bytes()
        rows = [decode_slot(raw[i:i+260], 1+i//260, 1) for i in range(0,len(raw),260)]
        self.assertEqual([r.text for r in rows], [bytes([t]) for t in (0,0,106,0,106,0,0,0)])
        self.assertTrue(all(r.color==0x80000000 and r.type==ATTACK_LOCATION for r in rows))
        events = self.delivered(rows)
        self.assertEqual([e['observed_tick_ms'] for e in events], [100,100,150,2100,2150,2150,0xffffff00,1744])
        for seq, event in enumerate(events, 1):
            victim = ({'victim_type_name':'Command Center'} if seq in (3,5) else
                      {'victim_type_token':self.knowledge.token('type', 0)})
            self.assertEqual(event, {'kind':'own_under_attack','location_alert':True,'offscreen':True,
                'sequence':seq,'observed_tick_ms':event['observed_tick_ms'],
                'received_monotonic_ns':event['received_monotonic_ns'],
                'minimap_pixel':{'x':70,'y':350},'camera_target':{'x':640,'y':624}, **victim})

    def test_many_same_type_alerts_remain_distinct_across_pages(self):
        count = 2*PAGE_ROWS+1
        events = self.delivered([alert(i, bytes([227])) for i in range(1,count+1)])
        self.assertEqual([row['sequence'] for row in events], list(range(1,count+1)))
        self.assertEqual({row['victim_type_token'] for row in events}, {self.knowledge.token('type',227)})

    def test_legacy_lifetime_is_never_a_type_and_unbound_capture_keeps_location(self):
        cases = [(alert(1,b'',0x80000000|106),True), (alert(1,b'j'),False)]
        for sample,bound in cases:
            event, = self.journal([sample],bound=bound).read(limit=1)['events']
            self.assertEqual(event['camera_target'], {'x':640,'y':624})
            self.assertEqual(event['minimap_pixel'], {'x':70,'y':350})
            self.assertFalse(any('victim' in key for key in event))

    def test_invalid_type_payloads_fail_closed(self):
        for sample in (alert(1,b'\xe4'),alert(1,b'\x00\x01'),alert(1,b'j',0x80000001),
                       alert(1,b'j',0)):
            with self.assertRaises(ValueError):
                self.journal([sample]).read(limit=1)

    def test_enemy_contact_optional_identity_is_separate_from_location_alerts(self):
        def contact(payload):
            return Event(1,1,100,3,70,350,33,payload)
        for payload,bound in [(b'',True), (b'\x01\0\0\0',False), (b'\xff\xff\xff\x07',True)]:
            item, = self.journal([contact(payload)],bound=bound).read(limit=1)['events']
            self.assertEqual(item['contact'],33)
            self.assertEqual(item['minimap_pixel'], {'x':70,'y':350})
            if payload and bound:
                self.assertEqual(item['entity_token'],self.knowledge.token('entity','lifetime:134217727'))
            else:
                self.assertNotIn('entity_token',item)
        for payload in (b'\0'*4,b'\0\0\0\x08',b'\1',b'\1\0\0\0\0'):
            with self.assertRaises(ValueError):
                self.journal([contact(payload)]).read(limit=1)
