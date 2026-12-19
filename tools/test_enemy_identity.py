"""Enemy identity across native view, contacts and the offline event journal."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
from scapi.events import EventLog
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage4 import Stage4
from tools.stage4_event_journal import Event, Journal


def read_view(raw, knowledge):
    """Feed the x86 row to the public view decoder without a game process."""
    stage = Stage4.__new__(Stage4)
    stage._epoch = 1
    stage._knowledge = knowledge
    stage._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()),
                                   profiles=lambda *_: {}, shielded=lambda _: False)
    state = dict(game_base=0x400000, epoch=1, view_address=0x2000000, view_count=1,
                 camera_x=0, camera_y=0, width_tiles=64, height_tiles=64,
                 view_serial=3, completed_serial=4, executed_tick=500)
    stage._request = lambda *args: {'result': 'ok', 'developer_after': state}
    stage._view_attachment = lambda result: {'status': 'observed', 'terrain': {
        'cells': [], 'entity_identity': 'scope_salted_entity_token'}}

    def read(address, size):
        if address == state['view_address'] and size == len(raw):
            return raw
        if address == 0x6b0358 + 106*4 and size == 4:
            return struct.pack('<I', 1)
        if address in (0x6af898 + 37*8, 0x6af898 + 106*8) and size == 8:
            return bytes(8)
        raise AssertionError((address, size))

    stage._rules.read = read
    stage._client = SimpleNamespace(protocol_version=27, address=0x1000000,
                                    reader=SimpleNamespace(read=read), peek=state.copy)
    return stage.observe_view(unit_budget=1)['units'][0]


class EnemyIdentity(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory(dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT'))))
        self.path = self.folder / 'events.sqlite3'
        self.knowledge = self.enterContext(closing(PanelKnowledge('first', self.folder / 'knowledge.db')))

    def event_log(self, rows):
        with closing(Journal(self.path)) as journal:
            run = journal.start_run(1)
            journal.append(run, rows)
        return self.enterContext(EventLog(self.path, run, encoding='cp1252'))

    @unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC to x86 TinyCC')
    def test_native_view_contact_and_loss_through_journal_and_outbox(self):
        from tools.stage4_event_collector import decode_slot
        source = Path(__file__).resolve().parents[1] / 'native/stage5_enemy_identity_fixture.c'
        exe = self.folder / 'enemy-identity.exe'
        subprocess.run([os.environ['SCAPI_TEST_TCC'], '-Wall', '-Werror', source, '-o', exe, '-luser32'],
                       cwd=self.folder, check=True, timeout=30)
        subprocess.run([exe], cwd=self.folder, check=True, timeout=10)
        views = (self.folder / 'buildings.bin').read_bytes()
        self.assertEqual(len(views), 4 * 4 * 80)
        for i, relation in enumerate(('own', 'allied', 'enemy', 'neutral')):
            with self.subTest(relation=relation):
                samples = [read_view(views[k:k+80], self.knowledge) for k in range(i*320, (i+1)*320, 80)]
                self.assertTrue(all(v['relation'] == relation for v in samples))
                if relation in ('allied', 'neutral'):
                    self.assertTrue(all(v.get('building') is True for v in samples))
                first, pan, lifted, rebuilt = samples
                self.assertEqual(first['entity_token'], pan['entity_token'])
                self.assertEqual(first['entity_token'], lifted['entity_token'])
                self.assertNotEqual(first['position'], lifted['position'])
                self.assertEqual(lifted['position'], rebuilt['position'])
                self.assertNotEqual(lifted['entity_token'], rebuilt['entity_token'])
        raw = (self.folder / 'view.bin').read_bytes()
        unit = read_view(raw, self.knowledge)
        self.assertEqual(unit['relation'], 'enemy')
        self.assertEqual(unit['position'], {'x': 200, 'y': 100})
        token = unit['entity_token']
        with closing(PanelKnowledge('next', self.folder / 'knowledge.db')) as other:
            self.assertNotEqual(read_view(raw, other)['entity_token'], token)
        slots = (self.folder / 'slots.bin').read_bytes()
        rows = [decode_slot(slots[i:i+260], 1+i//260, 1) for i in range(0, len(slots), 260)]
        self.assertEqual([r.type for r in rows], [5, 3, 4, 3, 4, 5, 5, 23])
        events = self.event_log(rows)
        events.bind_weapon_knowledge(self.knowledge)
        db = self.enterContext(closing(sqlite3.connect(':memory:')))
        box = DeliveryOutbox(db, 'fixture')

        def publish(records, *, advances):
            box.enqueue({'type': 'information', 'run_ref': 'first', 'records': records}, advances=advances)

        pump = AutomaticInformation(SimpleNamespace(run_ref='first', events=events), box, publish)
        pump.pump_events_only()
        pump.pump_events_only()
        delivered = []
        for key, message, _, received in box.pending():
            self.assertFalse(received)
            for record in message['records']:
                if record['source'] == 'events':
                    delivered.extend(record['result']['events'])
            box.receive(key)
            box.processed(key)
        self.assertEqual([e['sequence'] for e in delivered], list(range(1, 9)))
        self.assertFalse(box.has_pending())
        self.assertEqual(delivered[-1]['kind'], 'visible_death')
        self.assertNotEqual(delivered[-1]['entity_token'], token)
        self.assertNotEqual(delivered[1]['contact'], delivered[3]['contact'])
        base = {'kind', 'sequence', 'observed_tick_ms', 'received_monotonic_ns', 'contact'}
        for i, pixel in [(1, 12), (3, 24)]:
            contact, lost = delivered[i:i+2]
            self.assertEqual(set(contact), base | {'minimap_pixel', 'entity_token'})
            self.assertEqual(contact['kind'], 'offscreen_enemy_contact')
            self.assertEqual(contact['minimap_pixel'], {'x': pixel, 'y': 6})
            self.assertEqual(contact['entity_token'], token)
            self.assertEqual(set(lost), base)
            self.assertEqual(lost['kind'], 'contact_no_longer_current')
            self.assertEqual(lost['contact'], contact['contact'])

    def test_legacy_unbound_other_relations_and_serial_maximum(self):
        rows = [Event(i, 1, 1, kind, -1, -1, i, body)
                for i, (kind, body) in enumerate([(3, b''), (3, struct.pack('<I', 0x07ffffff)),
                                                   (14, b''), (15, b''), (16, b''), (4, b'')], 1)]
        log = self.event_log(rows)
        unbound = log.read(limit=6)['events']
        self.assertTrue(all('entity_token' not in e and 'text' not in e for e in unbound))
        log.bind_weapon_knowledge(self.knowledge)
        contacts = log.read(limit=6)['events']
        self.assertEqual(contacts[0], unbound[0])
        self.assertEqual(contacts[2:], unbound[2:])
        self.assertEqual(contacts[1]['entity_token'], self.knowledge.token('entity', 'lifetime:134217727'))
        self.assertNotIn('minimap_pixel', contacts[1])

    def test_malformed_private_contact_identity_rejected(self):
        for data in (b'\x01', b'\x01\0\0\0\0', bytes(4), struct.pack('<I', 0x08000000)):
            with self.subTest(data=data):
                log = self.event_log([Event(1, 1, 1, 3, 9, 8, 7, data)])
                log.bind_weapon_knowledge(self.knowledge)
                with self.assertRaisesRegex(ValueError, 'enemy contact identity'):
                    log.read(limit=1)


if __name__ == '__main__':
    unittest.main()
