"""Exercise worker build discovery against the production native graph walk."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scapi.automatic_information import AutomaticInformation
from scapi.stage5 import BUILD_PLACEMENT_HANDLERS


class WorkerBuildSites(unittest.TestCase):
    def test_worker_submenus_and_ordinary_cards(self):
        for handler in (0x47ad80, 0x47adc0, 0x47ae20):
            self.assertIn(handler, BUILD_PLACEMENT_HANDLERS)
        self.assertNotIn(0x4a17f0, BUILD_PLACEMENT_HANDLERS)
        active = AutomaticInformation._build_sites_active
        card = dict(status='observed', mode='ready', build_submenu=False)
        self.assertFalse(active(card, None))
        self.assertTrue(active(dict(card, build_submenu=True), None))
        self.assertTrue(active(card, 'placing'))

    @unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC to x86 TinyCC')
    def test_real_native_build_discovery(self):
        tools = Path(__file__).resolve().parent
        native = tools.parent / 'native'
        panel = (native / 'stage5_auto_panel.h').read_text(encoding='utf-8')
        commands = (native / 'stage5_commands.h').read_text(encoding='utf-8')

        def function(source, name):
            start = source.index('static int ' + name + '(')
            return source[start:source.index('\n}', start)+2]

        with TemporaryDirectory(dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT')) as temp:
            root = Path(temp)
            types = panel[panel.index('typedef struct ScapiPanelText'):panel.index('typedef struct ScapiAutoPanel')]
            scratch = panel[panel.index('static BYTE stage5_auto_visited'):panel.index('static DWORD stage5_detail_card_stamp')]
            (root / 'button_types.h').write_text(types + scratch, encoding='utf-8')
            (root / 'build_graph.h').write_text(function(commands, 'stage5_handler_allowed') + '\n' +
                                               function(panel, 'stage5_auto_builds'), encoding='utf-8')
            subprocess.run([os.environ['SCAPI_TEST_TCC'], '-I.', '-o', 'graph.exe',
                            str(tools / 'test_zerg_build_graph.c')], cwd=root, check=True, timeout=30)
            test = subprocess.run([str(root / 'graph.exe')], cwd=root, capture_output=True, text=True, timeout=10)
            self.assertEqual(test.returncode, 0, test.stdout + test.stderr)
            self.assertIn('basic and advanced', test.stdout)
