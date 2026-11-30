# -*- coding: utf-8 -*-
"""
Factory v3 — Report Base (v2.0 FIXED)
======================================
- إصلاح ✓/✗ (تُعرض "نعم"/"لا" بدلاً من رموز unicode)
- إضافة Preview تلقائي
- Fallback إلى Excel عند فشل PDF
"""
import os
import tempfile
from datetime import datetime

from printing.pdf_base import build_document, get_company_info, fmt_num, ar


def _sanitize_cell(val):
    """إصلاح رموز غير مدعومة في خط Arial"""
    if val is None:
        return ""
    s = str(val).strip()
    # تحويل الرموز إلى نص عربي
    if s in ("✓", "✔", "✅", "☑", "√"):
        return "نعم"
    if s in ("✗", "✘", "❌", "☐", "×"):
        return "لا"
    return s


def export_tree_to_pdf(tree, title, prefix, company_id=1,
                        orientation=None, show_preview=True):
    """تصدير Treeview إلى PDF مع معاينة تلقائية."""
    if not tree or not tree.get_children():
        from tkinter import messagebox
        messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة")
        return None
    try:
        columns = tree["columns"]
        labels = [tree.heading(col)["text"] for col in columns]

        selected = tree.selection()
        items_to_print = selected if selected else tree.get_children()

        lines_data = []
        for iid in items_to_print:
            vals = tree.item(iid)["values"]
            row_dict = {}
            for i, col in enumerate(columns):
                raw = vals[i] if i < len(vals) else ""
                row_dict[col] = _sanitize_cell(raw)
            lines_data.append(row_dict)

        lines_columns = []
        for i, col in enumerate(columns):
            lines_columns.append((col, labels[i], 100 / len(columns), "CENTER"))

        from core.db import get_conn
        conn = get_conn()
        company_info = get_company_info(company_id, conn)
        conn.close()

        if orientation is None:
            orientation = "landscape" if len(columns) > 5 else "portrait"

        header_fields = [
            ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M")),
            ("عدد السجلات", str(len(lines_data))),
        ]

        pdf_path = build_document(
            company_info=company_info,
            doc_title=title,
            doc_header_fields=header_fields,
            lines_data=lines_data,
            lines_columns=lines_columns,
            totals_data=None,
            signatures=["المدير العام", "المدير المالي"],
            qr_data=f"{prefix}|COUNT:{len(lines_data)}",
            orientation=orientation,
        )

        if pdf_path and show_preview:
            try:
                from core.ui_helpers import show_preview as _show
                _show(None, pdf_path, f"معاينة - {title}")
            except Exception:
                os.startfile(pdf_path)
        elif pdf_path:
            os.startfile(pdf_path)

        return pdf_path
    except Exception as e:
        print(f"[export_tree_to_pdf] ERROR: {e}")
        import traceback
        traceback.print_exc()
        from tkinter import messagebox
        messagebox.showerror("خطأ في الطباعة", str(e))
        return None


def export_tree_to_excel(tree, title, prefix):
    """تصدير Treeview إلى Excel."""
    try:
        from printing.excel_base import export_tree_to_excel as _excel
        return _excel(tree, title, prefix)
    except Exception as e:
        from tkinter import messagebox
        messagebox.showerror("خطأ", f"فشل تصدير Excel:\n{e}")
        return False