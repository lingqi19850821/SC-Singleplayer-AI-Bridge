"""Run only the synthetic x86 harvest fixture using an existing TinyCC."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.environ.get('SCAPI_TEST_TCC'), 'set SCAPI_TEST_TCC to the x86 TinyCC executable')
class TestNativeHarvest(unittest.TestCase):
    def test_depot_observation_from_frame_to_own_overview(self):
        compiler = Path(os.environ['SCAPI_TEST_TCC']).resolve(strict=True)
        source = Path(__file__).resolve().parents[1] / 'native/stage5_harvest_fixture.c'
        with tempfile.TemporaryDirectory(prefix='scapi-depot-', dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT')) as folder:
            exe = Path(folder).resolve() / 'depot-fixture.exe'
            subprocess.run([compiler, '-Wall', '-Werror', '-DSCAPI_TEST_DEPOT', source, '-o', exe, '-luser32'],
                           cwd=folder, check=True, timeout=30)
            result = subprocess.run([exe], cwd=folder, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('PASS: actual receiver', result.stdout)
            self.assertIn('PASS: inclusive bounds', result.stdout)
            self.assertIn('PASS: eligible worker', result.stdout)
            self.assertIn('PASS: 1699 workers', result.stdout)

    def test_orders_receiving_base_and_single_selection(self):
        compiler = Path(os.environ['SCAPI_TEST_TCC']).resolve(strict=True)
        source = Path(__file__).resolve().parents[1] / 'native/stage5_harvest_fixture.c'
        with tempfile.TemporaryDirectory(prefix='scapi-harvest-', dir=os.environ.get('SCAPI_NATIVE_TEST_ROOT')) as folder:
            exe = Path(folder).resolve() / 'harvest-fixture.exe'
            # No duplicate implementation of rectangle selection. Link the
            # production functions to synthetic engine entry points only.
            bridge = (source.parent / 'stage3_bridge.c').read_text(encoding='utf-8')
            start = bridge.index('static int operable_part(')
            end = bridge.index('#ifdef SCAPI_STAGE4', bridge.index('static DWORD rectangle_selection(', start))
            (exe.parent / 'scapi-selection-under-test.h').write_text(bridge[start:end], encoding='utf-8')
            result = subprocess.run([compiler, '-I.', '-DSCAPI_TEST_BOX', '-o', exe.name, str(source)], cwd=folder,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([exe], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('PASS: ordinary point, mixed box', result.stdout)
            self.assertIn('PASS: simulated orders', result.stdout)
