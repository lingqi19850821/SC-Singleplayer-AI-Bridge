"""Check 1.05 impact labels across the native ring and the public event reader."""
from contextlib import closing
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scapi.events import EventLog
from scapi.panel_knowledge import PanelKnowledge
from tools.stage4_event_collector import decode_slot
from tools.stage4_event_journal import Journal


@unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC for x86 weapon capture')
class WeaponFeedback(unittest.TestCase):
    def test_native_spell_headers_normal_names_localization_and_offscreen_privacy(self):
        source = Path(__file__).resolve().parents[1] / 'native/stage5_weapon_feedback_fixture.c'
        folder = Path(self.enterContext(TemporaryDirectory(dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT'))))
        exe = folder / 'weapon.exe'
        subprocess.run([os.environ['SCAPI_TEST_TCC'], '-Wall', '-Werror', source, '-o', exe, '-luser32'],
                       cwd=folder, check=True, timeout=30)
        subprocess.run([exe], cwd=folder, check=True, timeout=10)
        data = (folder / 'weapon-slots.bin').read_bytes()
        captured = [decode_slot(data[i:i+260], 1+i//260, 1) for i in range(0, len(data), 260)]
        self.assertEqual([(e.type, e.text) for e in captured],
                         [(9, b'Psionic Storm'), (9, b'Gauss Rifle'), (20, b'\0')])
        db = folder / 'journal.db'
        with closing(Journal(db)) as journal:
            run = journal.start_run(1)
            journal.append(run, captured)
        knowledge = self.enterContext(closing(PanelKnowledge('offline')))
        log = self.enterContext(EventLog(db, run, encoding='cp1252', weapon_knowledge=knowledge))
        storm, rifle, offscreen = log.read(limit=3)['events']
        for row, weapon, name in ((storm, 84, 'Psionic Storm'), (rifle, 0, 'Gauss Rifle')):
            self.assertEqual(row['kind'], 'own_under_attack')
            self.assertEqual(row['feedback'], 'visible_weapon_impact')
            self.assertEqual(row['minimap_pixel'], {'x': 20, 'y': 306})
            self.assertEqual(row['weapon'], {'name': name, 'weapon_token': knowledge.token('weapon', weapon)})
            self.assertEqual(set(row), {'sequence', 'observed_tick_ms', 'received_monotonic_ns', 'kind',
                                        'feedback', 'minimap_pixel', 'weapon'})
        self.assertTrue(offscreen['offscreen'] and offscreen['location_alert'])
        self.assertNotIn('weapon', offscreen)
        self.assertNotIn('feedback', offscreen)


if __name__ == '__main__':
    unittest.main()
