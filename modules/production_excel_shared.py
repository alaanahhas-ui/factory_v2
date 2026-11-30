# -*- coding: utf-8 -*-
"""
Factory v3 — Production Excel Shared Helpers
==============================================
دوال مشتركة لتاب BOM وتاب الأصناف.

المحتوى:
- BILINGUAL: ترجمة عربي/إنجليزي
- Backup helper (إلزامي قبل الاستيراد)
- Excel I/O (openpyxl)
- Style (رؤوس Odoo-style)
- Lookups (items, uoms, workcenters, warehouses, taxes, accounts)
- Validation helpers

Author: Factory v3 Team
Date: 2026-11-02
Version: 1.0
"""

import os
import sys
import json
import shutil
import sqlite3
import hashlib
from datetime import datetime

from core.db import get_conn


# ============================================================
# BILINGUAL — ترجمة
# ============================================================
BILINGUAL = {
    # عام
    "export": ("تصدير", "Export"),
    "import": ("استيراد", "Import"),
    "template": ("قالب", "Template"),
    "refresh": ("تحديث", "Refresh"),
    "close": ("إغلاق", "Close"),
    "cancel": ("إلغاء", "Cancel"),
    "yes": ("نعم", "Yes"),
    "no": ("لا", "No"),
    "ok": ("موافق", "OK"),
    "active": ("نشط", "Active"),
    "inactive": ("غير نشط", "Inactive"),
    "notes": ("ملاحظات", "Notes"),
    "error": ("خطأ", "Error"),
    "warning": ("تحذير", "Warning"),
    "info": ("معلومة", "Info"),
    "success": ("نجاح", "Success"),
    "confirm": ("تأكيد", "Confirm"),
    "choose_file": ("اختر الملف", "Choose File"),
    "excel_files": ("ملفات Excel", "Excel Files"),
    "all_files": ("كل الملفات", "All Files"),
    "loading": ("جاري التحميل...", "Loading..."),
    "backup_required": ("نسخة احتياطية مطلوبة", "Backup Required"),
    "backup_done": ("تم أخذ نسخة احتياطية", "Backup Taken"),
    "backup_failed": ("فشل أخذ النسخة الاحتياطية", "Backup Failed"),

    # BOM
    "bom": ("قائمة المواد", "BOM"),
    "bom_code": ("كود BOM", "BOM Code"),
    "bom_type": ("نوع BOM", "BOM Type"),
    "bom_type_normal": ("عادي", "Normal"),
    "bom_type_phantom": ("وهمي", "Phantom"),
    "bom_type_kit": ("مجموعة", "Kit"),
    "product": ("المنتج", "Product"),
    "product_code": ("كود المنتج", "Product Code"),
    "product_name": ("اسم المنتج", "Product Name"),
    "quantity": ("الكمية", "Quantity"),
    "uom": ("الوحدة", "UoM"),
    "workcenter": ("خط الإنتاج", "Workcenter"),
    "production_floor": ("صالة الإنتاج", "Production Floor"),
    "components_warehouse": ("مخزن المكونات", "Components Warehouse"),
    "component": ("المكون", "Component"),
    "component_code": ("كود المكون", "Component Code"),
    "component_name": ("اسم المكون", "Component Name"),
    "unit_cost": ("تكلفة الوحدة", "Unit Cost"),
    "scrap_percent": ("نسبة الهالك %", "Scrap %"),
    "sequence": ("التسلسل", "Sequence"),
    "operation": ("العملية", "Operation"),
    "operation_name": ("اسم العملية", "Operation Name"),
    "duration_minutes": ("المدة (دقيقة)", "Duration (min)"),
    "cost_per_hour": ("تكلفة/ساعة", "Cost/Hour"),
    "total_cost": ("الإجمالي", "Total"),
    "import_from_similar": ("استيراد من BOM مشابهة", "Import from Similar BOM"),

    # Items
    "items": ("الأصناف", "Items"),
    "item": ("الصنف", "Item"),
    "code": ("الكود", "Code"),
    "barcode": ("الباركود", "Barcode"),
    "name": ("الاسم", "Name"),
    "name_en": ("الاسم (EN)", "Name (EN)"),
    "category": ("التصنيف", "Category"),
    "item_type": ("نوع الصنف", "Item Type"),
    "item_type_finished": ("منتج تام", "Finished"),
    "item_type_raw": ("مادة خام", "Raw"),
    "item_type_semi": ("نصف مصنع", "Semi-Finished"),
    "item_type_service": ("خدمة", "Service"),
    "item_type_consumable": ("مستهلك", "Consumable"),
    "base_uom": ("الوحدة الأساسية", "Base UoM"),
    "purchase_uom": ("وحدة الشراء", "Purchase UoM"),
    "sale_uom": ("وحدة البيع", "Sale UoM"),
    "cost": ("التكلفة", "Cost"),
    "price": ("السعر", "Price"),
    "currency": ("العملة", "Currency"),
    "taxable": ("خاضع للضريبة", "Taxable"),
    "tax": ("الضريبة", "Tax"),
    "stock_cache": ("المخزون (cache)", "Stock (cache)"),
    "min_stock": ("الحد الأدنى", "Min Stock"),
    "max_stock": ("الحد الأقصى", "Max Stock"),
    "reorder_level": ("حد الطلب", "Reorder"),
    "has_serial": ("له سيريال", "Has Serial"),
    "track_inventory": ("تتبع المخزون", "Track Inventory"),
    "valuation_method": ("طريقة التقييم", "Valuation Method"),
    "inventory_account": ("حساب المخزون", "Inventory Acct"),
    "cogs_account": ("حساب COGS", "COGS Acct"),
    "sales_account": ("حساب المبيعات", "Sales Acct"),
    "default_supplier": ("المورد الافتراضي", "Default Supplier"),
    "weight": ("الوزن", "Weight"),
    "weight_uom": ("وحدة الوزن", "Weight UoM"),
    "hs_code": ("HS Code", "HS Code"),
    "origin_country": ("بلد المنشأ", "Origin Country"),
    "manufactured": ("مصنّع", "Manufactured"),
    "brand": ("الماركة", "Brand"),
    "model": ("الموديل", "Model"),
    "opening_qty": ("رصيد افتتاحي", "Opening Qty"),
    "opening_cost": ("تكلفة افتتاحية", "Opening Cost"),
    "total_stock": ("إجمالي الأرصدة", "Total Stock"),
    "stock_in": ("رصيد", "Stock"),

    # Import dialog
    "import_preview": ("معاينة الاستيراد", "Import Preview"),
    "validation_report": ("تقرير الفحص", "Validation Report"),
    "valid_rows": ("صفوف صحيحة", "Valid Rows"),
    "invalid_rows": ("صفوف بها أخطاء", "Invalid Rows"),
    "row": ("الصف", "Row"),
    "column": ("العمود", "Column"),
    "reason": ("السبب", "Reason"),
    "duplicate_handling": ("معالجة التكرار", "Duplicate Handling"),
    "update_existing": ("تحديث الموجود", "Update Existing"),
    "skip_existing": ("تخطي الموجود", "Skip Existing"),
    "apply_to_all": ("تطبيق على الكل", "Apply to All"),
    "start_import": ("بدء الاستيراد", "Start Import"),
    "import_success": ("تم الاستيراد بنجاح", "Import Successful"),
    "created": ("منشأ", "Created"),
    "updated": ("محدّث", "Updated"),
    "skipped": ("متخطى", "Skipped"),
    "failed": ("فاشل", "Failed"),
    "stock_not_imported": (
        "أرصدة المخزون لا تُعدَّل من الاستيراد — استخدم شاشة تسويات المخزون",
        "Stock balances are not modified by import — use inventory adjustments"
    ),
    "required_column_missing": ("عمود مطلوب غير موجود", "Required column missing"),
    "sheet_missing": ("ورقة عمل مفقودة", "Sheet missing"),

    # Backup
    "backup_before_import": (
        "سيتم أخذ نسخة احتياطية قبل الاستيراد. متابعة؟",
        "A backup will be taken before import. Continue?"
    ),
}


def t(key):
    """إرجاع (عربي, EN) — أو (key, key) لو غير موجود."""
    return BILINGUAL.get(key, (key, key))


def tt(key):
    """إرجاع نص مزدوج 'عربي / EN'."""
    ar, en = t(key)
    return f"{ar} / {en}"


# ============================================================
# BACKUP (إلزامي قبل الاستيراد)
# ============================================================
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "database", "factory.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backup", "db")


def take_backup(label="before_import"):
    """
    أخذ نسخة احتياطية + التحقق.
    Returns: (success: bool, backup_path: str, error: str)
    """
    try:
        if not os.path.exists(DB_PATH):
            return False, "", f"DB not found: {DB_PATH}"

        os.makedirs(BACKUP_DIR, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        safe_label = "".join(c for c in label if c.isalnum() or c in "_-")
        filename = f"factory_{timestamp}_{safe_label}.db"
        backup_path = os.path.join(BACKUP_DIR, filename)

        # نسخ
        shutil.copy2(DB_PATH, backup_path)

        # التحقق (فتح + integrity_check)
        conn = sqlite3.connect(f"file:{backup_path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("PRAGMA integrity_check")
        result = cur.fetchone()[0]
        conn.close()

        if result != "ok":
            return False, backup_path, f"Integrity check failed: {result}"

        return True, backup_path, ""
    except Exception as e:
        return False, "", str(e)


# ============================================================
# LOOKUPS
# ============================================================
def load_items_lookup(company_id=1):
    """dict: code -> {id, name, uom_id, ...}"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name, name_en, uom_id, is_manufactured
        FROM items
        WHERE company_id=? AND is_deleted=0
        ORDER BY code
    """, (company_id,))
    result = {}
    for r in cur.fetchall():
        result[r["code"]] = dict(r)
    conn.close()
    return result


def load_uoms_lookup(company_id=1):
    """dict: code -> {id, name, ...}"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name, name_en, factor
        FROM uoms
        WHERE company_id=? AND is_deleted=0
        ORDER BY code
    """, (company_id,))
    result = {}
    for r in cur.fetchall():
        result[r["code"]] = dict(r)
    conn.close()
    return result


def load_workcenters_lookup(company_id=1):
    """dict: 'CODE - Name' -> {id, code, name} + dict: code -> {...}"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name
        FROM workcenters
        WHERE company_id=? AND is_deleted=0 AND is_active=1
        ORDER BY code
    """, (company_id,))
    by_label = {}
    by_code = {}
    for r in cur.fetchall():
        d = dict(r)
        by_label[f"{d['code']} - {d['name']}"] = d
        by_code[d["code"]] = d
    conn.close()
    return by_label, by_code


def load_warehouses_lookup(company_id=1):
    """dict: name -> {id, code, name, type} + dict: code -> {...}"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name, warehouse_type, is_active
        FROM warehouses
        WHERE company_id=? AND is_deleted=0
        ORDER BY id
    """, (company_id,))
    by_name = {}
    by_code = {}
    active_list = []
    for r in cur.fetchall():
        d = dict(r)
        by_name[d["name"]] = d
        by_code[d["code"]] = d
        if d["is_active"]:
            active_list.append(d)
    conn.close()
    return by_name, by_code, active_list


def load_taxes_lookup(company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name, rate, tax_type
        FROM taxes
        WHERE company_id=? AND is_deleted=0
        ORDER BY code
    """, (company_id,))
    by_name = {}
    by_code = {}
    for r in cur.fetchall():
        d = dict(r)
        by_name[d["name"]] = d
        by_code[d["code"]] = d
    conn.close()
    return by_name, by_code


def load_item_categories_lookup(company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name
        FROM item_categories
        WHERE company_id=? AND is_deleted=0
        ORDER BY code
    """, (company_id,))
    by_name = {}
    by_code = {}
    for r in cur.fetchall():
        d = dict(r)
        by_name[d["name"]] = d
        by_code[d["code"]] = d
    conn.close()
    return by_name, by_code


def load_accounts_lookup(company_id=1):
    """dict: 'CODE - Name' -> {id, code, name}, dict: code -> {...}"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, code, name, account_type
        FROM chart_of_accounts
        WHERE company_id=? AND is_deleted=0 AND is_group=0 AND is_active=1
        ORDER BY code
    """, (company_id,))
    by_label = {}
    by_code = {}
    for r in cur.fetchall():
        d = dict(r)
        by_label[f"{d['code']} - {d['name']}"] = d
        by_code[d["code"]] = d
    conn.close()
    return by_label, by_code


def load_partners_lookup(company_id=1, partner_type=None):
    """dict: name -> {id, code, name}"""
    conn = get_conn()
    cur = conn.cursor()
    sql = """
        SELECT id, code, name, type
        FROM partners
        WHERE company_id=? AND is_deleted=0 AND is_active=1
    """
    params = [company_id]
    if partner_type:
        sql += " AND type IN (?, 'both')"
        params.append(partner_type)
    sql += " ORDER BY name"
    cur.execute(sql, params)
    by_name = {}
    by_code = {}
    for r in cur.fetchall():
        d = dict(r)
        by_name[d["name"]] = d
        by_code[d["code"]] = d
    conn.close()
    return by_name, by_code


# ============================================================
# EXCEL STYLE (Odoo-style headers)
# ============================================================
def get_excel_styles():
    """
    إرجاع dict من الأنماط (import داخل الدالة لتجنب مشاكل openpyxl غير المثبت).
    """
    try:
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        return None

    odoo_primary = "714B67"
    odoo_light = "F1EFF3"
    odoo_border = "E0E0E0"

    return {
        "header_ar": {
            "font": Font(name="Arial", size=11, bold=True, color="FFFFFF"),
            "fill": PatternFill("solid", fgColor=odoo_primary),
            "align": Alignment(horizontal="center", vertical="center", wrap_text=True),
            "border": Border(
                left=Side(style="thin", color=odoo_border),
                right=Side(style="thin", color=odoo_border),
                top=Side(style="thin", color=odoo_border),
                bottom=Side(style="thin", color=odoo_border),
            ),
        },
        "header_en": {
            "font": Font(name="Arial", size=10, bold=True, color=odoo_primary),
            "fill": PatternFill("solid", fgColor=odoo_light),
            "align": Alignment(horizontal="center", vertical="center", wrap_text=True),
            "border": Border(
                left=Side(style="thin", color=odoo_border),
                right=Side(style="thin", color=odoo_border),
                top=Side(style="thin", color=odoo_border),
                bottom=Side(style="thin", color=odoo_border),
            ),
        },
        "cell": {
            "font": Font(name="Arial", size=10),
            "align": Alignment(horizontal="right", vertical="center"),
            "border": Border(
                left=Side(style="thin", color=odoo_border),
                right=Side(style="thin", color=odoo_border),
                top=Side(style="thin", color=odoo_border),
                bottom=Side(style="thin", color=odoo_border),
            ),
        },
        "cell_center": {
            "font": Font(name="Arial", size=10),
            "align": Alignment(horizontal="center", vertical="center"),
            "border": Border(
                left=Side(style="thin", color=odoo_border),
                right=Side(style="thin", color=odoo_border),
                top=Side(style="thin", color=odoo_border),
                bottom=Side(style="thin", color=odoo_border),
            ),
        },
    }


def write_sheet_with_headers(ws, headers_ar, headers_en, rows, col_widths=None):
    """
    كتابة ورقة Excel برأسين (عربي + EN) + بيانات.

    Args:
        ws: worksheet
        headers_ar: list of Arabic headers
        headers_en: list of English headers
        rows: list of tuples (data rows)
        col_widths: list of int (optional)
    """
    try:
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise RuntimeError("openpyxl not installed — run: pip install openpyxl")

    styles = get_excel_styles()
    if not styles:
        raise RuntimeError("openpyxl not installed")

    # Row 1: Arabic headers
    for col_idx, h in enumerate(headers_ar, start=1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = styles["header_ar"]["font"]
        cell.fill = styles["header_ar"]["fill"]
        cell.alignment = styles["header_ar"]["align"]
        cell.border = styles["header_ar"]["border"]

    # Row 2: English headers
    for col_idx, h in enumerate(headers_en, start=1):
        cell = ws.cell(row=2, column=col_idx, value=h)
        cell.font = styles["header_en"]["font"]
        cell.fill = styles["header_en"]["fill"]
        cell.alignment = styles["header_en"]["align"]
        cell.border = styles["header_en"]["border"]

    # Data rows (starting at row 3)
    for row_idx, row_data in enumerate(rows, start=3):
        for col_idx, val in enumerate(row_data, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = styles["cell"]["font"]
            cell.alignment = styles["cell"]["align"]
            cell.border = styles["cell"]["border"]

    # Column widths
    if col_widths:
        for i, w in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w

    # Freeze panes (rows 1-2)
    ws.freeze_panes = "A3"

    # Auto filter (row 2)
    if headers_ar:
        ws.auto_filter.ref = f"A2:{get_column_letter(len(headers_ar))}{max(3, len(rows) + 2)}"


# ============================================================
# VALIDATION HELPERS
# ============================================================
def is_empty(value):
    return value is None or (isinstance(value, str) and not value.strip())


def safe_float(value, default=None):
    """تحويل آمن إلى float — None لو فشل."""
    if value is None or is_empty(value):
        return default
    try:
        return float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return default


def safe_int(value, default=None):
    if value is None or is_empty(value):
        return default
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (ValueError, TypeError):
        return default


def normalize_code(value):
    """تنظيف كود (strip + uppercase) للمقارنة."""
    if value is None:
        return ""
    return str(value).strip()


def safe_filename_part(text):
    """تنظيف اسم ملف من الأحرف الخطرة."""
    return "".join(c for c in str(text) if c.isalnum() or c in "-_.")


def make_export_filename(prefix, ext="xlsx"):
    """BOM_Export_2026-11-02_21-30.xlsx"""
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    return f"{prefix}_{ts}.{ext}"


# ============================================================
# VERIFICATION
# ============================================================
def verify_module():
    """فحص سريع أن كل الدوال موجودة."""
    required = [
        "t", "tt", "take_backup",
        "load_items_lookup", "load_uoms_lookup", "load_workcenters_lookup",
        "load_warehouses_lookup", "load_taxes_lookup",
        "load_item_categories_lookup", "load_accounts_lookup", "load_partners_lookup",
        "get_excel_styles", "write_sheet_with_headers",
        "is_empty", "safe_float", "safe_int", "normalize_code",
        "make_export_filename",
    ]
    missing = [fn for fn in required if fn not in globals()]
    return missing