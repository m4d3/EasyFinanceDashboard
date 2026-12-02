"""Where the app keeps its database.

Portable by default: the packaged exe keeps its data in a folder beside itself,
so copying the exe and that folder moves everything. When that folder cannot
be written (the exe sits in Program Files), it falls back to %LOCALAPPDATA%.
The owner may choose another folder in Settings; the environment variable
FINANCE_DASHBOARD_DATA beats that choice, and the choice beats the defaults.
"""
from collections.abc import Callable
import ctypes
from dataclasses import dataclass
import functools
import json
import logging
import os
from pathlib import Path
import sys
import tempfile

APP_NAME = "FinanceDashboard"
ENVIRONMENT_OVERRIDE = "FINANCE_DASHBOARD_DATA"


DATABASE_NAME = "finance.sqlite3"
# LocalSystem and the Administrators group: Windows itself and backup tools run as them, and an
# administrator can take any folder over anyway. SIDs, not names: names change with the Windows language.
SYSTEM_SID, ADMINISTRATORS_SID = "S-1-5-18", "S-1-5-32-544"
SE_FILE_OBJECT, DACL_SECURITY_INFORMATION, PROTECTED_DACL_SECURITY_INFORMATION = 1, 0x4, 0x80000000


def writable(folder: Path) -> bool:
    """Probe with an anonymous temporary file. A fixed probe name raced: two requests probing
    at once, or a virus scanner holding the fresh file, made the delete fail and sent the app
    to the empty fallback folder (measured 2026-12-02: some starts showed no bookings)."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def keep_private(folder: Path) -> None:
    """Let only the current Windows user, SYSTEM and Administrators open the folder and its files.

    The default ACL of a folder beside the exe, or of the source checkout, usually lets every user
    of the PC read it, and with it every booking. A folder that grants anyone else is rewritten on
    each start. A drive without ACLs (FAT, some network shares) only logs a warning: the app still
    starts. Other systems keep their permissions."""
    if os.name != "nt":
        return
    try:
        user = current_user_sid()
        allowed = {user, SYSTEM_SID, ADMINISTRATORS_SID}
        granted = granted_sids(folder)
        if granted is None or not granted <= allowed or user not in granted:
            restrict(folder, user)
    except OSError as error:
        logging.getLogger(__name__).warning("Could not limit %s to your Windows account: %s", folder, error)


@functools.cache
def _windows_api():
    from ctypes import wintypes
    # Own DLL handles: argtypes set on the shared ctypes.windll would change them for every caller.
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD)]
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
    advapi32.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                               ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                               ctypes.POINTER(ctypes.c_void_p)]
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.SetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                               ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    advapi32.SetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.GetAce.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    advapi32.GetSecurityDescriptorDacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
                                                   ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
    return advapi32, kernel32


def _sid_string(sid: int) -> str:
    advapi32, kernel32 = _windows_api()
    text = ctypes.c_wchar_p()
    if not advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return text.value
    finally:
        kernel32.LocalFree(ctypes.cast(text, ctypes.c_void_p))


def current_user_sid() -> str:
    from ctypes import wintypes
    advapi32, kernel32 = _windows_api()
    token_query, token_user = 0x8, 1
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), token_query, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD()
        advapi32.GetTokenInformation(token, token_user, None, 0, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(token, token_user, buffer, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        # TOKEN_USER starts with a pointer to the user's SID.
        return _sid_string(ctypes.c_void_p.from_buffer(buffer).value)
    finally:
        kernel32.CloseHandle(token)


def granted_sids(folder: Path) -> set[str] | None:
    """Every SID an allow entry of the folder's ACL names; None for no ACL at all, which allows everyone."""
    advapi32, kernel32 = _windows_api()
    dacl, descriptor = ctypes.c_void_p(), ctypes.c_void_p()
    error = advapi32.GetNamedSecurityInfoW(str(folder), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION, None, None,
                                           ctypes.byref(dacl), None, ctypes.byref(descriptor))
    if error:
        raise ctypes.WinError(error)
    try:
        if not dacl.value:
            return None
        # ACL header: revision, padding (1 byte each), size, entry count (2 bytes each).
        count = ctypes.c_uint16.from_address(dacl.value + 4).value
        sids = set()
        for index in range(count):
            entry = ctypes.c_void_p()
            if not advapi32.GetAce(dacl, index, ctypes.byref(entry)):
                raise ctypes.WinError(ctypes.get_last_error())
            kind = ctypes.c_uint8.from_address(entry.value).value
            if kind == 1:  # ACCESS_DENIED_ACE grants nothing
                continue
            # An ACCESS_ALLOWED_ACE: a 4-byte header, the access mask, then the SID. Any other kind
            # of entry gets a placeholder, so the folder counts as open and is rewritten.
            sids.add(_sid_string(entry.value + 8) if kind == 0 else f"entry type {kind}")
        return sids
    finally:
        kernel32.LocalFree(descriptor)


def restrict(folder: Path, user: str) -> None:
    """Replace the folder's ACL; protected, so the parent's entries no longer flow in. Windows passes
    the new inheritable entries down to the files already inside."""
    from ctypes import wintypes
    advapi32, kernel32 = _windows_api()
    full_control = "(A;OICI;FA;;;{})"
    sddl = "D:P" + "".join(full_control.format(sid) for sid in (user, SYSTEM_SID, ADMINISTRATORS_SID))
    descriptor = ctypes.c_void_p()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        present, defaulted, dacl = wintypes.BOOL(), wintypes.BOOL(), ctypes.c_void_p()
        if not advapi32.GetSecurityDescriptorDacl(descriptor, ctypes.byref(present), ctypes.byref(dacl),
                                                  ctypes.byref(defaulted)):
            raise ctypes.WinError(ctypes.get_last_error())
        error = advapi32.SetNamedSecurityInfoW(str(folder), SE_FILE_OBJECT,
                                               DACL_SECURITY_INFORMATION | PROTECTED_DACL_SECURITY_INFORMATION,
                                               None, None, dacl, None)
        if error:
            raise ctypes.WinError(error)
    finally:
        kernel32.LocalFree(descriptor)


@dataclass(frozen=True)
class DataLocation:
    folder: Path
    fixed: bool = False  # FINANCE_DASHBOARD_DATA names it, so Settings cannot change it
    unavailable: Path | None = None  # the saved folder, when it could not be used at start


def location_file() -> Path:
    """Where the owner's choice of data folder is saved: outside every data folder, so the choice
    survives a moved or missing one."""
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME / "location.json"
    return Path(__file__).resolve().parents[2] / ".data-location.json"


def saved_folder() -> Path | None:
    try:
        return Path(json.loads(location_file().read_text(encoding="utf-8"))["data_folder"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as error:
        logging.getLogger(__name__).warning("Ignoring the saved data folder in %s: %s", location_file(), error)
        return None


def save_folder(folder: Path) -> None:
    target = location_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    # Written beside and swapped in, so a crash mid-write never leaves a half choice behind.
    partial = target.with_suffix(".tmp")
    partial.write_text(json.dumps({"data_folder": str(folder)}), encoding="utf-8")
    os.replace(partial, target)


def data_location(default: Callable[[], Path] | None = None) -> DataLocation:
    """The environment variable, then the owner's saved choice, then `default` (data_folder)."""
    override = os.environ.get(ENVIRONMENT_OVERRIDE)
    if override:
        return DataLocation(Path(override), fixed=True)
    chosen = saved_folder()
    fallback = (default or data_folder)()
    if chosen is None:
        return DataLocation(fallback)
    # A saved folder always held a database when it was chosen. Without one (a drive not connected),
    # opening it would silently start an empty database there.
    database = chosen / DATABASE_NAME
    if database.is_file() and os.access(database, os.R_OK | os.W_OK):
        return DataLocation(chosen)
    return DataLocation(fallback, unavailable=chosen)


def same_folder(first: Path, second: Path) -> bool:
    return os.path.normcase(first.resolve()) == os.path.normcase(second.resolve())


def checked_folder(text: str, current: Path) -> Path:
    """The folder the owner typed, created if missing; ValueError says what to do instead."""
    folder = Path(text.strip())
    if not text.strip() or not folder.is_absolute():
        raise ValueError("Enter the full path of a folder, starting with its drive, for example D:\\Finance.")
    folder = folder.resolve()
    # The packaged exe unpacks itself to a temporary folder that Windows deletes when the app closes.
    unpacked = getattr(sys, "_MEIPASS", None)
    if unpacked and folder.is_relative_to(Path(unpacked).resolve()):
        raise ValueError("This folder belongs to the running program and is deleted when it closes. "
                         "Choose a folder in your user folder or on another drive.")
    if same_folder(folder, current):
        raise ValueError("The database is already in this folder. Choose another one.")
    if not writable(folder):
        raise ValueError(f"This app cannot create or write to {folder}. "
                         "Choose a folder in your user folder or on a drive you can write to.")
    return folder


def data_folder() -> Path:
    """The folder used when the owner has chosen none."""
    override = os.environ.get(ENVIRONMENT_OVERRIDE)
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).resolve().parent / f"{APP_NAME}-data"
        # Existing bookings always win: never switch to another folder because a probe failed.
        if (beside / DATABASE_NAME).is_file() or writable(beside):
            return beside
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
    # A source checkout keeps its data inside the repository, ignored by git.
    return Path(__file__).resolve().parents[2] / ".data"
