# -*- coding: utf-8 -*-
"""
Factory v3 - OEE Report (Overall Equipment Effectiveness)
==========================================================
Calculates OEE = Availability × Performance × Quality.

Data sources:
  - Availability: production_order_operations
                  SUM(actual_duration) / SUM(duration_minutes)
  - Performance:  production_orders
                  SUM(qty_produced) / SUM(quantity)
  - Quality:      production_quality_checks
                  SUM(qty_passed) / SUM(quantity)

Provides:
  - OEECalculator
  - ProductionOEETab  : 4 KPIs + filter + details + 3 charts
  - OEEReportTab      : per-workcenter + per-order + weekly trend
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree


def _fmt_num(n):
    try:
        return "{:,.2f}".format(float(n))
    except Exception:
        return "0.00"


def _fmt_pct(n):
    try:
        return "{:.1f}%".format(float(n) * 100)
    except Exception:
        return "0.0%"


# ══════════════════════════════════════════════════════════════════
# OEECalculator
# ══════════════════════════════════════════════════════════════════
class OEECalculator:
    """Static helper methods for OEE calculation."""

    @staticmethod
    def get_availability(company_id, workcenter_id=None, date_from=None, date_to=None):
        """SUM(actual_duration) / SUM(duration_minutes) in percent (0-1)."""
        conn = get_conn(); cur = conn.cursor()
        try:
            sql = """
                SELECT COALESCE(SUM(poo.actual_duration),0) AS actual,
                       COALESCE(SUM(poo.duration_minutes),0) AS planned
                FROM production_order_operations poo
                JOIN production_orders po ON poo.order_id = po.id
                WHERE po.company_id=? AND po.is_deleted=0
                  AND poo.duration_minutes > 0
            """
            params = [company_id]
            if workcenter_id:
                sql += " AND poo.workcenter_id=?"
                params.append(workcenter_id)
            if date_from:
                sql += " AND po.order_date >= ?"
                params.append(date_from)
            if date_to:
                sql += " AND po.order_date <= ?"
                params.append(date_to)
            cur.execute(sql, params)
            r = cur.fetchone()
            if not r: return 0.0
            planned = float(r["planned"] or 0)
            actual = float(r["actual"] or 0)
            if planned <= 0: return 0.0
            return min(actual / planned, 1.0)
        finally:
            conn.close()

    @staticmethod
    def get_performance(company_id, workcenter_id=None, date_from=None, date_to=None):
        """SUM(qty_produced) / SUM(quantity) in percent (0-1)."""
        conn = get_conn(); cur = conn.cursor()
        try:
            sql = """
                SELECT COALESCE(SUM(po.qty_produced),0) AS produced,
                       COALESCE(SUM(po.quantity),0) AS planned
                FROM production_orders po
                WHERE po.company_id=? AND po.is_deleted=0
                  AND po.quantity > 0
                  AND po.status IN ('completed', 'in_progress')
            """
            params = [company_id]
            if workcenter_id:
                sql += " AND po.workcenter_id=?"
                params.append(workcenter_id)
            if date_from:
                sql += " AND po.order_date >= ?"
                params.append(date_from)
            if date_to:
                sql += " AND po.order_date <= ?"
                params.append(date_to)
            cur.execute(sql, params)
            r = cur.fetchone()
            if not r: return 0.0
            planned = float(r["planned"] or 0)
            produced = float(r["produced"] or 0)
            if planned <= 0: return 0.0
            return min(produced / planned, 1.0)
        finally:
            conn.close()

    @staticmethod
    def get_quality(company_id, workcenter_id=None, date_from=None, date_to=None):
        """SUM(qty_passed) / SUM(quantity) in percent (0-1)."""
        conn = get_conn(); cur = conn.cursor()
        try:
            sql = """
                SELECT COALESCE(SUM(qc.qty_passed),0) AS passed,
                       COALESCE(SUM(qc.quantity),0) AS total
                FROM production_quality_checks qc
                LEFT JOIN production_orders po ON qc.order_id = po.id
                WHERE qc.company_id=? AND COALESCE(qc.is_deleted,0)=0
                  AND qc.quantity > 0
                  AND qc.result IN ('pass', 'fail', 'partial')
            """
            params = [company_id]
            if workcenter_id:
                sql += " AND po.workcenter_id=?"
                params.append(workcenter_id)
            if date_from:
                sql += " AND qc.check_date >= ?"
                params.append(date_from)
            if date_to:
                sql += " AND qc.check_date <= ?"
                params.append(date_to)
            cur.execute(sql, params)
            r = cur.fetchone()
            if not r: return 0.0
            total = float(r["total"] or 0)
            passed = float(r["passed"] or 0)
            if total <= 0: return 0.0
            return min(passed / total, 1.0)
        finally:
            conn.close()

    @staticmethod
    def get_oee(company_id, workcenter_id=None, date_from=None, date_to=None):
        a = OEECalculator.get_availability(company_id, workcenter_id, date_from, date_to)
        p = OEECalculator.get_performance(company_id, workcenter_id, date_from, date_to)
        q = OEECalculator.get_quality(company_id, workcenter_id, date_from, date_to)
        return {
            "availability": a,
            "performance": p,
            "quality": q,
            "oee": a * p * q,
        }


# ══════════════════════════════════════════════════════════════════
# ProductionOEETab
# ══════════════════════════════════════════════════════════════════
class ProductionOEETab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="📈 OEE — Overall Equipment Effectiveness",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")).pack(side="right")

        # Filter
        filter_frame = tk.Frame(self.parent, bg=c["bg"])
        filter_frame.pack(fill="x", padx=15, pady=5)

        tk.Label(filter_frame, text="الفترة:", bg=c["bg"]).pack(side="right", padx=5)
        self.range_var = tk.StringVar(value="30")
        for label, val in [("7 أيام", "7"), ("30 يوم", "30"), ("90 يوم", "90"), ("الكل", "all")]:
            tk.Radiobutton(filter_frame, text=label, variable=self.range_var,
                           value=val, bg=c["bg"],
                           command=self._refresh).pack(side="right", padx=4)

        tk.Label(filter_frame, text="WC:", bg=c["bg"]).pack(side="right", padx=(15, 5))
        self._wc_map = self._load_workcenters()
        self.wc_var = tk.StringVar(value="الكل")
        ttk.Combobox(filter_frame, textvariable=self.wc_var,
                     values=["الكل"] + list(self._wc_map.keys()),
                     state="readonly", width=25).pack(side="right", padx=5)
        self.wc_var.trace_add("write", lambda *a: self._refresh())

        make_button(filter_frame, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        # KPI row
        self.kpi_frame = tk.Frame(self.parent, bg=c["bg"])
        self.kpi_frame.pack(fill="x", padx=15, pady=10)

        # Charts row (3 bar charts)
        charts = tk.Frame(self.parent, bg=c["bg"])
        charts.pack(fill="x", padx=15, pady=10)
        self.chart_frame = charts

        # Details table
        details = tk.Frame(self.parent, bg=c["bg"])
        details.pack(fill="both", expand=True, padx=15, pady=10)
        tk.Label(details, text="تفاصيل حسب Work Center",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(anchor="e", pady=5)

        cols = ("WC", "Availability", "Performance", "Quality", "OEE", "Orders")
        widths = [220, 110, 110, 110, 110, 80]
        self.details_tree = make_tree(details, cols, widths, 12)
        self.details_tree.pack(fill="both", expand=True)

        self._refresh()

    def _load_workcenters(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM workcenters WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code",
                        (self.company_id,))
            rows = {f'{r["code"]} - {r["name"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _get_date_range(self):
        r = self.range_var.get()
        if r == "all":
            return None, None
        try:
            days = int(r)
        except Exception:
            days = 30
        date_from = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        date_to = datetime.now().strftime("%Y-%m-%d")
        return date_from, date_to

    def _refresh(self):
        date_from, date_to = self._get_date_range()
        wc_id = self._wc_map.get(self.wc_var.get())

        # Overall
        oee = OEECalculator.get_oee(self.company_id, wc_id, date_from, date_to)

        # Render KPI cards
        for w in self.kpi_frame.winfo_children():
            w.destroy()
        self._render_kpi_card("Availability", _fmt_pct(oee["availability"]), "#2196F3", 0)
        self._render_kpi_card("Performance", _fmt_pct(oee["performance"]), "#FF9800", 1)
        self._render_kpi_card("Quality", _fmt_pct(oee["quality"]), "#4CAF50", 2)
        self._render_kpi_card("OEE", _fmt_pct(oee["oee"]), "#9C27B0", 3)

        # Render charts
        for w in self.chart_frame.winfo_children():
            w.destroy()
        self._draw_three_bars(self.chart_frame, oee)

        # Render details per workcenter
        for r in self.details_tree.get_children(): self.details_tree.delete(r)
        for wc_label, wid in self._wc_map.items():
            wc_oee = OEECalculator.get_oee(self.company_id, wid, date_from, date_to)
            # Count orders
            try:
                conn = get_conn(); cur = conn.cursor()
                sql = "SELECT COUNT(*) AS n FROM production_orders WHERE company_id=? AND is_deleted=0 AND workcenter_id=?"
                params = [self.company_id, wid]
                if date_from:
                    sql += " AND order_date >= ?"
                    params.append(date_from)
                if date_to:
                    sql += " AND order_date <= ?"
                    params.append(date_to)
                cur.execute(sql, params)
                n_orders = cur.fetchone()["n"]
                conn.close()
            except Exception:
                n_orders = 0
            self.details_tree.insert("", "end", values=(
                wc_label,
                _fmt_pct(wc_oee["availability"]),
                _fmt_pct(wc_oee["performance"]),
                _fmt_pct(wc_oee["quality"]),
                _fmt_pct(wc_oee["oee"]),
                n_orders,
            ))

    def _render_kpi_card(self, title, value, color, index):
        card = tk.Frame(self.kpi_frame, bg="white", relief="ridge", bd=2)
        card.grid(row=0, column=index, padx=5, pady=5, sticky="nsew")
        self.kpi_frame.grid_columnconfigure(index, weight=1)
        tk.Frame(card, bg=color, height=5).pack(fill="x")
        tk.Label(card, text=title, bg="white", font=("Arial", 11)).pack(pady=(10, 3))
        tk.Label(card, text=value, bg="white", fg=color,
                 font=("Arial", 22, "bold")).pack(pady=(0, 12))

    def _draw_three_bars(self, parent, oee):
        c = get_colors()
        canvas = tk.Canvas(parent, bg="white", height=220, relief="ridge", bd=2)
        canvas.pack(fill="both", expand=True, padx=5, pady=5)
        parent.update_idletasks()
        w = canvas.winfo_width() or 600
        h = 220

        items = [
            ("Availability", oee["availability"], "#2196F3"),
            ("Performance", oee["performance"], "#FF9800"),
            ("Quality", oee["quality"], "#4CAF50"),
            ("OEE", oee["oee"], "#9C27B0"),
        ]
        n = len(items)
        bar_w = (w - 80) / n - 20
        for i, (label, val, color) in enumerate(items):
            bar_h = val * (h - 60)
            x0 = 40 + i * (bar_w + 20)
            y0 = h - 30 - bar_h
            canvas.create_rectangle(x0, y0, x0 + bar_w, h - 30,
                                    fill=color, outline="")
            canvas.create_text(x0 + bar_w / 2, y0 - 10,
                               text=_fmt_pct(val),
                               font=("Arial", 12, "bold"))
            canvas.create_text(x0 + bar_w / 2, h - 15,
                               text=label, font=("Arial", 10))


# ══════════════════════════════════════════════════════════════════
# OEEReportTab
# ══════════════════════════════════════════════════════════════════
class OEEReportTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="📊 OEE Report — تفصيلي",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(side="right")
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        nb = ttk.Notebook(self.parent)
        nb.pack(fill="both", expand=True, padx=15, pady=10)

        # Per workcenter
        f1 = tk.Frame(nb, bg=c["bg"]); nb.add(f1, text="حسب WC")
        cols1 = ("WC", "Availability", "Performance", "Quality", "OEE", "Orders", "Hours")
        w1 = [220, 110, 110, 110, 110, 80, 80]
        self.tree_wc = make_tree(f1, cols1, w1, 15)
        self.tree_wc.pack(fill="both", expand=True, padx=5, pady=5)

        # Per order
        f2 = tk.Frame(nb, bg=c["bg"]); nb.add(f2, text="حسب الأمر")
        cols2 = ("ID", "رقم الأمر", "المنتج", "Availability", "Performance", "Quality", "OEE")
        w2 = [50, 120, 200, 110, 110, 110, 110]
        self.tree_order = make_tree(f2, cols2, w2, 15)
        self.tree_order.pack(fill="both", expand=True, padx=5, pady=5)

        # Weekly trend
        f3 = tk.Frame(nb, bg=c["bg"]); nb.add(f3, text="Trend أسبوعي")
        self.trend_frame = f3
        self._refresh()

    def _refresh(self):
        self._refresh_wc()
        self._refresh_orders()
        self._refresh_trend()

    def _refresh_wc(self):
        for r in self.tree_wc.get_children(): self.tree_wc.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM workcenters WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code",
                        (self.company_id,))
            wcs = cur.fetchall()
            conn.close()
        except Exception:
            return
        for wc in wcs:
            oee = OEECalculator.get_oee(self.company_id, wc["id"])
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("SELECT COUNT(*) AS n FROM production_orders WHERE company_id=? AND is_deleted=0 AND workcenter_id=?",
                            (self.company_id, wc["id"]))
                n = cur.fetchone()["n"]
                cur.execute("""
                    SELECT COALESCE(SUM(duration_minutes),0)/60.0 AS h
                    FROM production_order_operations
                    WHERE workcenter_id=?
                """, (wc["id"],))
                h = cur.fetchone()["h"] or 0
                conn.close()
            except Exception:
                n = 0; h = 0
            self.tree_wc.insert("", "end", values=(
                f'{wc["code"]} - {wc["name"]}',
                _fmt_pct(oee["availability"]),
                _fmt_pct(oee["performance"]),
                _fmt_pct(oee["quality"]),
                _fmt_pct(oee["oee"]),
                n, _fmt_num(h),
            ))

    def _refresh_orders(self):
        for r in self.tree_order.get_children(): self.tree_order.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT po.id, po.order_no, po.workcenter_id, po.quantity,
                       po.qty_produced,
                       i.code AS product_code, i.name AS product_name
                FROM production_orders po
                LEFT JOIN items i ON po.product_id=i.id
                WHERE po.company_id=? AND po.is_deleted=0
                  AND po.status IN ('completed','in_progress')
                ORDER BY po.id DESC LIMIT 100
            """, (self.company_id,))
            orders = cur.fetchall()
            conn.close()
        except Exception:
            return
        for o in orders:
            # Availability for this order
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("""
                    SELECT COALESCE(SUM(actual_duration),0) AS a,
                           COALESCE(SUM(duration_minutes),0) AS p
                    FROM production_order_operations WHERE order_id=?
                """, (o["id"],))
                r = cur.fetchone()
                planned = float(r["p"] or 0)
                actual = float(r["a"] or 0)
                avail = min(actual / planned, 1.0) if planned > 0 else 0.0
                cur.execute("""
                    SELECT COALESCE(SUM(qty_passed),0) AS passed,
                           COALESCE(SUM(quantity),0) AS total
                    FROM production_quality_checks
                    WHERE order_id=? AND COALESCE(is_deleted,0)=0
                """, (o["id"],))
                r2 = cur.fetchone()
                qtotal = float(r2["total"] or 0)
                qpassed = float(r2["passed"] or 0)
                qual = min(qpassed / qtotal, 1.0) if qtotal > 0 else 0.0
                conn.close()
            except Exception:
                avail = 0; qual = 0
            perf = min(float(o["qty_produced"] or 0) / max(float(o["quantity"] or 1), 1), 1.0)
            oee = avail * perf * qual
            product_label = "{} - {}".format(o["product_code"] or "", o["product_name"] or "")
            self.tree_order.insert("", "end", values=(
                o["id"], o["order_no"] or "", product_label,
                _fmt_pct(avail), _fmt_pct(perf), _fmt_pct(qual), _fmt_pct(oee),
            ))

    def _refresh_trend(self):
        for w in self.trend_frame.winfo_children(): w.destroy()
        canvas = tk.Canvas(self.trend_frame, bg="white", relief="ridge", bd=2)
        canvas.pack(fill="both", expand=True, padx=10, pady=10)
        self.trend_frame.update_idletasks()
        w = canvas.winfo_width() or 600
        h = canvas.winfo_height() or 400

        # Compute weekly OEE (last 8 weeks)
        weekly = []
        for i in range(8):
            week_start = datetime.now() - timedelta(weeks=i+1)
            week_end = datetime.now() - timedelta(weeks=i)
            df = week_start.strftime("%Y-%m-%d")
            dt = week_end.strftime("%Y-%m-%d")
            o = OEECalculator.get_oee(self.company_id, None, df, dt)
            weekly.append((week_end.strftime("%m-%d"), o["oee"]))

        weekly.reverse()

        if not weekly or all(v == 0 for _, v in weekly):
            canvas.create_text(w // 2, h // 2, text="لا توجد بيانات كافية",
                               font=("Arial", 12), fill="#999")
            return

        max_val = max([v for _, v in weekly] + [0.01])
        n = len(weekly)
        step_x = (w - 100) / max(n - 1, 1)
        pts = []
        for i, (label, val) in enumerate(weekly):
            x = 50 + i * step_x
            y = h - 60 - (val / max_val) * (h - 100)
            pts.append((x, y, label, val))
        for i in range(len(pts) - 1):
            canvas.create_line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1],
                               fill="#9C27B0", width=3)
        for x, y, label, val in pts:
            canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill="#9C27B0", outline="")
            canvas.create_text(x, y - 15, text=_fmt_pct(val), font=("Arial", 9, "bold"))
            canvas.create_text(x, h - 30, text=label, font=("Arial", 8))


__all__ = [
    "OEECalculator",
    "ProductionOEETab",
    "OEEReportTab",
]
