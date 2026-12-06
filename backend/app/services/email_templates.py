"""Task-alert email templates (Phase 27.2).

Emails deliberately carry only the task title, its due date, and a link back
to the app. Contract text never leaves the system in an email (R-3), and the
body always states that the reminder is an AI-assisted reading aid, not legal
advice (R-1).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import escape


@dataclass(frozen=True)
class RenderedEmail:
    """Subject plus the plain-text and HTML bodies for one alert."""

    subject: str
    text_body: str
    html_body: str


def _due_phrase(due_date: date, today: date) -> str:
    days = (due_date - today).days
    if days < 0:
        count = abs(days)
        unit = "day" if count == 1 else "days"
        return f"overdue by {count} {unit}"
    if days == 0:
        return "due today"
    if days == 1:
        return "due tomorrow"
    return f"due in {days} days"


def render_task_alert(
    *,
    task_title: str,
    task_id: object,
    due_date: date,
    frontend_origin: str,
    today: date | None = None,
) -> RenderedEmail:
    """Render the reminder without ever including document/contract text."""
    current = today or date.today()
    phrase = _due_phrase(due_date, current)
    due_text = due_date.strftime("%d %b %Y")
    link = f"{frontend_origin.rstrip('/')}/tasks/{task_id}"
    subject = f"[Obligation Tracker] Reminder: {task_title}"

    text_body = (
        "Reminder from the Plain-Language Obligation Tracker\n\n"
        f"Task: {task_title}\n"
        f"Due date: {due_text} ({phrase})\n\n"
        f"Open the task: {link}\n\n"
        "This automated reminder is an AI-assisted reading aid, not legal "
        "advice. Always verify dates and obligations against the signed "
        "contract.\n"
    )

    safe_title = escape(task_title)
    safe_link = escape(link, quote=True)
    html_body = f"""\
<!doctype html>
<html lang="en">
  <body style="margin:0;padding:24px;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:8px;">
      <tr>
        <td style="padding:24px 24px 8px 24px;">
          <p style="margin:0 0 16px 0;font-size:13px;letter-spacing:0.04em;text-transform:uppercase;color:#64748b;">Obligation Tracker</p>
          <h1 style="margin:0 0 12px 0;font-size:20px;line-height:1.3;">{safe_title}</h1>
          <p style="margin:0 0 20px 0;font-size:15px;line-height:1.5;color:#334155;">
            This task is <strong>{escape(phrase)}</strong> — due <strong>{escape(due_text)}</strong>.
          </p>
          <p style="margin:0 0 24px 0;">
            <a href="{safe_link}" style="display:inline-block;padding:10px 18px;background:#2563eb;color:#ffffff;text-decoration:none;border-radius:6px;font-size:14px;">Open task</a>
          </p>
        </td>
      </tr>
      <tr>
        <td style="padding:0 24px 24px 24px;">
          <p style="margin:0;padding-top:16px;border-top:1px solid #e2e8f0;font-size:12px;line-height:1.5;color:#64748b;">
            This automated reminder is an AI-assisted reading aid, not legal advice.
            Always verify dates and obligations against the signed contract.
          </p>
        </td>
      </tr>
    </table>
  </body>
</html>
"""

    return RenderedEmail(subject=subject, text_body=text_body, html_body=html_body)
