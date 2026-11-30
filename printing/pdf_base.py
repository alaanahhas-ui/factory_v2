# -*- coding: utf-8 -*-
import os
import tempfile
from datetime import datetime

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, PageBreak
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    HAS_BIDI = True
except ImportError:
    HAS_BIDI = False

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Font resolution: try multiple locations (works on Windows / Linux / Mac) ──
_FONT_CANDIDATES = [
    os.path.join(BASE_DIR, "assets", "fonts", "arial.ttf"),
    os.path.join(BASE_DIR, "assets", "fonts", "Amiri-Regular.ttf"),
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\tahoma.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]

_FONT_BOLD_CANDIDATES = [
    os.path.join(BASE_DIR, "assets", "fonts", "arialbd.ttf"),
    os.path.join(BASE_DIR, "assets", "fonts", "Amiri-Bold.ttf"),
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\tahomabd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]

FONT_PATH = next((p for p in _FONT_CANDIDATES if os.path.exists(p)), None)
FONT_BOLD_PATH = next((p for p in _FONT_BOLD_CANDIDATES if os.path.exists(p)), None)

FONT_NAME = "Helvetica"
FONT_BOLD = "Helvetica-Bold"

if FONT_PATH:
    try:
        pdfmetrics.registerFont(TTFont('ArabicFont', FONT_PATH))
        FONT_NAME = "ArabicFont"
    except Exception as _e_fnt:
        print(f"[PDF WARN] Failed to register Arabic font ({FONT_PATH}): {_e_fnt}")
if FONT_BOLD_PATH:
    try:
        pdfmetrics.registerFont(TTFont('ArabicFontBold', FONT_BOLD_PATH))
        FONT_BOLD = "ArabicFontBold"
    except Exception as _e_fntb:
        print(f"[PDF WARN] Failed to register Arabic bold font ({FONT_BOLD_PATH}): {_e_fntb}")

if FONT_NAME == "Helvetica":
    print("[PDF WARN] ⚠️  No Arabic font found — Arabic text may render as squares. "
          "Install 'arial.ttf' or 'Amiri-Regular.ttf' in assets/fonts/.")
else:
    print(f"[PDF] Arabic font loaded: {FONT_PATH}")

def fmt_num(val):
    try: return f"{float(val):,.2f}"
    except: return "0.00"

def fmt_date(val):
    if not val: return "-"
    return str(val)

def ar(text):
    if not text: return ""
    text = str(text)
    if HAS_BIDI:
        try: return get_display(arabic_reshaper.reshape(text))
        except: return text
    return text

def get_company_info(company_id, conn):
    cur = conn.cursor()
    cur.execute("SELECT * FROM companies WHERE id=?", (company_id,))
    r = cur.fetchone()
    if r: return dict(r)
    return {}

def get_letterhead(company_id, module_key, conn):
    try:
        cur = conn.cursor()
        # Try module-specific letterhead first
        cur.execute("""
            SELECT cl.* FROM company_letterheads cl 
            JOIN letterhead_modules lm ON lm.letterhead_id = cl.id 
            WHERE cl.company_id=? AND cl.is_active=1 AND cl.is_deleted=0 AND lm.module_key=? 
            ORDER BY cl.is_default DESC, cl.id ASC LIMIT 1
        """, (company_id, module_key))
        row = cur.fetchone()
        if not row:
            # Fallback to default letterhead
            cur.execute("""
                SELECT * FROM company_letterheads 
                WHERE company_id=? AND is_active=1 AND is_deleted=0 
                ORDER BY is_default DESC, id ASC LIMIT 1
            """, (company_id,))
            row = cur.fetchone()
        return dict(row) if row else None
    except Exception as e:
        print(f"[PDF ERROR] Failed to load letterhead: {e}")
        return None

def build_document(company_info, doc_title, doc_header_fields=None, doc_meta_fields=None, 
                   lines_data=None, lines_columns=None, totals_data=None, signatures=None, 
                   notes=None, qr_data="", orientation="portrait", letterhead=None, 
                   filename=None, extra_sections=None, **kwargs):
    
    temp_dir = tempfile.gettempdir()
    pdf_path = filename if filename else os.path.join(temp_dir, f"report_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf")
    pagesize = landscape(A4) if orientation == "landscape" else A4
    doc = SimpleDocTemplate(pdf_path, pagesize=pagesize, rightMargin=10*mm, leftMargin=10*mm, topMargin=10*mm, bottomMargin=10*mm)
    elements = []
    
    # 1. الترويسة (Merged & Clean Layout)
    logo_cell = Paragraph(f"<font size=16 color='#e74c3c'><b>Yoken</b></font>", ParagraphStyle('T', fontName=FONT_NAME))
    
    _use_img = None
    if letterhead and letterhead.get("header_image") and os.path.exists(letterhead["header_image"]):
        _use_img = letterhead["header_image"]
    elif company_info.get("logo_path") and os.path.exists(company_info["logo_path"]):
        _use_img = company_info["logo_path"]
        
    if _use_img:
        logo_cell = Image(_use_img, width=40*mm, height=15*mm, kind='proportional')

    company_text = f"<para align=right><font size=14><b>{ar(company_info.get('name', ''))}</b></font><br/><font size=10 color='#555555'>{company_info.get('name_en', '')}</font><br/><font size=9>{ar('هاتف:')} {company_info.get('phone', '-')} | {ar('ضريبي:')} {company_info.get('tax_number', '-')}</font></para>"
    company_cell = Paragraph(company_text, ParagraphStyle('C', fontName=FONT_NAME))

    qr_cell = ""
    if qr_data:
        try:
            qr_code = qr.QrCodeWidget(qr_data)
            bounds = qr_code.getBounds()
            d = Drawing(30, 30, transform=[30./(bounds[2]-bounds[0]), 0, 0, 30./(bounds[3]-bounds[1]), 0, 0])
            d.add(qr_code)
            qr_cell = d
        except: pass

    header_table = Table([[logo_cell, company_cell, qr_cell]], colWidths=[doc.width*0.25, doc.width*0.55, doc.width*0.20])
    header_table.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('ALIGN', (0,0), (0,0), 'LEFT'), ('ALIGN', (1,0), (1,0), 'RIGHT'), ('ALIGN', (2,0), (2,0), 'RIGHT')]))
    elements.append(header_table)
    elements.append(Spacer(1, 5*mm))

    # 2. العنوان
    title_style = ParagraphStyle('TitleStyle', alignment=1, fontSize=14, textColor=colors.white, fontName=FONT_BOLD)
    title_table = Table([[Paragraph(ar(doc_title), title_style)]], colWidths=[doc.width])
    title_table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#1f4e79")), ('ALIGN', (0,0), (-1,-1), 'CENTER'), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('TOPPADDING', (0,0), (-1,-1), 4), ('BOTTOMPADDING', (0,0), (-1,-1), 4)]))
    elements.append(title_table)
    elements.append(Spacer(1, 4*mm))

    # 3. البيانات
    all_fields = []
    if doc_header_fields: all_fields.extend(doc_header_fields)
    if doc_meta_fields: all_fields.extend(doc_meta_fields)
    
    if all_fields:
        meta_data = []
        row = []
        for i, (label, value) in enumerate(all_fields):
            row.extend([Paragraph(f"<b>{ar(label)}</b>", ParagraphStyle('L', fontName=FONT_NAME)), Paragraph(ar(value), ParagraphStyle('V', fontName=FONT_NAME))])
            if len(row) == 4: meta_data.append(row); row = []
        if row:
            while len(row) < 4: row.append("")
            meta_data.append(row)

        meta_table = Table(meta_data, colWidths=[doc.width*0.15, doc.width*0.35, doc.width*0.15, doc.width*0.35])
        meta_table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f8f9fa")), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#dee2e6")), ('ALIGN', (0,0), (-1,-1), 'RIGHT'), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3)]))
        elements.append(meta_table)
        elements.append(Spacer(1, 4*mm))

    # 4. الجدول
    if lines_data and lines_columns:
        headers = [Paragraph(f"<b>{ar(col[1])}</b>", ParagraphStyle('H', textColor=colors.white, alignment=1, fontName=FONT_BOLD, fontSize=8)) for col in lines_columns]
        table_data = [headers]
        
        for item in lines_data:
            row_data = []
            for col in lines_columns:
                val = item.get(col[0], "")
                align = col[3] if len(col) > 3 else "CENTER"
                if isinstance(val, (int, float)): val = fmt_num(val)
                else: val = ar(val)
                row_data.append(Paragraph(str(val).replace(chr(10), '<br/>'), ParagraphStyle('Cell', alignment=1 if align=="CENTER" else 2, fontName=FONT_NAME, fontSize=8, wordWrap='CJK')))
            table_data.append(row_data)

        col_widths = []
        for col in lines_columns:
            pct = col[2] if col[2] > 0 else (100 / len(lines_columns))
            col_widths.append(doc.width * (pct / 100.0))
        total_w = sum(col_widths)
        if total_w > 0:
            factor = doc.width / total_w
            col_widths = [w * factor for w in col_widths]

        lines_table = Table(table_data, colWidths=col_widths, repeatRows=1)
        lines_table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor("#1f4e79")), ('TEXTCOLOR', (0,0), (-1,0), colors.white), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#bdc3c7")), ('ALIGN', (0,0), (-1,-1), 'CENTER'), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#f9f9f9")]), ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3)]))
        elements.append(lines_table)
        elements.append(Spacer(1, 4*mm))

    # 5. الإجماليات
    if totals_data:
        totals_table_data = []
        for _item in totals_data:
            # [FIX-01b] Support tuples of length 2 OR 3
            try:
                if len(_item) == 3:
                    label, value, is_bold = _item
                elif len(_item) == 2:
                    label, value = _item
                    is_bold = False
                else:
                    warn_msg = f"[pdf_base] skipping totals row with unsupported length: {_item!r}"
                    try:
                        print(warn_msg)
                    except Exception:
                        pass
                    continue
            except TypeError:
                continue
            style = ParagraphStyle('Tot', alignment=2,
                                   fontName=FONT_BOLD if is_bold else FONT_NAME,
                                   fontSize=9)
            val_str = fmt_num(value) if isinstance(value, (int, float)) else str(value)
            totals_table_data.append([Paragraph(ar(label), style),
                                      Paragraph(val_str, style)])

        totals_table = Table(totals_table_data, colWidths=[doc.width*0.3, doc.width*0.2])
        totals_table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#ecf0f1")), ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#bdc3c7")), ('ALIGN', (0,0), (-1,-1), 'RIGHT'), ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3)]))
        spacer_table = Table([[""]], colWidths=[doc.width*0.5])
        wrapper_table = Table([[spacer_table, totals_table]], colWidths=[doc.width*0.5, doc.width*0.5])
        wrapper_table.setStyle(TableStyle([('ALIGN', (1,0), (1,0), 'RIGHT')]))
        elements.append(wrapper_table)
        elements.append(Spacer(1, 5*mm))

    # 6. الملاحظات
    if notes:
        elements.append(Paragraph(ar(f"ملاحظات: {notes}"), ParagraphStyle('Notes', fontName=FONT_NAME, alignment=2, fontSize=9)))
        elements.append(Spacer(1, 4*mm))

    # 7. التوقيعات
    if signatures:
        sig_data = [Paragraph(f"<b>{ar(sig)}</b>", ParagraphStyle('Sig', alignment=1, fontName=FONT_NAME, fontSize=9)) for sig in signatures]
        sig_lines = ["________________________" for _ in signatures]
        sig_table = Table([sig_data, ["", "", ""], [Paragraph(ar(s), ParagraphStyle('Line', alignment=1, fontName=FONT_NAME, fontSize=9)) for s in sig_lines]])
        sig_table.setStyle(TableStyle([('ALIGN', (0,0), (-1,-1), 'CENTER'), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('TOPPADDING', (0,0), (-1,-1), 10)]))
        elements.append(sig_table)

    # 7.5. الترويسة السفلية (Letterhead Footer)
    if letterhead:
        if letterhead.get("footer_image") and os.path.exists(letterhead["footer_image"]):
            try:
                from PIL import Image as PILImage
                _fimg = PILImage.open(letterhead["footer_image"])
                _fiw, _fih = _fimg.size
                _fratio = min(400 / _fiw, 60 / _fih)
                _fw, _fh = _fiw * _fratio, _fih * _fratio
                elements.append(Spacer(1, 5*mm))
                elements.append(Image(letterhead["footer_image"], width=_fw, height=_fh))
            except Exception as e:
                print(f"[PDF WARN] Failed to render footer image: {e}")
                
        if letterhead.get("footer_text"):
            _fsize = int(letterhead.get("footer_text_size") or 9)
            _falign = {"left": 0, "center": 1, "right": 2}.get(letterhead.get("footer_text_alignment", "center"), 1)
            _fstyle = ParagraphStyle('FooterTxt', fontName=FONT_NAME, fontSize=_fsize, alignment=_falign)
            elements.append(Spacer(1, 3*mm))
            elements.append(Paragraph(ar(letterhead["footer_text"]), _fstyle))

    # 8. الأقسام الإضافية (مثل السيريالات)
    if extra_sections:
        for sec in extra_sections:
            elements.append(PageBreak()) # نضع السيريالات في صفحة جديدة دائماً
            elements.append(Paragraph(ar(sec.get("title", "")), ParagraphStyle('SecT', fontName=FONT_BOLD, alignment=2, fontSize=14, spaceAfter=15)))
            elements.append(sec["table"])
            elements.append(Spacer(1, 5*mm))

    doc.build(elements)
    return pdf_path


def generate_pdf_to_temp(*args, **kwargs):
    return None
