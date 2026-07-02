import csv
import smtplib
import os
import sys
import argparse
from pathlib import Path
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from dotenv import load_dotenv

# ─────────────────────────────────────────────
#  Load configuration from .env
# ─────────────────────────────────────────────
load_dotenv(dotenv_path=Path(__file__).parent / ".env")

SENDER_EMAIL    = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
SMTP_HOST       = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT       = int(os.getenv("SMTP_PORT", 587))
EMAIL_SUBJECT   = os.getenv("EMAIL_SUBJECT", "Hello!")
CSV_FILE        = os.getenv("CSV_FILE", "recipients.csv")
EMAIL_LIMIT     = int(os.getenv("EMAIL_LIMIT", 0))    # 0 = send to everyone
ATTACHMENT_PATH = os.getenv("ATTACHMENT_PATH", "")    # optional PDF to attach


# ─────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────

def load_recipients(csv_path: str) -> list[str]:
    """Read all email addresses from the CSV and return a list of strings."""
    if not os.path.exists(csv_path):
        print(f"[ERROR] CSV file not found: {csv_path}")
        sys.exit(1)

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = [row for row in reader if row]  # skip blank lines

    if not rows:
        print("[ERROR] CSV file is empty.")
        sys.exit(1)

    # Skip header row if it says "email"
    if rows[0][0].strip().lower() == "email":
        rows = rows[1:]

    emails = [row[0].strip() for row in rows if row[0].strip()]

    if not emails:
        print("[ERROR] No email addresses found in CSV.")
        sys.exit(1)

    return emails


def build_message(sender: str, recipient: str, subject: str, body: str) -> MIMEMultipart:
    """Compose a MIME email message with optional PDF attachment."""
    msg = MIMEMultipart("mixed")
    msg["From"]    = sender
    msg["To"]      = recipient
    msg["Subject"] = subject

    # Email body (plain text + HTML if applicable)
    body_part = MIMEMultipart("alternative")
    body_part.attach(MIMEText(body, "plain"))
    if "<" in body and ">" in body:
        body_part.attach(MIMEText(body, "html"))
    msg.attach(body_part)

    # Attach PDF if configured and file exists
    if ATTACHMENT_PATH and os.path.exists(ATTACHMENT_PATH):
        with open(ATTACHMENT_PATH, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        filename = os.path.basename(ATTACHMENT_PATH)
        part.add_header("Content-Disposition", f'attachment; filename="{filename}"')
        msg.attach(part)

    return msg


def send_emails(recipients: list[str], body: str, limit: int) -> None:
    """Connect to SMTP and send emails, respecting the limit."""
    if limit > 0:
        recipients = recipients[:limit]

    total = len(recipients)
    print(f"\n── Cold Email Sender ──────────────────────────")
    print(f"  Sender     : {SENDER_EMAIL}")
    print(f"  SMTP       : {SMTP_HOST}:{SMTP_PORT}")
    print(f"  Subject    : {EMAIL_SUBJECT}")
    print(f"  Attachment : {os.path.basename(ATTACHMENT_PATH) if ATTACHMENT_PATH and os.path.exists(ATTACHMENT_PATH) else 'None'}")
    print(f"  Sending    : {total} email(s)")
    print(f"───────────────────────────────────────────────\n")

    sent    = 0
    failed  = 0
    skipped = 0

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.ehlo()
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)

            for i, email_address in enumerate(recipients, start=1):
                if not email_address:
                    print(f"  [{i}/{total}] SKIP   — empty email address")
                    skipped += 1
                    continue

                try:
                    msg = build_message(SENDER_EMAIL, email_address, EMAIL_SUBJECT, body)
                    server.sendmail(SENDER_EMAIL, email_address, msg.as_string())
                    print(f"  [{i}/{total}] SENT   → {email_address}")
                    sent += 1
                except smtplib.SMTPException as e:
                    print(f"  [{i}/{total}] FAILED → {email_address}  ({e})")
                    failed += 1

    except smtplib.SMTPAuthenticationError:
        print("\n[ERROR] Authentication failed. Check SENDER_EMAIL and SENDER_PASSWORD in .env")
        print("        For Gmail, make sure you're using an App Password.")
        sys.exit(1)
    except (smtplib.SMTPConnectError, OSError) as e:
        print(f"\n[ERROR] Could not connect to {SMTP_HOST}:{SMTP_PORT} — {e}")
        sys.exit(1)

    print(f"\n── Summary ────────────────────────────────────")
    print(f"  Sent    : {sent}")
    print(f"  Failed  : {failed}")
    print(f"  Skipped : {skipped}")
    print(f"───────────────────────────────────────────────\n")


# ─────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────

def main():
    global EMAIL_SUBJECT
    parser = argparse.ArgumentParser(
        description="Cold email sender — reads recipients from a CSV and sends bulk emails."
    )
    parser.add_argument(
        "--csv",
        default=CSV_FILE,
        help=f"Path to the CSV file (default: {CSV_FILE})"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=EMAIL_LIMIT,
        help="Max number of emails to send. 0 = send to everyone. (default from .env)"
    )
    parser.add_argument(
        "--subject",
        default=EMAIL_SUBJECT,
        help="Email subject line (overrides .env value)"
    )
    args = parser.parse_args()

    # Validate credentials
    if not SENDER_EMAIL or SENDER_EMAIL == "you@example.com":
        print("[ERROR] Set SENDER_EMAIL in your .env file before running.")
        sys.exit(1)
    if not SENDER_PASSWORD or SENDER_PASSWORD == "your_app_password_here":
        print("[ERROR] Set SENDER_PASSWORD in your .env file before running.")
        sys.exit(1)

    # Load recipients
    recipients = load_recipients(args.csv)

    # Prompt for email body
    print("─────────────────────────────────────────────────────")
    print("  Enter your email body below.")
    print("  When done, type  END  on a new line and press Enter.")
    print("─────────────────────────────────────────────────────")
    lines = []
    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        lines.append(line)
    body = "\n".join(lines)

    if not body.strip():
        print("[ERROR] Email body cannot be empty.")
        sys.exit(1)

    EMAIL_SUBJECT = args.subject

    send_emails(recipients, body, limit=args.limit)


if __name__ == "__main__":
    main()
