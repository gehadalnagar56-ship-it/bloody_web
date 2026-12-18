"""Password reset email delivery. Owner: the login part.

Tests patch ``login.mail.is_configured`` and ``login.mail.send_reset_code``,
so routes call these functions through the module (``mail.send_reset_code``)
rather than importing them by name.
"""
import smtplib
import ssl
from email.message import EmailMessage

import config


def is_configured():
    return all(
        (config.SMTP_HOST, config.SMTP_USERNAME, config.SMTP_PASSWORD, config.SMTP_FROM)
    )


def send_reset_code(recipient, code):
    if not is_configured():
        raise RuntimeError("Password reset email delivery is not configured.")

    message = EmailMessage()
    message["Subject"] = "Your Bloody Web password reset code"
    message["From"] = config.SMTP_FROM
    message["To"] = recipient
    message.set_content(
        "Your Bloody Web password reset code is {}.\n"
        "It expires in 10 minutes. If you did not request this, ignore this email."
        .format(code)
    )

    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(
            config.SMTP_HOST,
            config.SMTP_PORT,
            timeout=10,
            context=ssl.create_default_context(),
        ) as server:
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.send_message(message)
    else:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.send_message(message)
