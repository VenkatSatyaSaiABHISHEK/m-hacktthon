"""Email previews use synthetic records and never call a provider."""
from backend.services.email_service import build_patient_approval_email, _local_time


def test_patient_notification():
    for booked in (True, False):
        subject, text, html = build_patient_approval_email(
            "Patient <example>", "Dr Example",
            "2027-01-18" if booked else None, "14:30:00 - 15:00:00" if booked else None,
            "https://example.org/patient", "TEST-123", "17 Jan 2027", "18 Jan 2027", "Room 12"
        )
        assert "&lt;example&gt;" in html
        for body in (text, html):
            assert "Dr Example" in body and "TEST-123" in body
            assert "https://example.org/patient" in body
            assert all(word not in body.lower() for word in ("tumour", "glioma", "prediction", "grad-cam"))
            if booked:
                assert "2:30 PM to 3:00 PM IST" in body
                assert "Monday, 18 January 2027" in body and "Room 12" in body
            else:
                assert "No appointment was booked" in body
    assert _local_time("2027-01-17T23:00:00Z") == "18 Jan 2027, 04:30 AM IST"


def test_local_portal_link_is_omitted():
    for url in ("http://localhost:3000/patient", "https://127.0.0.1/patient"):
        _, text, html = build_patient_approval_email("Example", "Dr Example", None, None, url)
        assert url not in text and url not in html
        assert "Contact your clinic" in text and "Contact your clinic" in html


def test_gmail_delivery(monkeypatch):
    from unittest.mock import MagicMock
    from backend.config import Settings
    from backend.services import email_service as mail

    settings = Settings(_env_file=None, email_provider="gmail", email_dev_preview=True,
                        gmail_user="clinic@example.org", gmail_app_password="abcd efgh ijkl mnop")
    db, smtp = MagicMock(), MagicMock()
    monkeypatch.setattr(mail, "get_settings", lambda: settings)
    monkeypatch.setattr(mail, "get_db_service", lambda: db)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", smtp)
    db.get_report.return_value = {}
    db.get_case_images.return_value = []
    db.create_notification.return_value = {"id": "test"}
    db.update_notification.side_effect = lambda key, data: data
    case = dict(id="1", patient_id="2", patient_name="Alex", patient_email="alex@example.org",
                doctor_name="Dr Example")
    assert mail.send_patient_notification(case, None)["status"] == "preview"
    smtp.assert_not_called()
    settings.email_dev_preview = False
    assert mail.send_patient_notification(case, None)["status"] == "sent"
    client = smtp.return_value.__enter__.return_value
    client.login.assert_called_once_with("clinic@example.org", "abcdefghijklmnop")
    message = client.send_message.call_args.args[0]
    assert message["To"] == "alex@example.org"
    assert message.get_body(("html",)) and message.get_body(("plain",))
    client.login.side_effect = mail.smtplib.SMTPAuthenticationError(535, b"private error")
    result = mail.send_patient_notification(case, None)
    assert result["status"] == "failed" and "private error" not in result["error_message"]
    assert client.send_message.call_count == 1


def test_pdf_delivery_rules(monkeypatch):
    from unittest.mock import MagicMock
    from backend.config import Settings
    from backend.services import email_service as mail
    settings = Settings(_env_file=None, email_provider="gmail", email_dev_preview=False,
                        gmail_user="test@example.org", gmail_app_password="test")
    db, smtp, storage = MagicMock(), MagicMock(), MagicMock()
    monkeypatch.setattr(mail, "get_settings", lambda: settings)
    monkeypatch.setattr(mail, "get_db_service", lambda: db)
    monkeypatch.setattr(mail, "get_storage_service", lambda: storage)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", smtp)
    db.get_case_images.return_value = []
    db.create_notification.return_value = {"id": "test"}
    db.update_notification.side_effect = lambda key, data: data
    case = dict(id="1", patient_id="2", patient_name="Alex", patient_email="alex@example.org",
                doctor_name="Dr Example")
    db.get_report.return_value = dict(case_id="1", status="approved", doctor_report_text="Reviewed",
                                     pdf_storage_path="cases/1/reports/approved_report_v1.pdf")
    storage.download_bytes.return_value = b"%PDF-test"
    visit = dict(id="visit", appointment_date="2027-01-18", start_time="12:00", end_time="12:30")
    for label, appointment, expected in [("notumor", None, True), ("notumor", visit, False),
                                          ("glioma", None, False), ("glioma", visit, False)]:
        db.get_ml_prediction.return_value = {"ensemble_class": label}
        assert mail.send_patient_notification(case, appointment)["status"] == "sent"
        message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        files = list(message.iter_attachments())
        assert bool(files) == expected
        if expected:
            assert files[0].get_payload(decode=True) == b"%PDF-test"
            assert files[0].get_content_type() == "application/pdf"
        assert ("PDF attached" in message.get_body(("html",)).get_content()) == expected
    db.get_ml_prediction.return_value = {"ensemble_class":"notumor"}
    storage.download_bytes.return_value = b"bad"
    assert mail.send_patient_notification(case, None)["status"] == "failed"
    assert smtp.return_value.__enter__.return_value.send_message.call_count == 4
