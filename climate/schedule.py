"""Which report is due. Local time throughout, so reports follow the clock on the wall."""
from datetime import datetime, timedelta

KINDS = ("daily", "weekly", "monthly")


def latest_slot(kind, hour, now):
    """The most recent moment this report should have gone out, at or before `now`."""
    slot = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if kind == "weekly":
        slot -= timedelta(days=slot.weekday())  # Monday
    elif kind == "monthly":
        slot = slot.replace(day=1)
    if slot > now:
        slot = _before(kind, slot)
    return slot


def _before(kind, slot):
    if kind == "daily":
        return slot - timedelta(days=1)
    if kind == "weekly":
        return slot - timedelta(days=7)
    return (slot - timedelta(days=1)).replace(day=1)


def period(kind, slot):
    """(start, end) of what a report sent for `slot` covers, as unix times."""
    return int(_before(kind, slot).timestamp()), int(slot.timestamp())


def slot_key(slot):
    return slot.strftime("%Y-%m-%d")


def due(reports, sent, now=None):
    """[(kind, slot)] still to send. A slot missed while the computer was off is sent late."""
    now = now or datetime.now()
    result = []
    for kind in KINDS:
        if reports[kind]:
            slot = latest_slot(kind, reports["hour"], now)
            if sent.get(kind, "") < slot_key(slot):
                result.append((kind, slot))
    return result
