# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import json
import os
from core.ui_helpers import get_colors, make_button

class ReportDesignerModule(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("مصمم التقارير (Drag & Drop) - Factory v3")
        self.geometry("1200x850")
        self.configure(bg="#f0f0f0")
        
        self.elements = []
        self.selected_element = None
        self.drag_data = {"x": 0, "y": 0, "item": None}
        
        self._build_ui()
        self._bind_canvas_events()

    def _build_ui(self):
        c = get_colors()
        
        # 1. شريط الأدوات العلوي
        topbar = tk.Frame(self, bg=c["primary"], height=50)
        topbar.pack(side="top", fill="x")
        tk.Label(topbar, text="مصمم التقارير المرئي", bg=c["primary"], fg="white", font=("Arial", 14, "bold")).pack(side="right", padx=20, pady=10)
        
        make_button(topbar, "💾 حفظ التصميم (JSON)", self._save_layout, "success", 20).pack(side="left", padx=10)
        make_button(topbar, "📂 تحميل تصميم", self._load_layout, "info", 15).pack(side="left", padx=5)
        make_button(topbar, "🖨️ معاينة PDF", self._preview_pdf, "warning", 15).pack(side="left", padx=5)

        # 2. تقسيم الشاشة (يسار: أدوات، وسط: الكانفاس، يمين: خصائص)
        main_frame = tk.Frame(self, bg="#f0f0f0")
        main_frame.pack(fill="both", expand=True)

        # --- القائمة اليسرى (الأدوات) ---
        tools_frame = tk.Frame(main_frame, bg="white", width=150, relief="sunken", bd=1)
        tools_frame.pack(side="left", fill="y", padx=5, pady=5)
        tools_frame.pack_propagate(False)

        tk.Label(tools_frame, text="الأدوات", bg="white", font=("Arial", 12, "bold")).pack(pady=10)
        make_button(tools_frame, "📝 نص (Text)", lambda: self._add_element("text"), "primary", 15).pack(pady=5)
        make_button(tools_frame, "📊 جدول (Table)", lambda: self._add_element("table"), "primary", 15).pack(pady=5)
        make_button(tools_frame, "📏 خط (Line)", lambda: self._add_element("line"), "primary", 15).pack(pady=5)
        make_button(tools_frame, "🖼️ صورة (Image)", lambda: self._add_element("image"), "primary", 15).pack(pady=5)

        # --- القائمة اليمنى (الخصائص) ---
        self.props_frame = tk.Frame(main_frame, bg="white", width=250, relief="sunken", bd=1)
        self.props_frame.pack(side="right", fill="y", padx=5, pady=5)
        self.props_frame.pack_propagate(False)
        
        tk.Label(self.props_frame, text="الخصائص", bg="white", font=("Arial", 12, "bold")).pack(pady=10)
        self.props_content = tk.Frame(self.props_frame, bg="white")
        self.props_content.pack(fill="both", expand=True, padx=10)
        tk.Label(self.props_content, text="اختر عنصراً لتعديله", bg="white", fg="gray").pack()

        # --- الوسط (الكانفاس A4) ---
        canvas_container = tk.Frame(main_frame, bg="gray")
        canvas_container.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        
        # ورقة A4 بالمقاسات التقريبية للشاشة (نسبة 1:1 تقريباً)
        self.canvas = tk.Canvas(canvas_container, bg="white", width=600, height=800)
        self.canvas.pack(pady=20)

    def _bind_canvas_events(self):
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    def _add_element(self, el_type):
        # إضافة عنصر جديد في المنتصف
        x, y = 100, 100
        if el_type == "text":
            item = self.canvas.create_text(x, y, text="نص جديد {var}", fill="black", font=("Arial", 12), anchor="nw")
            el_data = {"type": "text", "x": x, "y": y, "text": "نص جديد {var}", "font_size": 12}
        elif el_type == "line":
            item = self.canvas.create_line(x, y, x+100, y, fill="black", width=2)
            el_data = {"type": "line", "x": x, "y": y, "width": 100, "height": 0}
        elif el_type == "image":
            # صورة وهمية (مستطيل)
            item = self.canvas.create_rectangle(x, y, x+100, y+50, fill="#cccccc", outline="gray")
            el_data = {"type": "image", "x": x, "y": y, "width": 100, "height": 50, "src": ""}
        elif el_type == "table":
            item = self.canvas.create_rectangle(x, y, x+300, y+50, outline="black", dash=(2,2))
            self.canvas.create_text(x+150, y+25, text="جدول", fill="gray")
            el_data = {"type": "table", "x": x, "y": y, "width": 300, "height": 50, "columns": ["عمود 1", "عمود 2"], "col_widths": [150, 150]}

        self.canvas.itemconfig(item, tags=("element",))
        el_data["canvas_id"] = item
        self.elements.append(el_data)
        
        # ربط العنصر بالبيانات
        self.canvas.tag_bind(item, "<Button-1>", lambda e, el=el_data: self._select_element(el))

    def _on_press(self, event):
        # تحديد العنصر الموجود تحت الماوس
        item = self.canvas.find_closest(event.x, event.y)
        if item and "element" in self.canvas.gettags(item):
            self.drag_data["item"] = item[0]
            self.drag_data["x"] = event.x
            self.drag_data["y"] = event.y
            self.canvas.tag_raise(item) # رفع العنصر للأعلى
            self._update_properties(item[0]) # تحديث لوحة الخصائص

    def _on_drag(self, event):
        if self.drag_data["item"]:
            delta_x = event.x - self.drag_data["x"]
            delta_y = event.y - self.drag_data["y"]
            self.canvas.move(self.drag_data["item"], delta_x, delta_y)
            self.drag_data["x"] = event.x
            self.drag_data["y"] = event.y
            
            # تحديث الإحداثيات في البيانات
            for el in self.elements:
                if el["canvas_id"] == self.drag_data["item"]:
                    coords = self.canvas.coords(el["canvas_id"])
                    if coords:
                        el["x"], el["y"] = coords[0], coords[1]
                    break

    def _on_release(self, event):
        self.drag_data["item"] = None

    def _select_element(self, el_data):
        # يمكن استخدامها لتحديد عنصر معين
        pass

    def _update_properties(self, canvas_id):
        # مسح لوحة الخصائص
        for widget in self.props_content.winfo_children():
            widget.destroy()

        target_el = None
        for el in self.elements:
            if el["canvas_id"] == canvas_id:
                target_el = el
                break

        if not target_el:
            return

        tk.Label(self.props_content, text=f"النوع: {target_el['type']}", bg="white", font=("Arial", 10, "bold")).pack(anchor="e", pady=5)

        # X و Y
        tk.Label(self.props_content, text="X (أفقي):", bg="white").pack(anchor="e")
        x_var = tk.StringVar(value=str(int(target_el["x"])))
        tk.Entry(self.props_content, textvariable=x_var).pack(fill="x", pady=2)
        
        tk.Label(self.props_content, text="Y (رأسي):", bg="white").pack(anchor="e")
        y_var = tk.StringVar(value=str(int(target_el["y"])))
        tk.Entry(self.props_content, textvariable=y_var).pack(fill="x", pady=2)

        # النص (إذا كان نص)
        if target_el["type"] == "text":
            tk.Label(self.props_content, text="النص (استخدم {var}):", bg="white").pack(anchor="e", pady=(10,0))
            text_var = tk.StringVar(value=target_el.get("text", ""))
            tk.Entry(self.props_content, textvariable=text_var).pack(fill="x", pady=2)
            
            tk.Label(self.props_content, text="حجم الخط:", bg="white").pack(anchor="e", pady=(10,0))
            size_var = tk.StringVar(value=str(target_el.get("font_size", 12)))
            tk.Entry(self.props_content, textvariable=size_var).pack(fill="x", pady=2)

            def apply_text():
                target_el["text"] = text_var.get()
                target_el["font_size"] = int(size_var.get())
                self.canvas.itemconfig(canvas_id, text=text_var.get(), font=("Arial", int(size_var.get())))

            make_button(self.props_content, "تطبيق التعديلات", apply_text, "success", 15).pack(pady=15)

        def apply_xy():
            target_el["x"] = float(x_var.get())
            target_el["y"] = float(y_var.get())
            self.canvas.coords(canvas_id, target_el["x"], target_el["y"]) # Note: coords behavior varies by shape
            
        make_button(self.props_content, "تحديث الإحداثيات", apply_xy, "primary", 15).pack(pady=5)

    def _save_layout(self):
        if not self.elements:
            return messagebox.showwarning("تنبيه", "لا يوجد عناصر لحفظها", parent=self)
        
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")], title="حفظ التصميم")
        if not path: return
        
        # إزالة الـ canvas_id قبل الحفظ
        clean_elements = []
        for el in self.elements:
            clean_el = {k: v for k, v in el.items() if k != "canvas_id"}
            clean_elements.append(clean_el)
            
        layout = {"paper_size": "A4", "elements": clean_elements}
        
        with open(path, "w", encoding="utf-8") as f:
            json.dump(layout, f, ensure_ascii=False, indent=4)
            
        messagebox.showinfo("تم", f"تم حفظ التصميم في:\n{path}", parent=self)

    def _load_layout(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")], title="تحميل التصميم")
        if not path: return
        
        try:
            with open(path, "r", encoding="utf-8") as f:
                layout = json.load(f)
            
            self.canvas.delete("all")
            self.elements = []
            
            for el in layout.get("elements", []):
                # إعادة رسم العنصر
                el_type = el["type"]
                x, y = el["x"], el["y"]
                
                if el_type == "text":
                    item = self.canvas.create_text(x, y, text=el.get("text", ""), fill="black", font=("Arial", el.get("font_size", 12)), anchor="nw")
                elif el_type == "line":
                    item = self.canvas.create_line(x, y, x+el.get("width", 100), y, fill="black", width=2)
                elif el_type == "image":
                    item = self.canvas.create_rectangle(x, y, x+el.get("width", 100), y+el.get("height", 50), fill="#cccccc", outline="gray")
                elif el_type == "table":
                    item = self.canvas.create_rectangle(x, y, x+el.get("width", 300), y+el.get("height", 50), outline="black", dash=(2,2))
                
                self.canvas.itemconfig(item, tags=("element",))
                el["canvas_id"] = item
                self.elements.append(el)
                
            messagebox.showinfo("تم", "تم تحميل التصميم بنجاح", parent=self)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر تحميل الملف:\n{e}", parent=self)

    def _preview_pdf(self):
        # تجربة توليد PDF وهمي
        try:
            from printing.report_builder import generate_pdf_from_json
            import tempfile
            
            # حفظ مؤقت للتصميم
            temp_json = os.path.join(tempfile.gettempdir(), "temp_layout.json")
            clean_elements = [{k: v for k, v in el.items() if k != "canvas_id"} for el in self.elements]
            with open(temp_json, "w", encoding="utf-8") as f:
                json.dump({"elements": clean_elements}, f, ensure_ascii=False)
            
            # بيانات تجريبية
            test_data = {"invoice_no": "SINV-001", "customer": "شركة الطيب", "var": "قيمة تجريبية"}
            
            out_pdf = os.path.join(tempfile.gettempdir(), "preview_report.pdf")
            generate_pdf_from_json(temp_json, test_data, out_pdf)
            
            os.startfile(out_pdf)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل معاينة PDF:\n{e}", parent=self)