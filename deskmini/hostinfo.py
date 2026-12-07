"""Host OS detection, executable resolution, compatibility checks."""

from __future__ import annotations

import os
import platform
import shutil


def host_summary() -> str:
    return f"{platform.system()} {platform.release()} ({platform.machine()})"


def is_windows() -> bool:
    return platform.system().lower().startswith("win")


def resolve_executable(command: str):
    """Return the resolved executable path, or None if it cannot be found."""
    if any(sep in command for sep in ("/", "\\")):
        path = os.path.abspath(os.path.expanduser(command))
        if is_windows():
            if os.path.isfile(path):
                return path
            # "C:\tools\app" -> try app.exe / app.cmd / ... like cmd.exe does
            for ext in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";"):
                if ext and os.path.isfile(path + ext):
                    return path + ext
            return None
        if not os.path.isfile(path):
            return None
        return path if os.access(path, os.X_OK) else None
    # shutil.which already honours PATHEXT on Windows.
    return shutil.which(command)


# Known host-restricted applications: {executable name: message}.
# Intentionally empty. Google Antigravity used to be listed here as
# "Windows only", but it ships for Windows, macOS and Linux, so listing it
# wrongly blocked Linux servers with exit code 3. Add an entry only for an
# application you have verified really cannot run on another OS.
WINDOWS_ONLY: dict = {}


def check_compatibility(command: str):
    """Return (ok, message). ok=False means the app cannot run on this host.

    Only answers the "is this app supported on this OS" question (exit code 3).
    Whether the executable exists is resolve_executable()'s job (exit code 4).
    """
    key = os.path.basename(command).lower()
    for suffix in (".exe", ".cmd", ".bat"):
        if key.endswith(suffix):
            key = key[: -len(suffix)]
            break
    if key in WINDOWS_ONLY and not is_windows():
        return False, WINDOWS_ONLY[key]
    return True, ""
