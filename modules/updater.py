# -*- coding: utf-8 -*-
"""
Factory v3 — Updater Module
===========================
يقوم بتحديث ملفات النظام من مجلد النسخة الجديدة (مثلاً من الشبكة أو فلاشة).
⚠️ يتجاهل مجلد قاعدة البيانات (database) والنسخ الاحتياطي (backup) تماماً.
"""
import os
import shutil
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from core.ui_helpers import get_colors, make_button

# المجلدات التي لا يتم تحديثها أبداً (لحماية البيانات)
EXCLUDED_DIRS = ["database", "backup", "logs", "__pycache__", ".git", ".idea"]

class UpdaterModule(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("نظام التحديث الآمن - Factory v3")
        self.geometry("900x650")
        self.configure(bg=get_colors()["bg"])
        self.transient(app)
        self.grab_set()

        # تحديد مسار البرنامج الحالي تلقائياً
        self.current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.source_dir = ""

        self._build_ui()

    def _build_ui(self):
        c = get_colors()
        
        # Header
        header = tk.Frame(self, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="🔄 تحديث ملفات النظام", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=20, pady=15)

        # 1. مسار النسخة الجديدة (المصدر)
        src_frame = tk.LabelFrame(body, text=" 1. مسار النسخة الحديثة (المصدر) ", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"))
        src_frame.pack(fill="x", pady=5)
        
        src_inner = tk.Frame(src_frame, bg=c["bg"])
        src_inner.pack(fill="x", padx=10, pady=10)
        
        self.src_var = tk.StringVar()
        tk.Entry(src_inner, textvariable=self.src_var, width=70, font=("Arial", 10)).pack(side="right", padx=5)
        make_button(src_inner, "📁 استعراض", self._browse_source, "primary", 12).pack(side="right", padx=5)

        # 2. مسار النسخة الحالية (الهدف)
        dest_frame = tk.LabelFrame(body, text=" 2. مسار النسخة الحالية (الهدف) ", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"))
        dest_frame.pack(fill="x", pady=5)
        
        dest_inner = tk.Frame(dest_frame, bg=c["bg"])
        dest_inner.pack(fill="x", padx=10, pady=10)
        
        self.dest_var = tk.StringVar(value=self.current_dir)
        tk.Entry(dest_inner, textvariable=self.dest_var, width=70, font=("Arial", 10), state="readonly").pack(side="right", padx=5)
        make_button(dest_inner, "📁 استعراض", self._browse_dest, "primary", 12).pack(side="right", padx=5)

        # 3. شريط التقدم
        prog_frame = tk.Frame(body, bg=c["bg"])
        prog_frame.pack(fill="x", pady=15)
        
        self.lbl_status = tk.Label(prog_frame, text="جاهز للتحديث...", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"))
        self.lbl_status.pack(anchor="e", pady=(0, 5))
        
        self.progress = ttk.Progressbar(prog_frame, orient="horizontal", mode="determinate")
        self.progress.pack(fill="x")

        # 4. شاشة السجل (الملفات والوقت)
        log_frame = tk.LabelFrame(body, text=" 3. سجل الملفات التي تم تحديثها ", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"))
        log_frame.pack(fill="both", expand=True, pady=5)

        columns = ("time", "file", "status")
        self.tree = ttk.Treeview(log_frame, columns=columns, show="headings", height=10)
        self.tree.heading("time", text="الوقت")
        self.tree.heading("file", text="مسار الملف")
        self.tree.heading("status", text="الحالة")
        
        self.tree.column("time", width=100, anchor="center")
        self.tree.column("file", width=500, anchor="e")
        self.tree.column("status", width=100, anchor="center")
        
        vsb = ttk.Scrollbar(log_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")
        self.tree.pack(fill="both", expand=True, padx=5, pady=5)
        
        # 5. أزرار التحكم
        btn_frame = tk.Frame(body, bg=c["bg"])
        btn_frame.pack(fill="x", pady=10)
        
        self.btn_start = make_button(btn_frame, "🚀 بدء التحديث الآن", self._start_update, "success", 25)
        self.btn_start.pack(side="right", padx=10)
        
        make_button(btn_frame, "❌ إغلاق", self.destroy, "danger", 15).pack(side="left", padx=10)

    def _browse_source(self):
        path = filedialog.askdirectory(title="اختر مجلد النسخة الجديدة")
        if path:
            self.src_var.set(path)

    def _browse_dest(self):
        path = filedialog.askdirectory(title="اختر مجلد النسخة الحالية")
        if path:
            self.dest_var.set(path)

    def _log(self, file_path, status="تم"):
        now = datetime.now().strftime("%H:%M:%S")
        self.tree.insert("", "end", values=(now, file_path, status))
        self.tree.yview_moveto(1) # التمرير للأسفل
        self.update_idletasks()

    def _start_update(self):
        src = self.src_var.get().strip()
        dest = self.dest_var.get().strip()

        if not src or not os.path.exists(src):
            return messagebox.showwarning("تنبيه", "مسار النسخة الحديثة غير صحيح.", parent=self)
        if not dest or not os.path.exists(dest):
            return messagebox.showwarning("تنبيه", "مسار النسخة الحالية غير صحيح.", parent=self)

        if not messagebox.askyesno("تأكيد", "هل أنت متأكد من بدء التحديث؟\n(ملاحظة: سيتم تجاهل مجلد قاعدة البيانات والنسخ الاحتياطي تلقائياً)", parent=self):
            return

        # مسح السجل القديم
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        self.btn_start.config(state="disabled")
        self.progress["value"] = 0
        self.lbl_status.config(text="جاري فحص الملفات...")
        self.update_idletasks()

        try:
            # 1. حساب إجمالي الملفات المطلوب تحديثها
            files_to_copy = []
            for root, dirs, files in os.walk(src):
                # تجاهل المجلدات المحظورة
                dirs[:] = [d for d in dirs if d not in EXCLUDED_DIRS]
                
                for file in files:
                    full_src = os.path.join(root, file)
                    rel_path = os.path.relpath(full_src, src)
                    full_dest = os.path.join(dest, rel_path)
                    files_to_copy.append((full_src, full_dest, rel_path))

            total_files = len(files_to_copy)
            if total_files == 0:
                self.lbl_status.config(text="لا توجد ملفات للتحديث.")
                self.btn_start.config(state="normal")
                return

            self.progress["maximum"] = total_files
            self.lbl_status.config(text=f"جاري التحديث... (0 / {total_files})")

            # 2. نسخ الملفات
            for idx, (s_file, d_file, rel) in enumerate(files_to_copy, 1):
                try:
                    os.makedirs(os.path.dirname(d_file), exist_ok=True)
                    # محاولة النسخ (إذا كان الملف قيد الاستخدام، سيحدث خطأ)
                    shutil.copy2(s_file, d_file)
                    self._log(rel, "✅ تم")
                except PermissionError:
                    self._log(rel, "⚠️ قيد الاستخدام")
                except Exception as e:
                    self._log(rel, f"❌ خطأ")
                
                # تحديث شريط التقدم
                self.progress["value"] = idx
                self.lbl_status.config(text=f"جاري التحديث... ({idx} / {total_files})")
                self.update_idletasks()

            # 3. الانتهاء
            self.lbl_status.config(text="✅ اكتمل التحديث بنجاح!")
            messagebox.showinfo("تم", "تم تحديث الملفات بنجاح!\n\nيرجى إغلاق البرنامج وإعادة فتحه لتطبيق التغييرات.", parent=self)
            
        except Exception as e:
            messagebox.showerror("خطأ", f"حدث خطأ أثناء التحديث:\n{e}", parent=self)
        finally:
            self.btn_start.config(state="normal")