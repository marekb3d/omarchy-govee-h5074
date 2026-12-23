"""Settings, their validation, and where files live."""
import copy
import json
import os
import re
import tempfile
from pathlib import Path

APP = "govee-climate"
DEFAULTS = {
    "unit": "C",
    "syncHours": 3,
    "reports": {"daily": False, "weekly": False, "monthly": False, "hour": 8},
    "alerts": {
        "humidity": {"on": False, "low": 50, "high": 80},
        "temp": {"on": False, "low": 15, "high": 28},  # always °C here
    },
    "email": {"host": "", "port": 465, "user": "", "to": ""},
}
LIMITS = {"humidity": (0, 100), "temp": (-20, 60)}
EMAIL = re.compile(r"[^\s@<>,;:\"]+@[^\s@<>,;:\"]+\.[^\s@<>,;:\"]+")
HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")


class ConfigError(Exception):
    """Invalid input, worded for the user."""


def _xdg(variable, fallback):
    value = os.environ.get(variable, "")
    return Path(value if value.startswith("/") else Path.home() / fallback)


def config_dir():
    return _xdg("XDG_CONFIG_HOME", ".config") / APP


def state_dir():
    return _xdg("XDG_STATE_HOME", ".local/state") / APP


def ensure_dirs():
    for path in (config_dir(), state_dir()):
        path.mkdir(parents=True, exist_ok=True, mode=0o700)


def write_atomic(path, text):
    """Replace `path` in one step, readable by this user only."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")  # 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def _merge(base, changes):
    merged = copy.deepcopy(base)
    for key, value in changes.items():
        if key not in merged:
            raise ConfigError(f"Unknown setting: {key}")
        if isinstance(merged[key], dict):
            if not isinstance(value, dict):
                raise ConfigError(f"Invalid value for {key}")
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _whole(value, low, high):
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def validate(config):
    if config["unit"] not in ("C", "F"):
        raise ConfigError("Unit must be C or F")
    if not _whole(config["syncHours"], 1, 24):
        raise ConfigError("Sync interval must be 1 to 24 hours")
    reports = config["reports"]
    if not _whole(reports["hour"], 0, 23):
        raise ConfigError("Report hour must be 0 to 23")
    if any(not isinstance(reports[kind], bool) for kind in ("daily", "weekly", "monthly")):
        raise ConfigError("Reports are either on or off")
    for metric, (floor, ceiling) in LIMITS.items():
        alert = config["alerts"][metric]
        if not isinstance(alert["on"], bool) or not _is_number(alert["low"]) or not _is_number(alert["high"]):
            raise ConfigError(f"Invalid {metric} alert")
        if not floor <= alert["low"] < alert["high"] <= ceiling:
            raise ConfigError(f"The safe {metric} range must lie between {floor} and {ceiling}")
    email = config["email"]
    if any(not isinstance(email[key], str) for key in ("host", "user", "to")):
        raise ConfigError("Invalid email settings")
    if email["host"] and not HOST.fullmatch(email["host"]):
        raise ConfigError("That mail server name is not valid")
    if not _whole(email["port"], 1, 65535):
        raise ConfigError("Mail port must be 1 to 65535")
    for key, label in (("user", "sender"), ("to", "recipient")):
        if email[key] and not EMAIL.fullmatch(email[key]):
            raise ConfigError(f"The {label} address is not valid")
    return config


def load():
    path = config_dir() / "config.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS)
    except ValueError as error:
        raise ConfigError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(saved, dict):
        raise ConfigError(f"{path} is not a settings file")
    return validate(_merge(DEFAULTS, saved))


def update(changes):
    if not isinstance(changes, dict):
        raise ConfigError("Settings must be an object")
    config = validate(_merge(load(), changes))
    write_atomic(config_dir() / "config.json", json.dumps(config, indent=2) + "\n")
    return config


def _password_path():
    return config_dir() / "smtp-password"


def password():
    try:
        return _password_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def save_email(form):
    """Save the email form. A blank password keeps the saved one for the same account."""
    if not isinstance(form, dict):
        raise ConfigError("Invalid email form")
    fields = {key: form.get(key) for key in ("host", "port", "user", "to")}
    if not all(fields.values()):
        raise ConfigError("Fill in the sender, the recipient and the mail server")
    secret = form.get("password") or ""
    if not isinstance(secret, str) or len(secret) > 512 or "\n" in secret:
        raise ConfigError("That password is not valid")
    # Google shows app passwords in groups of four; the spaces are not part of it.
    if fields["host"] == "smtp.gmail.com":
        secret = secret.replace(" ", "")
    old = load()["email"]
    if not secret and (not password() or (old["host"], old["user"]) != (fields["host"], fields["user"])):
        raise ConfigError("Enter the app password for this account")
    config = update({"email": fields})
    if secret:
        write_atomic(_password_path(), secret)
    return config


def email_ready(config):
    return all(config["email"][key] for key in ("host", "user", "to")) and bool(password())
