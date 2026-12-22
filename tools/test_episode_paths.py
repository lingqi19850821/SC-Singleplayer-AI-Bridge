"""Offline checks for fixed and per-episode Win32 path budgets."""
import argparse
from contextlib import redirect_stderr
import io
import json
from pathlib import Path, PureWindowsPath
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import build_native as build
from tools import native_episode_artifacts as episode


def units(path):
    return len(str(PureWindowsPath(path)).encode('utf-16le')) // 2


def root(size):
    return Path('D:/') / ('A' * (size - 3)) / 'build/stage5/episodes'


class EpisodePaths(unittest.TestCase):
    token = '1234abcd' * 4

    def test_isolated_script_entry(self):
        check = subprocess.run([sys.executable, '-I', '-B', build.__file__, '--help'],
                               check=True, capture_output=True)
        self.assertIn(b'--tcc', check.stdout)

    def test_short_unchanged_and_long_still_unique(self):
        for size in (40, 141, 142, 150, 161):
            with self.subTest(size=size), patch.object(episode, 'EPISODE_ROOT', root(size)):
                folder, dll, loader = episode._paths(self.token)
                self.assertTrue(all(units(p) < 260 for p in (dll, loader)))
                self.assertEqual(folder.name, self.token)
                self.assertTrue(dll.name.startswith('scapi_'))
                self.assertIn(self.token, dll.name)
                self.assertNotEqual(dll.name, episode._paths('f' * 32)[1].name)
                original = episode._version_paths('v69', self.token)
                self.assertEqual((folder, dll, loader) == original, size <= 141)
                for expected in ((folder, dll, loader), original):
                    self.assertEqual(episode._episode_layout(expected[1])[:3], expected)
                self.assertIn((*original, episode.TEMPLATE), episode._episode_paths(self.token))
                with self.assertRaises(ValueError):
                    episode._episode_layout(dll.with_name('scapi_other.dll'))

    def test_short_legacy_episode_still_requires_its_exact_template(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            current, prior68, prior67, prior66, prior, older, legacy = (
                base / f'v{v}.dll' for v in (69, 68, 67, 66, 65, 64, 63))
            current.write_bytes(b'current')
            prior68.write_bytes(b'prior68')
            prior67.write_bytes(b'prior67')
            prior66.write_bytes(b'prior66')
            prior.write_bytes(b'prior')
            older.write_bytes(b'older')
            legacy.write_bytes(b'legacy')
            # Force the short-name layout without relying on the OS temp path.
            with patch.object(episode, 'EPISODE_ROOT', base), \
                    patch.object(episode, 'TEMPLATE', current), \
                    patch.object(episode, 'LEGACY_V68_TEMPLATE', prior68), \
                    patch.object(episode, 'LEGACY_V67_TEMPLATE', prior67), \
                    patch.object(episode, 'LEGACY_V66_TEMPLATE', prior66), \
                    patch.object(episode, 'LEGACY_V65_TEMPLATE', prior), \
                    patch.object(episode, 'LEGACY_V64_TEMPLATE', older), \
                    patch.object(episode, 'LEGACY_V63_TEMPLATE', legacy), \
                    patch.object(episode, 'fits_win32_path', side_effect=lambda p: '_episode_' not in p.name):
                directory, dll, loader = episode._paths(self.token)
                directory.mkdir()
                self.assertEqual(dll.name, 'scapi_' + self.token + '.dll')
                loader.write_bytes((str(PureWindowsPath(dll)) + '\0').encode('utf-16le'))
                descriptor = {'schema': episode.SCHEMA, 'identity': self.token, 'candidate': str(dll),
                              'loader': str(loader), 'loader_source': str(episode.SOURCE)}
                for template in (legacy, older, prior, prior66, prior67, prior68, current):
                    descriptor['source_candidate'] = str(template)
                    (directory / 'artifact.json').write_text(json.dumps(descriptor), encoding='utf-8')
                    dll.write_bytes(template.read_bytes())
                    self.assertTrue(episode.approved_episode_candidate(dll))
                    self.assertEqual(episode.approved_episode_loader(loader), loader)
                    dll.write_bytes(current.read_bytes() if template == legacy else legacy.read_bytes())
                    self.assertFalse(episode.approved_episode_candidate(dll))
                    self.assertIsNone(episode.approved_episode_loader(loader))

    def test_fixed_loaders_require_exact_source_and_dll_path(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            for version in (67, 68, 69):
                with self.subTest(version=version):
                    pairs = tuple((base / dll.name, base / loader.name)
                                  for dll, loader in getattr(episode, f'FIXED_V{version}_LOADERS'))
                    original, _ = pairs[0]
                    original.write_bytes(b'original')
                    prefix = '' if version == 69 else f'LEGACY_V{version}_'
                    field = 'CURRENT_LOADERS' if version == 69 else f'FIXED_V{version}_LOADERS'
                    with patch.object(episode, prefix + 'TEMPLATE', original), patch.object(episode, field, pairs):
                        for dll, loader in pairs:
                            dll.write_bytes(original.read_bytes())
                            loader.write_bytes((str(PureWindowsPath(dll)) + '\0').encode('utf-16le'))
                            self.assertEqual(episode.approved_episode_loader(loader), loader)
                            loader.write_bytes((str(PureWindowsPath(dll)) + '.other\0').encode('utf-16le'))
                            self.assertIsNone(episode.approved_episode_loader(loader))
                        dll, loader = pairs[1]
                        loader.write_bytes((str(PureWindowsPath(dll)) + '\0').encode('utf-16le'))
                        dll.write_bytes(b'modified')
                        self.assertIsNone(episode.approved_episode_loader(loader))

    def test_count_utf16_not_code_points(self):
        path = PureWindowsPath('C:/') / ('a' * 254 + '\U0001f339')
        parser = argparse.ArgumentParser()
        self.assertEqual(units(path), 259)
        build.require_max_path([path], parser)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build.require_max_path([str(path) + 'b'], parser)
        with patch.object(episode, 'EPISODE_ROOT', root(141).with_name('episode\U0001f339')):
            self.assertLess(units(episode._paths(self.token)[2]), 260)

    def test_oversize_rejected_before_creating_an_episode(self):
        with patch.object(episode, 'EPISODE_ROOT', root(162)), \
                patch.object(Path, 'mkdir') as mkdir, patch.object(Path, 'open') as opened:
            with self.assertRaisesRegex(ValueError, 'shorter API'):
                episode.build_episode_candidate(compiler=Path(__file__))
            mkdir.assert_not_called()
            opened.assert_not_called()
            # Legacy recognition does not depend on the new creation limits.
            old = episode._version_paths('v62', self.token)
            self.assertEqual(episode._episode_layout(old[1])[:3], old)

    def test_default_build_warns_without_blocking_fixed_pairs(self):
        for size, warn in ((141, False), (150, False), (161, False), (162, True)):
            folder = root(size)
            stream = io.StringIO()
            with self.subTest(size=size), patch.object(episode, 'EPISODE_ROOT', folder), \
                    patch.object(build, 'ROOT', folder.parents[2]), \
                    patch.object(build, 'refuse_existing', side_effect=FileExistsError), \
                    redirect_stderr(stream), self.assertRaises(FileExistsError):
                build.main(['--tcc', __file__])
            self.assertEqual('shorter API' in stream.getvalue(), warn)

    def test_bad_identity_still_refused(self):
        with patch.object(episode, 'EPISODE_ROOT', root(150)):
            for invalid in ('', '..', 'a' * 31, 'a' * 33, 'A' * 32):
                with self.assertRaises(ValueError):
                    episode._paths(invalid)


if __name__ == '__main__':
    unittest.main()
