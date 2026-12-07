"""DeskMini host entrypoint.

Usage:
    python3 main.py [--config PATH] [--check]

The user edits the application command in config/deskmini.yaml, starts the
host workflow, and DeskMini automatically launches that application.

Relative paths in the configuration (working_directory, command) are resolved
against the DeskMini project folder, so behaviour does not depend on which
directory DeskMini was started from (systemd, Docker, cron, ...).
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from deskmini.worker import run  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(prog="deskmini", description="DeskMini — Lightweight Application Runtime")
    parser.add_argument(
        "--config",
        default=os.path.join(ROOT, "config", "deskmini.yaml"),
        help="path to the DeskMini configuration file",
    )
    parser.add_argument("--check", action="store_true", help="validate configuration and exit without launching")
    args = parser.parse_args()
    config_path = os.path.abspath(args.config)  # resolve against the caller's cwd first
    os.chdir(ROOT)
    return run(config_path, check_only=args.check)


if __name__ == "__main__":
    sys.exit(main())
