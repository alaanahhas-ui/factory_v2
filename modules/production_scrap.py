# -*- coding: utf-8 -*-
"""
Factory v3 — Production Scrap Module (Odoo 17-style)
=====================================================
Provides:
  - ScrapDialog             : create/edit a scrap record
  - ScrapsListDialog        : all scraps for a given order
  - ScrapReasonsTab         : manage scrap reasons (extensible)
  - ProductionScrapTab      : browse all scraps across orders
  - post_scrap()            : post a scrap (stock move + JE + line update)
  - cancel_scrap()          : reverse a posted scrap (reversal JE + stock in)

Schema:
  scrap_reasons: id, company_id, code, name, is_active, is_deleted, created_at
  production_scrap: id, company_id, scrap_no, scrap_date, order_id,
      operation_id, component_id, product_id, quantity, uom_id,
      unit_cost, total_cost, reason_id, state, notes, journal_entry_id,
      posted_at, is_deleted, created_at, created_by, updated_at
  production_order_lines.quantity_scrapped

Author: Factory v3 Team
Version: 1.0
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    generate_code_safe,
)


SCRAP_STATE_LABELS = {
    "draft": "مسودة",
    "done":  "مُرحّل",
}


def _safe_float(text, default=0.0):
    try:
        return float(str(text).replace(",", "").strip() or default)
    except Exception:
        return default


def _fmt_num(n):
    try:
        return "{:,.2f}".format(float(n))
    except Exception:
        return "0.00"


def _get_company_id(app):
    return getattr(app, "current_company_id", 1)


# ══════════════════════════════════════════════════════════════════
# POST / CANCEL
# ══════════════════════════════════════════════════════════════════
def post_scrap(scrap_id, company_id=1):
    """
    Post a scrap record:
      1. Deduct qty from warehouse_stock (order's warehouse, else main).
      2. Create stock_move (type='out', ref='production_scrap').
      3. Post JE: Dr WIP (or scrap exp) / Cr Inventory.
      4. Update production_order_lines.quantity_scrapped if component.
      5. state = 'done', posted_at = now.
    """
    from core.stock_engine import apply_stock_move
    from core.accounting_engine import post_entry, get_mapping
    from core.production_posting import _unit_cost as _fallback_unit_cost

    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT s.*, po.order_no, po.warehouse_id AS po_warehouse_id,
                   po.production_floor_id AS po_floor_id
            FROM production_scrap s
            JOIN production_orders po ON s.order_id = po.id
            WHERE s.id=? AND s.company_id=? AND COALESCE(s.is_deleted,0)=0
        """, (scrap_id, company_id))
        s = cur.fetchone()
        if not s:
            raise Exception("سجل الهالك غير موجود")
        if s["state"] == "done":
            raise Exception("السجل مُرحّل بالفعل")
        qty = float(s["quantity"] or 0)
        if qty <= 0:
            raise Exception("الكمية غير صحيحة")

        # Ensure item_id (component or product)
        item_id = s["component_id"] or s["product_id"]
        if not item_id:
            raise Exception("لم يتم تحديد مكوّن أو منتج")

        # Determine warehouse: user-specified order warehouse → floor
        wh_id = s["po_warehouse_id"] or s["po_floor_id"]
        if not wh_id:
            raise Exception("لا يوجد مخزن محدد لأمر الإنتاج")

        wip_acc = get_mapping("wip_account", company_id)
        inv_acc = get_mapping("inventory_account", company_id)
        if not wip_acc or not inv_acc:
            raise Exception("حسابات WIP / المخزون غير معرّفة في account_mapping")

        unit_cost = float(s["unit_cost"] or 0)
        if unit_cost <= 0:
            unit_cost = _fallback_unit_cost(cur, company_id, item_id, s["unit_cost"])
        total_cost = qty * unit_cost

        apply_stock_move(
            company_id=company_id, item_id=item_id,
            source_warehouse_id=wh_id, dest_warehouse_id=None,
            quantity=qty, unit_cost=unit_cost, move_type="out",
            reference_type="production_scrap", reference_id=scrap_id,
            reference_no=s["scrap_no"], move_date=s["scrap_date"],
            notes=f"هالك إنتاج - {s['order_no']}",
            conn=conn, create_je=False,
        )

        if total_cost > 0.01:
            post_entry(
                company_id=company_id,
                description=f"هالك إنتاج {s['order_no']} / {s['scrap_no']}",
                lines=[
                    {"account_id": wip_acc, "debit": total_cost, "credit": 0,
                     "description": "هالك إنتاج (WIP)"},
                    {"account_id": inv_acc, "debit": 0, "credit": total_cost,
                     "description": "خصم مخزون هالك"},
                ],
                source_type="production_scrap", source_id=scrap_id,
                entry_date=s["scrap_date"], conn=conn,
            )

        # Update qty_scrapped on order line if component
        if s["component_id"]:
            cur.execute("""
                UPDATE production_order_lines
                SET quantity_scrapped = COALESCE(quantity_scrapped,0) + ?
                WHERE order_id=? AND component_id=?
                ORDER BY id LIMIT 1
            """, (qty, s["order_id"], s["component_id"]))
            # SQLite doesn't support ORDER BY in UPDATE; use WHERE id IN
            cur.execute("""
                UPDATE production_order_lines
                SET quantity_scrapped = COALESCE(quantity_scrapped,0) + ?
                WHERE id = (
                    SELECT id FROM production_order_lines
                    WHERE order_id=? AND component_id=?
                    ORDER BY id LIMIT 1
                )
            """, (qty, s["order_id"], s["component_id"]))

        cur.execute("""
            UPDATE production_scrap
            SET state='done', unit_cost=?, total_cost=?,
                posted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (unit_cost, total_cost, scrap_id))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_scrap(scrap_id, company_id=1):
    """
    Cancel a scrap:
      - If state='draft': set is_deleted=1 (soft delete).
      - If state='done': create reversal stock_move + reversal JE, set state='cancelled'.
    """
    from core.stock_engine import apply_stock_move
    from core.accounting_engine import post_entry, get_mapping
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM production_scrap WHERE id=? AND company_id=?",
                    (scrap_id, company_id))
        s = cur.fetchone()
        if not s:
            raise Exception("السجل غير موجود")
        if s["state"] == "draft":
            cur.execute("UPDATE production_scrap SET is_deleted=1 WHERE id=?", (scrap_id,))
            conn.commit(); return
        if s["state"] != "done":
            raise Exception("لا يمكن إلغاء سجل بحالة " + str(s["state"]))
        # Reverse
        item_id = s["component_id"] or s["product_id"]
        unit_cost = float(s["unit_cost"] or 0)
        qty = float(s["quantity"] or 0)
        total_cost = float(s["total_cost"] or 0)
        apply_stock_move(
            company_id=company_id, item_id=item_id,
            source_warehouse_id=None, dest_warehouse_id=None,
            quantity=qty, unit_cost=unit_cost, move_type="in",
            reference_type="production_scrap_cancel", reference_id=scrap_id,
            reference_no=s["scrap_no"] + "-REV", move_date=datetime.now().strftime("%Y-%m-%d"),
            notes=f"إلغاء هالك {s['scrap_no']}",
            conn=conn, create_je=False,
        )
        if total_cost > 0.01:
            wip_acc = get_mapping("wip_account", company_id)
            inv_acc = get_mapping("inventory_account", company_id)
            post_entry(
                company_id=company_id,
                description=f"إلغاء هالك {s['scrap_no']}",
                lines=[
                    {"account_id": inv_acc, "debit": total_cost, "credit": 0,
                     "description": "استرجاع مخزون من هالك ملغى"},
                    {"account_id": wip_acc, "debit": 0, "credit": total_cost,
                     "description": "عكس هالك"},
                ],
                source_type="production_scrap_cancel", source_id=scrap_id,
                entry_date=datetime.now().strftime("%Y-%m-%d"), conn=conn,
            )
        if s["component_id"]:
            cur.execute("""
                UPDATE production_order_lines
                SET quantity_scrapped = MAX(COALESCE(quantity_scrapped,0) - ?, 0)
                WHERE id = (
                    SELECT id FROM production_order_lines
                    WHERE order_id=? AND component_id=?
                    ORDER BY id LIMIT 1
                )
            """, (qty, s["order_id"], s["component_id"]))
        cur.execute("UPDATE production_scrap SET state='cancelled' WHERE id=?", (scrap_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════
# SCRAP DIALOG
# ══════════════════════════════════════════════════════════════════
class ScrapDialog(tk.Toplevel):
    def __init__(self, parent, company_id, order_id=None, on_save=None, scrap_id=None):
        super().__init__(parent)
        self.company_id = company_id
        self.order_id = order_id
        self.scrap_id = scrap_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "تعديل هالك" if scrap_id else "تسجيل هالك جديد", 720, 600)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        self._build(c)
        if scrap_id:
            self._load(scrap_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 15).pack(side="left", padx=10)
        make_button(btn, "✅ حفظ وترحيل", lambda: self._save("posted"), "success", 15).pack(side="left", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="رقم الهالك:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.scrap_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.scrap_no_var, width=20, state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        if not self.scrap_id:
            try:
                self.scrap_no_var.set(generate_code_safe("production_scrap", "SCR-", self.company_id, pad=4))
            except Exception:
                self.scrap_no_var.set("SCR-" + datetime.now().strftime("%H%M%S"))
        r += 1

        tk.Label(f, text="أمر الإنتاج *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self._po_map = self._load_orders()
        self.order_var = tk.StringVar()
        if self.order_id:
            for k, v in self._po_map.items():
                if v == self.order_id:
                    self.order_var.set(k); break
        ttk.Combobox(f, textvariable=self.order_var, values=list(self._po_map.keys()),
                     state="readonly", width=45).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المكوّن:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self._comp_map = self._load_components()
        self.comp_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.comp_var, values=[""] + list(self._comp_map.keys()),
                     state="readonly", width=45).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="أو المنتج التام:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self._prod_map = self._load_products()
        self.prod_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.prod_var, values=[""] + list(self._prod_map.keys()),
                     state="readonly", width=45).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.qty_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="السبب:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self._reason_map = self._load_reasons()
        self.reason_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.reason_var, values=list(self._reason_map.keys()),
                     state="readonly", width=45).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=55, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

    def _load_orders(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT id, order_no FROM production_orders
                WHERE company_id=? AND is_deleted=0 AND status IN ('in_progress','completed')
                ORDER BY id DESC LIMIT 100
            """, (self.company_id,))
            rows = {f'{r["order_no"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load_components(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT DISTINCT i.id, i.code, i.name
                FROM production_order_lines pol
                JOIN items i ON pol.component_id = i.id
                WHERE pol.order_id IN (SELECT id FROM production_orders WHERE company_id=? AND is_deleted=0)
                ORDER BY i.code LIMIT 200
            """, (self.company_id,))
            rows = {f'{r["code"]} - {r["name"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load_products(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT DISTINCT i.id, i.code, i.name
                FROM production_orders po
                JOIN items i ON po.product_id = i.id
                WHERE po.company_id=? AND po.is_deleted=0
                ORDER BY i.code LIMIT 100
            """, (self.company_id,))
            rows = {f'{r["code"]} - {r["name"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load_reasons(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, name FROM scrap_reasons WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY id",
                        (self.company_id,))
            rows = {r["name"]: r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load(self, sid):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT * FROM production_scrap WHERE id=?", (sid,))
            s = cur.fetchone(); conn.close()
            if not s: return
            self.scrap_no_var.set(s["scrap_no"] or "")
            self.date_var.set(s["scrap_date"] or "")
            for k, v in self._po_map.items():
                if v == s["order_id"]: self.order_var.set(k); break
            for k, v in self._comp_map.items():
                if v == s["component_id"]: self.comp_var.set(k); break
            for k, v in self._prod_map.items():
                if v == s["product_id"]: self.prod_var.set(k); break
            for k, v in self._reason_map.items():
                if v == s["reason_id"]: self.reason_var.set(k); break
            self.qty_var.set(str(s["quantity"] or 1))
            if s["notes"]: self.notes_text.insert("1.0", s["notes"])
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self)

    def _save(self, save_mode):
        order_id = self._po_map.get(self.order_var.get())
        if not order_id:
            messagebox.showwarning("تنبيه", "اختر أمر الإنتاج", parent=self); return
        comp_id = self._comp_map.get(self.comp_var.get())
        prod_id = self._prod_map.get(self.prod_var.get())
        if not comp_id and not prod_id:
            messagebox.showwarning("تنبيه", "اختر المكوّن أو المنتج", parent=self); return
        qty = _safe_float(self.qty_var.get(), 0)
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية يجب أن تكون > 0", parent=self); return
        date_s = self.date_var.get().strip() or datetime.now().strftime("%Y-%m-%d")
        reason_id = self._reason_map.get(self.reason_var.get())
        notes = self.notes_text.get("1.0", "end").strip() or None

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.scrap_id:
                cur.execute("""
                    UPDATE production_scrap SET
                        scrap_date=?, order_id=?, component_id=?, product_id=?,
                        quantity=?, reason_id=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (date_s, order_id, comp_id, prod_id, qty, reason_id, notes, self.scrap_id))
                sid = self.scrap_id
            else:
                cur.execute("""
                    INSERT INTO production_scrap
                        (company_id, scrap_no, scrap_date, order_id,
                         component_id, product_id, quantity, reason_id, notes, state)
                    VALUES (?,?,?,?,?,?,?,?,?, 'draft')
                """, (self.company_id, self.scrap_no_var.get(), date_s, order_id,
                      comp_id, prod_id, qty, reason_id, notes))
                sid = cur.lastrowid
            conn.commit(); conn.close()
        except Exception as e:
            try: conn.rollback(); conn.close()
            except Exception: pass
            messagebox.showerror("خطأ", f"تعذر الحفظ: {e}", parent=self); return

        if save_mode == "posted":
            try:
                post_scrap(sid, self.company_id)
                messagebox.showinfo("تم", "تم الحفظ والترحيل", parent=self)
            except Exception as e:
                messagebox.showerror("خطأ في الترحيل", str(e), parent=self)
                return
        else:
            messagebox.showinfo("تم", "تم حفظ المسودة", parent=self)

        try:
            if self.on_save: self.on_save()
        except Exception: pass
        self.destroy()


# ══════════════════════════════════════════════════════════════════
# LIST DIALOGS
# ══════════════════════════════════════════════════════════════════
class ScrapsListDialog(tk.Toplevel):
    def __init__(self, parent, company_id, order_id=None, on_close=None):
        super().__init__(parent)
        self.company_id = company_id
        self.order_id = order_id

        c = get_colors()
        setup_dynamic_window(self, "سجلات الهالك", 900, 600)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        top = tk.Frame(self, bg=c["bg"]); top.pack(fill="x", padx=15, pady=(15, 5))
        make_button(top, "➕ هالك جديد", self._add, "success", 14).pack(side="right", padx=3)
        make_button(top, "✅ ترحيل", self._post, "info", 12).pack(side="right", padx=3)
        make_button(top, "❌ إلغاء", self._cancel, "danger", 12).pack(side="right", padx=3)
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=3)

        cols = ("ID", "الرقم", "التاريخ", "أمر", "المكوّن/المنتج", "الكمية", "السبب", "الحالة")
        widths = [50, 120, 100, 100, 220, 80, 150, 100]
        self.tree = make_tree(self, cols, widths, 18)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))

        self.status_label = tk.Label(self, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            if self.order_id:
                cur.execute("""
                    SELECT s.*, po.order_no, i.name AS item_name, i.code AS item_code,
                           sr.name AS reason_name
                    FROM production_scrap s
                    LEFT JOIN production_orders po ON s.order_id=po.id
                    LEFT JOIN items i ON (s.component_id = i.id OR s.product_id = i.id)
                    LEFT JOIN scrap_reasons sr ON s.reason_id=sr.id
                    WHERE s.company_id=? AND s.order_id=? AND COALESCE(s.is_deleted,0)=0
                    ORDER BY s.id DESC
                """, (self.company_id, self.order_id))
            else:
                cur.execute("""
                    SELECT s.*, po.order_no, i.name AS item_name, i.code AS item_code,
                           sr.name AS reason_name
                    FROM production_scrap s
                    LEFT JOIN production_orders po ON s.order_id=po.id
                    LEFT JOIN items i ON (s.component_id = i.id OR s.product_id = i.id)
                    LEFT JOIN scrap_reasons sr ON s.reason_id=sr.id
                    WHERE s.company_id=? AND COALESCE(s.is_deleted,0)=0
                    ORDER BY s.id DESC LIMIT 500
                """, (self.company_id,))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self); return
        for r in rows:
            item_label = f'{r["item_code"] or ""} - {r["item_name"] or ""}' if r["item_name"] else "-"
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["scrap_no"] or "", r["scrap_date"] or "",
                r["order_no"] or "-", item_label, _fmt_num(r["quantity"]),
                r["reason_name"] or "-",
                SCRAP_STATE_LABELS.get(r["state"], r["state"]),
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} سجل")

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        ScrapDialog(self, self.company_id, order_id=self.order_id, on_save=self._refresh)

    def _post(self):
        sid = self._sel()
        if not sid: return
        if not messagebox.askyesno("تأكيد", "ترحيل الهالك؟ (خصم من المخزون + قيد)", parent=self): return
        try:
            post_scrap(sid, self.company_id)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)

    def _cancel(self):
        sid = self._sel()
        if not sid: return
        if not messagebox.askyesno("تأكيد", "إلغاء الهالك؟ (إن كان مُرحّلاً سيُعكس)", parent=self): return
        try:
            cancel_scrap(sid, self.company_id)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════════
# TABS
# ══════════════════════════════════════════════════════════════════
class ProductionScrapTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"]); top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="🗑️ سجلات الهالك",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(side="right")
        make_button(top, "➕ هالك جديد", self._add, "success", 14).pack(side="left", padx=3)
        make_button(top, "✅ ترحيل", self._post, "info", 12).pack(side="left", padx=3)
        make_button(top, "❌ إلغاء", self._cancel, "danger", 12).pack(side="left", padx=3)
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        cols = ("ID", "الرقم", "التاريخ", "أمر الإنتاج", "المكوّن/المنتج",
                "الكمية", "السبب", "الحالة")
        widths = [50, 130, 100, 100, 220, 80, 150, 100]
        self.tree = make_tree(self.parent, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.status_label = tk.Label(self.parent, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)
        self._refresh()

    def _refresh(self):
        if self.tree is None: return
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT s.*, po.order_no, i.name AS item_name, i.code AS item_code,
                       sr.name AS reason_name
                FROM production_scrap s
                LEFT JOIN production_orders po ON s.order_id=po.id
                LEFT JOIN items i ON (s.component_id=i.id OR s.product_id=i.id)
                LEFT JOIN scrap_reasons sr ON s.reason_id=sr.id
                WHERE s.company_id=? AND COALESCE(s.is_deleted,0)=0
                ORDER BY s.id DESC LIMIT 500
            """, (self.company_id,))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self.parent); return
        for r in rows:
            item_label = f'{r["item_code"] or ""} - {r["item_name"] or ""}' if r["item_name"] else "-"
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["scrap_no"] or "", r["scrap_date"] or "",
                r["order_no"] or "-", item_label, _fmt_num(r["quantity"]),
                r["reason_name"] or "-", SCRAP_STATE_LABELS.get(r["state"], r["state"]),
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} سجل")

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        ScrapDialog(self.parent, self.company_id, on_save=self._refresh)

    def _post(self):
        sid = self._sel()
        if not sid: return
        if not messagebox.askyesno("تأكيد", "ترحيل؟", parent=self.parent): return
        try:
            post_scrap(sid, self.company_id); self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _cancel(self):
        sid = self._sel()
        if not sid: return
        if not messagebox.askyesno("تأكيد", "إلغاء؟", parent=self.parent): return
        try:
            cancel_scrap(sid, self.company_id); self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)


class ScrapReasonsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"]); top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="📋 أسباب الهالك",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(side="right")
        make_button(top, "➕ إضافة", self._add, "success", 14).pack(side="left", padx=3)
        make_button(top, "🗑️ حذف", self._delete, "danger", 12).pack(side="left", padx=3)
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        cols = ("ID", "الكود", "الاسم", "نشط")
        widths = [50, 150, 300, 50]
        self.tree = make_tree(self.parent, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self._refresh()

    def _refresh(self):
        if self.tree is None: return
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, code, name, is_active FROM scrap_reasons WHERE company_id=? AND is_deleted=0 ORDER BY id",
                        (self.company_id,))
            for r in cur.fetchall():
                self.tree.insert("", "end", iid=str(r["id"]), values=(
                    r["id"], r["code"], r["name"], "✓" if r["is_active"] else "✗"))
            conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _add(self):
        dlg = tk.Toplevel(self.parent)
        dlg.title("سبب جديد"); dlg.geometry("400x200"); dlg.transient(self.parent); dlg.grab_set()
        c = get_colors(); dlg.configure(bg=c["bg"])
        tk.Label(dlg, text="الكود:", bg=c["bg"]).pack(pady=5)
        code_var = tk.StringVar()
        tk.Entry(dlg, textvariable=code_var, width=25).pack()
        tk.Label(dlg, text="الاسم:", bg=c["bg"]).pack(pady=5)
        name_var = tk.StringVar()
        tk.Entry(dlg, textvariable=name_var, width=35).pack()
        def _s():
            code = code_var.get().strip().upper()
            name = name_var.get().strip()
            if not code or not name:
                messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=dlg); return
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("INSERT INTO scrap_reasons (company_id, code, name) VALUES (?,?,?)",
                            (self.company_id, code, name))
                conn.commit(); conn.close()
                dlg.destroy(); self._refresh()
            except Exception as e:
                messagebox.showerror("خطأ", str(e), parent=dlg)
        make_button(dlg, "💾 حفظ", _s, "success", 14).pack(pady=15)

    def _delete(self):
        s = self.tree.selection()
        if not s: return
        rid = int(s[0])
        if not messagebox.askyesno("تأكيد", "حذف السبب؟ (حذف منطقي)", parent=self.parent): return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE scrap_reasons SET is_deleted=1, is_active=0 WHERE id=?", (rid,))
            conn.commit(); conn.close()
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)


__all__ = [
    "ScrapDialog", "ScrapsListDialog",
    "ProductionScrapTab", "ScrapReasonsTab",
    "post_scrap", "cancel_scrap",
    "SCRAP_STATE_LABELS",
]
