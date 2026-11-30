# -*- coding: utf-8 -*-
"""Reports v2 — extended reports package (18 reports)."""
import tkinter as tk
from tkinter import ttk

from core.ui_helpers import get_colors


# ── Helper MUST be defined before submodule imports (they import it). ──
def print_tree(tree, title, company_id=1):
    """Shared print helper for all v2 reports."""
    try:
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(tree, title, "report_v2", company_id)
    except Exception as e:
        import tkinter.messagebox as mb
        mb.showerror("خطأ في الطباعة", str(e))


# ── Submodules import from . import print_tree — safe now. ──
from . import accounting, sales, purchases, inventory, production, fixed_assets


def show_all(parent, app, company_id):
    """Build the v2 notebook with all report categories."""
    c = get_colors()
    nb = ttk.Notebook(parent)
    nb.pack(fill="both", expand=True)

    categories = [
        ("📊 محاسبة", accounting.build),
        ("🛒 مبيعات", sales.build),
        ("📦 مشتريات", purchases.build),
        ("🏬 مخزون", inventory.build),
        ("🏭 إنتاج", production.build),
        ("🏗️ أصول ثابتة", fixed_assets.build),
    ]

    for title, build_fn in categories:
        tab = tk.Frame(nb, bg=c["bg"])
        nb.add(tab, text=title)
        try:
            build_fn(tab, app, company_id)
        except Exception as e:
            import traceback
            traceback.print_exc()
            tk.Label(
                tab, text=f"خطأ في تحميل التقارير:\n{e}",
                bg=c["bg"], fg="red", font=("Arial", 11),
                justify="center",
            ).pack(pady=40)
