"""ReportLab PDF generation for doctor-approved CareSync MRI reports."""

from __future__ import annotations

import io
from typing import Any, Dict, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.services.storage_service import get_storage_service


def generate_approved_report_pdf(
    case: Dict[str, Any],
    report: Dict[str, Any],
    appointment: Optional[Dict[str, Any]],
    mri_image_bytes: Optional[bytes] = None,
) -> bytes:
    """Generate a hospital-grade PDF containing ONLY doctor-approved content."""
    if report.get("status") != "approved":
        raise ValueError("Only doctor-approved reports can be exported to patient PDF.")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0B1F3A")
    blue = colors.HexColor("#1D4ED8")
    sky = colors.HexColor("#EFF6FF")
    slate = colors.HexColor("#475569")
    border_col = colors.HexColor("#CBD5E1")
    bg_soft = colors.HexColor("#F8FAFC")
    emerald_bg = colors.HexColor("#ECFDF5")
    emerald_txt = colors.HexColor("#065F46")

    banner_title = ParagraphStyle("CSBannerTitle", parent=styles["Heading1"], fontSize=20, textColor=colors.white, spaceAfter=2, leading=24)
    banner_sub = ParagraphStyle("CSBannerSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#BFDBFE"), leading=13)
    banner_badge = ParagraphStyle("CSBannerBadge", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#DCFCE7"), alignment=2)
    section_title = ParagraphStyle("CSSection", parent=styles["Heading2"], fontSize=11.5, textColor=navy, spaceBefore=12, spaceAfter=6, fontName="Helvetica-Bold")
    body_style = ParagraphStyle("CSBody", parent=styles["Normal"], fontSize=10, leading=15, textColor=navy)
    muted_style = ParagraphStyle("CSMuted", parent=styles["Normal"], fontSize=8.5, leading=12.5, textColor=slate)

    story = []

    # Top Navy Header Banner
    banner = Table(
        [
            [
                Paragraph("<b>CareSync <font color='#93C5FD'>MRI</font></b>", banner_title),
                Paragraph("<b>DOCTOR-APPROVED REPORT</b><br/><font size='7.5'>Verified Clinical Record</font>", banner_badge),
            ],
            [
                Paragraph("Approved MRI Consultation Report &bull; Radiology &amp; Neuro-Oncology", banner_sub),
                Paragraph("", banner_badge),
            ],
        ],
        colWidths=[118 * mm, 60 * mm],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), navy),
                ("LINEABOVE", (0, 0), (-1, 0), 4, blue),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, 0), 14),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 12),
                ("SPAN", (1, 0), (1, 1)),
            ]
        )
    )
    story.append(banner)
    story.append(Spacer(1, 12))

    # Patient & Case Summary Card
    approved_ts = str(report.get("approved_at", ""))[:19].replace("T", " ")
    patient_rows = [
        ["Patient Name", str(case.get("patient_name", "")), "Patient ID", str(case.get("patient_code", ""))],
        ["Case Reference", str(case.get("case_code", "")), "MRI Scan Date", str(case.get("created_at", ""))[:10]],
        ["Attending Doctor", str(case.get("doctor_name", "")), "Specialization", str(case.get("doctor_specialization") or "Neuroradiology")],
        ["Approval Date", f"{approved_ts} UTC" if approved_ts else "Approved", "Location", str((appointment or {}).get("consultation_location") or case.get("doctor_location") or "CareSync Suite")],
    ]
    tbl = Table(patient_rows, colWidths=[33 * mm, 56 * mm, 33 * mm, 56 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), bg_soft),
                ("BACKGROUND", (2, 0), (2, -1), bg_soft),
                ("TEXTCOLOR", (0, 0), (-1, -1), navy),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 10))

    # Doctor-Approved Findings Highlight Card
    story.append(Paragraph("Doctor-Approved Report Summary", section_title))
    approved_text = (report.get("doctor_report_text") or "Reviewed by attending physician.").replace("\n", "<br/>")
    findings_card = Table([[Paragraph(approved_text, body_style)]], colWidths=[178 * mm])
    findings_card.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), sky),
                ("LINEBEFORE", (0, 0), (0, -1), 4, blue),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#BFDBFE")),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(findings_card)

    if report.get("clinical_observations"):
        story.append(Paragraph("Clinical Observations", section_title))
        obs_card = Table([[Paragraph(str(report["clinical_observations"]).replace("\n", "<br/>"), body_style)]], colWidths=[178 * mm])
        obs_card.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), bg_soft),
                    ("BOX", (0, 0), (-1, -1), 0.5, border_col),
                    ("PADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.append(obs_card)

    if report.get("doctor_recommendations"):
        story.append(Paragraph("Doctor Recommendations", section_title))
        rec_card = Table([[Paragraph(str(report["doctor_recommendations"]).replace("\n", "<br/>"), body_style)]], colWidths=[178 * mm])
        rec_card.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), bg_soft),
                    ("BOX", (0, 0), (-1, -1), 0.5, border_col),
                    ("PADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.append(rec_card)

    # Consultation Appointment Block
    story.append(Paragraph("Consultation Appointment", section_title))
    if appointment:
        appt_rows = [
            ["Doctor", str(appointment.get("doctor_name") or case.get("doctor_name", ""))],
            ["Date", str(appointment.get("appointment_date", ""))],
            ["Time", f"{appointment.get('start_time', '')} - {appointment.get('end_time', '')} ({appointment.get('timezone', 'Asia/Kolkata')})"],
            ["Location", str(appointment.get("consultation_location") or case.get("doctor_location") or "CareSync MRI Clinic")],
            ["Status", str(appointment.get("status", "scheduled")).title()],
        ]
        appt_tbl = Table(appt_rows, colWidths=[38 * mm, 140 * mm])
        appt_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), bg_soft),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(appt_tbl)
    else:
        no_appt = Table(
            [[Paragraph("<b>No appointment required</b> &mdash; Your doctor has released this report directly.", ParagraphStyle("NoAppt", parent=body_style, fontSize=9.2, textColor=emerald_txt))]],
            colWidths=[178 * mm],
        )
        no_appt.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), emerald_bg),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#A7F3D0")),
                    ("PADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.append(no_appt)

    story.append(Spacer(1, 14))
    # Signature Footer on Page 1
    sig = Table(
        [
            [
                Paragraph(f"<b>Electronically Approved By:</b> {case.get('doctor_name', 'Attending Physician')}<br/><font color='#64748B' size='7.5'>{case.get('doctor_specialization') or 'Consultant Neuroradiologist'} &bull; Verified in CareSync MRI</font>", muted_style),
                Paragraph(f"<b>Report Version:</b> v{report.get('version', 1)}<br/><font color='#64748B' size='7.5'>Generated {approved_ts or 'N/A'} UTC</font>", ParagraphStyle("RightMuted", parent=muted_style, alignment=2)),
            ]
        ],
        colWidths=[118 * mm, 60 * mm],
    )
    sig.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.75, border_col), ("TOPPADDING", (0, 0), (-1, -1), 8)]))
    story.append(sig)
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            "<b>Research Prototype Notice:</b> CareSync MRI is a healthcare research prototype and is not a clinically validated autonomous diagnostic system. "
            "All patient-facing findings in this document were reviewed and approved by the attending physician.",
            ParagraphStyle("Disclaimer", parent=muted_style, fontSize=7.8, leading=11, textColor=colors.HexColor("#64748B")),
        )
    )

    # Page 2 — Dedicated Brain MRI Imaging Reference Plate (when scan image is attached)
    if mri_image_bytes:
        story.append(PageBreak())
        p2_banner = Table(
            [
                [
                    Paragraph("<b>CareSync <font color='#93C5FD'>MRI</font></b> &nbsp;|&nbsp; <font size='11'>Imaging Reference Plate</font>", ParagraphStyle("P2Banner", parent=banner_title, fontSize=14, leading=18)),
                    Paragraph(f"Case: <b>{case.get('case_code', '')}</b>", ParagraphStyle("P2Ref", parent=banner_badge, fontSize=8.5, textColor=colors.HexColor("#DBEAFE"))),
                ]
            ],
            colWidths=[120 * mm, 58 * mm],
        )
        p2_banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), navy),
                    ("LINEABOVE", (0, 0), (-1, 0), 4, blue),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 14),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                    ("TOPPADDING", (0, 0), (-1, -1), 11),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
                ]
            )
        )
        story.append(p2_banner)
        story.append(Spacer(1, 14))
        story.append(Paragraph("Authorized Brain MRI Scan Reference", section_title))
        story.append(
            Paragraph(
                "This page contains the authorized brain MRI reference image associated with the approved clinical report on Page 1. "
                "Please review this imaging record directly with your attending physician.",
                muted_style,
            )
        )
        story.append(Spacer(1, 10))
        img_stream = io.BytesIO(mri_image_bytes)
        rl_img = RLImage(img_stream, width=135 * mm, height=135 * mm, kind="proportional")
        img_box = Table([[rl_img]], colWidths=[178 * mm])
        img_box.setStyle(
            TableStyle(
                [
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#1E293B")),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#020617")),
                    ("TOPPADDING", (0, 0), (-1, -1), 14),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
                ]
            )
        )
        story.append(img_box)
        story.append(Spacer(1, 10))
        meta_tbl = Table(
            [
                ["Patient Name", str(case.get("patient_name", "")), "Case Reference", str(case.get("case_code", ""))],
                ["Scan Date", str(case.get("created_at", ""))[:10], "Approved By", str(case.get("doctor_name", ""))],
            ],
            colWidths=[33 * mm, 56 * mm, 33 * mm, 56 * mm],
        )
        meta_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), bg_soft),
                    ("BACKGROUND", (2, 0), (2, -1), bg_soft),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                    ("PADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.append(meta_tbl)
        story.append(Spacer(1, 10))
        story.append(
            Paragraph(
                "<b>Imaging Note:</b> Displayed for physician consultation reference. Grad-CAM attention visualizations, when enabled, "
                "are not medical segmentations and are not used to determine tumour size, stage, or severity.",
                ParagraphStyle("P2Note", parent=muted_style, fontSize=8, leading=11.5, textColor=slate),
            )
        )

    doc.build(story)
    return buf.getvalue()


def build_and_store_report_pdf(
    case: Dict[str, Any],
    report: Dict[str, Any],
    appointment: Optional[Dict[str, Any]],
    mri_storage_path: Optional[str] = None,
) -> str:
    storage = get_storage_service()
    img_bytes = None
    if mri_storage_path:
        try:
            img_bytes = storage.download_bytes(mri_storage_path)
        except Exception:
            img_bytes = None

    pdf_bytes = generate_approved_report_pdf(case, report, appointment, mri_image_bytes=img_bytes)
    pdf_path = f"cases/{case['id']}/reports/approved_report_v{report.get('version', 1)}.pdf"
    storage.upload_bytes(pdf_path, pdf_bytes, "application/pdf")
    return pdf_path
