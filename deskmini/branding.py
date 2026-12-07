"""DeskMini terminal branding (feature 15).

Prints the DeskMini wordmark exactly once when the worker starts.
- Uses truecolor gradients when the terminal supports them.
- Falls back to the xterm-256 palette, then to plain text.
- Prints version and detected OS below the logo.
No TUI, no menus, no repeated decorative output.
"""

from __future__ import annotations

import os
import platform
import sys

VERSION = "1.0.0"
TAGLINE = "Lightweight Application Runtime"

# Original wordmark composed for DeskMini (banner-style block glyphs).
_GLYPHS = {
    "D": ["██████╗ ", "██╔══██╗", "██║  ██║", "██║  ██║", "██████╔╝", "╚═════╝ "],
    "E": ["███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "███████╗", "╚══════╝"],
    "S": ["███████╗", "██╔════╝", "███████╗", "╚════██║", "███████║", "╚══════╝"],
    "K": ["██╗  ██╗", "██║ ██╔╝", "█████╔╝ ", "██╔═██╗ ", "██║  ██╗", "╚═╝  ╚═╝"],
    "M": ["███╗   ███╗", "████╗ ████║", "██╔████╔██║", "██║╚██╔╝██║", "██║ ╚═╝ ██║", "╚═╝     ╚═╝"],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "N": ["███╗   ██╗", "████╗  ██║", "██╔██╗ ██║", "██║╚██╗██║", "██║ ╚████║", "╚═╝  ╚═══╝"],
}

WORDMARK = "DESKMINI"


def _build_logo_lines():
    rows = len(next(iter(_GLYPHS.values())))
    lines = []
    for r in range(rows):
        lines.append(" ".join(_GLYPHS[ch][r] for ch in WORDMARK))
    return lines


LOGO_LINES = _build_logo_lines()

# Gradient stops: cyan -> blue -> violet -> magenta
_STOPS = [(34, 211, 238), (59, 130, 246), (139, 92, 246), (236, 72, 153)]


def _lerp_stops(t: float):
    t = min(max(t, 0.0), 1.0)
    seg = t * (len(_STOPS) - 1)
    i = min(int(seg), len(_STOPS) - 2)
    f = seg - i
    a, b = _STOPS[i], _STOPS[i + 1]
    return tuple(round(a[c] + (b[c] - a[c]) * f) for c in range(3))


def _rgb_to_256(r: int, g: int, b: int) -> int:
    # Map to the xterm 6x6x6 color cube with grayscale fallback.
    def cube(v):
        return 0 if v < 48 else 1 if v < 115 else min(5, (v - 35) // 40)
    rc, gc, bc = cube(r), cube(g), cube(b)
    c256 = 16 + 36 * rc + 6 * gc + bc
    # grayscale candidate
    gray_avg = (r + g + b) // 3
    if gray_avg > 238:
        g256 = 231
    else:
        g256 = 232 + max(0, min(23, (gray_avg - 3) // 10))
    # distance comparison
    def level(n):  # xterm cube levels: 0, 95, 135, 175, 215, 255
        return 0 if n == 0 else 55 + 40 * n

    def dist(idx):
        if 232 <= idx <= 255:
            gv = 8 + 10 * (idx - 232)
            return (r - gv) ** 2 + (g - gv) ** 2 + (b - gv) ** 2
        rr = level((idx - 16) // 36)
        gg = level(((idx - 16) % 36) // 6)
        bb = level((idx - 16) % 6)
        return (r - rr) ** 2 + (g - gg) ** 2 + (b - bb) ** 2
    return c256 if dist(c256) <= dist(g256) else g256


def _enable_windows_ansi() -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        if kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING):
            return True
    except Exception:
        pass
    return False


def color_support(stream=None) -> str:
    """Return one of: 'none', '256', 'truecolor'."""
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR") is not None:
        return "none"
    is_tty = hasattr(stream, "isatty") and stream.isatty()
    if not is_tty:
        return "none"
    if os.name == "nt" and not _enable_windows_ansi():
        return "none"
    term = os.environ.get("TERM", "")
    if term == "dumb":
        return "none"
    ct = os.environ.get("COLORTERM", "").lower()
    if ct in ("truecolor", "24bit", "yes", "1"):
        return "truecolor"
    if "256" in term or os.name == "nt":
        return "256"
    return "256" if term else "none"


def _gradient_line(line: str, level: str) -> str:
    width = max(len(line), 1)
    out = []
    for i, ch in enumerate(line):
        if ch == " ":
            out.append(ch)
            continue
        r, g, b = _lerp_stops(i / (width - 1) if width > 1 else 0)
        if level == "truecolor":
            out.append(f"\x1b[38;2;{r};{g};{b}m{ch}")
        else:
            out.append(f"\x1b[38;5;{_rgb_to_256(r, g, b)}m{ch}")
    out.append("\x1b[0m")
    return "".join(out)


def _can_encode(stream, text: str) -> bool:
    enc = getattr(stream, "encoding", None) or "ascii"
    try:
        text.encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def render_banner(stream=None) -> None:
    """Print the DeskMini banner once: logo, tagline, version + OS."""
    out = stream or sys.stdout
    level = color_support(out)
    fancy = _can_encode(out, "".join(LOGO_LINES) + "\u00b7")
    sep = "\u00b7" if fancy else "-"
    info = f"v{VERSION} {sep} {platform.system()} {platform.release()} {sep} {platform.machine()}"
    if fancy:
        for line in LOGO_LINES:
            print(line if level == "none" else _gradient_line(line, level), file=out)
    else:
        print(f"{WORDMARK} ({TAGLINE})", file=out)
    if level == "none":
        if fancy:
            print(TAGLINE, file=out)
        print(info, file=out)
    else:
        print(f"\x1b[2m{TAGLINE}\x1b[0m", file=out)
        print(f"\x1b[1m{info}\x1b[0m", file=out)


if __name__ == "__main__":
    render_banner()
