"""One background pass: read the sensor, raise alerts, send what is due, publish for the panel."""
import asyncio
import fcntl
import json
import sys
import time
from contextlib import contextmanager
from datetime import datetime

from . import alerts, ble, config as settings, mail, report, schedule, system
from .protocol import MAX_HISTORY_MINUTES
from .store import Store

EARLY = 300  # the timer has some play; a sync this close to due is due
SILENT_SECONDS = 12 * 3600
FRESH_SECONDS = 3600
VIEWS = {"day": (86400, 600), "week": (7 * 86400, 3600), "month": (30 * 86400, 4 * 3600)}


class Busy(Exception):
    """Another run holds the lock."""


@contextmanager
def session():
    settings.ensure_dirs()
    store = Store(settings.state_dir() / "readings.db")
    try:
        yield store
    finally:
        store.close()


@contextmanager
def radio_session():
    """A session that owns the sensor, which accepts one connection at a time.

    Commands that leave the radio alone do not take this lock, so the panel's
    switches answer at once even during a long first sync.
    """
    with session() as store, open(settings.state_dir() / "lock", "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Busy("A sync is already running") from error
        yield store


def log(message):
    print(f"[govee-climate] {message}", file=sys.stderr)


def read_sensor(store, history):
    """Refresh the live reading and, when asked, the stored history. Returns True on success."""
    try:
        asyncio.run(_read(store, history))
    except ble.SensorError as error:
        log(error)
        store.set("error", str(error))
        return False
    store.set("error", None)
    return True


async def _read(store, history):
    heard = await ble.scan(store.get("sensor", ""))
    now = int(time.time())
    store.set("sensor", heard.name)  # stay with this one if a neighbour has another
    store.set("live", {"ts": now, "temp": heard.temp, "humidity": heard.humidity,
                       "battery": heard.battery, "rssi": heard.rssi})
    store.set("silenceTold", False)
    if history:
        last = store.last_ts()
        minutes = MAX_HISTORY_MINUTES if last is None else (now - last) // 60 + 5
        count = await ble.download(heard, minutes, store.add)
        store.set("lastSync", now)
        log(f"synced {count} minutes from {heard.name}")


def deliver(store, config, message):
    """Send, or note why not and hold off for a while. Returns True once sent."""
    try:
        mail.send(config["email"], settings.password(), message)
    except mail.MailError as error:
        log(error)
        failures = store.get("mailFailures", 0) + 1
        store.set("mailFailures", failures)
        store.set("mailRetryAt", time.time() + min(6 * 3600, 900 * 2 ** (failures - 1)) - EARLY)
        store.set("mailError", str(error))
        return False
    clear_mail_error(store)
    store.set("mailSent", int(time.time()))
    return True


def clear_mail_error(store):
    store.set("mailFailures", 0)
    store.set("mailRetryAt", 0)
    store.set("mailError", None)


def can_mail(store, config):
    return settings.email_ready(config) and time.time() >= store.get("mailRetryAt", 0)


def check_alerts(store, config):
    live, now = store.get("live"), int(time.time())
    if not live or now - live["ts"] > FRESH_SECONDS:
        return
    state, events = alerts.evaluate(live, config["alerts"], store.get("alertState", {}), now)
    if not events:
        store.set("alertState", state)
    elif can_mail(store, config):
        subject, text = report.alert_message(events, config["unit"])
        # Unsent news must stay news, so the state moves on only once it is out.
        if deliver(store, config, mail.build(config["email"], subject, text)):
            store.set("alertState", state)


def check_silence(store, config):
    live = store.get("live")
    wanted = any(a["on"] for a in config["alerts"].values()) or any(config["reports"][k] for k in schedule.KINDS)
    if not live or not wanted or store.get("silenceTold") or time.time() - live["ts"] < SILENT_SECONDS:
        return
    if can_mail(store, config):
        text = (f"The sensor was last heard on {report.when(live['ts'])}.\n\n{store.get('error') or ''}\n\n"
                "It keeps about 20 days of readings, so they are recovered once it can be reached.\n")
        if deliver(store, config, mail.build(config["email"], "Climate sensor not heard for 12 hours", text)):
            store.set("silenceTold", True)


def send_report(store, config, kind, start, end):
    subject, text, html, png = report.compose(store, config, kind, start, end)
    return deliver(store, config, mail.build(config["email"], subject, text, html, png))


def send_due_reports(store, config, due):
    for kind, slot in due:
        if not can_mail(store, config):
            return
        if send_report(store, config, kind, *schedule.period(kind, slot)):
            store.set("reportsSent", {**store.get("reportsSent", {}), kind: schedule.slot_key(slot)})


def tick(store):
    config = settings.load()
    age = time.time() - store.get("lastSync", 0)
    due = schedule.due(config["reports"], store.get("reportsSent", {})) if can_mail(store, config) else []
    history = age >= config["syncHours"] * 3600 - EARLY or (bool(due) and age > FRESH_SECONDS)
    read_sensor(store, history)
    publish(store)
    config = settings.load()  # the user may have changed it during a long sync
    due = [(kind, slot) for kind, slot in due if config["reports"][kind]]
    check_alerts(store, config)
    check_silence(store, config)
    send_due_reports(store, config, due)
    publish(store)  # again, for what sending changed


def settings_changed(store, before, after):
    """Turning a report on starts with its next slot; a new range starts from a clean state."""
    sent, now = dict(store.get("reportsSent", {})), datetime.now()
    for kind in schedule.KINDS:
        if after["reports"][kind] and not before["reports"][kind]:
            sent[kind] = schedule.slot_key(schedule.latest_slot(kind, after["reports"]["hour"], now))
    store.set("reportsSent", sent)
    state = store.get("alertState", {})
    store.set("alertState", {m: s for m, s in state.items() if after["alerts"][m] == before["alerts"][m]})


def publish(store):
    """Everything the panel shows, in one small file. The password is never in it."""
    config = settings.load()
    now = int(time.time())
    views = {}
    for name, (length, bucket) in VIEWS.items():
        start = (now - length) // bucket * bucket
        views[name] = {"start": start, "end": now, "bucket": bucket,
                       "rows": store.series(start, now + 60, bucket), "stats": store.summary(start, now + 60)}
    state = {
        "sensor": store.get("sensor", ""), "live": store.get("live"), "error": store.get("error"),
        "lastSync": store.get("lastSync"), "views": views, "settings": config,
        "emailReady": settings.email_ready(config), "mailError": store.get("mailError"),
        "mailSent": store.get("mailSent"), "installed": system.installed(),
    }
    settings.write_atomic(settings.state_dir() / "panel.json", json.dumps(state, separators=(",", ":")))
