"""Research buttons are visible UI, not a mission permissions table."""
from contextlib import closing
from copy import deepcopy
import ctypes
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest

from scapi.automatic_information import AutomaticInformation
from scapi.automatic_panel import HEADER, MAGIC, PROFILE, TEXT, drain_completed
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage4 import selected_panel_result
from scapi.stage5 import Stage5
from tools.stage5_client import Client, State
from tools.test_campaign_learning import sample


LAIR = 132
NAME = 'Zerg Lair'
HIVE = {'slot': 7, 'name': 'Mutate into Hive'}
SPEED = {'slot': 6, 'name': 'Evolve Pneumatized Carapace\n(Faster Overlord movement)'}
BURROW = {'slot': 3, 'name': 'Evolve Burrow\n(Ground unit ability)'}
ORDINARY = {
    'basic_commands': [{'slot': 1, 'name': 'Select Larva', 'enabled': True},
                       {'slot': 2, 'name': 'Set Rally Point', 'enabled': True}],
    'skills': [], 'production_options': [HIVE], 'research_options': [BURROW, SPEED],
}
AFTER = {**ORDINARY, 'research_options': [BURROW]}
BUSY = {**ORDINARY, 'research_options': [],
        'basic_commands': ORDINARY['basic_commands'] + [
            {'slot': 9, 'name': 'ESC - Cancel Upgrade', 'enabled': True}]}
PROGRESS = {'source': 'visible_progress_bar', 'percent': 3}


class ResearchCapabilities(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scope = '33:134389552027987843:888:1'
        self.k = self.enterContext(closing(PanelKnowledge(self.scope)))
        with self.k.observation_scope('earlier'):
            self.k.observe_unit_capabilities(LAIR, name=NAME, card=ORDINARY)
        self.k.commit()
        self.k.remember_name(LAIR, NAME)
        self.api = Stage5.__new__(Stage5)
        self.api._knowledge = self.k
        self.api._pid, self.api._creation, self.api._epoch = 33, 134389552027987843, 1
        self.api._client = SimpleNamespace(address=888, protocol_version=Client.protocol_version)
        self.auto = AutomaticInformation(SimpleNamespace(run_ref='one', api=self.api), None, None)
        # Token lookup requires an actual public reference in the current
        # scope. The public roster can publish it before the first panel.
        self.auto._reference_projection([], 'own_units', {'status': 'observed', 'units': [
            {'type_token': self.k.token('type', LAIR), 'name': NAME, 'supply_provided': 1}]})

    def panel(self, card, progress=None, ready=True):
        result = selected_panel_result(
            {'result': 'ok', 'developer_after': sample(LAIR, ready=ready)},
            self.k, card, work_progress=progress)
        self.auto._record([], 'selected_panel', result)
        return result['panel']

    def capabilities(self):
        caps = self.k.unit_capabilities(LAIR)
        self.assertNotIn('research_options', caps.get('unavailable_in_current_mission', {}))
        self.assertEqual(self.k.reference_read(name=NAME)['entry']['unit_capabilities'], caps)
        self.assertEqual(self.k.reference_read(token=self.k.token('type', LAIR))['entry']['unit_capabilities'], caps)
        return caps

    def test_busy_mixed_card_does_not_complete_first_learning_or_replace_regular_card(self):
        before = self.k.unit_capabilities(LAIR)
        live = self.panel(BUSY, PROGRESS)
        self.assertTrue(live.get('temporary_card'))
        self.assertEqual(live['basic_commands'], BUSY['basic_commands'])
        self.assertEqual(live['production_options'], [HIVE])
        self.assertNotIn('fully_known', live)
        self.assertTrue(self.k.needs_learning(LAIR, owned=True))
        self.assertEqual(self.capabilities(), before)
        facts = self.k.reference_facts(self.k.token('type', LAIR), 'selected_panel',
                                       owner_token=self.k.token('owner', 0))
        self.assertNotIn('basic_commands', facts)
        self.assertTrue(self.panel(ORDINARY)['fully_known'])
        self.assertFalse(self.k.needs_learning(LAIR, owned=True))
        regular = self.capabilities()
        self.assertTrue(self.panel(BUSY, PROGRESS)['fully_known'])
        self.assertEqual(self.capabilities(), regular)
        self.panel(AFTER)
        self.assertIn(SPEED, self.capabilities()['research_options'])
        self.assertNotIn('unverified_in_current_mission', self.capabilities())

    def test_current_mission_known_option_survives_disabled_state_and_cancel(self):
        self.panel(ORDINARY)
        records = []
        self.auto._record_learned_capabilities(records, self.api)
        before = self.capabilities()
        pending = []
        for n in range(100):
            card = deepcopy(ORDINARY)
            card['research_options'][1].update(enabled=bool(n % 2), disabled_text='Needs minerals')
            self.panel(card)
            self.auto._record_learned_capabilities(pending, self.api)
        self.assertFalse(pending)
        self.assertEqual(self.capabilities(), before)
        for label in ('ESC - Cancel Upgrade', 'Cancel Research'):
            card = deepcopy(BUSY)
            card['basic_commands'][-1]['name'] = label
            self.assertTrue(self.panel(card).get('temporary_card'))
        self.panel(ORDINARY)
        self.assertEqual(self.capabilities(), before)
        extra = {'slot': 5, 'name': 'Additional upgrade'}
        self.panel({**ORDINARY, 'research_options': [extra]})
        self.auto._record_learned_capabilities(pending, self.api)
        self.assertEqual(len(pending), 1)
        self.assertIn(extra, self.capabilities()['research_options'])

    def test_first_observation_after_completion_is_inconclusive_until_a_positive_sighting(self):
        self.panel(AFTER, ready=False)
        self.assertFalse(self.k.has_current_scope_unit_capabilities(LAIR))
        self.panel(AFTER)
        current = self.capabilities()
        self.assertEqual(current['status'], 'current_mission')
        self.assertEqual(current['research_options'], [BURROW])
        self.assertEqual(current['unverified_in_current_mission'], {'research_options': [SPEED]})
        self.panel(ORDINARY)
        self.assertNotIn('unverified_in_current_mission', self.capabilities())

    def test_persistent_cross_mission_and_legacy_rows_correct_without_rewriting_storage(self):
        shared = self.folder / 'shared.sqlite'
        local = self.folder / 'level.sqlite'
        with closing(PanelKnowledge('one', shared_path=shared)) as prior:
            prior.observe_unit_capabilities(LAIR, name=NAME, card=ORDINARY)
            prior.commit()
        with closing(PanelKnowledge('loaded', path=local, shared_path=shared)) as fresh:
            self.assertEqual(fresh.unit_capabilities(LAIR)['status'], 'prior_mission')
            # A legacy busy snapshot retained the mutation button but lost both research slots.
            fresh.db.execute('INSERT INTO observed_unit_capabilities_v1 VALUES(?,?,?,?)',
                             ('loaded', LAIR, NAME, json.dumps({'production_options': [HIVE]})))
            fresh.commit()
        with closing(PanelKnowledge('loaded', path=local, shared_path=shared)) as reopened:
            changes = reopened.db.total_changes
            result = reopened.unit_capabilities(LAIR)
            self.assertNotIn('unavailable_in_current_mission', result)
            self.assertEqual(result['unverified_in_current_mission']['research_options'], [BURROW, SPEED])
            self.assertEqual(reopened.db.total_changes, changes)
        with closing(PanelKnowledge('isolated', knowledge_mode='isolated_scope')) as isolated:
            isolated.observe_unit_capabilities(LAIR, name=NAME, card=AFTER)
            self.assertNotIn('unverified_in_current_mission', isolated.unit_capabilities(LAIR))

    def test_direct_writer_ignores_busy_cards_even_with_other_buttons(self):
        for progress, card in ((PROGRESS, AFTER), (None, BUSY)):
            self.k.observe_unit_capabilities(LAIR, name=NAME, card=card, work_progress=progress)
            self.assertFalse(self.k.has_current_scope_unit_capabilities(LAIR))
        self.k.observe_unit_capabilities(LAIR, name=NAME, card={'basic_commands': [], 'skills': []})
        caps = self.capabilities()
        self.assertEqual(caps['unavailable_in_current_mission'], {'production_options': [HIVE]})
        self.assertEqual(caps['unverified_in_current_mission']['research_options'], [BURROW, SPEED])

    def test_raw_completion_preserves_live_ui_and_ack_without_learning_busy_controls(self):
        state = State()
        for key, value in sample(LAIR).items():
            setattr(state, key, value)
        state.version, state.bytes = Client.protocol_version, ctypes.sizeof(State)
        profile = [0] * 18
        profile[0], profile[1], profile[3], profile[5], profile[11] = 1, 2, 1, 2, 1
        entries = [(0, 0, 0, 0, NAME), (2, 1, 0x47a770, 0, 'Select Larva'),
                   (2, 7, 0, 5, 'Mutate into Hive'), (2, 9, 0x47a860, 0, 'ESC - Cancel Upgrade')]
        pos = HEADER.size + state.bytes + PROFILE.size + TEXT.size * len(entries)
        table, strings = bytearray(), bytearray()
        for role, key, handler, category, name in entries:
            raw = name.encode('ascii') + b'\0'
            table += TEXT.pack(role, key, int(key != 7), handler, category, 0, 0, 0, pos+len(strings), len(raw))
            strings += raw
        blob = (HEADER.pack(MAGIC, 1, pos+len(strings), 1, 100, len(entries), 1, 3) +
                bytes(state) + PROFILE.pack(*profile) + table + strings)
        ack = []
        self.api._client.peek = lambda: dict(auto_panel_fault=0, auto_panel_sequence=1,
                                             auto_panel_ack=0, auto_panel_address=71, auto_panel_bytes=len(blob))
        self.api._client.reader = SimpleNamespace(read=lambda address, size: blob)
        self.api._client._write = lambda offset, data: ack.append((offset, struct.unpack('<I', data)[0]))
        drain_completed(self.api, encoding='ascii')
        self.assertEqual(ack, [(State.auto_panel_ack.offset, 1)])
        observation = self.k.pending_observations()['observations'][0]
        self.assertTrue(observation['panel'].get('temporary_card'))
        self.assertEqual(observation['panel']['work_progress'], PROGRESS)
        self.assertIn(HIVE, observation['panel']['production_options'])
        self.assertEqual(self.capabilities()['status'], 'prior_mission')
        self.assertFalse(self.k.has_current_scope_unit_capabilities(LAIR))
