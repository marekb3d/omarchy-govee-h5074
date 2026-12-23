import json
import os
import smtplib
import stat
import tempfile
import time
import unittest
from unittest import mock

from climate import ble, chart, config, mail, report, service

FORM = {"host": "smtp.gmail.com", "port": 465, "user": "me@example.com", "to": "you@example.com",
        "password": "abcd efgh ijkl mnop"}


class Case(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = {"XDG_CONFIG_HOME": f"{home.name}/config", "XDG_STATE_HOME": f"{home.name}/state"}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(mail, "send"),
                      mock.patch.object(ble, "scan", self.scan), mock.patch.object(ble, "download", self.download)):
            started = patch.start()
            self.addCleanup(patch.stop)
            if isinstance(started, mock.Mock):
                self.send = started
        self.reading, self.requests, self.broken = (22.0, 60.0, 90), [], None
        context = service.radio_session()
        self.store = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    async def scan(self, name="", seconds=0):
        if self.broken:
            raise ble.SensorError(self.broken)
        return ble.Broadcast("Govee_H5074_461D", "AA", -50, *self.reading)

    async def download(self, heard, minutes, on_batch):
        self.requests.append(minutes)
        now = int(time.time()) // 60 * 60
        on_batch([(now - 60 * i, 20 + i % 5, 60.0) for i in range(1, min(minutes, 3000))])
        return minutes

    def subjects(self):
        return [call.args[2]["Subject"] for call in self.send.call_args_list]


class Settings(Case):
    def test_password_is_private_and_never_published(self):
        config.save_email(FORM)
        path = config.config_dir() / "smtp-password"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(config.password(), "abcdefghijklmnop")
        service.publish(self.store)
        for file in (service.settings.state_dir() / "panel.json", config.config_dir() / "config.json"):
            self.assertNotIn("abcd", file.read_text())

    def test_saved_password_is_not_reused_for_another_server(self):
        config.save_email(FORM)
        config.save_email({**FORM, "password": "", "to": "other@example.com"})
        with self.assertRaises(config.ConfigError):
            config.save_email({**FORM, "password": "", "host": "smtp.evil.example"})

    def test_rejects_bad_values(self):
        for bad in ({"unit": "K"}, {"nope": 1}, {"reports": {"hour": 24}}, {"reports": True},
                    {"alerts": {"humidity": {"low": 90}}}, {"alerts": {"humidity": {"high": 101}}},
                    {"email": {"to": "a@b.c\nBcc: x@y.z"}}, {"syncHours": True}):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.update(bad)
        self.assertEqual(config.load(), config.DEFAULTS)


class Tick(Case):
    def test_syncs_every_three_hours_and_resumes(self):
        service.tick(self.store)
        service.tick(self.store)
        self.assertEqual(self.requests, [28800])
        self.store.set("lastSync", time.time() - 3 * 3600)
        service.tick(self.store)
        self.assertEqual(len(self.requests), 2)
        self.assertLess(self.requests[1], 10)
        state = json.loads((service.settings.state_dir() / "panel.json").read_text())
        self.assertEqual(state["live"]["humidity"], 60.0)
        self.assertGreater(len(state["views"]["day"]["rows"]), 100)

    def test_only_one_process_uses_the_radio(self):
        with self.assertRaises(service.Busy), service.radio_session():
            pass
        with service.session() as other:  # settings stay available
            self.assertIsNone(other.last_ts())

    def test_alert_is_kept_until_it_can_be_sent(self):
        config.save_email(FORM)
        config.update({"alerts": {"humidity": {"on": True}}})
        self.reading = (22.0, 91.0, 90)
        self.send.side_effect = mail.MailError("offline")
        service.tick(self.store)
        self.assertEqual(self.store.get("mailError"), "offline")
        service.tick(self.store)  # holding off
        self.assertEqual(self.send.call_count, 1)
        self.send.side_effect = None
        self.store.set("mailRetryAt", 0)
        service.tick(self.store)
        service.tick(self.store)
        self.assertEqual(self.subjects()[1:], ["Humidity too high: 91.0 %"])

    def test_daily_report_goes_out_once_with_a_chart(self):
        config.save_email(FORM)
        before = config.load()
        after = config.update({"reports": {"daily": True}})
        service.settings_changed(self.store, before, after)
        service.tick(self.store)
        self.assertEqual(self.subjects(), [])  # switched on: starts with the next slot
        self.store.set("reportsSent", {"daily": "2020-01-01"})
        service.tick(self.store)
        service.tick(self.store)
        self.assertEqual(len(self.subjects()), 1)
        message = self.send.call_args.args[2]
        types = [part.get_content_type() for part in message.walk()]
        self.assertIn("image/png", types)
        cid = next(p["Content-ID"] for p in message.walk() if p.get_content_type() == "image/png")
        html = next(p for p in message.walk() if p.get_content_type() == "text/html").get_content()
        self.assertIn(f"cid:{cid[1:-1]}", html)

    def test_silence_is_reported_once(self):
        config.save_email(FORM)
        config.update({"alerts": {"humidity": {"on": True}}})
        service.tick(self.store)
        self.broken = "not heard"
        self.store.set("live", {**self.store.get("live"), "ts": time.time() - 13 * 3600})
        service.tick(self.store)
        service.tick(self.store)
        self.assertEqual(self.subjects(), ["Climate sensor not heard for 12 hours"])


class Reports(Case):
    def test_no_data_still_reports(self):
        self.store.set("error", "Bluetooth is not available")
        subject, text, html, png = report.compose(self.store, config.load(), "daily", 0, 86400)
        self.assertIn("no data", subject)
        self.assertIn("Bluetooth is not available", text)
        self.assertIsNone(png)

    def test_fahrenheit_and_time_outside(self):
        self.store.add([(60 * i, 20.0, 90.0 if i < 90 else 60.0) for i in range(1440)])
        settings = config.update({"unit": "F", "alerts": {"humidity": {"on": True}}})
        subject, text, _, png = report.compose(self.store, settings, "daily", 0, 86400)
        self.assertIn("68.0 °F", subject)
        self.assertIn("outside 50.0 % to 80.0 % for 1 h 30 min", text)
        self.assertTrue(png.startswith(b"\x89PNG"))

    def test_gaps_split_the_line(self):
        self.assertEqual([len(s) for s in chart.segments([[0], [600], [6000], [6600]], 600)], [2, 2])


class Mail(unittest.TestCase):
    SETTINGS = {"host": "mail.example.com", "port": 587, "user": "me@example.com", "to": "you@example.com"}

    def test_never_logs_in_without_tls(self):
        with mock.patch.object(smtplib, "SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value = smtp.return_value
            server.starttls.side_effect = smtplib.SMTPNotSupportedError("no STARTTLS")
            with self.assertRaises(mail.MailError):
                mail.send(self.SETTINGS, "secret", mail.build(self.SETTINGS, "s", "t"))
            server.login.assert_not_called()

    def test_wrong_password_is_explained(self):
        with mock.patch.object(smtplib, "SMTP_SSL") as smtp:
            server = smtp.return_value
            server.__enter__.return_value = server
            server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"no")
            with self.assertRaisesRegex(mail.MailError, "app password"):
                mail.send({**self.SETTINGS, "port": 465}, "x", mail.build(self.SETTINGS, "s", "t"))


if __name__ == "__main__":
    unittest.main()
