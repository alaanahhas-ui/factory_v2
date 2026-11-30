# -*- coding: utf-8 -*-
"""معاينة ترويسة كـ PDF — تطبق خيارات التصميم"""
import os
import tempfile
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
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


def _logo_dimensions(size_choice):
    """يرجع (max_w, max_h) حسب الحجم المختار"""
    return {
        "small": (200, 40),
        "medium": (300, 70),
        "large": (450, 120),
    }.get(size_choice, (300, 70))


def _alignment(align_choice):
    return {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT}.get(align_choice, TA_CENTER)


def _sig_spacing(spacing_choice):
    return {"small": 30, "normal": 50, "large": 80}.get(spacing_choice, 50)


def _add_header(elements, lh):
    """يضيف الترويسة العلوية مع التصميم"""
    if not lh.get("header_image") or not os.path.exists(lh["header_image"]):
        return
    try:
        from PIL import Image
        img = Image.open(lh["header_image"])
        iw, ih = img.size
        max_w, max_h = _logo_dimensions(lh.get("header_logo_size"))
        ratio = min(max_w / iw, max_h / ih)
        w = iw * ratio
        h = ih * ratio
        rl_img = RLImage(lh["header_image"], width=w, height=h)
        # نطبق المحاذاة عبر wrap في table بعمود واحد
        align = lh.get("header_alignment", "center")
        if align == "right":
            # نضيف صورة إلى اليمين
            tbl = Table([[rl_img]], colWidths=[w + 20])
            tbl.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ]))
            elements.append(tbl)
        elif align == "left":
            tbl = Table([[rl_img]], colWidths=[w + 20])
            tbl.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ]))
            elements.append(tbl)
        else:
            elements.append(rl_img)
        elements.append(Spacer(1, 10))
    except Exception:
        pass


def _add_footer_text(elements, lh):
    """نص الترويسة السفلية"""
    txt = lh.get("footer_text")
    if not txt:
        return
    size = int(lh.get("footer_text_size") or 9)
    align = lh.get("footer_text_alignment", "center")
    styles = getSampleStyleSheet()
    st = ParagraphStyle(
        'FT', parent=styles['Normal'], fontName='ArabicFont',
        fontSize=size, alignment=_alignment(align), spaceAfter=4
    )
    elements.append(Paragraph(ar(txt), st))


def generate_letterhead_preview(letterhead_id):
    """ينشئ PDF معاينة للترويسة"""
    if not font_registered:
        raise Exception("لا يوجد خط عربي.")

    from core.db import get_conn
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT * FROM company_letterheads WHERE id=?", (letterhead_id,))
    lh = cur.fetchone()
    if not lh:
        conn.close()
        raise Exception("الترويسة غير موجودة")
    lh = dict(lh)
    conn.close()

    try:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(tempfile.gettempdir(), f"letterhead_preview_{letterhead_id}_{ts}.pdf")

        doc = SimpleDocTemplate(
            path, pagesize=A4,
            rightMargin=25, leftMargin=25, topMargin=15, bottomMargin=15
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'T', parent=styles['Heading1'], fontName='ArabicFont',
            fontSize=14, alignment=1, spaceAfter=6
        )
        info_style = ParagraphStyle(
            'I', parent=styles['Normal'], fontName='ArabicFont',
            fontSize=10, alignment=1, spaceAfter=4
        )

        elements = []

        # الترويسة العلوية
        _add_header(elements, lh)

        # محتوى تجريبي
        elements.append(Paragraph(ar("=== محتوى تجريبي (فاتورة) ==="), title_style))
        elements.append(Spacer(1, 6))

        sample_data = [
            [ar("#"), ar("الصنف"), ar("الكمية"), ar("السعر"), ar("الإجمالي")],
            [ar("1"), ar("منتج تجريبي 1"), ar("2"), ar("100"), ar("200")],
            [ar("2"), ar("منتج تجريبي 2"), ar("3"), ar("150"), ar("450")],
            [ar("3"), ar("منتج تجريبي 3"), ar("1"), ar("300"), ar("300")],
            ["", ar("الإجمالي"), "", "", ar("950")],
        ]
        sample_table = Table(sample_data, colWidths=[40, 220, 70, 80, 90])
        sample_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#f0f0f0")),
        ]))
        elements.append(sample_table)
        elements.append(Spacer(1, 15))
        elements.append(Paragraph(ar("محتوى تجريبي لعرض شكل الترويسة."), info_style))

        # التوقيعات
        sig_size = int(lh.get("signature_size") or 9)
        sig_align = _alignment(lh.get("signature_alignment", "center"))
        sig_sp = _sig_spacing(lh.get("signature_spacing", "normal"))
        elements.append(Spacer(1, sig_sp))

        sign_data = [[
            ar("أمين المخزن"), ar("المبيعات"),
            ar("الحسابات"), ar("المستلم")
        ]]
        sign_table = Table(sign_data, colWidths=[125, 125, 125, 125])
        sign_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
            ('FONTSIZE', (0, 0), (-1, -1), sig_size),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('LINEABOVE', (0, 0), (-1, 0), 0.5, colors.black),
            ('TOPPADDING', (0, 0), (-1, 0), 15),
        ]))
        elements.append(sign_table)

        # الترويسة السفلية
        if lh.get("footer_image") and os.path.exists(lh["footer_image"]):
            try:
                from PIL import Image
                img = Image.open(lh["footer_image"])
                iw, ih = img.size
                max_w = 400
                max_h = 60
                ratio = min(max_w / iw, max_h / ih)
                w = iw * ratio
                h = ih * ratio
                elements.append(Spacer(1, 20))
                elements.append(RLImage(lh["footer_image"], width=w, height=h))
            except Exception:
                pass

        # النص السفلي
        _add_footer_text(elements, lh)

        doc.build(elements)
        return path
    except Exception as e:
        raise Exception(f"فشل: {e}")
