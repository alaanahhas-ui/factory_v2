# -*- coding: utf-8 -*-
"""
Factory v3 — Production Backorder + Split (Odoo 17-style)
==========================================================
Provides:
  - create_backorder()    : create a backorder for remaining qty
  - split_order()         : split an order into two
  - BackorderDialog       : confirm and create backorder
  - SplitOrderDialog      : confirm and split
  - BackordersTab         : browse all backorder orders

Choices:
  - 1-A: BackorderDialog opens AFTER _finish commit
  - 2-B: Split keeps original + creates new (only new is_backorder=1)

Author: Factory v3 Team
Version: 1.0
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window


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


def _gen_backorder_no(original_no, company_id=1):
    """Generate PO-XXXX-BO or PO-XXXX-BO2 if needed."""
    conn = get_conn(); cur = conn.cursor()
    try:
        suffix = "-BO"
        candidate = (original_no or "PO") + suffix
        cur.execute("""
            SELECT id FROM production_orders
            WHERE company_id=? AND order_no=?
        """, (company_id, candidate))
        if not cur.fetchone():
            conn.close()
            return candidate
        # Try BO2, BO3, ...
        n = 2
        while n < 100:
            candidate = (original_no or "PO") + f"-BO{n}"
            cur.execute("SELECT id FROM production_orders WHERE company_id=? AND order_no=?",
                        (company_id, candidate))
            if not cur.fetchone():
                conn.close()
                return candidate
            n += 1
        conn.close()
        return (original_no or "PO") + "-BO" + datetime.now().strftime("%H%M%S")
    except Exception:
        conn.close()
        return (original_no or "PO") + "-BO" + datetime.now().strftime("%H%M%S")


def create_backorder(original_order_id, remaining_qty, company_id=1):
    """
    Creates a backorder for the remaining quantity.
    Copies header + lines (proportional) + operations from original.
    Returns new order id or raises.
    """
    if remaining_qty <= 0:
        raise Exception("الكمية المتبقية يجب أن تكون > 0")
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM production_orders WHERE id=?", (original_order_id,))
        orig = cur.fetchone()
        if not orig:
            raise Exception("الأمر الأصلي غير موجود")
        if orig["is_backorder"]:
            raise Exception("لا يمكن إنشاء backorder من backorder")
        if orig["status"] == "cancelled":
            raise Exception("الأمر ملغى")

        # Generate new order number
        new_no = _gen_backorder_no(orig["order_no"], company_id)

        # Insert new order (copy header, change qty and flags)
        cur.execute("""
            INSERT INTO production_orders (
                company_id, order_no, order_date, product_id, bom_id,
                quantity, uom_id, warehouse_id, workcenter_id,
                production_floor_id, status, planned_start_date,
                planned_end_date, notes, origin,
                backorder_id, parent_order_id, is_backorder
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            orig["company_id"], new_no,
            datetime.now().strftime("%Y-%m-%d"),
            orig["product_id"], orig["bom_id"],
            remaining_qty, orig["uom_id"], orig["warehouse_id"],
            orig["workcenter_id"], orig["production_floor_id"],
            "confirmed",
            orig["planned_start_date"], orig["planned_end_date"],
            f"Backorder of {orig['order_no']}",
            orig["order_no"],
            original_order_id, original_order_id, 1,
        ))
        new_order_id = cur.lastrowid

        # Copy lines (proportional)
        orig_qty = _safe_float(orig["quantity"])
        ratio = remaining_qty / orig_qty if orig_qty > 0 else 1.0
        cur.execute("SELECT * FROM production_order_lines WHERE order_id=?",
                    (original_order_id,))
        orig_lines = cur.fetchall()
        for l in orig_lines:
            cur.execute("""
                INSERT INTO production_order_lines (
                    order_id, component_id, quantity_required,
                    quantity_issued, quantity_consumed,
                    uom_id, unit_cost, total_cost,
                    warehouse_id, sequence, notes
                ) VALUES (?,?,?,0,0,?,?,?,?,?,?)
            """, (
                new_order_id, l["component_id"],
                _safe_float(l["quantity_required"]) * ratio,
                l["uom_id"], _safe_float(l["unit_cost"]),
                _safe_float(l["quantity_required"]) * ratio * _safe_float(l["unit_cost"]),
                l["warehouse_id"], l["sequence"], l["notes"],
            ))

        # Copy operations (proportional duration)
        cur.execute("SELECT * FROM production_order_operations WHERE order_id=?",
                    (original_order_id,))
        orig_ops = cur.fetchall()
        for o in orig_ops:
            cur.execute("""
                INSERT INTO production_order_operations (
                    order_id, sequence, name, workcenter_id,
                    duration_minutes, actual_duration, cost_per_hour,
                    total_cost, status, notes
                ) VALUES (?,?,?,?,?,0,?,?,?,?)
            """, (
                new_order_id, o["sequence"], o["name"], o["workcenter_id"],
                _safe_float(o["duration_minutes"]) * ratio,
                _safe_float(o["cost_per_hour"]),
                (_safe_float(o["duration_minutes"]) * ratio / 60.0) * _safe_float(o["cost_per_hour"]),
                "pending", o["notes"],
            ))

        conn.commit(); conn.close()
        return new_order_id
    except Exception:
        conn.rollback(); conn.close()
        raise


def split_order(original_order_id, first_qty, company_id=1):
    """
    Splits an order:
      - Original becomes first_qty (updated)
      - Creates new order with (original_qty - first_qty), is_backorder=1
    Returns (original_id, new_id).
    """
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM production_orders WHERE id=?", (original_order_id,))
        orig = cur.fetchone()
        if not orig:
            raise Exception("الأمر غير موجود")
        orig_qty = _safe_float(orig["quantity"])
        if first_qty <= 0 or first_qty >= orig_qty:
            raise Exception(f"الكمية يجب أن تكون بين 0 و {orig_qty}")
        second_qty = orig_qty - first_qty

        # Update original quantity + lines + operations (proportionally)
        ratio1 = first_qty / orig_qty
        cur.execute("UPDATE production_orders SET quantity=? WHERE id=?",
                    (first_qty, original_order_id))
        cur.execute("""
            UPDATE production_order_lines
            SET quantity_required = quantity_required * ?
            WHERE order_id=?
        """, (ratio1, original_order_id))
        cur.execute("""
            UPDATE production_order_operations
            SET duration_minutes = duration_minutes * ?
            WHERE order_id=?
        """, (ratio1, original_order_id))

        conn.commit()
        conn.close()

        # Create the second order (via backorder mechanism)
        new_id = create_backorder(original_order_id, second_qty, company_id)
        return (original_order_id, new_id)
    except Exception:
        try: conn.rollback(); conn.close()
        except Exception: pass
        raise


# ══════════════════════════════════════════════════════════════════
# BackorderDialog
# ══════════════════════════════════════════════════════════════════
class BackorderDialog(tk.Toplevel):
    """Prompt for backorder creation after finishing an order."""
    def __init__(self, parent, company_id, order_id, on_save=None):
        super().__init__(parent)
        self.company_id = company_id
        self.order_id = order_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "إنشاء Backorder", 620, 400)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        # Load order info
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT po.*, i.name AS product_name
            FROM production_orders po
            LEFT JOIN items i ON po.product_id=i.id
            WHERE po.id=?
        """, (order_id,))
        self._order = cur.fetchone()
        conn.close()

        self._build(c)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=20)

        if not self._order:
            tk.Label(f, text="أمر الإنتاج غير موجود", bg=c["bg"],
                     font=("Arial", 12), fg="red").pack(pady=20)
            make_button(f, "إغلاق", self.destroy, "danger", 14).pack(pady=10)
            return

        o = self._order
        orig_qty = _safe_float(o["quantity"])
        produced = _safe_float(o["qty_produced"])
        remaining = max(orig_qty - produced, 0.0)

        tk.Label(f, text=f"أمر: {o['order_no']} — {o['product_name'] or ''}",
                 bg=c["bg"], font=("Arial", 12, "bold"), fg=c["primary"]).pack(pady=(5, 15))

        info_frame = tk.Frame(f, bg=c["bg"])
        info_frame.pack(fill="x", pady=5)
        for label, value in [
            ("الكمية المطلوبة:", _fmt_num(orig_qty)),
            ("الكمية المنتجة:", _fmt_num(produced)),
            ("الكمية المتبقية:", _fmt_num(remaining)),
        ]:
            row = tk.Frame(info_frame, bg=c["bg"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label, bg=c["bg"], font=("Arial", 10)).pack(side="right", padx=10)
            tk.Label(row, text=value, bg=c["bg"], font=("Arial", 10, "bold")).pack(side="right")

        if remaining <= 0.01:
            tk.Label(f, text="لا توجد كمية متبقية — لا يمكن إنشاء backorder",
                     bg=c["bg"], fg="green", font=("Arial", 11)).pack(pady=20)
            make_button(f, "إغلاق", self.destroy, "primary", 14).pack(pady=10)
            return

        tk.Label(f, text=f"هل تريد إنشاء backorder بكمية {_fmt_num(remaining)}؟",
                 bg=c["bg"], font=("Arial", 11), fg="blue").pack(pady=15)

        btn = tk.Frame(f, bg=c["bg"])
        btn.pack(pady=10)
        make_button(btn, "✅ نعم، إنشاء Backorder", self._create, "success", 18).pack(side="right", padx=8)
        make_button(btn, "❌ لا، إغلاق", self.destroy, "danger", 14).pack(side="right", padx=8)

    def _create(self):
        o = self._order
        orig_qty = _safe_float(o["quantity"])
        produced = _safe_float(o["qty_produced"])
        remaining = max(orig_qty - produced, 0.0)
        if remaining <= 0:
            messagebox.showwarning("تنبيه", "لا كمية متبقية", parent=self)
            return
        try:
            new_id = create_backorder(self.order_id, remaining, self.company_id)
            messagebox.showinfo("تم", f"تم إنشاء backorder (ID={new_id})",
                                parent=self)
            if self.on_save:
                self.on_save()
            self.destroy()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════════
# SplitOrderDialog
# ══════════════════════════════════════════════════════════════════
class SplitOrderDialog(tk.Toplevel):
    """Split an order into two."""
    def __init__(self, parent, company_id, order_id, on_save=None):
        super().__init__(parent)
        self.company_id = company_id
        self.order_id = order_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "تقسيم أمر الإنتاج", 620, 450)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        # Load order
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT po.*, i.name AS product_name
            FROM production_orders po
            LEFT JOIN items i ON po.product_id=i.id
            WHERE po.id=?
        """, (order_id,))
        self._order = cur.fetchone()
        conn.close()

        self._build(c)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=20)

        if not self._order:
            tk.Label(f, text="أمر الإنتاج غير موجود", bg=c["bg"],
                     font=("Arial", 12), fg="red").pack(pady=20)
            return

        o = self._order
        orig_qty = _safe_float(o["quantity"])
        if o["status"] in ("completed", "cancelled"):
            tk.Label(f, text=f"لا يمكن تقسيم أمر {o['status']}",
                     bg=c["bg"], fg="red", font=("Arial", 12)).pack(pady=20)
            return

        tk.Label(f, text=f"أمر: {o['order_no']} — {o['product_name'] or ''}",
                 bg=c["bg"], font=("Arial", 12, "bold"), fg=c["primary"]).pack(pady=(5, 15))

        tk.Label(f, text=f"الكمية الأصلية: {_fmt_num(orig_qty)}",
                 bg=c["bg"], font=("Arial", 10)).pack(pady=5)

        tk.Label(f, text="الكمية للجزء الأول:",
                 bg=c["bg"], font=("Arial", 10)).pack(pady=5)
        self.first_qty_var = tk.StringVar(value="{:.0f}".format(orig_qty / 2))
        e = tk.Entry(f, textvariable=self.first_qty_var, width=20, justify="center",
                     font=("Arial", 12))
        e.pack(pady=5)

        self.second_label = tk.Label(f, text="", bg=c["bg"], font=("Arial", 10), fg="blue")
        self.second_label.pack(pady=5)

        self.first_qty_var.trace_add("write", lambda *args: self._update_second_label(orig_qty))

        btn = tk.Frame(f, bg=c["bg"])
        btn.pack(pady=20)
        make_button(btn, "✅ تنفيذ التقسيم", self._split, "success", 18).pack(side="right", padx=8)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 14).pack(side="right", padx=8)

        self._update_second_label(orig_qty)

    def _update_second_label(self, orig_qty):
        try:
            a = _safe_float(self.first_qty_var.get(), 0)
            b = orig_qty - a
            self.second_label.config(text=f"الكمية للجزء الثاني: {_fmt_num(b)}")
        except Exception:
            self.second_label.config(text="")

    def _split(self):
        o = self._order
        orig_qty = _safe_float(o["quantity"])
        first_qty = _safe_float(self.first_qty_var.get(), 0)
        if first_qty <= 0 or first_qty >= orig_qty:
            messagebox.showwarning("تنبيه", f"الكمية يجب أن تكون بين 0 و {orig_qty}", parent=self)
            return
        try:
            orig_id, new_id = split_order(self.order_id, first_qty, self.company_id)
            messagebox.showinfo("تم",
                f"تم التقسيم:\n"
                f"  - الأمر {o['order_no']} → {_fmt_num(first_qty)}\n"
                f"  - أمر جديد (ID={new_id}) → {_fmt_num(orig_qty - first_qty)}",
                parent=self)
            if self.on_save:
                self.on_save()
            self.destroy()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════════
# BackordersTab
# ══════════════════════════════════════════════════════════════════
class BackordersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="🔄 Backorders",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(side="right")
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        cols = ("ID", "رقم الأمر", "التاريخ", "المنتج", "الكمية",
                "الحالة", "الأمر الأصلي")
        widths = [50, 130, 100, 220, 80, 100, 130]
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
                SELECT po.id, po.order_no, po.order_date, po.quantity,
                       po.status, po.parent_order_id,
                       i.code AS product_code, i.name AS product_name,
                       parent.order_no AS parent_no
                FROM production_orders po
                LEFT JOIN items i ON po.product_id=i.id
                LEFT JOIN production_orders parent ON po.parent_order_id=parent.id
                WHERE po.company_id=? AND po.is_deleted=0 AND po.is_backorder=1
                ORDER BY po.id DESC
            """, (self.company_id,))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent); return
        for r in rows:
            product_label = "{} - {}".format(r["product_code"] or "", r["product_name"] or "")
            status_map = {
                "draft": "مسودة", "confirmed": "مؤكد",
                "in_progress": "قيد التنفيذ", "completed": "مكتمل",
                "cancelled": "ملغى",
            }
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["order_no"] or "", r["order_date"] or "",
                product_label, _fmt_num(r["quantity"]),
                status_map.get(r["status"], r["status"]),
                r["parent_no"] or "-",
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} backorder")


__all__ = [
    "create_backorder", "split_order",
    "BackorderDialog", "SplitOrderDialog", "BackordersTab",
]
