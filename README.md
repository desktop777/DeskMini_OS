# DeskMini — Lightweight Application Runtime

DeskMini is a headless execution engine: you edit **one configuration file**,
start the host workflow, and DeskMini validates, launches, monitors and cleans
up the configured application. It prints an ASCII wordmark once at startup
and otherwise stays quiet — no TUI, no menus, no interactive CLI.

## Quick start

```bash
pip install -r requirements.txt   # optional (PyYAML); a built-in parser ships too
python3 main.py --check           # validate the configuration
python3 main.py                   # start DeskMini (launch + monitor + cleanup)
```

Edit `config/deskmini.yaml`:

```yaml
application:
  name: "My Application"
  command: "antigravity"        # <-- the only thing you normally change
  arguments: []
  working_directory: "./workspace"
  environment: {}
execution:
  auto_start: true
  cleanup_on_shutdown: true
```

Example commands (verify each exists and is supported on the actual host):

| Host | command |
| --- | --- |
| Windows / macOS / Linux | `antigravity` |
| Any | `code` |
| Linux | `firefox` |

## Configuration reference

| Key | Default | Meaning |
| --- | --- | --- |
| `application.name` | `application` | Display name used in DeskMini logs |
| `application.command` | — (required) | Executable name or absolute path |
| `application.arguments` | `[]` | Argument vector passed to the executable |
| `application.working_directory` | — (optional) | Working directory; must exist |
| `application.environment` | `{}` | Extra environment variables (values never logged) |
| `execution.auto_start` | `true` | Launch automatically at startup |
| `execution.cleanup_on_shutdown` | `true` | Graceful stop + process-group cleanup on shutdown |
| `execution.stop_timeout_seconds` | `10` | Grace period before SIGKILL escalation |
| `execution.restart.enabled` | `false` | Bounded restart on unexpected exit |
| `execution.restart.max_attempts` | `3` | Restart attempts cap |
| `execution.restart.delay_seconds` | `2` | Delay between restarts |

## Security model

- **No shell strings are ever executed.** Commands run via `subprocess.Popen`
with `shell=False` and a separate argument vector. Shell one-liners such as
`firefox; rm -rf /` are rejected at validation time.
- **No silent failures.** DeskMini exits with a clear log message:
exit `2` = invalid configuration, `3` = application listed as unsupported on this OS
(`WINDOWS_ONLY` in `hostinfo.py`, empty by default), `4` = executable not found.
- **Secrets stay out of logs.** Environment values are never printed, and
arguments like `--api_key=...` or `--token ...` are masked in DeskMini's
own log lines.
- Process groups: applications start in their own session/process group and
are terminated as a group (SIGTERM → grace period → SIGKILL escalation), so
no orphan children survive shutdown. If the first process is only a launcher that
exits with code 0, DeskMini keeps supervising the processes it started.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Clean start/stop, or `--check` passed |
| 1 | Application kept failing (non-zero exit, restarts exhausted) or could not be launched |
| 2 | Configuration error (bad YAML, bad paths, shell-string command) |
| 3 | Application incompatible with the detected host OS |
| 4 | Configured executable not found on this host |

## Project layout

```
deskmini/
├── main.py                  # host entrypoint (--config, --check)
├── config/deskmini.yaml     # the only file you edit
├── deskmini/
│   ├── branding.py          # ASCII wordmark + version/OS line (printed once)
│   ├── config.py            # YAML loading + strict validation
│   ├── hostinfo.py          # OS detection, executable resolution, compatibility
│   ├── apprunner.py         # launch / monitor / bounded restart / cleanup
│   └── worker.py            # startup pipeline + signal handling + exit codes
├── workspace/               # default working directory
├── tests/                   # python -m unittest discover -s tests
├── Dockerfile               # headless desktop host (see below)
├── docker/                  # entrypoint + fullscreen kiosk window-manager config
├── config/deskmini.docker.yaml   # config baked into the Docker image
├── .github/workflows/deskmini.yml  # CI: tests, then build + publish the image
└── requirements.txt
```

Relative paths in the configuration are resolved against the DeskMini folder, not
the directory you start it from.

## Run any desktop app in a browser (Docker)

The image starts a virtual screen (Xvfb), a kiosk window manager that forces every
window fullscreen with no decorations, and streams the screen to a web page
(x11vnc + noVNC). The container has no real GUI and no terminal; DeskMini launches
the app configured in `config/deskmini.docker.yaml`.

```bash
docker run -d --name deskmini --restart unless-stopped --shm-size=2g \
  -p 127.0.0.1:6080:6080 -e VNC_PASSWORD=change-me \
  ghcr.io/desktop777/deskmini:latest
# open http://localhost:6080/?autoconnect=1&resize=scale
```

VNC passwords are limited to 8 characters, so put HTTPS and a real login (Caddy,
Cloudflare Access, ...) in front of port 6080 before exposing it to the internet.
To run another app, install it in the `Dockerfile` and change `command` /
`arguments` in `config/deskmini.docker.yaml`.
