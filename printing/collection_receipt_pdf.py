# -*- coding: utf-8 -*-
"""إيصال تحصيل رسمي"""
import os
import tempfile
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as RLImage
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import arabic_reshaper
from bidi.algorithm import get_display


font_registered = False
for fp in ["arial.ttf", "C:\\Windows\\Fonts\\arial.ttf", "C:\\Windows\\Fonts\\tahoma.ttf"]:
    try:
        pdfmetrics.registerFont(TTFont('ArabicFont', fp))
        font_registered = True
        break
    except Exception:
        continue


def ar(text):
    if not text:
        return ""
    return get_display(arabic_reshaper.reshape(str(text)))


def _get_letterhead_for_module(module_key, company_id=1):
    from core.db import get_conn
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""
        SELECT cl.* FROM company_letterheads cl
        JOIN letterhead_modules lm ON lm.letterhead_id = cl.id
        WHERE cl.company_id=? AND cl.is_active=1 AND lm.module_key=?
        ORDER BY cl.is_default DESC, cl.id ASC LIMIT 1
    """, (company_id, module_key))
    row = cur.fetchone()
    if not row:
        cur.execute("""
            SELECT * FROM company_letterheads
            WHERE company_id=? AND is_active=1
            ORDER BY is_default DESC, id ASC LIMIT 1
        """, (company_id,))
        row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def _logo_width(size_choice):
    return {"small": 200, "medium": 300, "large": 450}.get(size_choice, 300)


def _alignment(align_choice):
    return {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT}.get(align_choice, TA_CENTER)


def print_collection_receipt_pdf(collection_id):
    """إيصال تحصيل رسمي"""
    if not font_registered:
        raise Exception("لا يوجد خط عربي.")

    from core.db import get_conn
    conn = get_conn(); cur = conn.cursor()

    cur.execute("""
        SELECT c.*, cu.name as customer_name, cu.phone as customer_phone, cu.address as customer_addr
        FROM collections c
        LEFT JOIN partners cu ON c.partner_id = cu.id
        WHERE c.id = ?
    """, (collection_id,))
    col = cur.fetchone()
    if not col:
        conn.close()
        raise Exception("التحصيل غير موجود")

    invoice_no = None
    if col["invoice_id"]:
        cur.execute("SELECT invoice_no FROM sales_invoices WHERE id=?", (col["invoice_id"],))
        inv = cur.fetchone()
        if inv:
            invoice_no = inv["invoice_no"]

    conn.close()

    letterhead = _get_letterhead_for_module("collection", company_id=1)

    try:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(tempfile.gettempdir(), f"collection_{collection_id}_{ts}.pdf")

        doc = SimpleDocTemplate(
            path, pagesize=A4,
            rightMargin=25, leftMargin=25, topMargin=15, bottomMargin=15
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('Title', parent=styles['Heading1'],
                                     fontName='ArabicFont', fontSize=18,
                                     alignment=1, spaceAfter=8)
        info_style = ParagraphStyle('Info', parent=styles['Normal'],
                                    fontName='ArabicFont', fontSize=11, alignment=2)
        small_style = ParagraphStyle('Small', parent=styles['Normal'],
                                     fontName='ArabicFont', fontSize=9, alignment=1)

        elements = []

        # الترويسة
        if letterhead and letterhead.get("header_image") and os.path.exists(letterhead["header_image"]):
            try:
                from PIL import Image
                img = Image.open(letterhead["header_image"])
                iw, ih = img.size
                max_w = _logo_width(letterhead.get("header_logo_size"))
                max_h = 60
                ratio = min(max_w / iw, max_h / ih)
                elements.append(RLImage(letterhead["header_image"], width=iw*ratio, height=ih*ratio))
                elements.append(Spacer(1, 10))
            except Exception:
                pass

        elements.append(Paragraph(ar("إيصال تحصيل"), title_style))
        elements.append(Spacer(1, 6))

        # بيانات
        pay_ar = {
            "cash": "نقدي", "transfer": "تحويل بنكي", "check": "شيك",
            "visa": "فيزا", "wallet": "محفظة إلكترونية", "bank_deposit": "إيداع بنكي"
        }
        data = [
            [ar("رقم التحصيل:"), ar(col["collection_no"] or ""),
             ar("التاريخ:"), ar(col["collection_date"] or "")],
            [ar("العميل:"), ar(col["customer_name"] or ""),
             ar("الهاتف:"), ar(col["customer_phone"] or "-")],
            [ar("الفاتورة:"), ar(invoice_no or "دفعة عامة"),
             ar("طريقة التحصيل:"), ar(pay_ar.get(col["payment_type"], "-"))],
            [ar("المبلغ:"), ar(f"{col['amount'] or 0:,.2f}"),
             ar("ملاحظات:"), ar(col["notes"] or "-")],
        ]
        # RTL: عكس الأعمدة
        data_rtl = [row[::-1] for row in data]
        t = Table(data_rtl, colWidths=[150, 100, 150, 80])
        t.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor("#f0f0f0")),
            ('BACKGROUND', (2, 0), (2, -1), colors.HexColor("#f0f0f0")),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
        ]))
        elements.append(t)
        elements.append(Spacer(1, 20))

        # شيك
        if col["payment_type"] == "check" and col["check_no"]:
            elements.append(Paragraph(ar("بيانات الشيك:"), info_style))
            elements.append(Spacer(1, 4))
            ck = [
                [ar("رقم الشيك:"), ar(col["check_no"]),
                 ar("البنك:"), ar(col["check_bank"] or "-")],
                [ar("تاريخ الاستحقاق:"), ar(col["check_date"] or "-"), "", ""],
            ]
            # RTL
            ck_rtl = [row[::-1] for row in ck]
            ck_t = Table(ck_rtl, colWidths=[150, 100, 150, 80])
            ck_t.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(ck_t)
            elements.append(Spacer(1, 15))

        # تحويل
        if col["payment_type"] in ("transfer", "bank_deposit") and col["transfer_bank"]:
            elements.append(Paragraph(ar("بيانات التحويل:"), info_style))
            elements.append(Spacer(1, 4))
            tr = [
                [ar("البنك:"), ar(col["transfer_bank"]),
                 ar("رقم مرجعي:"), ar(col["transfer_ref"] or "-")],
            ]
            # RTL
            tr_rtl = [row[::-1] for row in tr]
            tr_t = Table(tr_rtl, colWidths=[150, 100, 150, 80])
            tr_t.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(tr_t)
            elements.append(Spacer(1, 15))

        # التوقيعات
        sign = [[ar("المحاسب"), ar("المستلم"), ar("العميل")]]
        sign_t = Table(sign, colWidths=[180, 180, 180])
        sign_t.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('LINEABOVE', (0, 0), (-1, 0), 0.5, colors.black),
            ('TOPPADDING', (0, 0), (-1, 0), 15),
        ]))
        elements.append(sign_t)

        # ترويسة سفلية
        if letterhead and letterhead.get("footer_text"):
            elements.append(Spacer(1, 20))
            size = int(letterhead.get("footer_text_size") or 9)
            st = ParagraphStyle('FooterInfo', parent=styles['Normal'],
                                fontName='ArabicFont', fontSize=size, alignment=1)
            elements.append(Paragraph(ar(letterhead["footer_text"]), st))

        doc.build(elements)
        return path
    except Exception as e:
        raise Exception(f"فشل: {e}")
