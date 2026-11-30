# -*- coding: utf-8 -*-
"""
Factory v3 — Opening Balances Module (v2.0)
=============================================
يعتمد على:
- جدول opening_balances (الرأس)
- جدول opening_balance_lines (السطور)
- دالة post_opening_balance (الترحيل)

4 تابات:
1. 📦 الأصناف
2. 👥 العملاء والموردين
3. 🏦 البنوك
4. 📊 الحسابات
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree
from core.accounting_engine import post_opening_balance


class OpeningBalancesModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="📊 أرصدة أول المدة",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        # شريط الرأس (تاريخ + ترحيل)
        header_bar = tk.Frame(parent, bg=c["bg"])
        header_bar.pack(fill="x", padx=10, pady=8)

        tk.Label(header_bar, text="تاريخ الأرصدة:", bg=c["bg"],
                 font=("Arial", 11, "bold")).pack(side="right", padx=5)

        self.balance_date_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d")
        )
        tk.Entry(header_bar, textvariable=self.balance_date_var,
                 width=15, font=("Arial", 11)).pack(side="right", padx=5)

        make_button(header_bar, "✅ ترحيل كل الأرصدة",
                    self._post_all, "success", 22).pack(side="left", padx=5)

        self.status_label = tk.Label(
            header_bar, text="لم يتم الترحيل بعد", bg=c["bg"],
            fg=c["text_muted"], font=("Arial", 10)
        )
        self.status_label.pack(side="left", padx=10)

        # Notebook
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_items = tk.Frame(self.notebook, bg=c["bg"])
        tab_partners = tk.Frame(self.notebook, bg=c["bg"])
        tab_banks = tk.Frame(self.notebook, bg=c["bg"])
        tab_accounts = tk.Frame(self.notebook, bg=c["bg"])

        self.notebook.add(tab_items, text="📦 الأصناف")
        self.notebook.add(tab_partners, text="👥 العملاء والموردين")
        self.notebook.add(tab_banks, text="🏦 البنوك")
        self.notebook.add(tab_accounts, text="📊 الحسابات")

        ItemsOpeningTab(self.app, self.company_id, tab_items, self).build()
        PartnersOpeningTab(self.app, self.company_id, tab_partners, self).build()
        BanksOpeningTab(self.app, self.company_id, tab_banks, self).build()
        AccountsOpeningTab(self.app, self.company_id, tab_accounts, self).build()

        self._refresh_status()

    def _get_current_balance_id(self, conn):
        cur = conn.cursor()
        
        # محاولة جلب رأس موجود
        try:
            cur.execute("SELECT id FROM opening_balances WHERE company_id = ? ORDER BY id DESC LIMIT 1", (self.company_id,))
            row = cur.fetchone()
            if row:
                return row["id"]
        except Exception:
            pass

        # إنشاء رأس جديد
        current_year = datetime.now().year
        
        # جلب أو إنشاء السنة المالية
        fiscal_year_id = None
        try:
            cur.execute("SELECT id FROM fiscal_years WHERE company_id = ? ORDER BY id DESC LIMIT 1", (self.company_id,))
            fy_row = cur.fetchone()
            if fy_row:
                fiscal_year_id = fy_row["id"]
            else:
                cur.execute("INSERT INTO fiscal_years (company_id, name, start_date, end_date, status) VALUES (?, ?, ?, ?, 'open')",
                            (self.company_id, f"FY {current_year}", f"{current_year}-01-01", f"{current_year}-12-31"))
                fiscal_year_id = cur.lastrowid
        except Exception:
            pass

        # إدخال الرأس
        try:
            cur.execute("""
                INSERT INTO opening_balances (company_id, fiscal_year_id, balance_date, balance_type, status)
                VALUES (?, ?, ?, 'all', 'draft')
            """, (self.company_id, fiscal_year_id, self.balance_date_var.get()))
            conn.commit()
            return cur.lastrowid
        except Exception as e:
            conn.rollback()
            import traceback
            traceback.print_exc()
            # إظهار الخطأ الحقيقي في الشاشة
            messagebox.showerror("خطأ حقيقي", f"فشل إنشاء رأس الأرصدة:\n{e}", parent=self.app)
            raise e

    def _post_all(self):
        """ترحيل كل الأرصدة."""
        conn = get_conn()
        balance_id = self._get_current_balance_id(conn)
        conn.close()

        if not messagebox.askyesno(
            "تأكيد الترحيل",
            "سيتم ترحيل جميع الأرصدة الافتتاحية وإنشاء قيد محاسبي.\nمتابعة؟",
            parent=self.app
        ):
            return

        try:
            entry_id = post_opening_balance(balance_id, self.company_id)
            messagebox.showinfo(
                "نجاح",
                f"تم الترحيل بنجاح!\nقيد رقم: {entry_id}",
                parent=self.app
            )
            self._refresh_status()
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل الترحيل:\n{e}", parent=self.app)

    def _refresh_status(self):
        """تحديث حالة الترحيل."""
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT status, journal_entry_id FROM opening_balances
            WHERE company_id = ? AND is_deleted = 0
            ORDER BY id DESC LIMIT 1
        """, (self.company_id,))
        row = cur.fetchone()
        conn.close()

        if row:
            if row["status"] == "posted":
                self.status_label.config(
                    text=f"✅ مرحّل - قيد #{row['journal_entry_id']}",
                    fg="green"
                )
            else:
                self.status_label.config(text="📝 مسودة", fg="orange")
        else:
            self.status_label.config(text="لا يوجد أرصدة", fg="gray")

    def _mark_draft(self):
        """تحويل الرأس إلى مسودة عند أي تعديل."""
        conn = get_conn()
        cur = conn.cursor()
        balance_id = self._get_current_balance_id(conn)
        cur.execute("""
            UPDATE opening_balances SET status='draft', journal_entry_id = NULL
            WHERE id = ?
        """, (balance_id,))
        conn.commit()
        conn.close()
        self._refresh_status()


# ============================================================
# 1. تاب الأصناف
# ============================================================
class ItemsOpeningTab:
    def __init__(self, app, company_id, parent, module):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.module = module
        self.tree = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=4)
        make_button(toolbar, "🗑️ حذف السطر", self._delete_line, "danger", 14).pack(side="left", padx=4)

        tk.Label(
            toolbar, text="💡 انقر نقراً مزدوجاً على أي سطر لتعديل الكمية والتكلفة.",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        ).pack(side="right", padx=10)

        cols = ("#", "كود الصنف", "اسم الصنف", "الوحدة",
                "الكمية", "التكلفة", "الإجمالي")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 250, 80, 120, 120, 120], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree.bind("<Double-1>", self._edit_row)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        balance_id = self.module._get_current_balance_id(conn)

        if balance_id is None:
            conn.close()
            return

        # جلب كل الأصناف مع أرصدتها الافتتاحية (من opening_balance_lines)
        cur.execute("""
            SELECT i.id, i.code, i.name, u.name AS uom_name,
                   COALESCE(obl.quantity, 0) AS qty,
                   COALESCE(obl.unit_cost, 0) AS cost,
                   obl.id AS line_id
            FROM items i
            LEFT JOIN uoms u ON i.uom_id = u.id
            LEFT JOIN opening_balance_lines obl ON obl.item_id = i.id
                AND obl.opening_balance_id = ?
            WHERE i.company_id = ? AND i.is_deleted = 0
            ORDER BY i.code
        """, (balance_id, self.company_id))

        for idx, row in enumerate(cur.fetchall(), 1):
            qty = float(row["qty"] or 0)
            cost = float(row["cost"] or 0)
            total = qty * cost

            self.tree.insert("", "end", iid=row["id"], values=(
                idx, row["code"], row["name"], row["uom_name"] or "-",
                f"{qty:,.2f}",
                f"{cost:,.2f}",
                f"{total:,.2f}",
            ))

        conn.close()

    def _edit_row(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return

        values = self.tree.item(item, "values")
        item_id = int(item)

        dialog = tk.Toplevel(self.app)
        dialog.title("تعديل رصيد افتتاحي")
        dialog.geometry("400x250")
        dialog.transient(self.app)
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text=f"📦 {values[2]}", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).pack(pady=10)

        frame = tk.Frame(dialog, bg=c["bg"])
        frame.pack(pady=10)

        tk.Label(frame, text="الكمية:", bg=c["bg"]).grid(row=0, column=0, padx=5, pady=5)
        qty_var = tk.StringVar(value=values[4].replace(",", ""))
        tk.Entry(frame, textvariable=qty_var, width=20).grid(row=0, column=1, padx=5, pady=5)

        tk.Label(frame, text="التكلفة:", bg=c["bg"]).grid(row=1, column=0, padx=5, pady=5)
        cost_var = tk.StringVar(value=values[5].replace(",", ""))
        tk.Entry(frame, textvariable=cost_var, width=20).grid(row=1, column=1, padx=5, pady=5)

        def _save():
            try:
                qty = float(qty_var.get() or 0)
                cost = float(cost_var.get() or 0)
            except ValueError:
                messagebox.showwarning("تنبيه", "أدخل أرقاماً صحيحة", parent=dialog)
                return

            conn = get_conn()
            balance_id = self.module._get_current_balance_id(conn)
            cur = conn.cursor()
            try:
                # البحث عن السطر أو إنشاء واحد
                cur.execute("""
                    SELECT id FROM opening_balance_lines
                    WHERE opening_balance_id = ? AND item_id = ?
                """, (balance_id, item_id))
                line = cur.fetchone()

                if line:
                    cur.execute("""
                        UPDATE opening_balance_lines SET
                            quantity=?, unit_cost=?, debit=?
                        WHERE id=?
                    """, (qty, cost, qty * cost, line["id"]))
                else:
                    # جلب حساب المخزون
                    cur.execute("""
                        SELECT account_id FROM account_mapping
                        WHERE company_id = ? AND mapping_key = 'inventory_account'
                    """, (self.company_id,))
                    acc_row = cur.fetchone()

                    cur.execute("""
                        INSERT INTO opening_balance_lines
                        (opening_balance_id, item_id, account_id,
                         quantity, unit_cost, debit, credit, description)
                        VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """, (
                        balance_id, item_id,
                        acc_row["account_id"] if acc_row else None,
                        qty, cost, qty * cost,
                        f"رصيد افتتاحي - {values[2]}"
                    ))

                conn.commit()
                conn.close()
                dialog.destroy()
                self._refresh()
                self.module._mark_draft()
                messagebox.showinfo("تم", "تم حفظ الرصيد الافتتاحي", parent=self.app)
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dialog)

        btn = tk.Frame(dialog, bg=c["bg"])
        btn.pack(pady=15)
        make_button(btn, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر صنفاً أولاً", parent=self.app)
            return

        item_id = int(sel[0])

        if not messagebox.askyesno("تأكيد", "حذف الرصيد الافتتاحي لهذا الصنف؟", parent=self.app):
            return

        conn = get_conn()
        balance_id = self.module._get_current_balance_id(conn)
        cur = conn.cursor()
        try:
            cur.execute("""
                DELETE FROM opening_balance_lines
                WHERE opening_balance_id = ? AND item_id = ?
            """, (balance_id, item_id))
            conn.commit()
            conn.close()
            self._refresh()
            self.module._mark_draft()
            messagebox.showinfo("تم", "تم حذف الرصيد", parent=self.app)
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# 2. تاب العملاء والموردين
# ============================================================
class PartnersOpeningTab:
    def __init__(self, app, company_id, parent, module):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.module = module
        self.tree = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=4)
        make_button(toolbar, "🗑️ حذف السطر", self._delete_line, "danger", 14).pack(side="left", padx=4)

        tk.Label(
            toolbar, text="💡 انقر نقراً مزدوجاً على أي سطر لتعديل الرصيد.",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        ).pack(side="right", padx=10)

        cols = ("#", "كود", "الاسم", "النوع", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 250, 100, 150], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree.bind("<Double-1>", self._edit_row)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        balance_id = self.module._get_current_balance_id(conn)

        if balance_id is None:
            conn.close()
            return

        cur.execute("""
            SELECT p.id, p.code, p.name, p.type,
                   COALESCE(obl.debit, 0) AS debit,
                   COALESCE(obl.credit, 0) AS credit
            FROM partners p
            LEFT JOIN opening_balance_lines obl ON obl.partner_id = p.id
                AND obl.opening_balance_id = ?
            WHERE p.company_id = ? AND p.is_deleted = 0
            ORDER BY p.type, p.name
        """, (balance_id, self.company_id))

        type_map = {
            "customer": "عميل", "supplier": "مورد", "both": "عميل + مورد"
        }

        for idx, row in enumerate(cur.fetchall(), 1):
            debit = float(row["debit"] or 0)
            credit = float(row["credit"] or 0)
            balance = debit - credit

            self.tree.insert("", "end", iid=row["id"], values=(
                idx, row["code"], row["name"],
                type_map.get(row["type"], row["type"]),
                f"{balance:,.2f}",
            ))

        conn.close()

    def _edit_row(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return

        values = self.tree.item(item, "values")
        partner_id = int(item)

        dialog = tk.Toplevel(self.app)
        dialog.title("تعديل رصيد الشريك")
        dialog.geometry("450x220")
        dialog.transient(self.app)
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text=f"👥 {values[2]}", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).pack(pady=10)

        frame = tk.Frame(dialog, bg=c["bg"])
        frame.pack(pady=10)

        tk.Label(frame, text="الرصيد:", bg=c["bg"]).grid(row=0, column=0, padx=5, pady=5)
        balance_var = tk.StringVar(value=values[4].replace(",", ""))
        tk.Entry(frame, textvariable=balance_var, width=20).grid(row=0, column=1, padx=5, pady=5)

        tk.Label(
            frame, text="موجب = مدين / سالب = دائن",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 8)
        ).grid(row=1, column=0, columnspan=2, pady=5)

        def _save():
            try:
                balance = float(balance_var.get() or 0)
            except ValueError:
                messagebox.showwarning("تنبيه", "أدخل رقماً صحيحاً", parent=dialog)
                return

            conn = get_conn()
            balance_id = self.module._get_current_balance_id(conn)
            cur = conn.cursor()
            try:
                cur.execute("""
                    SELECT id FROM opening_balance_lines
                    WHERE opening_balance_id = ? AND partner_id = ?
                """, (balance_id, partner_id))
                line = cur.fetchone()

                debit = max(0, balance)
                credit = max(0, -balance)

                if line:
                    cur.execute("""
                        UPDATE opening_balance_lines SET
                            debit=?, credit=?
                        WHERE id=?
                    """, (debit, credit, line["id"]))
                else:
                    # جلب حساب الشريك
                    cur.execute("""
                        SELECT type, account_id FROM partners WHERE id=?
                    """, (partner_id,))
                    p = cur.fetchone()
                    acc_id = p["account_id"] if p else None

                    cur.execute("""
                        INSERT INTO opening_balance_lines
                        (opening_balance_id, partner_id, account_id,
                         debit, credit, description)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        balance_id, partner_id, acc_id,
                        debit, credit,
                        f"رصيد افتتاحي - {values[2]}"
                    ))

                conn.commit()
                conn.close()
                dialog.destroy()
                self._refresh()
                self.module._mark_draft()
                messagebox.showinfo("تم", "تم حفظ الرصيد", parent=self.app)
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dialog)

        btn = tk.Frame(dialog, bg=c["bg"])
        btn.pack(pady=15)
        make_button(btn, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر شريكاً أولاً", parent=self.app)
            return

        partner_id = int(sel[0])

        if not messagebox.askyesno("تأكيد", "حذف الرصيد الافتتاحي لهذا الشريك؟", parent=self.app):
            return

        conn = get_conn()
        balance_id = self.module._get_current_balance_id(conn)
        cur = conn.cursor()
        try:
            cur.execute("""
                DELETE FROM opening_balance_lines
                WHERE opening_balance_id = ? AND partner_id = ?
            """, (balance_id, partner_id))
            conn.commit()
            conn.close()
            self._refresh()
            self.module._mark_draft()
            messagebox.showinfo("تم", "تم حذف الرصيد", parent=self.app)
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# 3. تاب البنوك
# ============================================================
class BanksOpeningTab:
    def __init__(self, app, company_id, parent, module):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.module = module
        self.tree = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=4)
        make_button(toolbar, "🗑️ حذف السطر", self._delete_line, "danger", 14).pack(side="left", padx=4)

        tk.Label(
            toolbar, text="💡 انقر نقراً مزدوجاً على أي سطر لتعديل الرصيد.",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        ).pack(side="right", padx=10)

        cols = ("#", "كود البنك", "اسم البنك", "العملة", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 250, 80, 150], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree.bind("<Double-1>", self._edit_row)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        balance_id = self.module._get_current_balance_id(conn)

        if balance_id is None:
            conn.close()
            return

        cur.execute("""
            SELECT b.id, b.code, b.name, b.currency,
                   COALESCE(obl.debit, 0) AS debit
            FROM banks b
            LEFT JOIN opening_balance_lines obl ON obl.bank_id = b.id
                AND obl.opening_balance_id = ?
            WHERE b.company_id = ? AND b.is_deleted = 0
            ORDER BY b.name
        """, (balance_id, self.company_id))

        for idx, row in enumerate(cur.fetchall(), 1):
            balance = float(row["debit"] or 0)

            self.tree.insert("", "end", iid=row["id"], values=(
                idx, row["code"], row["name"],
                row["currency"] or "EGP",
                f"{balance:,.2f}",
            ))

        conn.close()

    def _edit_row(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return

        values = self.tree.item(item, "values")
        bank_id = int(item)

        dialog = tk.Toplevel(self.app)
        dialog.title("تعديل رصيد بنك")
        dialog.geometry("400x200")
        dialog.transient(self.app)
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text=f"🏦 {values[2]}", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).pack(pady=10)

        frame = tk.Frame(dialog, bg=c["bg"])
        frame.pack(pady=10)

        tk.Label(frame, text="الرصيد:", bg=c["bg"]).grid(row=0, column=0, padx=5, pady=5)
        balance_var = tk.StringVar(value=values[4].replace(",", ""))
        tk.Entry(frame, textvariable=balance_var, width=20).grid(row=0, column=1, padx=5, pady=5)

        def _save():
            try:
                balance = float(balance_var.get() or 0)
            except ValueError:
                messagebox.showwarning("تنبيه", "أدخل رقماً صحيحاً", parent=dialog)
                return

            conn = get_conn()
            balance_id = self.module._get_current_balance_id(conn)
            cur = conn.cursor()
            try:
                cur.execute("""
                    SELECT id FROM opening_balance_lines
                    WHERE opening_balance_id = ? AND bank_id = ?
                """, (balance_id, bank_id))
                line = cur.fetchone()

                if line:
                    cur.execute("""
                        UPDATE opening_balance_lines SET debit=?
                        WHERE id=?
                    """, (balance, line["id"]))
                else:
                    # جلب حساب البنك
                    cur.execute("""
                        SELECT account_id FROM banks WHERE id=?
                    """, (bank_id,))
                    b = cur.fetchone()
                    acc_id = b["account_id"] if b else None

                    cur.execute("""
                        INSERT INTO opening_balance_lines
                        (opening_balance_id, bank_id, account_id,
                         debit, credit, description)
                        VALUES (?, ?, ?, ?, 0, ?)
                    """, (
                        balance_id, bank_id, acc_id,
                        balance,
                        f"رصيد افتتاحي - {values[2]}"
                    ))

                conn.commit()
                conn.close()
                dialog.destroy()
                self._refresh()
                self.module._mark_draft()
                messagebox.showinfo("تم", "تم حفظ الرصيد", parent=self.app)
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dialog)

        btn = tk.Frame(dialog, bg=c["bg"])
        btn.pack(pady=15)
        make_button(btn, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر بنكاً أولاً", parent=self.app)
            return

        bank_id = int(sel[0])

        if not messagebox.askyesno("تأكيد", "حذف الرصيد الافتتاحي لهذا البنك؟", parent=self.app):
            return

        conn = get_conn()
        balance_id = self.module._get_current_balance_id(conn)
        cur = conn.cursor()
        try:
            cur.execute("""
                DELETE FROM opening_balance_lines
                WHERE opening_balance_id = ? AND bank_id = ?
            """, (balance_id, bank_id))
            conn.commit()
            conn.close()
            self._refresh()
            self.module._mark_draft()
            messagebox.showinfo("تم", "تم حذف الرصيد", parent=self.app)
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# 4. تاب الحسابات
# ============================================================
class AccountsOpeningTab:
    def __init__(self, app, company_id, parent, module):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.module = module
        self.tree = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=4)
        make_button(toolbar, "🗑️ حذف السطر", self._delete_line, "danger", 14).pack(side="left", padx=4)

        tk.Label(
            toolbar, text="💡 انقر نقراً مزدوجاً على أي سطر لتعديل الرصيد.",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        ).pack(side="right", padx=10)

        cols = ("#", "الكود", "اسم الحساب", "النوع", "الطبيعة", "مدين", "دائن", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 250, 100, 80, 100, 100, 120], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree.bind("<Double-1>", self._edit_row)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        balance_id = self.module._get_current_balance_id(conn)

        if balance_id is None:
            conn.close()
            return

        cur.execute("""
            SELECT coa.id, coa.code, coa.name, coa.account_type, coa.account_nature,
                   COALESCE(obl.debit, 0) AS debit,
                   COALESCE(obl.credit, 0) AS credit
            FROM chart_of_accounts coa
            LEFT JOIN opening_balance_lines obl ON obl.account_id = coa.id
                AND obl.opening_balance_id = ?
            WHERE coa.company_id = ? AND coa.is_deleted = 0 AND coa.is_group = 0
            ORDER BY coa.code
        """, (balance_id, self.company_id))

        type_map = {
            "asset": "أصول", "liability": "التزامات",
            "equity": "حقوق ملكية", "revenue": "إيرادات", "expense": "مصروفات"
        }
        nature_map = {"debit": "مدين", "credit": "دائن"}

        for idx, row in enumerate(cur.fetchall(), 1):
            debit = float(row["debit"] or 0)
            credit = float(row["credit"] or 0)
            balance = debit - credit

            self.tree.insert("", "end", iid=row["id"], values=(
                idx, row["code"], row["name"],
                type_map.get(row["account_type"], row["account_type"]),
                nature_map.get(row["account_nature"], row["account_nature"]),
                f"{debit:,.2f}",
                f"{credit:,.2f}",
                f"{balance:,.2f}",
            ))

        conn.close()

    def _edit_row(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return

        values = self.tree.item(item, "values")
        account_id = int(item)

        dialog = tk.Toplevel(self.app)
        dialog.title("تعديل رصيد حساب")
        dialog.geometry("450x280")
        dialog.transient(self.app)
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text=f"📊 {values[2]}", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).pack(pady=10)

        frame = tk.Frame(dialog, bg=c["bg"])
        frame.pack(pady=10)

        tk.Label(frame, text="مدين:", bg=c["bg"]).grid(row=0, column=0, padx=5, pady=5)
        debit_var = tk.StringVar(value=values[5].replace(",", ""))
        tk.Entry(frame, textvariable=debit_var, width=20).grid(row=0, column=1, padx=5, pady=5)

        tk.Label(frame, text="دائن:", bg=c["bg"]).grid(row=1, column=0, padx=5, pady=5)
        credit_var = tk.StringVar(value=values[6].replace(",", ""))
        tk.Entry(frame, textvariable=credit_var, width=20).grid(row=1, column=1, padx=5, pady=5)

        def _save():
            try:
                debit = float(debit_var.get() or 0)
                credit = float(credit_var.get() or 0)
            except ValueError:
                messagebox.showwarning("تنبيه", "أدخل أرقاماً صحيحة", parent=dialog)
                return

            conn = get_conn()
            balance_id = self.module._get_current_balance_id(conn)
            cur = conn.cursor()
            try:
                cur.execute("""
                    SELECT id FROM opening_balance_lines
                    WHERE opening_balance_id = ? AND account_id = ?
                """, (balance_id, account_id))
                line = cur.fetchone()

                if line:
                    cur.execute("""
                        UPDATE opening_balance_lines SET
                            debit=?, credit=?
                        WHERE id=?
                    """, (debit, credit, line["id"]))
                else:
                    cur.execute("""
                        INSERT INTO opening_balance_lines
                        (opening_balance_id, account_id, debit, credit, description)
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        balance_id, account_id,
                        debit, credit,
                        f"رصيد افتتاحي - {values[2]}"
                    ))

                conn.commit()
                conn.close()
                dialog.destroy()
                self._refresh()
                self.module._mark_draft()
                messagebox.showinfo("تم", "تم حفظ الرصيد", parent=self.app)
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dialog)

        btn = tk.Frame(dialog, bg=c["bg"])
        btn.pack(pady=15)
        make_button(btn, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر حساباً أولاً", parent=self.app)
            return

        account_id = int(sel[0])

        if not messagebox.askyesno("تأكيد", "حذف الرصيد الافتتاحي لهذا الحساب؟", parent=self.app):
            return

        conn = get_conn()
        balance_id = self.module._get_current_balance_id(conn)
        cur = conn.cursor()
        try:
            cur.execute("""
                DELETE FROM opening_balance_lines
                WHERE opening_balance_id = ? AND account_id = ?
            """, (balance_id, account_id))
            conn.commit()
            conn.close()
            self._refresh()
            self.module._mark_draft()
            messagebox.showinfo("تم", "تم حذف الرصيد", parent=self.app)
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self.app)