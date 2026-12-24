"""Gmail and Resend patient notifications with preview, retry, and deduplication."""

from __future__ import annotations

import base64
import html
from backend.services.storage_service import get_storage_service
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid
from urllib.parse import urlsplit
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Any, Dict, Optional

from backend.config import get_settings
from backend.services.db_service import get_db_service


APPROVAL_EMAIL_SUBJECT = "Your MRI Report and Appointment Confirmation"


def build_patient_approval_email(
    patient_name: str,
    doctor_name: str,
    appointment_date: Optional[str],
    appointment_time: Optional[str],
    portal_url: str,
    case_code: str = "",
    scan_date: str = "",
    report_date: str = "",
    location: str = "CareSync MRI Consultation Suite",
    is_reschedule: bool = False,
    attached: bool = False,
) -> tuple[str, str, str]:
    """Build subject, plain text, and responsive HTML without tumour classifications or raw AI data."""
    has_appt = bool(appointment_date and appointment_time)
    subject = (
        "Your MRI Consultation Appointment Has Been Rescheduled"
        if is_reschedule
        else (APPROVAL_EMAIL_SUBJECT if has_appt else "Your MRI Report Is Ready")
    )
    title = (
        ("Visit rescheduled" if is_reschedule else "Appointment confirmed & report ready" if attached else "Appointment confirmed")
        if has_appt
        else "Your MRI report is ready"
    )
    intro = (
        ("Your approved MRI report is attached as a PDF (CareSync-MRI.pdf). Please visit your doctor at the time below." if attached
         else "Please visit your doctor at the time below. Open CareSync Assistant to check your appointment.")
        if has_appt
        else ("Your approved MRI report has been generated and attached as a PDF (CareSync-MRI.pdf)." if attached
              else "Your doctor has approved your MRI report. Open CareSync Assistant and choose Find my MRI report.")
    )
    rows = [("Doctor", doctor_name)]
    if has_appt:
        day = datetime.fromisoformat(appointment_date).strftime("%A, %d %B %Y")
        times = [datetime.strptime(t.strip()[:5], "%H:%M").strftime("%I:%M %p").lstrip("0")
                 for t in appointment_time.split(" - ")]
        rows += [("Date", day), ("Time", " to ".join(times) + " IST"), ("Location", location)]
    if case_code:
        rows.append(("Case ID", case_code))
    if scan_date:
        rows.append(("MRI uploaded", scan_date))
    if report_date:
        rows.append(("Doctor approved", report_date))
    if attached:
        rows.append(("Attached PDF", "CareSync-MRI.pdf (2-page report)"))
    reminder = ("Please save this appointment in your calendar and visit at the confirmed time."
                if has_appt else "No appointment was booked with this report.")
    details = "\n".join(f"{key}: {value}" for key, value in rows)
    target = urlsplit(portal_url)
    link_enabled = target.scheme == "https" and target.hostname not in {None, "localhost", "127.0.0.1", "::1"}
    access = f"Open patient portal: {portal_url}" if link_enabled else "Open CareSync Assistant on our website with your email and phone number anytime."
    text_body = f"Hello {patient_name},\n\n{title}\n{intro}\n\n{details}\n\n{reminder}\n{access}\n\nCareSync MRI · Team Avishkar"
    table = "".join(
        f'<tr>'
        f'<td style="padding:9px 14px;color:#64748B;font-size:12.5px;border-bottom:1px solid #E2E8F0;vertical-align:top">{html.escape(label)}</td>'
        f'<td style="padding:9px 14px;color:#0F172A;font-size:13px;font-weight:600;text-align:right;border-bottom:1px solid #E2E8F0;overflow-wrap:anywhere">{html.escape(value)}</td>'
        f'</tr>'
        for label, value in rows
    )
    badge_label = "CONSULTATION" if has_appt else "MRI REPORT"
    badge_color = "#DCFCE7" if not has_appt else "#DBEAFE"
    badge_text_color = "#166534" if not has_appt else "#1E40AF"
    highlight = (
        (f"{day} &nbsp;&middot;&nbsp; {' to '.join(times)} IST" + (" &nbsp;&middot;&nbsp; PDF Attached" if attached else ""))
        if has_appt
        else ("PDF Attached &nbsp;&middot;&nbsp; CareSync-MRI.pdf" if attached else "Available in CareSync Assistant")
    )
    countdown_banner = f'<tr><td style="padding:0 32px 18px"><div style="background:#eef5ff;border-left:4px solid #2563eb;border-radius:8px;padding:16px;color:#123876;font-size:16px;font-weight:bold">{highlight}</div></td></tr>'
    cta_block = (
        f'<a href="{html.escape(portal_url)}" style="display:inline-block;padding:14px 26px;background:#2563EB;color:#FFFFFF;text-decoration:none;border-radius:12px;font-size:14px;font-weight:600;letter-spacing:0.01em">Open CareSync Assistant &rarr;</a>'
        if link_enabled else
        f'<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:12px 16px;font-size:13px;color:#334155">{html.escape(access)}</div>'
    )
    html_body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;background:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;color:#0F172A">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:36px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#FFFFFF;border-radius:24px;overflow:hidden;border:1px solid #E2E8F0;box-shadow:0 12px 32px -12px rgba(15,23,42,0.12)">
<tr><td style="padding:28px 32px;background:#102749;color:#FFFFFF;border-top:5px solid #3B82F6">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td><strong style="font-size:18px;letter-spacing:-0.02em">CareSync <span style="color:#93C5FD">MRI</span></strong></td>
<td align="right"><span style="display:inline-block;padding:5px 10px;background:{badge_color};color:{badge_text_color};border-radius:999px;font-size:10px;font-weight:700;letter-spacing:0.06em">{badge_label}</span></td>
</tr></table>
<h1 style="margin:20px 0 6px;font-size:26px;font-weight:700;line-height:1.2;letter-spacing:-0.025em">{html.escape(title)}</h1>
<p style="margin:0;font-size:13.5px;color:#BFDBFE">Private update from your care team</p>
</td></tr>
<tr><td style="padding:26px 32px 16px;font-size:15px;line-height:1.65;color:#334155">
Hello <strong style="color:#0F172A">{html.escape(patient_name)}</strong>,
<p style="margin:10px 0 0">{html.escape(intro)}</p>
</td></tr>
{countdown_banner}
<tr><td style="padding:0 32px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:16px;overflow:hidden">{table}</table>
</td></tr>
<tr><td style="padding:22px 32px 10px;font-size:14px;line-height:1.6;color:#475569">
{html.escape(reminder)}
<p style="margin:22px 0 10px">{cta_block}</p>
</td></tr>
<tr><td style="padding:18px 32px 26px;border-top:1px solid #E2E8F0;font-size:12px;line-height:1.6;color:#64748B">
<strong style="color:#334155">CareSync MRI</strong> &nbsp;&middot;&nbsp; Patient Care Services<br>
This message is private. If it reached you by mistake, please delete it and contact the clinic.
</td></tr>
</table></td></tr></table></body></html>"""
    return subject, text_body, html_body


def _local_time(value: Optional[str]) -> str:
    if not value:
        return ""
    when = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if not when.tzinfo:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %I:%M %p IST")


def send_patient_notification(
    case: Dict[str, Any],
    appointment: Optional[Dict[str, Any]],
    is_reschedule: bool = False,
    existing_notification_id: Optional[str] = None,
    resend_pdf: bool = False,
    force_attach_pdf: Optional[bool] = None,
) -> Dict[str, Any]:
    """Send or preview patient email notification with deduplication and delivery tracking."""
    settings = get_settings()
    db = get_db_service()

    # Prevent duplicate non-reschedule emails for the same case
    if not is_reschedule and not existing_notification_id and not resend_pdf:
        existing = db.list_notifications(case_id=case["id"])
        for notif in existing:
            if notif["status"] in {"sent", "preview"} and notif["subject"] in {APPROVAL_EMAIL_SUBJECT, "Your MRI Report Is Ready"}:
                return notif

    portal_url = settings.app_url
    images = db.get_case_images(case["id"])
    report = db.get_report(case["id"]) or {}
    if force_attach_pdf is not None:
        attach = bool(
            force_attach_pdf
            and not is_reschedule
            and report.get("status") == "approved"
            and report.get("case_id") == case["id"]
            and report.get("doctor_report_text")
        )
    else:
        attach = bool(
            not appointment and not is_reschedule and report.get("status") == "approved"
            and report.get("case_id") == case["id"] and report.get("doctor_report_text")
            and (db.get_ml_prediction(case["id"]) or {}).get("ensemble_class") == "notumor"
            and not any(a["status"] in {"scheduled", "rescheduled"} for a in db.list_appointments(case_id=case["id"]))
        )
    if resend_pdf and not attach:
        raise ValueError("This report is not eligible for PDF delivery.")
    subject, text_body, html_body = build_patient_approval_email(
        patient_name=case["patient_name"],
        doctor_name=(appointment.get("doctor_name") if appointment else None) or case["doctor_name"],
        appointment_date=appointment["appointment_date"] if appointment else None,
        appointment_time=f"{appointment['start_time']} - {appointment['end_time']}" if appointment else None,
        portal_url=portal_url,
        case_code=case.get("case_code", ""),
        scan_date=_local_time(images[0].get("created_at")) if images else "",
        report_date=_local_time(report.get("approved_at")),
        location=(appointment.get("consultation_location") if appointment else None) or case.get("doctor_location") or "Contact the clinic for directions",
        is_reschedule=is_reschedule, attached=attach,
    )

    if existing_notification_id:
        notif = db.get_notification(existing_notification_id)
        if not notif:
            raise ValueError("Notification not found.")
        retry_count = int(notif.get("retry_count", 0)) + 1
    else:
        notif = db.create_notification(
            {
                "case_id": case["id"],
                "patient_id": case["patient_id"],
                "appointment_id": appointment["id"] if appointment else None,
                "channel": "email",
                "recipient_email": case["patient_email"],
                "subject": subject,
                "status": "pending",
                "retry_count": 0,
            }
        )
        retry_count = 0

    gmail = settings.email_provider == "gmail"
    if gmail or not settings.resend_api_key:
        if settings.email_dev_preview:
            return db.update_notification(
                notif["id"],
                {
                    "status": "preview",
                    "retry_count": retry_count,
                    "error_message": "Development preview only. No email sent.",
                    "sent_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        if not gmail or not (settings.gmail_user.strip() and settings.gmail_app_password.get_secret_value().strip()):
            return db.update_notification(notif["id"], {
                "status": "failed", "retry_count": retry_count,
                "error_message": "Gmail credentials are missing." if gmail else "RESEND_API_KEY is missing.",
            })

    try:
        pdf = None
        if attach:
            path = report.get("pdf_storage_path") or ""
            if not path.startswith(f"cases/{case['id']}/reports/") or ".." in path:
                raise ValueError("Approved PDF unavailable.")
            pdf = get_storage_service().download_bytes(path)
            if not pdf.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF.")
        if gmail:
            sender = settings.gmail_user.strip()
            message = EmailMessage()
            message["From"] = f"CareSync MRI <{sender}>"
            message["To"] = case["patient_email"]
            message["Subject"] = subject
            provider_id = make_msgid()
            message["Message-ID"] = provider_id
            message.set_content(text_body)
            message.add_alternative(html_body, subtype="html")
            if pdf:
                message.add_attachment(pdf, maintype="application", subtype="pdf", filename="CareSync-MRI.pdf")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=15) as smtp:
                smtp.login(sender, settings.gmail_app_password.get_secret_value().replace(" ", ""))
                smtp.send_message(message, from_addr=sender, to_addrs=[case["patient_email"]])
        else:
            import resend

            resend.api_key = settings.resend_api_key
            response = resend.Emails.send(
                {
                    "from": settings.email_from,
                    "to": [case["patient_email"]],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                    **({"attachments": [{"filename": "CareSync-MRI.pdf",
                                         "content": base64.b64encode(pdf).decode("ascii")}]} if pdf else {}),
                }
            )
            provider_id = response.get("id") if isinstance(response, dict) else getattr(response, "id", None)
        if not provider_id:
            raise RuntimeError("Resend did not return a confirmed message ID.")

        return db.update_notification(
            notif["id"],
            {
                "status": "sent",
                "provider_message_id": str(provider_id),
                "retry_count": retry_count,
                "error_message": None,
                "sent_at": datetime.now(timezone.utc).isoformat(),
            },
        )
    except Exception as exc:
        return db.update_notification(
            notif["id"],
            {
                "status": "failed",
                "retry_count": retry_count,
                "error_message": ("Gmail authentication failed. Check the sender and app password."
                                  if isinstance(exc, smtplib.SMTPAuthenticationError)
                                  else "Could not load the approved PDF." if attach and not pdf else "Email delivery failed."),
            },
        )
