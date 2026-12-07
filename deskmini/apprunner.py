"""Launch, monitor and cleanly stop the configured application.

Security model:
- The command is always executed via subprocess.Popen with shell=False and a
  separate argument vector. No configuration value is ever passed to a shell.
- Environment values are never written to DeskMini logs.
- Arguments that look like secrets are masked in DeskMini's own log lines.
"""

from __future__ import annotations

import logging
import os
import re
import signal
import subprocess
import threading
import time

log = logging.getLogger("deskmini")

# A flag/key is secret-looking when any of its words is one of these
# ("--api-key", "--auth_token" match; "--keyboard", "--author" do not).
_SECRET_WORDS = {"key", "token", "secret", "password", "passwd", "apikey", "auth", "cred", "credential", "credentials"}
_SECRET_FLAGS = ("--token", "--api-key", "--apikey", "--api_key", "--password", "--secret")


def _is_secret_name(name: str) -> bool:
    words = [w for w in re.split(r"[_\-.]+", name.lstrip("-").lower()) if w]
    return any(w in _SECRET_WORDS for w in words)


def mask_argv(argv):
    """Return a display-safe copy of an argv list with secret values masked."""
    masked = []
    hide_next = False
    for arg in argv:
        if hide_next:
            masked.append("***")
            hide_next = False
            continue
        low = arg.lower()
        # exact flag ("--token abc") or "--token=abc" -- but not "--tokenizer"
        if any(low == p or low.startswith(p + "=") for p in _SECRET_FLAGS):
            if "=" in arg:
                masked.append(arg.split("=", 1)[0] + "=***")
            else:
                masked.append(arg)
                hide_next = True
            continue
        if "=" in arg and arg.startswith("-"):
            k = arg.split("=", 1)[0]
            if _is_secret_name(k):
                masked.append(k + "=***")
                continue
        masked.append(arg)
    return masked


class AppRunner:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.process: subprocess.Popen | None = None
        self.exit_code: int | None = None
        self.launches = 0
        self.finished = threading.Event()  # set when the monitor gives up / app is done
        self._stop = threading.Event()
        self._monitor: threading.Thread | None = None
        self._restarts_done = 0

    # ------------------------------------------------------------------ spawn
    def _spawn(self) -> None:
        """Start the process once. Does NOT start a monitor thread."""
        command = self.cfg.get("resolved_command") or self.cfg["command"]
        argv = [command, *self.cfg["arguments"]]
        env = os.environ.copy()
        env.update(self.cfg["environment"])  # values never logged
        kwargs = {
            "shell": False,
            "cwd": self.cfg["working_directory"] or None,
            "env": env,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": os.name != "nt",
        }
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True  # pgid == pid
        log.info("launching %s: %s", self.cfg["name"], " ".join(mask_argv(argv)))
        self.process = subprocess.Popen(argv, **kwargs)
        self.launches += 1

    def start(self) -> None:
        self._spawn()
        self._monitor = threading.Thread(target=self._monitor_loop, name="app-monitor", daemon=True)
        self._monitor.start()

    # ------------------------------------------------------------- group state
    def _group_alive(self) -> bool:
        """POSIX: True while any process of the app's session/group still runs.

        Lets DeskMini keep supervising launcher-style apps whose first process
        exits right away (code 0) after starting the real app, and lets stop()
        reach children even after the leader is gone.
        """
        if os.name == "nt" or self.process is None:
            return False
        try:
            os.killpg(self.process.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def _running(self) -> bool:
        return self.process is not None and (self.process.poll() is None or self._group_alive())

    def _signal_tree(self, force: bool) -> None:
        proc = self.process
        if proc is None:
            return
        if os.name == "nt":
            # taskkill /T walks the whole process tree; without /F it asks windows to close.
            cmd = ["taskkill", "/PID", str(proc.pid), "/T"] + (["/F"] if force else [])
            try:
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)
            except (OSError, subprocess.SubprocessError):
                try:
                    proc.kill() if force else proc.terminate()
                except OSError:
                    pass
            return
        sig = signal.SIGKILL if force else signal.SIGTERM
        try:
            os.killpg(proc.pid, sig)  # pgid == pid; works even after the leader exited
        except (ProcessLookupError, PermissionError, OSError):
            pass

    # --------------------------------------------------------------- monitor
    def _monitor_loop(self) -> None:
        group_note_shown = False
        try:
            while not self._stop.is_set():
                code = self.process.poll()
                if code is None:
                    self._stop.wait(0.5)
                    continue
                if code == 0 and self._group_alive():
                    if not group_note_shown:
                        log.info("launcher exited (code 0); still supervising its running processes")
                        group_note_shown = True
                    self._stop.wait(0.5)
                    continue
                self.exit_code = code
                if self._stop.is_set():
                    break
                if code == 0:
                    log.info("application exited normally (code 0)")
                    break
                rc = self.cfg["restart"]
                if rc["enabled"] and self._restarts_done < rc["max_attempts"]:
                    self._restarts_done += 1
                    log.warning(
                        "application exited with code %s; restart %s/%s in %ss",
                        code, self._restarts_done, rc["max_attempts"], rc["delay_seconds"],
                    )
                    self._signal_tree(force=True)  # don't leave leftovers next to the new instance
                    if self._stop.wait(rc["delay_seconds"]):
                        break  # shutdown requested while waiting -> do not relaunch
                    try:
                        self._spawn()  # same monitor keeps running; no second thread
                    except Exception as exc:  # noqa: BLE001 - keep worker alive
                        log.error("restart failed: %s", exc)
                        break
                    group_note_shown = False
                    continue
                log.warning("application exited with code %s", code)
                break
        finally:
            self.finished.set()

    # ------------------------------------------------------------------ stop
    def stop(self, timeout: float | None = None) -> None:
        timeout = timeout if timeout is not None else self.cfg["stop_timeout_seconds"]
        self._stop.set()
        if not self._running():
            return
        log.info("stopping application (grace period %.0fs)", timeout)
        self._signal_tree(force=False)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self._running():
                log.info("application stopped gracefully")
                return
            time.sleep(0.1)
        log.warning("grace period expired; forcing shutdown")
        self._signal_tree(force=True)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if not self._running():
                return
            time.sleep(0.1)
        log.error("application did not respond to force kill")

    # ------------------------------------------------------------ shutdown
    def shutdown(self) -> None:
        if self.cfg["cleanup_on_shutdown"]:
            self.stop()
        else:
            self._stop.set()
        if self._monitor is not None:
            self._monitor.join(timeout=2)
