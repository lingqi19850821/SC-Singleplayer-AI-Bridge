"""Immutable per-episode identities for current builds and legacy cleanup.

Import performs no work. The bridge exports a per-image mailbox and uses
per-image private buffers. It has no named shared mapping. The process/creation
writer mutex deliberately remains shared so two clients cannot submit
concurrently to the same game.
"""
from pathlib import Path, PureWindowsPath
import json
import os
import re
import secrets
import subprocess

ROOT = Path(__file__).resolve().parents[1]
EPISODE_ROOT = ROOT / 'build/stage5/episodes'
# The builder, transport, loader and cleanup share one release identity.
# When advancing it, retain the previous pairs and their episode templates.
RELEASE = 'v69'
TEMPLATE = ROOT / f'build/stage5/scapi_stage5_{RELEASE}_selected_path.dll'
NEXT_TEMPLATE = ROOT / f'build/stage5/scapi_stage5_{RELEASE}_next_episode.dll'
LEGACY_V68_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v68_selected_path.dll'
LEGACY_V68_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v68_next_episode.dll'
LEGACY_V67_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v67_selected_path.dll'
LEGACY_V67_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v67_next_episode.dll'
LEGACY_V66_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v66_selected_path.dll'
LEGACY_V66_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v66_next_episode.dll'
LEGACY_V65_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v65_selected_path.dll'
LEGACY_V65_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v65_next_episode.dll'
LEGACY_V64_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v64_selected_path.dll'
LEGACY_V64_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v64_next_episode.dll'
LEGACY_V63_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v63_selected_path.dll'
LEGACY_V63_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v63_next_episode.dll'
LEGACY_V62_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v62_selected_path.dll'
LEGACY_V62_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v62_next_episode.dll'
LEGACY_V61_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v61_gas_depletion.dll'
LEGACY_V61_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v61_next_episode.dll'
LEGACY_V60_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v60_offscreen_alerts.dll'
LEGACY_V60_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v60_next_episode.dll'
LEGACY_V59_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v59_placement_alerts.dll'
LEGACY_V59_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v59_next_episode.dll'
LEGACY_V58_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v58_game_api.dll'
LEGACY_V58_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v58_next_episode.dll'
LEGACY_V57_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v57_damage_overlay.dll'
LEGACY_V57_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v57_next_episode.dll'
LEGACY_V56_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v56_ui_error.dll'
LEGACY_V56_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v56_next_episode.dll'
LEGACY_V55_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v55_stability.dll'
LEGACY_V55_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v55_next_episode.dll'
LEGACY_V54_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v54_stability.dll'
LEGACY_V54_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v54_next_episode.dll'
LEGACY_V53_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v53_stability.dll'
LEGACY_V53_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v53_next_episode.dll'
LEGACY_V52_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v52_cargo_stationary.dll'
LEGACY_V52_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v52_next_episode.dll'
LEGACY_V51_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v51_perception_fixes.dll'
LEGACY_V51_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v51_next_episode.dll'
LEGACY_V49_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v49_minimap_ping.dll'
LEGACY_V49_NEXT_TEMPLATE = ROOT / 'build/stage5/scapi_stage5_v49_next_episode.dll'
PRIOR_CANDIDATES = (LEGACY_V68_TEMPLATE, LEGACY_V68_NEXT_TEMPLATE,
                    LEGACY_V67_TEMPLATE, LEGACY_V67_NEXT_TEMPLATE,
                    LEGACY_V66_TEMPLATE, LEGACY_V66_NEXT_TEMPLATE,
                    LEGACY_V65_TEMPLATE, LEGACY_V65_NEXT_TEMPLATE,
                    LEGACY_V64_TEMPLATE, LEGACY_V64_NEXT_TEMPLATE,
                    LEGACY_V63_TEMPLATE, LEGACY_V63_NEXT_TEMPLATE,
                    LEGACY_V62_TEMPLATE, LEGACY_V62_NEXT_TEMPLATE,
                    LEGACY_V61_TEMPLATE, LEGACY_V61_NEXT_TEMPLATE,
                    LEGACY_V60_TEMPLATE, LEGACY_V60_NEXT_TEMPLATE,
                    LEGACY_V59_TEMPLATE, LEGACY_V59_NEXT_TEMPLATE,
                    LEGACY_V58_TEMPLATE, LEGACY_V58_NEXT_TEMPLATE,
                    LEGACY_V57_TEMPLATE, LEGACY_V57_NEXT_TEMPLATE,
                    LEGACY_V56_TEMPLATE, LEGACY_V56_NEXT_TEMPLATE,
                    LEGACY_V55_TEMPLATE, LEGACY_V55_NEXT_TEMPLATE,
                    LEGACY_V54_TEMPLATE, LEGACY_V54_NEXT_TEMPLATE,
                    LEGACY_V53_TEMPLATE, LEGACY_V53_NEXT_TEMPLATE,
                    LEGACY_V52_TEMPLATE, LEGACY_V52_NEXT_TEMPLATE,
                    LEGACY_V51_TEMPLATE, LEGACY_V51_NEXT_TEMPLATE,
                    LEGACY_V49_TEMPLATE, LEGACY_V49_NEXT_TEMPLATE)
CURRENT_LOADERS = FIXED_V69_LOADERS = (
    (TEMPLATE, ROOT / f'build/stage5/stage5_loader_{RELEASE}_selected_path.exe'),
    (NEXT_TEMPLATE, ROOT / f'build/stage5/stage5_loader_{RELEASE}_next_episode.exe'))
FIXED_V68_LOADERS = ((LEGACY_V68_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v68_selected_path.exe'),
                     (LEGACY_V68_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v68_next_episode.exe'))
FIXED_V67_LOADERS = ((LEGACY_V67_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v67_selected_path.exe'),
                     (LEGACY_V67_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v67_next_episode.exe'))
FIXED_V66_LOADERS = ((LEGACY_V66_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v66_selected_path.exe'),
                     (LEGACY_V66_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v66_next_episode.exe'))
FIXED_V65_LOADERS = ((LEGACY_V65_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v65_selected_path.exe'),
                     (LEGACY_V65_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v65_next_episode.exe'))
FIXED_V64_LOADERS = ((LEGACY_V64_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v64_selected_path.exe'),
                     (LEGACY_V64_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v64_next_episode.exe'))
FIXED_V63_LOADERS = ((LEGACY_V63_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v63_selected_path.exe'),
                     (LEGACY_V63_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v63_next_episode.exe'))
FIXED_V62_LOADERS = ((LEGACY_V62_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v62_selected_path.exe'),
                     (LEGACY_V62_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v62_next_episode.exe'))
FIXED_V61_LOADERS = ((LEGACY_V61_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v61_gas_depletion.exe'),
                     (LEGACY_V61_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v61_next_episode.exe'))
FIXED_V60_LOADERS = ((LEGACY_V60_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v60_offscreen_alerts.exe'),
                     (LEGACY_V60_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v60_next_episode.exe'))
FIXED_V59_LOADERS = ((LEGACY_V59_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v59_placement_alerts.exe'),
                     (LEGACY_V59_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v59_next_episode.exe'))
FIXED_V58_LOADERS = ((LEGACY_V58_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v58_game_api.exe'),
                     (LEGACY_V58_NEXT_TEMPLATE, ROOT / 'build/stage5/stage5_loader_v58_next_episode.exe'))
FIXED_V57_DAMAGE_OVERLAY_LOADER = ROOT / 'build/stage5/stage5_loader_v57_damage_overlay.exe'
FIXED_V57_NEXT_LOADER = ROOT / 'build/stage5/stage5_loader_v57_next_episode.exe'
FIXED_V57_LOADERS = ((LEGACY_V57_TEMPLATE, FIXED_V57_DAMAGE_OVERLAY_LOADER),
                     (LEGACY_V57_NEXT_TEMPLATE, FIXED_V57_NEXT_LOADER))
FIXED_V56_UI_ERROR_LOADER = ROOT / 'build/stage5/stage5_loader_v56_ui_error.exe'
FIXED_V56_NEXT_LOADER = ROOT / 'build/stage5/stage5_loader_v56_next_episode.exe'
FIXED_V56_LOADERS = ((LEGACY_V56_TEMPLATE, FIXED_V56_UI_ERROR_LOADER),
                     (LEGACY_V56_NEXT_TEMPLATE, FIXED_V56_NEXT_LOADER))
FIXED_V55_STABILITY_LOADER = ROOT / 'build/stage5/stage5_loader_v55_stability.exe'
FIXED_V55_NEXT_LOADER = ROOT / 'build/stage5/stage5_loader_v55_next_episode.exe'
FIXED_V55_LOADERS = ((LEGACY_V55_TEMPLATE, FIXED_V55_STABILITY_LOADER),
                     (LEGACY_V55_NEXT_TEMPLATE, FIXED_V55_NEXT_LOADER))
FIXED_V54_STABILITY_LOADER = ROOT / 'build/stage5/stage5_loader_v54_stability.exe'
FIXED_V54_NEXT_LOADER = ROOT / 'build/stage5/stage5_loader_v54_next_episode.exe'
FIXED_V54_LOADERS = ((LEGACY_V54_TEMPLATE, FIXED_V54_STABILITY_LOADER),
                     (LEGACY_V54_NEXT_TEMPLATE, FIXED_V54_NEXT_LOADER))
FIXED_V53_STABILITY_LOADER = ROOT / 'build/stage5/stage5_loader_v53_stability.exe'
FIXED_V53_NEXT_LOADER = ROOT / 'build/stage5/stage5_loader_v53_next_episode.exe'
FIXED_V53_LOADERS = ((LEGACY_V53_TEMPLATE, FIXED_V53_STABILITY_LOADER),
                     (LEGACY_V53_NEXT_TEMPLATE, FIXED_V53_NEXT_LOADER))
SOURCE = ROOT / 'native/stage5_loader.c'
SCHEMA = 'scapi.native-episode-artifact.v1'


def _key(path):
    return str(PureWindowsPath(path)).casefold()


def _wide_path_literal(path):
    """ASCII-only C wide literal for TCC command lines with spaces or CJK."""
    units = str(PureWindowsPath(path)).encode('utf-16le')
    return 'L"' + ''.join('\\x%04x' % int.from_bytes(units[i:i + 2], 'little')
                          for i in range(0, len(units), 2)) + '"'


def _plain_chain(path):
    # Inspect lexical ancestors before resolve: resolving first hides junctions.
    path = Path(os.path.abspath(path))
    for item in (*reversed(path.parents), path):
        if item.exists() or item.is_symlink():
            info = item.lstat()
            if item.is_symlink() or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('episode artifact reparse path forbidden')
    return path


def _version_paths(version, token):
    if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{32}', token):
        raise ValueError('invalid episode artifact identity')
    directory = EPISODE_ROOT / token
    return (directory,
            directory / ('scapi_stage5_' + version + '_episode_' + token + '.dll'),
            directory / ('stage5_loader_' + version + '_episode_' + token + '.exe'))


def fits_win32_path(path):
    # The loader counts WCHARs and needs room for the terminator.
    return len(str(PureWindowsPath(path)).encode('utf-16le')) < 260 * 2


def _current_layouts(token):
    original = _version_paths(RELEASE, token)
    yield original
    if not all(map(fits_win32_path, original[1:])):
        # Keep the full image identity, scapi_ inventory prefix and exclusive
        # directory. Only the descriptive part of each name is redundant.
        directory = original[0]
        stem = 'scapi_' + token
        yield directory, directory / (stem + '.dll'), directory / (stem + '.exe')


def _paths(token):
    for layout in _current_layouts(token):
        if all(map(fits_win32_path, layout[1:])):
            return layout
    raise ValueError('Episode files exceed the Win32 path limit. Rebuild in a shorter API directory.')


def check_episode_paths():
    """Check future generated names without allocating an identity or files."""
    _paths('0' * 32)


def _legacy_v56_paths(token):
    """v56 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v56', token)


def _legacy_v55_paths(token):
    """v55 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v55', token)


def _legacy_v54_paths(token):
    """v54 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v54', token)


def _legacy_v53_paths(token):
    """v53 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v53', token)


def _legacy_v52_paths(token):
    """v52 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v52', token)


def _legacy_v51_paths(token):
    """v51 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v51', token)


def _legacy_v49_paths(token):
    """v49 episode names remain recognized for cleanup of prior attempts."""
    return _version_paths('v49', token)


def _episode_paths(token):
    # Recognition is independent of whether a new build would fit here.
    current = tuple((*layout, TEMPLATE) for layout in _current_layouts(token))
    legacy68 = _version_paths('v68', token)
    legacy67 = _version_paths('v67', token)
    legacy66 = _version_paths('v66', token)
    legacy65 = _version_paths('v65', token)
    legacy64 = _version_paths('v64', token)
    legacy63 = _version_paths('v63', token)
    legacy62 = _version_paths('v62', token)
    legacy61 = _version_paths('v61', token)
    legacy60 = _version_paths('v60', token)
    legacy59 = _version_paths('v59', token)
    legacy58 = _version_paths('v58', token)
    legacy57 = _version_paths('v57', token)
    legacy56 = _legacy_v56_paths(token)
    legacy55 = _legacy_v55_paths(token)
    legacy54 = _legacy_v54_paths(token)
    legacy53 = _legacy_v53_paths(token)
    legacy52 = _legacy_v52_paths(token)
    legacy51 = _legacy_v51_paths(token)
    legacy49 = _legacy_v49_paths(token)
    return (*current,
            (*legacy68, LEGACY_V68_TEMPLATE),
            (*legacy67, LEGACY_V67_TEMPLATE),
            (*legacy66, LEGACY_V66_TEMPLATE),
            (*legacy65, LEGACY_V65_TEMPLATE),
            (*legacy64, LEGACY_V64_TEMPLATE),
            (*legacy63, LEGACY_V63_TEMPLATE),
            (*legacy62, LEGACY_V62_TEMPLATE),
            (*legacy61, LEGACY_V61_TEMPLATE),
            (*legacy60, LEGACY_V60_TEMPLATE),
            (*legacy59, LEGACY_V59_TEMPLATE),
            (*legacy58, LEGACY_V58_TEMPLATE),
            (*legacy57, LEGACY_V57_TEMPLATE),
            (legacy56[0], legacy56[1], legacy56[2], LEGACY_V56_TEMPLATE),
            (legacy55[0], legacy55[1], legacy55[2], LEGACY_V55_TEMPLATE),
            (legacy54[0], legacy54[1], legacy54[2], LEGACY_V54_TEMPLATE),
            (legacy53[0], legacy53[1], legacy53[2], LEGACY_V53_TEMPLATE),
            (legacy52[0], legacy52[1], legacy52[2], LEGACY_V52_TEMPLATE),
            (legacy51[0], legacy51[1], legacy51[2], LEGACY_V51_TEMPLATE),
            (legacy49[0], legacy49[1], legacy49[2], LEGACY_V49_TEMPLATE))


def _episode_layout(candidate):
    path = Path(os.path.abspath(candidate))
    for directory, dll, loader, template in _episode_paths(path.parent.name):
        if _key(path) == _key(dll):
            return directory, dll, loader, template
    raise ValueError('unapproved episode candidate path')


def episode_spec(candidate):
    """Validate only the exact host recipe, not an arbitrary DLL/EXE directory."""
    path = Path(os.path.abspath(candidate))
    token = path.parent.name
    directory, dll, loader, template = _episode_layout(candidate)
    _plain_chain(directory); _plain_chain(dll); _plain_chain(loader)
    descriptor_path = directory / 'artifact.json'
    _plain_chain(descriptor_path)
    if descriptor_path.stat().st_size > 4096:
        raise ValueError('episode artifact descriptor too large')
    descriptor = json.loads(descriptor_path.read_text(encoding='utf-8'))
    # Compact names lack a version. Only releases using this layout
    # can supply an exact prior template. The byte check still applies.
    if dll.name == 'scapi_' + token + '.dll' and isinstance(descriptor, dict):
        for prior in (LEGACY_V68_TEMPLATE, LEGACY_V67_TEMPLATE, LEGACY_V66_TEMPLATE, LEGACY_V65_TEMPLATE, LEGACY_V64_TEMPLATE, LEGACY_V63_TEMPLATE):
            if descriptor.get('source_candidate') == str(prior):
                template = prior
                break
    expected = {'schema': SCHEMA, 'identity': token, 'candidate': str(dll), 'loader': str(loader),
                'source_candidate': str(template), 'loader_source': str(SOURCE)}
    if descriptor != expected:
        raise ValueError('episode artifact recipe changed')
    _plain_chain(template)
    if dll.stat().st_size != template.stat().st_size or dll.read_bytes() != template.read_bytes():
        raise ValueError('episode candidate differs from fixed source')
    # Literal Win32 allowlist is compiled into this episode's loader. The trusted
    # source directory and compiler recipe are the same boundary as fixed builds.
    if loader.stat().st_size > 2 * 1024 * 1024 or (str(PureWindowsPath(dll)) + '\0').encode('utf-16le') not in loader.read_bytes():
        raise ValueError('episode loader exact candidate allowlist missing')
    return str(dll), loader


def _fixed_loader(loader, loaders, template, version):
    """Recognize only immutable fixed loaders without editing the central
    loader allowlist module."""
    path = Path(os.path.abspath(loader))
    for candidate, expected in loaders:
        if _key(path) != _key(expected):
            continue
        _plain_chain(candidate); _plain_chain(path)
        if not candidate.is_file() or not path.is_file():
            return None
        if (candidate.stat().st_size != template.stat().st_size or
                candidate.read_bytes() != template.read_bytes()):
            raise ValueError('fixed ' + version + ' candidate differs from immutable source')
        if (path.stat().st_size > 2 * 1024 * 1024 or
                (str(PureWindowsPath(candidate)) + '\0').encode('utf-16le') not in path.read_bytes()):
            raise ValueError('fixed ' + version + ' loader exact candidate allowlist missing')
        return expected
    return None


def _fixed_v69_loader(loader):
    return _fixed_loader(loader, CURRENT_LOADERS, TEMPLATE, RELEASE)


def _fixed_v68_loader(loader):
    return _fixed_loader(loader, FIXED_V68_LOADERS, LEGACY_V68_TEMPLATE, 'v68')


def _fixed_v67_loader(loader):
    return _fixed_loader(loader, FIXED_V67_LOADERS, LEGACY_V67_TEMPLATE, 'v67')


def _fixed_v66_loader(loader):
    return _fixed_loader(loader, FIXED_V66_LOADERS, LEGACY_V66_TEMPLATE, 'v66')


def _fixed_v65_loader(loader):
    return _fixed_loader(loader, FIXED_V65_LOADERS, LEGACY_V65_TEMPLATE, 'v65')


def _fixed_v64_loader(loader):
    return _fixed_loader(loader, FIXED_V64_LOADERS, LEGACY_V64_TEMPLATE, 'v64')


def _fixed_v63_loader(loader):
    return _fixed_loader(loader, FIXED_V63_LOADERS, LEGACY_V63_TEMPLATE, 'v63')


def _fixed_v62_loader(loader):
    return _fixed_loader(loader, FIXED_V62_LOADERS, LEGACY_V62_TEMPLATE, 'v62')


def _fixed_v61_loader(loader):
    return _fixed_loader(loader, FIXED_V61_LOADERS, LEGACY_V61_TEMPLATE, 'v61')


def _fixed_v60_loader(loader):
    return _fixed_loader(loader, FIXED_V60_LOADERS, LEGACY_V60_TEMPLATE, 'v60')


def _fixed_v59_loader(loader):
    return _fixed_loader(loader, FIXED_V59_LOADERS, LEGACY_V59_TEMPLATE, 'v59')


def _fixed_v58_loader(loader):
    return _fixed_loader(loader, FIXED_V58_LOADERS, LEGACY_V58_TEMPLATE, 'v58')


def _fixed_v57_loader(loader):
    return _fixed_loader(loader, FIXED_V57_LOADERS, LEGACY_V57_TEMPLATE, 'v57')


def _fixed_v56_loader(loader):
    return _fixed_loader(loader, FIXED_V56_LOADERS, LEGACY_V56_TEMPLATE, 'v56')


def _fixed_v55_loader(loader):
    return _fixed_loader(loader, FIXED_V55_LOADERS, LEGACY_V55_TEMPLATE, 'v55')


def _fixed_v54_loader(loader):
    return _fixed_loader(loader, FIXED_V54_LOADERS, LEGACY_V54_TEMPLATE, 'v54')


def _fixed_v53_loader(loader):
    return _fixed_loader(loader, FIXED_V53_LOADERS, LEGACY_V53_TEMPLATE, 'v53')


def approved_episode_candidate(candidate):
    try:
        episode_spec(candidate)
        return True
    except (OSError, ValueError, TypeError):
        return False


def approved_episode_loader(loader):
    try:
        path = Path(os.path.abspath(loader))
        for recognize in (_fixed_v69_loader, _fixed_v68_loader, _fixed_v67_loader, _fixed_v66_loader, _fixed_v65_loader, _fixed_v64_loader, _fixed_v63_loader, _fixed_v62_loader, _fixed_v61_loader, _fixed_v60_loader, _fixed_v59_loader, _fixed_v58_loader, _fixed_v57_loader, _fixed_v56_loader, _fixed_v55_loader, _fixed_v54_loader, _fixed_v53_loader):
            fixed = recognize(path)
            if fixed is not None:
                return fixed
        for _, dll, expected, _template in _episode_paths(path.parent.name):
            if _key(path) == _key(expected):
                episode_spec(dll)
                return expected
        return None
    except (OSError, ValueError, TypeError):
        return None


def build_episode_candidate(*, compiler=None):
    """Copy unchanged bridge bytes and compile one exact-path loader, once.

    No game/process discovery or injection occurs here. Old images are never
    overwritten or deleted; their private memory remains until ordinary game exit.
    """
    # Standalone checkout: require an explicit compiler or SCAPI_TCC.
    configured = compiler or os.environ.get('SCAPI_TCC')
    if not configured:
        raise ValueError('explicit compiler or SCAPI_TCC required')
    compiler = _plain_chain(configured).resolve(strict=True)
    directory, dll, loader = _paths(secrets.token_hex(16))
    _plain_chain(EPISODE_ROOT); _plain_chain(TEMPLATE); _plain_chain(compiler); _plain_chain(SOURCE)
    EPISODE_ROOT.mkdir(parents=True, exist_ok=True)
    directory.mkdir(exist_ok=False)
    with dll.open('xb') as stream:
        stream.write(TEMPLATE.read_bytes())
    define = '-DSCAPI_STAGE5_DLL_PATH=' + _wide_path_literal(dll)
    result = subprocess.run([str(compiler), '-Wall', '-Werror', define, str(SOURCE), '-o', str(loader), '-luser32'],
                            capture_output=True, text=True, timeout=30)
    (directory / 'build-result.json').write_text(json.dumps({'returncode': result.returncode,
        'stdout': result.stdout, 'stderr': result.stderr}), encoding='utf-8')
    if result.returncode:
        raise ValueError('episode loader compilation failed; artifacts retained, no install')
    descriptor = {'schema': SCHEMA, 'identity': directory.name, 'candidate': str(dll), 'loader': str(loader),
                  'source_candidate': str(TEMPLATE), 'loader_source': str(SOURCE)}
    with (directory / 'artifact.json').open('x', encoding='utf-8') as stream:
        json.dump(descriptor, stream)
    return episode_spec(dll)
