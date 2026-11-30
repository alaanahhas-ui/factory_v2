# -*- coding: utf-8 -*-
"""
Factory v3 — Component Issues (Full Odoo 17)
==============================================
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, attach_standard_events,
    generate_code_safe, build_standard_screen, setup_dynamic_window,
)
from core.accounting_engine import post_production_component_issue

ISSUE_STATUS_LABELS = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}


class ComponentIssuesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self.status_label = None

    def build(self):
        screen = build_standard_screen(self.parent, "📤 صرف المكونات", self._refresh, self._add, self._edit, self._delete, None, self._post, None)
        self.status_label = screen["status_label"]
        cols = ("ID", "رقم الإصدار", "التاريخ", "أمر الإنتاج", "صالة الإنتاج", "التكلفة", "الحالة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 130, 150, 110, 100], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add, post_cb=self._post)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pci.id, pci.issue_no, pci.issue_date, pci.total_cost, pci.status, po.order_no, w.name AS floor_name
            FROM production_component_issues pci
            LEFT JOIN production_orders po ON pci.production_order_id = po.id
            LEFT JOIN warehouses w ON pci.production_floor_id = w.id
            WHERE pci.company_id=? AND pci.is_deleted=0 ORDER BY pci.id DESC
        """, (self.company_id,))
        rows = [dict(r) for r in cur.fetchall()]; conn.close()
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["issue_no"], row["issue_date"], row["order_no"] or "-", row["floor_name"] or "-", f"{row['total_cost'] or 0:,.2f}", ISSUE_STATUS_LABELS.get(row["status"], row["status"])))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(rows)} كشف")

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _get_status(self, iid):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT status FROM production_component_issues WHERE id=?", (iid,)); r = cur.fetchone(); conn.close()
        return r["status"] if r else None

    def _add(self): ComponentIssueForm(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: ComponentIssueForm(self.app, self.company_id, self._refresh, issue_id=iid)
    def _delete(self):
        iid = self._sel()
        if iid and self._get_status(iid) != "posted":
            if messagebox.askyesno("تأكيد", "حذف الكشف؟", parent=self.app):
                conn = get_conn(); cur = conn.cursor()
                cur.execute("UPDATE production_component_issues SET is_deleted=1 WHERE id=?", (iid,))
                conn.commit(); conn.close(); self._refresh()
    def _post(self):
        iid = self._sel()
        if not iid or self._get_status(iid) == "posted": return
        if messagebox.askyesno("تأكيد", "ترحيل الصرف؟", parent=self.app):
            try: post_production_component_issue(iid, self.company_id); messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
            except Exception as e: messagebox.showerror("خطأ", str(e), parent=self.app)


class ComponentIssueForm(tk.Toplevel):
    def __init__(self, app, company_id, on_save, issue_id=None):
        super().__init__(app); self.app = app; self.company_id = company_id; self.on_save = on_save; self.issue_id = issue_id
        self._po_map = {}; self._lines = []

        c = get_colors()
        setup_dynamic_window(self, "تعديل صرف" if issue_id else "صرف جديد", 1000, 700)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._load_lookups()
        self._build(c)
        if issue_id: self._load_issue(issue_id)
        else: self._init_new()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, order_no FROM production_orders WHERE company_id=? AND is_deleted=0 AND status IN ('draft', 'confirmed', 'in_progress')", (self.company_id,))
        self._po_map = {r["order_no"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        # الأزرار
        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=8)
        make_button(btn, "💾 حفظ", self._save, "success").pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger").pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        
        tk.Label(f, text="رقم الإصدار:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.issue_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.issue_no_var, state="readonly").grid(row=0, column=1, padx=5, pady=5)
        
        tk.Label(f, text="التاريخ:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var).grid(row=1, column=1, padx=5, pady=5)
        
        tk.Label(f, text="أمر الإنتاج *:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.po_cb = ttk.Combobox(f, values=list(self._po_map.keys()), state="readonly", width=40)
        self.po_cb.grid(row=2, column=1, padx=5, pady=5)
        self.po_cb.bind("<<ComboboxSelected>>", lambda e: self._load_components())

        tk.Label(f, text="المكونات:", bg=c["bg"]).grid(row=3, column=0, sticky="ne", padx=5, pady=5)
        tree_frame = tk.Frame(f, bg=c["bg"]); tree_frame.grid(row=3, column=1, padx=5, pady=5, sticky="nsew")
        self.comp_tree = make_tree(tree_frame, ("☑", "#", "الصنف", "المطلوب", "المصروف", "الكمية الآن", "الوحدة", "التكلفة"), [40, 40, 250, 100, 100, 100, 70, 100], 10)
        self.comp_tree.pack(fill="both", expand=True, side="right")
        self.comp_tree.bind("<Button-1>", self._toggle_checkbox)

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=4, column=0, sticky="ne", padx=5, pady=5)
        self.notes_text = tk.Text(f, width=40, height=3)
        self.notes_text.grid(row=4, column=1, padx=5, pady=5)

    def _init_new(self):
        try: self.issue_no_var.set(generate_code_safe("production_component_issues", "PCI-", self.company_id, 4))
        except: self.issue_no_var.set(f"PCI-{datetime.now().strftime('%Y%m%d%H%M%S')}")

    def _load_issue(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM production_component_issues WHERE id=?", (iid,))
        row = cur.fetchone()
        if row:
            self.issue_no_var.set(row["issue_no"]); self.date_var.set(row["issue_date"])
            if row["notes"]: self.notes_text.insert("1.0", row["notes"])
            for k, v in self._po_map.items():
                if v == row["production_order_id"]: self.po_cb.set(k); self._load_components(); break
        conn.close()

    def _load_components(self):
        for r in self.comp_tree.get_children(): self.comp_tree.delete(r)
        self._lines = []
        po_label = self.po_cb.get()
        po_id = self._po_map.get(po_label)
        if not po_id: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pol.id, pol.item_id, pol.planned_qty, pol.issued_qty, pol.unit_cost, pol.uom_id,
                   i.code, i.name, u.code AS uom_code
            FROM production_order_lines pol
            JOIN items i ON pol.item_id = i.id
            LEFT JOIN uoms u ON pol.uom_id = u.id
            WHERE pol.production_order_id=? AND pol.line_type='component'
        """, (po_id,))
        for idx, row in enumerate(cur.fetchall(), 1):
            planned = float(row["planned_qty"] or 0)
            issued = float(row["issued_qty"] or 0)
            remaining = max(planned - issued, 0)
            cost = float(row["unit_cost"] or 0)
            self._lines.append({
                "pol_id": row["id"], "item_id": row["item_id"], "planned": planned,
                "issued": issued, "current": remaining, "uom_id": row["uom_id"],
                "cost": cost, "label": f"{row['code']} - {row['name']}",
                "uom_label": row["uom_code"] or "", "checked": False
            })
            self.comp_tree.insert("", "end", iid=str(idx), values=("☐", idx, self._lines[-1]["label"], f"{planned:.2f}", f"{issued:.2f}", f"{remaining:.2f}", self._lines[-1]["uom_label"], f"{cost:.2f}"))
        conn.close()

    def _toggle_checkbox(self, event):
        item = self.comp_tree.identify_row(event.y)
        col = self.comp_tree.identify_column(event.x)
        if not item or col not in ("#1", "#2"): return
        idx = int(item) - 1
        if 0 <= idx < len(self._lines):
            self._lines[idx]["checked"] = not self._lines[idx]["checked"]
            val = "☑" if self._lines[idx]["checked"] else "☐"
            self.comp_tree.set(item, "#1", val)

    def _save(self):
        po_label = self.po_cb.get()
        po_id = self._po_map.get(po_label)
        if not po_id: messagebox.showwarning("تنبيه", "اختر أمر إنتاج", parent=self); return
        checked = [l for l in self._lines if l["checked"] and l["current"] > 0.01]
        if not checked: messagebox.showwarning("تنبيه", "حدد مكوناً واحداً على الأقل", parent=self); return
        
        # نجيب صالة الإنتاج من أمر الإنتاج
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT production_floor_id, warehouse_id FROM production_orders WHERE id=?", (po_id,))
        po_row = cur.fetchone()
        floor_id = po_row["production_floor_id"] if po_row else None
        if not floor_id: messagebox.showwarning("تنبيه", "أمر الإنتاج ليس له صالة إنتاج", parent=self); conn.close(); return

        notes = self.notes_text.get("1.0", "end").strip()
        total = sum(l["current"] * l["cost"] for l in checked)
        try:
            if self.issue_id:
                cur.execute("UPDATE production_component_issues SET issue_date=?, production_order_id=?, production_floor_id=?, total_cost=?, notes=? WHERE id=?", (self.date_var.get(), po_id, floor_id, total, notes, self.issue_id))
                rid = self.issue_id
                cur.execute("DELETE FROM production_component_issue_lines WHERE issue_id=?", (rid,))
            else:
                cur.execute("INSERT INTO production_component_issues (company_id, issue_no, issue_date, production_order_id, production_floor_id, total_cost, status, notes) VALUES (?,?,?,?,?,?,'draft',?)", (self.company_id, self.issue_no_var.get(), self.date_var.get(), po_id, floor_id, total, notes))
                rid = cur.lastrowid
            for l in checked:
                cur.execute("""
                    INSERT INTO production_component_issue_lines (issue_id, item_id, production_order_line_id, issued_qty, unit_cost, total_cost)
                    VALUES (?,?,?,?,?,?)
                """, (rid, l["item_id"], l["pol_id"], l["current"], l["cost"], l["current"] * l["cost"]))
            conn.commit(); messagebox.showinfo("تم", "تم الحفظ بنجاح", parent=self); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
        finally: conn.close()
