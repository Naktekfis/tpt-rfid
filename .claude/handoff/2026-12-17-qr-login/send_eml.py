"""One-off: send a prebuilt .eml with the app's SMTP settings (.env). usage: send_eml.py <app_dir> <file.eml>"""
import smtplib, sys
from email import policy
from email.parser import BytesParser
from dotenv import dotenv_values
env = {k: v for k, v in dotenv_values(sys.argv[1] + "/.env").items() if v is not None}
msg = BytesParser(policy=policy.default).parse(open(sys.argv[2], "rb"))
msg["From"] = "Lab Fabrikasi Teknik Fisika ITB <%s>" % env["MAIL_USERNAME"]
with smtplib.SMTP(env.get("MAIL_SERVER", "smtp.gmail.com"), int(env.get("MAIL_PORT", 587)), timeout=30) as s:
    s.starttls()
    s.login(env["MAIL_USERNAME"], env["MAIL_PASSWORD"])
    s.send_message(msg)
print("sent to", msg["To"])
