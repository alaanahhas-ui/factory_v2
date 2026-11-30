# -*- coding: utf-8 -*-
"""
Factory v3 — Accounting Module (v4.0 — Odoo 17 Style)
=======================================================
المحاسبة — إعادة بناء كاملة 100% من الصفر.

التابات:
1. 📒 دليل الحسابات (account.account — شجرة هرمية كاملة)
2. 📝 القيود اليومية (account.move — قيود محاسبية كاملة)
3. ⚖️ ميزان المراجعة (Trial Balance)
4. 📊 دفتر الأستاذ (General Ledger)
5. 👥 الأستاذ المساعد (Partner Ledger)
6. 💰 الميزانية العمومية (Balance Sheet)
7. 📈 قائمة الدخل (Profit & Loss)
8. 🧾 تقرير ضريبي (Tax Report)
9. 🔄 التسويات والإقفال (Reconciliation & Close)

الميزات:
- شجرة حسابات هرمية (parent/child) — قابلة للتوسع
- قيود كاملة (Header + Lines + Partner + Tax + Cost Center)
- تقارير مالية دقيقة (Backend موجود في accounting_engine v6.0)
- Odoo 17 style: Header + Toolbar + Treeview + Form Dialogs
- Soft delete لكل الحسابات والقيود

Author: Factory v3 Team
Date: 2026-10-25
Version: 4.0
"""

import os
import json
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe, build_standard_screen,
    show_preview,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import (
    post_entry, reverse_entry,
    get_trial_balance, get_balance_sheet, get_income_statement,
)


# ============================================================
# CONSTANTS
# ============================================================
ACCOUNT_TYPE_LABELS = {
    "asset": "أصول",
    "liability": "التزامات",
    "equity": "حقوق ملكية",
    "revenue": "إيرادات",
    "expense": "مصروفات",
}
ACCOUNT_NATURE_LABELS = {
    "debit": "مدين",
    "credit": "دائن",
}
JOURNAL_TYPE_LABELS = {
    "sale": "بيع",
    "purchase": "شراء",
    "cash": "خزينة",
    "bank": "بنك",
    "general": "عام",
    "opening": "افتتاحي",
}
ENTRY_STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّل",
    "cancelled": "ملغى",
    "reversed": "معكوس",
}


# ============================================================
# MAIN MODULE (Container)
# ============================================================
class AccountingModule:
    """Container رئيسي — 9 تابات"""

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
            header, text="📊 الحسابات والتقارير",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold"),
        ).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # Tab 1: Chart of Accounts
        tab1 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab1, text="📒 دليل الحسابات")
        ChartOfAccountsTab(self.app, self.company_id, tab1).build()

        # Tab 2: Journal Entries
        tab2 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab2, text="📝 القيود اليومية")
        JournalEntriesTab(self.app, self.company_id, tab2).build()

        # Tab 3: Trial Balance
        tab3 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab3, text="⚖️ ميزان المراجعة")
        TrialBalanceTab(self.app, self.company_id, tab3).build()

        # Tab 4: General Ledger
        tab4 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab4, text="📊 دفتر الأستاذ")
        GeneralLedgerTab(self.app, self.company_id, tab4).build()

        # Tab 5: Partner Ledger
        tab5 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab5, text="👥 الأستاذ المساعد")
        PartnerLedgerTab(self.app, self.company_id, tab5).build()

        # Tab 6: Balance Sheet
        tab6 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab6, text="💰 الميزانية")
        BalanceSheetTab(self.app, self.company_id, tab6).build()

        # Tab 7: Profit & Loss
        tab7 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab7, text="📈 قائمة الدخل")
        ProfitLossTab(self.app, self.company_id, tab7).build()

        # Tab 8: Tax Report
        tab8 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab8, text="🧾 تقرير ضريبي")
        TaxReportTab(self.app, self.company_id, tab8).build()

        # Tab 9: Reconciliation
        tab9 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab9, text="🔄 التسويات")
        ReconciliationTab(self.app, self.company_id, tab9).build()

        # Tab 10: 📊 تقارير المحاسبة المتقدمة (مع PDF احترافي)
        try:
            from modules.accounting_reports import AccountingReportsModule
            tab10 = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab10, text="📊 تقارير متقدمة")
            AccountingReportsModule(self.app).show(parent=tab10)
        except Exception as e:
            pass

        # Tab 11: 📈 التقارير المالية الختامية (Aging, Partner TB, Cash Flow)
        try:
            from modules.financial_statements import FinancialStatementsModule
            tab11 = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab11, text="📈 تقارير مالية ختامية")
            FinancialStatementsModule(self.app).show(parent=tab11)
        except Exception as e:
            tk.Label(
                tab9, text=f"⚠️ التقارير المالية الختامية غير متوفرة: {e}",
                bg=c["bg"], fg="red"
            ).pack()


# ═══════════════════════════════════════════════════════════
# TAB 1: CHART OF ACCOUNTS (شجرة الحسابات)
# ═══════════════════════════════════════════════════════════
class ChartOfAccountsTab:
    """شجرة حسابات هرمية — Odoo 17 style"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_accounts = []  # flat list
        self._children_map = {}  # parent_id -> [children]

    def build(self):
        screen = build_standard_screen(
            self.parent, "📒 دليل الحسابات",
            self._refresh, self._add, self._edit, self._delete,
            None, None, self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        # Treeview — hierarchical
        cols = ("م", "الكود", "الاسم", "الاسم (EN)", "النوع", "الطبيعة", "مجموعة", "نشط", "رصيد")
        widths = [50, 100, 200, 150, 100, 80, 60, 60, 120]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        # ربط الأحداث
        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        # عرض شجرة: bind على expand
        self.tree.bind("<<TreeviewOpen>>", self._on_expand)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, parent_id, code, name, name_en, account_type,
                   account_nature, level, is_group, is_active,
                   opening_balance, opening_balance_type
            FROM chart_of_accounts
            WHERE company_id=? AND is_deleted=0
            ORDER BY code
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        self._all_accounts = [dict(r) for r in rows]
        self._children_map = {}
        roots = []
        for acc in self._all_accounts:
            pid = acc["parent_id"]
            if pid:
                self._children_map.setdefault(pid, []).append(acc)
            else:
                roots.append(acc)

        # عرض الجذور فقط (مع expand للمستويات الفرعية)
        for acc in roots:
            self._insert_node(acc, parent_iid="")

        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_accounts)} حساب")

    def _insert_node(self, acc, parent_iid=""):
        has_children = acc["id"] in self._children_map
        node_text = "📁" if has_children else ("📄" if not acc["is_group"] else "📂")
        account_type_label = ACCOUNT_TYPE_LABELS.get(acc["account_type"], acc["account_type"])
        nature_label = ACCOUNT_NATURE_LABELS.get(acc["account_nature"], acc["account_nature"])

        iid = self.tree.insert(
            parent_iid, "end", iid=str(acc["id"]),
            text=f" {node_text} {acc['code']}",
            values=(
                acc["id"], acc["code"], acc["name"], acc["name_en"] or "-",
                account_type_label, nature_label,
                "✓" if acc["is_group"] else "",
                "✓" if acc["is_active"] else "✗",
                f"{acc['opening_balance'] or 0:,.2f}",
            ),
            open=False,
        )

        # إضافة placeholder للـ expand
        if has_children:
            self.tree.insert(iid, "end", text="\u200b", tags=("placeholder",))

    def _on_expand(self, event):
        """عند فتح عقدة — إضافة الأبناء إن لم يكونوا موجودين"""
        sel = self.tree.focus()
        if not sel:
            return
        # ابحث عن placeholder
        children = self.tree.get_children(sel)
        if len(children) == 1 and self.tree.item(children[0], "text") == "\u200b":
            self.tree.delete(children[0])
            acc_id = int(sel)
            acc_children = self._children_map.get(acc_id, [])
            for child in acc_children:
                self._insert_node(child, parent_iid=sel)

    def _on_search(self, value):
        if not value:
            self._refresh()
            return

        v = value.strip().lower()
        filtered = [
            acc for acc in self._all_accounts
            if v in str(acc["code"]).lower()
            or v in str(acc["name"]).lower()
            or v in str(acc["name_en"] or "").lower()
        ]

        for r in self.tree.get_children():
            self.tree.delete(r)

        # عرض مسطح للنتائج
        for acc in filtered:
            account_type_label = ACCOUNT_TYPE_LABELS.get(acc["account_type"], acc["account_type"])
            nature_label = ACCOUNT_NATURE_LABELS.get(acc["account_nature"], acc["account_nature"])
            self.tree.insert(
                "", "end", iid=f"search_{acc['id']}",
                values=(
                    acc["id"], acc["code"], acc["name"], acc["name_en"] or "-",
                    account_type_label, nature_label,
                    "✓" if acc["is_group"] else "",
                    "✓" if acc["is_active"] else "✗",
                    f"{acc['opening_balance'] or 0:,.2f}",
                ),
            )

        if self.status_label:
            self.status_label.config(text=f"نتائج: {len(filtered)} / {len(self._all_accounts)}")

    def _sel(self):
        sel = self.tree.selection()
        if not sel:
            return None
        iid = sel[0]
        if iid.startswith("search_"):
            return int(iid.replace("search_", ""))
        return int(iid)

    def _add(self):
        AccountDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر حساباً أولاً", parent=self.app)
            return
        AccountDialog(self.app, self.company_id, self._refresh, account_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر حساباً أولاً", parent=self.app)
            return

        # تحقق: هل هناك قيود على هذا الحساب؟
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM journal_lines WHERE account_id=?", (iid,))
        cnt = cur.fetchone()["cnt"]
        if cnt > 0:
            conn.close()
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن حذف حساب له {cnt} قيد محاسبي",
                parent=self.app,
            )
            return
        conn.close()

        if not messagebox.askyesno("تأكيد", "حذف الحساب؟ (حذف منطقي)", parent=self.app):
            return

        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE chart_of_accounts SET is_deleted=1 WHERE id=?",
                (iid,),
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


# ═══════════════════════════════════════════════════════════
# ACCOUNT DIALOG (Odoo 17 — إنشاء/تعديل حساب)
# ═══════════════════════════════════════════════════════════
class AccountDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, account_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.account_id = account_id

        # Lookups
        self._parent_map = {}
        self._currency_map = {}

        c = get_colors()
        self.title("تعديل حساب" if account_id else "حساب جديد")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.55), 800)
        h = min(int(sh * 0.80), 700)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load_lookups()
        if account_id:
            self._load_account(account_id)
        else:
            self._init_new()

    def _build(self, c):
        # Action Buttons
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)

        make_button(btn_frame, "💾 حفظ", self._save, "success", 16).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 14).pack(side="right", padx=10)

        # Main
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=20, pady=10)

        # Header
        hf = tk.LabelFrame(
            main, text=" بيانات الحساب ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=8,
        )
        hf.pack(fill="x", pady=5)

        # Code
        tk.Label(hf, text="الكود *:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.code_var = tk.StringVar()
        code_entry = tk.Entry(hf, textvariable=self.code_var, width=20)
        code_entry.grid(row=0, column=1, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(code_entry)

        tk.Label(hf, text="الحساب الأب:", bg=c["bg"]).grid(row=0, column=2, sticky="e", padx=5, pady=4)
        self.parent_var = tk.StringVar()
        self.parent_combo = ttk.Combobox(hf, textvariable=self.parent_var, state="readonly", width=30)
        self.parent_combo.grid(row=0, column=3, sticky="w", padx=5, pady=4)

        # Name
        tk.Label(hf, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.name_var = tk.StringVar()
        name_entry = tk.Entry(hf, textvariable=self.name_var, width=50)
        name_entry.grid(row=1, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(name_entry)

        # Name EN
        tk.Label(hf, text="الاسم (EN):", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=4)
        self.name_en_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.name_en_var, width=50).grid(row=2, column=1, columnspan=3, sticky="w", padx=5, pady=4)

        # Type + Nature
        tk.Label(hf, text="النوع *:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.type_var = tk.StringVar(value="asset")
        ttk.Combobox(
            hf, textvariable=self.type_var,
            values=list(ACCOUNT_TYPE_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=3, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="الطبيعة:", bg=c["bg"]).grid(row=3, column=2, sticky="e", padx=5, pady=4)
        self.nature_var = tk.StringVar(value="debit")
        ttk.Combobox(
            hf, textvariable=self.nature_var,
            values=list(ACCOUNT_NATURE_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=3, column=3, sticky="w", padx=5, pady=4)

        # Level + Is Group + Reconcile
        tk.Label(hf, text="المستوى:", bg=c["bg"]).grid(row=4, column=0, sticky="e", padx=5, pady=4)
        self.level_var = tk.StringVar(value="1")
        tk.Entry(hf, textvariable=self.level_var, width=10).grid(row=4, column=1, sticky="w", padx=5, pady=4)

        self.is_group_var = tk.IntVar(value=0)
        tk.Checkbutton(
            hf, text="مجموعة (غير قابل للترحيل)", variable=self.is_group_var, bg=c["bg"],
        ).grid(row=4, column=2, columnspan=2, sticky="w", padx=5, pady=4)

        # Currency
        tk.Label(hf, text="العملة:", bg=c["bg"]).grid(row=5, column=0, sticky="e", padx=5, pady=4)
        self.currency_var = tk.StringVar(value="EGP")
        self.currency_combo = ttk.Combobox(hf, textvariable=self.currency_var, state="readonly", width=20)
        self.currency_combo.grid(row=5, column=1, sticky="w", padx=5, pady=4)

        self.reconcile_var = tk.IntVar(value=0)
        tk.Checkbutton(
            hf, text="قابل للتسوية", variable=self.reconcile_var, bg=c["bg"],
        ).grid(row=5, column=2, columnspan=2, sticky="w", padx=5, pady=4)

        # Opening Balance
        tk.Label(hf, text="رصيد افتتاحي:", bg=c["bg"]).grid(row=6, column=0, sticky="e", padx=5, pady=4)
        self.opening_var = tk.StringVar(value="0")
        tk.Entry(hf, textvariable=self.opening_var, width=20).grid(row=6, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="طبيعة الرصيد:", bg=c["bg"]).grid(row=6, column=2, sticky="e", padx=5, pady=4)
        self.opening_type_var = tk.StringVar(value="debit")
        ttk.Combobox(
            hf, textvariable=self.opening_type_var,
            values=list(ACCOUNT_NATURE_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=6, column=3, sticky="w", padx=5, pady=4)

        # Notes
        tk.Label(hf, text="ملاحظات:", bg=c["bg"]).grid(row=7, column=0, sticky="ne", padx=5, pady=4)
        self.notes_text = tk.Text(hf, width=50, height=3)
        self.notes_text.grid(row=7, column=1, columnspan=3, sticky="w", padx=5, pady=4)

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(hf, text="نشط", variable=self.active_var, bg=c["bg"]).grid(
            row=8, column=1, sticky="w", padx=5, pady=4,
        )

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()

        # Parents (accounts that are is_group=1)
        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_deleted=0 AND is_group=1
            ORDER BY code
        """, (self.company_id,))
        self._parent_map = {"": None}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._parent_map[label] = r["id"]
        self.parent_combo["values"] = list(self._parent_map.keys())

        # Currencies
        cur.execute("SELECT code FROM currencies WHERE is_active=1 ORDER BY code")
        currencies = [r["code"] for r in cur.fetchall()]
        if not currencies:
            currencies = ["EGP"]
        self.currency_combo["values"] = currencies

        conn.close()

    def _init_new(self):
        try:
            # generate new code
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT MAX(CAST(SUBSTR(code, 5) AS INTEGER))
                FROM chart_of_accounts
                WHERE company_id=? AND code LIKE 'ACC-%'
            """, (self.company_id,))
            max_n = cur.fetchone()[0] or 0
            conn.close()
            self.code_var.set(f"ACC-{str(max_n + 1).zfill(3)}")
        except Exception:
            self.code_var.set("ACC-001")

        self.type_var.set("asset")
        self.nature_var.set("debit")
        self.currency_var.set("EGP")
        self.active_var.set(1)

    def _load_account(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM chart_of_accounts WHERE id=?", (iid,))
        acc = cur.fetchone()
        if not acc:
            conn.close()
            self.destroy()
            return

        self.code_var.set(acc["code"] or "")
        self.name_var.set(acc["name"] or "")
        self.name_en_var.set(acc["name_en"] or "")
        self.type_var.set(acc["account_type"] or "asset")
        self.nature_var.set(acc["account_nature"] or "debit")
        self.level_var.set(str(acc["level"] or 1))
        self.is_group_var.set(int(acc["is_group"] or 0))
        self.reconcile_var.set(int(acc["reconcile"] or 0))
        self.currency_var.set(acc["currency"] or "EGP")
        self.opening_var.set(str(acc["opening_balance"] or 0))
        self.opening_type_var.set(acc["opening_balance_type"] or "debit")
        self.active_var.set(int(acc["is_active"] or 1))

        if acc["notes"]:
            self.notes_text.insert("1.0", acc["notes"])

        if acc["parent_id"]:
            for k, v in self._parent_map.items():
                if v == acc["parent_id"]:
                    self.parent_var.set(k)
                    break

        conn.close()

    def _save(self):
        code = self.code_var.get().strip()
        name = self.name_var.get().strip()
        if not code or not name:
            messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
            return

        try:
            level = int(self.level_var.get() or 1)
            opening = float(self.opening_var.get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "قيم غير صحيحة", parent=self)
            return

        parent_id = self._parent_map.get(self.parent_var.get())

        conn = get_conn()
        cur = conn.cursor()
        try:
            notes = self.notes_text.get("1.0", "end").strip()

            if self.account_id:
                cur.execute("""
                    UPDATE chart_of_accounts SET
                        code=?, parent_id=?, name=?, name_en=?, account_type=?,
                        account_nature=?, level=?, is_group=?, reconcile=?,
                        currency=?, opening_balance=?, opening_balance_type=?,
                        notes=?, is_active=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    code, parent_id, name, self.name_en_var.get() or None,
                    self.type_var.get(), self.nature_var.get(), level,
                    self.is_group_var.get(), self.reconcile_var.get(),
                    self.currency_var.get(), opening, self.opening_type_var.get(),
                    notes or None, self.active_var.get(), self.account_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO chart_of_accounts
                    (company_id, code, parent_id, name, name_en, account_type,
                     account_nature, level, is_group, reconcile,
                     currency, opening_balance, opening_balance_type,
                     notes, is_active)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, parent_id, name, self.name_en_var.get() or None,
                    self.type_var.get(), self.nature_var.get(), level,
                    self.is_group_var.get(), self.reconcile_var.get(),
                    self.currency_var.get(), opening, self.opening_type_var.get(),
                    notes or None, self.active_var.get(),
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


# ═══════════════════════════════════════════════════════════
# ⚠️ باقي التابات (Journal Entries + Trial Balance + ...)
#    في الرسائل التالية (B + C + D)
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 68_accounting_v4.txt — الجزء B)
# TAB 2: Journal Entries + Entry Dialog + Line Dialog
# ═══════════════════════════════════════════════════════════


# ============================================================
# TAB 2: JOURNAL ENTRIES (القيود اليومية)
# ============================================================
class JournalEntriesTab:
    def _print(self):
        # [P09] Smart Print for Journal Entries
        iid = self._sel()
        if not iid:
            # Print all
            from printing.report_base import export_tree_to_pdf
            export_tree_to_pdf(self.tree, "القيود اليومية", "journal_entries", self.company_id)
            return

        try:
            from printing.pdf_base import build_document, get_company_info
            from core.db import get_conn
            from core.ui_helpers import show_preview
            from tkinter import messagebox

            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT je.*, j.code AS j_code, j.name AS j_name FROM journal_entries je LEFT JOIN journals j ON je.journal_id = j.id WHERE je.id=?", (iid,))
            h = cur.fetchone()
            
            cur.execute("""SELECT jl.*, coa.code AS acc_code, coa.name AS acc_name, p.name AS partner_name FROM journal_lines jl JOIN chart_of_accounts coa ON jl.account_id = coa.id LEFT JOIN partners p ON jl.partner_id = p.id WHERE jl.entry_id=?""", (iid,))
            lines = cur.fetchall()
            
            info = get_company_info(self.company_id, conn)
            conn.close()

            if not h: return

            data = []
            for idx, l in enumerate(lines, 1):
                data.append({
                    "#": idx, 
                    "account": f"{l['acc_code']} - {l['acc_name']}",
                    "partner": l["partner_name"] or "-", 
                    "debit": float(l["debit"] or 0),
                    "credit": float(l["credit"] or 0), 
                    "desc": l["description"] or "",
                })

            pdf = build_document(
                company_info=info, 
                doc_title=f"قيد يومية - {h['entry_no']}",
                doc_header_fields=[
                    ("رقم القيد", h["entry_no"]), 
                    ("التاريخ", h["entry_date"]), 
                    ("البيان", h["description"] or "-"), 
                    ("اليومية", f"{h['j_code']} - {h['j_name']}" if h['j_code'] else "-")
                ],
                lines_data=data, 
                lines_columns=[
                    ("#", "#", 5, "CENTER"), 
                    ("account", "الحساب", 35, "RIGHT"), 
                    ("partner", "الشريك", 25, "RIGHT"), 
                    ("debit", "مدين", 15, "CENTER"), 
                    ("credit", "دائن", 15, "CENTER"), 
                    ("desc", "البيان", 40, "RIGHT")
                ],
                totals_data=[
                    ("إجمالي المدين", float(h["total_debit"] or 0), False), 
                    ("إجمالي الدائن", float(h["total_credit"] or 0), True)
                ],
                signatures=["المحاسب", "مراجع الحسابات", "المدير المالي"], 
                qr_data=f"JE:{h['entry_no']}", 
                orientation="landscape"
            )
            if pdf: 
                show_preview(None, pdf, f"قيد {h['entry_no']}")
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("خطأ", str(e), parent=self.app)

    """List of journal entries + Form Dialog"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.lines_tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="🔍 بحث:", bg=c["bg"]).pack(side="left", padx=4)
        self.search_var = tk.StringVar()
        e = tk.Entry(toolbar, textvariable=self.search_var, width=25)
        e.pack(side="left", padx=4)
        bind_windows_shortcuts(e)
        self.search_var.trace_add("write", lambda *a: self._refresh())

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=4)
        make_button(toolbar, "➕ قيد جديد", self._add, "success", 14).pack(side="right", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "info", 12).pack(side="right", padx=4)
        make_button(toolbar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=4)
        make_button(toolbar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=4)
        make_button(toolbar, "🔄 عكس", self._reverse, "info", 12).pack(side="right", padx=4)

        # PanedWindow: List + Lines
        pane = tk.PanedWindow(self.parent, orient="vertical", bg=c["bg"])
        pane.pack(fill="both", expand=True, padx=10, pady=5)

        # Upper: Entries list
        top = tk.Frame(pane, bg=c["bg"])
        cols = ("ID", "رقم القيد", "التاريخ", "البيان", "اليومية", "مدين", "دائن", "الحالة")
        widths = [50, 120, 100, 300, 100, 100, 100, 90]
        self.tree = make_tree(top, cols, widths, 12)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_select())
        self.tree.bind("<Double-1>", lambda e: self._edit())
        pane.add(top, height=350)

        # Lower: Lines detail
        bottom = tk.Frame(pane, bg=c["bg"])
        cols_detail = ("#", "الحساب", "الشريك", "مدين", "دائن", "البيان")
        widths_detail = [40, 250, 180, 110, 110, 200]
        self.lines_tree = make_tree(bottom, cols_detail, widths_detail, 8)
        self.lines_tree.pack(fill="both", expand=True, side="right")
        pane.add(bottom, height=200)

        # Status bar
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        for r in self.lines_tree.get_children():
            self.lines_tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT je.id, je.entry_no, je.entry_date, je.description,
                   je.total_debit, je.total_credit, je.status,
                   j.code AS journal_code, j.name AS journal_name
            FROM journal_entries je
            LEFT JOIN journals j ON je.journal_id = j.id
            WHERE je.company_id=? AND je.is_deleted=0
            ORDER BY je.id DESC
            LIMIT 500
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        search = (self.search_var.get() or "").strip().lower() if self.search_var else ""
        filtered = [
            r for r in self._all_rows
            if not search
            or search in str(r["entry_no"]).lower()
            or search in str(r["description"] or "").lower()
            or search in str(r["entry_date"]).lower()
        ]

        for row in filtered:
            journal_label = f"{row['journal_code'] or ''} - {row['journal_name'] or ''}"
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["entry_no"], row["entry_date"],
                row["description"] or "", journal_label,
                f"{row['total_debit'] or 0:,.2f}",
                f"{row['total_credit'] or 0:,.2f}",
                ENTRY_STATUS_LABELS.get(row["status"], row["status"]),
            ))

        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(filtered)} قيد / {len(self._all_rows)}")

    def _on_select(self):
        sel = self.tree.selection()
        if not sel:
            return
        entry_id = int(sel[0])

        for r in self.lines_tree.get_children():
            self.lines_tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT jl.id, jl.debit, jl.credit, jl.description,
                   coa.code AS account_code, coa.name AS account_name,
                   p.name AS partner_name
            FROM journal_lines jl
            JOIN chart_of_accounts coa ON jl.account_id = coa.id
            LEFT JOIN partners p ON jl.partner_id = p.id
            WHERE jl.entry_id=?
            ORDER BY jl.id
        """, (entry_id,))
        for idx, row in enumerate(cur.fetchall(), 1):
            self.lines_tree.insert("", "end", values=(
                idx,
                f"{row['account_code']} - {row['account_name']}",
                row["partner_name"] or "-",
                f"{row['debit']:,.2f}" if row["debit"] > 0 else "",
                f"{row['credit']:,.2f}" if row["credit"] > 0 else "",
                row["description"] or "",
            ))
        conn.close()

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM journal_entries WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        JournalEntryDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر قيداً أولاً", parent=self.app)
            return
        # ملاحظة: القيود المرحّلة لا تُعدّل — يجب عكسها أولاً
        status = self._get_status(iid)
        if status == "posted":
            messagebox.showwarning(
                "تنبيه",
                "لا يمكن تعديل قيد مرحّل. استخدم زر عكس لعكسه أولاً.",
                parent=self.app,
            )
            return
        JournalEntryDialog(self.app, self.company_id, self._refresh, entry_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر قيداً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف قيد مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف القيد؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE journal_entries SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

    def _reverse(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر قيداً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status != "posted":
            messagebox.showwarning("تنبيه", "يمكن عكس القيود المرحّلة فقط", parent=self.app)
            return
        reason = "عكس قيد"
        try:
            rev_id = reverse_entry(iid, reason, self.company_id)
            messagebox.showinfo("تم", f"تم عكس القيد. قيد جديد رقم: {rev_id}", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ═══════════════════════════════════════════════════════════
# JOURNAL ENTRY DIALOG (Odoo 17 — إنشاء/تعديل قيد)
# ═══════════════════════════════════════════════════════════
class JournalEntryDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, entry_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.entry_id = entry_id
        self.lines = []

        # Lookups
        self._account_map = {}
        self._journal_map = {}
        self._partner_map = {}

        c = get_colors()
        self.title("تعديل قيد" if entry_id else "قيد جديد")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.85), 1300)
        h = min(int(sh * 0.85), 900)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load_lookups()
        if entry_id:
            self._load_entry(entry_id)
        else:
            self._init_new()

    def _build(self, c):
        # Action buttons
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)

        make_button(btn_frame, "💾 حفظ كمسودة",
                    lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
        make_button(btn_frame, "✅ ترحيل (Post)",
                    lambda: self._save("posted"), "success", 16).pack(side="left", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 14).pack(side="right", padx=10)

        # Main
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=10, pady=5)

        # Header
        hf = tk.LabelFrame(
            main, text=" بيانات القيد ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=8,
        )
        hf.pack(fill="x", pady=5)

        # Row 0: journal + date + reference
        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.journal_var = tk.StringVar()
        self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=30)
        self.journal_combo.grid(row=0, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=0, column=2, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        date_entry = tk.Entry(hf, textvariable=self.date_var, width=15)
        date_entry.grid(row=0, column=3, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(date_entry)

        tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=5, pady=4)
        self.ref_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.ref_var, width=20).grid(row=0, column=5, sticky="w", padx=5, pady=4)

        # Row 1: description
        tk.Label(hf, text="البيان:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.desc_var = tk.StringVar()
        desc_entry = tk.Entry(hf, textvariable=self.desc_var, width=80)
        desc_entry.grid(row=1, column=1, columnspan=5, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(desc_entry)

        # Toolbar Lines
        tb = tk.Frame(main, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=5)
        tk.Label(tb, text="سطور القيد", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(side="right", padx=5)
        make_button(tb, "➕ إضافة سطر", self._add_line, "success", 14).pack(side="left", padx=3)
        make_button(tb, "✏️ تعديل سطر", self._edit_line, "warning", 12).pack(side="left", padx=3)
        make_button(tb, "🗑️ حذف سطر", self._delete_line, "danger", 12).pack(side="left", padx=3)

        # Tree
        tree_frame = tk.Frame(main, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الحساب", "الشريك", "الحساب التحليلي", "مدين", "دائن", "البيان")
        widths = [40, 200, 150, 120, 100, 100, 150]
        self.tree = make_tree(tree_frame, cols, widths, 8)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

        # Totals
        tf = tk.LabelFrame(main, text=" الإجماليات ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        tf.pack(fill="x", padx=10, pady=5)

        self.lbl_debit = tk.Label(tf, text="إجمالي مدين: 0.00", bg=c["bg"], anchor="e")
        self.lbl_debit.pack(side="right", padx=15)
        self.lbl_credit = tk.Label(tf, text="إجمالي دائن: 0.00", bg=c["bg"], anchor="e")
        self.lbl_credit.pack(side="right", padx=15)
        self.lbl_diff = tk.Label(tf, text="الفرق: 0.00", bg=c["bg"], fg=c["danger"], anchor="e",
                                  font=("Arial", 12, "bold"))
        self.lbl_diff.pack(side="left", padx=15)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT id, code, name FROM journals
            WHERE company_id=? AND is_deleted=0 ORDER BY code
        """, (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.journal_combo["values"] = list(self._journal_map.keys())

        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_deleted=0 AND is_group=0 AND is_active=1
            ORDER BY code
        """, (self.company_id,))
        self._account_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name
        """, (self.company_id,))
        self._partner_map = {"": None}
        for r in cur.fetchall():
            self._partner_map[r["name"]] = r["id"]

        conn.close()

    def _init_new(self):
        if self._journal_map:
            first = list(self._journal_map.keys())[0]
            self.journal_var.set(first)
        self._calc()

    def _load_entry(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM journal_entries WHERE id=?", (iid,))
        e = cur.fetchone()
        if not e:
            conn.close()
            self.destroy()
            return

        self.date_var.set(e["entry_date"] or "")
        self.desc_var.set(e["description"] or "")

        if e["journal_id"]:
            for k, v in self._journal_map.items():
                if v == e["journal_id"]:
                    self.journal_var.set(k)
                    break

        cur.execute("""
            SELECT jl.*, coa.code AS account_code, coa.name AS account_name,
                   p.name AS partner_name
            FROM journal_lines jl
            JOIN chart_of_accounts coa ON jl.account_id = coa.id
            LEFT JOIN partners p ON jl.partner_id = p.id
            WHERE jl.entry_id=?
            ORDER BY jl.id
        """, (iid,))
        self.lines = []
        for row in cur.fetchall():
            self.lines.append({
                "account_id": row["account_id"],
                "account_label": f"{row['account_code']} - {row['account_name']}",
                "partner_id": row["partner_id"],
                "partner_name": row["partner_name"] or "",
                "debit": float(row["debit"] or 0),
                "credit": float(row["credit"] or 0),
                "description": row["description"] or "",
            })
        conn.close()

        self._render_lines()
        self._calc()

    def _render_lines(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for idx, line in enumerate(self.lines, 1):
            analytic_name = line.get("analytic_name", "-")
            self.tree.insert("", "end", iid=str(idx), values=(
                idx,
                line["account_label"],
                line["partner_name"] or "-",
                analytic_name,
                f"{line['debit']:,.2f}" if line["debit"] > 0 else "",
                f"{line['credit']:,.2f}" if line["credit"] > 0 else "",
                line["description"] or "",
            ))

    def _calc(self):
        total_debit = sum(l["debit"] for l in self.lines)
        total_credit = sum(l["credit"] for l in self.lines)
        diff = total_debit - total_credit

        self.lbl_debit.config(text=f"إجمالي مدين: {total_debit:,.2f}")
        self.lbl_credit.config(text=f"إجمالي دائن: {total_credit:,.2f}")
        self.lbl_diff.config(
            text=f"الفرق: {diff:,.2f}",
            fg="green" if abs(diff) < 0.01 else "red",
        )

    def _add_line(self):
        JournalLineDialog(self, self._account_map, self._partner_map, self._on_line_saved)

    def _on_line_saved(self, data, edit_index=None):
        if edit_index is not None:
            self.lines[edit_index] = data
        else:
            self.lines.append(data)
        self._render_lines()
        self._calc()

    def _edit_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            JournalLineDialog(
                self, self._account_map, self._partner_map,
                self._on_line_saved, edit_index=idx, initial=self.lines[idx],
            )

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self):
            del self.lines[idx]
            self._render_lines()
            self._calc()

    def _save(self, status):
        if not self.journal_var.get() or self.journal_var.get() not in self._journal_map:
            messagebox.showwarning("تنبيه", "اختر اليومية", parent=self)
            return
        if not self.lines:
            messagebox.showwarning("تنبيه", "أضف سطراً واحداً على الأقل", parent=self)
            return

        total_debit = sum(l["debit"] for l in self.lines)
        total_credit = sum(l["credit"] for l in self.lines)
        if abs(total_debit - total_credit) > 0.01:
            messagebox.showwarning(
                "تنبيه",
                f"القيد غير متوازن:\nمدين = {total_debit:,.2f}\nدائن = {total_credit:,.2f}",
                parent=self,
            )
            return

        conn = get_conn()
        cur = conn.cursor()
        try:
            journal_id = self._journal_map[self.journal_var.get()]

            if self.entry_id:
                # تعديل قيد موجود (مسودة فقط)
                cur.execute("""
                    UPDATE journal_entries SET
                        journal_id=?, entry_date=?, description=?,
                        total_debit=?, total_credit=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    journal_id, self.date_var.get(),
                    self.desc_var.get() or None,
                    total_debit, total_credit, self.entry_id,
                ))
                entry_id = self.entry_id
                cur.execute("DELETE FROM journal_lines WHERE entry_id=?", (entry_id,))
            else:
                # توليد رقم القيد من sequences
                from core.accounting_engine import _generate_entry_no, _get_period_fiscal
                entry_no = _generate_entry_no(cur, self.company_id, self.date_var.get())
                _, f_id = _get_period_fiscal(cur, self.company_id, self.date_var.get())

                status_col = "posted" if status == "posted" else "draft"
                is_posted = 1 if status == "posted" else 0

                cur.execute("""
                    INSERT INTO journal_entries
                    (company_id, journal_id, fiscal_year_id, entry_no, entry_date,
                     description, source_type, total_debit, total_credit,
                     status, is_posted, posted_at)
                    VALUES (?,?,?,?,?,?,'manual',?,?,?,?,?)
                """, (
                    self.company_id, journal_id, f_id, entry_no, self.date_var.get(),
                    self.desc_var.get() or None,
                    total_debit, total_credit,
                    status_col, is_posted,
                    "CURRENT_TIMESTAMP" if is_posted else None,
                ))
                entry_id = cur.lastrowid

            # Insert lines
            for line in self.lines:
                cur.execute("""
                    INSERT INTO journal_lines
                    (entry_id, account_id, partner_id, debit, credit, balance, description)
                    VALUES (?,?,?,?,?,?,?)
                """, (
                    entry_id, line["account_id"], line["partner_id"],
                    line["debit"], line["credit"], line["debit"] - line["credit"],
                    line["description"] or None,
                ))

            # لو "حفظ كمسودة" على قيد موجود كـ posted — منع
            if self.entry_id and status == "draft":
                cur.execute("SELECT status FROM journal_entries WHERE id=?", (entry_id,))
                if cur.fetchone()["status"] == "posted":
                    raise Exception("لا يمكن تحويل قيد مرحّل إلى مسودة")

            # لو طُلب الترحيل، استدعِ post_entry لتسجيل الـ audit
            # (لكن هذا منع التكرار)
            if status == "posted" and not self.entry_id:
                # القيد أُنشئ كـ posted — تم
                pass

            conn.commit()
            conn.close()
            msg = "تم حفظ وترحيل القيد" if status == "posted" else "تم الحفظ كمسودة"
            messagebox.showinfo("تم", msg, parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ═══════════════════════════════════════════════════════════
# JOURNAL LINE DIALOG (Odoo 17 — إضافة/تعديل سطر قيد)
# ═══════════════════════════════════════════════════════════
class JournalLineDialog(tk.Toplevel):
    def __init__(self, parent, account_map, partner_map, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.account_map = account_map
        self.partner_map = partner_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        self.title("تعديل سطر" if edit_index is not None else "سطر جديد")
        self.geometry("600x500")
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        self._build(c)
        if initial:
            self._load_initial()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        # Account
        tk.Label(f, text="الحساب *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.account_var = tk.StringVar()
        self.account_combo = SearchableCombobox(f, width=45)
        self.account_combo.set_items([(v, k) for k, v in self.account_map.items()])
        self.account_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Partner
        tk.Label(f, text="الشريك:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.partner_var = tk.StringVar()
        self.partner_combo = ttk.Combobox(
            f, textvariable=self.partner_var,
            values=list(self.partner_map.keys()),
            state="readonly", width=40,
        )
        self.partner_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="مركز التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.analytic_var = tk.StringVar()
        self.analytic_combo = ttk.Combobox(f, textvariable=self.analytic_var, width=37)
        self.analytic_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        
        # === DIRECT DB FETCH (BULLETPROOF) ===
        self._analytic_map = {"": None}
        try:
            from core.db import get_conn
            _c = get_conn(); _cur = _c.cursor()
            _cur.execute("SELECT id, name FROM analytic_accounts WHERE company_id=1 AND is_deleted=0")
            _rows = _cur.fetchall()
            _c.close()
            _vals = [""]
            for _r in _rows:
                self._analytic_map[_r["name"]] = _r["id"]
                _vals.append(_r["name"])
            self.analytic_combo["values"] = _vals
        except Exception as e:
            print(f"[Analytic DB Error]: {e}")
        r += 1

        # Debit
        tk.Label(f, text="مدين:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.debit_var = tk.StringVar(value=str(self.initial.get("debit", 0)))
        debit_entry = tk.Entry(f, textvariable=self.debit_var, width=20)
        debit_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(debit_entry)
        r += 1

        # Credit
        tk.Label(f, text="دائن:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.credit_var = tk.StringVar(value=str(self.initial.get("credit", 0)))
        credit_entry = tk.Entry(f, textvariable=self.credit_var, width=20)
        credit_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(credit_entry)
        r += 1

        # Description
        tk.Label(f, text="البيان:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=40, height=3)
        self.desc_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        if self.initial.get("description"):
            self.desc_text.insert("1.0", self.initial["description"])
        r += 1

        # Buttons
        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=2, pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_initial(self):
        if self.initial.get("account_label"):
            self.account_combo.set(self.initial["account_label"])
        if self.initial.get("partner_name"):
            self.partner_var.set(self.initial["partner_name"])

    def _save(self):
        account_id = self.account_combo.get_selected_id()
        if not account_id:
            messagebox.showwarning("تنبيه", "اختر الحساب", parent=self)
            return

        try:
            debit = float(self.debit_var.get() or 0)
            credit = float(self.credit_var.get() or 0)
        except ValueError:
            debit = credit = 0

        if debit == 0 and credit == 0:
            messagebox.showwarning("تنبيه", "يجب إدخال مدين أو دائن", parent=self)
            return

        account_label = self.account_combo.get()

        partner_name = self.partner_var.get()
        partner_id = self.partner_map.get(partner_name)

        analytic_id = None
        analytic_name = self.analytic_var.get()
        if analytic_name and analytic_name != "-":
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id FROM analytic_accounts WHERE name=?", (analytic_name,))
            row = cur.fetchone()
            if row: analytic_id = row["id"]
            conn.close()

        line_data = {
            "account_id": account_id,
            "account_label": account_label,
            "partner_id": partner_id,
            "partner_name": partner_name or "",
            "analytic_account_id": analytic_id,
            "analytic_name": analytic_name,
            "debit": debit,
            "credit": credit,
            "description": self.desc_text.get("1.0", "end").strip(),
            "analytic_account_id": getattr(self, "_analytic_map", {}).get(self.analytic_var.get()),
        }
        self.on_save(line_data, self.edit_index)
        self.destroy()


# ═══════════════════════════════════════════════════════════
# ⚠️ باقي التابات (Trial Balance + GL + PL + BS + Tax + Recon)
#    في الرسائل التالية (C + D)
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 68_accounting_v4.txt — الجزء C)
# TAB 3: Trial Balance + TAB 4: General Ledger + TAB 5: Partner Ledger
# ═══════════════════════════════════════════════════════════


# ============================================================
# TAB 3: TRIAL BALANCE (ميزان المراجعة)
# ============================================================
class TrialBalanceTab:
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "ميزان المراجعة", "trial_balance", self.company_id)

    """ميزان المراجعة — Odoo 17 style"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._rows = []

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="من تاريخ:", bg=c["bg"]).pack(side="left", padx=4)
        self.from_date_var = tk.StringVar(value="")
        tk.Entry(toolbar, textvariable=self.from_date_var, width=12).pack(side="left", padx=4)

        tk.Label(toolbar, text="إلى تاريخ:", bg=c["bg"]).pack(side="left", padx=4)
        self.to_date_var = tk.StringVar(value="")
        tk.Entry(toolbar, textvariable=self.to_date_var, width=12).pack(side="left", padx=4)

        self.show_zero_var = tk.IntVar(value=0)
        tk.Checkbutton(
            toolbar, text="إظهار الأرصدة الصفرية", variable=self.show_zero_var, bg=c["bg"],
        ).pack(side="left", padx=10)

        make_button(toolbar, "🔄 عرض الميزان", self._refresh, "primary", 16).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("كود الحساب", "اسم الحساب", "النوع", "مدين", "دائن", "الرصيد")
        widths = [100, 250, 100, 130, 130, 130]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        # Tags للألوان
        self.tree.tag_configure("debit", foreground="green")
        self.tree.tag_configure("credit", foreground="red")
        self.tree.tag_configure("total", background="#ecf0f1", font=("Arial", 10, "bold"))

        # Status bar (Totals)
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        from_date = self.from_date_var.get().strip() or None
        to_date = self.to_date_var.get().strip() or None
        include_zero = bool(self.show_zero_var.get())

        try:
            rows = get_trial_balance(
                company_id=self.company_id,
                from_date=from_date,
                to_date=to_date,
                include_zero=include_zero,
            )
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)
            return

        total_debit = 0.0
        total_credit = 0.0
        total_balance = 0.0

        for row in rows:
            debit = row["total_debit"] or 0
            credit = row["total_credit"] or 0
            balance = row["balance"] or 0
            total_debit += debit
            total_credit += credit
            total_balance += balance

            tag = "debit" if balance > 0 else ("credit" if balance < 0 else "")
            account_type_label = ACCOUNT_TYPE_LABELS.get(row["account_type"], row["account_type"])

            self.tree.insert("", "end", values=(
                row["code"],
                row["name"],
                account_type_label,
                f"{debit:,.2f}",
                f"{credit:,.2f}",
                f"{balance:,.2f}",
            ), tags=(tag,) if tag else ())

        # سطر الإجمالي
        self.tree.insert("", "end", values=(
            "", "الإجمالي", "",
            f"{total_debit:,.2f}",
            f"{total_credit:,.2f}",
            f"{total_balance:,.2f}",
        ), tags=("total",))

        if self.status_label:
            diff = total_debit - total_credit
            status_text = f"إجمالي مدين: {total_debit:,.2f} | إجمالي دائن: {total_credit:,.2f}"
            if abs(diff) > 0.01:
                status_text += f" | ⚠️ فرق: {diff:,.2f}"
            else:
                status_text += " | ✅ متوازن"
            self.status_label.config(text=status_text)


# ============================================================
# TAB 4: GENERAL LEDGER (دفتر الأستاذ)
# ============================================================
class GeneralLedgerTab:
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "دفتر الأستاذ العام", "general_ledger", self.company_id)

    """دفتر الأستاذ — حركات حساب معين"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._account_map = {}

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="الحساب:", bg=c["bg"]).pack(side="left", padx=4)
        self.account_var = tk.StringVar()
        self.account_combo = SearchableCombobox(toolbar, width=35)
        self.account_combo.pack(side="left", padx=4)

        tk.Label(toolbar, text="من:", bg=c["bg"]).pack(side="left", padx=4)
        self.from_date_var = tk.StringVar(value="")
        tk.Entry(toolbar, textvariable=self.from_date_var, width=12).pack(side="left", padx=4)

        tk.Label(toolbar, text="إلى:", bg=c["bg"]).pack(side="left", padx=4)
        self.to_date_var = tk.StringVar(value="")
        tk.Entry(toolbar, textvariable=self.to_date_var, width=12).pack(side="left", padx=4)

        make_button(toolbar, "🔄 عرض الميزانية", self._refresh, "primary", 16).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("التاريخ", "رقم القيد", "البيان", "الشريك", "مدين", "دائن", "الرصيد التراكمي")
        widths = [100, 120, 300, 180, 110, 110, 130]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("debit", foreground="green")
        self.tree.tag_configure("credit", foreground="red")

        # Status
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._load_accounts()

    def _load_accounts(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_deleted=0 AND is_group=0 AND is_active=1
            ORDER BY code
        """, (self.company_id,))
        self._account_map = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._account_map[label] = r["id"]
        self.account_combo.set_items([(v, k) for k, v in self._account_map.items()])
        conn.close()

        if self._account_map:
            first = list(self._account_map.keys())[0]
            self.account_combo.set(first)
            self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        account_id = self.account_combo.get_selected_id()
        if not account_id:
            if self.status_label:
                self.status_label.config(text="⚠️ اختر حساباً أولاً")
            return

        from_date = self.from_date_var.get().strip() or None
        to_date = self.to_date_var.get().strip() or None

        conn = get_conn()
        cur = conn.cursor()
        sql = """
            SELECT je.entry_date, je.entry_no, je.description AS entry_desc,
                   jl.debit, jl.credit, jl.description AS line_desc,
                   p.name AS partner_name
            FROM journal_lines jl
            JOIN journal_entries je ON jl.entry_id = je.id
            LEFT JOIN partners p ON jl.partner_id = p.id
            WHERE jl.account_id = ?
              AND je.company_id = ?
              AND je.status = 'posted'
              AND je.is_deleted = 0
        """
        params = [account_id, self.company_id]
        if from_date:
            sql += " AND je.entry_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND je.entry_date <= ?"
            params.append(to_date)
        sql += " ORDER BY je.entry_date, je.entry_no"

        cur.execute(sql, params)
        rows = cur.fetchall()
        conn.close()

        running_balance = 0.0
        total_debit = 0.0
        total_credit = 0.0

        for row in rows:
            debit = row["debit"] or 0
            credit = row["credit"] or 0
            running_balance += (debit - credit)
            total_debit += debit
            total_credit += credit

            tag = "debit" if debit > 0 else ("credit" if credit > 0 else "")
            description = row["line_desc"] or row["entry_desc"] or ""

            self.tree.insert("", "end", values=(
                row["entry_date"],
                row["entry_no"],
                description[:50],
                row["partner_name"] or "-",
                f"{debit:,.2f}" if debit > 0 else "",
                f"{credit:,.2f}" if credit > 0 else "",
                f"{running_balance:,.2f}",
            ), tags=(tag,) if tag else ())

        if self.status_label:
            self.status_label.config(
                text=f"عدد الحركات: {len(rows)} | إجمالي مدين: {total_debit:,.2f} | "
                     f"إجمالي دائن: {total_credit:,.2f} | الرصيد: {running_balance:,.2f}"
            )


# ============================================================
# TAB 5: PARTNER LEDGER (الأستاذ المساعد)
# ============================================================
class PartnerLedgerTab:
    """الأستاذ المساعد — حركات عميل/مورد"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._partner_map = {}

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="الشريك:", bg=c["bg"]).pack(side="left", padx=4)
        self.partner_var = tk.StringVar()
        self.partner_combo = SearchableCombobox(toolbar, width=35)
        self.partner_combo.pack(side="left", padx=4)

        tk.Label(toolbar, text="النوع:", bg=c["bg"]).pack(side="left", padx=10)
        self.type_var = tk.StringVar(value="all")
        ttk.Combobox(
            toolbar, textvariable=self.type_var,
            values=["all", "customer", "supplier"],
            state="readonly", width=12,
        ).pack(side="left", padx=4)

        make_button(toolbar, "🔄 عرض", self._refresh, "primary", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("التاريخ", "رقم القيد", "البيان", "مدين", "دائن", "الرصيد التراكمي")
        widths = [100, 120, 350, 130, 130, 150]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("debit", foreground="green")
        self.tree.tag_configure("credit", foreground="red")

        # Status
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._load_partners()

    def _load_partners(self):
        conn = get_conn()
        cur = conn.cursor()
        ptype = self.type_var.get()
        if ptype == "customer":
            cur.execute("""
                SELECT id, name FROM partners
                WHERE company_id=? AND is_deleted=0 AND type IN ('customer', 'both')
                ORDER BY name
            """, (self.company_id,))
        elif ptype == "supplier":
            cur.execute("""
                SELECT id, name FROM partners
                WHERE company_id=? AND is_deleted=0 AND type IN ('supplier', 'both')
                ORDER BY name
            """, (self.company_id,))
        else:
            cur.execute("""
                SELECT id, name FROM partners
                WHERE company_id=? AND is_deleted=0
                ORDER BY name
            """, (self.company_id,))
        self._partner_map = {}
        for r in cur.fetchall():
            self._partner_map[r["name"]] = r["id"]
        self.partner_combo.set_items([(v, k) for k, v in self._partner_map.items()])
        conn.close()

        if self._partner_map:
            first = list(self._partner_map.keys())[0]
            self.partner_combo.set(first)
            self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        partner_id = self.partner_combo.get_selected_id()
        if not partner_id:
            if self.status_label:
                self.status_label.config(text="⚠️ اختر شريكاً أولاً")
            return

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT je.entry_date, je.entry_no, je.description AS entry_desc,
                   jl.debit, jl.credit, jl.description AS line_desc,
                   coa.code AS account_code, coa.name AS account_name
            FROM journal_lines jl
            JOIN journal_entries je ON jl.entry_id = je.id
            JOIN chart_of_accounts coa ON jl.account_id = coa.id
            WHERE jl.partner_id = ?
              AND je.company_id = ?
              AND je.status = 'posted'
              AND je.is_deleted = 0
            ORDER BY je.entry_date, je.entry_no
        """, (partner_id, self.company_id))
        rows = cur.fetchall()
        conn.close()

        running_balance = 0.0
        total_debit = 0.0
        total_credit = 0.0

        for row in rows:
            debit = row["debit"] or 0
            credit = row["credit"] or 0
            running_balance += (debit - credit)
            total_debit += debit
            total_credit += credit

            tag = "debit" if debit > 0 else ("credit" if credit > 0 else "")
            description = f"[{row['account_code']}] {row['line_desc'] or row['entry_desc'] or ''}"

            self.tree.insert("", "end", values=(
                row["entry_date"],
                row["entry_no"],
                description[:60],
                f"{debit:,.2f}" if debit > 0 else "",
                f"{credit:,.2f}" if credit > 0 else "",
                f"{running_balance:,.2f}",
            ), tags=(tag,) if tag else ())

        if self.status_label:
            self.status_label.config(
                text=f"عدد الحركات: {len(rows)} | إجمالي مدين: {total_debit:,.2f} | "
                     f"إجمالي دائن: {total_credit:,.2f} | الرصيد: {running_balance:,.2f}"
            )


# ═══════════════════════════════════════════════════════════
# ⚠️ باقي التابات (BS + PL + Tax Report + Reconciliation)
#    في الرسالة التالية (D)
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 68_accounting_v4.txt — الجزء D)
# TAB 6: Balance Sheet + TAB 7: Profit & Loss
# + TAB 8: Tax Report + TAB 9: Reconciliation
# ═══════════════════════════════════════════════════════════


# ============================================================
# TAB 6: BALANCE SHEET (الميزانية العمومية)
# ============================================================
class BalanceSheetTab:
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "الميزانية العمومية", "balance_sheet", self.company_id)

    """الميزانية العمومية — Odoo 17 style"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="حتى تاريخ:", bg=c["bg"]).pack(side="left", padx=4)
        self.as_of_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.as_of_date_var, width=15).pack(side="left", padx=4)

        make_button(toolbar, "🔄 عرض الميزانية", self._refresh, "primary", 16).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("القسم", "كود الحساب", "اسم الحساب", "الرصيد")
        widths = [120, 100, 300, 150]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("section", background="#3498db", foreground="white",
                                 font=("Arial", 11, "bold"))
        self.tree.tag_configure("total", background="#ecf0f1",
                                 font=("Arial", 10, "bold"))
        self.tree.tag_configure("grand_total", background="#2ecc71", foreground="white",
                                 font=("Arial", 12, "bold"))

        # Status
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        as_of_date = self.as_of_date_var.get().strip() or datetime.now().strftime("%Y-%m-%d")

        try:
            bs = get_balance_sheet(company_id=self.company_id, as_of_date=as_of_date)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)
            return

        # Assets
        self.tree.insert("", "end", values=("الأصول", "", "", ""), tags=("section",))
        total_assets = 0.0
        for acc in bs["assets"]:
            balance = acc["balance"] or 0
            total_assets += balance
            self.tree.insert("", "end", values=(
                "الأصول", acc["code"], acc["name"], f"{balance:,.2f}",
            ))
        self.tree.insert("", "end", values=(
            "", "", "إجمالي الأصول", f"{total_assets:,.2f}",
        ), tags=("total",))

        # Liabilities
        self.tree.insert("", "end", values=("الالتزامات", "", "", ""), tags=("section",))
        total_liabilities = 0.0
        for acc in bs["liabilities"]:
            balance = (acc["balance"] or 0) * -1
            total_liabilities += balance
            self.tree.insert("", "end", values=(
                "الالتزامات", acc["code"], acc["name"], f"{balance:,.2f}",
            ))
        self.tree.insert("", "end", values=(
            "", "", "إجمالي الالتزامات", f"{total_liabilities:,.2f}",
        ), tags=("total",))

        # Equity
        self.tree.insert("", "end", values=("حقوق الملكية", "", "", ""), tags=("section",))
        total_equity = 0.0
        for acc in bs["equity"]:
            balance = (acc["balance"] or 0) * -1
            total_equity += balance
            self.tree.insert("", "end", values=(
                "حقوق الملكية", acc["code"], acc["name"], f"{balance:,.2f}",
            ))
        # Net Profit
        net_profit = bs.get("net_profit_contribution", bs["net_profit"]) or 0
        total_equity += net_profit
        self.tree.insert("", "end", values=(
            "حقوق الملكية", "", "صافي الربح", f"{net_profit:,.2f}",
        ))
        self.tree.insert("", "end", values=(
            "", "", "إجمالي حقوق الملكية", f"{total_equity:,.2f}",
        ), tags=("total",))

        # Grand Total
        grand_total = total_liabilities + total_equity
        self.tree.insert("", "end", values=(
            "", "", "إجمالي الالتزامات + حقوق الملكية", f"{grand_total:,.2f}",
        ), tags=("grand_total",))

        if self.status_label:
            diff = total_assets - grand_total
            status = f"الأصول: {total_assets:,.2f} | الالتزامات + حقوق: {grand_total:,.2f}"
            if abs(diff) > 0.01:
                status += f" | ⚠️ فرق: {diff:,.2f}"
            else:
                status += " | ✅ متوازنة"
            self.status_label.config(text=status)


# ============================================================
# TAB 7: PROFIT & LOSS (قائمة الدخل)
# ============================================================
class ProfitLossTab:
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "قائمة الدخل", "profit_loss", self.company_id)

    """قائمة الدخل — Odoo 17 style"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="من:", bg=c["bg"]).pack(side="left", padx=4)
        self.from_date_var = tk.StringVar(value=datetime.now().replace(month=1, day=1).strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.from_date_var, width=12).pack(side="left", padx=4)

        tk.Label(toolbar, text="إلى:", bg=c["bg"]).pack(side="left", padx=4)
        self.to_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.to_date_var, width=12).pack(side="left", padx=4)

        make_button(toolbar, "🔄 عرض", self._refresh, "primary", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("القسم", "كود الحساب", "اسم الحساب", "الرصيد")
        widths = [120, 100, 300, 150]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("section", background="#3498db", foreground="white",
                                 font=("Arial", 11, "bold"))
        self.tree.tag_configure("total", background="#ecf0f1",
                                 font=("Arial", 10, "bold"))
        self.tree.tag_configure("grand_total", background="#2ecc71", foreground="white",
                                 font=("Arial", 12, "bold"))

        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        from_date = self.from_date_var.get().strip() or None
        to_date = self.to_date_var.get().strip() or None

        try:
            pl = get_income_statement(
                company_id=self.company_id,
                from_date=from_date,
                to_date=to_date,
            )
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)
            return

        # Revenues
        self.tree.insert("", "end", values=("الإيرادات", "", "", ""), tags=("section",))
        total_revenues = 0.0
        for acc in pl["revenues"]:
            balance = (acc["balance"] or 0) * -1
            total_revenues += balance
            self.tree.insert("", "end", values=(
                "الإيرادات", acc["code"], acc["name"], f"{balance:,.2f}",
            ))
        self.tree.insert("", "end", values=(
            "", "", "إجمالي الإيرادات", f"{total_revenues:,.2f}",
        ), tags=("total",))

        # Expenses
        self.tree.insert("", "end", values=("المصروفات", "", "", ""), tags=("section",))
        total_expenses = 0.0
        for acc in pl["expenses"]:
            balance = acc["balance"] or 0
            total_expenses += balance
            self.tree.insert("", "end", values=(
                "المصروفات", acc["code"], acc["name"], f"{balance:,.2f}",
            ))
        self.tree.insert("", "end", values=(
            "", "", "إجمالي المصروفات", f"{total_expenses:,.2f}",
        ), tags=("total",))

        # Net Profit
        net_profit = total_revenues - total_expenses
        profit_label = "صافي الربح" if net_profit >= 0 else "صافي الخسارة"
        self.tree.insert("", "end", values=(
            "", "", profit_label, f"{net_profit:,.2f}",
        ), tags=("grand_total",))

        if self.status_label:
            self.status_label.config(
                text=f"الإيرادات: {total_revenues:,.2f} | المصروفات: {total_expenses:,.2f} | {profit_label}: {net_profit:,.2f}"
            )


# ============================================================
# TAB 8: TAX REPORT (تقرير ضريبي)
# ============================================================
class TaxReportTab:
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "التقرير الضريبي", "tax_report", self.company_id)

    """تقرير ضريبي — VAT + Table + WH"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="من:", bg=c["bg"]).pack(side="left", padx=4)
        self.from_date_var = tk.StringVar(value=datetime.now().replace(month=1, day=1).strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.from_date_var, width=12).pack(side="left", padx=4)

        tk.Label(toolbar, text="إلى:", bg=c["bg"]).pack(side="left", padx=4)
        self.to_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.to_date_var, width=12).pack(side="left", padx=4)

        make_button(toolbar, "🔄 عرض التقرير", self._refresh, "primary", 16).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("الضريبة", "النوع", "النسبة", "الأساس", "المبلغ")
        widths = [250, 100, 100, 150, 150]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("section", background="#3498db", foreground="white",
                                 font=("Arial", 11, "bold"))
        self.tree.tag_configure("total", background="#ecf0f1",
                                 font=("Arial", 10, "bold"))

        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        from_date = self.from_date_var.get().strip() or None
        to_date = self.to_date_var.get().strip() or None

        conn = get_conn()
        cur = conn.cursor()

        # Sales Tax (VAT Output + Table)
        sql = """
            SELECT t.id, t.code, t.name, t.rate, t.tax_type,
                   SUM(sil.tax_amount) AS total_amount,
                   SUM(sil.total_amount - sil.tax_amount) AS total_base
            FROM sales_invoice_lines sil
            JOIN sales_invoices si ON sil.invoice_id = si.id
            JOIN taxes t ON sil.tax_id = t.id
            WHERE si.company_id = ?
              AND si.status = 'posted'
              AND si.is_deleted = 0
        """
        params = [self.company_id]
        if from_date:
            sql += " AND si.invoice_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND si.invoice_date <= ?"
            params.append(to_date)
        sql += " GROUP BY t.id ORDER BY t.id"

        cur.execute(sql, params)
        sales_taxes = cur.fetchall()

        # Purchase Tax (VAT Input + Table)
        sql2 = """
            SELECT t.id, t.code, t.name, t.rate, t.tax_type,
                   SUM(pil.tax_amount) AS total_amount,
                   SUM(pil.total_before_tax) AS total_base
            FROM purchase_invoice_lines pil
            JOIN purchase_invoices pi ON pil.invoice_id = pi.id
            JOIN taxes t ON pil.tax_id = t.id
            WHERE pi.company_id = ?
              AND pi.status = 'posted'
              AND pi.is_deleted = 0
        """
        params2 = [self.company_id]
        if from_date:
            sql2 += " AND pi.invoice_date >= ?"
            params2.append(from_date)
        if to_date:
            sql2 += " AND pi.invoice_date <= ?"
            params2.append(to_date)
        sql2 += " GROUP BY t.id ORDER BY t.id"

        cur.execute(sql2, params2)
        purchase_taxes = cur.fetchall()

        conn.close()

        # Sales Taxes section
        self.tree.insert("", "end", values=("ضرائب المبيعات (Output)", "", "", "", ""), tags=("section",))
        total_output = 0.0
        for r in sales_taxes:
            amount = r["total_amount"] or 0
            total_output += amount
            tax_type_label = {"vat": "VAT", "table": "Table", "withholding": "WH"}.get(r["tax_type"], r["tax_type"])
            self.tree.insert("", "end", values=(
                f"{r['code']} - {r['name']}", tax_type_label,
                f"{r['rate']:.2f}%",
                f"{r['total_base'] or 0:,.2f}",
                f"{amount:,.2f}",
            ))
        self.tree.insert("", "end", values=(
            "", "", "", "إجمالي الضريبة المستحقة (Output)", f"{total_output:,.2f}",
        ), tags=("total",))

        # Purchase Taxes section
        self.tree.insert("", "end", values=("ضرائب المشتريات (Input)", "", "", "", ""), tags=("section",))
        total_input = 0.0
        for r in purchase_taxes:
            amount = r["total_amount"] or 0
            total_input += amount
            tax_type_label = {"vat": "VAT", "table": "Table", "withholding": "WH"}.get(r["tax_type"], r["tax_type"])
            self.tree.insert("", "end", values=(
                f"{r['code']} - {r['name']}", tax_type_label,
                f"{r['rate']:.2f}%",
                f"{r['total_base'] or 0:,.2f}",
                f"{amount:,.2f}",
            ))
        self.tree.insert("", "end", values=(
            "", "", "", "إجمالي الضريبة القابلة للخصم (Input)", f"{total_input:,.2f}",
        ), tags=("total",))

        # Net Tax
        net_tax = total_output - total_input
        net_label = "الصافي المستحق للمصلحة" if net_tax >= 0 else "الصافي المسترد من المصلحة"
        self.tree.insert("", "end", values=(
            "", "", "", net_label, f"{abs(net_tax):,.2f}",
        ), tags=("total",))

        if self.status_label:
            self.status_label.config(
                text=f"Output: {total_output:,.2f} | Input: {total_input:,.2f} | {net_label}: {abs(net_tax):,.2f}"
            )


# ============================================================
# TAB 9: RECONCILIATION (التسويات والإقفال)
# ============================================================
class ReconciliationTab:
    """التسويات والإقفال — إقفال فترة + كشف فروقات"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=4)
        make_button(toolbar, "🔒 إقفال الفترة المحددة", self._close_selected, "warning", 20).pack(side="left", padx=4)
        make_button(toolbar, "🔓 إعادة فتح الفترة", self._reopen_selected, "info", 18).pack(side="left", padx=4)

        # Tree - الفترات
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("م", "الفترة", "من تاريخ", "إلى تاريخ", "الحالة")
        widths = [50, 200, 130, 130, 100]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("closed", foreground="red", font=("Arial", 10, "bold"))
        self.tree.tag_configure("open", foreground="green")

        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["primary"],
            font=("Arial", 11, "bold"), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name, start_date, end_date, status
            FROM periods
            WHERE company_id=? AND is_deleted=0
            ORDER BY start_date
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        open_count = 0
        closed_count = 0
        for row in rows:
            status_label = {"open": "مفتوحة", "closed": "مغلقة", "locked": "مقفلة"}.get(row["status"], row["status"])
            tag = "closed" if row["status"] == "closed" else "open"
            if row["status"] == "closed":
                closed_count += 1
            else:
                open_count += 1
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["name"], row["start_date"], row["end_date"], status_label,
            ), tags=(tag,))

        if self.status_label:
            self.status_label.config(
                text=f"عدد الفترات: {len(rows)} | مفتوحة: {open_count} | مغلقة: {closed_count}"
            )

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _close_selected(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر فترة أولاً", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد",
            "سيتم إقفال الفترة. لن تتمكن من إضافة قيود جديدة فيها.\nمتابعة؟",
            parent=self.app,
        ):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE periods SET status='closed' WHERE id=?", (iid,))
            conn.commit()
            messagebox.showinfo("تم", "تم إقفال الفترة", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

    def _reopen_selected(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر فترة أولاً", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "إعادة فتح الفترة؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE periods SET status='open' WHERE id=?", (iid,))
            conn.commit()
            messagebox.showinfo("تم", "تم إعادة فتح الفترة", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

# [LOCALIZE_v2]
