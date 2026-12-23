"""Sending email over an encrypted connection."""
import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

TIMEOUT = 30


class MailError(Exception):
    """Worded for the user."""


def build(settings, subject, text, html=None, chart=None):
    """`html` refers to the chart as {chart}."""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"Govee Climate <{settings['user']}>"
    message["To"] = settings["to"]
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=settings["user"].split("@")[1])
    message.set_content(text)
    if html:
        cid = make_msgid(domain="govee-climate.local")
        message.add_alternative(html.replace("{chart}", f"cid:{cid[1:-1]}"), subtype="html")
        if chart:
            message.get_payload()[1].add_related(chart, "image", "png", cid=cid, filename="chart.png")
    return message


def send(settings, password, message):
    host, port = settings["host"], settings["port"]
    context = ssl.create_default_context()
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT, context=context)
        else:
            server = smtplib.SMTP(host, port, timeout=TIMEOUT)
        with server:
            if port != 465:
                server.starttls(context=context)  # raises rather than sending in the clear
            server.login(settings["user"], password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as error:
        raise MailError("The mail server refused the password. Most providers need an app password here.") from error
    except smtplib.SMTPRecipientsRefused as error:
        raise MailError("The mail server refused the recipient address.") from error
    except (socket.gaierror, socket.timeout, ConnectionError) as error:
        raise MailError(f"Could not reach {host}: {error}") from error
    except (smtplib.SMTPException, OSError) as error:
        raise MailError(f"Sending failed: {error}") from error
