"""No game process. Optional x86 fixture uses a synthetic engine data image."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from scapi.automatic_information import AutomaticInformation, DeliveryOutbox, PAGE_ROWS
from scapi.events import EventLog, VISIBLE_DEATH
from scapi.panel_knowledge import PanelKnowledge
from tools.stage4_event_journal import Event, Journal


def death(seq, *, x=200, y=100, identity=101, kind=42, flags=1):
    return Event(seq, 1, 1000, VISIBLE_DEATH, x, y, identity, struct.pack('<HBB', 330, kind, flags))


def capture_fixture(directory):
    from tools.stage4_event_collector import decode_slot
    source = Path(__file__).resolve().parents[1] / 'native/stage5_visible_death_fixture.c'
    exe = Path(directory) / 'visible-death.exe'
    subprocess.run([os.environ['SCAPI_TEST_TCC'], '-Wall', '-Werror', source, '-o', exe, '-luser32'],
                   cwd=directory, check=True, timeout=30)
    subprocess.run([exe], cwd=directory, check=True, timeout=10)
    slots = (exe.parent / 'slots.bin').read_bytes()
    return [decode_slot(slots[i:i+260], 1+i//260, 1) for i in range(0, len(slots), 260)]


def publish_capture(directory, rows):
    path = Path(directory) / 'events.sqlite3'
    with closing(Journal(path)) as journal:
        run = journal.start_run(1)
        journal.append(run, rows)
    with (closing(PanelKnowledge('fixture')) as knowledge,
          EventLog(path, run, encoding='cp1252') as events,
          closing(sqlite3.connect(':memory:')) as db):
        events.bind_weapon_knowledge(knowledge)
        knowledge.remember_name(41, 'Drone')
        knowledge.commit()
        box = DeliveryOutbox(db, 'fixture')
        def publish(records, *, advances):
            box.enqueue({'type':'information', 'run_ref':'zerg', 'records':records}, advances=advances)
        auto = AutomaticInformation(SimpleNamespace(run_ref='zerg', events=events), box, publish)
        while auto.pump_events_only()['has_more']:
            pass
        # Re-opening the pump before ACK may reoffer an outbox message, but
        # must not append any event a second time.
        auto.pump_events_only()
        messages = []
        while box.has_pending():
            for key, message, _, received in box.pending():
                assert not received
                messages.append(message)
                box.receive(key)
                box.processed(key)
        auto.pump_events_only()
        assert not box.has_pending()
        return messages, knowledge.token('entity', 'lifetime:102')


def event_rows(messages):
    return [row for msg in messages for record in msg['records'] if record['source']=='events'
            for row in record['result']['events']]


class VisibleDeath(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(TemporaryDirectory(dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT')))

    @unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC for native fixture')
    def test_qualified_visible_deaths_through_ring_journal_and_outbox(self):
        rows = capture_fixture(self.folder)
        self.assertEqual([r.type for r in rows], [23]*6)
        messages, token = publish_capture(self.folder, rows)
        events = event_rows(messages)
        self.assertEqual([row['sequence'] for row in events], list(range(1, 7)))
        self.assertEqual([row['relation'] for row in events], ['enemy','own','own','enemy','own','enemy'])
        self.assertEqual([row['category'] for row in events], ['unit','unit','building','building','unit','unit'])
        self.assertEqual(len({row['entity_token'] for row in events}), 6)
        self.assertEqual(events[1]['entity_token'], token)
        self.assertEqual(events[1]['name'], 'Drone')
        self.assertNotIn('name', events[0])
        self.assertNotIn('position', events[4])
        self.assertEqual(events[0]['position'], {'x':200,'y':100})
        for event in events:
            self.assertEqual(event['observed_tick_ms'], 1000)
            self.assertEqual(event['kind'], 'visible_death')
            self.assertEqual(event['appearance_token'], 'sprite:330')
            self.assertFalse({'hp','attacker','owner','slot','color','cargo','text'} & event.keys())

    def test_dense_identical_ticks_preserve_order_and_existing_event_kinds(self):
        rows = [death(i, identity=i) for i in range(1, 3*PAGE_ROWS+2)]
        rows[0] = Event(1,1,1000,1,0,0,0,b'hello')
        rows[PAGE_ROWS-1] = Event(PAGE_ROWS,1,1000,2,9,11,0,b'')
        rows[-1] = Event(len(rows),1,1000,22,0,0,0,b'depleted')
        messages, _ = publish_capture(self.folder, rows)
        events = event_rows(messages)
        self.assertEqual([r['sequence'] for r in events], list(range(1,len(rows)+1)))
        self.assertEqual([r['kind'] for r in events if r['kind']!='visible_death'],
                         ['text','own_under_attack','vespene_geyser_depleted'])

    def test_unsupported_and_unbound_events_never_export_private_identity(self):
        path = Path(self.folder) / 'unbound.db'
        with closing(Journal(path)) as journal:
            run = journal.start_run(1)
            journal.append(run,[death(1),Event(2,1,1000,97,0,0,0,b'private')])
        with EventLog(path,run,encoding='cp1252') as log:
            one,two=log.read(limit=2)['events']
            self.assertNotIn('entity_token',one)
            self.assertNotIn('color',one)
            self.assertEqual(two['kind'],'unsupported_event')
            self.assertNotIn('text',two)

    def test_invalid_or_forbidden_fields_fail_closed(self):
        for i,row in enumerate([death(1,x=-1),death(1,y=8192),death(1,identity=0),
                                death(1,identity=1<<27),death(1,kind=228),death(1,flags=4),
                                death(1,kind=35),death(1,kind=35,x=-1,y=-1,flags=2),
                                Event(1,1,0,23,0,0,1,b'bad')]):
            path = Path(self.folder) / f'invalid{i}.db'
            with closing(Journal(path)) as journal:
                run = journal.start_run(1)
                journal.append(run,[row])
            with EventLog(path,run,encoding='cp1252') as log, self.assertRaises(ValueError):
                log.read(limit=1)
