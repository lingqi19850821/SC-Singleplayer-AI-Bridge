"""Read-only inspection of the game installation selected by a trusted host."""

from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass
import ntpath
import os
from pathlib import Path
import struct


GAME_EXE_ENV = 'SCAPI_GAME_EXE'
DEFAULT_GAME_EXE = 'D:/Starcraft/starcraft.exe'
NATIVE_LOADER_SUPPORTS_SELECTED_PATH = True
_KNOWN_105_VERSIONS = {(1, 0, 5, 0), (1, 0, 5, 1)}


@dataclass(frozen=True)
class GameInstall:
    executable: Path
    save_dir: Path
    version_matches: bool
    native_loader_path_matches: bool


def _validate_game_executable(value: str | os.PathLike[str]) -> str:
    """Return one normalized drive-absolute path to starcraft.exe.

    The selected path is never resolved against the current directory. UNC,
    device, drive-relative, alternate-data-stream and overlong forms fail closed.
    """
    try:
        text = os.fspath(value)
    except TypeError as error:
        raise ValueError('expected an absolute path to starcraft.exe') from error
    if not isinstance(text, str) or not text or '\0' in text:
        raise ValueError('expected an absolute path to starcraft.exe')
    if len(text) >= 260 or text.endswith(('\\', '/')):
        raise ValueError('expected a bounded absolute path to starcraft.exe')
    if (len(text) < 3 or not text[0].isascii() or not text[0].isalpha()
            or text[1] != ':' or text[2] not in '\\/'):
        raise ValueError('expected a drive-absolute path to starcraft.exe')
    normalized = text.replace('/', '\\')
    if ':' in normalized[2:] or any(char in normalized for char in '<>"|?*'):
        raise ValueError('expected a local drive path to starcraft.exe')
    normalized = ntpath.normpath(normalized)
    if len(normalized) >= 260 or ntpath.basename(normalized).casefold() != 'starcraft.exe':
        raise ValueError('expected an absolute path to starcraft.exe')
    return normalized


def resolve_game_executable(executable: str | os.PathLike[str] | None = None) -> str:
    """Resolve the selected game at call time: explicit, then environment, then default."""
    if executable is None:
        executable = os.environ.get(GAME_EXE_ENV, DEFAULT_GAME_EXE)
    return _validate_game_executable(executable)


def game_path_key(value: str | os.PathLike[str]) -> str:
    """Return the case-insensitive, normalized key used for process identity."""
    return ntpath.normcase(ntpath.normpath(os.fspath(value).replace('/', '\\'))).casefold()


def _is_matching_pe(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open('rb') as image:
        dos = image.read(64)
        if len(dos) != 64 or dos[:2] != b'MZ':
            return False
        pe_offset, = struct.unpack_from('<I', dos, 60)
        if pe_offset < len(dos):
            return False
        image.seek(pe_offset)
        header = image.read(24)
        if len(header) != 24:
            return False
        signature, machine, optional_size, flags = struct.unpack('<4sH14xHH', header)
        if signature != b'PE\0\0' or machine != 0x14C or optional_size < 96:
            return False
        if not flags & 0x0002 or flags & 0x2000:
            return False
        if os.fstat(image.fileno()).st_size < pe_offset + len(header) + optional_size:
            return False
        optional = image.read(32)
    if len(optional) != 32:
        return False
    magic, image_base = struct.unpack('<H26xI', optional)
    return magic == 0x10B and image_base == 0x00400000


def _windows_versions(path: Path) -> tuple[tuple[int, ...], ...]:
    if os.name != 'nt':
        return ()
    version = C.WinDLL('version.dll', winmode=0x00000800)
    size = version.GetFileVersionInfoSizeW
    size.argtypes = [W.LPCWSTR, C.POINTER(W.DWORD)]
    size.restype = W.DWORD
    read = version.GetFileVersionInfoW
    read.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p]
    read.restype = W.BOOL
    query = version.VerQueryValueW
    query.argtypes = [C.c_void_p, W.LPCWSTR, C.POINTER(C.c_void_p), C.POINTER(W.UINT)]
    query.restype = W.BOOL
    length = size(str(path), None)
    if not 0 < length <= 1024 * 1024:
        return ()
    data = C.create_string_buffer(length)
    info = C.c_void_p()
    count = W.UINT()
    if not read(str(path), 0, length, data) or not query(data, '\\', C.byref(info), C.byref(count)):
        return ()
    begin = C.addressof(data)
    if not info.value or count.value < 52 or not begin <= info.value <= begin + length - 52:
        return ()
    signature, _, file_high, file_low, product_high, product_low = struct.unpack(
        '<6I', C.string_at(info, 24),
    )
    if signature != 0xFEEF04BD:
        return ()
    return tuple((high >> 16, high & 0xFFFF, low >> 16, low & 0xFFFF)
                 for high, low in ((file_high, file_low), (product_high, product_low)))


def inspect_game_install(executable: str | os.PathLike[str] | None = None) -> GameInstall:
    """Inspect a selected file without starting, finding or attaching to a process.

    An explicit path overrides SCAPI_GAME_EXE. The version flag is an advisory
    feature check. The loader flag still reports whether the selected path is
    the canonical fixed path; NATIVE_LOADER_SUPPORTS_SELECTED_PATH announces
    that the current native loader no longer requires that fixed path.
    """
    path = Path(resolve_game_executable(executable))
    path_matches = game_path_key(path) == game_path_key(DEFAULT_GAME_EXE)
    try:
        version_matches = _is_matching_pe(path) and any(
            version in _KNOWN_105_VERSIONS for version in _windows_versions(path)
        )
    except (OSError, ValueError):
        version_matches = False
    return GameInstall(path, path.parent / 'save', version_matches, path_matches)
