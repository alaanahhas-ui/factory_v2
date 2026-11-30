# -*- coding: utf-8 -*-
"""Factory v3 — Printing Base Helpers (Fixed Arabic)"""
import os
import tempfile
from datetime import datetime
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image as RLImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import arabic_reshaper
from bidi.algorithm import get_display

# --- الثوابت اللي كانت ناقصة ---
DEFAULT_FONT = "ArabicFont"
FONT_PATHS = ["arial.ttf", "C:\\Windows\\Fonts\\arial.ttf", "C:\\Windows\\Fonts\\tahoma.ttf"]
DEFAULT_MARGINS = {"left": 25, "right": 25, "top": 15, "bottom": 15}

COLOR_PRIMARY = colors.HexColor("#1f4e79")
COLOR_HEADER_BG = colors.HexColor("#1f4e79")
COLOR_HEADER_FG = colors.whitesmoke
COLOR_ROW_ALT = colors.HexColor("#f8f9fa")
COLOR_TOTAL = colors.HexColor("#e8f4f8")
COLOR_GRID = colors.black

_font_registered = False

def register_arabic_font():
    global _font_registered
    if _font_registered: return True
    for fp in FONT_PATHS:
        try:
            pdfmetrics.registerFont(TTFont(DEFAULT_FONT, fp))
            _font_registered = True
            return True
        except Exception: continue
    return False

def ar(text):
    if not text: return ""
    try: return get_display(arabic_reshaper.reshape(str(text)))
    except Exception: return str(text)

def format_currency(amount, currency="EGP", decimals=2):
    try: amount = float(amount or 0)
    except: amount = 0.0
    return f"{amount:,.{decimals}f} {currency}"

def format_number(value, decimals=2):
    try: value = float(value or 0)
    except: value = 0.0
    return f"{value:,.{decimals}f}"

def format_date(date_str, fmt="%Y-%m-%d"):
    if not date_str: return ""
    try:
        dt = datetime.strptime(str(date_str)[:10], "%Y-%m-%d")
        return dt.strftime(fmt)
    except: return str(date_str)

# _DELEGATE_TO_PDF_BASE: get_letterhead delegates to pdf_base (single source of truth)
def get_letterhead(module_key, company_id=1):
    try:
        from printing.pdf_base import get_letterhead as _pb_get_letterhead
        from core.db import get_conn
        conn = get_conn()
        try:
            return _pb_get_letterhead(company_id, module_key, conn)
        finally:
            conn.close()
    except Exception as _e_lh:
        print(f"[base.get_letterhead] delegation failed: {_e_lh}")
        return None

def get_styles():
    register_arabic_font()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("Title", parent=base["Heading1"], fontName=DEFAULT_FONT, fontSize=18, alignment=TA_CENTER, spaceAfter=10),
        "subtitle": ParagraphStyle("Subtitle", parent=base["Heading2"], fontName=DEFAULT_FONT, fontSize=14, alignment=TA_CENTER, spaceAfter=6),
        "normal": ParagraphStyle("Normal", parent=base["Normal"], fontName=DEFAULT_FONT, fontSize=10, alignment=TA_RIGHT),
        "normal_center": ParagraphStyle("NormalCenter", parent=base["Normal"], fontName=DEFAULT_FONT, fontSize=10, alignment=TA_CENTER),
        "small": ParagraphStyle("Small", parent=base["Normal"], fontName=DEFAULT_FONT, fontSize=8, alignment=TA_CENTER),
        "info": ParagraphStyle("Info", parent=base["Normal"], fontName=DEFAULT_FONT, fontSize=9, alignment=TA_RIGHT),
        "footer": ParagraphStyle("Footer", parent=base["Normal"], fontName=DEFAULT_FONT, fontSize=9, alignment=TA_CENTER),
    }

def create_document(output_path, orientation="portrait"):
    pagesize = A4 if orientation == "portrait" else landscape(A4)
    return SimpleDocTemplate(output_path, pagesize=pagesize, leftMargin=DEFAULT_MARGINS["left"], rightMargin=DEFAULT_MARGINS["right"], topMargin=DEFAULT_MARGINS["top"], bottomMargin=DEFAULT_MARGINS["bottom"])

def generate_temp_path(prefix="doc"):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return os.path.join(tempfile.gettempdir(), f"{prefix}_{ts}.pdf")

def _logo_dimensions(size_choice):
    return {"small": (200, 40), "medium": (300, 70), "large": (450, 120)}.get(size_choice, (300, 70))

def add_header(elements, letterhead):
    if not letterhead or not letterhead.get("header_image"): return
    hp = letterhead["header_image"]
    if not os.path.exists(hp): return
    try:
        from PIL import Image
        img = Image.open(hp); iw, ih = img.size
        max_w, max_h = _logo_dimensions(letterhead.get("header_logo_size"))
        ratio = min(max_w / iw, max_h / ih)
        w, h = iw * ratio, ih * ratio
        rl_img = RLImage(hp, width=w, height=h)
        align = letterhead.get("header_alignment", "center")
        if align in ("right", "left"):
            tbl = Table([[rl_img]], colWidths=[w + 20])
            tbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "RIGHT" if align == "right" else "LEFT")]))
            elements.append(tbl)
        else: elements.append(rl_img)
        elements.append(Spacer(1, 12))
    except Exception: pass

def add_footer(elements, letterhead, styles=None):
    if not letterhead: return
    if styles is None: styles = get_styles()
    elements.append(Spacer(1, 20))
    if letterhead.get("footer_image"):
        fp = letterhead["footer_image"]
        if os.path.exists(fp):
            try:
                from PIL import Image
                img = Image.open(fp); iw, ih = img.size
                ratio = min(400 / iw, 60 / ih)
                w, h = iw * ratio, ih * ratio
                elements.append(RLImage(fp, width=w, height=h))
                elements.append(Spacer(1, 8))
            except Exception: pass
    if letterhead.get("footer_text"):
        size = int(letterhead.get("footer_text_size") or 9)
        align_map = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT}
        align = align_map.get(letterhead.get("footer_text_alignment", "center"), TA_CENTER)
        st = ParagraphStyle("FooterCustom", parent=styles["footer"], fontSize=size, alignment=align)
        elements.append(Paragraph(ar(letterhead["footer_text"]), st))

def add_signatures(elements, letterhead, signatures=None, styles=None):
    if signatures is None: signatures = ["أمين المخزن", "المبيعات", "الحسابات", "المستلم"]
    if styles is None: styles = get_styles()
    sig_size = int((letterhead or {}).get("signature_size") or 9)
    spacing = 50
    elements.append(Spacer(1, spacing))
    sig_data = [[ar(s) for s in signatures]]
    n = len(signatures)
    col_width = 500 / n if n > 0 else 100
    sig_table = Table(sig_data, colWidths=[col_width] * n)
    sig_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), DEFAULT_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), sig_size),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("LINEABOVE", (0, 0), (-1, 0), 0.5, colors.black),
        ("TOPPADDING", (0, 0), (-1, 0), 15),
    ]))
    elements.append(sig_table)

def build_info_table(rows, col_widths=None, styles=None):
    if styles is None: styles = get_styles()
    data = [[ar(c) if isinstance(c, str) else c for c in row] for row in rows]
    if col_widths is None:
        n = len(data[0]) if data else 2
        col_widths = [500 / n] * n
    tbl = Table(data, colWidths=col_widths)
    tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), DEFAULT_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    return tbl

def build_items_table(headers, rows, col_widths=None, styles=None):
    if styles is None: styles = get_styles()
    data = [[ar(h) for h in headers]] + [[ar(c) if isinstance(c, str) else c for c in row] for row in rows]
    if col_widths is None:
        n = len(headers)
        col_widths = [500 / n] * n
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_HEADER_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), COLOR_HEADER_FG),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, -1), DEFAULT_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, COLOR_GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0: style.append(("BACKGROUND", (0, i), (-1, i), COLOR_ROW_ALT))
    tbl.setStyle(TableStyle(style))
    return tbl

def build_totals_table(rows, col_widths=None, styles=None, align="LEFT"):
    if styles is None: styles = get_styles()
    data = [[ar(c) if isinstance(c, str) else c for c in row] for row in rows]
    if col_widths is None: col_widths = [200, 150]
    tbl = Table(data, colWidths=col_widths, hAlign=align)
    tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), DEFAULT_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, -1), (-1, -1), COLOR_TOTAL),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tbl