# -*- coding: utf-8 -*-
"""
Factory v3 — Purchase Return PDF (جديد)
=========================================
طباعة مرتجع مشتريات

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


def print_purchase_return_pdf(return_id):
    """يبني PDF لمرتجع مشتريات"""
    font = _register_font()
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT pr.*, p.name AS sup_name, p.phone AS sup_phone,
               pi.invoice_no AS orig_invoice,
               c.name AS comp_name,
               w.name AS wh_name
        FROM purchase_returns pr
        LEFT JOIN partners p ON pr.partner_id = p.id
        LEFT JOIN purchase_invoices pi ON pr.invoice_id = pi.id
        LEFT JOIN companies c ON pr.company_id = c.id
        LEFT JOIN warehouses w ON pr.warehouse_id = w.id
        WHERE pr.id=?
    """, (return_id,))
    ret = cur.fetchone()
    if not ret:
        conn.close()
        return None

    cur.execute("""
        SELECT prl.*, i.name AS item_name, i.code AS item_code,
               u.name AS uom_name
        FROM purchase_return_lines prl
        JOIN items i ON prl.item_id = i.id
        LEFT JOIN uoms u ON prl.uom_id = u.id
        WHERE prl.return_id=?
        ORDER BY prl.line_no
    """, (return_id,))
    lines = cur.fetchall()
    conn.close()

    pdf_dir = _get_pdf_dir()
    pdf_path = os.path.join(
        pdf_dir,
        f"purchase_return_{return_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
    )

    doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                            rightMargin=15 * mm, leftMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm)
    elements = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle("Title", parent=styles["Heading1"], fontName=font, fontSize=16, alignment=1)
    normal_style = ParagraphStyle("Normal", parent=styles["Normal"], fontName=font, fontSize=10, alignment=2)

    elements.append(Paragraph(ar(f"شركة {ret['comp_name'] or ''}"), title_style))
    elements.append(Paragraph(ar("مرتجع مشتريات"), title_style))
    elements.append(Spacer(1, 10))

    info_data = [
        [ar("رقم المرتجع:"), ar(ret["return_no"]), ar("التاريخ:"), ar(ret["return_date"])],
        [ar("المورد:"), ar(ret["sup_name"] or "-"), ar("الفاتورة الأصلية:"), ar(ret["orig_invoice"] or "-")],
        [ar("المخزن:"), ar(ret["wh_name"] or "-"), ar("سبب الإرجاع:"), ar(ret["return_reason"] or "-")],
    ]
    info_table = Table(info_data, colWidths=[40 * mm, 55 * mm, 40 * mm, 45 * mm])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f7")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eef2f7")),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 12))

    table_data = [[
        ar("#"), ar("الكود"), ar("الصنف"), ar("الكمية"),
        ar("الوحدة"), ar("السعر"), ar("الإجمالي"),
    ]]
    for idx, l in enumerate(lines, 1):
        table_data.append([
            str(idx),
            ar(l["item_code"] or ""),
            ar(l["item_name"] or ""),
            f"{float(l['quantity'] or 0):,.2f}",
            ar(l["uom_name"] or "-"),
            f"{float(l['unit_price'] or 0):,.2f}",
            f"{float(l['total_amount'] or 0):,.2f}",
        ])

    items_table = Table(
        table_data,
        colWidths=[10 * mm, 25 * mm, 60 * mm, 25 * mm, 20 * mm, 25 * mm, 25 * mm],
        repeatRows=1,
    )
    items_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f9fc")]),
    ]))
    elements.append(items_table)
    elements.append(Spacer(1, 12))

    untaxed = float(ret["untaxed_amount"] or 0)
    discount = float(ret["discount_amount"] or 0)
    tax = float(ret["tax_amount"] or 0)
    net = float(ret["net_amount"] or 0)

    totals_data = [
        [ar("الإجمالي قبل الضريبة:"), f"{untaxed:,.2f}"],
        [ar("الخصم:"), f"{discount:,.2f}"],
        [ar("الضرائب:"), f"{tax:,.2f}"],
        [ar("الصافي:"), f"{net:,.2f}"],
    ]
    totals_table = Table(totals_data, colWidths=[50 * mm, 35 * mm])
    totals_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, 0), 1, colors.black),
        ("LINEBELOW", (0, 3), (-1, 3), 1, colors.black),
        ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#fdecea")),
    ]))
    wrapper = Table([[totals_table]], colWidths=[190 * mm])
    wrapper.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "LEFT")]))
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