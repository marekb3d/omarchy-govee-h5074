"""When a reading leaves the safe range, and when it is really back.

Pure: takes the last alert state, returns the next one and what to tell the user.
"""
REMIND_SECONDS = 24 * 3600
# A reading must come this far back inside before it counts as recovered, so
# one hovering on the limit does not send an email every few minutes.
MARGIN = {"humidity": 1.0, "temp": 0.3}


def _side(value, low, high):
    return "low" if value < low else "high" if value > high else "ok"


def evaluate(reading, rules, previous, now):
    """-> (next state, events). An event is {metric, kind, side, value, low, high, since}."""
    state, events = {}, []
    for metric, rule in rules.items():
        if not rule["on"]:
            continue
        value, low, high = reading[metric], rule["low"], rule["high"]
        before = previous.get(metric) or {"side": "ok", "since": now, "told": 0}
        side = _side(value, low, high)
        if side == "ok" and before["side"] != "ok":
            margin = min(MARGIN[metric], (high - low) / 4)
            near = value < low + margin if before["side"] == "low" else value > high - margin
            if near:
                side = before["side"]
        event = {"metric": metric, "side": side, "value": value, "low": low, "high": high}
        if side != before["side"]:
            kind = "recovered" if side == "ok" else "outside"
            since = before["since"] if side == "ok" else now
            events.append({**event, "kind": kind, "since": since})
            state[metric] = {"side": side, "since": now, "told": now}
        elif side != "ok" and now - before["told"] >= REMIND_SECONDS:
            events.append({**event, "kind": "still", "since": before["since"]})
            state[metric] = {**before, "told": now}
        else:
            state[metric] = before
    return state, events
