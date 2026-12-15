"""Write a secret file so that it is never readable by other users, not even for an instant.

The temporary file is created with mode 0600 (`os.open`), filled, flushed to disk and renamed over the target, so
readers see the old or the new content, never a partial file, and the permissions are right from the first byte.
On Windows the mode bits mean little, so the file's ACL is also restricted to the current user (best effort).
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import uuid
from pathlib import Path

from .atomic import replace_atomic

log = logging.getLogger("pardeh.privatefile")


_user_sid: str | None = None


def _current_user_sid() -> str | None:
    """SID string of the current user (cached), through the Win32 API; None when it cannot be read."""
    global _user_sid
    if _user_sid is not None:
        return _user_sid or None
    try:
        import ctypes
        from ctypes import wintypes
        adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE  # 64-bit handles and pointers need explicit types
        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
        k32.LocalFree.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        token = wintypes.HANDLE()
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            raise OSError("OpenProcessToken")
        try:
            size = wintypes.DWORD()
            adv.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))  # TokenUser: ask for the size
            buf = ctypes.create_string_buffer(size.value)
            if not adv.GetTokenInformation(token, 1, buf, size, ctypes.byref(size)):
                raise OSError("GetTokenInformation")
            sid_ptr = ctypes.c_void_p.from_buffer(buf).value  # TOKEN_USER starts with a PSID pointer
            out = wintypes.LPWSTR()
            if not adv.ConvertSidToStringSidW(ctypes.c_void_p(sid_ptr), ctypes.byref(out)):
                raise OSError("ConvertSidToStringSidW")
            _user_sid = out.value or ""
            k32.LocalFree(ctypes.cast(out, ctypes.c_void_p))
        finally:
            k32.CloseHandle(token)
    except Exception as e:  # noqa: BLE001 - falls back to icacls
        log.info("could not read the user SID (%s)", e)
        _user_sid = ""
    return _user_sid or None


def _restrict_windows_acl(path: Path) -> None:
    """Windows: only the current user may access the file (protected DACL, no inherited entries). Done in-process through
    the Win32 API (microseconds), because this runs under the settings lock and inside API requests; `icacls` (a 50-100 ms
    subprocess) is only the fallback. Failure is logged, never fatal."""
    if sys.platform != "win32":
        return
    sid = _current_user_sid()
    if sid:
        try:
            import ctypes
            from ctypes import wintypes
            adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
            adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
            adv.SetFileSecurityW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
            k32.LocalFree.argtypes = [ctypes.c_void_p]
            sd = ctypes.c_void_p()
            # D:P = protected DACL (inheritance cut), one allow entry: file-all for the current user.
            if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(f"D:P(A;;FA;;;{sid})", 1, ctypes.byref(sd), None):
                raise OSError("ConvertStringSecurityDescriptor")
            try:
                if not adv.SetFileSecurityW(str(path), 0x4 | 0x80000000, sd):  # DACL_SECURITY_INFORMATION | PROTECTED_DACL_SECURITY_INFORMATION
                    raise OSError("SetFileSecurity")
            finally:
                k32.LocalFree(sd)
            return
        except Exception as e:  # noqa: BLE001
            log.info("in-process ACL failed (%s); using icacls", type(e).__name__)
    user = os.environ.get("USERNAME")
    if not user:
        return
    try:  # remove inherited access, then grant the current user only; failure is logged, never fatal
        subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:F"], capture_output=True, timeout=15, check=True)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("could not restrict the ACL of %s: %s", path.name, type(e).__name__)


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")  # unique: two writers never share a temp file
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        _restrict_windows_acl(tmp)
        replace_atomic(tmp, path)  # atomic; retried while a Windows reader holds the target open
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
