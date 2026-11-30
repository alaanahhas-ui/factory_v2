# -*- coding: utf-8 -*-
"""
Factory v3 - Work Orders (Odoo 17-style)
=========================================
Provides:
  - WorkOrdersTab      : browse all Work Orders across orders
  - WorkOrderDialog    : edit a Work Order (dates, employee, state)
  - State transitions  : start / pause / finish / cancel

Backbone: production_order_operations (each row = one Work Order)
Columns used: id, order_id, sequence, name, workcenter_id,
    duration_minutes, actual_duration, cost_per_hour, status,
    actual_start, actual_end, employee_id, workorder_no,
    date_start_planned, date_end_planned, state

Author: Factory v3 Team
Version: 1.0
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window


STATE_LABELS = {
    "pending": "معلّق",
    "ready": "جاهز",
    "progress": "قيد التنفيذ",
    "done": "منتهي",
    "cancelled": "ملغى",
}

STATE_COLORS = {
    "pending": "#9E9E9E",
    "ready": "#2196F3",
    "progress": "#FF9800",
    "done": "#4CAF50",
    "cancelled": "#F44336",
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


# ══════════════════════════════════════════════════════════════════
# State transitions
# ══════════════════════════════════════════════════════════════════
def start_workorder(wo_id, employee_id=None):
    """Set state=progress, actual_start=now (if not set)."""
    conn = get_conn(); cur = conn.cursor()
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("""
            UPDATE production_order_operations
            SET state='progress', status='in_progress',
                actual_start = COALESCE(actual_start, ?),
                employee_id = COALESCE(?, employee_id),
                updated_at = CURRENT_TIMESTAMP
            WHERE id=?
        """, (now, employee_id, wo_id))
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally:
        conn.close()


def pause_workorder(wo_id):
    """Set state=pending (keep actual_start)."""
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE production_order_operations
            SET state='pending', status='pending',
                updated_at = CURRENT_TIMESTAMP
            WHERE id=?
        """, (wo_id,))
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally:
        conn.close()


def finish_workorder(wo_id, actual_duration=None):
    """Set state=done, actual_end=now, compute actual_duration if not provided."""
    conn = get_conn(); cur = conn.cursor()
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("""
            SELECT actual_start, duration_minutes FROM production_order_operations
            WHERE id=?
        """, (wo_id,))
        row = cur.fetchone()
        dur = _safe_float(actual_duration, 0.0)
        if dur <= 0 and row and row["actual_start"]:
            try:
                s = datetime.strptime(row["actual_start"][:19], "%Y-%m-%d %H:%M:%S")
                e = datetime.strptime(now[:19], "%Y-%m-%d %H:%M:%S")
                dur = (e - s).total_seconds() / 60.0
            except Exception:
                dur = _safe_float(row["duration_minutes"], 0.0)
        cur.execute("""
            UPDATE production_order_operations
            SET state='done', status='done',
                actual_end=?,
                actual_duration=COALESCE(NULLIF(?, 0), actual_duration),
                updated_at = CURRENT_TIMESTAMP
            WHERE id=?
        """, (now, dur, wo_id))
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally:
        conn.close()


def cancel_workorder(wo_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE production_order_operations
            SET state='cancelled', status='cancelled',
                updated_at = CURRENT_TIMESTAMP
            WHERE id=?
        """, (wo_id,))
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════
# WorkOrderDialog
# ══════════════════════════════════════════════════════════════════
class WorkOrderDialog(tk.Toplevel):
    def __init__(self, parent, company_id, wo_id, on_save=None):
        super().__init__(parent)
        self.company_id = company_id
        self.wo_id = wo_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "تعديل Work Order", 700, 560)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        self._build(c)
        self._load(wo_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="رقم WO:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.wo_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.wo_no_var, width=30, state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الأمر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.order_var = tk.StringVar()
        tk.Entry(f, textvariable=self.order_var, width=30, state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="العملية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.state_var = tk.StringVar(value="pending")
        ttk.Combobox(f, textvariable=self.state_var, values=list(STATE_LABELS.keys()),
                     state="readonly", width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الفني:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self._emp_map = self._load_employees()
        self.employee_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.employee_var, values=[""] + list(self._emp_map.keys()),
                     state="readonly", width=30).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="بداية مخططة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.start_planned_var = tk.StringVar()
        tk.Entry(f, textvariable=self.start_planned_var, width=25).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="نهاية مخططة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.end_planned_var = tk.StringVar()
        tk.Entry(f, textvariable=self.end_planned_var, width=25).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المدة المخططة (د):", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.dur_planned_var = tk.StringVar()
        tk.Entry(f, textvariable=self.dur_planned_var, width=15).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المدة الفعلية (د):", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.dur_actual_var = tk.StringVar()
        tk.Entry(f, textvariable=self.dur_actual_var, width=15).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=45, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

    def _load_employees(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, name FROM employees WHERE company_id=? AND COALESCE(is_deleted,0)=0 ORDER BY name",
                        (self.company_id,))
            rows = {r["name"]: r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load(self, wid):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT poo.*, po.order_no, wc.name AS wc_name
                FROM production_order_operations poo
                LEFT JOIN production_orders po ON poo.order_id = po.id
                LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id
                WHERE poo.id=?
            """, (wid,))
            r = cur.fetchone(); conn.close()
            if not r: return
            self.wo_no_var.set(r["workorder_no"] or "")
            self.order_var.set(r["order_no"] or "")
            self.name_var.set(r["name"] or "")
            self.state_var.set(r["state"] or "pending")
            if r["employee_id"]:
                for name, eid in self._emp_map.items():
                    if eid == r["employee_id"]:
                        self.employee_var.set(name); break
            self.start_planned_var.set(r["date_start_planned"] or "")
            self.end_planned_var.set(r["date_end_planned"] or "")
            self.dur_planned_var.set(str(r["duration_minutes"] or 0))
            self.dur_actual_var.set(str(r["actual_duration"] or 0))
            if r["notes"]:
                self.notes_text.insert("1.0", r["notes"])
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self)

    def _save(self):
        emp_id = self._emp_map.get(self.employee_var.get())
        state = self.state_var.get()
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                UPDATE production_order_operations SET
                    name=?, state=?, employee_id=?,
                    date_start_planned=?, date_end_planned=?,
                    duration_minutes=?, actual_duration=?,
                    notes=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (
                self.name_var.get().strip(),
                state,
                emp_id,
                self.start_planned_var.get() or None,
                self.end_planned_var.get() or None,
                _safe_float(self.dur_planned_var.get(), 0),
                _safe_float(self.dur_actual_var.get(), 0),
                self.notes_text.get("1.0", "end").strip() or None,
                self.wo_id,
            ))
            conn.commit(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر الحفظ: {e}", parent=self); return
        messagebox.showinfo("تم", "تم الحفظ", parent=self)
        try:
            if self.on_save: self.on_save()
        except Exception: pass
        self.destroy()


# ══════════════════════════════════════════════════════════════════
# WorkOrdersTab
# ══════════════════════════════════════════════════════════════════
class WorkOrdersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="🛠️ Work Orders", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).pack(side="right")

        tb = tk.Frame(self.parent, bg=c["bg"])
        tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "▶️ بدء", self._start, "success", 14).pack(side="right", padx=3)
        make_button(tb, "⏸️ إيقاف", self._pause, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🏁 إنهاء", self._finish, "primary", 12).pack(side="right", padx=3)
        make_button(tb, "❌ إلغاء", self._cancel, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        # Filter
        filter_frame = tk.Frame(self.parent, bg=c["bg"])
        filter_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(filter_frame, text="الحالة:", bg=c["bg"]).pack(side="right", padx=5)
        self.filter_var = tk.StringVar(value="all")
        for key, label in [("all", "الكل")] + list(STATE_LABELS.items()):
            tk.Radiobutton(filter_frame, text=label, variable=self.filter_var,
                           value=key, bg=c["bg"], command=self._refresh).pack(side="right", padx=3)

        cols = ("ID", "WO#", "الأمر", "العملية", "WC", "الحالة",
                "مخطط", "فعلي", "الفني")
        widths = [50, 150, 100, 200, 100, 90, 70, 70, 150]
        self.tree = make_tree(self.parent, cols, widths, 18)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.tree.bind("<Double-1>", lambda e: self._edit())

        self.status_label = tk.Label(self.parent, text="", bg=c["bg"], font=("Arial", 10))
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)

        self._refresh()

    def _refresh(self):
        if self.tree is None: return
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            state_filter = self.filter_var.get()
            sql = """
                SELECT poo.id, poo.workorder_no, poo.name, poo.state,
                       poo.duration_minutes, poo.actual_duration,
                       poo.employee_id,
                       po.order_no,
                       wc.name AS wc_name,
                       e.name AS employee_name
                FROM production_order_operations poo
                LEFT JOIN production_orders po ON poo.order_id = po.id
                LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id
                LEFT JOIN employees e ON poo.employee_id = e.id
                WHERE po.company_id=? AND po.is_deleted=0
            """
            params = [self.company_id]
            if state_filter != "all":
                sql += " AND COALESCE(poo.state, 'pending')=?"
                params.append(state_filter)
            sql += " ORDER BY poo.id DESC LIMIT 500"
            cur.execute(sql, params)
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self.parent); return

        statuses = {"pending": 0, "ready": 0, "progress": 0, "done": 0, "cancelled": 0}
        for r in rows:
            st = r["state"] or "pending"
            statuses[st] = statuses.get(st, 0) + 1
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["workorder_no"] or "-",
                r["order_no"] or "-", r["name"] or "",
                r["wc_name"] or "-",
                STATE_LABELS.get(st, st),
                _fmt_num(r["duration_minutes"]),
                _fmt_num(r["actual_duration"]),
                r["employee_name"] or "-",
            ))

        self.status_label.config(
            text=f"إجمالي: {len(rows)} | معلق: {statuses.get('pending',0)} | "
                 f"جاهز: {statuses.get('ready',0)} | قيد التنفيذ: {statuses.get('progress',0)} | "
                 f"منتهي: {statuses.get('done',0)} | ملغى: {statuses.get('cancelled',0)}"
        )

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _edit(self):
        wid = self._sel()
        if wid:
            WorkOrderDialog(self.parent, self.company_id, wid, on_save=self._refresh)

    def _start(self):
        wid = self._sel()
        if not wid: return
        try:
            start_workorder(wid)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _pause(self):
        wid = self._sel()
        if not wid: return
        try:
            pause_workorder(wid)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _finish(self):
        wid = self._sel()
        if not wid: return
        try:
            finish_workorder(wid)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _cancel(self):
        wid = self._sel()
        if not wid: return
        if not messagebox.askyesno("تأكيد", "إلغاء Work Order؟", parent=self.parent): return
        try:
            cancel_workorder(wid)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)


__all__ = [
    "WorkOrdersTab",
    "WorkOrderDialog",
    "start_workorder",
    "pause_workorder",
    "finish_workorder",
    "cancel_workorder",
    "STATE_LABELS",
    "STATE_COLORS",
]
