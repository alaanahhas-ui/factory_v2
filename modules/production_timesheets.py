# -*- coding: utf-8 -*-
"""
Factory v3 — Production Timesheets (Odoo 17 Style)
====================================================
Version: 2.3 (2026-11-14)
Features:
  - Bidirectional sync (start/end/hours) from v2.2
  - Overnight shifts support
  - TimesheetsListDialog (view/edit/delete)
  - Edit mode with JE reversal
  - Delete with JE reversal
"""
import tkinter as tk
import traceback
from datetime import datetime, timedelta
from tkinter import ttk, messagebox

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, setup_dynamic_window


# ═══════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════
def _f(v, default=0.0):
    try:
        return float(v or default)
    except (ValueError, TypeError):
        return default


def _cg(c, key, fallback):
    try:
        return c.get(key, fallback)
    except Exception:
        return fallback


def _parse_hhmm(s):
    try:
        parts = str(s).strip().split(":")
        if len(parts) < 2:
            return None
        h = int(parts[0])
        m = int(parts[1])
        if not (0 <= h < 24 and 0 <= m < 60):
            return None
        return (h, m)
    except Exception:
        return None


def _reverse_je_inline(cur, conn, je_id, company_id, reason="عكس timesheet"):
    """Reverse a JE within the existing transaction. Returns rev_id or None."""
    if not je_id:
        return None
    cur.execute("SELECT * FROM journal_entries WHERE id=?", (je_id,))
    entry = cur.fetchone()
    if not entry or entry["status"] != "posted":
        return None

    cur.execute("SELECT * FROM journal_lines WHERE entry_id=?", (je_id,))
    original_lines = cur.fetchall()

    rev_lines = []
    for l in original_lines:
        rev_lines.append({
            "account_id": l["account_id"],
            "partner_id": l["partner_id"],
            "debit": _f(l["credit"]),
            "credit": _f(l["debit"]),
            "description": f"عكس: {l['description'] or ''}",
        })

    from core.accounting_engine import post_entry
    rev_id = post_entry(
        company_id=company_id,
        description=f"عكس {entry['entry_no']}",
        lines=rev_lines,
        source_type="reversal",
        source_id=je_id,
        entry_date=datetime.now().strftime("%Y-%m-%d"),
        conn=conn,
    )

    cur.execute("""
        UPDATE journal_entries
        SET status='reversed', reversed_entry_id=?, reversal_reason=?
        WHERE id=?
    """, (rev_id, reason, je_id))

    return rev_id


def _reverse_and_delete_timesheet(cur, conn, ts_id, company_id):
    """
    Reverse JE + soft-delete timesheet + delete productivity + subtract costs.
    Returns dict with old data (for logging).
    """
    cur.execute("SELECT * FROM work_order_timesheets WHERE id=?", (ts_id,))
    ts = cur.fetchone()
    if not ts:
        raise Exception(f"Timesheet #{ts_id} not found")

    # Get operation info (before deletion)
    cur.execute("""
        SELECT poo.*, po.id AS po_id,
               po.labor_cost AS po_labor,
               po.overhead_cost AS po_overhead,
               po.material_cost AS po_material,
               wc.overhead_percent AS wc_overhead_pct
        FROM production_order_operations poo
        JOIN production_orders po ON poo.order_id = po.id
        LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id
        WHERE poo.id = ?
    """, (ts["operation_id"],))
    op = cur.fetchone()
    if not op:
        raise Exception("Operation not found")

    # 1. Reverse JE
    if ts["journal_entry_id"]:
        _reverse_je_inline(cur, conn, ts["journal_entry_id"], company_id)

    # 2. Delete productivity log (match by operation+employee+date_start)
    if ts["date_start"]:
        cur.execute("""
            DELETE FROM mrp_workcenter_productivity
            WHERE operation_id=? AND employee_id=? AND date_start=?
        """, (ts["operation_id"], ts["employee_id"], ts["date_start"]))
    else:
        cur.execute("""
            DELETE FROM mrp_workcenter_productivity
            WHERE operation_id=? AND employee_id=?
            ORDER BY id DESC LIMIT 1
        """, (ts["operation_id"], ts["employee_id"]))

    # 3. Subtract from operation actual_duration + costs
    old_hours = _f(ts["duration_hours"])
    old_cost = _f(ts["total_cost"])
    overhead_pct = _f(op["wc_overhead_pct"])
    old_overhead = old_cost * (overhead_pct / 100.0)

    new_dur = max(0.0, _f(op["actual_duration"]) - old_hours)
    cur.execute("""
        UPDATE production_order_operations
        SET actual_duration = ?,
            cost_labor = MAX(0, COALESCE(cost_labor, 0) - ?),
            cost_overhead = MAX(0, COALESCE(cost_overhead, 0) - ?)
        WHERE id = ?
    """, (new_dur, old_cost, old_overhead, ts["operation_id"]))

    # 4. Subtract from production order costs
    new_labor = max(0.0, _f(op["po_labor"]) - old_cost)
    new_overhead = max(0.0, _f(op["po_overhead"]) - old_overhead)
    new_total = _f(op["po_material"]) + new_labor + new_overhead
    cur.execute("""
        UPDATE production_orders
        SET labor_cost=?, overhead_cost=?, total_cost=?
        WHERE id=?
    """, (new_labor, new_overhead, new_total, op["po_id"]))

    # 5. Soft-delete timesheet record
    cur.execute("""
        UPDATE work_order_timesheets
        SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (ts_id,))

    return {"hours": old_hours, "cost": old_cost}


# ═══════════════════════════════════════════════════════════
# TIMESHEET DIALOG (Add / Edit)
# ═══════════════════════════════════════════════════════════
class TimesheetDialog(tk.Toplevel):
    def __init__(self, parent, company_id, operation_id, on_save, timesheet_id=None):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.operation_id = operation_id
        self.on_save = on_save
        self.timesheet_id = timesheet_id
        self._syncing = False

        is_edit = timesheet_id is not None
        title = "تعديل تسجيل وقت" if is_edit else "تسجيل وقت العمل (Timesheet)"

        c = get_colors()
        setup_dynamic_window(self, title, 520, 760)
        self.configure(bg=_cg(c, "bg", "#f4f6f9"))
        self.transient(parent)
        self.grab_set()

        self._emp_map = {}
        self._op_data = None

        try:
            self._load_operation()
            self._load_employees()
        except Exception as e:
            print(f"[Timesheet] init error: {e}")
            traceback.print_exc()

        try:
            self._build(c)
            if is_edit:
                self._load_timesheet(timesheet_id)
        except Exception as e:
            print(f"[Timesheet] build/load FAILED: {e}")
            traceback.print_exc()
            messagebox.showerror("خطأ", f"تعذر تحميل الشاشة:\n{e}", parent=self)

    def _load_operation(self):
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("""
                SELECT poo.*, po.id AS po_id, po.order_no,
                       po.material_cost AS po_material_cost,
                       po.labor_cost AS po_labor_cost,
                       po.overhead_cost AS po_overhead_cost,
                       wc.name AS wc_name,
                       wc.overhead_percent AS wc_overhead_pct
                FROM production_order_operations poo
                JOIN production_orders po ON poo.order_id = po.id
                LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id
                WHERE poo.id = ?
            """, (self.operation_id,))
            row = cur.fetchone()
            self._op_data = dict(row) if row else None
        finally:
            conn.close()

    def _load_employees(self):
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("""
                SELECT id, name, basic_salary FROM employees
                WHERE company_id=? AND is_deleted=0 AND is_active=1
                ORDER BY name
            """, (self.company_id,))
            for r in cur.fetchall():
                hourly = _f(r["basic_salary"]) / 240.0
                self._emp_map[r["name"]] = {"id": r["id"], "rate": hourly}
        finally:
            conn.close()

    def _load_timesheet(self, ts_id):
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("SELECT * FROM work_order_timesheets WHERE id=?", (ts_id,))
            ts = cur.fetchone()
            if not ts:
                messagebox.showerror("خطأ", "التسجيل غير موجود", parent=self)
                self.destroy()
                return

            for name, info in self._emp_map.items():
                if info["id"] == ts["employee_id"]:
                    self.emp_var.set(name)
                    break
            self.rate_var.set(f"{_f(ts['hourly_rate']):.2f}")
            self.date_var.set(ts["work_date"] or "")

            if ts["date_start"]:
                try:
                    dt = datetime.strptime(ts["date_start"], "%Y-%m-%d %H:%M:%S")
                    self.start_var.set(dt.strftime("%H:%M"))
                except Exception: pass
            if ts["date_end"]:
                try:
                    dt = datetime.strptime(ts["date_end"], "%Y-%m-%d %H:%M:%S")
                    self.end_var.set(dt.strftime("%H:%M"))
                except Exception: pass

            self.hours_var.set(f"{_f(ts['duration_hours']):.2f}")
            self.notes_text.insert("1.0", ts["notes"] or "")
            self._calc_total()
        finally:
            conn.close()

    def _build(self, c):
        bg = _cg(c, "bg", "#f4f6f9")
        primary = _cg(c, "primary", "#1f4e79")
        border = _cg(c, "border", "#E0E0E0")
        success = _cg(c, "success", "#2ecc71")

        f = tk.Frame(self, bg=bg); f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0
        op = self._op_data or {}

        for label, val in [
            ("العملية:", op.get("name") or "-"),
            ("أمر الإنتاج:", op.get("order_no") or "-"),
            ("خط الإنتاج:", op.get("wc_name") or "-"),
        ]:
            tk.Label(f, text=label, bg=bg, font=("Arial", 10, "bold")).grid(
                row=r, column=0, sticky="e", padx=5, pady=4)
            tk.Label(f, text=val, bg=bg, fg=primary).grid(
                row=r, column=1, sticky="w", padx=5, pady=4)
            r += 1

        dur_plan = _f(op.get("duration_minutes"))
        dur_act = _f(op.get("actual_duration"))
        tk.Label(f, text="المدة المخططة/الفعلية:", bg=bg).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        tk.Label(f, text=f"{dur_plan:.0f} دقيقة (فعلي: {dur_act:.1f})",
                 bg=bg, fg="#1565C0").grid(row=r, column=1, sticky="w", padx=5, pady=4)
        r += 1

        tk.Frame(f, bg=border, height=1).grid(row=r, column=0, columnspan=2, sticky="we", pady=10)
        r += 1

        # Employee
        tk.Label(f, text="الموظف *:", bg=bg, font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.emp_var = tk.StringVar()
        self.emp_combo = ttk.Combobox(
            f, textvariable=self.emp_var, values=list(self._emp_map.keys()),
            state="readonly", width=32)
        self.emp_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        self.emp_combo.bind("<<ComboboxSelected>>", self._on_emp_change)
        r += 1

        # Date
        tk.Label(f, text="تاريخ العمل *:", bg=bg).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=32).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Start / End
        now = datetime.now()
        tk.Label(f, text="وقت البدء:", bg=bg).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.start_var = tk.StringVar(value=now.strftime("%H:%M"))
        tk.Entry(f, textvariable=self.start_var, width=32).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        self.start_var.trace_add("write", lambda *a: self._on_start_change())
        r += 1

        tk.Label(f, text="وقت الانتهاء:", bg=bg).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.end_var = tk.StringVar(value=(now + timedelta(hours=1)).strftime("%H:%M"))
        tk.Entry(f, textvariable=self.end_var, width=32).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        self.end_var.trace_add("write", lambda *a: self._on_end_change())
        r += 1

        # Hours
        tk.Label(f, text="عدد الساعات *:", bg=bg, font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.hours_var = tk.StringVar(value="1.00")
        tk.Entry(f, textvariable=self.hours_var, width=32).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        self.hours_var.trace_add("write", lambda *a: self._on_hours_change())
        r += 1

        # Rate
        tk.Label(f, text="أجر الساعة:", bg=bg).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.rate_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.rate_var, width=32, state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Total
        tk.Label(f, text="إجمالي التكلفة:", bg=bg, font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.total_lbl = tk.Label(f, text="0.00", bg=bg, fg=success,
                                  font=("Arial", 12, "bold"))
        self.total_lbl.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Notes
        tk.Label(f, text="ملاحظات:", bg=bg).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=32, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # Buttons
        btn = tk.Frame(f, bg=bg); btn.grid(row=r, column=0, columnspan=2, pady=20)
        save_text = "💾 تحديث" if self.timesheet_id else "💾 حفظ الوقت"
        make_button(btn, save_text, self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _on_start_change(self):
        if self._syncing: return
        self._sync_end_from_hours()

    def _on_end_change(self):
        if self._syncing: return
        self._sync_hours_from_times()

    def _on_hours_change(self):
        if self._syncing: return
        self._sync_end_from_hours()
        self._calc_total()

    def _sync_hours_from_times(self):
        if self._syncing: return
        self._syncing = True
        try:
            s = _parse_hhmm(self.start_var.get())
            e = _parse_hhmm(self.end_var.get())
            if not s or not e: return
            diff = (e[0]*60+e[1]) - (s[0]*60+s[1])
            if diff < 0: diff += 24*60
            self.hours_var.set(f"{diff/60.0:.2f}")
            self._calc_total()
        finally:
            self._syncing = False

    def _sync_end_from_hours(self):
        if self._syncing: return
        self._syncing = True
        try:
            s = _parse_hhmm(self.start_var.get())
            if not s: return
            hours = _f(self.hours_var.get())
            if hours < 0: return
            total = (s[0]*60+s[1] + int(round(hours*60))) % (24*60)
            self.end_var.set(f"{total//60:02d}:{total%60:02d}")
        finally:
            self._syncing = False

    def _on_emp_change(self, event=None):
        name = self.emp_var.get()
        if name in self._emp_map:
            self.rate_var.set(f"{self._emp_map[name]['rate']:.2f}")
            self._calc_total()

    def _calc_total(self):
        hours = _f(self.hours_var.get())
        rate = _f(self.rate_var.get())
        self.total_lbl.config(text=f"{hours * rate:,.2f}")

    def _save(self):
        name = self.emp_var.get()
        if not name or name not in self._emp_map:
            return messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)

        s = _parse_hhmm(self.start_var.get())
        e = _parse_hhmm(self.end_var.get())
        if not s: return messagebox.showwarning("تنبيه", "صيغة وقت البدء غير صحيحة (HH:MM)", parent=self)
        if not e: return messagebox.showwarning("تنبيه", "صيغة وقت الانتهاء غير صحيحة (HH:MM)", parent=self)

        diff = (e[0]*60+e[1]) - (s[0]*60+s[1])
        if diff < 0: diff += 24*60
        hours = diff / 60.0

        if hours <= 0:
            return messagebox.showwarning("تنبيه",
                "الوقت المسجل صفر.\nعدّل وقت البدء أو الانتهاء", parent=self)

        self._syncing = True
        try:
            self.hours_var.set(f"{hours:.2f}")
        finally:
            self._syncing = False
        self._calc_total()

        rate = _f(self.rate_var.get())
        emp_id = self._emp_map[name]["id"]
        total_cost = hours * rate
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn(); cur = conn.cursor()
        try:
            # Get operation info (fresh)
            cur.execute("""
                SELECT poo.*, po.id AS po_id, po.order_no,
                       po.material_cost AS po_material_cost,
                       po.labor_cost AS po_labor_cost,
                       po.overhead_cost AS po_overhead_cost,
                       wc.overhead_percent AS wc_overhead_pct
                FROM production_order_operations poo
                JOIN production_orders po ON poo.order_id = po.id
                LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id
                WHERE poo.id = ?
            """, (self.operation_id,))
            op = cur.fetchone()
            if not op:
                return messagebox.showerror("خطأ", "العملية غير موجودة", parent=self)

            date_str = self.date_var.get()
            start_str = f"{date_str} {s[0]:02d}:{s[1]:02d}:00"
            end_str = f"{date_str} {e[0]:02d}:{e[1]:02d}:00"

            # ─── If EDITING: reverse and soft-delete old FIRST ───
            if self.timesheet_id:
                try:
                    _reverse_and_delete_timesheet(cur, conn, self.timesheet_id, self.company_id)
                except Exception as e:
                    conn.rollback()
                    return messagebox.showerror("خطأ", f"فشل عكس القيد القديم:\n{e}", parent=self)

                # Refresh op data (costs were subtracted)
                cur.execute("""
                    SELECT poo.*, po.id AS po_id, po.order_no,
                           po.material_cost AS po_material_cost,
                           po.labor_cost AS po_labor_cost,
                           po.overhead_cost AS po_overhead_cost,
                           wc.overhead_percent AS wc_overhead_pct
                    FROM production_order_operations poo
                    JOIN production_orders po ON poo.order_id = po.id
                    LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id
                    WHERE poo.id = ?
                """, (self.operation_id,))
                op = cur.fetchone()

            # ─── Insert new timesheet ───
            cur.execute("""
                INSERT INTO work_order_timesheets
                (company_id, operation_id, employee_id, work_date,
                 duration_hours, hourly_rate, total_cost, notes,
                 date_start, date_end, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')
            """, (self.company_id, self.operation_id, emp_id, date_str,
                  hours, rate, total_cost, notes, start_str, end_str))
            ts_id = cur.lastrowid

            # ─── Productivity log ───
            cur.execute("""
                INSERT INTO mrp_workcenter_productivity
                (company_id, workcenter_id, workorder_id, operation_id,
                 employee_id, date_start, date_end, duration, duration_unit,
                 description, productivity_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'minutes', ?, 'productive')
            """, (self.company_id, op["workcenter_id"], self.operation_id,
                  self.operation_id, emp_id, start_str, end_str,
                  hours * 60.0, notes or ""))

            # ─── Update operation ───
            new_dur = _f(op["actual_duration"]) + hours
            cur.execute("""
                UPDATE production_order_operations
                SET actual_duration = ?,
                    actual_start = COALESCE(actual_start, ?),
                    actual_end = ?,
                    status = 'done'
                WHERE id = ?
            """, (new_dur, start_str, end_str, self.operation_id))

            # ─── Overhead ───
            overhead_pct = _f(op["wc_overhead_pct"])
            overhead_cost = total_cost * (overhead_pct / 100.0)

            # ─── Journal entry ───
            from core.accounting_engine import post_entry, get_mapping
            wip_acc = get_mapping("wip_account", self.company_id)
            labor_acc = get_mapping("labor_cost_account", self.company_id) \
                        or get_mapping("salaries_account", self.company_id)

            entry_id = None
            je_error = None
            if wip_acc and labor_acc:
                try:
                    je_lines = [
                        {"account_id": wip_acc, "debit": total_cost, "credit": 0,
                         "description": f"عمالة إنتاج - {op['order_no']} - {op['name']}"},
                        {"account_id": labor_acc, "debit": 0, "credit": total_cost,
                         "description": f"تكلفة عمالة مباشرة - {op['order_no']}"},
                    ]
                    if overhead_cost > 0.01:
                        oh_acc = get_mapping("overhead_account", self.company_id)
                        if oh_acc:
                            je_lines.append({"account_id": wip_acc, "debit": overhead_cost, "credit": 0,
                                             "description": f"Overhead - {op['order_no']}"})
                            je_lines.append({"account_id": oh_acc, "debit": 0, "credit": overhead_cost,
                                             "description": f"تكاليف غير مباشرة - {op['order_no']}"})

                    entry_id = post_entry(
                        company_id=self.company_id,
                        description=f"عمالة إنتاج {op['order_no']} - {hours:.2f} ساعة",
                        lines=je_lines,
                        source_type="timesheet",
                        source_id=ts_id,
                        entry_date=date_str,
                        conn=conn,
                    )
                    cur.execute("""
                        UPDATE work_order_timesheets SET journal_entry_id=?, status='posted'
                        WHERE id=?
                    """, (entry_id, ts_id))
                except Exception as e:
                    je_error = str(e)
                    print(f"[Timesheet] JE failed: {e}")
                    traceback.print_exc()
            else:
                je_error = "WIP/Labor accounts not mapped"

            # ─── Update order costs ───
            new_labor = _f(op["po_labor_cost"]) + total_cost
            new_overhead = _f(op["po_overhead_cost"]) + overhead_cost
            new_total = _f(op["po_material_cost"]) + new_labor + new_overhead
            cur.execute("""
                UPDATE production_orders
                SET labor_cost=?, overhead_cost=?, total_cost=?
                WHERE id=?
            """, (new_labor, new_overhead, new_total, op["po_id"]))

            # ─── Update operation costs ───
            cur.execute("""
                UPDATE production_order_operations
                SET cost_labor = COALESCE(cost_labor, 0) + ?,
                    cost_overhead = COALESCE(cost_overhead, 0) + ?
                WHERE id = ?
            """, (total_cost, overhead_cost, self.operation_id))

            conn.commit()

            action = "تحديث" if self.timesheet_id else "تسجيل"
            msg = (f"✅ تم {action} الوقت بنجاح\n\n"
                   f"الموظف: {name}\n"
                   f"من {s[0]:02d}:{s[1]:02d} إلى {e[0]:02d}:{e[1]:02d}\n"
                   f"عدد الساعات: {hours:.2f}\n"
                   f"أجر الساعة: {rate:,.2f}\n"
                   f"التكلفة: {total_cost:,.2f}")
            if entry_id:
                msg += f"\nقيد محاسبي: #{entry_id}"
            if je_error:
                msg += f"\n⚠️ القيد لم يُنشأ: {je_error}"

            messagebox.showinfo("تم", msg, parent=self)
            self.destroy()
            self.on_save()

        except Exception as e:
            conn.rollback()
            traceback.print_exc()
            messagebox.showerror("خطأ", f"فشل حفظ الوقت:\n{e}", parent=self)
        finally:
            conn.close()


# ═══════════════════════════════════════════════════════════
# TIMESHEETS LIST DIALOG (View / Edit / Delete)
# ═══════════════════════════════════════════════════════════
class TimesheetsListDialog(tk.Toplevel):
    def __init__(self, parent, company_id, operation_id, on_save):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.operation_id = operation_id
        self.on_save = on_save

        c = get_colors()
        bg = _cg(c, "bg", "#f4f6f9")
        primary = _cg(c, "primary", "#1f4e79")

        setup_dynamic_window(self, "قائمة تسجيلات الوقت", 950, 620)
        self.configure(bg=bg)
        self.transient(parent)
        self.grab_set()

        # Header info
        self._op_data = self._load_operation()
        hdr = tk.Frame(self, bg=bg); hdr.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(hdr, text="العملية:", bg=bg, font=("Arial", 10, "bold")).pack(side="right", padx=5)
        tk.Label(hdr, text=(self._op_data or {}).get("name") or "-",
                 bg=bg, fg=primary, font=("Arial", 10, "bold")).pack(side="right", padx=5)
        tk.Label(hdr, text="| أمر الإنتاج:", bg=bg).pack(side="right", padx=5)
        tk.Label(hdr, text=(self._op_data or {}).get("order_no") or "-", bg=bg).pack(side="right", padx=5)

        # Toolbar
        tb = tk.Frame(self, bg=bg); tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "➕ إضافة", self._add, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        # Tree
        tf = tk.Frame(self, bg=bg); tf.pack(fill="both", expand=True, padx=15, pady=5)
        cols = ("#", "التاريخ", "الموظف", "من", "إلى", "الساعات", "الأجر", "التكلفة", "القيد", "الحالة")
        widths = [40, 100, 150, 70, 70, 80, 80, 100, 80, 80]
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", height=15)
        for c_, w_ in zip(cols, widths):
            self.tree.heading(c_, text=c_)
            self.tree.column(c_, width=w_, anchor="center")
        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())

        # Summary
        self.summary_lbl = tk.Label(self, text="", bg=bg, fg=primary,
                                    font=("Arial", 11, "bold"))
        self.summary_lbl.pack(fill="x", padx=15, pady=8)

        # Close button
        bottom = tk.Frame(self, bg=bg); bottom.pack(fill="x", pady=10)
        make_button(bottom, "✖️ إغلاق", self.destroy, "danger", 12).pack(side="right", padx=15)

        self._refresh()

    def _load_operation(self):
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("""
                SELECT poo.name, po.order_no
                FROM production_order_operations poo
                JOIN production_orders po ON poo.order_id = po.id
                WHERE poo.id = ?
            """, (self.operation_id,))
            r = cur.fetchone()
            return dict(r) if r else None
        finally:
            conn.close()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("""
                SELECT wot.*, e.name AS emp_name
                FROM work_order_timesheets wot
                LEFT JOIN employees e ON wot.employee_id = e.id
                WHERE wot.operation_id = ? AND COALESCE(wot.is_deleted, 0) = 0
                ORDER BY wot.work_date DESC, wot.id DESC
            """, (self.operation_id,))
            rows = cur.fetchall()
        finally:
            conn.close()

        total_hours = 0.0
        total_cost = 0.0
        for i, ts in enumerate(rows, 1):
            total_hours += _f(ts["duration_hours"])
            total_cost += _f(ts["total_cost"])

            start_t = (ts["date_start"] or "")[11:16] or "-"
            end_t = (ts["date_end"] or "")[11:16] or "-"
            je_txt = f"#{ts['journal_entry_id']}" if ts["journal_entry_id"] else "-"

            self.tree.insert("", "end", iid=str(ts["id"]), values=(
                i, ts["work_date"] or "-", ts["emp_name"] or "-",
                start_t, end_t,
                f"{_f(ts['duration_hours']):.2f}",
                f"{_f(ts['hourly_rate']):,.2f}",
                f"{_f(ts['total_cost']):,.2f}",
                je_txt, ts["status"] or "draft",
            ))

        self.summary_lbl.config(
            text=f"📊 الإجمالي: {len(rows)} تسجيل | "
                 f"مجموع الساعات: {total_hours:.2f} | "
                 f"مجموع التكلفة: {total_cost:,.2f}")

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        TimesheetDialog(self, self.company_id, self.operation_id, self._after_change)

    def _edit(self):
        ts_id = self._sel()
        if not ts_id:
            return messagebox.showinfo("تنبيه", "اختر تسجيلاً أولاً", parent=self)
        TimesheetDialog(self, self.company_id, self.operation_id,
                        self._after_change, timesheet_id=ts_id)

    def _delete(self):
        ts_id = self._sel()
        if not ts_id:
            return messagebox.showinfo("تنبيه", "اختر تسجيلاً أولاً", parent=self)
        if not messagebox.askyesno(
            "تأكيد الحذف",
            "سيتم:\n"
            "  • عكس القيد المحاسبي\n"
            "  • خصم الساعات من المدة الفعلية\n"
            "  • خصم التكلفة من أمر الإنتاج\n\n"
            "متابعة؟",
            parent=self):
            return

        conn = get_conn(); cur = conn.cursor()
        try:
            _reverse_and_delete_timesheet(cur, conn, ts_id, self.company_id)
            conn.commit()
            messagebox.showinfo("تم", "تم حذف التسجيل وعكس القيد", parent=self)
            self._refresh()
            self._notify_parent()
        except Exception as e:
            conn.rollback()
            import traceback; traceback.print_exc()
            messagebox.showerror("خطأ", f"فشل الحذف:\n{e}", parent=self)
        finally:
            conn.close()

    def _after_change(self):
        self._refresh()
        self._notify_parent()

    def _notify_parent(self):
        try:
            if self.on_save:
                self.on_save()
        except Exception:
            pass
