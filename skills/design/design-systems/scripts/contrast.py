"""WCAG 2.x contrast checks for colors and design-token pairs.

Usage:
    contrast.py "#767676" "#ffffff"
    contrast.py --tokens tokens.json --pairs pairs.json

tokens.json follows the Design Tokens Community Group format: `$value` is a
hex string, an `oklch(L C H)` string, a `{"colorSpace": "srgb" | "oklch",
"components": [...]}` object, or an alias like `{color.gray.900}`. pairs.json
lists `{"fg", "bg", "use"}` with use `text` (4.5:1, SC 1.4.3), `large-text`
(3:1), or `ui` (3:1, SC 1.4.11), and an optional `alpha` (0-1) for a color used
at reduced opacity (`text-primary/85`): it is blended over bg before measuring,
because a token that passes solid can fail faded.
Exit 1 when any pair fails. The ratio is WCAG 2's formula, which is what
conformance is judged by today; APCA is not used because it is not part of a
published WCAG recommendation.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

THRESHOLDS = {"text": 4.5, "large-text": 3.0, "ui": 3.0}


def _channel(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def ratio(fg: str, bg: str) -> float:
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(min(1.0, max(0.0, c)) * 255):02x}" for c in rgb)


def oklch_to_hex(lightness: float, chroma: float, hue: float) -> str:
    """OKLCH to gamma-encoded sRGB (Ottosson's OKLab matrices), clipped to the gamut."""
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    lms = [(lightness + x * a + y * b) ** 3 for x, y in
           ((0.3963377774, 0.2158037573), (-0.1055613458, -0.0638541728), (-0.0894841775, -1.2914855480))]
    linear = [sum(k * v for k, v in zip(row, lms)) for row in
              ((4.0767416621, -3.3077115913, 0.2309699292),
               (-1.2684380046, 2.6097574011, -0.3413193965),
               (-0.0041960863, -0.7034186147, 1.7076147010))]
    return _hex(12.92 * c if c <= 0.0031308 else 1.055 * max(c, 0) ** (1 / 2.4) - 0.055 for c in linear)


def _oklch_string(value: str) -> str | None:
    m = re.fullmatch(r"oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+)(?:deg)?\s*\)", value.strip(), re.I)
    if not m:
        return None
    lightness = float(m[1]) / (100 if m[2] else 1)
    return oklch_to_hex(lightness, float(m[3]), float(m[4]))


def blend(fg: str, bg: str, alpha: float) -> str:
    """Source-over of fg at alpha onto an opaque bg, in gamma-encoded sRGB as browsers composite."""
    to_rgb = lambda h: [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]  # noqa: E731
    return _hex(alpha * f + (1 - alpha) * b for f, b in zip(to_rgb(fg), to_rgb(bg)))


def _lookup(tokens: dict, path: str) -> dict:
    node = tokens
    for part in path.split("."):
        node = node[part]
    return node


def resolve(tokens: dict, path: str, seen: tuple[str, ...] = ()) -> str:
    if path in seen:
        raise ValueError(f"alias cycle: {' -> '.join(seen + (path,))}")
    value = _lookup(tokens, path)["$value"]
    if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
        return resolve(tokens, value[1:-1], seen + (path,))
    if isinstance(value, dict):
        if "hex" in value:
            return value["hex"].lower()
        if value.get("colorSpace") == "srgb":
            return _hex(value["components"][:3])
        if value.get("colorSpace") == "oklch":
            return oklch_to_hex(*value["components"][:3])
        raise ValueError(f"{path}: color space {value.get('colorSpace')!r} needs a hex fallback")
    return _oklch_string(str(value)) or str(value).lower()


def check_pairs(tokens: dict, pairs: list[dict]) -> list[dict]:
    results = []
    for p in pairs:
        fg, bg = resolve(tokens, p["fg"]), resolve(tokens, p["bg"])
        r = ratio(blend(fg, bg, p["alpha"]) if "alpha" in p else fg, bg)
        need = THRESHOLDS[p.get("use", "text")]
        results.append({**p, "ratio": round(r, 2), "need": need, "pass": r >= need})
    return results


def main(argv: list[str]) -> int:
    if len(argv) == 2 and not argv[0].startswith("--"):
        r = ratio(argv[0], argv[1])
        print(f"{r:.2f}:1  text {'pass' if r >= 4.5 else 'fail'}  large/ui {'pass' if r >= 3 else 'fail'}")
        return 0
    if len(argv) == 4 and argv[0] == "--tokens" and argv[2] == "--pairs":
        tokens = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        results = check_pairs(tokens, json.loads(Path(argv[3]).read_text(encoding="utf-8")))
        for r in results:
            print(f"{'ok  ' if r['pass'] else 'FAIL'} {r['fg']}{'/' + str(r['alpha']) if 'alpha' in r else ''} on {r['bg']} ({r.get('use', 'text')}): {r['ratio']}:1, needs {r['need']}:1")
        return 0 if all(r["pass"] for r in results) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
