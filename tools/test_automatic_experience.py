"""Offline explicit notebook use and migration of retired automatic input."""

import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scapi.automatic_information import AutomaticInformation, DeliveryOutbox, PAGE_ROWS, TEXT_BYTES
from scapi.experience import ExperienceStore


def record(source, **extra):
    return dict(source=source, update='append', result={'status': 'observed'}) | extra


def batch(*records):
    return ({'type': 'information', 'run_ref': 'old', 'records': list(records)},
            {'public_results': [{'op': r['source'], 'result': r['result']} for r in records]})


class AutomaticExperienceTests(unittest.TestCase):
    def setUp(self):
        self.store = ExperienceStore(':memory:', profile_id='test', shared_store=':memory:')
        self.addCleanup(self.store.close)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.box = DeliveryOutbox(self.db, 'test')

    def legacy(self, message, effects, *, received=0, profile='test'):
        with self.db:
            cur = self.db.execute('INSERT INTO automatic_delivery_v1'
                                  '(profile,message,effects,received) VALUES(?,?,?,?)',
                                  (profile, json.dumps(message), json.dumps(effects), received))
        return str(cur.lastrowid)

    def test_observing_names_and_legacy_write_callbacks_never_query_or_queue(self):
        fields = dict(kind='observation', content='Drone Larva', applicability='test',
                      confidence=1, provenance=['test'], run_ref='one', tags=[],
                      text_budget_bytes=TEXT_BYTES, author_role='tactics', scope='global')
        first = self.store.record(**fields)
        api = SimpleNamespace(_observe_units=lambda: None, drain_observations=lambda: {'status': 'ok'},
                              control_state=lambda: {'status': 'observed'}, session=lambda: {'status': 'observed'})
        rt = SimpleNamespace(run_ref='one', api=api, role_experiences={'tactics': self.store},
                             experience=self.store, lifecycle=SimpleNamespace(status=lambda: {'status': 'observed'}),
                             _ready=lambda: True)
        sent = []
        auto = AutomaticInformation(rt, self.box, lambda records, **options: sent.extend(records))
        auto.configure({'view_wait_ms': 500}, calm_interval_ms=2000)
        with patch.object(self.store, 'read', side_effect=AssertionError('unsolicited read')):
            auto.remember_authoring(first)
            auto.remember_experience(first, role='tactics')
            auto.remember_experience(first)
            auto._record_control([], api.control_state())
            auto._record([], 'session', api.session())
            rows = []
            units = [{'name': 'Drone', 'entity_token': 'entity:0123456789abcdef'}]
            auto._record(rows, 'own_units', dict(status='observed', units=units))
            auto._record(rows, 'observe_view', dict(status='observed', units=units))
            auto._record(rows, 'current_selection', dict(status='observed', members=[{'name': 'Larva'}]))
            auto._record(rows, 'selected_panel', dict(status='observed', panel={'name': 'Larva'}))
            self.assertEqual([r['source'] for r in rows],
                             ['own_units', 'observe_view', 'current_selection', 'selected_panel'])
            auto._next_continuous_due = float('inf')
            auto.schedule.active_until = 0.0
            auto.tick()
            self.assertFalse(any(r['source'] == 'experience' for r in sent))
            self.assertFalse(hasattr(auto, 'selectors'))
            self.assertFalse(hasattr(auto, 'seen_selectors'))
        fields['content'] = 'Larva Hatchery'
        new = self.store.revise(first['entry_id'], **fields)
        for role, expected in [('tactics', [new['entry_id']]), ('operator', [])]:
            result = self.store.read(limit=10, text_budget_bytes=TEXT_BYTES, keyword='Hatchery',
                                     author_role=role)
            self.assertEqual([row['entry_id'] for row in result['entries']], expected)

    def test_restart_disposes_only_unsent_note_pages_without_receipt(self):
        message, effects = batch(record('experience'))
        foreign = self.legacy(message, effects, profile='other')
        for _ in range(PAGE_ROWS + 1):
            last = self.legacy(message, effects)
        box = DeliveryOutbox(self.db, 'test')
        self.assertEqual(box.pending(), [])
        self.assertFalse(box.has_pending())
        self.assertEqual(box.public_high_water(), 0)
        self.assertEqual(box.high_water(), int(last))
        self.assertEqual(self.db.execute('SELECT count(*) FROM automatic_delivery_v1 '
                                         'WHERE received=0 AND processed=1').fetchone()[0], PAGE_ROWS + 1)
        self.assertEqual(self.db.execute('SELECT received,processed FROM automatic_delivery_v1 WHERE id=?',
                                         (foreign,)).fetchone(), (0, 0))

    def test_replay_projects_aligned_snapshot_and_validates_exact_wire_mask(self):
        message, effects = batch(record('experience'), record('observe_view', update='patch'),
                                 record('experience'), record('command_card', feedback_revision=6),
                                 record('knowledge_updates'))
        full = {'status': 'observed', 'units': [{'name': 'Drone'}]}
        effects['public_results'][1]['result'] = full
        key = self.legacy(message, effects)
        box = DeliveryOutbox(self.db, 'test')
        for _ in range(2):
            [(identifier, wire, projected, received)] = box.pending()
            self.assertEqual(identifier, key)
            self.assertFalse(received)
            self.assertEqual([r['source'] for r in wire['records']],
                             ['observe_view', 'command_card', 'knowledge_updates'])
            self.assertEqual([r['op'] for r in projected['public_results']],
                             ['observe_view', 'command_card', 'knowledge_updates'])
            self.assertEqual(projected['public_results'][0]['result'], full)
        mask = [dict(index=1, source='command_card', feedback_revision=6)]
        with self.assertRaises(ValueError):
            box.receive(key, [dict(mask[0], index=3)])
        self.assertFalse(box.pending()[0][3])
        accepted, done = box.receive(key, mask)
        self.assertFalse(done)
        self.assertEqual([r['op'] for r in accepted['public_results']], ['observe_view', 'knowledge_updates'])
        self.assertEqual(accepted['omitted_records'], mask)
        restarted = DeliveryOutbox(self.db, 'test')
        self.assertEqual(restarted.receive(key, mask), (accepted, False))
        restarted.processed(key)
        self.assertTrue(restarted.receive(key, mask)[1])
        self.assertFalse(restarted.has_pending())
        with self.assertRaises(ValueError):
            restarted.receive(key, [])

    def test_startup_tips_received_rows_and_nonexperience_payload_survive(self):
        tips = {'type': 'tips', 'phase': 'startup', 'result': {'title': 'experience'}}
        tip_effects = {'phase': 'startup', 'tips': ['one']}
        tip_key = self.legacy(tips, tip_effects)
        context = {'type': 'context', 'run_ref': 'old'}
        context_key = self.legacy(context, {})
        message, effects = batch(record('experience'), record('current_selection', feedback_revision=5))
        effects['public_results'].pop()
        mask = [dict(index=1, source='current_selection', feedback_revision=5)]
        effects['omitted_records'] = mask
        old = self.legacy(message, effects, received=1)
        box = DeliveryOutbox(self.db, 'test')
        self.assertTrue(box.pending_tips('startup'))
        self.assertEqual(box.pending(), [(tip_key, tips, tip_effects, False), (context_key, context, {}, False),
                                         (old, message, effects, True)])
        self.assertEqual(box.receive(old, mask), (effects, False))
        box.processed(old)
        self.assertEqual(box.receive(tip_key), (tip_effects, False))
        box.processed(tip_key)
        self.assertFalse(box.pending_tips())

    def test_old_learning_only_and_duplicate_sources_without_omission(self):
        message, effects = batch(record('knowledge_updates'), record('experience'),
                                 record('knowledge_updates', result={'entries': [{'revision': 2}]}))
        key = self.legacy(message, effects)
        box = DeliveryOutbox(self.db, 'test')
        self.assertFalse(box.has_pending_non_learning())
        self.assertTrue(box.has_pending())
        self.assertEqual(box.public_high_water(), int(key))
        self.assertEqual([r['result'] for r in box.pending()[0][1]['records']],
                         [{'status': 'observed'}, {'entries': [{'revision': 2}]}])
        self.assertEqual(json.loads(self.db.execute(
            'SELECT message FROM automatic_delivery_v1 WHERE id=?', (key,)).fetchone()[0]), message)
        accepted, done = box.receive(key)
        self.assertFalse(done)
        self.assertEqual(accepted['public_results'], effects['public_results'][::2])
        box.processed(key)
        self.assertFalse(box.has_pending())

    def test_enqueue_preserves_cursor_and_learning_without_automatic_notes(self):
        box = self.box
        box.enqueue(*batch(record('experience')), advances={'test': 42})
        self.assertEqual(box.cursor('test'), 42)
        self.assertFalse(box.has_pending())
        key = box.enqueue(*batch(record('experience'), record('knowledge_updates')))
        self.assertFalse(box.has_pending_non_learning())
        [(identifier, wire, effects, received)] = box.pending()
        self.assertEqual(identifier, key)
        self.assertFalse(received)
        self.assertEqual(wire['records'], [record('knowledge_updates')])
        self.assertEqual(box.receive(key), (effects, False))
        self.assertEqual([r['op'] for r in effects['public_results']], ['knowledge_updates'])
        box.processed(key)
        self.assertFalse(box.has_pending())

