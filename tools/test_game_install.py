"""Offline checks for the host's advisory installation inspection."""

import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import scapi.cursor_recovery as cursor_recovery
from scapi.game_install import (DEFAULT_GAME_EXE, GAME_EXE_ENV,
                                NATIVE_LOADER_SUPPORTS_SELECTED_PATH,
                                inspect_game_install, resolve_game_executable)
from tools import build_native, native_episode_artifacts, native_loader_runtime
from tools import session_native_cleanup, stage5_client
from tools.session_native_cleanup import CleanupBlocked
from tools.stage2_readprobe import WinAPI, load_profile, resolve_target
from tools.stage3_client import Client as Stage3Client
from tools.stage3_client import resolve_target as stage3_resolve_target


RELOCATED = r'C:\Program Files\星际争霸\StarCraft.exe'
BAD_GAME_PATHS = ('starcraft.exe', r'C:relative\starcraft.exe',
                  r'\\server\share\starcraft.exe',
                  r'\\?\C:\Games\starcraft.exe',
                  'C:\\' + 'a' * 260 + r'\starcraft.exe',
                  r'C:\Games\another.exe')


def _write_image(path, *, machine=0x14C, flags=0x0002, magic=0x10B, base=0x00400000):
    image = bytearray(64 + 24 + 96)
    image[:2] = b'MZ'
    struct.pack_into('<I', image, 60, 64)
    struct.pack_into('<4sH14xHH', image, 64, b'PE\0\0', machine, 96, flags)
    struct.pack_into('<H26xI', image, 88, magic, base)
    path.write_bytes(image)


class GameInstallTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory(prefix='scapi install '))) / 'StarCraft.exe'

    def test_matching_relocated_file_is_advisory_and_save_dir_is_adjacent(self):
        _write_image(self.path)
        with patch('scapi.game_install._windows_versions', return_value=((1, 12, 0, 0), (1, 0, 5, 1))):
            result = inspect_game_install(self.path)
        self.assertEqual(result.executable, self.path)
        self.assertEqual(result.save_dir, self.path.parent / 'save')
        self.assertFalse(result.save_dir.exists())
        self.assertTrue(result.version_matches)
        self.assertFalse(result.native_loader_path_matches)

    def test_explicit_argument_overrides_environment_and_missing_version_is_unconfirmed(self):
        _write_image(self.path)
        with patch.dict(os.environ, {GAME_EXE_ENV: str(self.path)}), patch(
            'scapi.game_install._windows_versions', return_value=(),
        ):
            self.assertEqual(inspect_game_install().executable, self.path)
            self.assertFalse(inspect_game_install().version_matches)
            explicit = self.path.parent / 'different directory' / 'starcraft.exe'
            self.assertEqual(inspect_game_install(explicit).executable, explicit)

    @unittest.skipUnless(os.name == 'nt', 'Windows fixed target')
    def test_canonical_path_contract_does_not_depend_on_advisory_version(self):
        with patch.dict(os.environ), patch('scapi.game_install._is_matching_pe', return_value=False):
            os.environ.pop(GAME_EXE_ENV, None)
            result = inspect_game_install()
        self.assertEqual(result.executable, Path(DEFAULT_GAME_EXE))
        self.assertTrue(result.native_loader_path_matches)
        self.assertFalse(result.version_matches)
        with patch('scapi.game_install._is_matching_pe', return_value=False):
            self.assertTrue(inspect_game_install('d:/STARCRAFT/STARCRAFT.EXE').native_loader_path_matches)

    def test_invalid_image_never_reaches_version_resource_reader(self):
        with patch('scapi.game_install._windows_versions') as versions:
            for fields in ({'machine': 0x8664}, {'flags': 0x2002}, {'magic': 0x20B}, {'base': 0x500000}):
                _write_image(self.path, **fields)
                self.assertFalse(inspect_game_install(self.path).version_matches)
            _write_image(self.path)
            self.path.write_bytes(self.path.read_bytes()[:-1])
            self.assertFalse(inspect_game_install(self.path).version_matches)
        versions.assert_not_called()

    def test_relative_or_different_executable_is_invalid(self):
        for path in ('starcraft.exe', self.path.with_name('another.exe')):
            with self.assertRaises(ValueError):
                inspect_game_install(path)

    def test_selected_path_support_flag_and_call_time_resolution(self):
        self.assertIs(NATIVE_LOADER_SUPPORTS_SELECTED_PATH, True)
        self.assertEqual(resolve_game_executable(RELOCATED), RELOCATED)
        self.assertEqual(resolve_game_executable(RELOCATED.replace('\\', '/')), RELOCATED)
        with patch.dict(os.environ, {GAME_EXE_ENV: RELOCATED.replace('\\', '/')}):
            self.assertEqual(resolve_game_executable(), RELOCATED)
        self.assertEqual(resolve_game_executable(DEFAULT_GAME_EXE),
                         DEFAULT_GAME_EXE.replace('/', '\\'))

    def test_environment_selected_path_with_spaces_and_chinese_is_accepted(self):
        selected = self.path.parent / '星际 基地' / 'StarCraft.exe'
        selected.parent.mkdir()
        _write_image(selected)
        with patch.dict(os.environ, {GAME_EXE_ENV: str(selected)}), patch(
            'scapi.game_install._windows_versions', return_value=((1, 0, 5, 1),),
        ):
            result = inspect_game_install()
        self.assertEqual(result.executable, selected)
        self.assertEqual(result.save_dir, selected.parent / 'save')
        self.assertTrue(result.version_matches)
        self.assertFalse(result.native_loader_path_matches)

    def test_selected_path_validators_reject_relative_unc_wrong_and_overlong(self):
        for resolver in (resolve_game_executable, stage3_resolve_target,
                         session_native_cleanup.game_path,
                         cursor_recovery.resolve_game_path):
            for value in BAD_GAME_PATHS:
                with self.assertRaises(ValueError, msg=(resolver, value)):
                    resolver(value)

    def test_session_cleanup_process_identity_uses_selected_path(self):
        binding = {'pid': 7, 'process_creation': 11}
        process = {'pid': 7, 'creation_time_filetime': 11, 'path': RELOCATED}
        session_native_cleanup._process(process, binding, game=RELOCATED)
        with patch.dict(os.environ, {GAME_EXE_ENV: RELOCATED}):
            session_native_cleanup._process(process, binding)
        for path in ('starcraft.exe', r'C:\Games\starcraft.exe',
                     r'C:\Games\another.exe'):
            process['path'] = path
            with self.assertRaises(CleanupBlocked):
                session_native_cleanup._process(process, binding, game=RELOCATED)

    def test_cursor_identity_binds_pid_creation_and_selected_path(self):
        process = {'pid': 7, 'creation_time_filetime': 11, 'path': RELOCATED}
        self.assertEqual(cursor_recovery.identity(process, game=RELOCATED), (7, 11))
        with patch.dict(os.environ, {GAME_EXE_ENV: RELOCATED}):
            self.assertEqual(cursor_recovery.identity(process), (7, 11))
            self.assertEqual(cursor_recovery.resolve_game_path(), RELOCATED)
        for field, value in (('pid', 0), ('pid', 2 ** 32),
                             ('creation_time_filetime', 0)):
            bad = dict(process, **{field: value})
            with self.assertRaises(ValueError):
                cursor_recovery.identity(bad, game=RELOCATED)
        with self.assertRaises(ValueError):
            cursor_recovery.identity(dict(process, path=r'C:\Games\another.exe'),
                                     game=RELOCATED)

    def test_stage2_and_stage3_resolve_selected_targets(self):
        with patch.dict(os.environ, {GAME_EXE_ENV: RELOCATED}):
            self.assertEqual(str(resolve_target()), RELOCATED)
            self.assertEqual(str(stage3_resolve_target()), RELOCATED)
        self.assertEqual(str(resolve_target(RELOCATED)), RELOCATED)
        self.assertEqual(load_profile(RELOCATED)['target'], RELOCATED)
        self.assertFalse(load_profile(RELOCATED)['memory_read'])
        with self.assertRaises(ValueError):
            Stage3Client(1, expected_path='relative/starcraft.exe')

    @unittest.skipUnless(os.name == 'nt', 'Windows process API')
    def test_winapi_pins_or_refreshes_the_selected_target(self):
        api = WinAPI(target=RELOCATED)
        self.assertEqual(str(api.target_path()), RELOCATED)
        self.assertEqual(str(api.target), RELOCATED)
        with patch.dict(os.environ, {GAME_EXE_ENV: RELOCATED}):
            self.assertEqual(str(WinAPI().target_path()), RELOCATED)
            self.assertEqual(str(api.target_path(RELOCATED)), RELOCATED)

    def test_current_and_prior_artifact_and_loader_allowlists_remain_compatible(self):
        token = 'a' * 32
        self.assertEqual(native_episode_artifacts.RELEASE, 'v69')
        self.assertEqual(stage5_client.Client.protocol_version, 27)
        self.assertEqual(stage5_client.Client.dll_path, native_episode_artifacts.TEMPLATE)
        self.assertEqual(native_episode_artifacts.TEMPLATE.name,
                         'scapi_stage5_v69_selected_path.dll')
        self.assertEqual(native_episode_artifacts.NEXT_TEMPLATE.name,
                         'scapi_stage5_v69_next_episode.dll')
        self.assertEqual(native_episode_artifacts.LEGACY_V61_TEMPLATE.name,
                         'scapi_stage5_v61_gas_depletion.dll')
        self.assertIn(native_episode_artifacts.LEGACY_V61_TEMPLATE,
                      native_episode_artifacts.PRIOR_CANDIDATES)
        self.assertIn(native_episode_artifacts.LEGACY_V61_NEXT_TEMPLATE,
                      native_episode_artifacts.PRIOR_CANDIDATES)
        v67_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V67_LOADERS}
        self.assertEqual(v67_loaders, {'stage5_loader_v67_selected_path.exe',
                                       'stage5_loader_v67_next_episode.exe'})
        v68_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V68_LOADERS}
        self.assertEqual(v68_loaders, {'stage5_loader_v68_selected_path.exe',
                                       'stage5_loader_v68_next_episode.exe'})
        v69_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V69_LOADERS}
        self.assertEqual(v69_loaders, {'stage5_loader_v69_selected_path.exe',
                                       'stage5_loader_v69_next_episode.exe'})
        self.assertEqual(v69_loaders, {build_native.STABLE_LOADER_NAME,
                                       build_native.STABLE_NEXT_LOADER_NAME})
        v66_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V66_LOADERS}
        v65_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V65_LOADERS}
        v64_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V64_LOADERS}
        v63_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V63_LOADERS}
        v62_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V62_LOADERS}
        v61_loaders = {path.name for _dll, path in native_episode_artifacts.FIXED_V61_LOADERS}
        self.assertEqual(v62_loaders, {'stage5_loader_v62_selected_path.exe',
                                       'stage5_loader_v62_next_episode.exe'})
        self.assertEqual(v66_loaders, {'stage5_loader_v66_selected_path.exe',
                                       'stage5_loader_v66_next_episode.exe'})
        self.assertEqual(v65_loaders, {'stage5_loader_v65_selected_path.exe',
                                       'stage5_loader_v65_next_episode.exe'})
        self.assertEqual(v64_loaders, {'stage5_loader_v64_selected_path.exe',
                                       'stage5_loader_v64_next_episode.exe'})
        self.assertEqual(v63_loaders, {'stage5_loader_v63_selected_path.exe',
                                       'stage5_loader_v63_next_episode.exe'})
        self.assertEqual(v61_loaders, {'stage5_loader_v61_gas_depletion.exe',
                                       'stage5_loader_v61_next_episode.exe'})
        approved = {path.name for path in native_loader_runtime.APPROVED_LOADERS}
        self.assertTrue(v69_loaders <= approved)
        self.assertTrue(v68_loaders <= approved)
        self.assertTrue(v67_loaders <= approved)
        self.assertTrue(v66_loaders <= approved)
        self.assertTrue(v65_loaders <= approved)
        self.assertTrue(v64_loaders <= approved)
        self.assertTrue(v63_loaders <= approved)
        self.assertNotIn('stage5_loader_v70_selected_path.exe', approved)
        self.assertFalse(session_native_cleanup.approved_candidate(
            native_episode_artifacts.TEMPLATE.with_name('scapi_stage5_v70_selected_path.dll')))
        self.assertTrue(v62_loaders <= approved)
        self.assertTrue(v61_loaders <= approved)
        self.assertEqual(Path(session_native_cleanup.CANDIDATE).name,
                         build_native.STABLE_DLL_NAME)
        self.assertEqual(Path(session_native_cleanup.NEXT_CANDIDATE).name,
                         build_native.STABLE_NEXT_DLL_NAME)
        self.assertEqual(session_native_cleanup.PRIOR_V61_CANDIDATE,
                         native_episode_artifacts.LEGACY_V61_TEMPLATE.resolve().as_posix())
        self.assertIn(session_native_cleanup.PRIOR_V61_CANDIDATE,
                      session_native_cleanup.PRIOR_CANDIDATES)
        self.assertIn(session_native_cleanup.PRIOR_V61_CANDIDATE,
                      session_native_cleanup.ALLOWED_CANDIDATES)
        self.assertEqual(session_native_cleanup.GAME,
                         session_native_cleanup.DEFAULT_GAME)
        self.assertEqual(stage5_client.CANDIDATE.name,
                         'scapi_stage5_v69_selected_path.dll')
        stage5_prior = {path.name for path in stage5_client.PRIOR_CANDIDATES}
        for prior, template in (
                (session_native_cleanup.PRIOR_V68_CANDIDATE, native_episode_artifacts.LEGACY_V68_TEMPLATE),
                (session_native_cleanup.PRIOR_V68_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V68_NEXT_TEMPLATE),
                (session_native_cleanup.PRIOR_V67_CANDIDATE, native_episode_artifacts.LEGACY_V67_TEMPLATE),
                (session_native_cleanup.PRIOR_V67_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V67_NEXT_TEMPLATE),
                (session_native_cleanup.PRIOR_V66_CANDIDATE, native_episode_artifacts.LEGACY_V66_TEMPLATE),
                (session_native_cleanup.PRIOR_V66_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V66_NEXT_TEMPLATE),
                (session_native_cleanup.PRIOR_V65_CANDIDATE, native_episode_artifacts.LEGACY_V65_TEMPLATE),
                (session_native_cleanup.PRIOR_V65_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V65_NEXT_TEMPLATE),
                (session_native_cleanup.PRIOR_V64_CANDIDATE, native_episode_artifacts.LEGACY_V64_TEMPLATE),
                (session_native_cleanup.PRIOR_V64_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V64_NEXT_TEMPLATE),
                (session_native_cleanup.PRIOR_V63_CANDIDATE, native_episode_artifacts.LEGACY_V63_TEMPLATE),
                (session_native_cleanup.PRIOR_V63_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V63_NEXT_TEMPLATE),
                (session_native_cleanup.PRIOR_V62_CANDIDATE, native_episode_artifacts.LEGACY_V62_TEMPLATE),
                (session_native_cleanup.PRIOR_V62_NEXT_CANDIDATE, native_episode_artifacts.LEGACY_V62_NEXT_TEMPLATE)):
            self.assertEqual(prior, template.resolve().as_posix())
            self.assertIn(template, native_episode_artifacts.PRIOR_CANDIDATES)
            self.assertIn(template.name, stage5_prior)
            self.assertIn(prior, session_native_cleanup.PRIOR_CANDIDATES)
            self.assertIn(prior, session_native_cleanup.ALLOWED_CANDIDATES)
        self.assertIn('scapi_stage5_v61_gas_depletion.dll', stage5_prior)
        self.assertIn('scapi_stage5_v61_next_episode.dll', stage5_prior)
        layouts = native_episode_artifacts._episode_paths(token)
        self.assertEqual(layouts[0][1].name,
                         'scapi_stage5_v69_episode_' + token + '.dll')
        self.assertEqual(layouts[0][2].name, 'stage5_loader_v69_episode_' + token + '.exe')
        self.assertEqual(layouts[0][3], native_episode_artifacts.TEMPLATE)
        for version in (49, *range(51, 69)):
            with self.subTest(version=version):
                legacy = getattr(native_episode_artifacts, f'LEGACY_V{version}_TEMPLATE')
                paths = native_episode_artifacts._version_paths(f'v{version}', token)
                self.assertIn((*paths, legacy), layouts)
                self.assertEqual(native_episode_artifacts._episode_layout(paths[1])[3], legacy)
                self.assertIn(legacy, stage5_client.PRIOR_CANDIDATES)
                self.assertTrue(session_native_cleanup.approved_candidate(legacy))
        unknown = native_episode_artifacts._version_paths('v70', token)
        with self.assertRaisesRegex(ValueError, 'unapproved'):
            native_episode_artifacts._episode_layout(unknown[1])

    def test_wide_path_literal_is_ascii_and_exact(self):
        literal = build_native.wide_path_literal(RELOCATED)
        self.assertTrue(literal.startswith('L"'))
        self.assertTrue(literal.endswith('"'))
        self.assertNotIn(' ', literal)
        self.assertNotIn('星', literal)
        units = RELOCATED.encode('utf-16le')
        for index in range(0, len(units), 2):
            self.assertIn('\\x%04x' % int.from_bytes(units[index:index + 2], 'little'),
                          literal)
        self.assertEqual(native_episode_artifacts._wide_path_literal(RELOCATED), literal)


if __name__ == '__main__':
    unittest.main()
