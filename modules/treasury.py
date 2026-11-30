# -*- coding: utf-8 -*-
"""
Factory v3 — Treasury Module (v4.0 — Full Odoo Style)
=======================================================
إدارة الخزينة والبنوك — نسخة كاملة 100%.

التابات:
1. 🏦 الخزائن والبنوك — List + Form (كامل: IBAN, SWIFT, account_number, branch_name)
2. 📥 إيصالات القبض — List + Form (يستخدم post_cash_receipt من accounting_engine)
3. 📤 أذون الصرف — List + Form (يستخدم post_cash_payment)
4. 🔄 تحويلات داخلية — List + Form (يستخدم post_cash_transfer)
5. 📝 الشيكات — List + Form (under_collection/collected/returned/cancelled)
6. 📊 التقارير — حركة خزينة + أرصدة + شيكات معلقة

المبادئ:
- ✅ استخدام post_entry من accounting_engine (لا كتابة يدوية)
- ✅ Soft delete (is_deleted=1) بدلاً من DELETE
- ✅ التحقق من رصيد الخزينة قبل الصرف والتحويل
- ✅ idempotent: منع الترحيل المزدوج
- ✅ Odoo-style UI (Header + Toolbar + Treeview + Totals)

Author: Factory v3 Team
Date: 2026-10-25
Version: 4.0
"""

import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, generate_code_safe,
    build_standard_screen, enable_tab_drag_drop,
)
from core.accounting_engine import (
    post_cash_receipt, post_cash_payment, post_cash_transfer,
)


# ============================================================
# CONSTANTS
# ============================================================
BANK_TYPE_LABELS = {"cash": "خزينة", "bank": "بنك"}
BANK_TYPE_REV = {"خزينة": "cash", "بنك": "bank"}

PAYMENT_METHOD_LABELS = {
    "cash": "نقدي",
    "bank_transfer": "تحويل بنكي",
    "check": "شيك",
    "visa": "فيزا",
    "wallet": "محفظة",
    "bank_deposit": "إيداع بنكي",
}
PAYMENT_METHOD_REV = {v: k for k, v in PAYMENT_METHOD_LABELS.items()}

CHECK_STATUS_LABELS = {
    "under_collection": "تحت التحصيل",
    "collected": "محصّل",
    "returned": "مرتجع",
    "cancelled": "ملغى",
}

STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّل",
    "cancelled": "ملغى",
    "reversed": "معكوس",
}


# ============================================================
# MAIN MODULE (Container)
# ============================================================
class TreasuryModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="🏦 الخزينة والبنوك",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold"),
        ).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # Tab 1: Banks
        tab_banks = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_banks, text="🏦 الخزائن والبنوك")
        BanksTab(self.app, self.company_id, tab_banks).build()

        # Tab 2: Cash Receipts
        tab_receipts = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_receipts, text="📥 إيصالات القبض")
        ReceiptsTab(self.app, self.company_id, tab_receipts).build()

        # Tab 3: Cash Payments
        tab_payments = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_payments, text="📤 أذون الصرف")
        PaymentsTab(self.app, self.company_id, tab_payments).build()

        # Tab 4: Cash Transfers
        tab_transfers = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_transfers, text="🔄 تحويلات داخلية")
        TransfersTab(self.app, self.company_id, tab_transfers).build()

        # Tab 5: Checks
        tab_checks = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_checks, text="📝 الشيكات")
        ChecksTab(self.app, self.company_id, tab_checks).build()

        # Tab 6: Reports
        tab_recon = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_recon, text="🏦 تسوية البنوك")
        BankReconciliationTab(self.app, self.company_id, tab_recon).build()

        tab_reports = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_reports, text="📊 التقارير")
        ReportsTab(self.app, self.company_id, tab_reports).build()

        enable_tab_drag_drop(self.notebook)


# ============================================================
# TAB 1: BANKS (List + Form)
# ============================================================
class BanksTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "🏦 الخزائن والبنوك",
            self._refresh, self._add, self._edit, self._delete,
            None, None, self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الكود", "الاسم", "النوع",
            "رقم الحساب", "IBAN", "العملة",
            "الرصيد الحالي", "نشط",
        )
        widths = [50, 90, 180, 70, 140, 180, 60, 120, 50]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, bank_type, account_number, iban, currency,
                   current_balance, is_active
            FROM banks
            WHERE company_id=? AND is_deleted=0
            ORDER BY id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} خزينة/بنك")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                BANK_TYPE_LABELS.get(row["bank_type"], row["bank_type"]),
                row["account_number"] or "-",
                row["iban"] or "-",
                row["currency"] or "EGP",
                f"{row['current_balance'] or 0:,.2f}",
                "✓" if row["is_active"] else "✗",
            ))

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["code"]).lower()
            or v in str(r["name"]).lower()
            or v in str(r["account_number"] or "").lower()
        ]
        self._render(filtered)

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        BankDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر خزينة/بنك أولاً", parent=self.app)
            return
        BankDialog(self.app, self.company_id, self._refresh, bank_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر خزينة/بنك أولاً", parent=self.app)
            return
        conn = get_conn()
        cur = conn.cursor()
        # تحقق: لا يمكن حذف خزينة لها حركات
        cur.execute("""
            SELECT COUNT(*) AS cnt FROM cash_receipts WHERE bank_id=? AND is_deleted=0
        """, (iid,))
        r1 = cur.fetchone()["cnt"]
        cur.execute("""
            SELECT COUNT(*) AS cnt FROM cash_payments WHERE bank_id=? AND is_deleted=0
        """, (iid,))
        r2 = cur.fetchone()["cnt"]
        cur.execute("""
            SELECT COUNT(*) AS cnt FROM cash_transfers
            WHERE (from_bank_id=? OR to_bank_id=?) AND is_deleted=0
        """, (iid, iid))
        r3 = cur.fetchone()["cnt"]
        conn.close()
        if r1 + r2 + r3 > 0:
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن حذف خزينة لها {r1+r2+r3} حركة. "
                "استخدم (تعديل → نشط=لا) لإخفائها.",
                parent=self.app,
            )
            return
        if not messagebox.askyesno(
            "تأكيد", "حذف الخزينة/البنك؟\n(حذف منطقي)", parent=self.app,
        ):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE banks SET is_deleted=1, is_active=0, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


# ============================================================
# BANK DIALOG (Full Odoo-style)
# ============================================================
class BankDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, bank_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.bank_id = bank_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل خزينة/بنك" if bank_id else "خزينة/بنك جديد",
            700, 650,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._acc_map = {}
        self._load_accounts()
        self._build(c)
        if bank_id:
            self._load_bank(bank_id)

    def _load_accounts(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_active=1 AND is_deleted=0 AND is_group=0
              AND account_type IN ('asset', 'liability')
            ORDER BY code
        """, (self.company_id,))
        self._acc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        # Code + Name
        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.code_var = tk.StringVar()
        code_entry = tk.Entry(f, textvariable=self.code_var, width=20, state="readonly")
        code_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="النوع *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.type_var = tk.StringVar(value="bank")
        ttk.Combobox(
            f, textvariable=self.type_var,
            values=list(BANK_TYPE_LABELS.keys()),
            state="readonly", width=15,
        ).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        # Name
        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=50)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)
        r += 1

        # Name EN
        tk.Label(f, text="الاسم (EN):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_en_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_en_var, width=50)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        # Account Number + IBAN
        tk.Label(f, text="رقم الحساب:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.acc_no_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.acc_no_var, width=25)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="IBAN:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.iban_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.iban_var, width=25)
        e.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        # SWIFT + Branch
        tk.Label(f, text="SWIFT:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.swift_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.swift_var, width=25)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="الفرع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.branch_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.branch_var, width=25)
        e.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        # Currency
        tk.Label(f, text="العملة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.currency_var = tk.StringVar(value="EGP")
        ttk.Combobox(
            f, textvariable=self.currency_var,
            values=["EGP", "USD", "EUR"], state="readonly", width=10,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Accounting account
        tk.Label(f, text="الحساب المحاسبي *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.account_var = tk.StringVar()
        self.acc_combo = ttk.Combobox(
            f, textvariable=self.account_var,
            values=list(self._acc_map.keys()),
            state="readonly", width=50,
        )
        self.acc_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        # Opening balance (للوضع الجديد فقط)
        tk.Label(f, text="الرصيد الافتتاحي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.opening_var = tk.StringVar(value="0")
        self.opening_entry = tk.Entry(f, textvariable=self.opening_var, width=20)
        self.opening_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Notes
        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=50, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        # Active
        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(
            f, text="نشط", variable=self.active_var, bg=c["bg"],
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)

        # Buttons
        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_bank(self, bid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM banks WHERE id=?", (bid,))
        b = cur.fetchone()
        if not b:
            conn.close()
            self.destroy()
            return
        self.code_var.set(b["code"] or "")
        self.name_var.set(b["name"] or "")
        self.name_en_var.set(b["name_en"] or "")
        self.type_var.set(b["bank_type"] or "bank")
        self.acc_no_var.set(b["account_number"] or "")
        self.iban_var.set(b["iban"] or "")
        self.swift_var.set(b["swift"] or "")
        self.branch_var.set(b["branch_name"] or "")
        self.currency_var.set(b["currency"] or "EGP")
        self.opening_var.set(str(b["opening_balance"] or 0))
        self.opening_entry.config(state="readonly")
        self.notes_text.insert("1.0", b["notes"] or "")
        self.active_var.set(int(b["is_active"] or 1))
        if b["account_id"]:
            for k, v in self._acc_map.items():
                if v == b["account_id"]:
                    self.account_var.set(k)
                    break
        conn.close()

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
            return
        acc_key = self.account_var.get()
        if not acc_key or acc_key not in self._acc_map:
            messagebox.showwarning("تنبيه", "اختر الحساب المحاسبي", parent=self)
            return

        try:
            opening = float(self.opening_var.get() or 0)
        except ValueError:
            opening = 0.0

        account_id = self._acc_map[acc_key]
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.bank_id:
                cur.execute("""
                    UPDATE banks SET
                        name=?, name_en=?, bank_type=?,
                        account_number=?, iban=?, swift=?, branch_name=?,
                        currency=?, account_id=?, notes=?, is_active=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    name, self.name_en_var.get() or None, self.type_var.get(),
                    self.acc_no_var.get() or None, self.iban_var.get() or None,
                    self.swift_var.get() or None, self.branch_var.get() or None,
                    self.currency_var.get() or "EGP", account_id,
                    notes or None, self.active_var.get(), self.bank_id,
                ))
            else:
                code = self.code_var.get() or generate_code_safe(
                    "banks", "BNK-", self.company_id, pad=3
                )
                cur.execute("""
                    INSERT INTO banks
                    (company_id, code, name, name_en, bank_type,
                     account_number, iban, swift, branch_name,
                     currency, account_id, opening_balance, current_balance,
                     notes, is_active)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, name,
                    self.name_en_var.get() or None, self.type_var.get(),
                    self.acc_no_var.get() or None, self.iban_var.get() or None,
                    self.swift_var.get() or None, self.branch_var.get() or None,
                    self.currency_var.get() or "EGP", account_id,
                    opening, opening, notes or None, self.active_var.get(),
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 2: CASH RECEIPTS (List + Form)
# ============================================================
class ReceiptsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📥 إيصالات القبض",
            self._refresh, self._add, self._edit, self._delete,
            None, self._post, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "رقم الإيصال", "التاريخ", "الخزينة/البنك",
            "المبلغ", "طريقة الدفع", "البيان", "الحالة",
        )
        widths = [50, 120, 100, 180, 100, 100, 220, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
            post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT r.id, r.receipt_no, r.receipt_date, r.amount,
                   r.payment_method, r.description, r.status,
                   b.name AS bank_name
            FROM cash_receipts r
            LEFT JOIN banks b ON r.bank_id = b.id
            WHERE r.company_id=? AND r.is_deleted=0
            ORDER BY r.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} إيصال")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["receipt_no"], row["receipt_date"],
                row["bank_name"] or "-",
                f"{row['amount'] or 0:,.2f}",
                PAYMENT_METHOD_LABELS.get(row["payment_method"], row["payment_method"]),
                (row["description"] or "")[:40],
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM cash_receipts WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        ReceiptDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إيصالاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن تعديل إيصال مرحّل", parent=self.app)
            return
        ReceiptDialog(self.app, self.company_id, self._refresh, receipt_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إيصالاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف إيصال مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الإيصال؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE cash_receipts SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إيصالاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد", "ترحيل الإيصال محاسبياً؟", parent=self.app,
        ):
            return
        try:
            post_cash_receipt(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


# ============================================================
# RECEIPT DIALOG
# ============================================================
class ReceiptDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, receipt_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.receipt_id = receipt_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل إيصال قبض" if receipt_id else "إيصال قبض جديد",
            800, 650,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._bank_map = {}
        self._acc_map = {}
        self._load_lookups()
        self._build(c)
        if receipt_id:
            self._load_receipt(receipt_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM banks
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._bank_map = {r["name"]: r["id"] for r in cur.fetchall()}

        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_active=1 AND is_deleted=0 AND is_group=0
              AND account_type IN ('revenue', 'liability', 'asset', 'equity')
            ORDER BY code
        """, (self.company_id,))
        self._acc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="رقم الإيصال:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.receipt_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.receipt_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الخزينة/البنك *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.bank_var = tk.StringVar()
        self.bank_combo = ttk.Combobox(
            f, textvariable=self.bank_var,
            values=list(self._bank_map.keys()), state="readonly", width=40,
        )
        self.bank_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المبلغ *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.amount_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)

        tk.Label(f, text="طريقة الدفع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.method_var = tk.StringVar(value="cash")
        ttk.Combobox(
            f, textvariable=self.method_var,
            values=list(PAYMENT_METHOD_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحساب الدائن *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.acc_var = tk.StringVar()
        self.acc_combo = ttk.Combobox(
            f, textvariable=self.acc_var,
            values=list(self._acc_map.keys()), state="readonly", width=50,
        )
        self.acc_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="البيان:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=50, height=3)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "success", 15).pack(side="right", padx=10)
        make_button(btn, "🚀 حفظ وترحيل", lambda: self._save("posted"), "info", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_receipt(self, rid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM cash_receipts WHERE id=?", (rid,))
        r = cur.fetchone()
        if not r:
            conn.close()
            self.destroy()
            return
        self.receipt_no_var.set(r["receipt_no"])
        self.date_var.set(r["receipt_date"])
        self.amount_var.set(str(r["amount"] or 0))
        self.method_var.set(r["payment_method"] or "cash")
        self.desc_text.insert("1.0", r["description"] or "")
        for k, v in self._bank_map.items():
            if v == r["bank_id"]:
                self.bank_var.set(k)
                break
        if r["account_id"]:
            for k, v in self._acc_map.items():
                if v == r["account_id"]:
                    self.acc_var.set(k)
                    break
        conn.close()

    def _save(self, status):
        bank_key = self.bank_var.get()
        if not bank_key or bank_key not in self._bank_map:
            messagebox.showwarning("تنبيه", "اختر الخزينة/البنك", parent=self)
            return
        acc_key = self.acc_var.get()
        if not acc_key or acc_key not in self._acc_map:
            messagebox.showwarning("تنبيه", "اختر الحساب الدائن", parent=self)
            return
        try:
            amount = float(self.amount_var.get() or 0)
        except ValueError:
            amount = 0
        if amount <= 0:
            messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=self)
            return

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.receipt_id:
                cur.execute("""
                    UPDATE cash_receipts SET
                        receipt_date=?, bank_id=?, amount=?, payment_method=?,
                        account_id=?, description=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), self._bank_map[bank_key], amount,
                    self.method_var.get(), self._acc_map[acc_key],
                    self.desc_text.get("1.0", "end").strip() or None,
                    self.receipt_id,
                ))
                rid = self.receipt_id
            else:
                if not self.receipt_no_var.get():
                    self.receipt_no_var.set(
                        generate_code_safe("cash_receipts", "RCP-", self.company_id, pad=4)
                    )
                cur.execute("""
                    INSERT INTO cash_receipts
                    (company_id, receipt_no, receipt_date, bank_id, amount,
                     payment_method, account_id, description, status)
                    VALUES (?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.receipt_no_var.get(),
                    self.date_var.get(), self._bank_map[bank_key],
                    amount, self.method_var.get(), self._acc_map[acc_key],
                    self.desc_text.get("1.0", "end").strip() or None,
                ))
                rid = cur.lastrowid
            conn.commit()
            conn.close()

            if status == "posted":
                try:
                    post_cash_receipt(rid, self.company_id)
                except Exception as e:
                    messagebox.showerror(
                        "خطأ في الترحيل",
                        f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}",
                        parent=self,
                    )
                    self.destroy()
                    self.on_save()
                    return

            msg = "تم الحفظ والترحيل" if status == "posted" else "تم الحفظ كمسودة"
            messagebox.showinfo("تم", msg, parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 3: CASH PAYMENTS (List + Form)
# ============================================================
class PaymentsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📤 أذون الصرف",
            self._refresh, self._add, self._edit, self._delete,
            None, self._post, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "رقم الإذن", "التاريخ", "الخزينة/البنك",
            "المبلغ", "طريقة الدفع", "البيان", "الحالة",
        )
        widths = [50, 120, 100, 180, 100, 100, 220, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
            post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT p.id, p.payment_no, p.payment_date, p.amount,
                   p.payment_method, p.description, p.status,
                   b.name AS bank_name
            FROM cash_payments p
            LEFT JOIN banks b ON p.bank_id = b.id
            WHERE p.company_id=? AND p.is_deleted=0
            ORDER BY p.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} إذن")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["payment_no"], row["payment_date"],
                row["bank_name"] or "-",
                f"{row['amount'] or 0:,.2f}",
                PAYMENT_METHOD_LABELS.get(row["payment_method"], row["payment_method"]),
                (row["description"] or "")[:40],
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM cash_payments WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        PaymentDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن تعديل إذن مرحّل", parent=self.app)
            return
        PaymentDialog(self.app, self.company_id, self._refresh, payment_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف إذن مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الإذن؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE cash_payments SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد", "ترحيل الإذن محاسبياً؟", parent=self.app,
        ):
            return
        try:
            post_cash_payment(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


# ============================================================
# PAYMENT DIALOG
# ============================================================
class PaymentDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, payment_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.payment_id = payment_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل إذن صرف" if payment_id else "إذن صرف جديد",
            800, 650,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._bank_map = {}
        self._acc_map = {}
        self._load_lookups()
        self._build(c)
        if payment_id:
            self._load_payment(payment_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM banks
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._bank_map = {r["name"]: r["id"] for r in cur.fetchall()}

        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_active=1 AND is_deleted=0 AND is_group=0
              AND account_type IN ('expense', 'asset', 'liability', 'equity')
            ORDER BY code
        """, (self.company_id,))
        self._acc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="رقم الإذن:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.payment_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.payment_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الخزينة/البنك *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.bank_var = tk.StringVar()
        self.bank_combo = ttk.Combobox(
            f, textvariable=self.bank_var,
            values=list(self._bank_map.keys()), state="readonly", width=40,
        )
        self.bank_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المبلغ *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.amount_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)

        tk.Label(f, text="طريقة الدفع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.method_var = tk.StringVar(value="cash")
        ttk.Combobox(
            f, textvariable=self.method_var,
            values=list(PAYMENT_METHOD_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحساب المدين *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.acc_var = tk.StringVar()
        self.acc_combo = ttk.Combobox(
            f, textvariable=self.acc_var,
            values=list(self._acc_map.keys()), state="readonly", width=50,
        )
        self.acc_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="البيان:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=50, height=3)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "success", 15).pack(side="right", padx=10)
        make_button(btn, "🚀 حفظ وترحيل", lambda: self._save("posted"), "info", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_payment(self, pid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM cash_payments WHERE id=?", (pid,))
        r = cur.fetchone()
        if not r:
            conn.close()
            self.destroy()
            return
        self.payment_no_var.set(r["payment_no"])
        self.date_var.set(r["payment_date"])
        self.amount_var.set(str(r["amount"] or 0))
        self.method_var.set(r["payment_method"] or "cash")
        self.desc_text.insert("1.0", r["description"] or "")
        for k, v in self._bank_map.items():
            if v == r["bank_id"]:
                self.bank_var.set(k)
                break
        if r["account_id"]:
            for k, v in self._acc_map.items():
                if v == r["account_id"]:
                    self.acc_var.set(k)
                    break
        conn.close()

    def _save(self, status):
        bank_key = self.bank_var.get()
        if not bank_key or bank_key not in self._bank_map:
            messagebox.showwarning("تنبيه", "اختر الخزينة/البنك", parent=self)
            return
        acc_key = self.acc_var.get()
        if not acc_key or acc_key not in self._acc_map:
            messagebox.showwarning("تنبيه", "اختر الحساب المدين", parent=self)
            return
        try:
            amount = float(self.amount_var.get() or 0)
        except ValueError:
            amount = 0
        if amount <= 0:
            messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=self)
            return

        # تحقق من رصيد الخزينة
        bank_id = self._bank_map[bank_key]
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT current_balance, name FROM banks WHERE id=?", (bank_id,))
        bank_row = cur.fetchone()
        if bank_row and float(bank_row["current_balance"] or 0) < amount:
            conn.close()
            messagebox.showwarning(
                "رصيد غير كافٍ",
                f"الرصيد الحالي: {float(bank_row['current_balance'] or 0):,.2f}\n"
                f"المبلغ المطلوب: {amount:,.2f}",
                parent=self,
            )
            return

        try:
            if self.payment_id:
                cur.execute("""
                    UPDATE cash_payments SET
                        payment_date=?, bank_id=?, amount=?, payment_method=?,
                        account_id=?, description=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), bank_id, amount,
                    self.method_var.get(), self._acc_map[acc_key],
                    self.desc_text.get("1.0", "end").strip() or None,
                    self.payment_id,
                ))
                pid = self.payment_id
            else:
                if not self.payment_no_var.get():
                    self.payment_no_var.set(
                        generate_code_safe("cash_payments", "PAY-", self.company_id, pad=4)
                    )
                cur.execute("""
                    INSERT INTO cash_payments
                    (company_id, payment_no, payment_date, bank_id, amount,
                     payment_method, account_id, description, status)
                    VALUES (?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.payment_no_var.get(),
                    self.date_var.get(), bank_id,
                    amount, self.method_var.get(), self._acc_map[acc_key],
                    self.desc_text.get("1.0", "end").strip() or None,
                ))
                pid = cur.lastrowid
            conn.commit()
            conn.close()

            if status == "posted":
                try:
                    post_cash_payment(pid, self.company_id)
                except Exception as e:
                    messagebox.showerror(
                        "خطأ في الترحيل",
                        f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}",
                        parent=self,
                    )
                    self.destroy()
                    self.on_save()
                    return

            msg = "تم الحفظ والترحيل" if status == "posted" else "تم الحفظ كمسودة"
            messagebox.showinfo("تم", msg, parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ═══════════════════════════════════════════════════════════
# ⚠️ الجزء B (Transfers + Checks + Reports) سيأتي في الرسالة التالية
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 48_treasury_FULL.txt — الجزء B)
# أضف هذا بعد PaymentDialog وقبل نهاية الملف
# ═══════════════════════════════════════════════════════════


# ============================================================
# TAB 4: CASH TRANSFERS (List + Form)
# ============================================================
class TransfersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "🔄 تحويلات داخلية",
            self._refresh, self._add, self._edit, self._delete,
            None, self._post, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "رقم التحويل", "التاريخ", "من", "إلى",
            "المبلغ", "البيان", "الحالة",
        )
        widths = [50, 120, 100, 180, 180, 100, 200, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
            post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT t.id, t.transfer_no, t.transfer_date, t.amount,
                   t.description, t.status,
                   b1.name AS from_name, b2.name AS to_name
            FROM cash_transfers t
            LEFT JOIN banks b1 ON t.from_bank_id = b1.id
            LEFT JOIN banks b2 ON t.to_bank_id = b2.id
            WHERE t.company_id=? AND t.is_deleted=0
            ORDER BY t.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} تحويل")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["transfer_no"], row["transfer_date"],
                row["from_name"] or "-", row["to_name"] or "-",
                f"{row['amount'] or 0:,.2f}",
                (row["description"] or "")[:40],
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM cash_transfers WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        TransferDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحويلاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن تعديل تحويل مرحّل", parent=self.app)
            return
        TransferDialog(self.app, self.company_id, self._refresh, transfer_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحويلاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف تحويل مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف التحويل؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE cash_transfers SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحويلاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد", "ترحيل التحويل محاسبياً؟", parent=self.app,
        ):
            return
        try:
            post_cash_transfer(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


# ============================================================
# TRANSFER DIALOG
# ============================================================
class TransferDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, transfer_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.transfer_id = transfer_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل تحويل" if transfer_id else "تحويل داخلي جديد",
            800, 600,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._bank_map = {}
        self._load_lookups()
        self._build(c)
        if transfer_id:
            self._load_transfer(transfer_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM banks
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._bank_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="رقم التحويل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.transfer_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.transfer_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="من (الخزينة/البنك) *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.from_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.from_var,
            values=list(self._bank_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="إلى (الخزينة/البنك) *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.to_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.to_var,
            values=list(self._bank_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المبلغ *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.amount_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="البيان:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=50, height=3)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "success", 15).pack(side="right", padx=10)
        make_button(btn, "🚀 حفظ وترحيل", lambda: self._save("posted"), "info", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_transfer(self, tid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM cash_transfers WHERE id=?", (tid,))
        r = cur.fetchone()
        if not r:
            conn.close()
            self.destroy()
            return
        self.transfer_no_var.set(r["transfer_no"])
        self.date_var.set(r["transfer_date"])
        self.amount_var.set(str(r["amount"] or 0))
        self.desc_text.insert("1.0", r["description"] or "")
        for k, v in self._bank_map.items():
            if v == r["from_bank_id"]:
                self.from_var.set(k)
            if v == r["to_bank_id"]:
                self.to_var.set(k)
        conn.close()

    def _save(self, status):
        from_key = self.from_var.get()
        to_key = self.to_var.get()
        if not from_key or from_key not in self._bank_map:
            messagebox.showwarning("تنبيه", "اختر الخزينة المصدر", parent=self)
            return
        if not to_key or to_key not in self._bank_map:
            messagebox.showwarning("تنبيه", "اختر الخزينة المستلمة", parent=self)
            return
        if from_key == to_key:
            messagebox.showwarning("تنبيه", "لا يمكن التحويل لنفس الخزينة", parent=self)
            return
        try:
            amount = float(self.amount_var.get() or 0)
        except ValueError:
            amount = 0
        if amount <= 0:
            messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=self)
            return

        from_id = self._bank_map[from_key]
        to_id = self._bank_map[to_key]

        # تحقق من الرصيد
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT current_balance FROM banks WHERE id=?", (from_id,))
        r = cur.fetchone()
        if r and float(r["current_balance"] or 0) < amount:
            conn.close()
            messagebox.showwarning(
                "رصيد غير كافٍ",
                f"الرصيد الحالي: {float(r['current_balance'] or 0):,.2f}\n"
                f"المطلوب: {amount:,.2f}",
                parent=self,
            )
            return

        try:
            if self.transfer_id:
                cur.execute("""
                    UPDATE cash_transfers SET
                        transfer_date=?, from_bank_id=?, to_bank_id=?,
                        amount=?, description=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), from_id, to_id, amount,
                    self.desc_text.get("1.0", "end").strip() or None,
                    self.transfer_id,
                ))
                tid = self.transfer_id
            else:
                if not self.transfer_no_var.get():
                    self.transfer_no_var.set(
                        generate_code_safe("cash_transfers", "TRF-", self.company_id, pad=4)
                    )
                cur.execute("""
                    INSERT INTO cash_transfers
                    (company_id, transfer_no, transfer_date,
                     from_bank_id, to_bank_id, amount, description, status)
                    VALUES (?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.transfer_no_var.get(),
                    self.date_var.get(), from_id, to_id, amount,
                    self.desc_text.get("1.0", "end").strip() or None,
                ))
                tid = cur.lastrowid
            conn.commit()
            conn.close()

            if status == "posted":
                try:
                    post_cash_transfer(tid, self.company_id)
                except Exception as e:
                    messagebox.showerror(
                        "خطأ في الترحيل",
                        f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}",
                        parent=self,
                    )
                    self.destroy()
                    self.on_save()
                    return

            msg = "تم الحفظ والترحيل" if status == "posted" else "تم الحفظ كمسودة"
            messagebox.showinfo("تم", msg, parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 5: CHECKS (List + Form)
# ============================================================
class ChecksTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📝 الشيكات",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
            extra_buttons=[
                ("📥 إيداع بنكي", self._deposit_check, "info"),
                ("💰 تحصيل الشيك", self._collect_check, "success"),
                ("↩️ ارتجاع الشيك", self._return_check, "danger")
            ]
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "رقم الشيك", "النوع", "البنك", "تاريخ الاستحقاق",
            "المبلغ", "الحالة", "الجهة",
        )
        widths = [50, 120, 80, 180, 120, 110, 100, 200]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT c.id, c.check_no, c.check_type, c.bank_name, c.due_date,
                   c.amount, c.status, p.name AS partner_name
            FROM checks c
            LEFT JOIN partners p ON c.partner_id = p.id
            WHERE c.company_id=? AND c.is_deleted=0
            ORDER BY c.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} شيك")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            type_ar = "وارد" if row["check_type"] == "incoming" else "صادر"
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["check_no"], type_ar,
                row["bank_name"] or "-", row["due_date"] or "-",
                f"{row['amount'] or 0:,.2f}",
                CHECK_STATUS_LABELS.get(row["status"], row["status"]),
                row["partner_name"] or "-",
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        CheckDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر شيكاً أولاً", parent=self.app)
        CheckDialog(self.app, self.company_id, self._refresh, check_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر شيكاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM checks WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        if r and r["status"] == "collected":
            return messagebox.showwarning("تنبيه", "لا يمكن حذف شيك محصّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف الشيك؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE checks SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _deposit_check(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر شيكاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM checks WHERE id=?", (iid,))
        status = cur.fetchone()["status"]
        conn.close()
        
        if status != "under_collection":
            return messagebox.showwarning("تنبيه", "الشيك يجب أن يكون (تحت التحصيل) للإيداع", parent=self.app)
            
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE checks SET status='deposited', deposit_date=? WHERE id=?", (datetime.now().strftime("%Y-%m-%d"), iid))
            conn.commit()
            messagebox.showinfo("تم", "تم إيداع الشيك بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()

    def _collect_check(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر شيكاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM checks WHERE id=?", (iid,))
        chk = cur.fetchone()
        conn.close()
        
        if chk["status"] not in ("under_collection", "deposited"):
            return messagebox.showwarning("تنبيه", "لا يمكن تحصيل الشيك في هذه المرحلة", parent=self.app)
            
        if not messagebox.askyesno("تأكيد", "هل تم تحصيل الشيك فعلياً؟ (سيتم إنشاء القيد)", parent=self.app): return
        
        try:
            from core.accounting_engine import post_entry, get_mapping
            bank_acc = get_mapping("bank_account", self.company_id)
            check_acc = get_mapping("checks_under_collection", self.company_id)
            if not bank_acc or not check_acc: raise Exception("الحسابات المحاسبية غير مكتملة")
            
            post_entry(self.company_id, f"تحصيل شيك رقم {chk['check_no']}", [
                {"account_id": bank_acc, "debit": chk["amount"], "credit": 0, "description": "بنك"},
                {"account_id": check_acc, "debit": 0, "credit": chk["amount"], "description": "تحصيل شيك"}
            ], "check_collection", iid, datetime.now().strftime("%Y-%m-%d"))
            
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE checks SET status='collected', collection_date=? WHERE id=?", (datetime.now().strftime("%Y-%m-%d"), iid))
            conn.commit(); conn.close()
            
            messagebox.showinfo("تم", "تم تحصيل الشيك وترحيل القيد", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)

    def _return_check(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر شيكاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM checks WHERE id=?", (iid,))
        chk = cur.fetchone()
        conn.close()
        
        if chk["status"] in ("returned", "collected"):
            return messagebox.showwarning("تنبيه", "لا يمكن ارتجاع هذا الشيك", parent=self.app)
            
        if not messagebox.askyesno("تأكيد", "هل ارتد الشيك من البنك؟ (سيتم إنشاء القيد)", parent=self.app): return
        
        try:
            from core.accounting_engine import post_entry, get_mapping
            check_acc = get_mapping("checks_under_collection", self.company_id)
            cur.execute("SELECT account_id FROM partners WHERE id=?", (chk["partner_id"],))
            p_acc = cur.fetchone()["account_id"] or get_mapping("ar_account", self.company_id)
            
            post_entry(self.company_id, f"ارتجاع شيك رقم {chk['check_no']}", [
                {"account_id": p_acc, "partner_id": chk["partner_id"], "debit": chk["amount"], "credit": 0, "description": "مرتجع شيك"},
                {"account_id": check_acc, "debit": 0, "credit": chk["amount"], "description": "إلغاء شيك"}
            ], "check_return", iid, datetime.now().strftime("%Y-%m-%d"))
            
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE checks SET status='returned' WHERE id=?", (iid,))
            conn.commit(); conn.close()
            
            messagebox.showinfo("تم", "تم ارتجاع الشيك وترحيل القيد", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)

class CheckDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, check_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.check_id = check_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل شيك" if check_id else "شيك جديد",
            700, 600,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._partner_map = {}
        self._load_lookups()
        self._build(c)
        if check_id:
            self._load_check(check_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._partner_map = {"": None}
        for r in cur.fetchall():
            self._partner_map[r["name"]] = r["id"]
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="رقم الشيك *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.check_no_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.check_no_var, width=25)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="النوع *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.type_var = tk.StringVar(value="incoming")
        ttk.Combobox(
            f, textvariable=self.type_var,
            values=["incoming", "outgoing"], state="readonly", width=15,
        ).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="اسم البنك:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.bank_name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.bank_name_var, width=25)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="الجهة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.partner_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.partner_var,
            values=list(self._partner_map.keys()), state="readonly", width=25,
        ).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تاريخ الاستحقاق *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.due_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.due_date_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="المبلغ *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.amount_var, width=20).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.status_var = tk.StringVar(value="under_collection")
        ttk.Combobox(
            f, textvariable=self.status_var,
            values=list(CHECK_STATUS_LABELS.keys()), state="readonly", width=25,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=50, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_check(self, cid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM checks WHERE id=?", (cid,))
        r = cur.fetchone()
        if not r:
            conn.close()
            self.destroy()
            return
        self.check_no_var.set(r["check_no"])
        self.type_var.set(r["check_type"] or "incoming")
        self.bank_name_var.set(r["bank_name"] or "")
        self.due_date_var.set(r["due_date"] or datetime.now().strftime("%Y-%m-%d"))
        self.amount_var.set(str(r["amount"] or 0))
        self.status_var.set(r["status"] or "under_collection")
        self.notes_text.insert("1.0", r["notes"] or "")
        if r["partner_id"]:
            for k, v in self._partner_map.items():
                if v == r["partner_id"]:
                    self.partner_var.set(k)
                    break
        conn.close()

    def _save(self):
        check_no = self.check_no_var.get().strip()
        if not check_no:
            messagebox.showwarning("تنبيه", "رقم الشيك مطلوب", parent=self)
            return
        try:
            amount = float(self.amount_var.get() or 0)
        except ValueError:
            amount = 0
        if amount <= 0:
            messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=self)
            return

        partner_id = self._partner_map.get(self.partner_var.get())
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.check_id:
                cur.execute("""
                    UPDATE checks SET
                        check_no=?, check_type=?, bank_name=?, due_date=?,
                        amount=?, status=?, partner_id=?, notes=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    check_no, self.type_var.get(),
                    self.bank_name_var.get() or None, self.due_date_var.get(),
                    amount, self.status_var.get(),
                    partner_id, notes or None, self.check_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO checks
                    (company_id, check_no, check_type, bank_name, due_date,
                     amount, status, partner_id, notes)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, check_no, self.type_var.get(),
                    self.bank_name_var.get() or None, self.due_date_var.get(),
                    amount, self.status_var.get(),
                    partner_id, notes or None,
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 6: REPORTS
# ============================================================
class ReportsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent

    def build(self):
        c = get_colors()

        # Report selector
        selector = tk.Frame(self.parent, bg=c["bg"])
        selector.pack(fill="x", padx=10, pady=8)

        tk.Label(selector, text="التقرير:", bg=c["bg"]).pack(side="right", padx=5)
        self.report_var = tk.StringVar(value="bank_movements")
        ttk.Combobox(
            selector, textvariable=self.report_var,
            values=["bank_movements", "balances", "pending_checks"],
            state="readonly", width=25,
        ).pack(side="right", padx=5)

        make_button(selector, "🔄 عرض", self._refresh, "primary", 12).pack(side="right", padx=5)
        make_button(selector, "📤 تصدير CSV", self._export_csv, "info", 12).pack(side="left", padx=5)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree = ttk.Treeview(tree_frame, show="headings", height=20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.status_label = tk.Label(
            self.parent, text="", bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", side="bottom", pady=4)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        report = self.report_var.get()
        if report == "bank_movements":
            self._render_bank_movements()
        elif report == "balances":
            self._render_balances()
        elif report == "pending_checks":
            self._render_pending_checks()

    def _render_bank_movements(self):
        cols = ("التاريخ", "الخزينة/البنك", "النوع", "رقم المرجع", "المبلغ", "البيان")
        widths = [100, 180, 100, 140, 120, 250]
        self._configure_cols(cols, widths)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT r.receipt_date AS date, b.name AS bank,
                   'قبض' AS type, r.receipt_no AS ref_no,
                   r.amount, r.description
            FROM cash_receipts r
            LEFT JOIN banks b ON r.bank_id = b.id
            WHERE r.company_id=? AND r.status='posted' AND r.is_deleted=0
            UNION ALL
            SELECT p.payment_date, b.name, 'صرف', p.payment_no,
                   p.amount, p.description
            FROM cash_payments p
            LEFT JOIN banks b ON p.bank_id = b.id
            WHERE p.company_id=? AND p.status='posted' AND p.is_deleted=0
            UNION ALL
            SELECT t.transfer_date, 
                   (b1.name || ' ← ' || b2.name), 'تحويل', t.transfer_no,
                   t.amount, t.description
            FROM cash_transfers t
            LEFT JOIN banks b1 ON t.from_bank_id = b1.id
            LEFT JOIN banks b2 ON t.to_bank_id = b2.id
            WHERE t.company_id=? AND t.status='posted' AND t.is_deleted=0
            ORDER BY date DESC
            LIMIT 500
        """, (self.company_id, self.company_id, self.company_id))
        rows = cur.fetchall()
        conn.close()

        for r in rows:
            self.tree.insert("", "end", values=(
                r["date"] or "", r["bank"] or "-", r["type"] or "",
                r["ref_no"] or "", f"{r['amount'] or 0:,.2f}",
                (r["description"] or "")[:40],
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} حركة")

    def _render_balances(self):
        cols = ("ID", "الكود", "الاسم", "النوع", "العملة", "الرصيد الحالي")
        widths = [50, 100, 200, 70, 60, 150]
        self._configure_cols(cols, widths)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, bank_type, currency, current_balance
            FROM banks
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY bank_type, code
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        total = 0
        for r in rows:
            total += float(r["current_balance"] or 0)
            self.tree.insert("", "end", values=(
                r["id"], r["code"], r["name"],
                BANK_TYPE_LABELS.get(r["bank_type"], r["bank_type"]),
                r["currency"] or "EGP",
                f"{r['current_balance'] or 0:,.2f}",
            ))
        self.status_label.config(text=f"عدد: {len(rows)} | الإجمالي: {total:,.2f}")

    def _render_pending_checks(self):
        cols = ("ID", "رقم الشيك", "النوع", "البنك", "الاستحقاق", "المبلغ", "الجهة")
        widths = [50, 120, 80, 180, 120, 120, 200]
        self._configure_cols(cols, widths)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT c.id, c.check_no, c.check_type, c.bank_name,
                   c.due_date, c.amount, p.name AS partner_name
            FROM checks c
            LEFT JOIN partners p ON c.partner_id = p.id
            WHERE c.company_id=? AND c.status='under_collection' AND c.is_deleted=0
            ORDER BY c.due_date
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        total = 0
        for r in rows:
            total += float(r["amount"] or 0)
            type_ar = "وارد" if r["check_type"] == "incoming" else "صادر"
            self.tree.insert("", "end", values=(
                r["id"], r["check_no"], type_ar,
                r["bank_name"] or "-", r["due_date"] or "-",
                f"{r['amount'] or 0:,.2f}",
                r["partner_name"] or "-",
            ))
        self.status_label.config(
            text=f"عدد: {len(rows)} | الإجمالي: {total:,.2f}"
        )

    def _configure_cols(self, cols, widths):
        self.tree["columns"] = cols
        for col, width in zip(cols, widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, anchor="center")

    def _export_csv(self):
        if not self.tree.get_children():
            messagebox.showinfo("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile=f"treasury_{self.report_var.get()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(self.tree["columns"])
                for child in self.tree.get_children():
                    w.writerow(self.tree.item(child)["values"])
            messagebox.showinfo("تم", f"تم التصدير إلى:\n{path}", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# END OF treasury.py v4.0
# ============================================================

# ============================================================
# TAB 7: BANK RECONCILIATION
# ============================================================

# ============================================================
# TAB 7: BANK RECONCILIATION (Odoo 17 Style)
# ============================================================
import csv
from tkinter import filedialog
from core.accounting_engine import get_mapping

class BankReconciliationTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self._bank_map = {}
        self.tree_stmt = None
        self.tree_je = None
        self.stmt_lines = []
        self.je_lines = []

    def build(self):
        c = get_colors()
        
        # 1. Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        
        tk.Label(toolbar, text="البنك/الخزينة:", bg=c["bg"]).pack(side="right", padx=5)
        self.bank_var = tk.StringVar()
        self.bank_combo = ttk.Combobox(toolbar, textvariable=self.bank_var, state="readonly", width=25)
        self.bank_combo.pack(side="right", padx=5)
        self.bank_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh())
        
        make_button(toolbar, "📥 استيراد كشف بنك (CSV)", self._import_csv, "success", 22).pack(side="left", padx=5)
        make_button(toolbar, "🤖 مطابقة تلقائية", self._auto_match, "info", 16).pack(side="left", padx=5)
        make_button(toolbar, "🔗 مطابقة يدوية", self._manual_match, "warning", 16).pack(side="left", padx=5)
        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=5)

        # 2. PanedWindow (Top: Statement, Bottom: Journal Entries)
        pane = tk.PanedWindow(self.parent, orient="vertical", bg=c["bg"])
        pane.pack(fill="both", expand=True, padx=10, pady=10)

        # Top Frame (Bank Statement)
        top_frame = tk.Frame(pane, bg=c["bg"])
        tk.Label(top_frame, text="📄 حركات كشف البنك (Imported)", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(anchor="e", pady=2)
        
        self.tree_stmt = make_tree(top_frame, ("ID", "التاريخ", "البيان", "المبلغ", "الحالة"), [50, 100, 300, 100, 100], 8)
        self.tree_stmt.pack(fill="both", expand=True, side="right")
        pane.add(top_frame, height=250)

        # Bottom Frame (Journal Entries)
        bottom_frame = tk.Frame(pane, bg=c["bg"])
        tk.Label(bottom_frame, text="📖 قيود النظام (Unreconciled)", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(anchor="e", pady=2)
        
        self.tree_je = make_tree(bottom_frame, ("ID", "التاريخ", "رقم القيد", "البيان", "مدين", "دائن", "الحالة"), [50, 100, 120, 250, 100, 100, 100], 8)
        self.tree_je.pack(fill="both", expand=True, side="right")
        pane.add(bottom_frame, height=250)

        self._load_banks()

    def _load_banks(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name, account_id FROM banks WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._bank_map = {r["name"]: {"id": r["id"], "acc_id": r["account_id"]} for r in cur.fetchall()}
        conn.close()
        
        self.bank_combo["values"] = list(self._bank_map.keys())
        if self._bank_map:
            self.bank_combo.current(0)
            self._refresh()

    def _refresh(self):
        bank_name = self.bank_var.get()
        if not bank_name or bank_name not in self._bank_map:
            return
            
        bank_id = self._bank_map[bank_name]["id"]
        acc_id = self._bank_map[bank_name]["acc_id"]
        
        # Clear trees
        for r in self.tree_stmt.get_children(): self.tree_stmt.delete(r)
        for r in self.tree_je.get_children(): self.tree_je.delete(r)
        
        conn = get_conn(); cur = conn.cursor()
        
        # 1. Load Bank Statement Lines (Unreconciled)
        cur.execute("""
            SELECT bsl.id, bsl.date, bsl.payment_ref, bsl.amount 
            FROM bank_statement_lines bsl
            JOIN bank_statements bs ON bsl.statement_id = bs.id
            WHERE bs.account_id = ? AND bsl.is_reconciled = 0
        """, (acc_id,)) # Note: Using acc_id as journal_id proxy here, assuming 1 bank = 1 journal
        
        self.stmt_lines = [dict(r) for r in cur.fetchall()]
        for r in self.stmt_lines:
            amt_str = f"{r['amount']:,.2f}"
            self.tree_stmt.insert("", "end", iid=r["id"], values=(r["id"], r["date"], r["payment_ref"], amt_str, "غير مطابق"))
            
        # 2. Load Journal Lines (Unreconciled)
        cur.execute("""
            SELECT jl.id, je.entry_date, je.entry_no, jl.description, jl.debit, jl.credit, jl.is_reconciled
            FROM journal_lines jl
            JOIN journal_entries je ON jl.entry_id = je.id
            WHERE jl.account_id = ? AND je.status = 'posted' AND (jl.is_reconciled = 0 OR jl.is_reconciled IS NULL)
        """, (acc_id,))
        
        self.je_lines = [dict(r) for r in cur.fetchall()]
        for r in self.je_lines:
            d_str = f"{r['debit']:,.2f}" if r['debit'] > 0 else ""
            c_str = f"{r['credit']:,.2f}" if r['credit'] > 0 else ""
            self.tree_je.insert("", "end", iid=r["id"], values=(r["id"], r["entry_date"], r["entry_no"], r["description"], d_str, c_str, "غير مطابق"))
            
        conn.close()

    def _import_csv(self):
        bank_name = self.bank_var.get()
        if not bank_name:
            return messagebox.showwarning("تنبيه", "اختر البنك أولاً", parent=self.app)
            
        bank_id = self._bank_map[bank_name]["id"]
        acc_id = self._bank_map[bank_name]["acc_id"]
        
        path = filedialog.askopenfilename(title="اختر كشف البنك", filetypes=[("CSV", "*.csv")])
        if not path: return
        
        conn = get_conn(); cur = conn.cursor()
        try:
            # Create a Header for this statement
            cur.execute("INSERT INTO bank_statements (company_id, journal_id, name, date) VALUES (?, ?, ?, ?)",
                        (self.company_id, acc_id, f"كشف {bank_name}", datetime.now().strftime("%Y-%m-%d")))
            stmt_id = cur.lastrowid
            
            count = 0
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                next(reader, None) # Skip header
                for row in reader:
                    if not row or len(row) < 3: continue
                    # Assume format: Date, Description, Amount
                    date_str = row[0].strip()
                    desc = row[1].strip()
                    try:
                        amt = float(row[2].strip().replace(',', ''))
                    except ValueError:
                        continue # Skip invalid amounts
                        
                    cur.execute("""
                        INSERT INTO bank_statement_lines (statement_id, date, payment_ref, amount)
                        VALUES (?, ?, ?, ?)
                    """, (stmt_id, date_str, desc, amt))
                    count += 1
            conn.commit()
            messagebox.showinfo("تم", f"تم استيراد {count} حركة بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

    def _auto_match(self):
        from datetime import datetime, timedelta
        
        unmatched_stmt = list(self.stmt_lines)
        unmatched_je = list(self.je_lines)
        matches = []
        
        for stmt in list(unmatched_stmt):
            s_date = datetime.strptime(stmt["date"], "%Y-%m-%d").date()
            s_amt = stmt["amount"]
            
            for je in list(unmatched_je):
                j_date = datetime.strptime(je["entry_date"], "%Y-%m-%d").date()
                j_amt = je["debit"] - je["credit"]
                
                # Match logic: Amount exactly equal, Date within 3 days
                if abs(s_amt - j_amt) < 0.01 and abs((s_date - j_date).days) <= 3:
                    matches.append((stmt["id"], je["id"]))
                    unmatched_stmt.remove(stmt)
                    unmatched_je.remove(je)
                    break # Move to next statement line
                    
        if not matches:
            return messagebox.showinfo("لا يوجد مطابقة", "لم يتم العثور على أي حركات متطابقة (المبلغ والتاريخ).", parent=self.app)
            
        if not messagebox.askyesno("تأكيد", f"تم العثور على {len(matches)} مطابقة. هل تريد تأكيدها؟", parent=self.app):
            return
            
        conn = get_conn(); cur = conn.cursor()
        try:
            for stmt_id, je_id in matches:
                cur.execute("UPDATE bank_statement_lines SET is_reconciled=1 WHERE id=?", (stmt_id,))
                cur.execute("UPDATE journal_lines SET is_reconciled=1 WHERE id=?", (je_id,))
            conn.commit()
            messagebox.showinfo("تم", f"تمت مطابقة {len(matches)} حركة بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

    def _manual_match(self):
        stmt_sel = self.tree_stmt.selection()
        je_sel = self.tree_je.selection()
        
        if not stmt_sel or not je_sel:
            return messagebox.showwarning("تنبيه", "يجب تحديد سطر من كشف البنك وسطر من قيود النظام للمطابقة", parent=self.app)
            
        stmt_id = int(stmt_sel[0])
        je_id = int(je_sel[0])
        
        # Verify amounts match visually (optional but good practice)
        stmt_amt = float(self.tree_stmt.item(stmt_sel[0], "values")[3].replace(',', ''))
        je_amt_str = self.tree_je.item(je_sel[0], "values")[4] or self.tree_je.item(je_sel[0], "values")[5]
        je_amt = float(je_amt_str.replace(',', ''))
        
        if abs(stmt_amt - je_amt) > 0.01:
            if not messagebox.askyesno("تنبيه", "المبالغ غير متطابقة! هل أنت متأكد من المطابقة اليدوية؟", parent=self.app):
                return
        
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE bank_statement_lines SET is_reconciled=1 WHERE id=?", (stmt_id,))
            cur.execute("UPDATE journal_lines SET is_reconciled=1 WHERE id=?", (je_id,))
            conn.commit()
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

# ============================================================
# END OF Bank Reconciliation Tab
# ============================================================
