"""
Automated Email Sender for the Dynamic B2B Opportunity Engine.
Supports Gmail SMTP (App Password) or any standard SMTP server.
Always deduplicates against SQLite (data/pipeline.db) so no prospect is ever emailed twice.

Usage:
    # Preview what will be sent (dry run - safe default):
    python standalone/send_outreach.py --run-id idea01-2026-12-08

    # Actually send emails:
    python standalone/send_outreach.py --run-id idea01-2026-12-08 --send
"""

import argparse
import json
import os
import smtplib
import sqlite3
import time
from email.message import EmailMessage
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = ROOT / "outputs"
DB_PATH = ROOT / "data" / "pipeline.db"


def init_sent_log(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sent_emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            slug TEXT NOT NULL,
            recipient_email TEXT NOT NULL,
            touch TEXT NOT NULL,
            subject TEXT NOT NULL,
            sent_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(slug, touch)
        )
        """
    )
    conn.commit()


def already_sent(conn: sqlite3.Connection, slug: str, touch: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sent_emails WHERE slug = ? AND touch = ?", (slug, touch)
    ).fetchone()
    return row is not None


def record_sent(
    conn: sqlite3.Connection, run_id: str, slug: str, recipient: str, touch: str, subject: str
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO sent_emails (run_id, slug, recipient_email, touch, subject) VALUES (?, ?, ?, ?, ?)",
        (run_id, slug, recipient, touch, subject),
    )
    conn.commit()


def send_smtp_email(
    host: str,
    port: int,
    username: str,
    password: str,
    sender_name: str,
    sender_email: str,
    to_email: str,
    subject: str,
    body: str,
) -> None:
    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{sender_email}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP_SSL(host, port, timeout=20) as server:
        server.login(username, password)
        server.send_message(msg)


def main() -> None:
    load_dotenv(ROOT / "standalone" / ".env")

    parser = argparse.ArgumentParser(description="Send outreach emails via SMTP with dedup guard")
    parser.add_argument("--run-id", required=True, help="Run ID under outputs/ (e.g. idea01-2026-12-08)")
    parser.add_argument("--touch", default="email_1", choices=["email_1", "followup_1", "followup_2"])
    parser.add_argument("--send", action="store_true", help="Actually send emails (omit for dry run)")
    parser.add_argument("--delay", type=int, default=45, help="Seconds between emails to protect deliverability")
    args = parser.parse_args()

    manifest_path = OUTPUTS_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    run = next((r for r in manifest.get("runs", []) if r["run_id"] == args.run_id), None)
    if not run:
        raise SystemExit(f"Run ID not found in manifest.json: {args.run_id}")

    sender_name = os.getenv("SENDER_NAME", "Monika")
    sender_email = os.getenv("SMTP_EMAIL", "")
    smtp_password = os.getenv("SMTP_APP_PASSWORD", "")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "465"))

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    init_sent_log(conn)

    sent_count = 0
    for item in run.get("items", []):
        slug = item["slug"]
        to_email = (item.get("prospect", {}).get("contact_channels", {}) or {}).get("email")
        if not to_email:
            print(f"[SKIP] {slug}: no direct email on record")
            continue
        if already_sent(conn, slug, args.touch):
            print(f"[SKIP] {slug}: {args.touch} already sent previously")
            continue

        draft = item.get("outreach", {}).get(args.touch, {})
        subject = draft.get("subject", "").strip()
        body = draft.get("body", "").strip()
        if not subject or not body:
            print(f"[SKIP] {slug}: missing subject/body for {args.touch}")
            continue

        if not args.send:
            print(f"\n[DRY RUN] Would send to: {to_email}")
            print(f"  From: {sender_name} <{sender_email or 'SET_SMTP_EMAIL_IN_ENV'}>")
            print(f"  Subject: {subject}")
            print(f"  Body preview: {body[:120].replace(chr(10), ' ')}...")
            continue

        if not sender_email or not smtp_password:
            raise SystemExit("Missing SMTP_EMAIL or SMTP_APP_PASSWORD in standalone/.env")

        send_smtp_email(
            smtp_host, smtp_port, sender_email, smtp_password, sender_name, sender_email, to_email, subject, body
        )
        record_sent(conn, args.run_id, slug, to_email, args.touch, subject)
        sent_count += 1
        print(f"[SENT #{sent_count}] {slug} -> {to_email} ({subject})")
        time.sleep(args.delay)

    conn.close()
    mode = "SENT" if args.send else "DRY RUN"
    print(f"\nDone ({mode}). Emails sent: {sent_count}")


if __name__ == "__main__":
    main()
