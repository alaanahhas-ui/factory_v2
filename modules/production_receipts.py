# -*- coding: utf-8 -*-
"""
Factory v3 — Finish Receipts (استلام المنتج التام) - Odoo 17 Style
===================================================================
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, attach_standard_events, generate_code_safe,
    build_standard_screen, setup_dynamic_window,
)
from core.accounting_engine import post_production_finish_receipt

RECEIPT_STATUS_LABELS = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}


class FinishReceiptsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "📥 استلام المنتج التام", self._refresh, self._add, self._edit, self._delete, None, self._post, None)
        self.status_label = screen["status_label"]
        cols = ("ID", "رقم الاستلام", "التاريخ", "أمر الإنتاج", "الكمية المنتجة", "التكلفة", "الحالة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 130, 100, 110, 100], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add, post_cb=self._post)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pfr.*, po.order_no
            FROM production_finish_receipts pfr
            LEFT JOIN production_orders po ON pfr.production_order_id = po.id
            WHERE pfr.company_id=? AND pfr.is_deleted=0 ORDER BY pfr.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["receipt_no"], row["receipt_date"], row["order_no"] or "-", f"{row['produced_qty'] or 0:,.2f}", f"{row['total_cost'] or 0:,.2f}", RECEIPT_STATUS_LABELS.get(row["status"], row["status"])))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} استلام")

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _get_status(self, iid):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT status FROM production_finish_receipts WHERE id=?", (iid,)); r = cur.fetchone(); conn.close()
        return r["status"] if r else None
    def _add(self): FinishReceiptForm(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: FinishReceiptForm(self.app, self.company_id, self._refresh, receipt_id=iid)
    def _delete(self):
        iid = self._sel()
        if iid and self._get_status(iid) != "posted":
            if messagebox.askyesno("تأكيد", "حذف الكشف؟", parent=self.app):
                conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE production_finish_receipts SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close(); self._refresh()
    def _post(self):
        iid = self._sel()
        if not iid or self._get_status(iid) == "posted": return
        if messagebox.askyesno("تأكيد", "ترحيل الاستلام؟", parent=self.app):
            try: post_production_finish_receipt(iid, self.company_id); messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
            except Exception as e: messagebox.showerror("خطأ", str(e), parent=self.app)


class FinishReceiptForm(tk.Toplevel):
    def __init__(self, app, company_id, on_save, receipt_id=None):
        super().__init__(app); self.app = app; self.company_id = company_id; self.on_save = on_save; self.receipt_id = receipt_id
        self._po_map = {}
        c = get_colors(); setup_dynamic_window(self, "تعديل استلام" if receipt_id else "استلام جديد", 1000, 700); self.configure(bg=c["bg"]); self.transient(app); self.grab_set()
        
        self._load_lookups()
        self._build(c)
        if receipt_id: self._load_receipt(receipt_id)
        else: self._init_new()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, order_no FROM production_orders WHERE company_id=? AND is_deleted=0 AND status IN ('confirmed', 'in_progress')", (self.company_id,))
        self._po_map = {r["order_no"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=8)
        make_button(btn, "💾 حفظ", self._save, "success").pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger").pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="رقم الاستلام:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.receipt_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.receipt_no_var, state="readonly").grid(row=0, column=1, padx=5, pady=5)
        tk.Label(f, text="التاريخ:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var).grid(row=1, column=1, padx=5, pady=5)
        
        tk.Label(f, text="أمر الإنتاج *:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.po_cb = ttk.Combobox(f, values=list(self._po_map.keys()), state="readonly", width=40)
        self.po_cb.grid(row=2, column=1, padx=5, pady=5)
        self.po_cb.bind("<<ComboboxSelected>>", lambda e: self._load_components())

        tk.Label(f, text="المكونات (للاستهلاك):", bg=c["bg"]).grid(row=3, column=0, sticky="ne", padx=5, pady=5)
        tree_frame = tk.Frame(f, bg=c["bg"]); tree_frame.grid(row=3, column=1, padx=5, pady=5, sticky="nsew")
        self.comp_tree = make_tree(tree_frame, ("#", "الصنف", "الكمية", "الوحدة"), [40, 250, 100, 70], 10)
        self.comp_tree.pack(fill="both", expand=True, side="right")

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=4, column=0, sticky="ne", padx=5, pady=5)
        self.notes_text = tk.Text(f, width=40, height=3)
        self.notes_text.grid(row=4, column=1, padx=5, pady=5)

    def _init_new(self):
        try: self.receipt_no_var.set(generate_code_safe("production_finish_receipts", "PFR-", self.company_id, 4))
        except: self.receipt_no_var.set(f"PFR-{datetime.now().strftime('%Y%m%d%H%M%S')}")

    def _load_receipt(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM production_finish_receipts WHERE id=?", (iid,))
        row = cur.fetchone()
        if row:
            self.receipt_no_var.set(row["receipt_no"]); self.date_var.set(row["receipt_date"])
            if row["notes"]: self.notes_text.insert("1.0", row["notes"])
            for k, v in self._po_map.items():
                if v == row["production_order_id"]: self.po_cb.set(k); self._load_components(); break
        conn.close()

    def _load_components(self):
        for r in self.comp_tree.get_children(): self.comp_tree.delete(r)
        po_label = self.po_cb.get()
        po_id = self._po_map.get(po_label)
        if not po_id: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pol.planned_qty, i.code, i.name, u.code AS uom_code
            FROM production_order_lines pol
            JOIN items i ON pol.item_id = i.id
            LEFT JOIN uoms u ON pol.uom_id = u.id
            WHERE pol.production_order_id=? AND pol.line_type='component'
        """, (po_id,))
        for idx, row in enumerate(cur.fetchall(), 1):
            self.comp_tree.insert("", "end", values=(idx, f"{row['code']} - {row['name']}", f"{row['planned_qty']:.2f}", row["uom_code"] or ""))
        conn.close()

    def _save(self):
        po_label = self.po_cb.get()
        po_id = self._po_map.get(po_label)
        if not po_id: messagebox.showwarning("تنبيه", "اختر أمر إنتاج", parent=self); return
        notes = self.notes_text.get("1.0", "end").strip()
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.receipt_id:
                cur.execute("UPDATE production_finish_receipts SET receipt_date=?, production_order_id=?, notes=? WHERE id=?", (self.date_var.get(), po_id, notes, self.receipt_id))
            else:
                cur.execute("INSERT INTO production_finish_receipts (company_id, receipt_no, receipt_date, production_order_id, status, notes) VALUES (?,?,?,?,'draft',?)", (self.company_id, self.receipt_no_var.get(), self.date_var.get(), po_id, notes))
            conn.commit(); messagebox.showinfo("تم", "تم الحفظ", parent=self); self.destroy(); self.on_save()
        except Exception as e: conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
        finally: conn.close()
