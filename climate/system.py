"""systemd units and the health check."""
import getpass
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

from . import config as settings

UNIT = "govee-climate"
PACKAGES = {"bleak": "python-bleak", "cryptography": "python-cryptography", "PIL": "python-pillow"}
EXECUTABLE = Path(__file__).resolve().parent.parent / "bin" / "govee-climate"

SERVICE = """[Unit]
Description=Govee climate: read the sensor, send alerts and reports
ConditionPathExists={path}

[Service]
Type=oneshot
ExecStart="{path}" tick
TimeoutStartSec=10min
Nice=10
"""

TIMER = """[Unit]
Description=Govee climate every 15 minutes

[Timer]
OnCalendar=*:0/15
Persistent=true

[Install]
WantedBy=timers.target
"""


def _run(*command):
    if not shutil.which(command[0]):
        return 127, f"{command[0]} not found"
    done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    return done.returncode, (done.stdout + done.stderr).strip()


def _unit_dir():
    return settings.config_dir().parent / "systemd" / "user"


def missing_packages():
    return [package for module, package in PACKAGES.items() if importlib.util.find_spec(module) is None]


def setup():
    """Install and start the timer. Returns problems left for the user."""
    path = str(EXECUTABLE)
    if any(c in path for c in '"\\%\n'):
        return [f"The plugin path has characters systemd cannot take: {path}"]
    folder = _unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{UNIT}.service").write_text(SERVICE.format(path=path), encoding="utf-8")
    (folder / f"{UNIT}.timer").write_text(TIMER, encoding="utf-8")
    problems = []
    for command in (("systemctl", "--user", "daemon-reload"),
                    ("systemctl", "--user", "enable", "--now", f"{UNIT}.timer"),
                    ("systemctl", "--user", "start", "--no-block", f"{UNIT}.service"),
                    # Lets the timer run after a reboot before anyone signs in.
                    ("loginctl", "enable-linger")):
        code, output = _run(*command)
        if code:
            problems.append(f"{' '.join(command)}: {output}")
    return problems


def installed():
    return (_unit_dir() / f"{UNIT}.timer").exists()


def remove():
    _run("systemctl", "--user", "disable", "--now", f"{UNIT}.timer")
    for suffix in ("service", "timer"):
        (_unit_dir() / f"{UNIT}.{suffix}").unlink(missing_ok=True)
    _run("systemctl", "--user", "daemon-reload")


def doctor():
    """[(ok, what, advice)]"""
    missing = missing_packages()
    checks = [(not missing, "Python packages", f"omarchy pkg add {' '.join(missing)}")]
    _, output = _run("bluetoothctl", "show")
    checks.append(("Powered: yes" in output, "Bluetooth is on", "Turn Bluetooth on in the Omarchy bar"))
    code, _ = _run("systemctl", "--user", "is-active", f"{UNIT}.timer")
    checks.append((code == 0, "Background timer is running", "govee-climate setup"))
    linger = os.path.exists(f"/var/lib/systemd/linger/{getpass.getuser()}")
    checks.append((linger, "Runs without anyone signed in", "loginctl enable-linger"))
    _, output = _run("busctl", "get-property", "org.freedesktop.login1", "/org/freedesktop/login1",
                     "org.freedesktop.login1.Manager", "IdleAction")
    awake = '"ignore"' in output or '"lock"' in output
    checks.append((awake, "The computer does not suspend by itself when idle",
                   "Set IdleAction=ignore in /etc/systemd/logind.conf"))
    return checks
