"""QR code rendering with segno (pure Python, PNG + SVG)."""

import io
import re

import segno

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
ERROR_LEVELS = {"L", "M", "Q", "H"}
MIN_SIZE, MAX_SIZE = 128, 1024
BORDER = 4


class QRError(ValueError):
    pass


def normalize_color(value: str, fallback: str) -> str:
    value = (value or "").strip()
    if HEX_RE.match(value):
        return value.upper()
    return fallback


def _make(data: str, ecc: str):
    data = (data or "").strip()
    if not data:
        raise QRError("There's nothing to encode yet — add a URL first.")
    if len(data) > 2000:
        raise QRError("That URL is too long to encode in a QR code.")
    level = (ecc or "M").upper()
    if level not in ERROR_LEVELS:
        level = "M"
    try:
        return segno.make(data, error=level, micro=False)
    except Exception as exc:
        raise QRError("We couldn't build a QR code for that URL. Try a shorter link.") from exc


def _scale(qr, size: int) -> int:
    width, _ = qr.symbol_size(scale=1, border=BORDER)
    return max(1, min(20, round(size / width)))


def qr_png_bytes(data: str, fg: str = "#080D19", bg: str = "#FFFFFF", size: int = 360, ecc: str = "M") -> bytes:
    qr = _make(data, ecc)
    size = min(max(int(size or 360), MIN_SIZE), MAX_SIZE)
    buffer = io.BytesIO()
    qr.save(
        buffer,
        kind="png",
        scale=_scale(qr, size),
        border=BORDER,
        dark=normalize_color(fg, "#080D19"),
        light=normalize_color(bg, "#FFFFFF"),
    )
    return buffer.getvalue()


def qr_svg_bytes(data: str, fg: str = "#080D19", bg: str = "#FFFFFF", size: int = 360, ecc: str = "M") -> bytes:
    qr = _make(data, ecc)
    size = min(max(int(size or 360), MIN_SIZE), MAX_SIZE)
    buffer = io.BytesIO()
    qr.save(
        buffer,
        kind="svg",
        scale=_scale(qr, size),
        border=BORDER,
        dark=normalize_color(fg, "#080D19"),
        light=normalize_color(bg, "#FFFFFF"),
        xmldecl=False,
        svgclass=None,
        lineclass=None,
    )
    return buffer.getvalue()


def qr_data_uri(data: str, fg: str, bg: str, size: int, ecc: str) -> str:
    import base64

    payload = qr_png_bytes(data, fg, bg, size, ecc)
    return "data:image/png;base64," + base64.b64encode(payload).decode("ascii")
