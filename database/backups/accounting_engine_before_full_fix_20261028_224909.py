# -*- coding: utf-8 -*-
"""
Factory v3 — Accounting Engine (v6.0 — Odoo 17 Tax Engine Complete)
====================================================================
محرك القيود المحاسبية — إعادة كتابة كاملة 100%.

الدوال الـ 17:
- Helpers (5): _d, _today, _split_serials, _resolve_account, _get_period_fiscal
- Mapping (4): get_mapping, get_mapping_account, set_mapping, list_mappings
- Audit (2): _update_payment_state_purchase, _update_payment_state_sales
- Account helpers (2): _get_account_or_fallback, _generate_entry_no
- Tax Engine (3): _load_taxes, _calculate_line_taxes, _get_line_tax_ids
- Core (2): post_entry, reverse_entry
- Sales (2): post_sales_invoice, post_sales_return
- Purchases (3): post_purchase_invoice, post_supplier_payment, post_purchase_return
- Collections/Receipts (2): post_collection, post_receipt_note
- Cash (3): post_cash_receipt, post_cash_payment, post_cash_transfer
- Payroll (1): post_payroll
- Inventory (1): post_inventory_move
- Opening (1): post_opening_balance
- Reports (3): get_trial_balance, get_balance_sheet, get_income_statement
- Verify (1): verify_accounting_engine_module

الميزات الجديدة v6.0:
- ✅ post_purchase_invoice (Odoo 17 + tax_ids_json + is_vat_inclusive)
- ✅ post_purchase_return (Odoo 17 + tax_ids_json)
- ✅ post_supplier_payment (v5.0 محسّن)
- ✅ جميع الدوال تدعم sqlite3.Row بشكل آمن (_row_get)

Author: Factory v3 Team
Date: 2026-10-25
Version: 6.0
"""

import os
import json
from datetime import datetime

from core.db import get_conn


# ============================================================
# HELPERS (5)
# ============================================================
def _d(value):
    """تحويل آمن إلى float"""
    if value is None:
        return 0.0
    try:
        return float(value)
    except Exception:
        return 0.0


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _split_serials(text):
    """تقسيم نص السيريالات إلى قائمة"""
    if not text:
        return []
    for sep in [",", ";", " "]:
        text = text.replace(sep, "\n")
    return [s.strip() for s in text.split("\n") if s.strip()]


def _resolve_account(mapping_key, company_id=1, fallback=None):
    """يجيب account_id من mapping أو fallback"""
    acc = get_mapping(mapping_key, company_id)
    if acc:
        return acc
    if fallback is not None:
        return fallback
    raise ValueError(f"الحساب '{mapping_key}' غير معرّف")


def _get_period_fiscal(cur, company_id, entry_date):
    """يجيب fiscal_year_id"""
    cur.execute("""
        SELECT id FROM fiscal_years
        WHERE company_id=? AND start_date<=? AND end_date>=? AND is_deleted=0
    """, (company_id, entry_date, entry_date))
    f = cur.fetchone()
    return None, (f["id"] if f else None)


def _row_get(row, key, default=0):
    """آمن للوصول لـ sqlite3.Row أو dict"""
    try:
        return row[key]
    except (KeyError, IndexError):
        return default


# ============================================================
# ACCOUNT MAPPING (4)
# ============================================================
def get_mapping(mapping_key, company_id=1):
    """يجيب account_id"""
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
    """يجيب الحساب كامل"""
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
    """حفظ mapping"""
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
    """قائمة كل mappings"""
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
# AUDIT / PAYMENT STATE (2)
# ============================================================
def _update_payment_state_purchase(cur, invoice_id):
    """تحديث payment_state لفاتورة شراء"""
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
    """تحديث payment_state لفاتورة بيع"""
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
# ACCOUNT / ENTRY HELPERS (2)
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
    """توليد رقم قيد جديد"""
    year = entry_date[:4]
    prefix = f"JE-{year}-"

    cur.execute("""
        SELECT id, next_number, padding FROM sequences
        WHERE company_id=? AND code='journal_entry'
        LIMIT 1
    """, (company_id,))
    seq = cur.fetchone()

    if seq:
        n = seq["next_number"]
        padding = seq["padding"] or 5
        entry_no = f"{prefix}{str(n).zfill(padding)}"
        cur.execute("""
            UPDATE sequences SET next_number = next_number + 1, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (seq["id"],))
        return entry_no

    cur.execute("""
        SELECT MAX(CAST(SUBSTR(entry_no, ?) AS INTEGER))
        FROM journal_entries
        WHERE company_id=? AND entry_no LIKE ?
    """, (len(prefix) + 1, company_id, prefix + "%"))
    max_n = cur.fetchone()[0] or 0
    return prefix + str(max_n + 1).zfill(5)


# ============================================================
# 🆕 TAX ENGINE (3)
# ============================================================
def _load_taxes(cur, tax_ids):
    """يحمل بيانات الضرائب من tax_ids (list of int)"""
    if not tax_ids:
        return []
    placeholders = ",".join("?" * len(tax_ids))
    cur.execute(f"""
        SELECT id, code, name, tax_type, rate
        FROM taxes
        WHERE id IN ({placeholders}) AND is_active=1 AND is_deleted=0
    """, tax_ids)
    return [dict(r) for r in cur.fetchall()]


def _calculate_line_taxes(line, taxes):
    """يحسب ضرائب سطر واحد — Odoo 17 style"""
    qty = _d(_row_get(line, "quantity"))
    price = _d(_row_get(line, "unit_price"))
    base = qty * price

    disc_val = _d(_row_get(line, "discount_value"))
    disc_pct = _d(_row_get(line, "discount_percent"))
    if disc_pct > 0:
        disc_val = base * (disc_pct / 100.0)
    net_base = base - disc_val

    breakdown = []
    total_tax = 0.0

    for tax in taxes:
        rate = _d(tax["rate"])
        amount = net_base * (rate / 100.0)
        tax_type = tax["tax_type"]
        if tax_type == "vat":
            account_key = "vat_output_account"
        elif tax_type == "table":
            account_key = "table_tax_account"
        elif tax_type in ("withholding", "income"):
            # ⚠️ WH معطل مؤقتاً (سيُعاد في سكريبت مخصص)
            # عند تعطيل WH: نستخدم vat_output كـ fallback (لن يحدث فعلياً
            # لأن الـ UI لا يرسل WH في tax_ids_json)
            account_key = "vat_output_account"
        else:
            account_key = "vat_output_account"

        breakdown.append({
            "tax_id": tax["id"],
            "code": tax["code"],
            "type": tax_type,
            "rate": rate,
            "amount": amount,
            "account_key": account_key,
        })
        total_tax += amount

    return {
        "base_amount": net_base,
        "total_tax": total_tax,
        "breakdown": breakdown,
    }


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


# ============================================================
# POST ENTRY (CORE)
# ============================================================
def post_entry(
    company_id, description, lines,
    source_type="manual", source_id=None,
    entry_date=None, journal_id=None, conn=None,
):
    """دالة عامة لإنشاء قيد — متوازنة"""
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
        """, (
            company_id, journal_id, fiscal_year_id, entry_no, entry_date,
            description, source_type, source_id,
            total_debit, total_credit,
        ))
        entry_id = cur.lastrowid

        for line in lines:
            debit = _d(line.get("debit", 0))
            credit = _d(line.get("credit", 0))
            if debit == 0 and credit == 0:
                continue
            cur.execute("""
                INSERT INTO journal_lines
                (entry_id, account_id, partner_id, debit, credit, balance, description)
                VALUES (?,?,?,?,?,?,?)
            """, (
                entry_id, line["account_id"], line.get("partner_id"),
                debit, credit, debit - credit, line.get("description", ""),
            ))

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
    """عكس قيد"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM journal_entries WHERE id=?", (entry_id,))
        h = cur.fetchone()
        if not h:
            raise Exception("القيد غير موجود")
        if h["status"] == "reversed":
            raise Exception("القيد معكوس بالفعل")
        if h["status"] != "posted":
            raise Exception(f"لا يمكن عكس قيد بحالة: {h['status']}")

        cur.execute("SELECT * FROM journal_lines WHERE entry_id=?", (entry_id,))
        lines = cur.fetchall()
    finally:
        conn.close()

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
        entry_date=_today(),
    )

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE journal_entries
            SET status='reversed', reversed_entry_id=?, reversal_reason=?,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (rev_id, reason, entry_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return rev_id


# ============================================================
# POST SALES INVOICE v6.0 (Tax Engine)
# ============================================================
def post_sales_invoice(invoice_id, company_id=1):
    """ترحيل فاتورة بيع — Odoo 17 style (tax_ids_json + is_vat_inclusive)"""
    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute("SELECT * FROM sales_invoices WHERE id=? AND company_id=?", (invoice_id, company_id))
        inv = cur.fetchone()
        if not inv:
            raise Exception(f"الفاتورة غير موجودة (ID={invoice_id})")
        if inv["status"] == "posted":
            raise Exception("الفاتورة مرحّلة بالفعل")
        if inv["status"] in ("cancelled", "reversed"):
            raise Exception(f"لا يمكن ترحيل فاتورة بحالة: {inv['status']}")

        cur.execute("SELECT * FROM sales_invoice_lines WHERE invoice_id=? ORDER BY line_no", (invoice_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في الفاتورة")

        # حساب الضرائب
        total_untaxed = 0.0
        total_tax_amount = 0.0
        tax_totals = {}

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            is_vat_inc = bool(_row_get(l, "is_vat_inclusive", 0))

            if is_vat_inc and calc["breakdown"] and calc["base_amount"] > 0:
                total_rate = sum(br["rate"] for br in calc["breakdown"])
                if total_rate > 0:
                    gross = calc["base_amount"]
                    net_excl = gross / (1 + total_rate / 100.0)
                    diff_tax = gross - net_excl
                    breakdown_total = calc["total_tax"] or 1.0
                    for br in calc["breakdown"]:
                        ratio = br["amount"] / breakdown_total
                        br["amount"] = diff_tax * ratio
                        br["base"] = net_excl
                        key = br["account_key"]
                        tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_untaxed += net_excl
                    total_tax_amount += diff_tax
                else:
                    total_untaxed += calc["base_amount"]
            else:
                total_untaxed += calc["base_amount"]
                for br in calc["breakdown"]:
                    key = br["account_key"]
                    tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_tax_amount += br["amount"]

        # الحسابات
        cur.execute("SELECT account_id FROM partners WHERE id=?", (inv["partner_id"],))
        cust = cur.fetchone()
        ar_acc = cust["account_id"] if cust and cust["account_id"] else get_mapping("ar_account", company_id)
        if not ar_acc:
            raise Exception("ar_account غير موجود")

        rev_acc, _ = _get_account_or_fallback(cur, "sales_revenue_account", None, company_id)
        cash_acc = get_mapping("cash_account", company_id)
        cogs_acc, _ = _get_account_or_fallback(cur, "cogs_account", None, company_id)
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        total_amount = total_untaxed + total_tax_amount
        payment_type = (inv["payment_type"] or "cash").lower()
        desc_main = f"فاتورة بيع {inv['invoice_no']} - {inv['invoice_date']}"

        je_lines = []

        # Debit
        if payment_type == "cash":
            if not cash_acc:
                raise Exception("cash_account غير موجود")
            je_lines.append({
                "account_id": cash_acc,
                "debit": total_amount, "credit": 0,
                "description": f"نقدي - {desc_main}",
            })
        else:
            je_lines.append({
                "account_id": ar_acc,
                "partner_id": inv["partner_id"],
                "debit": total_amount, "credit": 0,
                "description": f"عميل - {desc_main}",
            })

        # Credit Revenue
        if total_untaxed > 0.01:
            je_lines.append({
                "account_id": rev_acc,
                "debit": 0, "credit": total_untaxed,
                "description": f"إيراد - {desc_main}",
            })

        # Tax lines (WH معطل مؤقتاً)
        for account_key, amount in tax_totals.items():
            if amount < 0.01:
                continue
            # ⚠️ تجاهل WH (سيُعاد في سكريبت مخصص)
            if account_key in ("withholding_account", "income_tax_account"):
                continue
            acc_id = get_mapping(account_key, company_id)
            if not acc_id:
                raise Exception(f"'{account_key}' غير موجود")

            if account_key in ("vat_output_account", "table_tax_account"):
                je_lines.append({
                    "account_id": acc_id,
                    "debit": 0, "credit": amount,
                    "description": f"{account_key} - {desc_main}",
                })

        main_entry_id = post_entry(
            company_id=company_id,
            description=desc_main,
            lines=je_lines,
            source_type="sales_invoice",
            source_id=invoice_id,
            entry_date=inv["invoice_date"],
            conn=conn,
        )

        # COGS
        total_cost = 0.0
        for l in lines:
            qty = _d(_row_get(l, "quantity"))
            cost = _d(_row_get(l, "cost_price"))
            total_cost += qty * cost

        if total_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"تكلفة - {desc_main}",
                lines=[
                    {"account_id": cogs_acc, "debit": total_cost, "credit": 0},
                    {"account_id": inv_acc, "debit": 0, "credit": total_cost},
                ],
                source_type="sales_invoice_cost",
                source_id=invoice_id,
                entry_date=inv["invoice_date"],
                conn=conn,
            )

        # تحديث المخزون
        for l in lines:
            qty = _d(_row_get(l, "quantity"))
            cost = _d(_row_get(l, "cost_price"))
            cur.execute("UPDATE items SET stock = COALESCE(stock, 0) - ? WHERE id=?", (qty, l["item_id"]))
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'out', 'sale', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["item_id"], inv["warehouse_id"],
                invoice_id, inv["invoice_no"],
                qty, cost, qty * cost, inv["invoice_date"],
                f"فاتورة بيع {inv['invoice_no']}",
            ))

        # رصيد العميل
        if payment_type != "cash":
            paid = _d(inv["paid_amount"])
            cur.execute("""
                UPDATE partners SET balance = COALESCE(balance, 0) + ?
                WHERE id=?
            """, (total_amount - paid, inv["partner_id"]))

        # تحديث الفاتورة
        cur.execute("""
            UPDATE sales_invoices SET
                status='posted',
                journal_entry_id=?,
                total_before_tax=?,
                total_tax=?,
                total_after_tax=?,
                posted_at=CURRENT_TIMESTAMP,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (main_entry_id, total_untaxed, total_tax_amount, total_amount, invoice_id))
        _update_payment_state_sales(cur, invoice_id)

        # السيريالات
        for l in lines:
            serials = _row_get(l, "serial_nos", None)
            if serials:
                for s in _split_serials(serials):
                    cur.execute("""
                        UPDATE item_serials SET status='sold', sales_invoice_id=?
                        WHERE company_id=? AND serial_no=?
                    """, (invoice_id, company_id, s))

        conn.commit()
        return main_entry_id

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ═══════════════════════════════════════════════════════════
# ⚠️ الجزء B (post_purchase_invoice + post_supplier_payment
#    + post_purchase_return) في الرسالة التالية
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 60_accounting_engine_v6.txt — الجزء B)
# Purchases (post_purchase_invoice + post_supplier_payment
#            + post_purchase_return) — Odoo 17
# ═══════════════════════════════════════════════════════════


# ============================================================
# POST PURCHASE INVOICE v6.0 (Odoo 17 Tax Engine)
# ============================================================
def post_purchase_invoice(invoice_id, company_id=1):
    """ترحيل فاتورة شراء — Odoo 17 style (tax_ids_json + is_vat_inclusive)"""
    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute("SELECT * FROM purchase_invoices WHERE id=? AND company_id=?", (invoice_id, company_id))
        inv = cur.fetchone()
        if not inv:
            raise Exception(f"فاتورة الشراء غير موجودة (ID={invoice_id})")
        if inv["status"] == "posted":
            raise Exception("الفاتورة مرحّلة بالفعل")
        if inv["status"] in ("cancelled", "reversed"):
            raise Exception(f"لا يمكن ترحيل فاتورة بحالة: {inv['status']}")

        cur.execute("SELECT * FROM purchase_invoice_lines WHERE invoice_id=? ORDER BY line_no", (invoice_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في الفاتورة")

        # حساب الضرائب
        total_untaxed = 0.0
        total_tax_amount = 0.0
        tax_totals = {}

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            is_vat_inc = bool(_row_get(l, "is_vat_inclusive", 0))

            if is_vat_inc and calc["breakdown"] and calc["base_amount"] > 0:
                total_rate = sum(br["rate"] for br in calc["breakdown"])
                if total_rate > 0:
                    gross = calc["base_amount"]
                    net_excl = gross / (1 + total_rate / 100.0)
                    diff_tax = gross - net_excl
                    breakdown_total = calc["total_tax"] or 1.0
                    for br in calc["breakdown"]:
                        ratio = br["amount"] / breakdown_total
                        br["amount"] = diff_tax * ratio
                        br["base"] = net_excl
                        key = br["account_key"]
                        # للشراء: vat_output → vat_input
                        if key == "vat_output_account":
                            key = "vat_input_account"
                        tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_untaxed += net_excl
                    total_tax_amount += diff_tax
                else:
                    total_untaxed += calc["base_amount"]
            else:
                total_untaxed += calc["base_amount"]
                for br in calc["breakdown"]:
                    key = br["account_key"]
                    if key == "vat_output_account":
                        key = "vat_input_account"
                    tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_tax_amount += br["amount"]

        # الحسابات
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)
        cash_acc = get_mapping("cash_account", company_id)

        cur.execute("SELECT account_id FROM partners WHERE id=?", (inv["partner_id"],))
        sup = cur.fetchone()
        if sup and sup["account_id"]:
            ap_acc = sup["account_id"]
        else:
            ap_acc = get_mapping("ap_account", company_id)
            if not ap_acc:
                raise Exception("ap_account غير موجود")

        total_amount = total_untaxed + total_tax_amount
        payment_type = (inv["payment_type"] or "credit").lower()
        desc_main = f"فاتورة شراء {inv['invoice_no']} - {inv['invoice_date']}"

        je_lines = []

        # Debit: Inventory
        if total_untaxed > 0.01:
            je_lines.append({
                "account_id": inv_acc,
                "debit": total_untaxed, "credit": 0,
                "description": f"مخزون - {desc_main}",
            })

        # Tax lines (WH معطل مؤقتاً)
        for account_key, amount in tax_totals.items():
            if amount < 0.01:
                continue
            if account_key in ("withholding_account", "income_tax_account"):
                continue
            acc_id = get_mapping(account_key, company_id)
            if not acc_id:
                raise Exception(f"'{account_key}' غير موجود")

            if account_key in ("vat_input_account", "table_tax_account"):
                je_lines.append({
                    "account_id": acc_id,
                    "debit": amount, "credit": 0,
                    "description": f"{account_key} - {desc_main}",
                })

        # Credit: AP or Cash
        if payment_type == "cash":
            if not cash_acc:
                raise Exception("cash_account غير موجود")
            je_lines.append({
                "account_id": cash_acc,
                "debit": 0, "credit": total_amount,
                "description": f"نقدي - {desc_main}",
            })
        else:
            je_lines.append({
                "account_id": ap_acc,
                "partner_id": inv["partner_id"],
                "debit": 0, "credit": total_amount,
                "description": f"مورد - {desc_main}",
            })

        main_entry_id = post_entry(
            company_id=company_id,
            description=desc_main,
            lines=je_lines,
            source_type="purchase_invoice",
            source_id=invoice_id,
            entry_date=inv["invoice_date"],
            conn=conn,
        )

        # المصاريف الإضافية
        extra = _d(inv["extra_expenses"])
        if extra > 0.01:
            extra_acc = get_mapping("additional_expenses_account", company_id)
            expense_bearer = (inv["expense_bearer"] or "company").lower()
            exp_pay_type = (inv["expenses_payment_type"] or "cash").lower()
            if extra_acc:
                exp_lines = []
                if expense_bearer == "company":
                    exp_lines.append({
                        "account_id": extra_acc,
                        "debit": extra, "credit": 0,
                        "description": f"مصاريف إضافية - {desc_main}",
                    })
                    if exp_pay_type == "cash" and cash_acc:
                        exp_lines.append({
                            "account_id": cash_acc,
                            "debit": 0, "credit": extra,
                            "description": f"سداد مصاريف نقدي - {desc_main}",
                        })
                    else:
                        exp_lines.append({
                            "account_id": ap_acc, "partner_id": inv["partner_id"],
                            "debit": 0, "credit": extra,
                            "description": f"مصاريف آجلة - {desc_main}",
                        })
                if exp_lines:
                    post_entry(
                        company_id=company_id,
                        description=f"مصاريف - {desc_main}",
                        lines=exp_lines,
                        source_type="purchase_invoice_expense",
                        source_id=invoice_id,
                        entry_date=inv["invoice_date"],
                        conn=conn,
                    )

        # تحديث المخزون
        for l in lines:
            qty = _d(_row_get(l, "quantity"))
            unit_price = _d(_row_get(l, "unit_price"))
            cur.execute("""
                UPDATE items SET stock = COALESCE(stock, 0) + ?, cost = ?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (qty, unit_price, l["item_id"]))
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'in', 'purchase', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["item_id"], inv["warehouse_id"],
                invoice_id, inv["invoice_no"],
                qty, unit_price, qty * unit_price,
                inv["invoice_date"],
                f"فاتورة شراء {inv['invoice_no']}",
            ))

        # رصيد المورد (لو آجل)
        if payment_type != "cash":
            paid = _d(inv["paid_amount"])
            cur.execute("""
                UPDATE partners SET balance = COALESCE(balance, 0) + ?
                WHERE id=?
            """, (total_amount - paid, inv["partner_id"]))

        # تحديث الفاتورة
        cur.execute("""
            UPDATE purchase_invoices SET
                status='posted',
                journal_entry_id=?,
                untaxed_amount=?,
                tax_amount=?,
                total_amount=?,
                posted_at=CURRENT_TIMESTAMP,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (main_entry_id, total_untaxed, total_tax_amount, total_amount, invoice_id))
        _update_payment_state_purchase(cur, invoice_id)

        conn.commit()
        return main_entry_id

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST SUPPLIER PAYMENT v6.0
# ============================================================
def post_supplier_payment(payment_id, company_id=1):
    """ترحيل سداد مورد"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM supplier_payments WHERE id=? AND company_id=?", (payment_id, company_id))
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

        entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": ap_acc, "partner_id": pay["partner_id"],
                 "debit": amount, "credit": 0, "description": f"سداد - {desc}"},
                {"account_id": credit_acc, "debit": 0, "credit": amount,
                 "description": f"خزينة/بنك - {desc}"},
            ],
            source_type="supplier_payment",
            source_id=payment_id,
            entry_date=pay["payment_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE partners SET balance = COALESCE(balance, 0) - ?
            WHERE id=?
        """, (amount, pay["partner_id"]))

        if pay["invoice_id"]:
            cur.execute("""
                UPDATE purchase_invoices SET paid_amount = COALESCE(paid_amount, 0) + ?
                WHERE id=?
            """, (amount, pay["invoice_id"]))
            _update_payment_state_purchase(cur, pay["invoice_id"])

        cur.execute("""
            UPDATE supplier_payments SET status='posted', journal_entry_id=?, posted_at=CURRENT_TIMESTAMP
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
# POST PURCHASE RETURN v6.0 (Odoo 17 Tax Engine)
# ============================================================
def post_purchase_return(return_id, company_id=1):
    """ترحيل مرتجع شراء — Odoo 17 style (tax_ids_json)"""
    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute("SELECT * FROM purchase_returns WHERE id=? AND company_id=?", (return_id, company_id))
        ret = cur.fetchone()
        if not ret:
            raise Exception(f"مرتجع الشراء غير موجود (ID={return_id})")
        if ret["status"] == "posted":
            raise Exception("المرتجع مرحّل بالفعل")
        if ret["status"] in ("cancelled", "reversed"):
            raise Exception(f"لا يمكن ترحيل مرتجع بحالة: {ret['status']}")

        cur.execute("SELECT * FROM purchase_return_lines WHERE return_id=? ORDER BY line_no", (return_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في المرتجع")

        # حساب الضرائب
        total_untaxed = 0.0
        total_tax_amount = 0.0
        tax_totals = {}

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            is_vat_inc = bool(_row_get(l, "is_vat_inclusive", 0))

            if is_vat_inc and calc["breakdown"] and calc["base_amount"] > 0:
                total_rate = sum(br["rate"] for br in calc["breakdown"])
                if total_rate > 0:
                    gross = calc["base_amount"]
                    net_excl = gross / (1 + total_rate / 100.0)
                    diff_tax = gross - net_excl
                    breakdown_total = calc["total_tax"] or 1.0
                    for br in calc["breakdown"]:
                        ratio = br["amount"] / breakdown_total
                        br["amount"] = diff_tax * ratio
                        br["base"] = net_excl
                        key = br["account_key"]
                        if key == "vat_output_account":
                            key = "vat_input_account"
                        tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_untaxed += net_excl
                    total_tax_amount += diff_tax
                else:
                    total_untaxed += calc["base_amount"]
            else:
                total_untaxed += calc["base_amount"]
                for br in calc["breakdown"]:
                    key = br["account_key"]
                    if key == "vat_output_account":
                        key = "vat_input_account"
                    tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_tax_amount += br["amount"]

        # الحسابات
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        cur.execute("SELECT account_id FROM partners WHERE id=?", (ret["partner_id"],))
        sup = cur.fetchone()
        ap_acc = sup["account_id"] if sup and sup["account_id"] else get_mapping("ap_account", company_id)
        if not ap_acc:
            raise Exception("ap_account غير موجود")

        total_amount = total_untaxed + total_tax_amount
        desc = f"مرتجع شراء {ret['return_no']} - {ret['return_date']}"

        je_lines = []

        # Debit: AP (تخفيض الالتزام)
        je_lines.append({
            "account_id": ap_acc,
            "partner_id": ret["partner_id"],
            "debit": total_amount, "credit": 0,
            "description": f"مورد - {desc}",
        })

        # Credit: Inventory
        if total_untaxed > 0.01:
            je_lines.append({
                "account_id": inv_acc,
                "debit": 0, "credit": total_untaxed,
                "description": f"مخزون - {desc}",
            })

        # Credit: VAT Input + Table (WH معطل مؤقتاً)
        for account_key, amount in tax_totals.items():
            if amount < 0.01:
                continue
            if account_key in ("withholding_account", "income_tax_account"):
                continue
            acc_id = get_mapping(account_key, company_id)
            if not acc_id:
                raise Exception(f"'{account_key}' غير موجود")

            if account_key in ("vat_input_account", "table_tax_account"):
                je_lines.append({
                    "account_id": acc_id,
                    "debit": 0, "credit": amount,
                    "description": f"{account_key} - {desc}",
                })

        main_entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=je_lines,
            source_type="purchase_return",
            source_id=return_id,
            entry_date=ret["return_date"],
            conn=conn,
        )

        # تحديث المخزون
        for l in lines:
            qty = _d(_row_get(l, "quantity"))
            unit_price = _d(_row_get(l, "unit_price"))
            cur.execute("""
                UPDATE items SET stock = COALESCE(stock, 0) - ?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (qty, l["item_id"]))
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'out', 'return', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["item_id"], ret["warehouse_id"],
                return_id, ret["return_no"],
                qty, unit_price, qty * unit_price,
                ret["return_date"],
                f"مرتجع شراء {ret['return_no']}",
            ))

        # رصيد المورد
        cur.execute("""
            UPDATE partners SET balance = COALESCE(balance, 0) - ?
            WHERE id=?
        """, (total_amount, ret["partner_id"]))

        # تحديث المرتجع
        cur.execute("""
            UPDATE purchase_returns SET
                status='posted',
                journal_entry_id=?,
                untaxed_amount=?,
                tax_amount=?,
                net_amount=?,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (main_entry_id, total_untaxed, total_tax_amount, total_amount, return_id))

        conn.commit()
        return main_entry_id

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ═══════════════════════════════════════════════════════════
# ⚠️ الجزء C (post_sales_return + post_collection
#    + post_receipt_note) في الرسالة التالية
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 60_accounting_engine_v6.txt — الجزء C)
# Sales Returns + Collections + Receipt Notes — Odoo 17
# ═══════════════════════════════════════════════════════════


# ============================================================
# POST SALES RETURN v6.0 (Odoo 17 Tax Engine)
# ============================================================
def post_sales_return(return_id, company_id=1):
    """ترحيل مرتجع بيع — Odoo 17 style"""
    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute("SELECT * FROM sales_returns WHERE id=? AND company_id=?", (return_id, company_id))
        ret = cur.fetchone()
        if not ret:
            raise Exception(f"المرتجع غير موجود (ID={return_id})")
        if ret["status"] == "posted":
            raise Exception("المرتجع مرحّل بالفعل")
        if ret["status"] in ("cancelled", "reversed"):
            raise Exception(f"لا يمكن ترحيل مرتجع بحالة: {ret['status']}")

        cur.execute("SELECT * FROM sales_return_lines WHERE return_id=? ORDER BY line_no", (return_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور")

        # حساب الضرائب
        total_untaxed = 0.0
        total_tax_amount = 0.0
        tax_totals = {}

        for l in lines:
            tax_ids = _get_line_tax_ids(l)
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(l, taxes)
            is_vat_inc = bool(_row_get(l, "is_vat_inclusive", 0))

            if is_vat_inc and calc["breakdown"] and calc["base_amount"] > 0:
                total_rate = sum(br["rate"] for br in calc["breakdown"])
                if total_rate > 0:
                    gross = calc["base_amount"]
                    net_excl = gross / (1 + total_rate / 100.0)
                    diff_tax = gross - net_excl
                    breakdown_total = calc["total_tax"] or 1.0
                    for br in calc["breakdown"]:
                        ratio = br["amount"] / breakdown_total
                        br["amount"] = diff_tax * ratio
                        br["base"] = net_excl
                        key = br["account_key"]
                        tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_untaxed += net_excl
                    total_tax_amount += diff_tax
                else:
                    total_untaxed += calc["base_amount"]
            else:
                total_untaxed += calc["base_amount"]
                for br in calc["breakdown"]:
                    key = br["account_key"]
                    tax_totals[key] = tax_totals.get(key, 0.0) + br["amount"]
                    total_tax_amount += br["amount"]

        # الحسابات
        cur.execute("SELECT account_id FROM partners WHERE id=?", (ret["partner_id"],))
        cust = cur.fetchone()
        ar_acc = cust["account_id"] if cust and cust["account_id"] else get_mapping("ar_account", company_id)
        if not ar_acc:
            raise Exception("ar_account غير موجود")

        rev_acc, _ = _get_account_or_fallback(cur, "sales_revenue_account", None, company_id)
        cogs_acc, _ = _get_account_or_fallback(cur, "cogs_account", None, company_id)
        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)

        total_amount = total_untaxed + total_tax_amount
        desc = f"مرتجع بيع {ret['return_no']} - {ret['return_date']}"

        je_lines = []

        # Debit: Revenue (عكس الإيراد)
        if total_untaxed > 0.01:
            je_lines.append({
                "account_id": rev_acc,
                "debit": total_untaxed, "credit": 0,
                "description": f"إيراد مرتجع - {desc}",
            })

        # Tax lines (WH معطل مؤقتاً)
        for account_key, amount in tax_totals.items():
            if amount < 0.01:
                continue
            if account_key in ("withholding_account", "income_tax_account"):
                continue
            acc_id = get_mapping(account_key, company_id)
            if not acc_id:
                raise Exception(f"'{account_key}' غير موجود")

            if account_key in ("vat_output_account", "table_tax_account"):
                je_lines.append({
                    "account_id": acc_id,
                    "debit": amount, "credit": 0,
                    "description": f"{account_key} - {desc}",
                })

        # Credit: AR
        je_lines.append({
            "account_id": ar_acc,
            "partner_id": ret["partner_id"],
            "debit": 0, "credit": total_amount,
            "description": f"عميل مرتجع - {desc}",
        })

        main_entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=je_lines,
            source_type="sales_return",
            source_id=return_id,
            entry_date=ret["return_date"],
            conn=conn,
        )

        # COGS عكسي (إعادة المخزون)
        total_cost = 0.0
        for l in lines:
            qty = _d(_row_get(l, "quantity"))
            cost = _d(_row_get(l, "cost_price"))
            total_cost += qty * cost

        if total_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"تكلفة مرتجع - {desc}",
                lines=[
                    {"account_id": inv_acc, "debit": total_cost, "credit": 0},
                    {"account_id": cogs_acc, "debit": 0, "credit": total_cost},
                ],
                source_type="sales_return_cost",
                source_id=return_id,
                entry_date=ret["return_date"],
                conn=conn,
            )

        # إعادة المخزون
        for l in lines:
            qty = _d(_row_get(l, "quantity"))
            cost = _d(_row_get(l, "cost_price"))
            cur.execute("""
                UPDATE items SET stock = COALESCE(stock, 0) + ?
                WHERE id=?
            """, (qty, l["item_id"]))
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'in', 'return', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["item_id"], ret["warehouse_id"],
                return_id, ret["return_no"],
                qty, cost, qty * cost,
                ret["return_date"],
                f"مرتجع بيع {ret['return_no']}",
            ))

        # السيريالات → returned
        for l in lines:
            serials = _row_get(l, "serial_nos", None)
            if serials:
                for s in _split_serials(serials):
                    cur.execute("""
                        UPDATE item_serials SET status='returned', sales_return_id=?
                        WHERE company_id=? AND serial_no=?
                    """, (return_id, company_id, s))

        # رصيد العميل
        cur.execute("""
            UPDATE partners SET balance = COALESCE(balance, 0) - ?
            WHERE id=?
        """, (total_amount, ret["partner_id"]))

        # تحديث المرتجع
        cur.execute("""
            UPDATE sales_returns SET
                status='posted',
                journal_entry_id=?,
                total_before_tax=?,
                total_tax=?,
                total_amount=?,
                net_amount=?,
                paid_amount=0,
                remaining_amount=?,
                posted_at=CURRENT_TIMESTAMP,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (
            main_entry_id,
            total_untaxed,
            total_tax_amount,
            total_amount,
            total_amount,
            total_amount,
            return_id,
        ))

        conn.commit()
        return main_entry_id

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST COLLECTION v6.0
# ============================================================
def post_collection(collection_id, company_id=1):
    """ترحيل تحصيل"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM collections WHERE id=? AND company_id=?", (collection_id, company_id))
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

        entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": debit_acc, "debit": amount, "credit": 0,
                 "description": f"خزينة/بنك - {desc}"},
                {"account_id": ar_acc, "partner_id": col["partner_id"],
                 "debit": 0, "credit": amount,
                 "description": f"عميل - {desc}"},
            ],
            source_type="collection",
            source_id=collection_id,
            entry_date=col["collection_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE partners SET balance = COALESCE(balance, 0) - ?
            WHERE id=?
        """, (amount, col["partner_id"]))

        if col["invoice_id"]:
            cur.execute("""
                UPDATE sales_invoices SET paid_amount = COALESCE(paid_amount, 0) + ?
                WHERE id=?
            """, (amount, col["invoice_id"]))
            _update_payment_state_sales(cur, col["invoice_id"])

        cur.execute("""
            UPDATE collections SET status='posted', journal_entry_id=?, updated_at=CURRENT_TIMESTAMP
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
# POST RECEIPT NOTE v6.0 (Strict Serial Validation)
# ============================================================
def post_receipt_note(note_id, company_id=1, user_id=None):
    """ترحيل إذن تسليم — strict serial validation"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM receipt_notes WHERE id=? AND company_id=? AND is_deleted=0", (note_id, company_id))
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
            raise Exception("حساب التكلفة غير معرّف")

        # المرحلة 1: تحقق
        seen_serials = set()
        serial_actions = []
        line_costs = []

        for idx, l in enumerate(lines, 1):
            qty = _d(l["quantity"])
            if qty <= 0:
                raise ValueError(f"السطر {idx}: الكمية > 0")

            cur.execute("""
                SELECT id, cost, has_serial, name, stock
                FROM items
                WHERE id=? AND company_id=? AND is_deleted=0
            """, (l["item_id"], company_id))
            item = cur.fetchone()
            if not item:
                raise ValueError(f"السطر {idx}: الصنف غير موجود")

            if _d(item["stock"]) < qty:
                raise ValueError(
                    f"السطر {idx} ({item['name']}): المخزون غير كافٍ "
                    f"(المتاح={_d(item['stock']):,.2f}، المطلوب={qty:,.2f})"
                )

            cost = _d(item["cost"])
            line_costs.append((l, item, cost, qty))

            if item["has_serial"]:
                serials = _split_serials(l["serial_nos"])
                if len(serials) != int(qty):
                    raise ValueError(
                        f"السطر {idx}: السيريالات ({len(serials)}) ≠ الكمية ({int(qty)})"
                    )
                for sn in serials:
                    if sn in seen_serials:
                        raise ValueError(f"السطر {idx}: السيريال '{sn}' مكرر")
                    seen_serials.add(sn)

                    cur.execute("""
                        SELECT id, status FROM item_serials
                        WHERE company_id=? AND serial_no=? AND is_deleted=0
                    """, (company_id, sn))
                    ser = cur.fetchone()
                    if not ser:
                        raise ValueError(f"السطر {idx}: السيريال '{sn}' غير موجود")
                    if ser["status"] == "sold":
                        raise ValueError(f"السطر {idx}: السيريال '{sn}' مبيع")
                    if ser["status"] == "scrap":
                        raise ValueError(f"السطر {idx}: السيريال '{sn}' تالف")
                    if ser["status"] not in ("in_stock", "reserved"):
                        raise ValueError(f"السطر {idx}: السيريال '{sn}' حالته '{ser['status']}'")
                    serial_actions.append((ser["id"], sn, idx))

        # المرحلة 2: التعديل
        total_cost = 0.0
        warehouse_id = note["warehouse_id"]

        for l, item, cost, qty in line_costs:
            total_cost += qty * cost
            cur.execute("""
                UPDATE items SET stock = COALESCE(stock, 0) - ?
                WHERE id=?
            """, (qty, l["item_id"]))
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'out', 'receipt_note', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["item_id"], warehouse_id,
                note_id, note["note_no"],
                qty, cost, qty * cost,
                note["note_date"],
                f"إذن تسليم {note['note_no']}",
            ))

        for ser_id, sn, line_idx in serial_actions:
            cur.execute("""
                UPDATE item_serials
                SET status='sold', receipt_note_id=?, warehouse_id=?
                WHERE id=? AND company_id=? AND status IN ('in_stock','reserved')
            """, (note_id, warehouse_id, ser_id, company_id))
            if cur.rowcount != 1:
                raise RuntimeError(f"السطر {line_idx}: فشل تحديث السيريال '{sn}'")

        entry_id = None
        if total_cost > 0 and cogs_acc and inv_acc:
            entry_id = post_entry(
                company_id,
                f"إذن تسليم {note['note_no']}",
                [
                    {"account_id": cogs_acc, "debit": total_cost, "credit": 0,
                     "description": "تكلفة مبيعات"},
                    {"account_id": inv_acc, "debit": 0, "credit": total_cost,
                     "description": "صرف مخزون"},
                ],
                "receipt_note", note_id, note["note_date"], conn=conn,
            )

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


# ═══════════════════════════════════════════════════════════
# ⚠️ الجزء D (post_cash_* + post_payroll + post_inventory_move
#    + post_opening_balance + Reports + verify) في الرسالة التالية
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 60_accounting_engine_v6.txt — الجزء D)
# Cash + Payroll + Inventory + Opening + Reports + Verify
# ═══════════════════════════════════════════════════════════


# ============================================================
# POST CASH RECEIPT v6.0
# ============================================================
def post_cash_receipt(receipt_id, company_id=1):
    """ترحيل إيصال قبض"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM cash_receipts WHERE id=? AND company_id=?", (receipt_id, company_id))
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
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": debit_acc, "debit": amount, "credit": 0,
                 "description": f"خزينة - {desc}"},
                {"account_id": credit_acc, "debit": 0, "credit": amount,
                 "description": f"دائن - {desc}"},
            ],
            source_type="cash_receipt",
            source_id=receipt_id,
            entry_date=rcpt["receipt_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE banks SET current_balance = COALESCE(current_balance, 0) + ?
            WHERE id=?
        """, (amount, rcpt["bank_id"]))

        cur.execute("""
            UPDATE cash_receipts SET status='posted', journal_entry_id=?
            WHERE id=?
        """, (entry_id, receipt_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST CASH PAYMENT v6.0
# ============================================================
def post_cash_payment(payment_id, company_id=1):
    """ترحيل إذن صرف"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM cash_payments WHERE id=? AND company_id=?", (payment_id, company_id))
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
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": debit_acc, "debit": amount, "credit": 0,
                 "description": f"مصروف - {desc}"},
                {"account_id": credit_acc, "debit": 0, "credit": amount,
                 "description": f"خزينة - {desc}"},
            ],
            source_type="cash_payment",
            source_id=payment_id,
            entry_date=pay["payment_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE banks SET current_balance = COALESCE(current_balance, 0) - ?
            WHERE id=?
        """, (amount, pay["bank_id"]))

        cur.execute("""
            UPDATE cash_payments SET status='posted', journal_entry_id=?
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
# POST CASH TRANSFER v6.0
# ============================================================
def post_cash_transfer(transfer_id, company_id=1):
    """ترحيل تحويل داخلي"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM cash_transfers WHERE id=? AND company_id=?", (transfer_id, company_id))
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
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": to_row["account_id"], "debit": amount, "credit": 0,
                 "description": f"مستلم - {desc}"},
                {"account_id": from_row["account_id"], "debit": 0, "credit": amount,
                 "description": f"محول - {desc}"},
            ],
            source_type="cash_transfer",
            source_id=transfer_id,
            entry_date=trf["transfer_date"],
            conn=conn,
        )

        cur.execute("UPDATE banks SET current_balance = COALESCE(current_balance, 0) - ? WHERE id=?",
                    (amount, trf["from_bank_id"]))
        cur.execute("UPDATE banks SET current_balance = COALESCE(current_balance, 0) + ? WHERE id=?",
                    (amount, trf["to_bank_id"]))

        cur.execute("""
            UPDATE cash_transfers SET status='posted', journal_entry_id=?
            WHERE id=?
        """, (entry_id, transfer_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST PAYROLL v6.0
# ============================================================
def post_payroll(payroll_id, company_id=1):
    """ترحيل كشف راتب"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM payroll WHERE id=? AND company_id=?", (payroll_id, company_id))
        pay = cur.fetchone()
        if not pay:
            raise Exception(f"كشف الراتب غير موجود (ID={payroll_id})")
        if pay["status"] == "posted":
            raise Exception("الكشف مرحّل بالفعل")

        net = _d(pay["net_salary"])
        if net <= 0.01:
            raise Exception("الصافي صفر أو سالب")

        sal_acc, _ = _get_account_or_fallback(cur, "salaries_account", None, company_id)
        pay_acc = get_mapping("salary_payable_account", company_id) or get_mapping("ap_account", company_id)
        if not pay_acc:
            raise Exception("salary_payable_account أو ap_account غير موجود")

        desc = f"راتب {pay['employee_id']} - {pay['payroll_month']}/{pay['payroll_year']}"

        entry_date = pay["payment_date"] if pay["payment_date"] else _today()
        entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": sal_acc, "debit": net, "credit": 0,
                 "description": f"مصروف رواتب - {desc}"},
                {"account_id": pay_acc, "debit": 0, "credit": net,
                 "description": f"رواتب مستحقة - {desc}"},
            ],
            source_type="payroll",
            source_id=payroll_id,
            entry_date=entry_date,
            conn=conn,
        )

        cur.execute("""
            UPDATE payroll SET status='posted', journal_entry_id=?
            WHERE id=?
        """, (entry_id, payroll_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST INVENTORY MOVE v6.0
# ============================================================
def post_inventory_move(transaction_id, company_id=1):
    """ترحيل حركة مخزون يدوية"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM inventory_transactions WHERE id=? AND company_id=?", (transaction_id, company_id))
        header = cur.fetchone()
        if not header:
            raise Exception(f"حركة المخزون غير موجودة (ID={transaction_id})")
        if header["status"] == "posted":
            raise Exception("الحركة مرحّلة بالفعل")

        cur.execute("SELECT * FROM inventory_transaction_lines WHERE transaction_id=?", (transaction_id,))
        lines_data = cur.fetchall()
        if not lines_data:
            raise Exception("لا توجد سطور")

        inv_acc, _ = _get_account_or_fallback(cur, "inventory_account", None, company_id)
        trans_type = (header["trans_type"] or "in").lower()
        total_value = sum(
            _d(_row_get(l, "total_cost", 0) or (_d(_row_get(l, "quantity")) * _d(_row_get(l, "unit_cost"))))
            for l in lines_data
        )

        je_lines = []
        desc = f"حركة {trans_type} - {header['trans_no']}"

        if trans_type == "in":
            contra = get_mapping("purchases_account", company_id) or get_mapping("opening_balance_account", company_id)
            je_lines = [
                {"account_id": inv_acc, "debit": total_value, "credit": 0,
                 "description": f"دخول - {desc}"},
                {"account_id": contra, "debit": 0, "credit": total_value,
                 "description": f"مقابل - {desc}"},
            ]
        elif trans_type == "out":
            contra = get_mapping("cogs_account", company_id) or get_mapping("scrap_account", company_id)
            je_lines = [
                {"account_id": contra, "debit": total_value, "credit": 0,
                 "description": f"خروج - {desc}"},
                {"account_id": inv_acc, "debit": 0, "credit": total_value,
                 "description": f"مقابل - {desc}"},
            ]
        elif trans_type == "transfer":
            je_lines = [
                {"account_id": inv_acc, "debit": total_value, "credit": 0,
                 "description": f"تحويل - {desc}"},
                {"account_id": inv_acc, "debit": 0, "credit": total_value,
                 "description": f"تحويل - {desc}"},
            ]
        elif trans_type == "adjust":
            scrap = get_mapping("scrap_account", company_id)
            if total_value >= 0:
                je_lines = [
                    {"account_id": inv_acc, "debit": total_value, "credit": 0},
                    {"account_id": scrap, "debit": 0, "credit": total_value},
                ]
            else:
                je_lines = [
                    {"account_id": scrap, "debit": -total_value, "credit": 0},
                    {"account_id": inv_acc, "debit": 0, "credit": -total_value},
                ]
        else:
            raise Exception(f"نوع حركة غير معروف: {trans_type}")

        entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=je_lines,
            source_type="inventory",
            source_id=transaction_id,
            entry_date=header["trans_date"],
            conn=conn,
        )

        for l in lines_data:
            qty = _d(_row_get(l, "quantity"))
            if trans_type == "in":
                delta = qty
            elif trans_type == "out":
                delta = -qty
            else:
                delta = 0

            if delta != 0:
                cur.execute("""
                    UPDATE items SET stock = COALESCE(stock, 0) + ?
                    WHERE id=?
                """, (delta, l["item_id"]))

        cur.execute("""
            UPDATE inventory_transactions SET status='posted', journal_entry_id=?
            WHERE id=?
        """, (entry_id, transaction_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# POST OPENING BALANCE v6.0
# ============================================================
def post_opening_balance(opening_balance_id, company_id=1):
    """ترحيل رصيد أول المدة"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM opening_balances WHERE id=? AND company_id=?", (opening_balance_id, company_id))
        h = cur.fetchone()
        if not h:
            raise Exception(f"رصيد أول المدة غير موجود (ID={opening_balance_id})")
        if h["status"] == "posted":
            raise Exception("الرصيد مرحّل بالفعل")

        cur.execute("SELECT * FROM opening_balance_lines WHERE opening_balance_id=?", (opening_balance_id,))
        lines_data = cur.fetchall()
        if not lines_data:
            raise Exception("لا توجد سطور")

        je_lines = []
        total_debit = 0.0
        total_credit = 0.0

        for l in lines_data:
            acc_id = l["account_id"]
            if not acc_id and _row_get(l, "partner_id"):
                cur.execute("SELECT account_id FROM partners WHERE id=?", (l["partner_id"],))
                row = cur.fetchone()
                if row and row["account_id"]:
                    acc_id = row["account_id"]
            if not acc_id and _row_get(l, "item_id"):
                acc_id = get_mapping("inventory_account", company_id)
            if not acc_id and _row_get(l, "bank_id"):
                cur.execute("SELECT account_id FROM banks WHERE id=?", (l["bank_id"],))
                row = cur.fetchone()
                if row and row["account_id"]:
                    acc_id = row["account_id"]

            if not acc_id:
                continue

            debit = _d(_row_get(l, "debit"))
            credit = _d(_row_get(l, "credit"))
            total_debit += debit
            total_credit += credit

            desc = _row_get(l, "description", None) or "أرصدة أول المدة"

            if debit > 0.01:
                je_lines.append({
                    "account_id": acc_id, "debit": debit, "credit": 0,
                    "description": desc,
                })
            if credit > 0.01:
                je_lines.append({
                    "account_id": acc_id, "debit": 0, "credit": credit,
                    "description": desc,
                })

        diff = total_debit - total_credit
        if abs(diff) > 0.01:
            ob_acc = get_mapping("opening_balance_account", company_id)
            if not ob_acc:
                raise Exception("opening_balance_account غير موجود")
            if diff > 0:
                je_lines.append({
                    "account_id": ob_acc, "debit": 0, "credit": diff,
                    "description": "موازنة أرصدة افتتاحية",
                })
            else:
                je_lines.append({
                    "account_id": ob_acc, "debit": -diff, "credit": 0,
                    "description": "موازنة أرصدة افتتاحية",
                })

        desc_main = f"أرصدة أول المدة - {h['balance_date']}"
        entry_id = post_entry(
            company_id=company_id,
            description=desc_main,
            lines=je_lines,
            source_type="opening_balance",
            source_id=opening_balance_id,
            entry_date=h["balance_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE opening_balances SET status='posted', journal_entry_id=?
            WHERE id=?
        """, (entry_id, opening_balance_id))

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
    """ميزان المراجعة"""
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
    """الميزانية العمومية"""
    if not as_of_date:
        as_of_date = _today()
    rows = get_trial_balance(company_id, to_date=as_of_date, include_zero=False)
    assets = [r for r in rows if r["account_type"] == "asset"]
    liabilities = [r for r in rows if r["account_type"] == "liability"]
    equity = [r for r in rows if r["account_type"] == "equity"]
    revenues = sum(r["balance"] * -1 for r in rows if r["account_type"] == "revenue")
    expenses = sum(r["balance"] for r in rows if r["account_type"] == "expense")
    return {
        "as_of_date": as_of_date,
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "net_profit": revenues - expenses,
        "total_assets": sum(r["balance"] for r in assets),
        "total_liabilities": sum(r["balance"] * -1 for r in liabilities),
        "total_equity": sum(r["balance"] * -1 for r in equity) + (revenues - expenses),
    }


def get_income_statement(company_id=1, from_date=None, to_date=None):
    """قائمة الدخل"""
    rows = get_trial_balance(company_id, from_date, to_date, include_zero=False)
    revenues = [r for r in rows if r["account_type"] == "revenue"]
    expenses = [r for r in rows if r["account_type"] == "expense"]
    total_rev = sum(r["balance"] * -1 for r in revenues)
    total_exp = sum(r["balance"] for r in expenses)
    return {
        "from_date": from_date,
        "to_date": to_date,
        "revenues": revenues,
        "expenses": expenses,
        "total_revenues": total_rev,
        "total_expenses": total_exp,
        "net_profit": total_rev - total_exp,
    }


# ============================================================
# VERIFICATION
# ============================================================
def verify_accounting_engine_module():
    """يتحقق إن كل الدوال موجودة"""
    required = [
        # Helpers
        "_d", "_today", "_split_serials", "_resolve_account",
        "_get_period_fiscal", "_row_get",
        # Mapping
        "get_mapping", "get_mapping_account", "set_mapping", "list_mappings",
        # Audit
        "_update_payment_state_purchase", "_update_payment_state_sales",
        # Account helpers
        "_get_account_or_fallback", "_generate_entry_no",
        # Tax Engine
        "_load_taxes", "_calculate_line_taxes", "_get_line_tax_ids",
        # Core
        "post_entry", "reverse_entry",
        # Sales
        "post_sales_invoice", "post_sales_return",
        # Purchases
        "post_purchase_invoice", "post_supplier_payment", "post_purchase_return",
        # Collections / Receipts
        "post_collection", "post_receipt_note",
        # Cash
        "post_cash_receipt", "post_cash_payment", "post_cash_transfer",
        # Payroll
        "post_payroll",
        # Inventory
        "post_inventory_move",
        # Opening
        "post_opening_balance",
        # Reports
        "get_trial_balance", "get_balance_sheet", "get_income_statement",
    ]
    return [fn for fn in required if fn not in globals()]



# === SCRIPT_80_ADDITIONS_START ===
# ============================================================
# PHASE 14 ADDITIONS (Production + Maintenance + Fixed Assets)
# ============================================================
# هذه الإضافات لا تعدّل أي دالة موجودة، فقط تضيف دوال جديدة.


# ------------------------------------------------------------
# WAREHOUSE STOCK (multi-warehouse tracking)
# ------------------------------------------------------------
def update_warehouse_stock(warehouse_id, item_id, delta, company_id=1, conn=None):
    """
    تحديث warehouse_stock + items.stock (cache).
    delta: موجب للإضافة، سالب للخصم.
    """
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO warehouse_stock
            (company_id, warehouse_id, item_id, quantity, last_move_date, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(warehouse_id, item_id) DO UPDATE SET
                quantity = quantity + excluded.quantity,
                last_move_date = excluded.last_move_date,
                updated_at = CURRENT_TIMESTAMP
        """, (company_id, warehouse_id, item_id, _d(delta), _today()))

        # تحديث available_qty
        cur.execute("""
            UPDATE warehouse_stock
            SET available_qty = quantity - reserved_qty
            WHERE warehouse_id=? AND item_id=?
        """, (warehouse_id, item_id))

        # تحديث items.stock (cache)
        cur.execute("""
            UPDATE items SET stock = COALESCE(stock, 0) + ?
            WHERE id=? AND company_id=?
        """, (_d(delta), item_id, company_id))

        if own_conn:
            conn.commit()
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def get_warehouse_stock(warehouse_id, item_id, company_id=1):
    """يجيب رصيد صنف في مخزن معين (dict أو None)."""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT quantity, reserved_qty, available_qty
            FROM warehouse_stock
            WHERE company_id=? AND warehouse_id=? AND item_id=?
        """, (company_id, warehouse_id, item_id))
        row = cur.fetchone()
        if row:
            return {
                "quantity": _d(row["quantity"]),
                "reserved_qty": _d(row["reserved_qty"]),
                "available_qty": _d(row["available_qty"]),
            }
        return {"quantity": 0.0, "reserved_qty": 0.0, "available_qty": 0.0}
    finally:
        conn.close()


# ------------------------------------------------------------
# PRODUCTION — Component Issue (Main → Production Floor)
# ------------------------------------------------------------
def post_production_component_issue(issue_id, company_id=1):
    """
    ترحيل كشف صرف المكونات (Odoo 17 Strict):
    - نقل داخلي: من المخزن الرئيسي → صالة الإنتاج
    - تحديث production_order_lines.quantity_issued
    - حركات مخزون (internal) لكل سطر
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        # 1. رأس الكشف
        cur.execute("""
            SELECT ci.*, po.warehouse_id AS po_main_wh, po.order_no
            FROM production_component_issues ci
            JOIN production_orders po ON ci.order_id = po.id
            WHERE ci.id=? AND ci.company_id=? AND ci.is_deleted=0
        """, (issue_id, company_id))
        h = cur.fetchone()
        if not h:
            raise Exception(f"كشف الصرف غير موجود (ID={issue_id})")
        if h["status"] == "posted":
            raise Exception("كشف الصرف مرحّل بالفعل")
        if h["status"] == "cancelled":
            raise Exception("كشف الصرف ملغى")

        # 2. السطور
        cur.execute("""
            SELECT * FROM production_component_issue_lines
            WHERE issue_id=? ORDER BY sequence, id
        """, (issue_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في كشف الصرف")

        # 3. صالة الإنتاج والمخزن الرئيسي
        floor_wh_id = h["warehouse_id"]              # ✅ صالة الإنتاج
        main_wh_id = h["po_main_wh"]                 # ✅ من join
        if not floor_wh_id:
            raise Exception("صالة الإنتاج غير محددة في كشف الصرف")
        if not main_wh_id:
            raise Exception("أمر الإنتاج بدون مخزن رئيسي")

        total_cost = 0.0
        for l in lines:
            qty = _d(l["quantity"])                  # ✅ quantity (مش issued_qty)
            if qty <= 0.01:
                continue
            cost = _d(l["unit_cost"])
            total_cost += qty * cost

            # 3.1 خصم من المخزن الرئيسي
            update_warehouse_stock(main_wh_id, l["component_id"], -qty, company_id, conn=conn)
            # 3.2 إضافة لصالة الإنتاج
            update_warehouse_stock(floor_wh_id, l["component_id"], qty, company_id, conn=conn)

            # 3.3 stock_moves (خروج من المخزن الرئيسي)
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'out', 'component_issue', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["component_id"], main_wh_id,
                issue_id, h["issue_no"],
                qty, cost, qty * cost,
                h["issue_date"],
                f"صرف مكونات - {h['issue_no']}",
            ))
            # 3.4 stock_moves (دخول صالة الإنتاج)
            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'in', 'component_issue', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, l["component_id"], floor_wh_id,
                issue_id, h["issue_no"],
                qty, cost, qty * cost,
                h["issue_date"],
                f"استلام مكونات - {h['issue_no']}",
            ))

            # 3.5 تحديث production_order_lines.quantity_issued
            cur.execute("""
                UPDATE production_order_lines
                SET quantity_issued = COALESCE(quantity_issued, 0) + ?,
                    total_cost = COALESCE(total_cost, 0) + ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE order_id=? AND component_id=?
            """, (qty, qty * cost, h["order_id"], l["component_id"]))

        # 4. تحديث حالة الكشف
        cur.execute("""
            UPDATE production_component_issues
            SET status='posted', total_cost=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (total_cost, issue_id))

        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_production_finish_receipt(receipt_id, company_id=1):
    """
    ترحيل كشف استلام المنتج التام (Odoo 17 Strict):
    - خصم استهلاك من صالة الإنتاج
    - إضافة المنتج التام للمخزن المستلم
    - قيد: Dr. WIP / Cr. Inventory (Floor) - للمواد
    - قيد: Dr. Finished Goods / Cr. WIP - التكلفة الكاملة
    - تحديث production_order_lines.quantity_consumed + qty_produced
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        # 1. رأس الإيصال
        cur.execute("""
            SELECT fr.*, po.order_no, po.product_id AS po_product_id,
                   po.quantity AS po_qty, po.production_floor_id AS po_floor_id
            FROM production_finish_receipts fr
            JOIN production_orders po ON fr.order_id = po.id
            WHERE fr.id=? AND fr.company_id=? AND fr.is_deleted=0
        """, (receipt_id, company_id))
        h = cur.fetchone()
        if not h:
            raise Exception(f"كشف الاستلام غير موجود (ID={receipt_id})")
        if h["status"] == "posted":
            raise Exception("كشف الاستلام مرحّل بالفعل")

        # 2. السطور
        cur.execute("""
            SELECT * FROM production_finish_receipt_lines
            WHERE receipt_id=? ORDER BY sequence, id
        """, (receipt_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في كشف الاستلام")

        # 3. صالة الإنتاج والمخزن المستلم
        floor_wh_id = h["po_floor_id"]                    # ✅ من production_orders
        dest_wh_id = h["warehouse_id"]                    # ✅ المخزن المستلم
        product_id = h["product_id"]                      # ✅
        produced_qty = _d(h["quantity"])                  # ✅ quantity (مش produced_qty)
        if not floor_wh_id:
            raise Exception("صالة الإنتاج غير محددة في أمر الإنتاج")
        if not dest_wh_id:
            raise Exception("المخزن المستلم غير محدد")
        if produced_qty <= 0.01:
            raise Exception("الكمية المنتجة يجب أن تكون > 0")

        # 4. خصم استهلاك المواد من صالة الإنتاج + تحديث quantity_consumed
        total_material_cost = 0.0
        for l in lines:
            # السطور هي المنتج التام (ليس المكونات) — لكن جزء من الإنتاج
            # في Odoo: finish_receipt_lines = المنتجات التامة
            # صرف المكونات الفعلي يجب أن يعتمد على production_order_lines.quantity_issued
            # هنا نقوم بتسجيل استهلاك المكونات من صالة الإنتاج بناءً على production_order_lines
            pass

        # 4.1 استهلاك المكونات الفعلية من صالة الإنتاج
        cur.execute("""
            SELECT pol.component_id, pol.quantity_issued, pol.quantity_consumed,
                   pol.unit_cost, i.name AS item_name
            FROM production_order_lines pol
            JOIN items i ON pol.component_id = i.id
            WHERE pol.order_id=? AND pol.quantity_issued > 0
        """, (h["order_id"],))
        for row in cur.fetchall():
            qty = _d(row["quantity_issued"]) - _d(row["quantity_consumed"])
            if qty <= 0.01:
                continue
            cost = _d(row["unit_cost"])
            total_material_cost += qty * cost

            update_warehouse_stock(floor_wh_id, row["component_id"], -qty, company_id, conn=conn)

            cur.execute("""
                INSERT INTO stock_moves
                (company_id, item_id, warehouse_id, move_type, reference_type,
                 reference_id, reference_no, quantity, unit_cost, total_cost,
                 move_date, state, notes)
                VALUES (?, ?, ?, 'out', 'production_consume', ?, ?, ?, ?, ?, ?, 'done', ?)
            """, (
                company_id, row["component_id"], floor_wh_id,
                receipt_id, h["receipt_no"],
                qty, cost, qty * cost,
                h["receipt_date"],
                f"استهلاك إنتاج - {h['receipt_no']}",
            ))

            # ✅ تحديث quantity_consumed
            cur.execute("""
                UPDATE production_order_lines
                SET quantity_consumed = COALESCE(quantity_consumed, 0) + ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE order_id=? AND component_id=?
            """, (qty, h["order_id"], row["component_id"]))

        # 5. إضافة المنتج التام للمخزن المستلم
        labor = _d(h.get("total_labor_cost")) if "total_labor_cost" in h.keys() else 0.0
        overhead = _d(h.get("total_overhead_cost")) if "total_overhead_cost" in h.keys() else 0.0
        total_full_cost = total_material_cost + labor + overhead
        unit_cost = total_full_cost / produced_qty if produced_qty > 0 else 0

        update_warehouse_stock(dest_wh_id, product_id, produced_qty, company_id, conn=conn)

        cur.execute("""
            INSERT INTO stock_moves
            (company_id, item_id, warehouse_id, move_type, reference_type,
             reference_id, reference_no, quantity, unit_cost, total_cost,
             move_date, state, notes)
            VALUES (?, ?, ?, 'in', 'production_finish', ?, ?, ?, ?, ?, ?, 'done', ?)
        """, (
            company_id, product_id, dest_wh_id,
            receipt_id, h["receipt_no"],
            produced_qty, unit_cost, total_full_cost,
            h["receipt_date"],
            f"إنتاج تام - {h['receipt_no']}",
        ))

        # 6. القيود المحاسبية
        inv_acc = get_mapping("inventory_account", company_id)
        wip_acc = get_mapping("wip_account", company_id) or inv_acc
        if not inv_acc:
            raise Exception("inventory_account غير موجود")
        if not wip_acc:
            raise Exception("wip_account غير موجود")

        # قيد 1: Dr. WIP / Cr. Inventory - المواد
        if total_material_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"تكلفة مواد إنتاج - {h['receipt_no']}",
                lines=[
                    {"account_id": wip_acc, "debit": total_material_cost, "credit": 0,
                     "description": "مواد مستهلكة"},
                    {"account_id": inv_acc, "debit": 0, "credit": total_material_cost,
                     "description": "صرف من صالة الإنتاج"},
                ],
                source_type="production_material",
                source_id=receipt_id,
                entry_date=h["receipt_date"],
                conn=conn,
            )

        # قيد 2: Dr. Finished Goods / Cr. WIP - التكلفة الكاملة
        fg_acc = inv_acc
        if total_full_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"استلام منتج تام - {h['receipt_no']}",
                lines=[
                    {"account_id": fg_acc, "debit": total_full_cost, "credit": 0,
                     "description": f"منتج تام {produced_qty}"},
                    {"account_id": wip_acc, "debit": 0, "credit": total_full_cost,
                     "description": "إقفال WIP"},
                ],
                source_type="production_finish",
                source_id=receipt_id,
                entry_date=h["receipt_date"],
                conn=conn,
            )

        # 7. تحديث الكشف
        cur.execute("""
            UPDATE production_finish_receipts
            SET status='posted',
                total_cost=?,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (total_full_cost, receipt_id))

        # 8. تحديث أمر الإنتاج (qty_produced + total_cost + status)
        cur.execute("""
            UPDATE production_orders
            SET qty_produced = COALESCE(qty_produced, 0) + ?,
                total_cost = COALESCE(total_cost, 0) + ?,
                status = CASE
                    WHEN COALESCE(qty_produced, 0) + ? >= quantity THEN 'completed'
                    ELSE status
                END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id=?
        """, (produced_qty, total_full_cost, produced_qty, h["order_id"]))

        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def post_maintenance_expense(expense_id, company_id=1):
    """
    ترحيل مصروف صيانة:
    Dr. Expense Account / Cr. Cash or Bank or AP
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM maintenance_expenses
            WHERE id=? AND company_id=? AND is_deleted=0
        """, (expense_id, company_id))
        e = cur.fetchone()
        if not e:
            raise Exception(f"مصروف الصيانة غير موجود (ID={expense_id})")
        if e["status"] == "posted":
            raise Exception("مرحّل بالفعل")

        amount = _d(e["amount"])
        if amount <= 0.01:
            raise Exception("المبلغ يجب أن يكون > 0")

        expense_acc = e["expense_account_id"]
        if not expense_acc:
            # fallback
            expense_acc = get_mapping("maintenance_expense_account", company_id) or \
                          get_mapping("purchases_account", company_id)
            if not expense_acc:
                raise Exception("لا يوجد حساب مصروف")

        payment_method = (e["payment_method"] or "cash").lower()
        if payment_method == "cash":
            credit_acc = get_mapping("cash_account", company_id)
        elif payment_method == "bank":
            credit_acc = get_mapping("bank_account", company_id)
        else:
            credit_acc = get_mapping("ap_account", company_id)

        if not credit_acc:
            raise Exception(f"لا يوجد حساب مقابل لطريقة: {payment_method}")

        desc = e["description"] or f"مصروف صيانة {e['expense_type']}"

        entry_id = post_entry(
            company_id=company_id,
            description=desc,
            lines=[
                {"account_id": expense_acc, "debit": amount, "credit": 0,
                 "description": desc},
                {"account_id": credit_acc, "debit": 0, "credit": amount,
                 "description": f"سداد - {payment_method}",
                 "partner_id": e["partner_id"]},
            ],
            source_type="maintenance_expense",
            source_id=expense_id,
            entry_date=e["expense_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE maintenance_expenses
            SET status='posted', journal_entry_id=?, posted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (entry_id, expense_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ------------------------------------------------------------
# MAINTENANCE — Spare Part
# ------------------------------------------------------------
def post_maintenance_spare_part(part_id, company_id=1):
    """
    ترحيل قطعة غيار:
    - خصم من المخزون
    - Dr. Expense / Cr. Inventory
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM maintenance_spare_parts
            WHERE id=? AND company_id=? AND is_deleted=0
        """, (part_id, company_id))
        p = cur.fetchone()
        if not p:
            raise Exception(f"قطعة الغيار غير موجودة (ID={part_id})")
        if p["status"] == "posted":
            raise Exception("مرحّل بالفعل")

        qty = _d(p["quantity"])
        cost = _d(p["unit_cost"])
        total = _d(p["total_cost"]) or (qty * cost)
        if total <= 0.01:
            raise Exception("التكلفة يجب أن تكون > 0")

        inv_acc = get_mapping("inventory_account", company_id)
        expense_acc = get_mapping("maintenance_expense_account", company_id) or \
                      get_mapping("cogs_account", company_id)
        if not inv_acc or not expense_acc:
            raise Exception("حساب المخزون أو المصروف غير موجود")

        wh_id = p["warehouse_id"]
        if wh_id:
            update_warehouse_stock(wh_id, p["item_id"], -qty, company_id, conn=conn)

        cur.execute("""
            INSERT INTO stock_moves
            (company_id, item_id, warehouse_id, move_type, reference_type,
             reference_id, reference_no, quantity, unit_cost, total_cost,
             move_date, state, notes)
            VALUES (?, ?, ?, 'out', 'maintenance', ?, ?, ?, ?, ?, ?, 'done', ?)
        """, (
            company_id, p["item_id"], wh_id,
            part_id, f"MSP-{part_id}",
            -qty, cost, -total, _today(),
            "قطعة غيار صيانة",
        ))

        entry_id = post_entry(
            company_id=company_id,
            description=f"قطعة غيار صيانة #{part_id}",
            lines=[
                {"account_id": expense_acc, "debit": total, "credit": 0,
                 "description": "قطعة غيار"},
                {"account_id": inv_acc, "debit": 0, "credit": total,
                 "description": "صرف من المخزون"},
            ],
            source_type="maintenance_spare",
            source_id=part_id,
            entry_date=_today(),
            conn=conn,
        )

        cur.execute("""
            UPDATE maintenance_spare_parts
            SET status='posted', journal_entry_id=?, posted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (entry_id, part_id))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ------------------------------------------------------------
# FIXED ASSETS — Depreciation
# ------------------------------------------------------------
def _calculate_depreciation_amount(asset, line_seq, prior_accumulated):
    """حساب إهلاك فترة واحدة حسب الطريقة."""
    method = (asset["depreciation_method"] or "linear").lower()
    purchase = _d(asset["purchase_value"])
    salvage = _d(asset["salvage_value"])
    months = int(asset["useful_life_months"] or 60)
    factor = _d(asset["declining_factor"]) or 2.0
    depreciable = purchase - salvage
    if depreciable <= 0 or months <= 0:
        return 0.0

    if method == "linear":
        return depreciable / months

    if method == "declining":
        # نسبة سنوية = factor / (months/12)
        annual_rate = factor / (months / 12.0)
        monthly_rate = annual_rate / 12.0
        book_value = purchase - prior_accumulated
        amount = book_value * monthly_rate
        # لا يقل عن salvage
        if (prior_accumulated + amount) > (purchase - salvage):
            amount = max(0.0, (purchase - salvage) - prior_accumulated)
        return amount

    if method == "degressive":
        # = declining balance مضاعف (نفس المعادلة مع factor=2)
        annual_rate = 2.0 / (months / 12.0)
        monthly_rate = annual_rate / 12.0
        book_value = purchase - prior_accumulated
        amount = book_value * monthly_rate
        if (prior_accumulated + amount) > (purchase - salvage):
            amount = max(0.0, (purchase - salvage) - prior_accumulated)
        return amount

    return depreciable / months


def post_asset_depreciation(asset_id, company_id=1, months_to_post=1):
    """
    ترحيل إهلاك أصل:
    - يولّد سطور asset_depreciation_lines (لو مش موجودة)
    - يرحّل عدد months_to_post قيود
    - Dr. Depreciation Expense / Cr. Accumulated Depreciation
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM fixed_assets
            WHERE id=? AND company_id=? AND is_deleted=0
        """, (asset_id, company_id))
        asset = cur.fetchone()
        if not asset:
            raise Exception(f"الأصل غير موجود (ID={asset_id})")
        if asset["state"] != "open":
            raise Exception(f"الأصل ليس مفتوح للإهلاك (state={asset['state']})")

        exp_acc = asset["account_expense_id"]
        dep_acc = asset["account_depreciation_id"]
        if not exp_acc or not dep_acc:
            raise Exception("حسابات الإهلاك غير محددة في الأصل")

        cur.execute("""
            SELECT * FROM asset_depreciation_lines
            WHERE asset_id=? AND is_posted=0
            ORDER BY sequence LIMIT ?
        """, (asset_id, months_to_post))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور إهلاك غير مرحّلة")

        posted = 0
        for line in lines:
            amount = _d(line["amount"])
            if amount <= 0.01:
                continue
            entry_id = post_entry(
                company_id=company_id,
                description=f"إهلاك أصل {asset['code']} - {line['depreciation_date'][:7]}",
                lines=[
                    {"account_id": exp_acc, "debit": amount, "credit": 0,
                     "description": "مصروف إهلاك"},
                    {"account_id": dep_acc, "debit": 0, "credit": amount,
                     "description": "مجمع إهلاك"},
                ],
                source_type="asset_depreciation",
                source_id=line["id"],
                entry_date=line["depreciation_date"],
                conn=conn,
            )
            cur.execute("""
                UPDATE asset_depreciation_lines
                SET is_posted=1, journal_entry_id=?, posted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (entry_id, line["id"]))
            posted += 1

        # تحديث الأصل
        cur.execute("""
            SELECT COALESCE(SUM(amount), 0) FROM asset_depreciation_lines
            WHERE asset_id=? AND is_posted=1
        """, (asset_id,))
        total_dep = _d(cur.fetchone()[0])
        book = _d(asset["purchase_value"]) - total_dep
        cur.execute("""
            UPDATE fixed_assets
            SET total_depreciated=?, current_book_value=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (total_dep, book, asset_id))

        conn.commit()
        return posted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ------------------------------------------------------------
# FIXED ASSETS — Disposal
# ------------------------------------------------------------
def post_asset_disposal(disposal_id, company_id=1):
    """
    ترحيل استبعاد/بيع أصل:
    - Dr. Cash (بيع)
    - Dr. Accumulated Depreciation
    - Cr. Asset (قيمة الشراء)
    - Dr./Cr. Gain/Loss on Disposal
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM asset_disposals
            WHERE id=? AND company_id=? AND is_deleted=0
        """, (disposal_id, company_id))
        d = cur.fetchone()
        if not d:
            raise Exception(f"الاستبعاد غير موجود (ID={disposal_id})")
        if d["status"] == "posted":
            raise Exception("مرحّل بالفعل")

        cur.execute("""
            SELECT * FROM fixed_assets WHERE id=?
        """, (d["asset_id"],))
        asset = cur.fetchone()
        if not asset:
            raise Exception("الأصل غير موجود")

        purchase = _d(asset["purchase_value"])
        acc_dep = _d(asset["total_depreciated"])
        book_value = purchase - acc_dep
        sale_value = _d(d["sale_value"])
        gain_loss = sale_value - book_value

        asset_acc = asset["account_asset_id"]
        dep_acc = asset["account_depreciation_id"]
        if not asset_acc or not dep_acc:
            raise Exception("حسابات الأصل غير محددة")

        gain_acc = get_mapping("gain_on_disposal_account", company_id) or \
                   get_mapping("other_income_account", company_id)
        loss_acc = get_mapping("loss_on_disposal_account", company_id) or \
                   get_mapping("other_expense_account", company_id)

        lines = []

        # Dr. Accumulated Depreciation
        if acc_dep > 0.01:
            lines.append({
                "account_id": dep_acc, "debit": acc_dep, "credit": 0,
                "description": "إقفال مجمع الإهلاك",
            })

        # Dr. Cash/Bank (لو بيع)
        if sale_value > 0.01:
            method = (d["payment_method"] or "cash").lower()
            if method == "cash":
                cash_acc = get_mapping("cash_account", company_id)
            else:
                cash_acc = get_mapping("bank_account", company_id)
            if not cash_acc:
                raise Exception("حساب النقدية غير موجود")
            lines.append({
                "account_id": cash_acc, "debit": sale_value, "credit": 0,
                "description": f"بيع أصل ({sale_value:,.2f})",
            })

        # Cr. Asset
        lines.append({
            "account_id": asset_acc, "debit": 0, "credit": purchase,
            "description": "إقفال الأصل",
        })

        # Gain/Loss
        if gain_loss > 0.01:
            if not gain_acc:
                raise Exception("gain_on_disposal_account غير موجود")
            lines.append({
                "account_id": gain_acc, "debit": 0, "credit": gain_loss,
                "description": "ربح رأسمالي",
            })
        elif gain_loss < -0.01:
            if not loss_acc:
                raise Exception("loss_on_disposal_account غير موجود")
            lines.append({
                "account_id": loss_acc, "debit": -gain_loss, "credit": 0,
                "description": "خسارة رأسمالية",
            })

        entry_id = post_entry(
            company_id=company_id,
            description=f"استبعاد أصل {asset['code']} - {d['disposal_no']}",
            lines=lines,
            source_type="asset_disposal",
            source_id=disposal_id,
            entry_date=d["disposal_date"],
            conn=conn,
        )

        cur.execute("""
            UPDATE asset_disposals
            SET status='posted', journal_entry_id=?, posted_at=CURRENT_TIMESTAMP,
                book_value=?, accumulated_depreciation=?, gain_loss_amount=?
            WHERE id=?
        """, (entry_id, book_value, acc_dep, gain_loss, disposal_id))

        cur.execute("""
            UPDATE fixed_assets
            SET state='disposed', disposed_at=CURRENT_TIMESTAMP,
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (asset["id"],))

        conn.commit()
        return entry_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ------------------------------------------------------------
# FIXED ASSETS — Monthly Depreciation batch
# ------------------------------------------------------------
def run_monthly_depreciation(company_id=1, year=None, month=None):
    """
    ترحيل إهلاك شهري لكل الأصول المفتوحة.
    """
    from datetime import datetime
    if not year or not month:
        now = datetime.now()
        year, month = now.year, now.month

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id FROM fixed_assets
            WHERE company_id=? AND state='open' AND is_deleted=0
        """, (company_id,))
        assets = cur.fetchall()
        total = 0
        errors = []
        for a in assets:
            try:
                posted = post_asset_depreciation(a["id"], company_id, months_to_post=1)
                total += posted
            except Exception as e:
                errors.append(f"asset {a['id']}: {e}")
        return {"posted": total, "errors": errors}
    finally:
        conn.close()


# === SCRIPT_80_ADDITIONS_END ===
