"""
PDF generator for the Block Approval document.

Produces a PDF with exactly the same content/sections as the DOCX template,
using reportlab. Called from the /{block_id}/approval-document-pdf endpoint.
"""

import io
from datetime import datetime
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


# ── Colour palette ─────────────────────────────────────────────────────────────
_NAVY   = colors.HexColor("#1a2744")
_DARK   = colors.HexColor("#222222")
_GREY   = colors.HexColor("#555555")
_LGREY  = colors.HexColor("#f5f5f5")
_MGREY  = colors.HexColor("#dddddd")
_GREEN  = colors.HexColor("#1a6b2e")
_AMBER  = colors.HexColor("#7c5000")
_WHITE  = colors.white
_BLACK  = colors.black


def _styles():
    base = getSampleStyleSheet()
    def s(name, **kw):
        return ParagraphStyle(name, parent=base["Normal"], **kw)

    return {
        "h_govt":   s("h_govt",   fontSize=7,  textColor=_GREY,  alignment=TA_CENTER, spaceAfter=2),
        "h_org":    s("h_org",    fontSize=13, textColor=_DARK,  alignment=TA_CENTER, fontName="Helvetica-Bold", spaceAfter=2),
        "h_sub":    s("h_sub",    fontSize=7,  textColor=_GREY,  alignment=TA_CENTER, spaceAfter=6),
        "h_title":  s("h_title",  fontSize=9,  textColor=_DARK,  alignment=TA_CENTER, fontName="Helvetica-Bold", spaceAfter=0),
        "section":  s("section",  fontSize=8,  textColor=_DARK,  fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=4),
        "cell":     s("cell",     fontSize=7,  textColor=_DARK),
        "cell_b":   s("cell_b",   fontSize=7,  textColor=_DARK,  fontName="Helvetica-Bold"),
        "cell_m":   s("cell_m",   fontSize=7,  textColor=_DARK,  fontName="Courier"),
        "footer":   s("footer",   fontSize=6,  textColor=_GREY,  alignment=TA_CENTER),
        "cond_box": s("cond_box", fontSize=7,  textColor=_AMBER),
        "small":    s("small",    fontSize=6,  textColor=_GREY),
    }


def _cell(text, style_name, st):
    return Paragraph(str(text or "—"), st[style_name])


def _hdr_row(cells, st):
    return [[Paragraph(c, st["cell_b"]) for c in cells]]


def _tbl_style(header_bg=_NAVY, stripe=True):
    cmds = [
        ("BACKGROUND",   (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR",    (0, 0), (-1, 0), _WHITE),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, -1), 7),
        ("GRID",         (0, 0), (-1, -1), 0.4, _MGREY),
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING",   (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 3),
        ("LEFTPADDING",  (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if stripe:
        cmds += [("ROWBACKGROUNDS", (0, 1), (-1, -1), [_WHITE, _LGREY])]
    return TableStyle(cmds)


def generate_approval_pdf(assessment: Any) -> bytes:
    """
    Generate an A4 PDF approval document with exactly the same content
    sections as the DOCX template, using reportlab.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Block Approval — {assessment.request.block_id}",
    )

    W = A4[0] - 36 * mm   # usable width
    st = _styles()
    req  = assessment.request
    cor  = assessment.corridor
    dec  = assessment.decision or {}
    approved = bool(dec)

    unavailable = "Data unavailable - manual verification required"

    corridor_name = cor.get("name") or " – ".join(
        v for v in (cor.get("from_name"), cor.get("to_name")) if v
    ) or req.corridor_id

    from_station = (
        f"{cor.get('from_name')} ({cor.get('from_code')})"
        if cor.get("from_name") else unavailable
    )
    to_station = (
        f"{cor.get('to_name')} ({cor.get('to_code')})"
        if cor.get("to_name") else unavailable
    )

    minutes = int(
        (datetime.combine(req.block_date, req.end_time)
         - datetime.combine(req.block_date, req.start_time)).total_seconds() / 60
    )

    dec_ts_raw = dec.get("timestamp")
    decision_datetime = (
        datetime.fromisoformat(dec_ts_raw).strftime("%d %b %Y %H:%M")
        if dec_ts_raw else "Pending"
    )
    assess_dt = assessment.assessment_timestamp.strftime("%d %b %Y %H:%M")

    story: list = []

    # ── 1. Letterhead ──────────────────────────────────────────────────────────
    story.append(Paragraph(
        "Government of India (Bharat Sarkar) · Ministry of Railways (Rail Mantralaya)",
        st["h_govt"],
    ))
    story.append(Paragraph(
        "Central Railway — Mumbai Division (Operating &amp; Engineering Branch)",
        st["h_org"],
    ))
    story.append(Paragraph(
        "Office of the Divisional Railway Manager · Personnel &amp; Traffic Branch",
        st["h_sub"],
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=_DARK))
    story.append(Spacer(1, 3 * mm))
    # Title box
    title_tbl = Table(
        [[Paragraph("FORMAL BLOCK POSSESSION APPROVAL CERTIFICATE", st["h_title"])]],
        colWidths=[W],
    )
    title_tbl.setStyle(TableStyle([
        ("BOX",        (0, 0), (-1, -1), 1.2, _DARK),
        ("BACKGROUND", (0, 0), (-1, -1), _LGREY),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(title_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 2. Reference / Status table (Section 1 of DOCX) ───────────────────────
    story.append(Paragraph("SECTION 1 — BLOCK IDENTIFICATION &amp; STATUS", st["section"]))
    col_w = [W * 0.22, W * 0.28, W * 0.22, W * 0.28]
    ref_data = [
        [_cell("Block Reference ID", "cell_b", st),    _cell(req.block_id, "cell_m", st),
         _cell("Revision No.", "cell_b", st),           _cell(str(assessment.revision_no), "cell_m", st)],
        [_cell("Prepared By", "cell_b", st),           _cell(req.prepared_by, "cell", st),
         _cell("Prepared At", "cell_b", st),            _cell(assess_dt, "cell_m", st)],
        [_cell("Status", "cell_b", st),                _cell(assessment.status, "cell_b", st),
         _cell("Approved By", "cell_b", st),            _cell(dec.get("inspector", "Pending"), "cell_m", st)],
        [_cell("Approval Date", "cell_b", st),         _cell(decision_datetime, "cell_m", st),
         _cell("Validation", "cell_b", st),             _cell(assessment.validation_status, "cell_m", st)],
    ]
    ref_tbl = Table(ref_data, colWidths=col_w)
    ref_tbl.setStyle(_tbl_style(header_bg=_DARK, stripe=False))
    # Override first-row style since no header here
    ref_tbl.setStyle(TableStyle([
        ("GRID",          (0, 0), (-1, -1), 0.4, _MGREY),
        ("ROWBACKGROUNDS",(0, 0), (-1, -1), [_WHITE, _LGREY]),
        ("FONTSIZE",      (0, 0), (-1, -1), 7),
        ("TOPPADDING",    (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING",   (0, 0), (-1, -1), 4),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 4),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(ref_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 3. Block details (Section 2 of DOCX) ──────────────────────────────────
    story.append(Paragraph("SECTION 2 — BLOCK &amp; CORRIDOR DETAILS", st["section"]))
    col_w2 = [W * 0.25, W * 0.25, W * 0.25, W * 0.25]
    det_data = [
        [_cell("Field", "cell_b", st), _cell("Value", "cell_b", st),
         _cell("Field", "cell_b", st), _cell("Value", "cell_b", st)],
        [_cell("Corridor ID", "cell_b", st),  _cell(req.corridor_id, "cell_m", st),
         _cell("Corridor Name", "cell_b", st), _cell(corridor_name, "cell", st)],
        [_cell("From Station", "cell_b", st), _cell(from_station, "cell", st),
         _cell("To Station", "cell_b", st),   _cell(to_station, "cell", st)],
        [_cell("Block Date", "cell_b", st),   _cell(str(req.block_date), "cell_m", st),
         _cell("Duration", "cell_b", st),      _cell(f"{minutes} min", "cell_m", st)],
        [_cell("Start Time", "cell_b", st),   _cell(req.start_time.strftime("%H:%M"), "cell_m", st),
         _cell("End Time", "cell_b", st),      _cell(req.end_time.strftime("%H:%M"), "cell_m", st)],
        [_cell("Block Type", "cell_b", st),   _cell(req.block_type, "cell_m", st),
         _cell("Work Type", "cell_b", st),     _cell(req.work_type, "cell", st)],
        [_cell("Departments", "cell_b", st),  _cell(", ".join(req.departments), "cell", st),
         _cell("Tracks Occupied", "cell_b", st), _cell(", ".join(req.track_ids), "cell_m", st)],
        [_cell("No. of Tracks", "cell_b", st), _cell(str(cor.get("number_of_tracks", unavailable)), "cell_m", st),
         _cell("Zone", "cell_b", st),           _cell(str(cor.get("zone", unavailable)), "cell", st)],
        [_cell("Electrification", "cell_b", st), _cell(str(cor.get("electrification", unavailable)), "cell", st),
         _cell("Max Speed", "cell_b", st),      _cell(str(cor.get("max_speed_kmph", unavailable)), "cell", st)],
        [_cell("Adjacent Tracks", "cell_b", st),
         _cell("Available" if cor.get("number_of_tracks", 1) > len(req.track_ids) else "None confirmed", "cell", st),
         _cell("Directionality", "cell_b", st),
         _cell("Bidirectional" if cor.get("is_bidirectional") else unavailable, "cell", st)],
    ]
    det_tbl = Table(det_data, colWidths=col_w2)
    det_tbl.setStyle(_tbl_style(header_bg=_NAVY))
    story.append(det_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 4. Work scope (Section 3 of DOCX) ─────────────────────────────────────
    story.append(Paragraph("SECTION 3 — WORK SCOPE &amp; PROTECTION", st["section"]))
    scope_data = [
        [_cell("Field", "cell_b", st), _cell("Details", "cell_b", st)],
        [_cell("Purpose of Block", "cell_b", st),          _cell(req.work_purpose or unavailable, "cell", st)],
        [_cell("Detailed Work Description", "cell_b", st), _cell(req.detailed_work_description or unavailable, "cell", st)],
        [_cell("Protection / Isolation", "cell_b", st),    _cell(req.protection_requirements or unavailable, "cell", st)],
        [_cell("Personnel &amp; Equipment", "cell_b", st), _cell(req.personnel_equipment_departments or unavailable, "cell", st)],
        [_cell("Isolation Method", "cell_b", st),          _cell(req.protection_requirements or unavailable, "cell", st)],
        [_cell("Buffer Time (min)", "cell_b", st),         _cell("15", "cell_m", st)],
    ]
    scope_tbl = Table(scope_data, colWidths=[W * 0.35, W * 0.65])
    scope_tbl.setStyle(_tbl_style(header_bg=_NAVY))
    story.append(scope_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 5. Train impact (Section 5 of DOCX) ───────────────────────────────────
    story.append(Paragraph(
        f"SECTION 4 — TRAIN IMPACT ASSESSMENT  "
        f"(Total trains in window: {assessment.trains_in_window} | "
        f"Affected: {len(assessment.affected_trains)} | "
        f"Train cost: {assessment.train_cost:.2f})",
        st["section"],
    ))
    train_cols = ["#", "Train No.", "Train Name", "Type", "Dir.", "Day", "Time", "Impact", "Action", "Cost"]
    train_col_w = [
        W*0.04, W*0.07, W*0.16, W*0.08, W*0.05,
        W*0.07, W*0.06, W*0.13, W*0.23, W*0.06,
    ]
    train_data = [_hdr_row(train_cols, st)[0]]
    if assessment.affected_trains:
        for i, t in enumerate(assessment.affected_trains, 1):
            train_data.append([
                _cell(i, "cell_m", st),
                _cell(t.train_no, "cell_m", st),
                _cell(t.train_name, "cell", st),
                _cell(t.train_type, "cell", st),
                _cell(t.direction, "cell_m", st),
                _cell(t.operating_day, "cell", st),
                _cell(t.scheduled_time, "cell_m", st),
                _cell(t.impact_type, "cell", st),
                _cell(t.operational_action, "cell", st),
                _cell(f"{t.cost_contribution:.2f}", "cell_m", st),
            ])
    else:
        train_data.append([_cell("—", "cell", st),
                           _cell("No cost-contributing train movements identified", "cell", st)]
                          + [_cell("—", "cell", st)] * 8)
    train_tbl = Table(train_data, colWidths=train_col_w)
    train_tbl.setStyle(_tbl_style(header_bg=_DARK))
    story.append(train_tbl)
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        f"Cost formula: {assessment.train_cost_formula}",
        st["small"],
    ))
    story.append(Spacer(1, 4 * mm))

    # ── 6. Impact summary (Section 6 of DOCX) ─────────────────────────────────
    story.append(Paragraph("SECTION 5 — IMPACT CATEGORY SUMMARY", st["section"]))
    cat_cols = ["Category", "Count", "Train Numbers", "Notes"]
    cat_col_w = [W*0.25, W*0.08, W*0.30, W*0.37]
    cat_data = [_hdr_row(cat_cols, st)[0]]
    for category in ["Unaffected / retained", "Regulated / held", "Delayed",
                      "Diverted", "Short-terminated", "Cancelled", "Other"]:
        details = assessment.impact_summary.get(category, {})
        cat_data.append([
            _cell(category, "cell", st),
            _cell(details.get("count", 0), "cell_m", st),
            _cell(", ".join(details.get("train_numbers", [])) or "—", "cell_m", st),
            _cell(details.get("notes", "No records in this category"), "cell", st),
        ])
    cat_tbl = Table(cat_data, colWidths=cat_col_w)
    cat_tbl.setStyle(_tbl_style(header_bg=_DARK))
    story.append(cat_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 7. Decision & conditions (Section 8 of DOCX) ──────────────────────────
    story.append(Paragraph("SECTION 6 — INSPECTOR DECISION &amp; CONDITIONS", st["section"]))
    dec_status = dec.get("decision", "Pending human inspector decision").replace("_", " ")
    dec_reason = dec.get("reason_or_conditions", "Pending human inspector decision")
    dec_inspector = dec.get("inspector", "Pending human sign-off")

    decision_options = [
        "APPROVED",
        "APPROVED WITH CONDITIONS",
        "RETURNED FOR REVISION",
        "REJECTED",
    ]
    dec_data = [
        [_cell("Decision Option", "cell_b", st), _cell("Selected", "cell_b", st)],
    ]
    for opt in decision_options:
        selected = "☒" if dec_status.upper() == opt else "☐"
        dec_data.append([_cell(opt, "cell", st), _cell(selected, "cell_m", st)])

    dec_tbl = Table(dec_data, colWidths=[W * 0.75, W * 0.25])
    dec_tbl.setStyle(_tbl_style(header_bg=_NAVY))
    story.append(dec_tbl)
    story.append(Spacer(1, 3 * mm))

    cond_data = [
        [_cell("Decision Reason / Conditions", "cell_b", st)],
        [_cell(dec_reason, "cell", st)],
    ]
    cond_tbl = Table(cond_data, colWidths=[W])
    cond_tbl.setStyle(TableStyle([
        ("BOX",           (0, 0), (-1, -1), 0.8, _AMBER),
        ("BACKGROUND",    (0, 0), (-1, 0), colors.HexColor("#fffbee")),
        ("FONTSIZE",      (0, 0), (-1, -1), 7),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING",   (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
    ]))
    story.append(cond_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 8. Sign-off ────────────────────────────────────────────────────────────
    sign_off_data = [[
        _cell(f"[ELECTRONICALLY RECORDED]\n\n{dec_inspector}\nApproving Authority", "cell_m", st),
        _cell("[ELECTRONICALLY RECORDED]\n\nSr. DEN / Co-ordination\nP.Way Engineering", "cell_m", st),
        _cell("[ELECTRONICALLY RECORDED]\n\nSr. DOM / Co-ordination\nOperating Branch", "cell_m", st),
    ]]
    sign_tbl = Table(sign_off_data, colWidths=[W / 3] * 3)
    sign_tbl.setStyle(TableStyle([
        ("BOX",           (0, 0), (-1, -1), 0.6, _MGREY),
        ("INNERGRID",     (0, 0), (-1, -1), 0.4, _MGREY),
        ("BACKGROUND",    (0, 0), (-1, -1), _LGREY),
        ("FONTSIZE",      (0, 0), (-1, -1), 7),
        ("TOPPADDING",    (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("ALIGN",         (0, 0), (-1, -1), "CENTER"),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=_DARK))
    story.append(Spacer(1, 3 * mm))
    story.append(sign_tbl)
    story.append(Spacer(1, 3 * mm))

    # ── 9. Audit trail (Section 11 of DOCX) ───────────────────────────────────
    story.append(Paragraph("SECTION 7 — AUDIT TRAIL", st["section"]))
    audit_cols = ["Date/Time", "Actor", "Action", "Change", "Reason"]
    audit_col_w = [W*0.15, W*0.18, W*0.12, W*0.30, W*0.25]
    audit_data = [_hdr_row(audit_cols, st)[0]]
    audit_data.append([
        _cell(assess_dt, "cell_m", st),
        _cell(req.prepared_by, "cell", st),
        _cell("ASSESS", "cell_m", st),
        _cell("Affected trains and train cost calculated", "cell", st),
        _cell("System assessment snapshot", "cell", st),
    ])
    if approved:
        audit_data.append([
            _cell(decision_datetime, "cell_m", st),
            _cell(dec.get("inspector", "—"), "cell", st),
            _cell(dec.get("decision", "—"), "cell_m", st),
            _cell(dec.get("reason_or_conditions", "—"), "cell", st),
            _cell("Human decision recorded", "cell", st),
        ])
    else:
        audit_data.append([
            _cell("Pending", "cell_m", st),
            _cell("Human Inspector", "cell", st),
            _cell("DECISION", "cell_m", st),
            _cell("Pending", "cell", st),
            _cell("Human decision required", "cell", st),
        ])
    audit_tbl = Table(audit_data, colWidths=audit_col_w)
    audit_tbl.setStyle(_tbl_style(header_bg=_DARK))
    story.append(audit_tbl)
    story.append(Spacer(1, 4 * mm))

    # ── 10. Distribution footer ────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=_MGREY))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        "Distribution: Chief Controller (SCR), Power Controller (TPC), TLC, "
        "All Station Masters concerned, SSE/P.Way, SSE/Signal, SSE/OHE. "
        f"| Block Ref: {req.block_id} | Rev {assessment.revision_no} | "
        f"Generated by RailFlow AI Block Planner · Google OR-Tools CP-SAT",
        st["footer"],
    ))

    # ── Page header / footer via canvas ───────────────────────────────────────
    def on_page(canvas, doc):
        canvas.saveState()
        # Header right
        canvas.setFont("Helvetica", 6)
        canvas.setFillColor(_GREY)
        canvas.drawRightString(
            A4[0] - 18 * mm, A4[1] - 10 * mm,
            f"BLOCK APPROVAL | {req.block_id} | REV {assessment.revision_no}",
        )
        # Footer centre
        footer_txt = (
            f"{req.block_id} | {assessment.status.replace('_', ' ')} by {dec.get('inspector', 'Inspector')} | {decision_datetime}"
            if approved else
            f"{req.block_id} | Generated {assess_dt} | Human approval required"
        )
        canvas.drawCentredString(A4[0] / 2, 10 * mm, footer_txt)
        canvas.restoreState()

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()
