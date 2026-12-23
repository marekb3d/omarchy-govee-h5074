# Govee Climate for Omarchy

Temperature and humidity from a Govee H5074 in the Omarchy bar. It reads the
sensor over Bluetooth in the background, keeps the history, emails reports with
charts, and alerts you when a reading leaves your safe range.

![The panel](preview.png)

Unofficial: not made or endorsed by Govee or the Omarchy project.

## Install

Run these in a terminal on the Omarchy computer.

1. Install the packages it uses:

   ```bash
   omarchy pkg add github-cli python-bleak python-cryptography python-pillow
   ```

2. This repository is private, so sign in to GitHub once:

   ```bash
   gh auth login --git-protocol https --web
   gh auth setup-git
   ```

3. Add the plugin to the bar:

   ```bash
   omarchy plugin add https://github.com/marekb3d/omarchy-govee-h5074.git --section right
   ```

4. Start the background service and check it:

   ```bash
   cd ~/.config/omarchy/plugins/marekb3d.govee-climate
   ./bin/govee-climate setup
   ./bin/govee-climate doctor
   ```

   Every line of `doctor` should say `ok`. If one says `FIX`, it prints what to do.

The first sync starts right away and takes about two minutes, because it
fetches everything the sensor remembers (about 20 days). There is no pairing.
Close the Govee app on your phone during this: the sensor accepts one
connection at a time.

## Use

Click the thermometer in the bar. Middle-click syncs now.

- **Stats**: day, week and month charts. Hover for exact values.
- **Reports**: switch daily, weekly and monthly emails on or off, and pick the
  hour. **Send now** sends one straight away.
- **Alerts**: drag the two handles to set the safe range for humidity and
  temperature, and switch each on or off. Choose °C or °F here too.
- **Email**: fill in the account that sends and the address that receives, then
  **Save and send test**.

### Email account

Use an **app password**, not your normal password.

- Gmail: turn on 2-Step Verification, then create one at
  <https://myaccount.google.com/apppasswords>.
- iCloud and Fastmail: create one in the account's security settings.
- Other: enter the mail server and port (465, or 587 with STARTTLS).
  Outlook.com accounts do not accept app passwords for this.

The password is kept in `~/.config/govee-climate/smtp-password`, readable only
by your user. It is not encrypted, because the service must be able to send
while nobody is signed in.

## How it runs

A systemd user timer, not the bar, does the work every 15 minutes:

- It listens for the current reading and checks your alerts.
- Every 3 hours it downloads the minute-by-minute history.
- It sends any report that is due. One missed while the computer was off is
  sent when it is back on.

It keeps running **while the screen is locked**, and after a reboot before
anyone signs in. It cannot run while the computer is **suspended**; anything
missed is recovered from the sensor afterwards.

If the sensor is not heard for 12 hours, you get an email about that too.

## Commands

From the plugin folder, `./bin/govee-climate` followed by:

| Command | Does |
|---|---|
| `status` | Shows the latest reading and any problem |
| `sync` | Reads the sensor now |
| `doctor` | Checks everything unattended running needs |
| `report daily` | Emails a report now (also `weekly`, `monthly`) |
| `use Govee_H5074_1A2B` | Picks a sensor when several are in range (`use auto` to undo) |

Logs: `journalctl --user -u govee-climate`

## Update and remove

```bash
omarchy plugin update marekb3d.govee-climate
```

To remove it, stop the service first:

```bash
~/.config/omarchy/plugins/marekb3d.govee-climate/bin/govee-climate remove
omarchy plugin remove marekb3d.govee-climate
rm -r ~/.config/govee-climate ~/.local/state/govee-climate   # settings and history
```

## Development

```bash
python -m unittest discover -s tests -t .
omarchy plugin validate .
```

`climate/protocol.py` has the wire format, `climate/ble.py` the Bluetooth, and
`climate/service.py` the background pass. The panel only reads
`~/.local/state/govee-climate/panel.json` and runs `bin/govee-climate`.

## Credits

The sensor's protocol, including its encrypted history download, was worked out
and documented by
[GoveeBTTempLogger](https://github.com/wcbonner/GoveeBTTempLogger) (MIT).

MIT licensed; see [LICENSE](LICENSE).
