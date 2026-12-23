"""Command line. The panel uses the same commands and passes data on stdin."""
import argparse
import json
import sys
import time

from . import config as settings, mail, report, service, system
from .protocol import NAME

MAX_INPUT = 65536


def _stdin_json():
    try:
        # One line, not until end of file: the panel keeps the pipe open.
        return json.loads(sys.stdin.readline(MAX_INPUT))
    except ValueError as error:
        raise settings.ConfigError("Expected one line of JSON on stdin") from error


def cmd_tick(_):
    try:
        with service.radio_session() as store:
            service.tick(store)
    except service.Busy as busy:
        service.log(busy)


def cmd_sync(_):
    with service.radio_session() as store:
        config = settings.load()
        done = service.read_sensor(store, history=True)
        service.publish(store)
        if not done:
            raise settings.ConfigError(store.get("error"))
        service.check_alerts(store, config)
        service.publish(store)


def cmd_set(_):
    changes = _stdin_json()
    if isinstance(changes, dict) and "email" in changes:
        raise settings.ConfigError("Use save-email for the email account")
    with service.session() as store:
        before = settings.load()
        after = settings.update(changes)
        service.settings_changed(store, before, after)
        service.publish(store)


def cmd_save_email(_):
    form = _stdin_json()
    with service.session() as store:
        config = settings.save_email(form)
        service.clear_mail_error(store)
        text = "Email from your Govee climate monitor works. Reports and alerts will come to this address.\n"
        sent = service.deliver(store, config, mail.build(config["email"], "Climate monitor: test email", text))
        service.publish(store)
        if not sent:
            raise settings.ConfigError(store.get("mailError"))


def cmd_report(args):
    with service.session() as store:
        config = settings.load()
        if not settings.email_ready(config):
            raise settings.ConfigError("Set up email first")
        length = {"daily": 86400, "weekly": 7 * 86400, "monthly": 30 * 86400}[args.kind]
        end = int(time.time())
        sent = service.send_report(store, config, args.kind, end - length, end)
        service.publish(store)
        if not sent:
            raise settings.ConfigError(store.get("mailError"))


def cmd_status(_):
    with service.session() as store:
        config, live = settings.load(), store.get("live")
        print(f"Sensor:    {store.get('sensor') or 'not found yet'}")
        if live:
            print(f"Now:       {report.temp_text(live['temp'], config['unit'])}, "
                  f"{report.humidity_text(live['humidity'])}, battery {live['battery']} % ({report.when(live['ts'])})")
        last = store.get("lastSync")
        print(f"Last sync: {report.when(last) if last else 'never'}, {store.count()} minutes stored")
        for label, key in (("Problem", "error"), ("Email", "mailError")):
            if store.get(key):
                print(f"{label}: {store.get(key)}")


def cmd_use(args):
    if args.name != "auto" and not NAME.fullmatch(args.name):
        raise settings.ConfigError("Sensor names look like Govee_H5074_1A2B")
    with service.session() as store:
        store.set("sensor", "" if args.name == "auto" else args.name)


def cmd_publish(_):
    with service.session() as store:
        service.publish(store)


def cmd_setup(_):
    missing = system.missing_packages()
    if missing:
        raise settings.ConfigError(f"First run: omarchy pkg add {' '.join(missing)}")
    problems = system.setup()
    cmd_publish(None)
    if problems:
        raise settings.ConfigError("; ".join(problems))
    print("The background timer is on. It reads the sensor every 15 minutes, even while the screen is locked.")


def cmd_remove(_):
    system.remove()
    cmd_publish(None)
    print(f"Timer removed. Your data is still in {settings.state_dir()} and {settings.config_dir()}")


def cmd_doctor(_):
    checks = system.doctor()
    for ok, what, advice in checks:
        print(f"{'ok  ' if ok else 'FIX '} {what}" + ("" if ok else f"\n       -> {advice}"))
    return 0 if all(ok for ok, _, _ in checks) else 1


def build_parser():
    parser = argparse.ArgumentParser(prog="govee-climate", description="Govee H5074 monitor for Omarchy")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler, text in (
        ("setup", cmd_setup, "install and start the background timer"),
        ("doctor", cmd_doctor, "check everything unattended running needs"),
        ("status", cmd_status, "show the latest reading and any problem"),
        ("sync", cmd_sync, "read the sensor and its history now"),
        ("tick", cmd_tick, "one background pass; the timer runs this"),
        ("publish", cmd_publish, "rewrite the panel's data file"),
        ("set", cmd_set, "change settings; JSON on stdin"),
        ("save-email", cmd_save_email, "save the email account and send a test; JSON on stdin"),
        ("remove", cmd_remove, "stop and remove the background timer"),
    ):
        commands.add_parser(name, help=text).set_defaults(handler=handler)
    send = commands.add_parser("report", help="email a report now")
    send.add_argument("kind", choices=("daily", "weekly", "monthly"))
    send.set_defaults(handler=cmd_report)
    use = commands.add_parser("use", help="choose a sensor by name, or auto")
    use.add_argument("name")
    use.set_defaults(handler=cmd_use)
    return parser


def main():
    args = build_parser().parse_args()
    try:
        return args.handler(args) or 0
    except (settings.ConfigError, service.Busy) as error:
        print(f"govee-climate: {error}", file=sys.stderr)
        return 1
