"""DeskMini startup pipeline, signal handling and exit codes.

banner -> load/validate config -> host compatibility -> resolve executable
       -> launch -> monitor -> cleanup

Exit codes:
    0  clean start/stop, or --check passed
    1  application kept failing (exited non-zero and restarts were exhausted)
    2  configuration error
    3  application incompatible with the detected host OS
    4  configured executable not found on this host
"""

from __future__ import annotations

import logging
import signal
import sys
import threading

from . import branding
from .apprunner import AppRunner
from .config import ConfigError, load_config
from .hostinfo import check_compatibility, host_summary, resolve_executable

EXIT_OK = 0
EXIT_APP_FAILED = 1
EXIT_CONFIG = 2
EXIT_INCOMPATIBLE = 3
EXIT_NOT_FOUND = 4

log = logging.getLogger("deskmini")


def _setup_logging() -> None:
    if not log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s [deskmini] %(levelname)s %(message)s", "%H:%M:%S"))
        log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def run(config_path: str, check_only: bool = False) -> int:
    _setup_logging()
    branding.render_banner()

    try:
        cfg = load_config(config_path)
    except ConfigError as exc:
        log.error("configuration error: %s", exc)
        return EXIT_CONFIG

    ok, message = check_compatibility(cfg["command"])
    if not ok:
        log.error("incompatible application on %s: %s", host_summary(), message)
        return EXIT_INCOMPATIBLE

    executable = resolve_executable(cfg["command"])
    if executable is None:
        log.error("executable not found on this host: %s", cfg["command"])
        return EXIT_NOT_FOUND
    cfg["resolved_command"] = executable

    if check_only:
        log.info("configuration OK (%s -> %s)", cfg["name"], executable)
        return EXIT_OK

    if not cfg["auto_start"]:
        log.info("execution.auto_start is false; nothing launched")
        return EXIT_OK

    runner = AppRunner(cfg)
    stop_requested = threading.Event()

    def _on_signal(signum, _frame):
        log.info("received signal %s; shutting down", signum)
        stop_requested.set()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):  # SIGBREAK exists on Windows only
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, _on_signal)
            except (ValueError, OSError):  # not in the main thread / unsupported
                pass

    try:
        runner.start()
    except FileNotFoundError as exc:
        log.error("executable not found: %s", exc)
        return EXIT_NOT_FOUND
    except OSError as exc:
        log.error("failed to launch application: %s", exc)
        return EXIT_APP_FAILED

    try:
        while not stop_requested.wait(0.5):
            if runner.finished.is_set():
                break
    finally:
        runner.shutdown()

    if stop_requested.is_set():
        return EXIT_OK
    if runner.exit_code not in (None, 0):
        return EXIT_APP_FAILED
    return EXIT_OK
