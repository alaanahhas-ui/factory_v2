# -*- coding: utf-8 -*-
import os
import shutil

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS_PY = os.path.join(BASE_DIR, "modules", "items.py")
BACKUP_DIR = os.path.join(BASE_DIR, "backup", "code")

def take_backup():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = os.path.join(BACKUP_DIR, f"items_{ts}_add_mrp_ui.py.bak")
    shutil.copy2(ITEMS_PY, path)
    return path

def patch_items_ui():
    with open(ITEMS_PY, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. إضافة التاب الجديد في الدالة _build
    old_tabs = """        self.tab_basic = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_basic, text="📋 البيانات الأساسية")
        self.tab_acc = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_acc, text="📊 الحسابات")
        self.tab_sup = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_sup, text="🚚 الموردين")
        self.tab_more = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_more, text="⚙️ إضافي")

        self._build_basic_tab(c); self._build_acc_tab(c); self._build_sup_tab(c); self._build_more_tab(c)"""

    new_tabs = """        self.tab_basic = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_basic, text="📋 البيانات الأساسية")
        self.tab_plan = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_plan, text="📅 التخطيط والتوريد")
        self.tab_acc = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_acc, text="📊 الحسابات")
        self.tab_sup = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_sup, text="🚚 الموردين")
        self.tab_more = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_more, text="⚙️ إضافي")

        self._build_basic_tab(c); self._build_plan_tab(c); self._build_acc_tab(c); self._build_sup_tab(c); self._build_more_tab(c)"""

    if old_tabs in content:
        content = content.replace(old_tabs, new_tabs)
    else:
        print("[!] لم يتم العثور على كود التابات الأصلي. قد يكون تم تعديله.")

    # 2. إضافة دالة بناء التاب الجديد
    plan_tab_code = '''
    def _build_plan_tab(self, c):
        f = tk.Frame(self.tab_plan, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        r = 0

        tk.Label(f, text="📅 إعدادات التخطيط الإنتاجي والتوريد", bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")).grid(row=r, column=0, columnspan=2, sticky="w", pady=(0, 20))
        r += 1

        # مدة التوريد
        tk.Label(f, text="مدة التوريد (أيام):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=10, pady=10)
        self.lead_time_var = tk.StringVar(value=str(self.initial.get("lead_time_days", 0) if hasattr(self, "initial") else 0))
        tk.Entry(f, textvariable=self.lead_time_var, width=20).grid(row=r, column=1, sticky="w", padx=10, pady=10)
        r += 1

        # نقطة إعادة الطلب
        tk.Label(f, text="نقطة إعادة الطلب (الحد الأدنى):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=10, pady=10)
        self.reorder_var = tk.StringVar(value=str(getattr(self, "reorder_point", 0)))
        tk.Entry(f, textvariable=self.reorder_var, width=20).grid(row=r, column=1, sticky="w", padx=10, pady=10)
        r += 1

        # أقل كمية للطلب
        tk.Label(f, text="أقل كمية للطلب:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=10, pady=10)
        self.min_qty_var = tk.StringVar(value=str(getattr(self, "min_order_qty", 0)))
        tk.Entry(f, textvariable=self.min_qty_var, width=20).grid(row=r, column=1, sticky="w", padx=10, pady=10)
        r += 1

        # نوع التصنيع
        tk.Label(f, text="طريقة التصنيع:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=10, pady=15)
        self.manuf_type_var = tk.StringVar(value="in_house")
        manuf_frame = tk.Frame(f, bg=c["bg"]); manuf_frame.grid(row=r, column=1, sticky="w", padx=10, pady=15)
        tk.Radiobutton(manuf_frame, text="داخلي (تصنيع بالمصنع)", variable=self.manuf_type_var, value="in_house", bg=c["bg"]).pack(anchor="w")
        tk.Radiobutton(manuf_frame, text="خارجي (تصنيع عند الغير)", variable=self.manuf_type_var, value="external", bg=c["bg"]).pack(anchor="w")
        r += 1

        # مدة التصنيع
        tk.Label(f, text="مدة التصنيع (أيام):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=10, pady=10)
        self.manuf_days_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.manuf_days_var, width=20).grid(row=r, column=1, sticky="w", padx=10, pady=10)
        r += 1

        # تكلفة المصنعية
        tk.Label(f, text="تكلفة المصنعية (للوحدة):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=10, pady=10)
        self.subcontract_cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.subcontract_cost_var, width=20).grid(row=r, column=1, sticky="w", padx=10, pady=10)
        r += 1
    '''
    
    # نضع الدالة قبل دالة _build_acc_tab
    if "def _build_acc_tab" in content:
        content = content.replace("    def _build_acc_tab", plan_tab_code + "\n    def _build_acc_tab")
    else:
        print("[!] لم يتم العثور على _build_acc_tab لإضافة التاب قبله.")

    with open(ITEMS_PY, "w", encoding="utf-8") as f:
        f.write(content)
    print("✅ تم إضافة تاب التخطيط في واجهة الأصناف.")

if __name__ == "__main__":
    take_backup()
    patch_items_ui()