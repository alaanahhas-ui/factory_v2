# -*- coding: utf-8 -*-
"""
تقرير كشف حساب موردين تفصيلي
- رصيد أول المدة (من opening_balance_lines)
- إجمالي المشتريات (من purchase_invoices)
- إجمالي المدفوعات (من supplier_payments)
- المديونية المستحقة (المشتريات + رصيد أول المدة - المدفوعات)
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


def _get_supplier_data(supplier_id):
    """يجيب كل بيانات المورد + الملخص المالي"""
    from core.db import get_conn
    conn = get_conn(); cur = conn.cursor()

    # بيانات المورد
    cur.execute("SELECT * FROM partners WHERE id=? AND type IN ('supplier', 'both')", (supplier_id,))
    supplier = cur.fetchone()
    if not supplier:
        conn.close(); return None

    # رصيد أول المدة (مدين = الشركة مدينة للمورد، يعني موجب)
    cur.execute("""
        SELECT COALESCE(SUM(obl.credit - obl.debit), 0) AS balance
        FROM opening_balance_lines obl
        JOIN opening_balances ob ON obl.opening_balance_id = ob.id
        WHERE obl.partner_id = ? AND ob.status = 'posted'
    """, (supplier_id,))
    ob_balance = cur.fetchone()["balance"] or 0

    # إجمالي المشتريات
    cur.execute("""
        SELECT COALESCE(SUM(total_amount), 0) AS total
        FROM purchase_invoices
        WHERE partner_id = ? AND status != 'cancelled' AND is_deleted = 0
    """, (supplier_id,))
    purchases = cur.fetchone()["total"] or 0

    # إجمالي المدفوعات
    cur.execute("""
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM supplier_payments
        WHERE partner_id = ? AND status != 'cancelled' AND is_deleted = 0
    """, (supplier_id,))
    payments = cur.fetchone()["total"] or 0

    conn.close()

    # المديونية = رصيد أول المدة + المشتريات - المدفوعات
    # (لو موجب → الشركة مدينة للمورد)
    total_due = float(ob_balance) + float(purchases) - float(payments)

    return {
        "supplier": dict(supplier),
        "opening_balance": float(ob_balance),
        "purchases": float(purchases),
        "payments": float(payments),
        "total_due": total_due,
    }


def print_suppliers_report_pdf(supplier_ids, title="كشف حساب موردين تفصيلي"):
    """ينشئ PDF تفصيلي لكل مورد"""
    if not font_registered:
        raise Exception("لا يوجد خط عربي (Arial/Tahoma).")

    all_data = []
    for sid in supplier_ids:
        data = _get_supplier_data(sid)
        if data:
            all_data.append(data)

    try:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(tempfile.gettempdir(), f"suppliers_report_{ts}.pdf")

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
            fontName='ArabicFont', fontSize=13, alignment=1, spaceAfter=8
        )
        info_style = ParagraphStyle(
            'InfoStyle', parent=styles['Normal'],
            fontName='ArabicFont', fontSize=10, alignment=1, spaceAfter=4
        )

        elements = [Paragraph(ar(title), title_style), Spacer(1, 10)]

        if not all_data:
            elements.append(Paragraph(ar("لا توجد سجلات"), info_style))
        else:
            for idx, data in enumerate(all_data):
                s = data["supplier"]

                # عنوان المورد
                elements.append(Paragraph(ar(f"المورد: {s.get('name', '')}"), sub_style))
                info = (
                    f"الكود: {s.get('code', '')}    |    "
                    f"الهاتف: {s.get('phone', '') or '-'}    |    "
                    f"المسئول: {s.get('contact_person', '') or '-'}    |    "
                    f"الرقم الضريبي: {s.get('tax_number', '') or '-'}"
                )
                elements.append(Paragraph(ar(info), info_style))
                elements.append(Spacer(1, 6))

                # جدول الملخص المالي
                summary_data = [
                    [ar("رصيد أول المدة"), ar("إجمالي المشتريات"),
                     ar("إجمالي المدفوعات"), ar("المديونية المستحقة")],
                    [
                        ar(f"{data['opening_balance']:,.2f}"),
                        ar(f"{data['purchases']:,.2f}"),
                        ar(f"{data['payments']:,.2f}"),
                        ar(f"{data['total_due']:,.2f}"),
                    ]
                ]
                summary_table = Table(summary_data, colWidths=[150, 150, 150, 180])
                summary_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, -1), 'ArabicFont'),
                    ('FONTSIZE', (0, 0), (-1, -1), 11),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                    ('TOPPADDING', (0, 0), (-1, 0), 10),
                    ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor("#f0f8ff")),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    # تمييز خانة المديونية
                    ('BACKGROUND', (3, 1), (3, 1), colors.HexColor("#fff3cd")),
                    ('FONTNAME', (3, 1), (3, 1), 'ArabicFont'),
                ]))
                elements.append(summary_table)

                # ملاحظات
                if s.get("notes"):
                    elements.append(Spacer(1, 6))
                    elements.append(Paragraph(ar(f"ملاحظات: {s['notes']}"), info_style))

                if idx < len(all_data) - 1:
                    elements.append(PageBreak())

        doc.build(elements)
        return path
    except Exception as e:
        raise Exception(f"فشل إنشاء PDF: {e}")
