# -*- coding: utf-8 -*-
"""
Factory v3 — Supplier Payment PDF (جديد)
==========================================
طباعة سداد مورد

Author: Factory v3 Team
Date: 2026-10-23
Version: 3.0
"""
import os
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from core.db import get_conn

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    HAS_ARABIC_LIB = True
except ImportError:
    HAS_ARABIC_LIB = False


def ar(text):
    if not text:
        return ""
    text = str(text)
    if HAS_ARABIC_LIB:
        try:
            return get_display(arabic_reshaper.reshape(text))
        except Exception:
            return text
    return text


_FONT_NAME = "Helvetica"


def _register_font():
    global _FONT_NAME
    candidates = [
        ("C:\\Windows\\Fonts\\arial.ttf", "ArabicFont"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuFont"),
        (os.path.join("assets", "fonts", "Amiri-Regular.ttf"), "AmiriLocal"),
    ]
    for path, name in candidates:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont(name, path))
                _FONT_NAME = name
                return name
            except Exception:
                continue
    return "Helvetica"


def _get_pdf_dir():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    d = os.path.join(base, "temp")
    os.makedirs(d, exist_ok=True)
    return d


def print_supplier_payment_pdf(payment_id):
    """يبني PDF لسداد المورد"""
    font = _register_font()
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT sp.*, p.name AS sup_name, p.phone AS sup_phone,
               pi.invoice_no AS invoice_no,
               c.name AS comp_name, c.tax_number AS comp_tax,
               b.name AS bank_name
        FROM supplier_payments sp
        LEFT JOIN partners p ON sp.partner_id = p.id
        LEFT JOIN purchase_invoices pi ON sp.invoice_id = pi.id
        LEFT JOIN companies c ON sp.company_id = c.id
        LEFT JOIN banks b ON sp.bank_id = b.id
        WHERE sp.id=?
    """, (payment_id,))
    p = cur.fetchone()
    if not p:
        conn.close()
        return None
    conn.close()

    pdf_dir = _get_pdf_dir()
    pdf_path = os.path.join(
        pdf_dir,
        f"supplier_payment_{payment_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
    )

    doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                            rightMargin=15 * mm, leftMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm)
    elements = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle("Title", parent=styles["Heading1"], fontName=font, fontSize=16, alignment=1)
    normal_style = ParagraphStyle("Normal", parent=styles["Normal"], fontName=font, fontSize=10, alignment=2)

    elements.append(Paragraph(ar(f"شركة {p['comp_name'] or ''}"), title_style))
    elements.append(Paragraph(ar("سداد مورد"), title_style))
    elements.append(Spacer(1, 15))

    info_data = [
        [ar("رقم السداد:"), ar(p["payment_no"]), ar("التاريخ:"), ar(p["payment_date"])],
        [ar("المورد:"), ar(p["sup_name"] or "-"), ar("الهاتف:"), ar(p["sup_phone"] or "-")],
        [ar("الفاتورة المرتبطة:"), ar(p["invoice_no"] or "-"), ar("طريقة السداد:"), ar(p["payment_method"] or "-")],
        [ar("البنك/الخزينة:"), ar(p["bank_name"] or "-"), ar("المرجع:"), ar(p["reference_no"] or "-")],
    ]
    info_table = Table(info_data, colWidths=[40 * mm, 55 * mm, 40 * mm, 45 * mm])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f7")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eef2f7")),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 15))

    amount = float(p["amount"] or 0)
    currency = p["currency"] or "EGP"
    amount_data = [
        [ar("المبلغ المسدد:"), f"{amount:,.2f} {currency}"],
    ]
    amount_table = Table(amount_data, colWidths=[60 * mm, 50 * mm])
    amount_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 14),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e8f5e9")),
        ("BOX", (0, 0), (-1, -1), 2, colors.green),
    ]))
    wrapper = Table([[amount_table]], colWidths=[190 * mm])
    wrapper.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    elements.append(wrapper)
    elements.append(Spacer(1, 20))

    sig_data = [[ar("المحاسب"), ar("المستلم"), ar("المدير")],
                [ar("_______________"), ar("_______________"), ar("_______________")]]
    sig_table = Table(sig_data, colWidths=[60 * mm, 60 * mm, 60 * mm])
    sig_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 1), (-1, 1), 20),
    ]))
    elements.append(sig_table)

    doc.build(elements)
    return pdf_path