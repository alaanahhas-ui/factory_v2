# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    attach_standard_events, build_standard_screen, generate_code_safe
)

class AnalyticAccountingModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame
        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True)
        
        tab_data = tk.Frame(notebook, bg=get_colors()["bg"])
        notebook.add(tab_data, text="📁 مراكز التكلفة")
        AnalyticTab(self.app, self.company_id, tab_data).build()
        
        try:
            from modules import analytic_reports
            tab_rep = tk.Frame(notebook, bg=get_colors()["bg"])
            notebook.add(tab_rep, text="📊 التقارير التحليلية")
            analytic_reports.build(tab_rep, self.app, self.company_id)
        except Exception: pass

class AnalyticTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📊 مراكز التكلفة (المحاسبة التحليلية)",
            self._refresh, self._add, self._edit, self._delete, None, None, None
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "الكود", "الاسم", "الشريك", "تاريخ البدء", "تاريخ الانتهاء", "الرصيد", "نشط")
        widths = [50, 100, 250, 150, 100, 100, 120, 60]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT aa.*, p.name AS partner_name,
                   COALESCE((SELECT SUM(amount) FROM analytic_lines WHERE analytic_account_id = aa.id), 0) AS balance
            FROM analytic_accounts aa
            LEFT JOIN partners p ON aa.partner_id = p.id
            WHERE aa.company_id = ? AND aa.is_deleted = 0
            ORDER BY aa.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                row["partner_name"] or "-",
                row["date_start"] or "-", row["date_end"] or "-",
                f"{row['balance']:,.2f}",
                "✓" if row["is_active"] else "✗"
            ))
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} مركز تكلفة")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        AnalyticDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if iid: AnalyticDialog(self.app, self.company_id, self._refresh, account_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف مركز التكلفة؟ (حذف منطقي)", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE analytic_accounts SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

class AnalyticDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, account_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.account_id = account_id

        c = get_colors()
        setup_dynamic_window(self, "تعديل مركز تكلفة" if account_id else "مركز تكلفة جديد", 600, 500)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._partner_map = {}
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0", (company_id,))
        self._partner_map = {"": None}
        for r in cur.fetchall(): self._partner_map[r["name"]] = r["id"]
        conn.close()

        self._build(c)
        if account_id: self._load(account_id)
        else: self.code_var.set(generate_code_safe("analytic_accounts", "AN-", self.company_id, 3))

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=40).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الشريك (اختياري):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.partner_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.partner_var, values=list(self._partner_map.keys()), state="readonly", width=37).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تاريخ البدء:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.start_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.start_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تاريخ الانتهاء:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.end_var = tk.StringVar()
        tk.Entry(f, textvariable=self.end_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=10)

        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load(self, aid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM analytic_accounts WHERE id=?", (aid,))
        a = cur.fetchone(); conn.close()
        if a:
            self.code_var.set(a["code"] or ""); self.name_var.set(a["name"] or "")
            self.start_var.set(a["date_start"] or ""); self.end_var.set(a["date_end"] or "")
            self.active_var.set(int(a["is_active"] or 1))
            if a["partner_id"]:
                for k, v in self._partner_map.items():
                    if v == a["partner_id"]: self.partner_var.set(k); break

    def _save(self):
        name = self.name_var.get().strip()
        if not name: return messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
        pid = self._partner_map.get(self.partner_var.get())

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.account_id:
                cur.execute("""
                    UPDATE analytic_accounts SET name=?, partner_id=?, date_start=?, date_end=?, is_active=?
                    WHERE id=?
                """, (name, pid, self.start_var.get() or None, self.end_var.get() or None, self.active_var.get(), self.account_id))
            else:
                cur.execute("""
                    INSERT INTO analytic_accounts (company_id, code, name, partner_id, date_start, date_end, is_active)
                    VALUES (?,?,?,?,?,?,?)
                """, (self.company_id, self.code_var.get(), name, pid, self.start_var.get() or None, self.end_var.get() or None, self.active_var.get()))
            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)
