"""What the emails say."""
from datetime import datetime
from html import escape

from . import chart
from .units import humidity_text, metric_text, temp_text

BUCKETS = {"daily": 600, "weekly": 3600, "monthly": 4 * 3600}
NAMES = {"temp": "Temperature", "humidity": "Humidity"}
LOW_BATTERY = 20


def when(ts):
    return datetime.fromtimestamp(ts).strftime("%d %b %Y, %H:%M")


def duration(minutes):
    hours, rest = divmod(int(minutes), 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


def safe_ranges(config):
    return {m: (a["low"], a["high"]) if a["on"] else None for m, a in config["alerts"].items()}


def _notes(store, config, start, end, count):
    notes = []
    expected = (end - start) // 60
    if count < expected * 0.95:
        notes.append(f"Readings cover {count / expected:.0%} of this period.")
    for metric, limits in safe_ranges(config).items():
        if limits:
            minutes = store.minutes_outside(start, end, metric, *limits)
            text = " to ".join(metric_text(metric, v, config["unit"]) for v in limits)
            notes.append(f"{NAMES[metric]} was outside {text} for {duration(minutes)}." if minutes
                         else f"{NAMES[metric]} stayed within {text}.")
    battery = (store.get("live") or {}).get("battery")
    if battery is not None and battery <= LOW_BATTERY:
        notes.append(f"The sensor's battery is low ({battery} %).")
    if store.get("error"):
        notes.append(f"Last sync problem: {store.get('error')}")
    return notes


def compose(store, config, kind, start, end):
    """-> (subject, text, html, png). html and png are None when there is no data."""
    unit = config["unit"]
    span = f"{when(start)} to {when(end)}"
    stats = store.summary(start, end)
    if stats is None:
        problem = store.get("error") or "The sensor has not been read in this period."
        return (f"{kind.capitalize()} climate report: no data", f"No readings for {span}.\n\n{problem}\n", None, None)

    rows = store.series(start, end, BUCKETS[kind])
    notes = _notes(store, config, start, end, stats["count"])
    table = [
        ("Temperature", *(temp_text(stats[key], unit) for key in ("tAvg", "tMin", "tMax"))),
        ("Humidity", *(humidity_text(stats[key]) for key in ("hAvg", "hMin", "hMax"))),
    ]
    subject = (f"{kind.capitalize()} climate report: {temp_text(stats['tAvg'], unit)}, "
               f"{humidity_text(stats['hAvg'])} on average")
    text = [f"{span}", ""]
    text += [f"{name}: average {avg}, lowest {low}, highest {high}" for name, avg, low, high in table]
    text += [""] + notes + [""]
    png = chart.render(rows, (start, end), BUCKETS[kind], unit, safe_ranges(config))
    return subject, "\n".join(text), _html(kind, span, table, notes), png


def _html(kind, span, table, notes):
    cell = 'style="padding:8px 16px 8px 0;border-bottom:1px solid #e7e7e7;text-align:left"'
    head = "".join(f"<th {cell}>{h}</th>" for h in ("", "Average", "Lowest", "Highest"))
    body = "".join("<tr>" + "".join(f"<td {cell}>{escape(v)}</td>" for v in row) + "</tr>" for row in table)
    lines = "".join(f'<p style="margin:6px 0">{escape(note)}</p>' for note in notes)
    return (
        '<div style="font-family:system-ui,sans-serif;font-size:15px;color:#191919;background:#ffffff;'
        'max-width:640px;padding:16px">'
        f'<h1 style="font-size:20px;margin:0 0 4px">{kind.capitalize()} climate report</h1>'
        f'<p style="margin:0 0 16px;color:#666666">{escape(span)}</p>'
        f'<table style="border-collapse:collapse;margin-bottom:20px"><tr>{head}</tr>{body}</table>'
        '<img src="{chart}" width="640" style="max-width:100%;height:auto" '
        'alt="Temperature and humidity over the period; the table above has the figures">'
        f'<div style="margin-top:16px">{lines}</div></div>'
    )


def alert_message(events, unit):
    """-> (subject, text)"""
    lines, titles = [], []
    for event in events:
        name = NAMES[event["metric"]]
        value, low, high = (metric_text(event["metric"], event[key], unit) for key in ("value", "low", "high"))
        if event["kind"] == "recovered":
            titles.append(f"{name} back to normal: {value}")
            lines.append(f"{name} is {value}, back inside the safe range of {low} to {high}. "
                         f"It had been outside since {when(event['since'])}.")
        else:
            still = "still " if event["kind"] == "still" else ""
            titles.append(f"{name} {still}too {event['side']}: {value}")
            lines.append(f"{name} is {value}, {still}outside the safe range of {low} to {high}. "
                         f"First noticed {when(event['since'])}.")
    return "; ".join(titles), "\n\n".join(lines) + "\n"
