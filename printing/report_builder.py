# -*- coding: utf-8 -*-
"""
Factory v3 — Report Builder (JSON to PDF)
يقرأ ملف التصميم (JSON) ويحوله إلى PDF باستخدام ReportLab
"""
import json
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os

# محاولة تحميل خط عربي (يجب أن يكون موجوداً في مجلد assets/fonts)
FONT_PATH = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "arial.ttf")
FONT_NAME = "Helvetica"
if os.path.exists(FONT_PATH):
    pdfmetrics.registerFont(TTFont('ArabicFont', FONT_PATH))
    FONT_NAME = "ArabicFont"

def generate_pdf_from_json(template_path, data_dict, output_pdf_path):
    """
    template_path: مسار ملف التصميم JSON
    data_dict: بيانات متغيرة (مثل {invoice_no: "SINV-001", customer: "أحمد"})
    """
    with open(template_path, "r", encoding="utf-8") as f:
        layout = json.load(f)

    c = canvas.Canvas(output_pdf_path, pagesize=A4)
    width, height = A4

    # ReportLab Y يبدأ من الأسفل، بينما الواجهة تبدأ من الأعلى
    def rl_y(tk_y, el_height=0):
        return height - tk_y - el_height

    for el in layout.get("elements", []):
        el_type = el.get("type")
        x = el.get("x", 0)
        y = el.get("y", 0)
        w = el.get("width", 100)
        h = el.get("height", 20)

        if el_type == "text":
            text = el.get("text", "")
            # استبدال المتغيرات (مثال: {invoice_no})
            for key, val in data_dict.items():
                text = text.replace(f"{{{key}}}", str(val))
            
            c.setFont(FONT_NAME, el.get("font_size", 12))
            c.drawString(x, rl_y(y, el.get("font_size", 12)), text)

        elif el_type == "line":
            c.setStrokeColorRGB(0, 0, 0)
            c.line(x, rl_y(y), x + w, rl_y(y + h))

        elif el_type == "image":
            img_path = el.get("src", "")
            if img_path and os.path.exists(img_path):
                c.drawImage(img_path, x, rl_y(y, h), width=w, height=h, preserveAspectRatio=True, mask='auto')

        elif el_type == "table":
            # جدول مبسط (للعرض فقط حالياً، يمكن تطويره لقراءة ديناميكية)
            cols = el.get("columns", [])
            col_widths = el.get("col_widths", [])
            col_x = x
            c.setFont(FONT_NAME, 10)
            for i, col in enumerate(cols):
                c.drawString(col_x + 2, rl_y(y, 10), col)
                col_x += col_widths[i] if i < len(col_widths) else 50

    c.save()
    return output_pdf_path