"""Offline tests of Tips with real per-episode and shared knowledge databases."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from scapi.automatic_information import DeliveryOutbox
from scapi.panel_knowledge import PanelKnowledge
from scapi.player_runtime import ReadyRuntime
from scapi.stage4 import selected_panel_result
from scapi.tips import TipsRuntime
from tools.test_campaign_learning import sample


class LearningTips(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.shared = self.root / 'shared' / 'official-standard.sqlite3'

    def knowledge(self, episode, mode='official_standard'):
        return self.enterContext(closing(PanelKnowledge(
            episode, self.root / (episode + '.sqlite3'), shared_path=self.shared, knowledge_mode=mode)))

    def start(self, episode, mode='official_standard', *, box=None):
        k = self.knowledge(episode, mode)
        db = box.db if box else self.enterContext(closing(sqlite3.connect(':memory:')))
        life = SimpleNamespace(profile=episode, db=db, status=lambda: {'gameplay_allowed': True})
        rt = ReadyRuntime(SimpleNamespace(_knowledge=k), SimpleNamespace(), None,
                          profile_id=episode, lifecycle=life, run_ref='current:1')
        if not rt.startup_complete:
            page = rt.startup_page(limit=64, text_budget_bytes=65536)
            rt.delivered_startup([row['id'] for row in page['items']])
        self.assertTrue(rt.startup_complete)
        return rt, k

    @staticmethod
    def show(rt, name):
        rt.after_public_delivery({'status': 'observed', 'units': [{'name': name}]}, 'observe_view')

    def page(self, rt):
        result = rt.pending_tips(limit=64, text_budget_bytes=65536)
        self.assertEqual(result['status'], 'ok')
        return [row['id'] for row in result['items']]

    def test_only_first_public_learning_and_never_on_another_keyword(self):
        rt, k = self.start('first')
        self.show(rt, 'Protoss Pylon')
        self.assertEqual(self.page(rt), [])
        with k.transaction():
            k.remember_name(156, 'Protoss Pylon')
        self.assertEqual(k.client_learning_catalog()['entries'][0]['learning_status'], 'partial_learned')
        self.assertEqual(self.page(rt), [])
        rt.after_public_delivery({'status': 'rejected', 'panel': {'name': 'Protoss Pylon'}}, 'selected_panel')
        self.assertEqual(self.page(rt), [])
        self.show(rt, 'Protoss Pylon')
        self.assertEqual(self.page(rt), ['T045'])
        rt.tips.acknowledge(['T045'])
        self.show(rt, 'Protoss Pylon')
        self.assertEqual(self.page(rt), [])
        rt2, k2 = self.start('new')
        with k2.transaction():
            k2.remember_name(156, 'Protoss Pylon')
            k2.remember_name(154, 'Protoss Nexus')
        self.show(rt2, 'Protoss Pylon')
        self.show(rt2, 'Protoss Nexus')
        self.assertEqual(self.page(rt2), ['T011'])
        self.assertEqual(rt2.tips.reference_read(tip_id='T045')['status'], 'ok')
        self.assertEqual(rt2.tips.reference_read(tip_id='T047')['status'], 'not_learned')

    def test_legacy_partial_and_full_do_not_require_an_old_tip_row(self):
        old = self.knowledge('before')
        with old.transaction():
            old.remember_name(156, 'Protoss Pylon')
            old.remember_name(83, 'Protoss Reaver')
            old.mark_fully_known(83)
            old.mark_stats_known(84)
        self.assertEqual({r['learning_status'] for r in old.client_learning_catalog()['entries']},
                         {'partial_learned', 'fully_known'})
        rt, k = self.start('loaded')
        for kind, name in [(156, 'Protoss Pylon'), (83, 'Protoss Reaver'), (84, 'Protoss Observer')]:
            with k.transaction():
                k.remember_name(kind, name)
                k.mark_fully_known(kind)
            self.show(rt, name)
        self.assertEqual(self.page(rt), [])

    def test_two_profiles_share_one_tip_and_read_only_after_delivery(self):
        a, first = self.start('alpha')
        b, second = self.start('beta')
        for rt, k in ((a, first), (b, second)):
            with k.transaction():
                k.remember_name(156, 'Protoss Pylon')
            self.show(rt, 'Protoss Pylon')
        self.assertEqual(self.page(a), ['T045'])
        self.assertEqual(self.page(b), [])
        self.assertEqual(b.tips.reference_read(query='Pylon')['tip_ids'], [])
        a.tips.acknowledge(['T045'])
        self.assertIn('T045', b.tips.reference_read(query='Pylon')['tip_ids'])
        self.assertFalse(self.page(b))
        self.assertTrue(b.tips.reference_read(cursor='T045', limit=1)['entries'])

    def test_prior_keyword_in_legacy_history_and_first_real_panel(self):
        old = self.knowledge('old')
        with old.transaction():
            old.remember_name(156, 'Protoss Pylon')
        rt, k = self.start('next')
        # Nexus also matches T045. Only the new T011 applies.
        with k.transaction():
            k.remember_name(154, 'Protoss Nexus')
        self.show(rt, 'Protoss Nexus')
        self.assertEqual(self.page(rt), ['T011'])
        rt.tips.acknowledge(['T011'])
        with k.transaction():
            result = selected_panel_result({'result': 'ok', 'developer_after': sample(83, owned=False)},
                                           k, commit=False)
            k.remember_name(83, 'Protoss Reaver')
            result['panel']['name'] = 'Protoss Reaver'
        rt.after_public_delivery(result, 'selected_panel')
        self.assertEqual(self.page(rt), ['T047'])
        rt.tips.acknowledge(['T047'])
        with k.transaction():
            k.mark_fully_known(83)
        self.show(rt, 'Protoss Reaver')
        self.assertFalse(self.page(rt))

    def test_detached_receipt_is_reconciled_before_the_next_offer(self):
        rt, k = self.start('holding')
        with k.transaction():
            k.remember_name(156, 'Protoss Pylon')
        self.show(rt, 'Protoss Pylon')
        self.assertEqual(self.page(rt), ['T045'])
        with closing(sqlite3.connect(self.root / 'holding.sqlite3')) as db:
            TipsRuntime(db, profile_id='holding').acknowledge(['T045'])
        rt, _ = self.start('holding')
        self.assertEqual(self.page(rt), [])
        next_rt, _ = self.start('after')
        self.assertEqual(next_rt.tips.reference_read(tip_id='T045')['status'], 'ok')

    def test_ordinary_button_alone_is_not_a_unit_learning_event(self):
        rt, _ = self.start('card')
        rt.after_public_delivery({'status': 'observed', 'buttons': [
            {'name': 'Build Interceptor', 'enabled': True}]}, 'command_card')
        rt.tips.observe_button_names(['Build Interceptor', 'Burrow'], source_ref='legacy-host')
        self.assertEqual(self.page(rt), [])

    def test_reopen_before_public_receipt_and_before_tip_ack(self):
        rt, k = self.start('resume')
        with self.assertRaises(RuntimeError):
            with k.transaction():
                k.remember_name(156, 'Protoss Pylon')
                raise RuntimeError('rejected sample')
        self.show(rt, 'Protoss Pylon')
        self.assertEqual(self.page(rt), [])
        with k.transaction():
            k.remember_name(156, 'Protoss Pylon')
        rt, _ = self.start('resume')
        self.show(rt, 'Protoss Pylon')
        self.assertEqual(rt.pending_tips(limit=1, text_budget_bytes=2)['status'], 'budget_required')
        self.assertEqual(self.page(rt), ['T045'])
        rt, _ = self.start('resume')
        self.assertEqual(self.page(rt), ['T045'])
        rt.tips.acknowledge(['T045'])
        self.assertEqual(self.page(rt), [])

    def test_isolated_scope_never_offers_learned_tips_even_after_replay(self):
        db = self.enterContext(closing(sqlite3.connect(':memory:')))
        box = DeliveryOutbox(db, 'custom')
        old = box.enqueue({'type': 'tips', 'phase': 'unlocked'}, {'tips': ['T045']})
        keep = box.enqueue({'type': 'information', 'records': [{'source': 'resources'}]})
        other = DeliveryOutbox(db, 'other')
        other.enqueue({'type': 'tips'}, {'tips': ['T001']})
        rt, k = self.start('custom', 'isolated_scope', box=box)
        self.assertFalse(box.pending_tips())
        self.assertEqual([row[0] for row in box.pending()], [keep])
        self.assertEqual(db.execute('SELECT received, processed FROM automatic_delivery_v1 WHERE id=?',
                                    (old,)).fetchone(), (0, 1))
        self.assertTrue(other.pending_tips())
        self.assertEqual(rt.tips.reference_read(tip_id='T001')['status'], 'ok')
        with k.transaction():
            k.remember_name(156, 'Protoss Pylon')
        self.show(rt, 'Protoss Pylon')
        rt.after_public_delivery({'status': 'observed', 'units': [{'relation': 'own', 'larva_count': 1}],
                                  'interceptors': {'enemy': {'count': 1}}}, 'observe_view')
        self.assertEqual(self.page(rt), [])
        self.assertFalse(self.shared.exists())
        self.assertTrue(k.client_learning_catalog()['entries'])
        self.assertEqual(rt.tips.reference_read(tip_id='T045')['status'], 'not_learned')
        normal, knowledge = self.start('standard')
        with knowledge.transaction():
            knowledge.remember_name(156, 'Protoss Pylon')
        self.show(normal, 'Protoss Pylon')
        self.assertEqual(self.page(normal), ['T045'])
