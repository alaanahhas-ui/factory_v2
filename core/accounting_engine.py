# -*- coding: utf-8 -*-
"""
Factory v3 — Accounting Engine (v13.0 — Odoo 17 Tax Engine Complete)
====================================================================
- Tax on Tax (VAT + Table)
- VAT Inclusive (السعر شامل الضريبة) — فك الضريبة بشكل صحيح
- Purchase Return مع is_vat_inclusive
- Receipt Note مع COGS مضمون
- Extra Expenses في المخزون (وليس المستلزمات)

Author: Factory v3 Team
Date: 2026-11-07
Version: 13.0
"""

import os
import json
from datetime import datetime

from core.db import get_conn


# ============================================================
# HELPERS
# ============================================================
def _d(value):
    if value is None:
        return 0.0
    try:
        return float(value)
    except Exception:
        return 0.0


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _split_serials(text):
    if not text:
        return []
    for sep in [",", ";", " "]:
        text = text.replace(sep, "\n")
    return [s.strip() for s in text.split("\n") if s.strip()]


def _resolve_account(mapping_key, company_id=1, fallback=None):
    acc = get_mapping(mapping_key, company_id)
    if acc:
        return acc
    if fallback is not None:
        return fallback
    raise ValueError(f"الحساب '{mapping_key}' غير معرّف")


def _get_period_fiscal(cur, company_id, entry_date):
    cur.execute("""
        SELECT id FROM fiscal_years
        WHERE company_id=? AND start_date<=? AND end_date>=? AND is_deleted=0
    """, (company_id, entry_date, entry_date))
    f = cur.fetchone()
    return None, (f["id"] if f else None)


def _row_get(row, key, default=0):
    try:
        return row[key]
    except (KeyError, IndexError):
        return default


# ============================================================
# ACCOUNT MAPPING
# ============================================================
def get_mapping(mapping_key, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT account_id FROM account_mapping
            WHERE company_id=? AND mapping_key=? AND is_active=1
            LIMIT 1
        """, (company_id, mapping_key))
        row = cur.fetchone()
        return row["account_id"] if row else None
    finally:
        conn.close()


def get_mapping_account(mapping_key, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT coa.id, coa.code, coa.name, coa.account_type
            FROM account_mapping am
            JOIN chart_of_accounts coa ON am.account_id = coa.id
            WHERE am.company_id=? AND am.mapping_key=? AND am.is_active=1
            LIMIT 1
        """, (company_id, mapping_key))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def set_mapping(mapping_key, account_id, company_id=1, description=None):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO account_mapping
            (company_id, mapping_key, account_id, description, is_active)
            VALUES (?,?,?,?,1)
            ON CONFLICT(company_id, mapping_key) DO UPDATE SET
                account_id=excluded.account_id,
                description=excluded.description,
                is_active=1
        """, (company_id, mapping_key, account_id, description))
        conn.commit()
    finally:
        conn.close()


def list_mappings(company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT am.mapping_key, am.description, am.account_id,
                   coa.code AS account_code, coa.name AS account_name
            FROM account_mapping am
            LEFT JOIN chart_of_accounts coa ON am.account_id = coa.id
            WHERE am.company_id=? AND am.is_active=1
            ORDER BY am.mapping_key
        """, (company_id,))
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


# ============================================================
# AUDIT / PAYMENT STATE
# ============================================================
def _update_payment_state_purchase(cur, invoice_id):
    cur.execute("SELECT total_amount, paid_amount FROM purchase_invoices WHERE id=?", (invoice_id,))
    r = cur.fetchone()
    if not r:
        return
    total = _d(r["total_amount"])
    paid = _d(r["paid_amount"])
    if paid >= total - 0.01:
        state, res = "paid", 0
    elif paid > 0.01:
        state, res = "partial", total - paid
    else:
        state, res = "not_paid", total
    cur.execute("""
        UPDATE purchase_invoices SET payment_state=?, residual_amount=?
        WHERE id=?
    """, (state, res, invoice_id))


def _update_payment_state_sales(cur, invoice_id):
    cur.execute("SELECT total_after_tax, paid_amount FROM sales_invoices WHERE id=?", (invoice_id,))
    r = cur.fetchone()
    if not r:
        return
    total = _d(r["total_after_tax"])
    paid = _d(r["paid_amount"])
    if paid >= total - 0.01:
        state, res = "paid", 0
    elif paid > 0.01:
        state, res = "partial", total - paid
    else:
        state, res = "not_paid", total
    cur.execute("""
        UPDATE sales_invoices SET payment_state=?, remaining_amount=?
        WHERE id=?
    """, (state, res, invoice_id))


# ============================================================
# ACCOUNT / ENTRY HELPERS
# ============================================================
def _get_account_or_fallback(cur, mapping_key, fallback_key, company_id):
    acc_id = get_mapping(mapping_key, company_id)
    if acc_id:
        return acc_id, mapping_key
    if fallback_key:
        acc_id = get_mapping(fallback_key, company_id)
        if acc_id:
            return acc_id, fallback_key
    raise Exception(
        f"الحساب غير موجود في account_mapping: {mapping_key}"
        + (f" أو {fallback_key}" if fallback_key else "")
    )


def _generate_entry_no(cur, company_id, entry_date):
    year = entry_date[:4]
    prefix = f"JE-{year}-"

    cur.execute(
        "SELECT MAX(CAST(SUBSTR(entry_no, ?) AS INTEGER)) "
        "FROM journal_entries WHERE company_id=? AND entry_no LIKE ?",
        (len(prefix) + 1, company_id, prefix + "%")
    )
    max_in_entries = cur.fetchone()[0] or 0

    cur.execute("SELECT id, next_number, padding FROM sequences "
                "WHERE company_id=? AND code='journal_entry' LIMIT 1", (company_id,))
    seq = cur.fetchone()

    max_in_seq = 0
    seq_id = None
    padding = 5

    if seq:
        max_in_seq = seq["next_number"] - 1
        seq_id = seq["id"]
        try:
            padding = seq["padding"] or 5
        except Exception:
            padding = 5

    next_number = max(max_in_entries, max_in_seq) + 1
    new_entry_no = f"{prefix}{str(next_number).zfill(padding)}"

    if seq_id:
        cur.execute("UPDATE sequences SET next_number = ?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (next_number + 1, seq_id))
    else:
        cur.execute("INSERT INTO sequences (company_id, code, prefix, next_number, padding) "
                    "VALUES (?, 'journal_entry', ?, ?, ?)",
                    (company_id, "JE-", next_number + 1, padding))

    return new_entry_no


# ============================================================
# TAX ENGINE (Odoo 17 Exact)
# ============================================================
def _load_taxes(cur, tax_ids):
    if not tax_ids:
        return []
    placeholders = ",".join("?" * len(tax_ids))
    try:
        cur.execute(f"""
            SELECT id, code, name, tax_type, rate
            FROM taxes
            WHERE id IN ({placeholders}) AND is_active=1 AND is_deleted=0
        """, tax_ids)
    except Exception:
        cur.execute(f"SELECT id, code, name, tax_type, rate FROM taxes WHERE id IN ({placeholders})",
                    tax_ids)
    return [dict(r) for r in cur.fetchall()]


def _get_line_tax_ids(line):
    """يجيب tax_ids من السطر (priority: tax_ids_json → tax_id → [])"""
    keys = line.keys() if hasattr(line, "keys") else []

    tjson = None
    if "tax_ids_json" in keys:
        tjson = line["tax_ids_json"]
    elif isinstance(line, dict):
        tjson = line.get("tax_ids_json")
    if tjson:
        try:
            ids = json.loads(tjson)
            if isinstance(ids, list) and len(ids) > 0:
                return [int(i) for i in ids]
        except Exception:
            pass

    tid = None
    if "tax_id" in keys:
        tid = line["tax_id"]
    elif isinstance(line, dict):
        tid = line.get("tax_id")
    if tid:
        return [int(tid)]

    return []


def _calculate_line_taxes(line, taxes):
    """
    [v13] Odoo 17 Tax on Tax + VAT Inclusive — صيغة موحّدة

    Inputs:
      line: dict/Row يحتوي على quantity, unit_price, discount_percent,
            discount_value (اختياري), is_vat_inclusive (اختياري)
      taxes: list of dict {id, code, tax_type, rate}

    Returns:
      {
        base_amount,           # الصافي قبل الضريبة
        total_tax,             # مجموع كل الضرائب (بما فيها WH)
        total_non_wh_tax,      # الضرائب التي تزيد الإجمالي (بدون WH)
        breakdown: [...],
        is_vat_inclusive,
        gross_amount,          # الصافي + الضرائب غير WH
      }

    Odoo 17 Rules:
      - VAT يُحسب على net_base
      - Table يُحسب على (net_base + VAT) — Tax on Tax
      - WH/Income يُحسب على net_base (لا يدخل في gross)
      - is_vat_inclusive: gross / ((1+vat)*(1+table)) = net_base
    """
    qty = _d(_row_get(line, "quantity"))
    price = _d(_row_get(line, "unit_price"))
    base = qty * price

    disc_val = _d(_row_get(line, "discount_value"))
    disc_pct = _d(_row_get(line, "discount_percent"))
    if disc_pct > 0:
        disc_val = base * (disc_pct / 100.0)
    total_with_discount = base - disc_val

    is_vat_inc = bool(_row_get(line, "is_vat_inclusive", 0))

    # تصنيف الضرائب
    wh_taxes = [t for t in taxes if t["tax_type"] in ("withholding", "income")]
    normal_taxes = [t for t in taxes if t["tax_type"] not in ("withholding", "income")]

    vat_taxes = [t for t in normal_taxes if t["tax_type"] == "vat"]
    table_taxes = [t for t in normal_taxes if t["tax_type"] == "table"]
    other_normal = [t for t in normal_taxes
                    if t["tax_type"] not in ("vat", "table")]

    vat_rate = sum(_d(t["rate"]) for t in vat_taxes)
    table_rate = sum(_d(t["rate"]) for t in table_taxes)

    # ── فك الضريبة عند السعر شامل الضريبة ──
    if is_vat_inc and (vat_rate + table_rate) > 0:
        factor = (1 + vat_rate / 100.0) * (1 + table_rate / 100.0)
        net_base = total_with_discount / factor
    else:
        net_base = total_with_discount

    breakdown = []
    total_tax_amount = 0.0
    total_non_wh_tax = 0.0

    # 1) VAT — على net_base
    running_base = net_base
    vat_total = 0.0
    for tax in vat_taxes:
        rate = _d(tax["rate"])
        amount = running_base * (rate / 100.0)
        breakdown.append({
            "tax_id": tax["id"], "code": tax["code"], "type": "vat",
            "rate": rate, "amount": amount, "base": running_base,
            "account_key": "vat_output_account",
        })
        total_tax_amount += amount
        total_non_wh_tax += amount
        vat_total += amount

    # 2) Table — على (net_base + VAT) — Tax on Tax
    running_base = net_base + vat_total
    for tax in table_taxes:
        rate = _d(tax["rate"])
        amount = running_base * (rate / 100.0)
        breakdown.append({
            "tax_id": tax["id"], "code": tax["code"], "type": "table",
            "rate": rate, "amount": amount, "base": running_base,
            "account_key": "table_tax_account",
        })
        total_tax_amount += amount
        total_non_wh_tax += amount
        running_base += amount

    # 3) Other normal taxes — على net_base
    for tax in other_normal:
        rate = _d(tax["rate"])
        amount = net_base * (rate / 100.0)
        breakdown.append({
            "tax_id": tax["id"], "code": tax["code"], "type": tax["tax_type"],
            "rate": rate, "amount": amount, "base": net_base,
            "account_key": "vat_output_account",
        })
        total_tax_amount += amount
        total_non_wh_tax += amount

    # 4) WH/Income — على net_base (لا يدخل في gross)
    for tax in wh_taxes:
        rate = _d(tax["rate"])
        amount = net_base * (rate / 100.0)
        acc_key = "withholding_account" if tax["tax_type"] == "withholding" else "income_tax_account"
        breakdown.append({
            "tax_id": tax["id"], "code": tax["code"], "type": tax["tax_type"],
            "rate": rate, "amount": amount, "base": net_base,
            "account_key": acc_key,
        })
        total_tax_amount += amount

    gross_amount = net_base + total_non_wh_tax

    return {
        "base_amount": net_base,
        "total_tax": total_tax_amount,
        "total_non_wh_tax": total_non_wh_tax,
        "breakdown": breakdown,
        "is_vat_inclusive": is_vat_inc,
        "gross_amount": gross_amount,
    }
# ============================================================
# POST ENTRY (CORE)
# ============================================================
def post_entry(company_id, description, lines,
               source_type="manual", source_id=None,
               entry_date=None, journal_id=None, conn=None):
    if not entry_date:
        entry_date = _today()
    if not lines:
        raise Exception("القيد فارغ")

    total_debit = sum(_d(l.get("debit", 0)) for l in lines)
    total_credit = sum(_d(l.get("credit", 0)) for l in lines)

    if abs(total_debit - total_credit) > 0.01:
        raise Exception(
            f"القيد غير متوازن: مدين={total_debit:.2f}, دائن={total_credit:.2f}"
        )
    if total_debit == 0:
        raise Exception("القيد بصفر")

    account_ids = list({l["account_id"] for l in lines if l.get("account_id")})
    if not account_ids:
        raise Exception("لا يوجد حسابات في القيد")

    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()

    try:
        placeholders = ",".join("?" * len(account_ids))
        cur.execute(
            f"SELECT id FROM chart_of_accounts WHERE id IN ({placeholders}) AND is_active=1",
            account_ids,
        )
        found = {r["id"] for r in cur.fetchall()}
        missing = set(account_ids) - found
        if missing:
            raise Exception(f"حسابات غير موجودة أو غير نشطة: {missing}")

        entry_no = _generate_entry_no(cur, company_id, entry_date)
        _, fiscal_year_id = _get_period_fiscal(cur, company_id, entry_date)

        cur.execute("""
            INSERT INTO journal_entries
            (company_id, journal_id, fiscal_year_id, entry_no, entry_date,
             description, source_type, source_id, total_debit, total_credit,
             status, is_posted, posted_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,'posted',1,CURRENT_TIMESTAMP)
        """, (company_id, journal_id, fiscal_year_id, entry_no, entry_date,
              description, source_type, source_id, total_debit, total_credit))
        entry_id = cur.lastrowid

        for line in lines:
            debit = _d(line.get("debit", 0))
            credit = _d(line.get("credit", 0))
            if debit == 0 and credit == 0:
                continue
            line_curr = line.get("currency", "EGP")
            line_rate = _d(line.get("exchange_rate", 1.0))
            line_amt_curr = _d(line.get("amount_currency", 0))
            
            # If amount_currency is not explicitly passed, calculate it from debit/credit
            if line_amt_curr == 0 and line_curr != "EGP":
                line_amt_curr = (debit - credit) / line_rate if line_rate > 0 else (debit - credit)
            elif line_curr == "EGP":
                line_amt_curr = debit - credit

            cur.execute("""
                INSERT INTO journal_lines
                (entry_id, account_id, partner_id, debit, credit, balance, description, analytic_account_id, currency, exchange_rate, amount_currency)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (entry_id, line["account_id"], line.get("partner_id"),
                  debit, credit, debit - credit, line.get("description", ""),
                  line.get("analytic_account_id"), line_curr, line_rate, line_amt_curr))
            
            jl_id = cur.lastrowid
            
            # إدراج القيد التحليلي إذا وجد
            if line.get("analytic_account_id"):
                cur.execute("""
                    INSERT INTO analytic_lines
                    (company_id, analytic_account_id, journal_line_id, entry_date, amount, description)
                    VALUES (?,?,?,?,?,?)
                """, (company_id, line["analytic_account_id"], jl_id, entry_date, debit - credit, line.get("description", "")))

        if own_conn:
            conn.commit()
        return entry_id

    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def reverse_entry(entry_id, reason="عكس قيد", company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM journal_entries WHERE id=? AND company_id=?",
            (entry_id, company_id),
        )
        h = cur.fetchone()
        if not h:
            raise Exception("القيد غير موجود")
        if h["status"] == "reversed":
            raise Exception("القيد معكوس بالفعل")
        if h["status"] != "posted":
            raise Exception(f"لا يمكن عكس قيد بحالة: {h['status']}")

        cur.execute("SELECT * FROM journal_lines WHERE entry_id=?", (entry_id,))
        lines = cur.fetchall()

        rev_lines = []
        for l in lines:
            rev_lines.append({
                "account_id": l["account_id"],
                "partner_id": l["partner_id"],
                "debit": _d(l["credit"]),
                "credit": _d(l["debit"]),
                "description": f"عكس: {l['description'] or ''}",
            })

        rev_id = post_entry(
            company_id, f"عكس {h['entry_no']}", rev_lines,
            source_type="reversal", source_id=entry_id,
            entry_date=_today(), conn=conn,
        )

        cur.execute("""
            UPDATE journal_entries
            SET status='reversed', reversed_entry_id=?, reversal_reason=?,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=? AND company_id=? AND status='posted'
        """, (rev_id, reason, entry_id, company_id))
        if cur.rowcount != 1:
            raise Exception("تغيرت حالة القيد أثناء عملية العكس")
        
        # إذا كان القيد المعكوس هو قيد إهلاك أصل، نحذف السجل ونعدل قيمة الأصل
        if h["source_type"] == "asset_depreciation" and h["source_id"]:
            asset_id = h["source_id"]
            cur.execute(
                "DELETE FROM depreciation_history WHERE journal_entry_id=? AND company_id=?",
                (entry_id, company_id),
            )
            
            cur.execute(
                "SELECT SUM(amount) FROM depreciation_history WHERE asset_id=? AND company_id=?",
                (asset_id, company_id),
            )
            total_dep = cur.fetchone()[0] or 0
            cur.execute(
                "SELECT purchase_value FROM fixed_assets WHERE id=? AND company_id=?",
                (asset_id, company_id),
            )
            asset = cur.fetchone()
            if not asset:
                raise Exception("الأصل المرتبط بقيد الإهلاك غير موجود")
            purchase_val = asset[0] or 0
            book_val = purchase_val - total_dep
            
            cur.execute(
                "UPDATE fixed_assets SET total_depreciated=?, current_book_value=? "
                "WHERE id=? AND company_id=?",
                (total_dep, book_val, asset_id, company_id),
            )
                        
        conn.commit()
        return rev_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST SALES INVOICE (Odoo 17)
# ============================================================
def _resolve_inv_acc_for_line(cur, item_id, company_id, fallback_acc_id):
    """Resolve inventory account: Item → Category → Default mapping."""
    if item_id:
        try:
            cur.execute("SELECT inventory_account_id FROM items WHERE id=?", (item_id,))
            _r = cur.fetchone()
            if _r and _r["inventory_account_id"]:
                return _r["inventory_account_id"]
            cur.execute("""
                SELECT ic.inventory_account_id
                FROM items i LEFT JOIN item_categories ic ON i.category_id = ic.id
                WHERE i.id=?
            """, (item_id,))
            _r = cur.fetchone()
            if _r and _r["inventory_account_id"]:
                return _r["inventory_account_id"]
        except Exception:
            pass
    return fallback_acc_id or get_mapping("inventory_account", company_id)


def post_sales_invoice(invoice_id, company_id=1):
    from core.stock_engine import apply_stock_move
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM sales_invoices WHERE id=? AND company_id=?",
                    (invoice_id, company_id))
        inv = cur.fetchone()
        if not inv:
            raise Exception(f"الفاتورة غير موجودة (ID={invoice_id})")
        if inv["status"] == "posted":
            raise Exception("الفاتورة مرحّلة بالفعل")

        cur.execute("SELECT * FROM sales_invoice_lines WHERE invoice_id=? ORDER BY line_no",
                    (invoice_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور")
        has_receipt = bool(_row_get(inv, "receipt_id", None))
        if not has_receipt:
            for line in lines:
                item_id = _row_get(line, "item_id")
                if not item_id:
                    continue
                cur.execute("""
                    SELECT has_serial FROM items
                    WHERE id=? AND company_id=?
                """, (item_id, company_id))
                item = cur.fetchone()
                if item and item["has_serial"]:
                    raise ValueError(
                        "Serialized products must be issued through a delivery "
                        "note with their serials selected."
                    )

        total_untaxed = 0.0
        total_gross = 0.0
        tax_totals = {}
        total_cost = 0.0
        _cost_acc_amounts = {}
        _default_inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            total_untaxed += calc["base_amount"]
            total_gross += calc["gross_amount"]
            for br in calc["breakdown"]:
                key = br["account_key"]
                tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]

            # تكلفة البضاعة
            qty = _d(_row_get(l, "quantity"))
            unit_cost = _d(_row_get(l, "cost_price"))
            if unit_cost <= 0 and _row_get(l, "item_id"):
                cur.execute("SELECT cost FROM items WHERE id=?", (l["item_id"],))
                ir = cur.fetchone()
                unit_cost = _d(ir["cost"]) if ir else 0.0
            line_cost = qty * unit_cost
            total_cost += line_cost
            if line_cost > 0.01 and _row_get(l, "item_id"):
                _la = _resolve_inv_acc_for_line(cur, l["item_id"], company_id, _default_inv_acc)
                _cost_acc_amounts[_la] = _cost_acc_amounts.get(_la, 0.0) + line_cost

        cur.execute("SELECT account_id FROM partners WHERE id=?", (inv["partner_id"],))
        cust = cur.fetchone()
        ar_acc = cust["account_id"] if cust and cust["account_id"] else get_mapping("ar_account", company_id)
        rev_acc, _ = _get_account_or_fallback(cur, "sales_revenue_account", None, company_id)
        cash_acc = get_mapping("cash_account", company_id)
        cogs_acc, _ = _get_account_or_fallback(cur, "cogs_account", None, company_id)
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        desc = f"فاتورة بيع {inv['invoice_no']} - {inv['invoice_date']}"
        payment_type = (inv["payment_type"] or "cash").lower()

        wh_tax = tax_totals.get("withholding_account", 0.0)
        vat_tax = tax_totals.get("vat_output_account", 0.0)
        table_tax = tax_totals.get("table_tax_account", 0.0)

        rate = _d(inv["exchange_rate"]) or 1.0
        curr = inv["currency"] or "EGP"
        
        # قراءة الخصم الإضافي من رأس الفاتورة
        global_disc = _d(_row_get(inv, "global_discount", 0))
        
        # خصم الـ global discount من إجمالي الإيرادات (قبل الضريبة)
        total_untaxed -= global_disc
        total_gross -= global_disc
        net_ar = total_gross - wh_tax
        
        je_lines = []

        if payment_type == "cash":
            je_lines.append({"account_id": cash_acc, "partner_id": inv["partner_id"],
                             "debit": net_ar * rate, "credit": 0, "currency": curr, "exchange_rate": rate, "amount_currency": net_ar, "description": f"نقدي - {desc}"})
        else:
            je_lines.append({"account_id": ar_acc, "partner_id": inv["partner_id"],
                             "debit": net_ar * rate, "credit": 0, "currency": curr, "exchange_rate": rate, "amount_currency": net_ar, "description": f"عميل - {desc}"})

        if wh_tax > 0.01:
            je_lines.append({"account_id": get_mapping("withholding_account", company_id),
                             "partner_id": inv["partner_id"],
                             "debit": wh_tax * rate, "credit": 0, "currency": curr, "exchange_rate": rate, "amount_currency": wh_tax,
                             "description": f"ضريبة استقطاع - {desc}"})

        if total_untaxed > 0.01:
            je_lines.append({"account_id": rev_acc,
                             "debit": 0, "credit": total_untaxed * rate, "currency": curr, "exchange_rate": rate, "amount_currency": -total_untaxed,
                             "description": f"إيراد - {desc}",
                             "analytic_account_id": (l["analytic_account_id"] if "analytic_account_id" in l.keys() else None) if "analytic_account_id" in l.keys() else None})

        if vat_tax > 0.01:
            je_lines.append({"account_id": get_mapping("vat_output_account", company_id),
                             "debit": 0, "credit": vat_tax * rate, "currency": curr, "exchange_rate": rate, "amount_currency": -vat_tax,
                             "description": f"ضريبة قيمة مضافة - {desc}"})

        if table_tax > 0.01:
            je_lines.append({"account_id": get_mapping("table_tax_account", company_id),
                             "partner_id": inv["partner_id"],
                             "debit": 0, "credit": table_tax * rate, "currency": curr, "exchange_rate": rate, "amount_currency": -table_tax,
                             "description": f"ضريبة جدول - {desc}"})

        main_entry_id = post_entry(company_id=company_id, description=desc,
                                   lines=je_lines, source_type="sales_invoice",
                                   source_id=invoice_id, entry_date=inv["invoice_date"],
                                   conn=conn)

        # COGS is now handled automatically by stock_engine.apply_stock_move
        # if total_cost > 0.01 and not has_receipt:
        #     _cogs_je = [{"account_id": cogs_acc, "debit": total_cost, "credit": 0,
        #                  "description": "تكلفة مبيعات"}]
        #     for _acc_id, _amt in _cost_acc_amounts.items():
        #         if _amt > 0.01:
        #             _cogs_je.append({"account_id": _acc_id, "debit": 0, "credit": _amt,
        #                              "description": "صرف مخزون"})
        #     post_entry(company_id, f"تكلفة - {desc}",
        #                _cogs_je,
        #                "sales_invoice_cost", invoice_id, inv["invoice_date"], conn=conn)

        # Stock — إلا لو مرتبط بإذن تسليم
        if not has_receipt and inv["warehouse_id"]:
            for l in lines:
                qty = _d(_row_get(l, "quantity"))
                if qty > 0:
                    apply_stock_move(
                        company_id=company_id, item_id=l["item_id"],
                        source_warehouse_id=inv["warehouse_id"],
                        dest_warehouse_id=None,
                        quantity=qty, unit_cost=_d(_row_get(l, "cost_price")),
                        move_type="out", reference_type="sales_invoice",
                        reference_id=invoice_id, reference_no=inv["invoice_no"],
                        move_date=inv["invoice_date"],
                        notes=f"فاتورة بيع", conn=conn,
                    )

        # رصيد الشريك (صافي)
        if payment_type != "cash":
            cur.execute("UPDATE partners SET balance = COALESCE(balance, 0) + ? WHERE id=?",
                        (net_ar - _d(inv["paid_amount"]), inv["partner_id"]))

        cur.execute("""
            UPDATE sales_invoices SET
                status='posted', journal_entry_id=?,
                total_before_tax=?, total_tax=?, total_after_tax=?,
                posted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (main_entry_id, total_untaxed, sum(tax_totals.values()), total_gross, invoice_id))

        # تحصيل تلقائي للنقدي
        if payment_type == "cash" and _d(inv["paid_amount"]) > 0.01:
            from core.ui_helpers import generate_code_safe
            coll_no = generate_code_safe("collections", "COLL-", company_id, pad=4)
            cur.execute("""
                INSERT INTO collections
                (company_id, collection_no, collection_date, partner_id, invoice_id,
                 amount, currency, payment_type, payment_method, journal_id, status)
                VALUES (?, ?, ?, ?, ?, ?, 'EGP', 'cash', 'cash', ?, 'draft')
            """, (company_id, coll_no, inv["invoice_date"], inv["partner_id"],
                  invoice_id, _d(inv["paid_amount"]), inv["journal_id"]))
            coll_id = cur.lastrowid
            conn.commit()

            from core.accounting_engine import post_collection
            try:
                post_collection(coll_id, company_id)
                print(f"[AUTO] تحصيل نقدي {coll_no} رُحّل تلقائياً (ID={coll_id})")
            except Exception as e:
                print(f"[AUTO] فشل ترحيل التحصيل: {e}")

        _update_payment_state_sales(cur, invoice_id)

        conn.commit()
        return main_entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST SALES RETURN (Odoo 17)
# ============================================================
def post_sales_return(return_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM sales_returns WHERE id=? AND company_id=?", (return_id, company_id))
        ret = cur.fetchone()
        if not ret: raise Exception(f"المرتجع غير موجود (ID={return_id})")
        if ret["status"] == "posted": raise Exception("المرتجع مرحّل بالفعل")

        cur.execute("SELECT * FROM sales_return_lines WHERE return_id=? ORDER BY line_no", (return_id,))
        lines = cur.fetchall()
        if not lines: raise Exception("لا توجد سطور")

        total_untaxed = 0.0
        total_gross = 0.0
        total_cost = 0.0
        tax_totals = {}

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            total_untaxed += calc["base_amount"]
            total_gross += calc["gross_amount"]
            for br in calc["breakdown"]:
                key = br["account_key"]
                tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
            
            qty = _d(_row_get(l, "quantity"))
            unit_cost = _d(_row_get(l, "cost_price"))
            if unit_cost <= 0 and _row_get(l, "item_id"):
                cur.execute("SELECT cost FROM items WHERE id=?", (l["item_id"],))
                ir = cur.fetchone()
                unit_cost = _d(ir["cost"]) if ir else 0.0
            total_cost += qty * unit_cost

        cur.execute("SELECT account_id FROM partners WHERE id=?", (ret["partner_id"],))
        cust = cur.fetchone()
        ar_acc = cust["account_id"] if cust and cust["account_id"] else get_mapping("ar_account", company_id)
        rev_acc, _ = _get_account_or_fallback(cur, "sales_revenue_account", None, company_id)
        cogs_acc, _ = _get_account_or_fallback(cur, "cogs_account", None, company_id)
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        desc = f"مرتجع بيع {ret['return_no']} - {ret['return_date']}"
        wh_tax = tax_totals.get("withholding_account", 0.0)
        vat_tax = tax_totals.get("vat_output_account", 0.0)
        table_tax = tax_totals.get("table_tax_account", 0.0)
        net_ar = total_gross - wh_tax

        je_lines = []
        if total_untaxed > 0.01: je_lines.append({"account_id": rev_acc, "debit": total_untaxed, "credit": 0, "description": f"إيراد مرتجع - {desc}"})
        if vat_tax > 0.01: je_lines.append({"account_id": get_mapping("vat_output_account", company_id), "debit": vat_tax, "credit": 0, "description": f"ضريبة قيمة مضافة - {desc}"})
        if table_tax > 0.01: je_lines.append({"account_id": get_mapping("table_tax_account", company_id), "partner_id": ret["partner_id"], "debit": table_tax, "credit": 0, "description": f"ضريبة جدول - {desc}"})
        je_lines.append({"account_id": ar_acc, "partner_id": ret["partner_id"], "debit": 0, "credit": net_ar, "description": f"عميل مرتجع - {desc}"})
        if wh_tax > 0.01: je_lines.append({"account_id": get_mapping("withholding_account", company_id), "partner_id": ret["partner_id"], "debit": 0, "credit": wh_tax, "description": f"ضريبة استقطاع - {desc}"})

        main_entry_id = post_entry(company_id=company_id, description=desc, lines=je_lines, source_type="sales_return", source_id=return_id, entry_date=ret["return_date"], conn=conn)

        # --- Per-Line Cost Entry ---
        if total_cost > 0.01:
            _ret_je = [{"account_id": cogs_acc, "debit": 0, "credit": total_cost, "description": "تخفيض تكلفة مبيعات"}]
            for l in lines:
                qty = _d(_row_get(l, "quantity"))
                unit_cost = _d(_row_get(l, "cost_price"))
                if unit_cost <= 0 and _row_get(l, "item_id"):
                    cur.execute("SELECT cost FROM items WHERE id=?", (l["item_id"],))
                    ir = cur.fetchone()
                    unit_cost = _d(ir["cost"]) if ir else 0.0
                _cost = qty * unit_cost
                if _cost > 0.01:
                    _line_acc = _resolve_inv_acc_for_line(cur, l["item_id"], company_id, inv_acc)
                    _ana = _row_get(l, "analytic_account_id", None)
                    _ret_je.append({"account_id": _line_acc, "debit": _cost, "credit": 0, "description": "إضافة مخزون", "analytic_account_id": _ana})
            post_entry(company_id, f"تكلفة مرتجع - {desc}", _ret_je, "sales_return_cost", return_id, ret["return_date"], conn=conn)

        from core.stock_engine import apply_stock_move
        _wh_id = ret["warehouse_id"]
        if _wh_id:
            for l in lines:
                qty = _d(_row_get(l, "quantity"))
                if qty > 0:
                    apply_stock_move(company_id=company_id, item_id=l["item_id"], source_warehouse_id=None, dest_warehouse_id=_wh_id, quantity=qty, unit_cost=_d(_row_get(l, "cost_price")), move_type="in", reference_type="sales_return", reference_id=return_id, reference_no=ret["return_no"], move_date=ret["return_date"], notes=f"مرتجع بيع", conn=conn, create_je=False)

        cur.execute("UPDATE partners SET balance = COALESCE(balance, 0) - ? WHERE id=?", (net_ar, ret["partner_id"]))
        cur.execute("UPDATE sales_returns SET status='posted', journal_entry_id=?, total_before_tax=?, total_tax=?, total_amount=? WHERE id=?", (main_entry_id, total_untaxed, sum(tax_totals.values()), net_ar, return_id))
        conn.commit()
        return main_entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _purchase_order_id_for_reference(cur, company_id, reference):
    if not reference:
        return None
    cur.execute("""
        SELECT id FROM purchase_orders
        WHERE company_id=? AND order_no=? AND COALESCE(is_deleted,0)=0
    """, (company_id, str(reference).strip()))
    row = cur.fetchone()
    return row["id"] if row else None


def _purchase_order_id_for_invoice(cur, company_id, invoice):
    receipt_id = _row_get(invoice, "receipt_id", None)
    if receipt_id:
        cur.execute("""
            SELECT purchase_order_id, reference FROM purchase_receipts
            WHERE id=? AND company_id=? AND is_deleted=0
        """, (receipt_id, company_id))
        receipt = cur.fetchone()
        if not receipt:
            raise Exception("إيصال الشراء المرتبط بالفاتورة غير موجود في الشركة")
        if receipt["purchase_order_id"]:
            cur.execute("""
                SELECT id FROM purchase_orders
                WHERE id=? AND company_id=? AND COALESCE(is_deleted,0)=0
            """, (receipt["purchase_order_id"], company_id))
            order = cur.fetchone()
            if not order:
                raise Exception("أمر الشراء المرتبط بإيصال الفاتورة غير موجود في الشركة")
            return order["id"]
        linked_id = _purchase_order_id_for_reference(
            cur, company_id, receipt["reference"])
        if linked_id:
            return linked_id
    return _purchase_order_id_for_reference(
        cur, company_id, _row_get(invoice, "origin", None))


def _purchase_order_id_for_receipt(cur, company_id, receipt):
    order_id = _row_get(receipt, "purchase_order_id", None)
    if order_id:
        cur.execute("""
            SELECT id FROM purchase_orders
            WHERE id=? AND company_id=? AND COALESCE(is_deleted,0)=0
        """, (order_id, company_id))
        order = cur.fetchone()
        if not order:
            raise Exception("أمر الشراء المرتبط بالاستلام غير موجود في الشركة")
        return order["id"]
    return _purchase_order_id_for_reference(
        cur, company_id, _row_get(receipt, "reference", None))


def _update_purchase_order_quantities(
    cur, company_id, order_id, source_lines, quantity_column,
    require_received=False,
):
    if quantity_column not in ("qty_received", "qty_invoiced"):
        raise ValueError(f"Unsupported purchase order quantity: {quantity_column}")
    cur.execute("""
        SELECT id FROM purchase_orders
        WHERE id=? AND company_id=? AND COALESCE(is_deleted,0)=0
    """, (order_id, company_id))
    if not cur.fetchone():
        raise Exception("Purchase order does not belong to this company")

    cur.execute("""
        SELECT id, item_id, quantity,
               COALESCE(qty_received,0) AS qty_received,
               COALESCE(qty_invoiced,0) AS qty_invoiced
        FROM purchase_order_lines
        WHERE order_id=?
        ORDER BY COALESCE(line_no,0), id
    """, (order_id,))
    order_lines = cur.fetchall()
    quantities = {}
    for line in source_lines:
        item_id = line["item_id"]
        quantity = _d(line["quantity"])
        if quantity < 0:
            raise Exception("لا يمكن ربط كمية سالبة بأمر شراء")
        quantities[item_id] = quantities.get(item_id, 0.0) + quantity

    for item_id, quantity in quantities.items():
        remaining = quantity
        matches = [line for line in order_lines if line["item_id"] == item_id]
        for line in matches:
            current = _d(line[quantity_column])
            ordered_remaining = max(_d(line["quantity"]) - current, 0.0)
            if require_received and quantity_column == "qty_invoiced":
                received_remaining = max(
                    _d(line["qty_received"]) - current, 0.0)
                ordered_remaining = min(ordered_remaining, received_remaining)
            applied = min(remaining, ordered_remaining)
            if applied > 0.000001:
                cur.execute(
                    f"UPDATE purchase_order_lines "
                    f"SET {quantity_column}=COALESCE({quantity_column},0)+? "
                    "WHERE id=?",
                    (applied, line["id"]),
                )
                remaining -= applied
            if remaining <= 0.000001:
                break
        if remaining > 0.000001:
            raise Exception(
                f"كمية الصنف {item_id} تتجاوز الكمية المتبقية في أمر الشراء "
                f"({remaining:.2f} زيادة)"
            )

    cur.execute("""
        SELECT COALESCE(SUM(quantity),0) AS ordered,
               COALESCE(SUM(qty_received),0) AS received,
               COALESCE(SUM(qty_invoiced),0) AS invoiced
        FROM purchase_order_lines WHERE order_id=?
    """, (order_id,))
    totals = cur.fetchone()
    if (totals and totals["ordered"] > 0
            and totals["received"] >= totals["ordered"] - 0.01
            and totals["invoiced"] >= totals["ordered"] - 0.01):
        cur.execute("""
            UPDATE purchase_orders SET state='done'
            WHERE id=? AND company_id=?
        """, (order_id, company_id))


def post_purchase_invoice(invoice_id, company_id=1):
    from core.stock_engine import apply_stock_move
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM purchase_invoices WHERE id=? AND company_id=?",
                    (invoice_id, company_id))
        inv = cur.fetchone()
        if not inv:
            raise Exception(f"الفاتورة غير موجودة (ID={invoice_id})")
        if inv["status"] == "posted":
            raise Exception("الفاتورة مرحّلة بالفعل")

        cur.execute("SELECT * FROM purchase_invoice_lines WHERE invoice_id=? ORDER BY line_no",
                    (invoice_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور")

        total_untaxed = 0.0
        total_gross = 0.0
        tax_totals = {}
        _acc_amounts = {}
        _default_inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            total_untaxed += calc["base_amount"]
            total_gross += calc["gross_amount"]
            _line_inv_acc = _resolve_inv_acc_for_line(cur, l["item_id"], company_id, _default_inv_acc)
            _acc_amounts[_line_inv_acc] = _acc_amounts.get(_line_inv_acc, 0.0) + calc["base_amount"]
            for br in calc["breakdown"]:
                key = br["account_key"]
                if key == "vat_output_account":
                    key = "vat_input_account"
                tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]

        # ── حسابات ──
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)
        cash_acc = get_mapping("cash_account", company_id)
        cur.execute("SELECT account_id FROM partners WHERE id=?", (inv["partner_id"],))
        sup = cur.fetchone()
        ap_acc = sup["account_id"] if sup and sup["account_id"] else get_mapping("ap_account", company_id)

        receipt_id = _row_get(inv, "receipt_id", None)
        if receipt_id:
            cur.execute("""
                SELECT status FROM purchase_receipts
                WHERE id=? AND company_id=? AND is_deleted=0
            """, (receipt_id, company_id))
            receipt = cur.fetchone()
            if not receipt or receipt["status"] != "posted":
                raise Exception("يجب ترحيل استلام المشتريات قبل فاتورته")

        desc = f"فاتورة شراء {inv['invoice_no']} - {inv['invoice_date']}"
        payment_type = (inv["payment_type"] or "credit").lower()

        wh_tax = tax_totals.get("withholding_account", 0.0)
        vat_tax = tax_totals.get("vat_input_account", 0.0)
        table_tax = tax_totals.get("table_tax_account", 0.0)

        rate = _d(inv["exchange_rate"]) or 1.0
        curr = inv["currency"] or "EGP"
        
        net_ap = total_gross - wh_tax
        je_lines = []

        # [Script 80] Dr Inventory OR GRNI per line
        has_receipt = bool(receipt_id)
        grni_acc = get_mapping("grni_account", company_id) or get_mapping("stock_input_account", company_id)
        if has_receipt and not grni_acc:
            raise Exception("لا يوجد حساب GRNI / Stock Input لفاتورة استلام مرحّلة")
        
        for l in lines:
            _taxes = _load_taxes(cur, _get_line_tax_ids(l))
            _calc = _calculate_line_taxes(l, _taxes)
            _line_acc = _resolve_inv_acc_for_line(cur, l["item_id"], company_id, inv_acc)
            _ana = _row_get(l, "analytic_account_id", None)
            
            # If invoice is linked to a receipt, debit GRNI, else debit Inventory
            dr_acc = grni_acc if has_receipt and grni_acc else _line_acc
            
            if _calc["base_amount"] > 0.01:
                je_lines.append({"account_id": dr_acc,
                                 "debit": _calc["base_amount"], "credit": 0,
                                 "description": f"مخزون/استلام - {desc}",
                                 "analytic_account_id": _ana,
                                 "currency": curr, "exchange_rate": rate, "amount_currency": _calc["base_amount"]})

        # Dr VAT Input
        if vat_tax > 0.01:
            je_lines.append({"account_id": get_mapping("vat_input_account", company_id),
                             "partner_id": inv["partner_id"],
                             "debit": vat_tax * rate, "credit": 0, "currency": curr, "exchange_rate": rate, "amount_currency": vat_tax,
                             "description": f"ضريبة مدخلات - {desc}"})

        # Dr Table Tax
        if table_tax > 0.01:
            je_lines.append({"account_id": get_mapping("table_tax_account", company_id),
                             "partner_id": inv["partner_id"],
                             "debit": table_tax * rate, "credit": 0, "currency": curr, "exchange_rate": rate, "amount_currency": table_tax,
                             "description": f"ضريبة جدول - {desc}"})

        # Cr AP أو Cash
        if payment_type == "cash":
            je_lines.append({"account_id": cash_acc, "partner_id": inv["partner_id"],
                             "debit": 0, "credit": net_ap * rate, "currency": curr, "exchange_rate": rate, "amount_currency": -net_ap,
                             "description": f"نقدي - {desc}"})
        else:
            je_lines.append({"account_id": ap_acc, "partner_id": inv["partner_id"],
                             "debit": 0, "credit": net_ap * rate, "currency": curr, "exchange_rate": rate, "amount_currency": -net_ap,
                             "description": f"مورد - {desc}"})

        # Cr WH
        if wh_tax > 0.01:
            je_lines.append({"account_id": get_mapping("withholding_account", company_id),
                             "partner_id": inv["partner_id"],
                             "debit": 0, "credit": wh_tax * rate, "currency": curr, "exchange_rate": rate, "amount_currency": -wh_tax,
                             "description": f"ضريبة استقطاع - {desc}"})

        main_entry_id = post_entry(company_id=company_id, description=desc,
                                   lines=je_lines, source_type="purchase_invoice",
                                   source_id=invoice_id, entry_date=inv["invoice_date"],
                                   conn=conn)

        # ── [v13] المصروفات الإضافية — تُضاف للمخزون ──
        extra_amt = _d(_row_get(inv, "extra_expenses", 0))
        landed_unit_cost_by_line = {}
        if extra_amt > 0.01:
            exp_bearer = _row_get(inv, "expense_bearer", "company") or "company"
            exp_pay_type = _row_get(inv, "expenses_payment_type", "cash") or "cash"
            if exp_bearer == "company":
                # Dr Inventory / Cr Cash or AP
                extra_lines = [
                    {"account_id": inv_acc, "partner_id": inv["partner_id"],
                     "debit": extra_amt, "credit": 0,
                     "description": f"مصروفات إضافية - {desc}"},
                ]
                if exp_pay_type == "cash":
                    extra_lines.append({"account_id": cash_acc, "partner_id": inv["partner_id"],
                                        "debit": 0, "credit": extra_amt,
                                        "description": f"نقدي مصاريف - {desc}"})
                else:
                    extra_lines.append({"account_id": ap_acc, "partner_id": inv["partner_id"],
                                        "debit": 0, "credit": extra_amt,
                                        "description": f"مورد مصاريف - {desc}"})
                post_entry(company_id, f"مصروفات إضافية - {desc}", extra_lines,
                           "purchase_invoice_extra", invoice_id, inv["invoice_date"],
                           conn=conn)

                # [Script 98] Distribute Cost to Items (Landed Costs)
                dist_method = _row_get(inv, "distribution_method", "by_value") or "by_value"
                total_base = sum(_d(_row_get(l, "quantity")) * _d(_row_get(l, "unit_price")) for l in lines)
                total_qty = sum(_d(_row_get(l, "quantity")) for l in lines)
                
                for l in lines:
                    qty = _d(_row_get(l, "quantity"))
                    line_base = qty * _d(_row_get(l, "unit_price"))
                    if qty <= 0: continue
                    
                    if dist_method == "by_qty":
                        share = (qty / total_qty) * extra_amt if total_qty > 0 else 0
                    else: # by_value
                        share = (line_base / total_base) * extra_amt if total_base > 0 else 0
                        
                    if share > 0.01:
                        cost_increase = share / qty
                        landed_unit_cost_by_line[l["id"]] = cost_increase
                        # Update item cost (for average/standard)
                        cur.execute(
                            "UPDATE items SET cost = cost + ? "
                            "WHERE id=? AND company_id=?",
                            (cost_increase, l["item_id"], company_id),
                        )
                        
                        # Direct invoices have not created their stock layer yet;
                        # linked receipts need a separate adjustment until their
                        # consumed/remaining quantities can be revalued precisely.
                        if receipt_id:
                            cur.execute("""
                                INSERT INTO stock_valuation_layer
                                (company_id, item_id, stock_move_id, quantity,
                                 unit_cost, value, remaining_qty, remaining_value,
                                 description, source_type, source_id, valuation_date)
                                VALUES (?, ?, NULL, 0, ?, ?, 0, ?, ?,
                                        'landed_cost', ?, ?)
                            """, (
                                company_id, l["item_id"], cost_increase, share,
                                share, f"Landed Cost - {desc}", invoice_id,
                                inv["invoice_date"],
                            ))

        # Stock
        if not _row_get(inv, "receipt_id", None) and inv["warehouse_id"]:
            for l in lines:
                qty = _d(_row_get(l, "quantity"))
                if qty > 0:
                    apply_stock_move(
                        company_id=company_id, item_id=l["item_id"],
                        source_warehouse_id=None, dest_warehouse_id=inv["warehouse_id"],
                        quantity=qty,
                        unit_cost=(
                            _d(_row_get(l, "unit_price"))
                            + _d(landed_unit_cost_by_line.get(l["id"], 0))
                        ),
                        move_type="in", reference_type="purchase_invoice",
                        reference_id=invoice_id, reference_no=inv["invoice_no"],
                        move_date=inv["invoice_date"],
                        notes=f"فاتورة شراء", conn=conn, create_je=False,
                    )

        if payment_type != "cash":
            cur.execute("UPDATE partners SET balance = COALESCE(balance, 0) + ? WHERE id=?",
                        (net_ap - _d(inv["paid_amount"]), inv["partner_id"]))

        cur.execute("""
            UPDATE purchase_invoices SET
                status='posted', journal_entry_id=?,
                untaxed_amount=?, tax_amount=?, total_amount=?,
                posted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (main_entry_id, total_untaxed, sum(tax_totals.values()), total_gross, invoice_id))

        _update_payment_state_purchase(cur, invoice_id)
        po_id = _purchase_order_id_for_invoice(cur, company_id, inv)
        if po_id:
            _update_purchase_order_quantities(
                cur, company_id, po_id, lines, "qty_invoiced",
                require_received=has_receipt,
            )

        conn.commit()
        return main_entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST SUPPLIER PAYMENT (Odoo 17)
# ============================================================
def post_supplier_payment(payment_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM supplier_payments WHERE id=? AND company_id=?",
                    (payment_id, company_id))
        pay = cur.fetchone()
        if not pay:
            raise Exception(f"سداد المورد غير موجود (ID={payment_id})")
        if pay["status"] == "posted":
            raise Exception("السداد مرحّل بالفعل")

        amount = _d(pay["amount"])
        if amount <= 0.01:
            raise Exception("المبلغ صفر أو سالب")

        cur.execute("SELECT account_id FROM partners WHERE id=?", (pay["partner_id"],))
        sup = cur.fetchone()
        ap_acc = sup["account_id"] if sup and sup["account_id"] else get_mapping("ap_account", company_id)
        if not ap_acc:
            raise Exception("ap_account غير موجود")

        method = (pay["payment_method"] or "cash").lower()
        if method == "cash":
            credit_acc = get_mapping("cash_account", company_id)
        else:
            credit_acc = get_mapping("bank_account", company_id)
        if not credit_acc:
            raise Exception(f"لا يوجد حساب مناسب لطريقة: {method}")

        desc = f"سداد مورد {pay['payment_no']} - {pay['payment_date']}"

        # [Script 86] Correct Exchange Difference Math
        pay_rate = _d(_row_get(pay, "exchange_rate", 1.0))
        inv_rate = pay_rate
        if pay["invoice_id"]:
            cur.execute("SELECT exchange_rate FROM purchase_invoices WHERE id=?", (pay["invoice_id"],))
            inv_row = cur.fetchone()
            if inv_row and inv_row["exchange_rate"]:
                inv_rate = _d(inv_row["exchange_rate"])

        base_amount = amount * pay_rate          # Amount paid in EGP
        inv_base_amount = amount * inv_rate      # Amount owed in EGP

        je_lines = [
            {"account_id": ap_acc, "partner_id": pay["partner_id"],
             "debit": inv_base_amount, "credit": 0, "description": f"سداد - {desc}"},
            {"account_id": credit_acc, "debit": 0, "credit": base_amount,
             "description": f"خزينة/بنك - {desc}"},
        ]

        fx_acc = get_mapping("exchange_difference_account", company_id)
        if fx_acc and abs(inv_base_amount - base_amount) > 0.01:
            fx_diff = inv_base_amount - base_amount
            if fx_diff > 0:
                # Gain for us (we pay less than we owe)
                je_lines.append({"account_id": fx_acc, "debit": 0, "credit": fx_diff, "description": f"فرق عملة (ربح) - {desc}"})
            else:
                # Loss for us (we pay more than we owe)
                je_lines.append({"account_id": fx_acc, "debit": abs(fx_diff), "credit": 0, "description": f"فرق عملة (خسارة) - {desc}"})

        entry_id = post_entry(
            company_id=company_id, description=desc,
            lines=je_lines,
            source_type="supplier_payment", source_id=payment_id,
            entry_date=pay["payment_date"], conn=conn,
        )

        cur.execute("UPDATE partners SET balance = COALESCE(balance, 0) - ? WHERE id=?",
                    (amount, pay["partner_id"]))

        if pay["invoice_id"]:
            cur.execute("UPDATE purchase_invoices SET paid_amount = COALESCE(paid_amount, 0) + ? "
                        "WHERE id=?", (amount, pay["invoice_id"]))
            _update_payment_state_purchase(cur, pay["invoice_id"])

        cur.execute("""
            UPDATE supplier_payments SET
                status='posted', journal_entry_id=?, posted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (entry_id, payment_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST PURCHASE RETURN (Odoo 17) — [v13] إصلاح جوهري
# ============================================================
def post_purchase_return(return_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM purchase_returns WHERE id=? AND company_id=?", (return_id, company_id))
        ret = cur.fetchone()
        if not ret: raise Exception(f"المرتجع غير موجود (ID={return_id})")
        if ret["status"] == "posted": raise Exception("المرتجع مرحّل بالفعل")

        cur.execute("SELECT * FROM purchase_return_lines WHERE return_id=? ORDER BY line_no", (return_id,))
        lines = cur.fetchall()
        if not lines: raise Exception("لا توجد سطور")

        total_untaxed = 0.0
        total_gross = 0.0
        tax_totals = {}

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            total_untaxed += calc["base_amount"]
            total_gross += calc["gross_amount"]
            for br in calc["breakdown"]:
                key = br["account_key"]
                if key == "vat_output_account": key = "vat_input_account"
                tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]

        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)
        grni_acc = get_mapping("grni_account", company_id) or get_mapping("stock_input_account", company_id)
        cur.execute("SELECT account_id FROM partners WHERE id=?", (ret["partner_id"],))
        sup = cur.fetchone()
        ap_acc = sup["account_id"] if sup and sup["account_id"] else get_mapping("ap_account", company_id)

        desc = f"مرتجع شراء {ret['return_no']} - {ret['return_date']}"
        wh_tax = tax_totals.get("withholding_account", 0.0)
        vat_tax = tax_totals.get("vat_input_account", 0.0)
        table_tax = tax_totals.get("table_tax_account", 0.0)
        net_ap = total_gross - wh_tax

        je_lines = []
        # Debit AP (or supplier account), Credit Inventory & Taxes
        je_lines.append({"account_id": ap_acc, "partner_id": ret["partner_id"], "debit": net_ap, "credit": 0, "description": f"مورد مرتجع - {desc}"})
        if wh_tax > 0.01: je_lines.append({"account_id": get_mapping("withholding_account", company_id), "partner_id": ret["partner_id"], "debit": wh_tax, "credit": 0, "description": f"ضريبة استقطاع - {desc}"})
        
        # Credit Inventory (or GRNI)
        if _row_get(ret, "invoice_id") and not grni_acc:
            raise Exception("لا يوجد حساب GRNI / Stock Input لمرتجع فاتورة مشتريات")
        ret_inv_acc = grni_acc if _row_get(ret, "invoice_id") else inv_acc
        if total_untaxed > 0.01: je_lines.append({"account_id": ret_inv_acc, "debit": 0, "credit": total_untaxed, "description": f"مخزون مرتجع - {desc}"})
        
        if vat_tax > 0.01: je_lines.append({"account_id": get_mapping("vat_input_account", company_id), "debit": 0, "credit": vat_tax, "description": f"ضريبة مدخلات - {desc}"})
        if table_tax > 0.01: je_lines.append({"account_id": get_mapping("table_tax_account", company_id), "debit": 0, "credit": table_tax, "description": f"ضريبة جدول - {desc}"})

        from core.stock_engine import apply_stock_move
        _wh_id = ret["warehouse_id"]
        fifo_return_value = 0.0
        for line in lines:
            qty = _d(_row_get(line, "quantity"))
            if qty < 0:
                raise Exception("كمية مرتجع الشراء لا يمكن أن تكون سالبة")
            if qty <= 0:
                continue
            if not _wh_id:
                raise Exception("مرتجع الشراء يحتاج إلى مخزن مصدر")
            fifo_return_value += _d(apply_stock_move(
                company_id=company_id, item_id=line["item_id"],
                source_warehouse_id=_wh_id, dest_warehouse_id=None,
                quantity=qty, unit_cost=_d(_row_get(line, "unit_price")),
                move_type="out", reference_type="purchase_return",
                reference_id=return_id, reference_no=ret["return_no"],
                move_date=ret["return_date"], notes="مرتجع شراء",
                conn=conn, create_je=False,
            ))
        if abs(fifo_return_value - total_untaxed) > 0.01:
            raise Exception(
                "قيمة مرتجع الشراء لا تطابق تكلفة FIFO للمخزون. "
                "تم إلغاء الترحيل لعدم ضبط حساب فروق سعر المشتريات."
            )

        main_entry_id = post_entry(company_id=company_id, description=desc, lines=je_lines, source_type="purchase_return", source_id=return_id, entry_date=ret["return_date"], conn=conn)

        # --- Per-Line Inventory Entry ---
        # MOVED to stock_engine (Script 77)
        # if total_untaxed > 0.01:
        #     _ret_je = [{"account_id": grni_acc, "debit": total_untaxed, "credit": 0, "description": "مرتجع مخزون"}]
        #     for l in lines:
        #         _taxes = _load_taxes(cur, _get_line_tax_ids(l))
        #         _calc = _calculate_line_taxes(l, _taxes)
        #         _line_acc = _resolve_inv_acc_for_line(cur, l["item_id"], company_id, inv_acc)
        #         _ana = _row_get(l, "analytic_account_id", None)
        #         if _calc["base_amount"] > 0.01:
        #             _ret_je.append({"account_id": _line_acc, "debit": 0, "credit": _calc["base_amount"], "description": "خصم مخزون", "analytic_account_id": _ana})
        #     post_entry(company_id, f"تكلفة مرتجع شراء - {desc}", _ret_je, "purchase_return_cost", return_id, ret["return_date"], conn=conn)

        cur.execute("UPDATE partners SET balance = COALESCE(balance, 0) - ? WHERE id=?", (net_ap, ret["partner_id"]))
        cur.execute("UPDATE purchase_returns SET status='posted', journal_entry_id=?, untaxed_amount=?, tax_amount=?, net_amount=? WHERE id=?", (main_entry_id, total_untaxed, sum(tax_totals.values()), net_ap, return_id))
        conn.commit()
        return main_entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _validate_delivery_serial(cur, company_id, item_id, warehouse_id, serial_no):
    cur.execute("""
        SELECT id, item_id, status, warehouse_id FROM item_serials
        WHERE company_id=? AND serial_no=? AND is_deleted=0
    """, (company_id, serial_no))
    serial = cur.fetchone()
    if not serial:
        raise ValueError(f"السيريال '{serial_no}' غير موجود")
    if serial["item_id"] != item_id:
        raise ValueError(f"السيريال '{serial_no}' لا يخص الصنف المحدد")
    if serial["warehouse_id"] != warehouse_id:
        raise ValueError(f"السيريال '{serial_no}' ليس في مخزن إذن التسليم")
    if serial["status"] != "in_stock":
        raise ValueError(f"السيريال '{serial_no}' حالته '{serial['status']}'")
    return serial["id"]


def post_receipt_note(note_id, company_id=1, user_id=None):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM receipt_notes WHERE id=? AND company_id=? AND is_deleted=0",
                    (note_id, company_id))
        note = cur.fetchone()
        if not note:
            raise Exception(f"الإذن غير موجود (ID={note_id})")
        if note["status"] == "posted":
            return note["journal_entry_id"]

        cur.execute("SELECT * FROM receipt_note_lines WHERE note_id=?", (note_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور")

        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)
        cogs_acc = get_mapping("cogs_account", company_id)
        if not cogs_acc:
            raise Exception("cogs_account غير معرّف")

        warehouse_id = note["warehouse_id"]

        # ── 1. تحقق من المخزون ──
        seen_serials = set()
        serial_actions = []
        line_costs = []

        for idx, l in enumerate(lines, 1):
            qty = _d(l["quantity"])
            if qty <= 0:
                raise ValueError(f"السطر {idx}: الكمية > 0")

            cur.execute("""
                SELECT id, cost, has_serial, name, stock
                FROM items WHERE id=? AND company_id=? AND is_deleted=0
            """, (l["item_id"], company_id))
            item = cur.fetchone()
            if not item:
                raise ValueError(f"السطر {idx}: الصنف غير موجود")

            # التحقق من warehouse_stock
            wh_available = 0.0
            if warehouse_id:
                cur.execute("""
                    SELECT COALESCE(quantity, 0) AS q FROM warehouse_stock
                    WHERE company_id=? AND warehouse_id=? AND item_id=?
                """, (company_id, warehouse_id, l["item_id"]))
                _ws = cur.fetchone()
                if _ws:
                    wh_available = _d(_ws["q"])

            if wh_available < qty - 0.01:
                raise ValueError(
                    f"السطر {idx} ({item['name']}): المخزون غير كافٍ في المخزن "
                    f"(المتاح={wh_available:,.2f}، المطلوب={qty:,.2f})"
                )

            cost = _d(item["cost"])
            line_costs.append((l, item, cost, qty))

            if item["has_serial"]:
                if not warehouse_id:
                    raise ValueError(
                        f"السطر {idx}: يجب تحديد مخزن إذن التسليم للصنف ذي السيريال"
                    )
                serials = _split_serials(l["serial_nos"])
                if abs(qty - round(qty)) > 0.01:
                    raise ValueError(
                        f"السطر {idx}: كمية الصنف ذي السيريال يجب أن تكون عددًا صحيحًا"
                    )
                if len(serials) != int(round(qty)):
                    raise ValueError(
                        f"السطر {idx}: السيريالات ({len(serials)}) ≠ الكمية "
                        f"({int(round(qty))})"
                    )
                for sn in serials:
                    if sn in seen_serials:
                        raise ValueError(f"السطر {idx}: السيريال '{sn}' مكرر")
                    seen_serials.add(sn)

                    try:
                        serial_id = _validate_delivery_serial(
                            cur, company_id, l["item_id"], warehouse_id, sn)
                    except ValueError as exc:
                        raise ValueError(f"السطر {idx}: {exc}") from exc
                    serial_actions.append((serial_id, sn, idx, l["item_id"]))

        # ── 2. تنفيذ حركات المخزون ──
        total_cost = 0.0
        from core.stock_engine import apply_stock_move

        for l, item, cost, qty in line_costs:
            total_cost += qty * cost
            if warehouse_id:
                apply_stock_move(
                    company_id=company_id,
                    item_id=l["item_id"],
                    source_warehouse_id=warehouse_id,
                    dest_warehouse_id=None,
                    quantity=qty,
                    unit_cost=cost,
                    move_type="out",
                    reference_type="receipt_note",
                    reference_id=note_id,
                    reference_no=note["note_no"],
                    move_date=note["note_date"],
                    notes=f"إذن تسليم {note['note_no']}",
                    conn=conn,
                )

        for ser_id, sn, line_idx, item_id in serial_actions:
            cur.execute("""
                UPDATE item_serials
                SET status='sold', receipt_note_id=?, warehouse_id=?
                WHERE id=? AND company_id=? AND item_id=? AND warehouse_id=?
                  AND status='in_stock'
            """, (
                note_id, warehouse_id, ser_id, company_id, item_id,
                warehouse_id,
            ))
            if cur.rowcount != 1:
                raise RuntimeError(f"السطر {line_idx}: فشل تحديث السيريال '{sn}'")

        # ── 3. القيد يتم إنشاؤه تلقائياً من stock_engine ──
        entry_id = None
        # if total_cost > 0.01:
        #     entry_id = post_entry(
        #         company_id, f"إذن تسليم {note['note_no']}",
        #         [
        #             {"account_id": cogs_acc, "debit": total_cost, "credit": 0,
        #              "description": "تكلفة مبيعات"},
        #             {"account_id": inv_acc, "debit": 0, "credit": total_cost,
        #              "description": "صرف مخزون"},
        #         ],
        #         "receipt_note", note_id, note["note_date"], conn=conn,
        #     )

        cur.execute("""
            UPDATE receipt_notes SET status='posted', journal_entry_id=?
            WHERE id=?
        """, (entry_id, note_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST COLLECTION
# ============================================================
def post_collection(collection_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM collections WHERE id=? AND company_id=?",
                    (collection_id, company_id))
        col = cur.fetchone()
        if not col:
            raise Exception(f"التحصيل غير موجود (ID={collection_id})")
        if col["status"] == "posted":
            raise Exception("التحصيل مرحّل بالفعل")

        amount = _d(col["amount"])
        if amount <= 0.01:
            raise Exception("المبلغ صفر أو سالب")

        ptype = (col["payment_type"] or "cash").lower()

        cur.execute("SELECT account_id FROM partners WHERE id=?", (col["partner_id"],))
        cust = cur.fetchone()
        ar_acc = cust["account_id"] if cust and cust["account_id"] else get_mapping("ar_account", company_id)
        if not ar_acc:
            raise Exception("ar_account غير موجود")

        if ptype == "cash":
            debit_acc = get_mapping("cash_account", company_id)
        else:
            debit_acc = get_mapping("bank_account", company_id)

        if not debit_acc:
            raise Exception(f"لا يوجد حساب مناسب لطريقة: {ptype}")

        desc = f"تحصيل {col['collection_no']} - {col['collection_date']}"

        # [Script 86] Correct Exchange Difference Math
        pay_rate = _d(_row_get(col, "exchange_rate", 1.0))
        inv_rate = pay_rate
        if col["invoice_id"]:
            cur.execute("SELECT exchange_rate FROM sales_invoices WHERE id=?", (col["invoice_id"],))
            inv_row = cur.fetchone()
            if inv_row and inv_row["exchange_rate"]:
                inv_rate = _d(inv_row["exchange_rate"])

        base_amount = amount * pay_rate          # Amount paid in EGP
        inv_base_amount = amount * inv_rate      # Amount owed in EGP

        je_lines = [
            {"account_id": debit_acc, "debit": base_amount, "credit": 0,
             "description": f"خزينة/بنك - {desc}"},
            {"account_id": ar_acc, "partner_id": col["partner_id"],
             "debit": 0, "credit": inv_base_amount,
             "description": f"عميل - {desc}"},
        ]

        fx_acc = get_mapping("exchange_difference_account", company_id)
        if fx_acc and abs(inv_base_amount - base_amount) > 0.01:
            fx_diff = inv_base_amount - base_amount
            if fx_diff > 0:
                # Loss (Debit FX)
                je_lines.append({"account_id": fx_acc, "debit": fx_diff, "credit": 0, "description": f"فرق عملة (خسارة) - {desc}"})
            else:
                # Gain (Credit FX)
                je_lines.append({"account_id": fx_acc, "debit": 0, "credit": abs(fx_diff), "description": f"فرق عملة (ربح) - {desc}"})

        entry_id = post_entry(
            company_id=company_id, description=desc,
            lines=je_lines,
            source_type="collection", source_id=collection_id,
            entry_date=col["collection_date"], conn=conn,
        )

        cur.execute("UPDATE partners SET balance = COALESCE(balance, 0) - ? WHERE id=?",
                    (amount, col["partner_id"]))

        if col["invoice_id"]:
            cur.execute("UPDATE sales_invoices SET paid_amount = COALESCE(paid_amount, 0) + ? "
                        "WHERE id=?", (amount, col["invoice_id"]))
            _update_payment_state_sales(cur, col["invoice_id"])

        cur.execute("""
            UPDATE collections SET
                status='posted', journal_entry_id=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (entry_id, collection_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# CASH — Receipt / Payment / Transfer
# ============================================================
def post_cash_receipt(receipt_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM cash_receipts WHERE id=? AND company_id=?",
                    (receipt_id, company_id))
        rcpt = cur.fetchone()
        if not rcpt:
            raise Exception(f"إيصال القبض غير موجود (ID={receipt_id})")
        if rcpt["status"] == "posted":
            raise Exception("الإيصال مرحّل بالفعل")

        amount = _d(rcpt["amount"])
        if amount <= 0.01:
            raise Exception("المبلغ صفر أو سالب")

        cur.execute("SELECT account_id FROM banks WHERE id=?", (rcpt["bank_id"],))
        row = cur.fetchone()
        debit_acc = row["account_id"] if row and row["account_id"] else get_mapping("cash_account", company_id)
        if not debit_acc:
            raise Exception("لا يوجد حساب خزينة/بنك")

        credit_acc = rcpt["account_id"]
        if not credit_acc:
            raise Exception("account_id غير محدد")

        desc = f"إيصال قبض {rcpt['receipt_no']} - {rcpt['receipt_date']}"

        entry_id = post_entry(
            company_id=company_id, description=desc,
            lines=[
                {"account_id": debit_acc, "debit": amount, "credit": 0,
                 "description": f"خزينة - {desc}"},
                {"account_id": credit_acc, "debit": 0, "credit": amount,
                 "description": f"دائن - {desc}"},
            ],
            source_type="cash_receipt", source_id=receipt_id,
            entry_date=rcpt["receipt_date"], conn=conn,
        )

        cur.execute("UPDATE banks SET current_balance = COALESCE(current_balance, 0) + ? "
                    "WHERE id=?", (amount, rcpt["bank_id"]))
        cur.execute("UPDATE cash_receipts SET status='posted', journal_entry_id=? WHERE id=?",
                    (entry_id, receipt_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_cash_payment(payment_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM cash_payments WHERE id=? AND company_id=?",
                    (payment_id, company_id))
        pay = cur.fetchone()
        if not pay:
            raise Exception(f"إذن الصرف غير موجود (ID={payment_id})")
        if pay["status"] == "posted":
            raise Exception("الإذن مرحّل بالفعل")

        amount = _d(pay["amount"])
        if amount <= 0.01:
            raise Exception("المبلغ صفر أو سالب")

        cur.execute("SELECT account_id FROM banks WHERE id=?", (pay["bank_id"],))
        row = cur.fetchone()
        credit_acc = row["account_id"] if row and row["account_id"] else get_mapping("cash_account", company_id)
        if not credit_acc:
            raise Exception("لا يوجد حساب خزينة/بنك")

        debit_acc = pay["account_id"]
        if not debit_acc:
            raise Exception("account_id غير محدد")

        desc = f"إذن صرف {pay['payment_no']} - {pay['payment_date']}"

        entry_id = post_entry(
            company_id=company_id, description=desc,
            lines=[
                {"account_id": debit_acc, "debit": amount, "credit": 0,
                 "description": f"مصروف - {desc}"},
                {"account_id": credit_acc, "debit": 0, "credit": amount,
                 "description": f"خزينة - {desc}"},
            ],
            source_type="cash_payment", source_id=payment_id,
            entry_date=pay["payment_date"], conn=conn,
        )

        cur.execute("UPDATE banks SET current_balance = COALESCE(current_balance, 0) - ? "
                    "WHERE id=?", (amount, pay["bank_id"]))
        cur.execute("UPDATE cash_payments SET status='posted', journal_entry_id=? WHERE id=?",
                    (entry_id, payment_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_cash_transfer(transfer_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM cash_transfers WHERE id=? AND company_id=?",
                    (transfer_id, company_id))
        trf = cur.fetchone()
        if not trf:
            raise Exception(f"التحويل غير موجود (ID={transfer_id})")
        if trf["status"] == "posted":
            raise Exception("التحويل مرحّل بالفعل")

        amount = _d(trf["amount"])
        if amount <= 0.01:
            raise Exception("المبلغ صفر أو سالب")

        cur.execute("SELECT account_id FROM banks WHERE id=?", (trf["from_bank_id"],))
        from_row = cur.fetchone()
        if not from_row or not from_row["account_id"]:
            raise Exception("حساب المصدر غير موجود")

        cur.execute("SELECT account_id FROM banks WHERE id=?", (trf["to_bank_id"],))
        to_row = cur.fetchone()
        if not to_row or not to_row["account_id"]:
            raise Exception("حساب المستلم غير موجود")

        desc = f"تحويل داخلي {trf['transfer_no']} - {trf['transfer_date']}"

        entry_id = post_entry(
            company_id=company_id, description=desc,
            lines=[
                {"account_id": to_row["account_id"], "debit": amount, "credit": 0,
                 "description": f"مستلم - {desc}"},
                {"account_id": from_row["account_id"], "debit": 0, "credit": amount,
                 "description": f"محول - {desc}"},
            ],
            source_type="cash_transfer", source_id=transfer_id,
            entry_date=trf["transfer_date"], conn=conn,
        )

        cur.execute("UPDATE banks SET current_balance = COALESCE(current_balance, 0) - ? "
                    "WHERE id=?", (amount, trf["from_bank_id"]))
        cur.execute("UPDATE banks SET current_balance = COALESCE(current_balance, 0) + ? "
                    "WHERE id=?", (amount, trf["to_bank_id"]))
        cur.execute("UPDATE cash_transfers SET status='posted', journal_entry_id=? WHERE id=?",
                    (entry_id, transfer_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# REPORTS
# ============================================================
def get_trial_balance(company_id=1, from_date=None, to_date=None, include_zero=False):
    conn = get_conn()
    cur = conn.cursor()
    try:
        sql = """
            SELECT coa.id AS account_id, coa.code, coa.name, coa.account_type,
                   coa.account_nature,
                   COALESCE(SUM(jl.debit), 0) AS total_debit,
                   COALESCE(SUM(jl.credit), 0) AS total_credit,
                   COALESCE(SUM(jl.debit - jl.credit), 0) AS balance
            FROM chart_of_accounts coa
            LEFT JOIN journal_lines jl ON jl.account_id = coa.id
            LEFT JOIN journal_entries je ON jl.entry_id = je.id AND je.status = 'posted'
            WHERE coa.company_id = ? AND coa.is_active = 1
              AND coa.is_deleted = 0 AND coa.is_group = 0
        """
        params = [company_id]
        if from_date:
            sql += " AND (je.entry_date IS NULL OR je.entry_date >= ?)"
            params.append(from_date)
        if to_date:
            sql += " AND (je.entry_date IS NULL OR je.entry_date <= ?)"
            params.append(to_date)
        sql += " GROUP BY coa.id"
        if not include_zero:
            sql += " HAVING total_debit > 0 OR total_credit > 0"
        sql += " ORDER BY coa.code"

        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_balance_sheet(company_id=1, as_of_date=None):
    if not as_of_date:
        as_of_date = _today()
    rows = get_trial_balance(company_id, to_date=as_of_date, include_zero=False)
    assets = [r for r in rows if r["account_type"] == "asset"]
    liabilities = [r for r in rows if r["account_type"] == "liability"]
    equity = [r for r in rows if r["account_type"] == "equity"]
    revenues = sum(r["balance"] * -1 for r in rows if r["account_type"] == "revenue")
    expenses = sum(r["balance"] for r in rows if r["account_type"] == "expense")
    net_profit = revenues - expenses

    # ── Double-count guard ──
    # If any equity account whose code starts with '320' has a non-zero
    # balance, the year-end close has already moved this year's P&L into
    # that account. In that case, adding net_profit to total_equity AGAIN
    # would inflate it. So we set the contribution to 0.
    closed_balance = sum(
        (r["balance"] * -1) for r in equity
        if str(r.get("code", "")).startswith("320") and abs(r["balance"]) > 0.01
    )
    if abs(closed_balance) > 0.01:
        net_profit_contribution = 0.0
    else:
        net_profit_contribution = net_profit

    return {
        "as_of_date": as_of_date,
        "assets": assets, "liabilities": liabilities, "equity": equity,
        "net_profit": net_profit,
        "net_profit_contribution": net_profit_contribution,
        "total_assets": sum(r["balance"] for r in assets),
        "total_liabilities": sum(r["balance"] * -1 for r in liabilities),
        "total_equity": sum(r["balance"] * -1 for r in equity) + net_profit_contribution,
    }


def get_income_statement(company_id=1, from_date=None, to_date=None):
    rows = get_trial_balance(company_id, from_date, to_date, include_zero=False)
    revenues = [r for r in rows if r["account_type"] == "revenue"]
    expenses = [r for r in rows if r["account_type"] == "expense"]
    total_rev = sum(r["balance"] * -1 for r in revenues)
    total_exp = sum(r["balance"] for r in expenses)
    return {
        "from_date": from_date, "to_date": to_date,
        "revenues": revenues, "expenses": expenses,
        "total_revenues": total_rev, "total_expenses": total_exp,
        "net_profit": total_rev - total_exp,
    }


# ============================================================
# VERIFICATION
# ============================================================
def verify_accounting_engine_module():
    required = [
        "_d", "_today", "_split_serials", "_resolve_account",
        "_get_period_fiscal", "_row_get",
        "get_mapping", "get_mapping_account", "set_mapping", "list_mappings",
        "_update_payment_state_purchase", "_update_payment_state_sales",
        "_get_account_or_fallback", "_generate_entry_no",
        "_load_taxes", "_calculate_line_taxes", "_get_line_tax_ids",
        "post_entry", "reverse_entry",
        "post_sales_invoice", "post_sales_return",
        "post_purchase_invoice", "post_supplier_payment", "post_purchase_return",
        "post_collection", "post_receipt_note",
        "post_cash_receipt", "post_cash_payment", "post_cash_transfer",
        "get_trial_balance", "get_balance_sheet", "get_income_statement",
    ]
    return [fn for fn in required if fn not in globals()]


# ============================================================
# POST PURCHASE RECEIPT (Odoo 17 — الاستلام قبل الفاتورة)
# ============================================================
def post_purchase_receipt(receipt_id, company_id=1):
    """
    ترحيل استلام مشتريات (Odoo 17: stock.picking incoming).

    القيد المحاسبي (Anglo-Saxon):
        Dr. Inventory (المخزون)
        Cr. Stock Input / Goods Received Not Invoiced (GRNI)

    عند إدخال الفاتورة لاحقاً:
        Dr. GRNI
        Cr. Accounts Payable
    """
    from core.stock_engine import apply_stock_move

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM purchase_receipts
            WHERE id=? AND company_id=? AND is_deleted=0
        """, (receipt_id, company_id))
        rcpt = cur.fetchone()
        if not rcpt:
            raise Exception(f"استلام المشتريات غير موجود (ID={receipt_id})")
        if rcpt["status"] == "posted":
            raise Exception("الاستلام مرحّل بالفعل")
        if rcpt["status"] == "cancelled":
            raise Exception("الاستلام ملغى")

        cur.execute("""
            SELECT * FROM purchase_receipt_lines
            WHERE receipt_id=? ORDER BY line_no
        """, (receipt_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في الاستلام")
        if not rcpt["warehouse_id"]:
            raise Exception("استلام المشتريات بدون مخزن مستلم")
        cur.execute(
            "SELECT id FROM warehouses WHERE id=? AND company_id=?",
            (rcpt["warehouse_id"], company_id),
        )
        if not cur.fetchone():
            raise Exception("مخزن الاستلام غير موجود في الشركة")

        total_cost = 0.0
        _acc_amounts = {}
        for l in lines:
            qty = _d(l["quantity"])
            unit_cost = _d(l["unit_cost"])
            if qty <= 0 or unit_cost < 0:
                raise Exception("كمية أو تكلفة سطر الاستلام غير صالحة")
            line_cost = qty * unit_cost
            total_cost += line_cost
            _line_acc = _resolve_wh_inv_account(
                cur, company_id, rcpt["warehouse_id"], l["item_id"])
            if line_cost > 0.01 and not _line_acc:
                raise Exception(f"حساب المخزون غير مضبوط للصنف {l['item_id']}")
            _acc_amounts[_line_acc] = _acc_amounts.get(_line_acc, 0.0) + line_cost

            apply_stock_move(
                company_id=company_id, item_id=l["item_id"],
                source_warehouse_id=None, dest_warehouse_id=rcpt["warehouse_id"],
                quantity=qty, unit_cost=unit_cost,
                move_type="in", reference_type="purchase_receipt",
                reference_id=receipt_id, reference_no=rcpt["receipt_no"],
                move_date=rcpt["receipt_date"],
                notes=f"استلام مشتريات {rcpt['receipt_no']}",
                conn=conn, create_je=False,
            )

        desc = f"استلام مشتريات {rcpt['receipt_no']} - {rcpt['receipt_date']}"
        entry_id = None
        if total_cost > 0.01:
            grni_acc = _resolve_wh_grni_account(
                cur, company_id, rcpt["warehouse_id"])
            if not grni_acc:
                raise Exception("حساب GRNI / Stock Input غير مضبوط لمخزن الاستلام")
            je_lines = [
                {
                    "account_id": account_id, "debit": amount, "credit": 0,
                    "description": f"استلام مخزون - {rcpt['receipt_no']}",
                }
                for account_id, amount in _acc_amounts.items()
                if account_id and amount > 0
            ]
            if not je_lines:
                raise Exception("لا توجد حسابات مخزون صالحة لسطور الاستلام")
            je_lines.append({
                "account_id": grni_acc, "debit": 0, "credit": total_cost,
                "description": f"GRNI - {rcpt['receipt_no']}",
            })
            entry_id = post_entry(
                company_id=company_id, description=desc, lines=je_lines,
                source_type="purchase_receipt", source_id=receipt_id,
                entry_date=rcpt["receipt_date"], conn=conn,
            )
            cur.execute("""
                UPDATE stock_moves SET journal_entry_id=?
                WHERE company_id=? AND reference_type='purchase_receipt'
                  AND reference_id=?
            """, (entry_id, company_id, receipt_id))

        cur.execute("""
            UPDATE purchase_receipts
            SET status='posted', journal_entry_id=?
            WHERE id=? AND company_id=?
        """, (entry_id, receipt_id, company_id))
        if cur.rowcount != 1:
            raise Exception("استلام المشتريات تغيّر أثناء الترحيل")

        po_id = _purchase_order_id_for_receipt(cur, company_id, rcpt)
        if po_id:
            _update_purchase_order_quantities(
                cur, company_id, po_id, lines, "qty_received")

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# PRODUCTION (WIP) — إنتاج تحت التشغيل
# ============================================================
def post_production_component_issue(issue_id, company_id=1):
    """
    ترحيل إذن صرف مكونات إنتاج.
    يستقبل production_component_issues.id (وليس order_id).

    Dr WIP         (إنتاج تحت التشغيل)
    Cr Inventory   (المخزون)

    + stock moves: out from issue warehouse
    + order status → in_progress
    """
    from core.stock_engine import apply_stock_move
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT ci.*, po.id AS po_id, po.order_no, po.order_date,
                   po.status AS po_status
            FROM production_component_issues ci
            JOIN production_orders po ON ci.order_id = po.id
            WHERE ci.id = ? AND ci.company_id = ? AND ci.is_deleted = 0
        """, (issue_id, company_id))
        issue = cur.fetchone()
        if not issue:
            raise Exception(f"إذن الصرف غير موجود (ID={issue_id})")
        if issue["status"] == "posted":
            raise Exception("إذن الصرف مرحّل بالفعل")
        if issue["status"] == "cancelled":
            raise Exception("لا يمكن ترحيل إذن صرف ملغى")

        cur.execute("""
            SELECT component_id, quantity, unit_cost
            FROM production_component_issue_lines
            WHERE issue_id = ?
        """, (issue_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في إذن الصرف")

        wip_acc, _ = _get_account_or_fallback(
            cur, "wip_account", "inventory_account", company_id)
        inv_acc, _ = _get_account_or_fallback(
            cur, "inventory_account", None, company_id)
        if not wip_acc or not inv_acc:
            raise Exception("حسابات WIP / Inventory غير مكتملة")

        # [FIX67-DEDUCT] Deduct from MAIN warehouse, not floor
        cur.execute(
            "SELECT id FROM warehouses "
            "WHERE company_id=? AND is_deleted=0 AND is_active=1 "
            "AND (warehouse_type IS NULL OR warehouse_type IN ('main', 'raw_materials')) "
            "ORDER BY CASE WHEN warehouse_type='main' THEN 0 ELSE 1 END, id LIMIT 1",
            (company_id,))
        _main_wh = cur.fetchone()
        wh_id = _main_wh["id"] if _main_wh else issue["warehouse_id"]
        if not wh_id:
            raise Exception("إذن الصرف بدون مخزن مصدر")

        total_cost = 0.0
        for l in lines:
            qty = _d(l["quantity"])
            if qty <= 0:
                continue
            uc = _d(l["unit_cost"])
            
            # [Script 105] Fetch Item Name for the description
            cur.execute("SELECT name FROM items WHERE id=?", (l["component_id"],))
            _itm_row = cur.fetchone()
            _itm_name = _itm_row["name"] if _itm_row else "خامة"

            allocated_cost = apply_stock_move(
                company_id=company_id,
                item_id=l["component_id"],
                source_warehouse_id=wh_id,
                dest_warehouse_id=issue["warehouse_id"],
                quantity=qty,
                unit_cost=uc,
                move_type="transfer",
                reference_type="production_issue",
                reference_id=issue_id,
                reference_no=issue["issue_no"],
                move_date=issue["issue_date"],
                notes=f"صرف خامات: {_itm_name} - {issue['order_no']}",
                conn=conn, create_je=False,
            )
            total_cost += _d(allocated_cost)

        if total_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"صرف خامات إنتاج {issue['order_no']}",
                lines=[
                    {"account_id": wip_acc, "debit": total_cost, "credit": 0,
                     "description": "إنتاج تحت التشغيل"},
                    {"account_id": inv_acc, "debit": 0, "credit": total_cost,
                     "description": "صرف مخزون"},
                ],
                source_type="production_issue",
                source_id=issue_id,
                entry_date=issue["issue_date"],
                conn=conn,
            )

        cur.execute(
            "UPDATE production_component_issues SET status='posted' WHERE id=?",
            (issue_id,))
        cur.execute(
            "UPDATE production_orders SET status='in_progress' "
            "WHERE id=? AND status IN ('draft','confirmed')",
            (issue["po_id"],))

        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_production_finish_receipt(receipt_id, company_id=1):
    """
    ترحيل إيصال استلام منتج تام.
    يستقبل production_finish_receipts.id (وليس order_id).

    Dr Inventory   (المخزون)
    Cr WIP         (إغلاق إنتاج تحت التشغيل)

    + stock moves: in to receipt warehouse
    + increment production_orders.qty_produced (if column exists)
    + auto-complete order when target reached
    """
    from core.stock_engine import apply_stock_move
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT fr.*, po.id AS po_id, po.order_no, po.order_date,
                   po.quantity AS po_qty,
                   po.warehouse_id AS po_warehouse_id
            FROM production_finish_receipts fr
            JOIN production_orders po ON fr.order_id = po.id
            WHERE fr.id = ? AND fr.company_id = ? AND fr.is_deleted = 0
        """, (receipt_id, company_id))
        receipt = cur.fetchone()
        if not receipt:
            raise Exception(f"إيصال الاستلام غير موجود (ID={receipt_id})")
        if receipt["status"] == "posted":
            raise Exception("إيصال الاستلام مرحّل بالفعل")
        if receipt["status"] == "cancelled":
            raise Exception("لا يمكن ترحيل إيصال ملغى")

        qty = _d(receipt["quantity"])
        if qty <= 0:
            raise Exception("الكمية غير صحيحة")
        cur.execute("""
            SELECT COUNT(*) AS check_count,
                   COALESCE(SUM(qty_passed), 0) AS passed,
                   COALESCE(SUM(qty_failed), 0) AS failed
            FROM production_quality_checks
            WHERE receipt_id=? AND company_id=? AND COALESCE(is_deleted,0)=0
        """, (receipt_id, company_id))
        qc = cur.fetchone()
        if qc and qc["check_count"]:
            from core.production_posting import _validate_quality_quantities
            qty_passed = _d(qc["passed"])
            qty_failed = _d(qc["failed"])
            _validate_quality_quantities(qty, qty_passed, qty_failed)
        else:
            qty_passed, qty_failed = qty, 0.0
        total_cost = _d(receipt["total_cost"])
        unit_cost = (total_cost / qty) if qty > 0 else 0.0

        wip_acc, _ = _get_account_or_fallback(
            cur, "wip_account", "inventory_account", company_id)
        inv_acc, _ = _get_account_or_fallback(
            cur, "inventory_account", None, company_id)
        if not wip_acc or not inv_acc:
            raise Exception("حسابات WIP / Inventory غير مكتملة")

        wh_id = receipt["warehouse_id"] or receipt["po_warehouse_id"]
        if not wh_id:
            raise Exception("إيصال الاستلام بدون مخزن مستلم")

        if qty_passed > 0:
            apply_stock_move(
                company_id=company_id,
                item_id=receipt["product_id"],
                source_warehouse_id=None,
                dest_warehouse_id=wh_id,
                quantity=qty_passed,
                unit_cost=unit_cost,
                move_type="in",
                reference_type="production_finish",
                reference_id=receipt_id,
                reference_no=receipt["receipt_no"],
                move_date=receipt["receipt_date"],
                notes=f"استلام إنتاج ناجح - {receipt['order_no']}",
                conn=conn, create_je=False,
            )
        if qty_failed > 0:
            cur.execute("""
                SELECT id FROM warehouses
                WHERE company_id=? AND is_deleted=0 AND is_active=1
                  AND warehouse_type='rejection'
                LIMIT 1
            """, (company_id,))
            rejection_warehouse = cur.fetchone()
            rejection_wh_id = rejection_warehouse["id"] if rejection_warehouse else wh_id
            apply_stock_move(
                company_id=company_id,
                item_id=receipt["product_id"],
                source_warehouse_id=None,
                dest_warehouse_id=rejection_wh_id,
                quantity=qty_failed,
                unit_cost=unit_cost,
                move_type="in",
                reference_type="production_finish",
                reference_id=receipt_id,
                reference_no=receipt["receipt_no"],
                move_date=receipt["receipt_date"],
                notes=f"استلام إنتاج مرفوض - {receipt['order_no']}",
                conn=conn, create_je=False,
            )

        if total_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"استلام إنتاج {receipt['order_no']}",
                lines=[
                    {"account_id": inv_acc, "debit": total_cost, "credit": 0,
                     "description": "مخزون منتج تام"},
                    {"account_id": wip_acc, "debit": 0, "credit": total_cost,
                     "description": "إغلاق إنتاج تحت التشغيل"},
                ],
                source_type="production_finish",
                source_id=receipt_id,
                entry_date=receipt["receipt_date"],
                conn=conn,
            )

        # Try to increment qty_produced (column may not exist)
        try:
            cur.execute(
                "UPDATE production_orders "
                "SET qty_produced = COALESCE(qty_produced, 0) + ? "
                "WHERE id = ?",
                (qty, receipt["po_id"]))
            cur.execute(
                "SELECT quantity, qty_produced FROM production_orders WHERE id=?",
                (receipt["po_id"],))
            po = cur.fetchone()
            if po and _d(po["qty_produced"]) >= _d(po["quantity"]) - 0.01:
                cur.execute(
                    "UPDATE production_orders SET status='completed' WHERE id=?",
                    (receipt["po_id"],))
        except sqlite3.OperationalError:
            # qty_produced column doesn't exist → just mark completed
            cur.execute(
                "UPDATE production_orders SET status='completed' WHERE id=?",
                (receipt["po_id"],))

        cur.execute(
            "UPDATE production_finish_receipts SET status='posted' WHERE id=?",
            (receipt_id,))

        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_opening_balance(balance_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM opening_balances WHERE id=? AND company_id=?",
            (balance_id, company_id),
        )
        ob = cur.fetchone()
        if not ob or ob["status"] == "posted":
            raise Exception("الرصيد غير موجود أو مرحّل مسبقاً")

        cur.execute("SELECT * FROM opening_balance_lines WHERE opening_balance_id=?", (balance_id,))
        lines = cur.fetchall()
        
        total_debit = sum(_d(l["debit"]) for l in lines)
        total_credit = sum(_d(l["credit"]) for l in lines)
        
        je_lines = []
        for l in lines:
            if l["debit"] > 0 or l["credit"] > 0:
                je_lines.append({"account_id": l["account_id"], "debit": l["debit"], "credit": l["credit"], "description": l["description"] or "رصيد افتتاحي"})
        
        diff = total_debit - total_credit
        if abs(diff) > 0.01:
            ob_acc = get_mapping("opening_balance_account", company_id)
            if diff > 0:
                je_lines.append({"account_id": ob_acc, "debit": 0, "credit": diff, "description": "فروق أرصدة افتتاحية"})
            else:
                je_lines.append({"account_id": ob_acc, "debit": abs(diff), "credit": 0, "description": "فروق أرصدة افتتاحية"})

        entry_id = post_entry(company_id, "قيد أرصدة أول المدة", je_lines, "opening_balance", balance_id, ob["balance_date"], conn=conn)
        cur.execute(
            "UPDATE opening_balances SET status='posted', journal_entry_id=? "
            "WHERE id=? AND company_id=?",
            (entry_id, balance_id, company_id),
        )
        conn.commit()
        return entry_id
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

# ============================================================
# FIXED ASSETS
# ============================================================

def _asset_depreciation_amount(asset, months):
    months = int(months)
    if months < 1:
        raise ValueError("عدد أشهر الإهلاك يجب أن يكون موجباً")

    purchase_value = _d(asset["purchase_value"])
    salvage_value = _d(asset["salvage_value"])
    useful_life = int(_d(asset["useful_life_months"]))
    total_depreciated = _d(asset["total_depreciated"])
    depreciable_value = max(purchase_value - salvage_value, 0.0)
    remaining = max(depreciable_value - total_depreciated, 0.0)
    if useful_life <= 0:
        raise ValueError("العمر الإنتاجي للأصل يجب أن يكون أكبر من صفر")
    if remaining <= 0.01:
        return 0.0

    method = (asset["depreciation_method"] or "linear").strip().lower()
    if method == "linear":
        amount = depreciable_value / useful_life * months
    elif method == "declining":
        factor = _d(asset["declining_factor"])
        monthly_rate = factor / useful_life
        if factor <= 0 or monthly_rate >= 1:
            raise ValueError("معامل التناقص يجب أن يكون موجباً وأقل من العمر الإنتاجي بالأشهر")
        current_depreciable_book = max(
            purchase_value - total_depreciated - salvage_value, 0.0)
        amount = current_depreciable_book * (
            1 - (1 - monthly_rate) ** months)
    else:
        raise ValueError(f"طريقة الإهلاك غير مدعومة: {method}")

    return min(max(amount, 0.0), remaining)


def post_asset_depreciation(asset_id, company_id=1, months_to_post=1):
    from datetime import datetime
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM fixed_assets "
            "WHERE id=? AND company_id=? AND state='open' AND is_deleted=0",
            (asset_id, company_id),
        )
        asset = cur.fetchone()
        if not asset: raise Exception("الأصل غير موجود")
        
        # التحقق من الإهلاك المسبق في نفس الشهر
        current_month = datetime.now().strftime("%Y-%m")
        cur.execute("""
            SELECT id FROM depreciation_history 
            WHERE asset_id=? AND strftime('%Y-%m', depreciation_date)=? AND company_id=?
        """, (asset_id, current_month, company_id))
        if cur.fetchone():
            return 0 # تم إهلاكه بالفعل هذا الشهر
            
        amount = _asset_depreciation_amount(asset, months_to_post)
        if amount <= 0.01:
            return 0
        exp_acc = asset["account_expense_id"] or get_mapping("depreciation_account", company_id)
        dep_acc = asset["account_depreciation_id"] or get_mapping("accumulated_dep_account", company_id)
        
        if not exp_acc or not dep_acc:
            raise Exception("الحسابات المحاسبية غير مكتملة")
            
        entry_date = datetime.now().strftime("%Y-%m-%d")
        
        entry_id = post_entry(company_id, f"إهلاك أصل {asset['code']}", 
                              [{"account_id": exp_acc, "debit": amount, "credit": 0, "description": "مصروف إهلاك"},
                               {"account_id": dep_acc, "debit": 0, "credit": amount, "description": "مجمع إهلاك"}],
                              "asset_depreciation", asset_id, entry_date, conn=conn)
                              
        new_total_dep = _d(asset["total_depreciated"]) + amount
        new_book_value = _d(asset["purchase_value"]) - new_total_dep
        
        # تسجيل الحركة في التاريخ (ليظهر في التقرير)
        cur.execute("""
            INSERT INTO depreciation_history (
                company_id, asset_id, depreciation_date, amount, 
                accumulated_depreciation, net_book_value, journal_entry_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (company_id, asset_id, entry_date, amount, new_total_dep, new_book_value, entry_id))

        # تحديث الأصل
        cur.execute(
            "UPDATE fixed_assets SET total_depreciated=?, current_book_value=?, "
            "last_depreciation_date=? WHERE id=? AND company_id=?",
            (new_total_dep, new_book_value, entry_date, asset_id, company_id),
        )
        
        conn.commit()
        return 1
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

def run_monthly_depreciation(company_id=1):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT id FROM fixed_assets WHERE company_id=? AND state='open' AND is_deleted=0", (company_id,))
    assets = cur.fetchall()
    posted = 0
    errors = []
    for a in assets:
        try:
            posted += post_asset_depreciation(a["id"], company_id)
        except Exception as e:
            errors.append(str(e))
    conn.close()
    return {"posted": posted, "errors": errors}

def post_asset_disposal(disposal_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM asset_disposal WHERE id=? AND company_id=?",
            (disposal_id, company_id),
        )
        disp = cur.fetchone()
        if not disp:
            raise Exception("عملية التخلص من الأصل غير موجودة")
        if disp["journal_entry_id"]: return
        
        cur.execute(
            "SELECT * FROM fixed_assets WHERE id=? AND company_id=?",
            (disp["asset_id"], company_id),
        )
        asset = cur.fetchone()
        if not asset:
            raise Exception("الأصل المرتبط بعملية التخلص غير موجود")
        
        cash_acc = get_mapping("cash_account", company_id)
        dep_acc = asset["account_depreciation_id"] or get_mapping("accumulated_dep_account", company_id)
        asset_acc = asset["account_asset_id"] or get_mapping("fixed_assets_account", company_id)
        gain_loss_acc = get_mapping("scrap_account", company_id)
        
        lines = []
        if disp["sale_amount"] > 0: lines.append({"account_id": cash_acc, "debit": disp["sale_amount"], "credit": 0})
        if disp["accumulated_depreciation"] > 0: lines.append({"account_id": dep_acc, "debit": disp["accumulated_depreciation"], "credit": 0})
        
        lines.append({"account_id": asset_acc, "debit": 0, "credit": asset["purchase_value"]})
        
        if disp["gain_loss"] != 0:
            if disp["gain_loss"] > 0: # Gain
                lines.append({"account_id": gain_loss_acc, "debit": 0, "credit": disp["gain_loss"]})
            else: # Loss
                lines.append({"account_id": gain_loss_acc, "debit": abs(disp["gain_loss"]), "credit": 0})
                
        entry_id = post_entry(company_id, f"تخلص من أصل {asset['code']}", lines, "asset_disposal", disposal_id, disp["disposal_date"], conn=conn)
        cur.execute(
            "UPDATE asset_disposal SET journal_entry_id=? WHERE id=? AND company_id=?",
            (entry_id, disposal_id, company_id),
        )
        cur.execute(
            "UPDATE fixed_assets SET state='disposed' WHERE id=? AND company_id=?",
            (asset["id"], company_id),
        )
        conn.commit()
        return entry_id
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

# ============================================================
# PAYROLL
# ============================================================
def post_payroll(payroll_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(
            "SELECT p.*, e.name FROM payroll p "
            "JOIN employees e ON p.employee_id=e.id "
            "WHERE p.id=? AND p.company_id=?",
            (payroll_id, company_id),
        )
        pr = cur.fetchone()
        if not pr:
            raise Exception("مسير الرواتب غير موجود")
        if pr["status"] == "posted": return
        
        salary_acc = get_mapping("salaries_account", company_id)
        pay_acc = get_mapping("salary_payable_account", company_id)
        
        total = _d(pr["net_salary"]) + _d(pr["deductions"]) + _d(pr["insurance_amount"])
        
        lines = [
            {"account_id": salary_acc, "debit": total, "credit": 0, "description": f"راتب {pr['name']}"},
            {"account_id": pay_acc, "debit": 0, "credit": pr["net_salary"], "description": "صافي الراتب"},
        ]
        if pr["deductions"] > 0:
            lines.append({"account_id": get_mapping("withholding_account", company_id), "debit": 0, "credit": pr["deductions"], "description": "خصومات"})
        if pr["insurance_amount"] > 0:
            lines.append({"account_id": get_mapping("salary_payable_account", company_id), "debit": 0, "credit": pr["insurance_amount"], "description": "تأمينات"})
            
        entry_id = post_entry(company_id, f"راتب {pr['payroll_month']}", lines, "payroll", payroll_id, _today(), conn=conn)
        cur.execute(
            "UPDATE payroll SET status='posted' WHERE id=? AND company_id=?",
            (payroll_id, company_id),
        )
        conn.commit()
        return entry_id
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

# ============================================================
# MAINTENANCE
# ============================================================
def post_maintenance_spare_part(part_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM maintenance_spare_parts WHERE id=? AND company_id=?",
            (part_id, company_id),
        )
        part = cur.fetchone()
        if not part or part["status"] == "posted": return
        
        exp_acc = get_mapping("scrap_account", company_id) # أو حساب مصروفات الصيانة
        inv_acc = get_mapping("inventory_account", company_id)
        
        cost = _d(part["total_cost"])
        if cost > 0:
            entry_id = post_entry(company_id, f"قطع غيار صيانة #{part_id}", 
                                  [{"account_id": exp_acc, "debit": cost, "credit": 0, "description": "مصروف صيانة"},
                                   {"account_id": inv_acc, "debit": 0, "credit": cost, "description": "صرف مخزون"}],
                                  "maintenance_part", part_id, _today(), conn=conn)
        else:
            entry_id = None
            
        cur.execute(
            "UPDATE maintenance_spare_parts SET status='posted' "
            "WHERE id=? AND company_id=?",
            (part_id, company_id),
        )
        conn.commit()
        return entry_id
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

# ============================================================
# AUTOMATED DEPRECIATION (Odoo 17 Style)
# ============================================================


def auto_post_depreciation(company_id=1):
    """
    Auto-posts overdue depreciation for all open assets.
    - Handles salvage_value and already_depreciated_months
    - Writes to depreciation_history (so reports work)
    - Idempotent: skips assets already depreciated this month
    Returns: int (number of assets posted)
    """
    from datetime import datetime

    conn = get_conn()
    cur = conn.cursor()
    posted_count = 0

    try:
        cur.execute("""
            SELECT id, code, name, purchase_value, salvage_value,
                   useful_life_months, depreciation_method, declining_factor,
                   depreciation_start_date, last_depreciation_date,
                   total_depreciated, current_book_value,
                   already_depreciated_months,
                   account_expense_id, account_depreciation_id
            FROM fixed_assets
            WHERE company_id=? AND state='open' AND is_deleted=0
              AND total_depreciated < (purchase_value - salvage_value)
        """, (company_id,))

        assets = cur.fetchall()
        today = datetime.now().date()
        current_month_str = today.strftime("%Y-%m")

        for asset in assets:
            # Idempotency: skip if already posted this month
            cur.execute(
                "SELECT id FROM depreciation_history "
                "WHERE asset_id=? AND company_id=? "
                "AND strftime('%Y-%m', depreciation_date)=?",
                (asset["id"], company_id, current_month_str),
            )
            if cur.fetchone():
                continue

            start_date_str = asset["last_depreciation_date"] or asset["depreciation_start_date"]
            if not start_date_str:
                raise ValueError(
                    f"تاريخ بدء الإهلاك غير محدد للأصل {asset['code']}")

            try:
                start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
            except ValueError:
                raise ValueError(
                    f"تاريخ بدء الإهلاك غير صالح للأصل {asset['code']}: "
                    f"{start_date_str}")

            months_diff = (
                (today.year - start_date.year) * 12
                + (today.month - start_date.month)
            )
            if months_diff <= 0:
                continue

            purchase_val = _d(asset["purchase_value"])
            total_so_far = _d(asset["total_depreciated"])
            amount_to_post = _asset_depreciation_amount(asset, months_diff)
            if amount_to_post <= 0.01:
                continue

            exp_acc = asset["account_expense_id"] or get_mapping(
                "depreciation_account", company_id)
            dep_acc = asset["account_depreciation_id"] or get_mapping(
                "accumulated_dep_account", company_id)
            if not exp_acc or not dep_acc:
                raise ValueError(
                    f"حسابات الإهلاك غير مكتملة للأصل {asset['code']}")

            entry_date = today.replace(day=1).strftime("%Y-%m-%d")

            entry_id = post_entry(
                company_id=company_id,
                description=f"إهلاك تلقائي - {asset['name']} ({entry_date})",
                lines=[
                    {"account_id": exp_acc, "debit": amount_to_post,
                     "credit": 0, "description": "مصروف إهلاك"},
                    {"account_id": dep_acc, "debit": 0,
                     "credit": amount_to_post, "description": "مجمع إهلاك"},
                ],
                source_type="asset_depreciation",
                source_id=asset["id"],
                entry_date=entry_date,
                conn=conn,
            )

            new_total = total_so_far + amount_to_post
            new_book = purchase_val - new_total

            # Write to depreciation_history so reports work
            cur.execute(
                "INSERT INTO depreciation_history "
                "(company_id, asset_id, depreciation_date, amount, "
                "accumulated_depreciation, net_book_value, journal_entry_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (company_id, asset["id"], entry_date, amount_to_post,
                 new_total, new_book, entry_id),
            )

            cur.execute(
                "UPDATE fixed_assets "
                "SET total_depreciated=?, current_book_value=?, "
                "last_depreciation_date=? WHERE id=? AND company_id=?",
                (new_total, new_book, entry_date, asset["id"], company_id),
            )

            posted_count += 1

        conn.commit()
        return posted_count
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()





# ============================================================
# INVENTORY POSTING (Odoo 17 — v2.0)
# ============================================================
# يُضاف في نهاية core/accounting_engine.py
# ============================================================

def _resolve_wh_inv_account(cur, company_id, warehouse_id, item_id=None):
    """Item → Warehouse → Default mapping"""
    if item_id:
        cur.execute("SELECT inventory_account_id FROM items WHERE id=?", (item_id,))
        r = cur.fetchone()
        if r and r["inventory_account_id"]:
            return r["inventory_account_id"]
    if warehouse_id:
        cur.execute("SELECT inventory_account_id FROM warehouses WHERE id=?",
                    (warehouse_id,))
        r = cur.fetchone()
        if r and r["inventory_account_id"]:
            return r["inventory_account_id"]
    return get_mapping("inventory_account", company_id)


def _resolve_wh_grni_account(cur, company_id, warehouse_id):
    if warehouse_id:
        cur.execute("SELECT stock_input_account_id FROM warehouses WHERE id=?",
                    (warehouse_id,))
        r = cur.fetchone()
        if r and r["stock_input_account_id"]:
            return r["stock_input_account_id"]
    return get_mapping("grni_account", company_id) or get_mapping("ap_account", company_id)


def _resolve_wh_cogs_account(cur, company_id, warehouse_id):
    if warehouse_id:
        cur.execute("SELECT stock_output_account_id FROM warehouses WHERE id=?",
                    (warehouse_id,))
        r = cur.fetchone()
        if r and r["stock_output_account_id"]:
            return r["stock_output_account_id"]
    return get_mapping("cogs_account", company_id)


def post_stock_picking(picking_id, company_id=1):
    """
    Router: creates stock_moves + posts appropriate JE
    - incoming → Dr Inventory / Cr GRNI
    - outgoing → Dr COGS / Cr Inventory
    - internal → Dr dest / Cr src (if accounts differ)
    """
    from core.stock_engine import apply_stock_move
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT sp.*, spt.code_type, w.name AS wh_name,
                   spt.code AS type_code
            FROM stock_pickings sp
            LEFT JOIN stock_picking_types spt ON sp.picking_type_id = spt.id
            LEFT JOIN warehouses w ON sp.warehouse_id = w.id
            WHERE sp.id=? AND sp.company_id=?
        """, (picking_id, company_id))
        pick = cur.fetchone()
        if not pick:
            raise Exception(f"Picking {picking_id} not found")
        if pick["state"] == "done":
            raise Exception("Picking already done")

        code_type = pick["code_type"] or "internal"
        if code_type not in ("incoming", "outgoing", "internal"):
            raise Exception(f"Unsupported picking type: {code_type}")

        if code_type in ("incoming", "outgoing", "internal"):
            if not pick["warehouse_id"]:
                raise Exception("Picking has no source or destination warehouse")
            cur.execute(
                "SELECT id FROM warehouses WHERE id=? AND company_id=?",
                (pick["warehouse_id"], company_id),
            )
            if not cur.fetchone():
                raise Exception("Picking warehouse does not belong to this company")

        dest_wh = None
        if code_type == "internal":
            if not pick["dest_location_id"]:
                raise Exception("Internal picking has no destination location")
            cur.execute("""
                SELECT w.id
                FROM stock_locations sl
                JOIN warehouses w ON w.id=sl.warehouse_id
                WHERE sl.id=? AND w.company_id=?
            """, (pick["dest_location_id"], company_id))
            dest_row = cur.fetchone()
            if not dest_row:
                raise Exception("Destination location is missing or belongs to another company")
            dest_wh = dest_row["id"]
            if dest_wh == pick["warehouse_id"]:
                raise Exception("Source and destination warehouses must differ")

        # Get move lines
        cur.execute("""
            SELECT sml.*, i.name AS item_name, i.code AS item_code,
                   i.company_id AS item_company_id,
                   i.cost AS item_cost
            FROM stock_move_lines sml
            JOIN items i ON sml.item_id = i.id
            WHERE sml.picking_id=? AND sml.company_id=?
        """, (picking_id, company_id))
        move_lines = cur.fetchall()
        if not move_lines:
            raise Exception("No move lines")
        if any(_d(ml["quantity"]) <= 0 for ml in move_lines):
            raise Exception("Picking quantities must all be greater than zero")
        if any(ml["item_company_id"] != company_id for ml in move_lines):
            raise Exception("Picking contains an item from another company")

        # Apply stock moves
        for ml in move_lines:
            qty = _d(ml["quantity"])
            uc = _d(ml["item_cost"])

            if code_type == "incoming":
                apply_stock_move(
                    company_id=company_id, item_id=ml["item_id"],
                    source_warehouse_id=None,
                    dest_warehouse_id=pick["warehouse_id"],
                    quantity=qty, unit_cost=uc,
                    move_type="in",
                    reference_type="stock_picking",
                    reference_id=picking_id,
                    reference_no=pick["name"],
                    move_date=pick["date_done"] or pick["scheduled_date"],
                    notes=f"استلام - {pick['origin'] or ''}",
                    conn=conn, create_je=False,
                )
            elif code_type == "outgoing":
                apply_stock_move(
                    company_id=company_id, item_id=ml["item_id"],
                    source_warehouse_id=pick["warehouse_id"],
                    dest_warehouse_id=None,
                    quantity=qty, unit_cost=uc,
                    move_type="out",
                    reference_type="stock_picking",
                    reference_id=picking_id,
                    reference_no=pick["name"],
                    move_date=pick["date_done"] or pick["scheduled_date"],
                    notes=f"تسليم - {pick['origin'] or ''}",
                    conn=conn, create_je=False,
                )
            else:  # internal
                # Move within the company without consuming/recreating FIFO layers.
                apply_stock_move(
                    company_id=company_id, item_id=ml["item_id"],
                    source_warehouse_id=pick["warehouse_id"],
                    dest_warehouse_id=dest_wh,
                    quantity=qty, unit_cost=uc,
                    move_type="transfer",
                    reference_type="stock_picking",
                    reference_id=picking_id,
                    reference_no=pick["name"],
                    move_date=pick["date_done"] or pick["scheduled_date"],
                    conn=conn, create_je=False,
                )

        # Update state
        cur.execute("""
            UPDATE stock_pickings
            SET state='done', date_done=COALESCE(date_done, ?)
            WHERE id=?
        """, (_today(), picking_id))

        # Link moves to picking
        cur.execute("""
            UPDATE stock_moves SET picking_id=?
            WHERE reference_type='stock_picking' AND reference_id=?
              AND company_id=?
        """, (picking_id, picking_id, company_id))

        # Create the entry on the same connection so stock and accounting
        # either post together or roll back together.
        if code_type == "incoming":
            entry_id = _post_receipt_je(picking_id, company_id, conn=conn)
        elif code_type == "outgoing":
            entry_id = _post_delivery_je(picking_id, company_id, conn=conn)
        else:
            entry_id = _post_internal_je(picking_id, company_id, conn=conn)

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _post_receipt_je(picking_id, company_id, conn=None):
    """Dr Inventory / Cr GRNI"""
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT sp.*, w.name AS wh_name
            FROM stock_pickings sp
            LEFT JOIN warehouses w ON sp.warehouse_id = w.id
            WHERE sp.id=? AND sp.company_id=?
        """, (picking_id, company_id))
        pick = cur.fetchone()

        cur.execute("""
            SELECT sm.item_id, sm.total_cost, sm.move_type
            FROM stock_moves sm
            WHERE sm.picking_id=? AND sm.company_id=? AND sm.is_deleted=0
              AND sm.move_type='in'
        """, (picking_id, company_id))
        moves = cur.fetchall()

        acc_totals = {}
        total = 0.0
        for m in moves:
            acc = _resolve_wh_inv_account(cur, company_id,
                                          pick["warehouse_id"], m["item_id"])
            if acc:
                acc_totals[acc] = acc_totals.get(acc, 0.0) + _d(m["total_cost"])
                total += _d(m["total_cost"])

        if total <= 0.01:
            return None

        grni = _resolve_wh_grni_account(cur, company_id, pick["warehouse_id"])
        if not grni:
            raise Exception("No GRNI account")

        je_lines = []
        for acc, amt in acc_totals.items():
            if amt > 0.01:
                je_lines.append({
                    "account_id": acc, "debit": amt, "credit": 0,
                    "description": f"استلام - {pick['name']}"
                })
        je_lines.append({
            "account_id": grni, "debit": 0, "credit": total,
            "description": f"GRNI - {pick['name']}"
        })

        entry_id = post_entry(
            company_id=company_id,
            description=f"استلام مخزون {pick['name']}",
            lines=je_lines,
            source_type="stock_picking",
            source_id=picking_id,
            entry_date=pick["date_done"] or pick["scheduled_date"] or _today(),
            conn=conn,
        )

        cur.execute("UPDATE stock_pickings SET journal_entry_id=? WHERE id=?",
                    (entry_id, picking_id))
        cur.execute("UPDATE stock_moves SET journal_entry_id=? WHERE picking_id=?",
                    (entry_id, picking_id))
        if own_conn:
            conn.commit()
        return entry_id
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def _post_delivery_je(picking_id, company_id, conn=None):
    """Dr COGS / Cr Inventory"""
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT sp.*, w.name AS wh_name
            FROM stock_pickings sp
            LEFT JOIN warehouses w ON sp.warehouse_id = w.id
            WHERE sp.id=? AND sp.company_id=?
        """, (picking_id, company_id))
        pick = cur.fetchone()

        cur.execute("""
            SELECT sm.item_id, sm.total_cost
            FROM stock_moves sm
            WHERE sm.picking_id=? AND sm.company_id=? AND sm.is_deleted=0
        """, (picking_id, company_id))
        moves = cur.fetchall()

        acc_totals = {}
        total = 0.0
        for m in moves:
            acc = _resolve_wh_inv_account(cur, company_id,
                                          pick["warehouse_id"], m["item_id"])
            if acc:
                acc_totals[acc] = acc_totals.get(acc, 0.0) + _d(m["total_cost"])
                total += _d(m["total_cost"])

        if total <= 0.01:
            return None

        cogs = _resolve_wh_cogs_account(cur, company_id, pick["warehouse_id"])
        if not cogs:
            raise Exception("No COGS account")

        je_lines = [{
            "account_id": cogs, "debit": total, "credit": 0,
            "description": f"تكلفة مبيعات - {pick['name']}"
        }]
        for acc, amt in acc_totals.items():
            if amt > 0.01:
                je_lines.append({
                    "account_id": acc, "debit": 0, "credit": amt,
                    "description": f"صرف مخزون - {pick['name']}"
                })

        entry_id = post_entry(
            company_id=company_id,
            description=f"تسليم {pick['name']}",
            lines=je_lines,
            source_type="stock_delivery",
            source_id=picking_id,
            entry_date=pick["date_done"] or pick["scheduled_date"] or _today(),
            conn=conn,
        )

        cur.execute("UPDATE stock_pickings SET journal_entry_id=? WHERE id=?",
                    (entry_id, picking_id))
        cur.execute("UPDATE stock_moves SET journal_entry_id=? WHERE picking_id=?",
                    (entry_id, picking_id))
        if own_conn:
            conn.commit()
        return entry_id
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def _post_internal_je(picking_id, company_id, conn=None):
    """Dr dest / Cr src (only if accounts differ)"""
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT sp.*, w.name AS wh_name
            FROM stock_pickings sp
            LEFT JOIN warehouses w ON sp.warehouse_id = w.id
            WHERE sp.id=? AND sp.company_id=?
        """, (picking_id, company_id))
        pick = cur.fetchone()

        cur.execute("""
            SELECT sm.item_id, sm.total_cost
            FROM stock_moves sm
            WHERE sm.picking_id=? AND sm.company_id=? AND sm.is_deleted=0
              AND sm.move_type IN ('out', 'transfer')
        """, (picking_id, company_id))
        moves = cur.fetchall()

        # Get dest warehouse
        dest_wh = None
        if pick["dest_location_id"]:
            cur.execute("SELECT warehouse_id FROM stock_locations WHERE id=?",
                        (pick["dest_location_id"],))
            r = cur.fetchone()
            if r:
                dest_wh = r["warehouse_id"]

        transfer_totals = {}
        for m in moves:
            src_acc = _resolve_wh_inv_account(cur, company_id,
                                              pick["warehouse_id"], m["item_id"])
            dest_acc = _resolve_wh_inv_account(cur, company_id,
                                               dest_wh, m["item_id"])
            amt = _d(m["total_cost"])
            if amt <= 0.01 or src_acc == dest_acc:
                continue
            if not src_acc or not dest_acc:
                raise Exception("Internal picking inventory account is not configured")
            key = (src_acc, dest_acc)
            transfer_totals[key] = transfer_totals.get(key, 0.0) + amt

        je_lines = []
        for (src_acc, dest_acc), amt in transfer_totals.items():
            je_lines.append({
                "account_id": dest_acc, "debit": amt, "credit": 0,
                "description": f"تحويل وارد - {pick['name']}"
            })
            je_lines.append({
                "account_id": src_acc, "debit": 0, "credit": amt,
                "description": f"تحويل صادر - {pick['name']}"
            })

        if not je_lines:
            return None

        entry_id = post_entry(
            company_id=company_id,
            description=f"تحويل داخلي {pick['name']}",
            lines=je_lines,
            source_type="stock_internal",
            source_id=picking_id,
            entry_date=pick["date_done"] or pick["scheduled_date"] or _today(),
            conn=conn,
        )

        cur.execute("UPDATE stock_pickings SET journal_entry_id=? WHERE id=?",
                    (entry_id, picking_id))
        cur.execute("""
            UPDATE stock_moves SET journal_entry_id=?
            WHERE picking_id=? AND company_id=?
        """, (entry_id, picking_id, company_id))
        if own_conn:
            conn.commit()
        return entry_id
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def post_inventory_adjustment(transaction_id, company_id=1):
    """Dr/Cr Inventory + Gain/Loss"""
    from core.stock_engine import apply_stock_move

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT it.* FROM inventory_transactions it
            WHERE it.id=? AND it.company_id=?
              AND it.trans_type='adjust' AND it.is_deleted=0
        """, (transaction_id, company_id))
        trans = cur.fetchone()
        if not trans:
            raise Exception(f"Adjustment {transaction_id} not found")
        if trans["status"] == "posted":
            raise Exception("Already posted")

        cur.execute("SELECT * FROM inventory_transaction_lines "
                    "WHERE transaction_id=?", (transaction_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("Adjustment has no lines")
        if not trans["warehouse_id"]:
            raise Exception("Adjustment has no warehouse")

        gain_total = 0.0
        loss_total = 0.0
        inv_totals = {}
        has_quantity = False

        for ln in lines:
            acc = _resolve_wh_inv_account(cur, company_id,
                                          trans["warehouse_id"], ln["item_id"])
            qty = _d(ln["quantity"])
            cost = _d(ln["unit_cost"])
            if abs(qty) > 0.000001:
                has_quantity = True
                actual_value = apply_stock_move(
                    company_id=company_id, item_id=ln["item_id"],
                    source_warehouse_id=trans["warehouse_id"] if qty < 0 else None,
                    dest_warehouse_id=trans["warehouse_id"] if qty > 0 else None,
                    quantity=abs(qty), unit_cost=cost,
                    move_type="out" if qty < 0 else "in",
                    reference_type="inventory_adjustment",
                    reference_id=transaction_id,
                    reference_no=trans["trans_no"],
                    move_date=trans["trans_date"],
                    notes=f"Inventory adjustment {trans['trans_no']}",
                    conn=conn, create_je=False,
                )
                amt = _d(actual_value)
            else:
                amt = qty * cost

            if qty > 0:
                gain_total += amt
                inv_totals[acc] = inv_totals.get(acc, 0.0) + amt
            else:
                loss_total += amt
                inv_totals[acc] = inv_totals.get(acc, 0.0) - amt

        if not has_quantity:
            raise Exception("Adjustment has no non-zero quantities")

        gain_acc = get_mapping("inventory_gain_account", company_id) or \
                   get_mapping("other_income_account", company_id)
        loss_acc = get_mapping("inventory_loss_account", company_id) or \
                   get_mapping("scrap_account", company_id)

        if not gain_acc or not loss_acc:
            raise Exception("Missing gain/loss accounts")

        je_lines = []
        for acc, amt in inv_totals.items():
            if amt > 0.01:
                je_lines.append({
                    "account_id": acc, "debit": amt, "credit": 0,
                    "description": f"تسوية (زيادة) - {trans['trans_no']}"
                })
            elif amt < -0.01:
                je_lines.append({
                    "account_id": acc, "debit": 0, "credit": abs(amt),
                    "description": f"تسوية (نقص) - {trans['trans_no']}"
                })

        if gain_total > 0.01:
            je_lines.append({
                "account_id": gain_acc, "debit": 0, "credit": gain_total,
                "description": f"أرباح - {trans['trans_no']}"
            })
        if loss_total > 0.01:
            je_lines.append({
                "account_id": loss_acc, "debit": loss_total, "credit": 0,
                "description": f"خسائر - {trans['trans_no']}"
            })

        # Verify balance
        td = sum(_d(l["debit"]) for l in je_lines)
        tc = sum(_d(l["credit"]) for l in je_lines)
        if abs(td - tc) > 0.01:
            diff = td - tc
            if diff > 0:
                je_lines.append({
                    "account_id": gain_acc, "debit": 0, "credit": diff,
                    "description": "موازنة"
                })
            else:
                je_lines.append({
                    "account_id": loss_acc, "debit": -diff, "credit": 0,
                    "description": "موازنة"
                })

        entry_id = post_entry(
            company_id=company_id,
            description=f"تسوية {trans['trans_no']}",
            lines=je_lines,
            source_type="inventory_adjustment",
            source_id=transaction_id,
            entry_date=trans["trans_date"],
            conn=conn,
        )

        cur.execute("UPDATE inventory_transactions SET status='posted', "
                    "journal_entry_id=? WHERE id=? AND company_id=?",
                    (entry_id, transaction_id, company_id))
        if cur.rowcount != 1:
            raise Exception("Adjustment changed while being posted")
        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_stock_scrap(scrap_id, company_id=1):
    """Dr Scrap / Cr Inventory"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM inventory_transactions
            WHERE id=? AND company_id=? AND trans_type='scrap' AND is_deleted=0
        """, (scrap_id, company_id))
        scrap = cur.fetchone()
        if not scrap:
            raise Exception(f"Scrap {scrap_id} not found")
        if scrap["status"] == "posted":
            raise Exception("Already posted")

        cur.execute("SELECT * FROM inventory_transaction_lines "
                    "WHERE transaction_id=?", (scrap_id,))
        lines = cur.fetchall()

        scrap_acc = get_mapping("scrap_account", company_id)
        if not scrap_acc:
            raise Exception("No scrap_account mapping")

        inv_totals = {}
        total = 0.0
        for ln in lines:
            acc = _resolve_wh_inv_account(cur, company_id,
                                          scrap["warehouse_id"], ln["item_id"])
            amt = _d(ln["quantity"]) * _d(ln["unit_cost"])
            inv_totals[acc] = inv_totals.get(acc, 0.0) + amt
            total += amt

        je_lines = [{
            "account_id": scrap_acc, "debit": total, "credit": 0,
            "description": f"هوالك - {scrap['trans_no']}"
        }]
        for acc, amt in inv_totals.items():
            je_lines.append({
                "account_id": acc, "debit": 0, "credit": amt,
                "description": f"مخزون هوالك - {scrap['trans_no']}"
            })

        entry_id = post_entry(
            company_id=company_id,
            description=f"هوالك {scrap['trans_no']}",
            lines=je_lines,
            source_type="stock_scrap",
            source_id=scrap_id,
            entry_date=scrap["trans_date"],
            conn=conn,
        )

        cur.execute("UPDATE inventory_transactions SET status='posted', "
                    "journal_entry_id=? WHERE id=?",
                    (entry_id, scrap_id))
        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
