# -*- coding: utf-8 -*-
"""
طباعة أرصدة أول المدة — تقرير تفصيلي لكل رصيد
"""
import os
import tempfile
from datetime import datetime
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import arabic_reshaper
from bidi.algorithm import get_display


# تسجيل الخط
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


def print_opening_balances_pdf(ob_ids, title="أرصدة أول المدة"):
    """
    ينشئ PDF فيه قسمين لكل رصيد:
    - رأس: ID / السنة / التاريخ / الحالة / رقم القيد / ملاحظات
    - تفاصيل السطور: النوع / البيان / مدين / دائن / ملاحظات
    - الإجماليات
    """
    if not font_registered:
        raise Exception("لا يوجد خط عربي (Arial/Tahoma) في النظام.")

    from core.db import get_conn
    conn = get_conn()
    cur = conn.cursor()

    # نجمع البيانات لكل رصيد
    ob_data = []
    for ob_id in ob_ids:
        cur.execute("SELECT * FROM opening_balances WHERE id=?", (ob_id,))
        header = cur.fetchone()
        if not header:
            continue
        lines_rows = []
        cur.execute("""
            SELECT obl.*,
                   p.name AS partner_name,
                   p.type AS partner_type,
                   i.name AS item_name,
                   b.name AS bank_name,
                   coa.name AS account_name
            FROM opening_balance_lines obl
            LEFT JOIN partners p ON obl.partner_id = p.id
            LEFT JOIN items i ON obl.item_id = i.id
            LEFT JOIN banks b ON obl.bank_id = b.id
            LEFT JOIN chart_of_accounts coa ON obl.account_id = coa.id
            WHERE obl.opening_balance_id=?
        """, (ob_id,))
        total_d = 0
        total_c = 0
        for l in cur.fetchall():
            # نحدد النوع والبيان
            if l["partner_id"]:
                _ptype = l["partner_type"] if "partner_type" in l.keys() else None
                if _ptype == "customer":     etype = "عميل"
                elif _ptype == "supplier":   etype = "مورد"
                elif _ptype == "both":       etype = "عميل/مورد"
                else:                        etype = "شريك"
                name = l["partner_name"] or "?"
            elif l["item_id"]:
                etype = "صنف"; name = l["item_name"] or "?"
            elif l["bank_id"]:
                etype = "بنك"; name = l["bank_name"] or "?"
            elif l["account_id"]:
                etype = "حساب"; name = l["account_name"] or "?"
            else:
                etype = "?"; name = "?"
            d = float(l["debit"] or 0)
            c_val = float(l["credit"] or 0)
            total_d += d
            total_c += c_val
            lines_rows.append([etype, name, d, c_val,
                               (l["notes"] if "notes" in l.keys() else "") or ""])
        ob_data.append({
            "header": dict(header),
            "lines": lines_rows,
            "total_d": total_d,
            "total_c": total_c,
        })

    conn.close()

    # نبني PDF
    try:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(tempfile.gettempdir(), f"opening_balances_{ts}.pdf")

        doc = SimpleDocTemplate(
            path, pagesize=landscape(A4),
            rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'TitleStyle', parent=styles['Heading1'],
            fontName='ArabicFont', fontSize=18, alignment=1, spaceAfter=15
        )
        sub_style = ParagraphStyle(
            'SubStyle', parent=styles['Heading2'],
            fontName='ArabicFont', fontSize=13, alignment=1, spaceAfter=8, spaceBefore=8
        )
        info_style = ParagraphStyle(
            'InfoStyle', parent=styles['Normal'],
            fontName='ArabicFont', fontSize=10, alignment=1
        )

        elements = [Paragraph(ar(title), title_style), Spacer(1, 10)]

        if not ob_data:
            elements.append(Paragraph(ar("لا توجد سجلات للطباعة"), info_style))
        else:
            for idx, ob in enumerate(ob_data):
                h = ob["header"]
                status_ar = {"draft": "مسودة", "posted": "مرحّل"}.get(
                    h.get("status", ""), h.get("status", "")
                )

                # رأس الرصيد
                header_info = (
                    f"السنة: {h.get('fiscal_year', '')}    |    "
                    f"التاريخ: {h.get('balance_date', '')}    |    "
                    f"الحالة: {status_ar}    |    "
                    f"رقم القيد: {h.get('journal_entry_id') or '-'}"
                )
                elements.append(Paragraph(
                    ar(f"رصيد رقم {h.get('id', '')}"), sub_style
                ))
                elements.append(Paragraph(ar(header_info), info_style))
                if h.get("notes"):
                    elements.append(Paragraph(ar(f"ملاحظات: {h.get('notes')}"), info_style))
                elements.append(Spacer(1, 8))

                # جدول السطور
                data = [[
                    ar("#"), ar("النوع"), ar("البيان"),
                    ar("مدين"), ar("دائن"), ar("ملاحظات")
                ]]
                for i, row in enumerate(ob["lines"], 1):
                    data.append([
                        ar(str(i)),
                        ar(row[0]),
                        ar(row[1]),
                        ar(f"{row[2]:,.2f}"),
                        ar(f"{row[3]:,.2f}"),
                        ar(row[4]),
                    ])
                # صف الإجمالي
                data.append([
                    "", ar("الإجمالي"), "",
                    ar(f"{ob['total_d']:,.2f}"),
                    ar(f"{ob['total_c']:,.2f}"),
                    "",
                ])

                t = Table(data, colWidths=[35, 80, 200, 100, 100, 200])
                t.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
                    ('FONTSIZE', (0, 0), (-1, -1), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                    ('TOPPADDING', (0, 0), (-1, 0), 8),
                    ('BACKGROUND', (0, 1), (-1, -2), colors.beige),
                    ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#e8e8e8")),
                    ('FONTNAME', (0, -1), (-1, -1), 'ArabicFont'),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ]))
                elements.append(t)

                if idx < len(ob_data) - 1:
                    elements.append(PageBreak())

        doc.build(elements)
        return path
    except Exception as e:
        raise Exception(f"فشل إنشاء PDF: {e}")
