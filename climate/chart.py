"""The email's chart, drawn as a PNG because mail clients block SVG."""
import io
import math
from datetime import datetime

SCALE = 2  # drawn at twice the displayed size
WIDTH, PANEL, GAP = 640, 190, 18
LEFT, RIGHT, TOP, BOTTOM = 46, 62, 30, 24
SURFACE, INK, MUTED, GRID = "#ffffff", "#191919", "#666666", "#e7e7e7"
COLORS = {"temp": "#f47230", "humidity": "#257de0"}
SUPERSAMPLE = 2


def nice_ticks(low, high, count=4):
    """Round numbers that cover [low, high]."""
    span = max(high - low, 0.5)
    raw = span / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= raw)
    first, last = math.floor(low / step), math.ceil(high / step)
    last = max(last, first + 1)  # a steady reading still needs an axis
    return [round(i * step, 6) for i in range(first, last + 1)]


def time_ticks(start, end):
    """[(unix time, label)] at about six even places."""
    form = "%H:%M" if end - start <= 2 * 86400 else "%a %d" if end - start <= 8 * 86400 else "%d %b"
    step = (end - start) / 6
    return [(start + step * i, datetime.fromtimestamp(start + step * i).strftime(form)) for i in range(7)]


def segments(rows, bucket):
    """Split where data is missing, so the line never bridges a gap."""
    runs = []
    for row in rows:
        if not runs or row[0] - runs[-1][-1][0] > bucket * 2.5:
            runs.append([])
        runs[-1].append(row)
    return runs


def _blend(color, amount):
    channels = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    return tuple(round(255 + (c - 255) * amount) for c in channels)


def _panel(image, top, title, color, runs, window, safe, suffix):
    from PIL import ImageDraw, ImageFont

    k = SCALE * SUPERSAMPLE
    draw = ImageDraw.Draw(image)
    font = lambda size: ImageFont.load_default(size * k)  # noqa: E731
    x0, x1 = LEFT * k, (WIDTH - RIGHT) * k
    y0, y1 = (top + TOP) * k, (top + PANEL - BOTTOM) * k
    start, end = window
    values = [v for run in runs for row in run for v in row[2:4]]
    ticks = nice_ticks(min(values), max(values))
    low, high = ticks[0], ticks[-1]
    x = lambda t: x0 + (t - start) / (end - start) * (x1 - x0)  # noqa: E731
    y = lambda v: y1 - (v - low) / (high - low) * (y1 - y0)  # noqa: E731

    draw.text((0, top * k), title, fill=INK, font=font(13))
    for tick in ticks:
        draw.line([(x0, y(tick)), (x1, y(tick))], fill=GRID, width=k)
        draw.text((x0 - 8 * k, y(tick)), f"{tick:g}", fill=MUTED, font=font(11), anchor="rm")
    for moment, label in time_ticks(start, end):
        draw.text((x(moment), y1 + 7 * k), label, fill=MUTED, font=font(11), anchor="mt")
    for limit in safe or ():
        if low <= limit <= high:
            draw.line([(x0, y(limit)), (x1, y(limit))], fill=MUTED, width=k)
            draw.text((x1 + 6 * k, y(limit)), f"limit {limit:g}", fill=MUTED, font=font(10), anchor="lm")
    for run in runs:
        if len(run) > 1:
            band = [(x(r[0]), y(r[3])) for r in run] + [(x(r[0]), y(r[2])) for r in reversed(run)]
            draw.polygon(band, fill=_blend(color, 0.18))
    for run in runs:
        draw.line([(x(r[0]), y(r[1])) for r in run], fill=color, width=2 * k, joint="curve")
    last = runs[-1][-1]
    cx, cy = x(last[0]), y(last[1])
    draw.ellipse([cx - 6 * k, cy - 6 * k, cx + 6 * k, cy + 6 * k], fill=SURFACE)
    draw.ellipse([cx - 4 * k, cy - 4 * k, cx + 4 * k, cy + 4 * k], fill=color)
    near_limit = any(low <= s <= high and abs(y(s) - cy) < 14 * k for s in safe or ())
    offset = (-14 * k if near_limit else 0)
    draw.text((cx + 9 * k, cy + offset), f"{last[1]:.1f}{suffix}", fill=INK, font=font(12), anchor="lm")


def render(rows, window, bucket, unit, safe):
    """`rows` come from Store.series; `safe` maps a metric to (low, high) or None. Returns PNG bytes."""
    from PIL import Image

    from .units import convert

    k = SCALE * SUPERSAMPLE
    height = PANEL * 2 + GAP
    image = Image.new("RGB", (WIDTH * k, height * k), SURFACE)
    temp_rows = [[r[0]] + [convert(v, unit) for v in r[1:4]] for r in rows]
    humidity_rows = [[r[0]] + r[4:7] for r in rows]
    temp_safe = safe.get("temp") and [round(convert(v, unit), 1) for v in safe["temp"]]
    _panel(image, 0, f"Temperature (°{unit})", COLORS["temp"], segments(temp_rows, bucket), window, temp_safe, "°")
    _panel(image, PANEL + GAP, "Humidity (%)", COLORS["humidity"], segments(humidity_rows, bucket), window,
           safe.get("humidity"), "%")
    image = image.resize((WIDTH * SCALE, height * SCALE), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()
