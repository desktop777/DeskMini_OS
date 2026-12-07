"""DeskMini configuration loading and validation (feature 16).

The user edits config/deskmini.yaml (command, arguments, working_directory,
environment, execution flags). DeskMini loads and strictly validates it at
startup. Nothing from configuration is ever executed through a shell string.
"""

from __future__ import annotations

import os
import re

SHELL_META = re.compile(r"[;&|`$<>\n\r]")


class ConfigError(Exception):
    """Raised for any invalid or unsupported configuration."""


# ---------------------------------------------------------------------------
# Built-in fallback YAML parser (used only when PyYAML is not installed)
# Supports: nested mappings, "key: value", flow lists [a, b], block lists
# ("- item"), quoted strings and "# comments".
# ---------------------------------------------------------------------------

def _strip_comment(line: str) -> str:
    """Remove a trailing '# comment' that is outside quotes."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _split_flow(inner: str):
    """Split 'a, "b, c", d' on commas that are outside quotes."""
    parts, buf, quote = [], [], None
    for ch in inner:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _parse_scalar(raw: str):
    raw = raw.strip()
    if raw == "":
        return ""
    if raw == "[]":
        return []
    if raw == "{}":
        return {}
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(p) for p in _split_flow(inner)]
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        return raw[1:-1]
    low = raw.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "none", "~"):
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        pass
    return raw


def _fallback_yaml(text: str) -> dict:
    """Minimal indentation-based parser for the DeskMini config shape."""
    root: dict = {}
    # stack entries: (indent, node, parent, key_in_parent)
    stack = [(-1, root, None, None)]
    for lineno, raw_line in enumerate(text.splitlines(), 1):
        raw_line = _strip_comment(raw_line).rstrip()
        if not raw_line.strip():
            continue
        if raw_line.startswith("\t") or raw_line.lstrip(" ").startswith("\t"):
            raise ConfigError(f"YAML line {lineno}: tabs are not allowed")
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()

        # ---- block list item ("- value")
        if line == "-" or line.startswith("- "):
            while len(stack) > 1 and indent < stack[-1][0]:
                stack.pop()
            ind, node, parent, key = stack[-1]
            if isinstance(node, dict) and not node and parent is not None:
                node = []
                parent[key] = node
                stack[-1] = (ind, node, parent, key)
            if not isinstance(node, list):
                raise ConfigError(f"YAML line {lineno}: unexpected list item")
            node.append(_parse_scalar(line[1:]))
            continue

        if ":" not in line:
            raise ConfigError(f"YAML line {lineno}: expected 'key: value'")
        key, _, val = line.partition(":")
        key = key.strip().strip('"').strip("'")
        val = val.strip()
        if not key:
            raise ConfigError(f"YAML line {lineno}: empty key")
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if not isinstance(parent, dict):
            raise ConfigError(f"YAML line {lineno}: unexpected mapping inside a list")
        if val == "":
            node = {}
            parent[key] = node
            stack.append((indent, node, parent, key))
        else:
            parent[key] = _parse_scalar(val)
    return root


def load_yaml(path: str) -> dict:
    if not os.path.isfile(path):
        raise ConfigError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"cannot read configuration file {path}: {exc}") from exc
    try:
        import yaml  # type: ignore
    except ImportError:
        return _fallback_yaml(text)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML: {exc}") from exc
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _require_str(value, what: str) -> str:
    if not isinstance(value, str) or value.strip() == "":
        raise ConfigError(f"{what} must be a non-empty string")
    return value.strip()


def _as_bool(value, what: str, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "yes", "on"):
            return True
        if low in ("false", "no", "off"):
            return False
    raise ConfigError(f"{what} must be true or false")


def _as_number(value, what: str, cast):
    if isinstance(value, bool):
        raise ConfigError(f"{what} must be a number")
    try:
        return cast(value)
    except (TypeError, ValueError):
        raise ConfigError(f"{what} must be a number") from None


def validate(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ConfigError("configuration root must be a mapping")
    app = data.get("application")
    if not isinstance(app, dict):
        raise ConfigError("missing required 'application' section")
    exec_ = data.get("execution") or {}
    if not isinstance(exec_, dict):
        raise ConfigError("'execution' section must be a mapping")

    name = app.get("name", "application")
    if not isinstance(name, str):
        raise ConfigError("application.name must be a string")

    command = _require_str(app.get("command"), "application.command")
    if SHELL_META.search(command):
        raise ConfigError(
            "application.command looks like a shell string; provide a single "
            "executable name or path (shell metacharacters are not allowed)"
        )
    if re.search(r"\s", command) and not any(sep in command for sep in ("/", "\\")):
        raise ConfigError(
            "application.command contains spaces; put only the executable here "
            "and move the rest into application.arguments"
        )

    args = app.get("arguments", []) or []
    if not isinstance(args, list) or any(not isinstance(a, (str, int, float)) for a in args):
        raise ConfigError("application.arguments must be a list of simple values")
    args = [str(a) for a in args]

    workdir = app.get("working_directory")
    if workdir is not None:
        workdir = os.path.abspath(os.path.expanduser(_require_str(workdir, "application.working_directory")))
        if not os.path.isdir(workdir):
            raise ConfigError(f"application.working_directory does not exist: {workdir}")

    env = app.get("environment", {}) or {}
    if not isinstance(env, dict):
        raise ConfigError("application.environment must be a mapping of string -> string")
    env = {str(k): str(v) for k, v in env.items()}

    auto_start = _as_bool(exec_.get("auto_start"), "execution.auto_start", True)
    cleanup = _as_bool(exec_.get("cleanup_on_shutdown"), "execution.cleanup_on_shutdown", True)
    stop_timeout = _as_number(exec_.get("stop_timeout_seconds", 10), "execution.stop_timeout_seconds", float)
    if stop_timeout <= 0:
        raise ConfigError("execution.stop_timeout_seconds must be > 0")

    restart = exec_.get("restart") or {}
    if not isinstance(restart, dict):
        raise ConfigError("execution.restart must be a mapping")
    restart_cfg = {
        "enabled": _as_bool(restart.get("enabled"), "execution.restart.enabled", False),
        "max_attempts": _as_number(restart.get("max_attempts", 3), "execution.restart.max_attempts", int),
        "delay_seconds": _as_number(restart.get("delay_seconds", 2), "execution.restart.delay_seconds", float),
    }
    if restart_cfg["max_attempts"] < 0 or restart_cfg["delay_seconds"] < 0:
        raise ConfigError("restart limits must be >= 0")

    return {
        "name": name,
        "command": command,
        "arguments": args,
        "working_directory": workdir,
        "environment": env,
        "auto_start": auto_start,
        "cleanup_on_shutdown": cleanup,
        "stop_timeout_seconds": stop_timeout,
        "restart": restart_cfg,
    }


def load_config(path: str) -> dict:
    return validate(load_yaml(path))
