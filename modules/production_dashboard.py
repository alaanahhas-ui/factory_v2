# -*- coding: utf-8 -*-
"""
Factory v3 - Production Dashboard + Gantt (Odoo-style)
=======================================================
Provides:
  - ProductionDashboardTab : 6 KPIs + 2 charts + last 10 orders
  - ProductionGanttTab     : Gantt canvas + legend + tooltip + filter

Author: Factory v3 Team
Version: 1.0
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta, date

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree


STATUS_COLORS = {
    "draft":       "#9E9E9E",
    "confirmed":   "#2196F3",
    "in_progress": "#FF9800",
    "completed":   "#4CAF50",
    "cancelled":   "#F44336",
}

STATUS_LABELS = {
    "draft": "مسودة",
    "confirmed": "مؤكد",
    "in_progress": "قيد التنفيذ",
    "completed": "مكتمل",
    "cancelled": "ملغى",
}


def _fmt_num(n):
    try:
        return "{:,.2f}".format(float(n))
    except Exception:
        return "0.00"


def _fmt_currency(n):
    try:
        return "{:,.0f}".format(float(n))
    except Exception:
        return "0"


# ══════════════════════════════════════════════════════════════════
# ProductionDashboardTab
# ══════════════════════════════════════════════════════════════════
class ProductionDashboardTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent

    def build(self):
        c = get_colors()
        # Header
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="📊 لوحة معلومات الإنتاج",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")).pack(side="right")
        make_button(top, "🔄 تحديث", self._refresh, "primary", 14).pack(side="left", padx=3)

        # KPI row
        self.kpi_frame = tk.Frame(self.parent, bg=c["bg"])
        self.kpi_frame.pack(fill="x", padx=15, pady=10)

        # Charts row
        charts = tk.Frame(self.parent, bg=c["bg"])
        charts.pack(fill="x", padx=15, pady=10)
        self.chart_status_frame = tk.Frame(charts, bg=c["bg"])
        self.chart_status_frame.pack(side="right", expand=True, fill="both", padx=5)
        self.chart_trend_frame = tk.Frame(charts, bg=c["bg"])
        self.chart_trend_frame.pack(side="right", expand=True, fill="both", padx=5)

        # Recent orders table
        recent_frame = tk.Frame(self.parent, bg=c["bg"])
        recent_frame.pack(fill="both", expand=True, padx=15, pady=10)
        tk.Label(recent_frame, text="آخر 10 أوامر إنتاج",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(anchor="e", pady=5)
        cols = ("ID", "رقم الأمر", "التاريخ", "المنتج", "الكمية", "الحالة", "المُنتج")
        widths = [50, 120, 100, 220, 80, 100, 80]
        self.recent_tree = make_tree(recent_frame, cols, widths, 10)
        self.recent_tree.pack(fill="both", expand=True)

        self._refresh()

    def _refresh(self):
        conn = get_conn(); cur = conn.cursor()

        # KPI 1: In progress
        cur.execute("""
            SELECT COUNT(*) AS n FROM production_orders
            WHERE company_id=? AND is_deleted=0 AND status='in_progress'
        """, (self.company_id,))
        in_progress = cur.fetchone()["n"]

        # KPI 2: Completed
        cur.execute("""
            SELECT COUNT(*) AS n FROM production_orders
            WHERE company_id=? AND is_deleted=0 AND status='completed'
        """, (self.company_id,))
        completed = cur.fetchone()["n"]

        # KPI 3: Overdue (planned_end_date < today AND status NOT IN completed, cancelled)
        today = datetime.now().strftime("%Y-%m-%d")
        cur.execute("""
            SELECT COUNT(*) AS n FROM production_orders
            WHERE company_id=? AND is_deleted=0
              AND status IN ('confirmed','in_progress')
              AND planned_end_date IS NOT NULL
              AND planned_end_date < ?
        """, (self.company_id, today))
        overdue = cur.fetchone()["n"]

        # KPI 4: Completed this month
        month_start = datetime.now().strftime("%Y-%m-01")
        cur.execute("""
            SELECT COUNT(*) AS n FROM production_orders
            WHERE company_id=? AND is_deleted=0 AND status='completed'
              AND actual_end_date >= ?
        """, (self.company_id, month_start))
        completed_month = cur.fetchone()["n"]

        # KPI 5: Total cost this month
        cur.execute("""
            SELECT COALESCE(SUM(total_cost),0) AS c FROM production_orders
            WHERE company_id=? AND is_deleted=0
              AND order_date >= ?
        """, (self.company_id, month_start))
        total_cost_month = cur.fetchone()["c"]

        # KPI 6: Avg completion time (days)
        cur.execute("""
            SELECT AVG(julianday(actual_end_date) - julianday(actual_start_date)) AS d
            FROM production_orders
            WHERE company_id=? AND is_deleted=0 AND status='completed'
              AND actual_start_date IS NOT NULL AND actual_end_date IS NOT NULL
        """, (self.company_id,))
        avg_days_row = cur.fetchone()
        avg_days = avg_days_row["d"] if avg_days_row and avg_days_row["d"] else 0

        # Status distribution (for chart)
        cur.execute("""
            SELECT status, COUNT(*) AS n FROM production_orders
            WHERE company_id=? AND is_deleted=0
            GROUP BY status
        """, (self.company_id,))
        status_dist = {r["status"]: r["n"] for r in cur.fetchall()}

        # Weekly trend (last 7 days: created + completed)
        trend_created = {}
        trend_completed = {}
        for i in range(7):
            d = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            cur.execute("""
                SELECT COUNT(*) AS n FROM production_orders
                WHERE company_id=? AND is_deleted=0 AND order_date=?
            """, (self.company_id, d))
            trend_created[d] = cur.fetchone()["n"]
            cur.execute("""
                SELECT COUNT(*) AS n FROM production_orders
                WHERE company_id=? AND is_deleted=0 AND actual_end_date LIKE ?
            """, (self.company_id, d + "%"))
            trend_completed[d] = cur.fetchone()["n"]

        # Recent orders
        cur.execute("""
            SELECT po.id, po.order_no, po.order_date, po.quantity, po.status,
                   po.qty_produced,
                   i.code AS product_code, i.name AS product_name
            FROM production_orders po
            LEFT JOIN items i ON po.product_id=i.id
            WHERE po.company_id=? AND po.is_deleted=0
            ORDER BY po.id DESC LIMIT 10
        """, (self.company_id,))
        recent = cur.fetchall()

        conn.close()

        # Render KPIs
        for w in self.kpi_frame.winfo_children():
            w.destroy()
        self._render_kpi_card("قيد التنفيذ", str(in_progress), "#FF9800", 0)
        self._render_kpi_card("مكتمل", str(completed), "#4CAF50", 1)
        self._render_kpi_card("متأخر", str(overdue), "#F44336", 2)
        self._render_kpi_card("مكتمل هذا الشهر", str(completed_month), "#2196F3", 3)
        self._render_kpi_card("تكلفة الشهر", _fmt_currency(total_cost_month) + " ج.م", "#9C27B0", 4)
        self._render_kpi_card("متوسط الإنجاز", "{:.1f} يوم".format(avg_days), "#607D8B", 5)

        # Render charts
        for w in self.chart_status_frame.winfo_children():
            w.destroy()
        for w in self.chart_trend_frame.winfo_children():
            w.destroy()
        self._draw_status_chart(self.chart_status_frame, status_dist)
        self._draw_trend_chart(self.chart_trend_frame, trend_created, trend_completed)

        # Render recent orders
        for r in self.recent_tree.get_children():
            self.recent_tree.delete(r)
        for row in recent:
            product_label = "{} - {}".format(row["product_code"] or "", row["product_name"] or "")
            self.recent_tree.insert("", "end", iid=str(row["id"]), values=(
                row["id"], row["order_no"] or "", row["order_date"] or "",
                product_label, _fmt_num(row["quantity"]),
                STATUS_LABELS.get(row["status"], row["status"]),
                _fmt_num(row["qty_produced"]),
            ))

    def _render_kpi_card(self, title, value, color, index):
        c = get_colors()
        card = tk.Frame(self.kpi_frame, bg="white", relief="ridge", bd=2)
        card.grid(row=0, column=index, padx=5, pady=5, sticky="nsew")
        self.kpi_frame.grid_columnconfigure(index, weight=1)
        tk.Frame(card, bg=color, height=4).pack(fill="x")
        tk.Label(card, text=title, bg="white", font=("Arial", 10)).pack(pady=(8, 2))
        tk.Label(card, text=value, bg="white", fg=color, font=("Arial", 16, "bold")).pack(pady=(0, 8))

    def _draw_status_chart(self, parent, status_dist):
        c = get_colors()
        tk.Label(parent, text="توزيع الحالات", bg=c["bg"],
                 font=("Arial", 11, "bold")).pack(pady=5)
        canvas = tk.Canvas(parent, bg="white", height=180, relief="ridge", bd=2)
        canvas.pack(fill="both", expand=True, padx=5, pady=5)
        parent.update_idletasks()
        w = canvas.winfo_width() or 400
        h = 180
        statuses = ["draft", "confirmed", "in_progress", "completed", "cancelled"]
        max_val = max([status_dist.get(s, 0) for s in statuses] + [1])
        bar_w = (w - 40) / len(statuses) - 10
        for i, s in enumerate(statuses):
            val = status_dist.get(s, 0)
            bar_h = (val / max_val) * (h - 60)
            x0 = 20 + i * (bar_w + 10)
            y0 = h - 30 - bar_h
            canvas.create_rectangle(x0, y0, x0 + bar_w, h - 30,
                                    fill=STATUS_COLORS[s], outline="")
            canvas.create_text(x0 + bar_w / 2, y0 - 8, text=str(val),
                               font=("Arial", 10, "bold"))
            canvas.create_text(x0 + bar_w / 2, h - 15,
                               text=STATUS_LABELS[s], font=("Arial", 8), angle=0)

    def _draw_trend_chart(self, parent, trend_created, trend_completed):
        c = get_colors()
        tk.Label(parent, text="Trend آخر 7 أيام", bg=c["bg"],
                 font=("Arial", 11, "bold")).pack(pady=5)
        canvas = tk.Canvas(parent, bg="white", height=180, relief="ridge", bd=2)
        canvas.pack(fill="both", expand=True, padx=5, pady=5)
        parent.update_idletasks()
        w = canvas.winfo_width() or 400
        h = 180
        days = sorted(trend_created.keys())
        max_val = max([max(trend_created.values()), max(trend_completed.values())] + [1])
        n = len(days)
        step_x = (w - 60) / max(n - 1, 1)
        def _points(values, color):
            pts = []
            for i, d in enumerate(days):
                x = 30 + i * step_x
                y = h - 30 - (values.get(d, 0) / max_val) * (h - 60)
                pts.append((x, y))
            for i in range(len(pts) - 1):
                canvas.create_line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1],
                                   fill=color, width=2)
            for x, y in pts:
                canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline="")
            return pts
        _points(trend_created, "#2196F3")
        _points(trend_completed, "#4CAF50")
        # Labels
        for i, d in enumerate(days):
            x = 30 + i * step_x
            canvas.create_text(x, h - 15, text=d[5:], font=("Arial", 7))
        # Legend
        canvas.create_rectangle(w - 130, 5, w - 120, 15, fill="#2196F3", outline="")
        canvas.create_text(w - 115, 10, text="مُنشأة", anchor="w", font=("Arial", 8))
        canvas.create_rectangle(w - 70, 5, w - 60, 15, fill="#4CAF50", outline="")
        canvas.create_text(w - 55, 10, text="مكتملة", anchor="w", font=("Arial", 8))


# ══════════════════════════════════════════════════════════════════
# ProductionGanttTab
# ══════════════════════════════════════════════════════════════════
class ProductionGanttTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tooltip = None
        self.orders = []

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="📅 جانت الإنتاج", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 14, "bold")).pack(side="right")

        # Filter
        filter_frame = tk.Frame(self.parent, bg=c["bg"])
        filter_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(filter_frame, text="الفترة:", bg=c["bg"]).pack(side="right", padx=5)
        self.range_var = tk.StringVar(value="30")
        for label, val in [("7 أيام", "7"), ("30 يوم", "30"), ("90 يوم", "90")]:
            tk.Radiobutton(filter_frame, text=label, variable=self.range_var,
                           value=val, bg=c["bg"],
                           command=self._refresh).pack(side="right", padx=4)
        make_button(filter_frame, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        # Canvas
        self.canvas = tk.Canvas(self.parent, bg="white", relief="ridge", bd=2)
        self.canvas.pack(fill="both", expand=True, padx=15, pady=10)
        self.canvas.bind("<Configure>", lambda e: self._refresh())
        self.canvas.bind("<Double-1>", self._on_double_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda e: self._hide_tooltip())

        # Legend
        legend = tk.Frame(self.parent, bg=c["bg"])
        legend.pack(fill="x", padx=15, pady=5)
        tk.Label(legend, text="Legend:", bg=c["bg"], font=("Arial", 9, "bold")).pack(side="right", padx=5)
        for label, color in [
            ("مخطط", "#90CAF9"),
            ("فعلي", "#42A5F5"),
            ("متأخر", "#EF5350"),
        ]:
            tk.Label(legend, text=label, bg=color, fg="white", padx=6, pady=2,
                     font=("Arial", 8)).pack(side="right", padx=2)

        self._refresh()

    def _refresh(self):
        self.orders = []
        self.canvas.delete("all")
        days = int(self.range_var.get() or 30)
        start_date = (datetime.now() - timedelta(days=days // 2)).date()
        end_date = (datetime.now() + timedelta(days=days)).date()

        # Load orders
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT po.id, po.order_no, po.status, po.quantity, po.qty_produced,
                   po.planned_start_date, po.planned_end_date,
                   po.actual_start_date, po.actual_end_date,
                   i.name AS product_name
            FROM production_orders po
            LEFT JOIN items i ON po.product_id=i.id
            WHERE po.company_id=? AND po.is_deleted=0
              AND (po.planned_start_date IS NOT NULL OR po.actual_start_date IS NOT NULL)
              AND po.status IN ('confirmed','in_progress','completed')
            ORDER BY COALESCE(po.planned_start_date, po.actual_start_date) ASC
            LIMIT 50
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        self.orders = [dict(r) for r in rows]
        if not self.orders:
            self.canvas.create_text(
                self.canvas.winfo_width() // 2 or 200, 100,
                text="لا توجد أوامر إنتاج بجدولة زمنية",
                font=("Arial", 12), fill="#999")
            return

        self._draw_gantt(self.orders, start_date, end_date)

    def _draw_gantt(self, orders, start_date, end_date):
        w = self.canvas.winfo_width() or 800
        h = self.canvas.winfo_height() or 500
        left_margin = 150
        right_margin = 30
        top_margin = 30
        bottom_margin = 40
        chart_w = w - left_margin - right_margin
        chart_h = h - top_margin - bottom_margin

        total_days = max((end_date - start_date).days, 1)
        day_w = chart_w / total_days

        row_h = min(max(chart_h / len(orders), 18), 35)
        bar_h = row_h * 0.5

        # X-axis grid
        today = datetime.now().date()
        for i in range(total_days + 1):
            d = start_date + timedelta(days=i)
            x = left_margin + i * day_w
            is_today = (d == today)
            color = "#FFCDD2" if is_today else "#E0E0E0"
            self.canvas.create_line(x, top_margin, x, top_margin + chart_h,
                                    fill=color, dash=(2, 4) if is_today else None)
            if i % max(1, total_days // 10) == 0:
                self.canvas.create_text(x, h - 20, text=d.strftime("%m-%d"),
                                        font=("Arial", 7), angle=0)

        # Bars
        for idx, order in enumerate(orders):
            y = top_margin + idx * row_h
            label = "{}: {}".format(order["order_no"], (order["product_name"] or "")[:20])
            self.canvas.create_text(left_margin - 5, y + row_h / 2, text=label,
                                    anchor="e", font=("Arial", 8))

            ps = order.get("planned_start_date")
            pe = order.get("planned_end_date")
            as_ = order.get("actual_start_date")
            ae = order.get("actual_end_date")

            # Planned bar
            if ps and pe:
                d1 = self._parse_date(ps)
                d2 = self._parse_date(pe)
                if d1 and d2:
                    x1 = left_margin + (d1 - start_date).days * day_w
                    x2 = left_margin + (d2 - start_date).days * day_w
                    self.canvas.create_rectangle(x1, y + (row_h - bar_h) / 2,
                                                 max(x2, x1 + 2), y + (row_h + bar_h) / 2,
                                                 fill="#90CAF9", outline="#1976D2",
                                                 tags=("order_{}".format(order["id"]),))
            # Actual bar
            if as_:
                d1 = self._parse_date(as_)
                d2 = self._parse_date(ae) if ae else datetime.now().date()
                if d1 and d2:
                    x1 = left_margin + (d1 - start_date).days * day_w
                    x2 = left_margin + (d2 - start_date).days * day_w
                    color = "#EF5350" if (pe and ae is None and today > self._parse_date(pe)) else "#42A5F5"
                    self.canvas.create_rectangle(x1, y + (row_h - bar_h * 0.7) / 2,
                                                 max(x2, x1 + 2),
                                                 y + (row_h + bar_h * 0.7) / 2,
                                                 fill=color, outline="",
                                                 tags=("order_{}".format(order["id"]),))

    def _parse_date(self, s):
        try:
            return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
        except Exception:
            return None

    def _on_double_click(self, event):
        # Find bar under cursor
        items = self.canvas.find_overlapping(event.x - 1, event.y - 1, event.x + 1, event.y + 1)
        for item in items:
            tags = self.canvas.gettags(item)
            for t in tags:
                if t.startswith("order_"):
                    oid = int(t.replace("order_", ""))
                    self._open_order(oid)
                    return

    def _open_order(self, order_id):
        try:
            from modules.production import ProductionOrderDialog
            ProductionOrderDialog(self.app, self.company_id, self._refresh, order_id=order_id)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الأمر: {e}", parent=self.parent)

    def _on_motion(self, event):
        items = self.canvas.find_overlapping(event.x - 1, event.y - 1, event.x + 1, event.y + 1)
        oid = None
        for item in items:
            tags = self.canvas.gettags(item)
            for t in tags:
                if t.startswith("order_"):
                    oid = int(t.replace("order_", ""))
                    break
            if oid: break
        if oid:
            for order in self.orders:
                if order["id"] == oid:
                    self._show_tooltip(event.x_root, event.y_root, order)
                    return
        self._hide_tooltip()

    def _show_tooltip(self, x_root, y_root, order):
        self._hide_tooltip()
        c = get_colors()
        text = "أمر: {}\nالمنتج: {}\nالحالة: {}\nالكمية: {}\nمُنتج: {}".format(
            order["order_no"],
            (order["product_name"] or "")[:40],
            STATUS_LABELS.get(order["status"], order["status"]),
            _fmt_num(order["quantity"]),
            _fmt_num(order["qty_produced"]),
        )
        self.tooltip = tk.Toplevel(self.parent)
        self.tooltip.wm_overrideredirect(True)
        self.tooltip.wm_geometry(f"+{x_root + 10}+{y_root + 10}")
        label = tk.Label(self.tooltip, text=text, bg="#333333", fg="white",
                         font=("Arial", 9), padx=8, pady=6, justify="right")
        label.pack()

    def _hide_tooltip(self):
        if self.tooltip:
            try: self.tooltip.destroy()
            except Exception: pass
            self.tooltip = None


__all__ = [
    "ProductionDashboardTab",
    "ProductionGanttTab",
    "STATUS_LABELS",
    "STATUS_COLORS",
]
