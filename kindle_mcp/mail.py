import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

from .device import APP_DIR

# What Send to Kindle accepts by email
ACCEPTED = {".epub", ".pdf", ".docx", ".doc", ".txt", ".rtf", ".htm", ".html", ".png", ".jpg", ".jpeg", ".gif", ".bmp"}
LIMIT = 50 * 1024 * 1024


def read_env():
    # looks for .env in the app folder (~/.kindle-mcp) and in the project folder
    for p in (APP_DIR / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if p.is_file():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = (x.strip() for x in line.split("=", 1))
                if not os.environ.get(key) or os.environ[key].startswith("${"):
                    os.environ[key] = value.strip('"').strip("'")
            return p
    return None


def setting(name, default=""):
    v = os.environ.get(name, default)
    # as a desktop extension, an empty field can arrive as the literal text "${user_config...}"
    return "" if v.startswith("${") else v


def config():
    read_env()
    c = {
        "user": setting("GMAIL_USER"),
        "password": setting("GMAIL_APP_PASSWORD").replace(" ", ""),
        "kindle": setting("KINDLE_EMAIL"),
        "host": setting("SMTP_HOST") or "smtp.gmail.com",
        "port": int(setting("SMTP_PORT") or "465"),
    }
    missing = [n for n, k in (("GMAIL_USER", "user"), ("GMAIL_APP_PASSWORD", "password"), ("KINDLE_EMAIL", "kindle")) if not c[k]]
    return c, missing


def send(file, subject):
    file = Path(file)
    if file.suffix.lower() not in ACCEPTED:
        raise ValueError(f"Send to Kindle doesn't accept {file.suffix or 'files without an extension'}. Accepted: {', '.join(sorted(ACCEPTED))}")
    if file.stat().st_size > LIMIT:
        raise ValueError("The file is over 50 MB, the Send to Kindle email limit.")
    c, missing = config()
    if missing:
        raise ValueError(f"Not configured yet: {', '.join(missing)}")
    if not c["kindle"].lower().endswith("@kindle.com"):
        raise ValueError("KINDLE_EMAIL must be your @kindle.com address (Amazon > Content & Devices > Preferences).")

    msg = EmailMessage()
    msg["From"] = c["user"]
    msg["To"] = c["kindle"]
    msg["Subject"] = subject
    msg.set_content("Sent by kindle-mcp.")
    mime = {".epub": ("application", "epub+zip"), ".pdf": ("application", "pdf"), ".txt": ("text", "plain")}.get(file.suffix.lower(), ("application", "octet-stream"))
    msg.add_attachment(file.read_bytes(), maintype=mime[0], subtype=mime[1], filename=file.name)

    context = ssl.create_default_context()
    if c["port"] == 465:
        with smtplib.SMTP_SSL(c["host"], c["port"], context=context, timeout=60) as s:
            s.login(c["user"], c["password"])
            s.send_message(msg)
    else:
        with smtplib.SMTP(c["host"], c["port"], timeout=60) as s:
            s.starttls(context=context)
            s.login(c["user"], c["password"])
            s.send_message(msg)
    return c["kindle"]
