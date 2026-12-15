"""Build the native bridge and bounded loader; never run either artifact.

SPDX-License-Identifier: AGPL-3.0-only
"""
from pathlib import Path, PureWindowsPath
import argparse
import json
import os
import struct
import subprocess
import sys

if __package__:
    from . import native_episode_artifacts as artifacts
else:
    # A direct 'python -I tools/build_native.py' omits the script directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import native_episode_artifacts as artifacts
    finally:
        del sys.path[0]

ROOT = Path(__file__).resolve().parents[1]
check_episode_paths = artifacts.check_episode_paths
fits_win32_path = artifacts.fits_win32_path
STABLE_DLL_NAME = artifacts.TEMPLATE.name
STABLE_NEXT_DLL_NAME = artifacts.NEXT_TEMPLATE.name
STABLE_LOADER_NAME = artifacts.CURRENT_LOADERS[0][1].name
STABLE_NEXT_LOADER_NAME = artifacts.CURRENT_LOADERS[1][1].name


def wide_path_literal(path):
    """Encode an exact Windows path as an ASCII-only C wide-string literal.

    Escaping every UTF-16 code unit keeps spaces and CJK out of the compiler
    command line while still producing the exact bytes verified in the loader.
    """
    units = str(PureWindowsPath(path)).encode('utf-16le')
    return 'L"' + ''.join('\\x%04x' % int.from_bytes(units[i:i + 2], 'little')
                          for i in range(0, len(units), 2)) + '"'


def pe32(path):
    data = path.read_bytes()
    if len(data) < 64 or data[:2] != b'MZ':
        raise ValueError('compiler did not produce a PE executable')
    offset = struct.unpack_from('<I', data, 0x3c)[0]
    if (data[offset:offset + 4] != b'PE\0\0' or
            struct.unpack_from('<H', data, offset + 4)[0] != 0x14c or
            struct.unpack_from('<H', data, offset + 24)[0] != 0x10b):
        raise ValueError('32-bit x86 TinyCC is required')


def compile_native(compiler, arguments):
    result = subprocess.run([str(compiler), *arguments],
                            capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout or 'native compilation failed')


def require_max_path(targets, parser):
    for target in targets:
        if not fits_win32_path(target):
            parser.error('exact loader DLL path must fit the existing Win32 MAX_PATH boundary')


def refuse_existing(targets, parser):
    if any(target.exists() or target.is_symlink() for target in targets):
        parser.error('output already exists; never overwrite a possibly resident image')


def verify_loader_allowlist(loader, dll):
    encoded = (str(PureWindowsPath(dll)) + '\0').encode('utf-16le')
    if encoded not in loader.read_bytes():
        raise RuntimeError('loader is missing the exact DLL path allowlist')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tcc', type=Path, required=True, help='existing 32-bit TinyCC executable')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'build/stage5')
    parser.add_argument('--visible-phase-diagnostic', action='store_true',
                        help=f'optional v50/ABI28 diagnostic source candidate; default {artifacts.RELEASE}/ABI27')
    args = parser.parse_args(argv)
    compiler = args.tcc.resolve(strict=True)
    output = args.output_dir.resolve()
    if not compiler.is_file():
        parser.error('--tcc must identify a file')

    stable = not args.visible_phase_diagnostic
    if stable:
        dll = output / STABLE_DLL_NAME
        next_dll = output / STABLE_NEXT_DLL_NAME
        loader = output / STABLE_LOADER_NAME
        next_loader = output / STABLE_NEXT_LOADER_NAME
        targets = (dll, next_dll, loader, next_loader)
    else:
        dll = output / 'scapi_stage5_v50_visible_phase_diagnostic.dll'
        next_dll = next_loader = None
        loader = output / 'stage5_loader_v50_visible_phase_diagnostic.exe'
        targets = (dll, loader)

    require_max_path(targets, parser)
    if stable and output == (ROOT / 'build/stage5').resolve():
        try:
            check_episode_paths()
        except ValueError as error:
            # An embedding host may only need the fixed pair.
            print(f'Warning: {error} Fixed builds remain available.', file=sys.stderr)
    refuse_existing(targets, parser)
    # Reserve this build directory against simultaneous builders. No stale lock is deleted.
    output.mkdir(parents=True, exist_ok=True)
    lock = output / '.native-build.lock'
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        refuse_existing(targets, parser)
        flags = ['-Wall', '-Werror']
        if args.visible_phase_diagnostic:
            flags.append('-DSCAPI_VISIBLE_PHASE_CANDIDATE')
        compile_native(compiler, [*flags, '-shared',
                                  str(ROOT / 'native/stage5_bridge.c'),
                                  '-o', str(dll), '-luser32'])
        pe32(dll)
        pairs = [(dll, loader)]
        if stable:
            # Copy after the bridge compiles, but create the destination exclusively:
            # an existing next-episode image is never overwritten.
            try:
                with next_dll.open('xb') as stream:
                    stream.write(dll.read_bytes())
            except FileExistsError:
                parser.error('output already exists; never overwrite a possibly resident image')
            pe32(next_dll)
            pairs.append((next_dll, next_loader))
        for built_dll, built_loader in pairs:
            define = '-DSCAPI_STAGE5_DLL_PATH=' + wide_path_literal(built_dll)
            compile_native(compiler, [*flags, define,
                                      str(ROOT / 'native/stage5_loader.c'),
                                      '-o', str(built_loader), '-luser32'])
            pe32(built_loader)
            verify_loader_allowlist(built_loader, built_dll)
        payload = {'dll': str(dll), 'loader': str(loader)}
        if stable:
            payload.update({'next_episode_dll': str(next_dll),
                            'next_episode_loader': str(next_loader)})
        payload.update({'protocol_version': 28 if args.visible_phase_diagnostic else 27,
                        'compiled_only': True, 'game_started': False})
        print(json.dumps(payload, indent=2))
    finally:
        os.close(descriptor)
        lock.unlink()


if __name__ == '__main__':
    main()
