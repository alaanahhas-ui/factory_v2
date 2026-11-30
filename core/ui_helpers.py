# -*- coding: utf-8 -*-
"""
Factory v3 — UI Helpers
========================
دوال مساعدة مشتركة لكل الشاشات.

المعايير:
- كل الشاشات بنفس الشكل (Header + Toolbar + Treeview)
- Double-click → تعديل
- Right-click → نفس خيارات Toolbar
- Search box موحد
- Status colors
- 60% من الشاشة (متوسطة)

Author: Factory v3 Team
Date: 2026-10-23
Version: 2.0
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime


# ============================================================
# COLORS
# ============================================================
COLORS = {
    "bg": "#f4f6f9",
    "card": "#ffffff",
    "primary": "#1f4e79",
    "success": "#2ecc71",
    "warning": "#f39c12",
    "danger": "#e74c3c",
    "info": "#3498db",
    "text": "#2c3e50",
    "text_muted": "#7f8c8d",
    "border": "#E0E0E0",
    "hover": "#EEEEEE",
    "disabled": "#CCCCCC",
    "topbar": "#714B67",
    "sidebar": "#FFFFFF",
    "sidebar_active": "#F1EFF3",
    "sidebar_hover": "#F5F5F5",
}

STATUS_COLORS = {
    "draft": "#7f8c8d",
    "confirmed": "#3498db",
    "approved": "#9b59b6",
    "posted": "#2ecc71",
    "cancelled": "#e74c3c",
    "reversed": "#f39c12",
    "paid": "#2ecc71",
    "partial": "#f39c12",
    "not_paid": "#e74c3c",
}


def get_colors():
    """الألوان الموحدة"""
    return dict(COLORS)


def get_status_color(status):
    """لون الحالة"""
    return STATUS_COLORS.get(status, COLORS["text"])


# ============================================================
# WIDGETS
# ============================================================
def make_button(parent, text, command, color_key="primary", width=15):
    """زر موحد"""
    c = COLORS
    bg_color = c.get(color_key, c["primary"])
    btn = tk.Button(
        parent, text=text, command=command,
        bg=bg_color, fg="white", font=("Arial", 10, "bold"),
        relief="flat", cursor="hand2", width=width,
    )
    btn.bind("<Enter>", lambda e: btn.configure(bg="#2c3e50"))
    btn.bind("<Leave>", lambda e: btn.configure(bg=bg_color))
    return btn


def make_label(parent, text, color_key="text", font_size=12, bold=False):
    """Label موحد"""
    fg_color = COLORS.get(color_key, COLORS["text"])
    font = ("Arial", font_size, "bold" if bold else "normal")
    return tk.Label(parent, text=text, bg=COLORS["bg"], fg=fg_color, font=font)




# ============================================================
# [SMART_COMBO_REAL_v1]
# [GLOBAL_CONTEXT_MENU_v1] Context Menu عالمي لكل Treeview
# ============================================================
def attach_global_context_menu(tree, screen=None, callbacks=None):
    """
    يضيف Right-Click menu إلى أي Treeview.
    """
    if tree is None:
        return
    
    def _find_cb(*names):
        if callbacks:
            for name in names:
                if name in callbacks and callable(callbacks[name]):
                    return callbacks[name]
        if screen is not None:
            for name in names:
                if hasattr(screen, name):
                    attr = getattr(screen, name)
                    if callable(attr):
                        return attr
        return None
    
    edit_fn = _find_cb("edit", "_edit", "on_edit")
    delete_fn = _find_cb("delete", "_delete", "on_delete")
    post_fn = _find_cb("post", "_post", "on_post")
    print_fn = _find_cb("print", "_print", "on_print")
    refresh_fn = _find_cb("refresh", "_refresh", "on_refresh")
    
    if not any([edit_fn, delete_fn, post_fn, print_fn, refresh_fn]):
        return
    
    menu = tk.Menu(tree, tearoff=0)
    
    if edit_fn:
        menu.add_command(label="✏️ تعديل", command=edit_fn)
    if delete_fn:
        menu.add_command(label="🗑️ حذف", command=delete_fn)
    if post_fn:
        menu.add_command(label="✅ ترحيل", command=post_fn)
    if print_fn:
        menu.add_separator()
        menu.add_command(label="🖨️ طباعة", command=print_fn)
    if refresh_fn:
        menu.add_separator()
        menu.add_command(label="🔄 تحديث", command=refresh_fn)
    
    def _show(event):
        iid = tree.identify_row(event.y)
        if iid:
            tree.selection_set(iid)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
    
    tree.bind("<Button-3>", _show)
    tree.bind("<Button-2>", _show)

def _find_screen_from_widget(widget, max_depth=6):
    """
    [AUTO_SCREEN_v1] يبحث صعوداً عن widget يحتوي على methods
    edit / delete / post / refresh.
    """
    current = widget
    depth = 0
    while current is not None and depth < max_depth:
        for method_name in ("_edit", "_delete", "_post", "_refresh"):
            if hasattr(current, method_name) and callable(getattr(current, method_name)):
                return current
        try:
            current = current.master
        except Exception:
            break
        depth += 1
    return None


def make_tree(parent, columns, widths, height=15, screen=None, callbacks=None):
    """
    [AUTO_SCREEN_v1] Treeview موحد + context menu تلقائي.
    - إذا لم يُمرر screen، تبحث عنه تلقائياً في الهيكل
    """
    c = COLORS
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Treeview", background="white", foreground="black",
                    rowheight=25, fieldbackground="white")
    style.configure("Treeview.Heading", background=c["primary"],
                    foreground="white", font=("Arial", 10, "bold"))

    tree = ttk.Treeview(parent, columns=columns, show="headings", height=height)
    for col, width in zip(columns, widths):
        tree.heading(col, text=col)
        tree.column(col, width=width, anchor="center")
    
    # [AUTO_SCREEN_v1] البحث التلقائي
    if screen is None:
        try:
            screen = _find_screen_from_widget(parent)
        except Exception:
            screen = None
    
    try:
        attach_global_context_menu(tree, screen=screen, callbacks=callbacks)
    except Exception:
        pass
    
    return tree


# ============================================================
# WINDOW
# ============================================================
def setup_dynamic_window(window, title, min_width=900, min_height=600):
    window.title(title)
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()

    if min_width >= 1300: ratio = 0.92
    elif min_width >= 1000: ratio = 0.85
    elif min_width >= 800: ratio = 0.75
    else: ratio = 0.60

    w = int(screen_w * ratio)
    h = int(screen_h * ratio)

    max_w = int(screen_w * 0.95)
    max_h = int(screen_h * 0.85)

    min_w = min(min_width, max_w)
    min_h = min(min_height, max_h)

    w = max(w, min_w)
    h = max(h, min_h)

    w = min(w, max_w)
    h = min(h, max_h)

    x = (screen_w - w) // 2
    y = (screen_h - h) // 2

    window.geometry(f"{w}x{h}+{x}+{y}")
    window.minsize(int(w * 0.6), int(h * 0.6))


def enable_windows_features(window):
    """تفعيل خصائص Windows"""
    try:
        window.state("zoomed")
    except tk.TclError:
        pass
    window.bind("<Control-c>", lambda e: window.focus_get().event_generate("<<Copy>>"))
    window.bind("<Control-v>", lambda e: window.focus_get().event_generate("<<Paste>>"))
    window.bind("<Control-x>", lambda e: window.focus_get().event_generate("<<Cut>>"))


# ============================================================
# SHORTCUTS
# ============================================================
def bind_windows_shortcuts(widget):
    """Ctrl+C/V/X/A على أي widget"""
    def _do_copy(e=None):
        try: widget.event_generate("<<Copy>>")
        except Exception: pass
        return "break"

    def _do_paste(e=None):
        try: widget.event_generate("<<Paste>>")
        except Exception: pass
        return "break"

    def _do_cut(e=None):
        try: widget.event_generate("<<Cut>>")
        except Exception: pass
        return "break"

    def _do_select_all(e=None):
        try:
            widget.select_range(0, "end")
            widget.icursor("end")
        except Exception:
            try: widget.tag_add("sel", "1.0", "end")
            except Exception: pass
        return "break"

    widget.bind("<Control-c>", _do_copy)
    widget.bind("<Control-C>", _do_copy)
    widget.bind("<Control-v>", _do_paste)
    widget.bind("<Control-V>", _do_paste)
    widget.bind("<Control-x>", _do_cut)
    widget.bind("<Control-X>", _do_cut)
    widget.bind("<Control-a>", _do_select_all)
    widget.bind("<Control-A>", _do_select_all)
    return widget


# ============================================================
# SEARCHABLE COMBOBOX
# ============================================================
def make_searchable_combobox(parent, values=None, width=30, on_select=None):
    """
    [SMART_COMBO_REAL_v1] Combobox ذكي حقيقي — يقبل الكتابة والفلترة.
    
    - typing → filters live
    - Enter → selects first match
    - Esc → closes dropdown
    - on_select → يمرر (value, display)
    """
    cb = ttk.Combobox(parent, width=width, state="normal")
    display_values = []
    mapping = {}
    if values:
        for v in values:
            if isinstance(v, (tuple, list)) and len(v) == 2:
                display, val = v
                display_values.append(str(display))
                mapping[str(display)] = val
            else:
                display_values.append(str(v))
                mapping[str(v)] = v
    cb["values"] = display_values
    cb._all_values = list(display_values)
    cb._mapping = mapping

    def _filter_by_text(typed):
        if not typed or not typed.strip():
            cb["values"] = cb._all_values
            return
        typed_lower = typed.strip().lower()
        filtered = [v for v in cb._all_values if typed_lower in v.lower()]
        cb["values"] = filtered if filtered else cb._all_values

    def _on_key_release(event):
        # تجاوز مفاتيح التنقل والتحكم
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab",
                            "Left", "Right", "Home", "End",
                            "Prior", "Next", "Shift_L", "Shift_R",
                            "Control_L", "Control_R", "Alt_L", "Alt_R"):
            return
        if event.state & 0x4:  # Ctrl
            return
        if event.state & 0x8:  # Alt
            return
        _filter_by_text(cb.get())

    def _on_return(event):
        # Enter → اختر أول نتيجة
        if cb["values"]:
            first = cb["values"][0] if isinstance(cb["values"], (list, tuple)) else None
            if first:
                cb.set(first)
                _on_select()
        return "break"

    def _on_focus_out(event):
        # عند مغادرة الحقل، عرض كل القيم مرة أخرى
        cb["values"] = cb._all_values

    def _on_select(event=None):
        if on_select:
            disp = cb.get()
            val = cb._mapping.get(disp, disp)
            try:
                on_select(val)
            except Exception:
                pass

    cb.bind("<KeyRelease>", _on_key_release)
    cb.bind("<Return>", _on_return)
    cb.bind("<<ComboboxSelected>>", _on_select)
    cb.bind("<FocusOut>", _on_focus_out)
    return cb


def enable_combobox_autocomplete(combobox):
    """تفعيل الـ autocomplete للـ combobox"""
    combobox.configure(state="normal")
    original_values = list(combobox["values"])

    def _on_key_release(event):
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab"):
            return
        typed = combobox.get().strip()
        if typed == "":
            combobox["values"] = original_values
        else:
            filtered = [item for item in original_values if typed.lower() in str(item).lower()]
            combobox["values"] = filtered

    combobox._original_values = original_values
    combobox.bind("<KeyRelease>", _on_key_release)


def enable_arabic_keyboard(widget):
    """تفعيل الكيبورد العربي"""
    bind_windows_shortcuts(widget)


# ============================================================
# CONTEXT MENU
# ============================================================
def add_context_menu(widget, buttons):
    """
    Right-click menu موحد

    buttons: list of (text, command) أو (text, None) للـ separator
    """
    menu = tk.Menu(widget, tearoff=0)
    for item in buttons:
        text, cmd = item[0], item[1]
        if cmd is None:
            menu.add_separator()
        else:
            menu.add_command(label=text, command=cmd)

    def _show(event):
        # تحديد الصف اللي تحت الماوس
        try:
            row = widget.identify_row(event.y)
            if row:
                widget.selection_set(row)
        except Exception:
            pass
        menu.tk_popup(event.x_root, event.y_root)

    widget.bind("<Button-3>", _show)
    return menu


# ============================================================
# EVENTS
# ============================================================
def bind_double_click_edit(widget, callback):
    """ربط الدبل كليك بالتعديل"""
    widget.bind("<Double-1>", lambda e: callback())


def attach_standard_events(tree, edit_cb=None, delete_cb=None,
                           print_cb=None, post_cb=None, refresh_cb=None,
                           add_cb=None):
    """
    ربط الأحداث القياسية لـ Treeview:
    - Double-click → edit_cb
    - Right-click → context menu
    - Delete key → delete_cb
    - Ctrl+P → print_cb
    - F5 → refresh_cb
    - Ctrl+N → add_cb
    """
    if edit_cb:
        tree.bind("<Double-1>", lambda e: edit_cb())
        tree.bind("<Return>", lambda e: edit_cb())

    if delete_cb:
        tree.bind("<Delete>", lambda e: delete_cb())

    if print_cb:
        tree.bind("<Control-p>", lambda e: print_cb())
        tree.bind("<Control-P>", lambda e: print_cb())

    if refresh_cb:
        tree.bind("<F5>", lambda e: refresh_cb())

    if add_cb:
        tree.bind("<Control-n>", lambda e: add_cb())
        tree.bind("<Control-N>", lambda e: add_cb())

    # Context Menu
    ctx_buttons = []
    if add_cb: ctx_buttons.append(("➕ إضافة", add_cb))
    if edit_cb: ctx_buttons.append(("✏️ تعديل", edit_cb))
    if delete_cb: ctx_buttons.append(("🗑️ حذف", delete_cb))
    if print_cb: ctx_buttons.append(("🖨️ معاينة طباعة", print_cb))
    if post_cb: ctx_buttons.append(("✅ ترحيل", post_cb))
    if ctx_buttons:
        ctx_buttons.append(("-" * 20, None))
    if refresh_cb: ctx_buttons.append(("🔄 تحديث", refresh_cb))

    if ctx_buttons:
        add_context_menu(tree, ctx_buttons)


# ============================================================
# CODE GENERATION
# ============================================================
def generate_code_safe(table, prefix, company_id=1, pad=4):
    """
    توليد كود تسلسلي آمن.

    يستخدم MAX(SUBSTR(code, len(prefix)+1)) بدل MAX(id)
    لتجنب التعارض لو تم حذف آخر سجل.

    مثال: generate_code_safe('partners', 'CUST-') → 'CUST-0001'
    """
    from core.db import get_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info("{table}")')
        cols = [r["name"] for r in cur.fetchall()]
        has_company = "company_id" in cols
        has_code = "code" in cols

        if not has_code:
            cur.execute(f'SELECT MAX(id) FROM "{table}"')
            max_n = cur.fetchone()[0] or 0
        else:
            plen = len(prefix)
            if has_company:
                cur.execute(
                    f'SELECT MAX(CAST(SUBSTR(code, ?) AS INTEGER)) '
                    f'FROM "{table}" WHERE company_id=? AND code LIKE ?',
                    (plen + 1, company_id, prefix + '%')
                )
            else:
                cur.execute(
                    f'SELECT MAX(CAST(SUBSTR(code, ?) AS INTEGER)) '
                    f'FROM "{table}" WHERE code LIKE ?',
                    (plen + 1, prefix + '%')
                )
            max_n = cur.fetchone()[0] or 0

        return prefix + str(int(max_n) + 1).zfill(pad)
    finally:
        conn.close()


# ============================================================
# TABS
# ============================================================
def enable_tab_drag_drop(notebook):
    """تفعيل سحب وإفلات التابات"""
    drag_data = {"x": 0, "y": 0, "tab": None}

    def on_press(event):
        try:
            drag_data["tab"] = notebook.tk.call(
                notebook._w, "identify", "tab", event.x, event.y
            )
        except Exception:
            drag_data["tab"] = None
        drag_data["x"] = event.x
        drag_data["y"] = event.y

    def on_motion(event):
        if drag_data["tab"] is None:
            return
        if abs(event.x - drag_data["x"]) > 20 or abs(event.y - drag_data["y"]) > 20:
            try:
                new_tab_index = notebook.tk.call(
                    notebook._w, "identify", "tab", event.x, event.y
                )
                if new_tab_index != "" and new_tab_index != drag_data["tab"]:
                    new_tab_index = int(new_tab_index)
                    old_tab_index = int(drag_data["tab"])
                    notebook.insert(new_tab_index, notebook.tabs()[old_tab_index])
                    drag_data["tab"] = new_tab_index
                    drag_data["x"] = event.x
                    drag_data["y"] = event.y
            except Exception:
                pass

    def on_release(event):
        drag_data["tab"] = None

    notebook.bind("<ButtonPress-1>", on_press)
    notebook.bind("<B1-Motion>", on_motion)
    notebook.bind("<ButtonRelease-1>", on_release)


# ============================================================
# STANDARD SCREEN
# ============================================================
def build_standard_screen(parent, title, refresh_cb,
                          add_cb=None, edit_cb=None, delete_cb=None,
                          print_cb=None, post_cb=None,
                          search_cb=None, extra_buttons=None):
    """
    يبني شاشة معيارية مع أزرار ذكية (طباعة وترحيل تعمل تلقائياً).
    """
    c = COLORS

    # 1. Header
    header = tk.Frame(parent, bg=c["primary"], height=50)
    header.pack(fill="x")
    header.pack_propagate(False)
    tk.Label(
        header, text=title, bg=c["primary"], fg="white",
        font=("Arial", 16, "bold")
    ).pack(side="right", padx=20, pady=10)

    # 2. Toolbar
    toolbar = tk.Frame(parent, bg=c["bg"])
    toolbar.pack(fill="x", padx=10, pady=8)

    # Search (left)
    search_var = tk.StringVar()
    if search_cb:
        tk.Label(toolbar, text="🔍 بحث:", bg=c["bg"]).pack(side="left", padx=4)
        search_entry = tk.Entry(toolbar, textvariable=search_var, width=30)
        search_entry.pack(side="left", padx=4)
        bind_windows_shortcuts(search_entry)
        search_var.trace_add("write", lambda *a: search_cb(search_var.get()))

    # Refresh (left)
    make_button(toolbar, "🔄 تحديث", refresh_cb, "primary", width=12).pack(side="left", padx=4)

    # 3. Treeview container (ننشئه هنا لكي نتمكن من الوصول إليه في دوال الأزرار)
    tree_frame = tk.Frame(parent, bg=c["bg"])
    tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

    # دوال مساعدة للأزرار الافتراضية
    def _find_tree():
        for widget in tree_frame.winfo_children():
            if isinstance(widget, ttk.Treeview):
                return widget
        return None

    def _default_print():
        tree = _find_tree()
        if not tree:
            return messagebox.showinfo("تنبيه", "لا توجد بيانات في الجدول لطباعتها.", parent=parent)
            
        try:
            from printing.report_base import export_tree_to_pdf
            import os
            
            # التحقق من وجود سجلات محددة
            selected = tree.selection()
            
            if not selected:
                # إذا لم يتم تحديد شيء، نسأل المستخدم
                if len(tree.get_children()) > 50:
                    ans = messagebox.askyesno("تنبيه", f"أنت لم تحدد أي سطر.\nهل تريد طباعة كل السجلات ({len(tree.get_children())} سجل)؟", parent=parent)
                    if not ans: return
                else:
                    pass # إذا كانت السجلات قليلة، نطبعها كلها مباشرة
                    
            pdf_path = export_tree_to_pdf(tree, title, "report", 1)
            
            if pdf_path and os.path.exists(pdf_path):
                os.startfile(pdf_path)
            else:
                messagebox.showwarning("تنبيه", "لم يتم إنشاء الملف أو لا توجد بيانات.", parent=parent)
                
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", f"تعذر إنتاج PDF:\n{e}", parent=parent)

    def _default_post():
        messagebox.showinfo("تنبيه", "هذا النوع من الشاشات لا يحتاج إلى ترحيل محاسبي.", parent=parent)

    # استخدام الدوال الممررة أو الدوال الافتراضية
    final_print_cb = print_cb if print_cb else _default_print
    final_post_cb = post_cb if post_cb else _default_post

    # [BUTTONS_FIX_V4] الترتيب العربي الصحيح + منع أخطاء None
    action_frame = tk.Frame(toolbar, bg=c["bg"])
    action_frame.pack(side="right", padx=5)

    def _safe_btn(label, cb, color, width=8):
        # ننشئ الزر دائماً، حتى لو لم توجد الدالة (نعطله فقط)
        btn = make_button(action_frame, label, cb, color, width=width)
        if cb is None:
            btn.configure(state="disabled", bg="#cccccc")
        return btn

    # الترتيب يبدأ من اليمين: إضافة -> تعديل -> حذف -> أزرار إضافية -> طباعة -> ترحيل
    _safe_btn("➕ إضافة", add_cb, "success", width=8).pack(side="right", padx=2)
    _safe_btn("✏️ تعديل", edit_cb, "warning", width=8).pack(side="right", padx=2)
    _safe_btn("🗑️ حذف", delete_cb, "danger", width=8).pack(side="right", padx=2)
    
    if extra_buttons:
        for btn_text, btn_cmd, btn_color in extra_buttons:
            make_button(action_frame, btn_text, btn_cmd, btn_color, width=9).pack(side="right", padx=2)
            
    _safe_btn("🖨️ طباعة", final_print_cb, "info", width=8).pack(side="right", padx=2)
    _safe_btn("✅ ترحيل", final_post_cb, "info", width=8).pack(side="right", padx=2)

    # 4. Status bar
    status_frame = tk.Frame(parent, bg=c["bg"])
    status_frame.pack(fill="x", side="bottom")
    status_label = tk.Label(
        status_frame, text="جاهز", bg=c["bg"], fg=c["text_muted"],
        font=("Arial", 9), anchor="w", padx=10,
    )
    status_label.pack(fill="x", pady=4)

    return {
        "header": header,
        "toolbar": toolbar,
        "search_var": search_var,
        "tree_frame": tree_frame,
        "status_label": status_label,
    }

# ============================================================
# PREVIEW
# ============================================================
def show_preview(parent, pdf_path, title="معاينة الطباعة", on_export_excel=None):
    """عرض معاينة PDF"""
    try:
        from printing.preview_window import PrintPreviewWindow
        return PrintPreviewWindow(
            parent,
            pdf_path=pdf_path,
            title=title,
            on_export_excel=on_export_excel,
        )
    except Exception as e:
        messagebox.showerror("خطأ", f"تعذر فتح المعاينة:\n{e}")
        return None


# ============================================================
# SEARCH BAR
# ============================================================
def build_search_bar(parent, on_search_cb):
    """شريط بحث موحد (منفصل)"""
    c = COLORS
    frame = tk.Frame(parent, bg=c["bg"])
    frame.pack(fill="x", padx=10, pady=5)
    tk.Label(frame, text="🔍 بحث:", bg=c["bg"], font=("Arial", 10)).pack(side="right", padx=5)
    var = tk.StringVar()
    entry = tk.Entry(frame, textvariable=var, width=40)
    entry.pack(side="right", padx=5)
    bind_windows_shortcuts(entry)
    var.trace_add("write", lambda *a: on_search_cb(var.get()))
    return var, entry


# ============================================================
# VERIFICATION
# ============================================================
def verify_ui_helpers_module():
    """يتحقق إن كل الدوال موجودة"""
    required = [
        "get_colors", "get_status_color",
        "make_button", "make_label", "make_tree",
        "setup_dynamic_window", "enable_windows_features",
        "bind_windows_shortcuts",
        "make_searchable_combobox", "enable_combobox_autocomplete",
        "enable_arabic_keyboard",
        "add_context_menu", "bind_double_click_edit", "attach_standard_events",
        "generate_code_safe",
        "enable_tab_drag_drop",
        "build_standard_screen",
        "show_preview", "build_search_bar",
    ]
    missing = []
    for fn in required:
        if fn not in globals():
            missing.append(fn)
    return missing



def make_scrollable_notebook(parent, bg_color=None, height=600):
    """
    Creates a Notebook wrapped in a scrollable container.
    Shows a VISIBLE horizontal scrollbar below the tabs + Shift+Wheel scroll.

    Returns:
        (notebook, container_frame)
    """
    import tkinter as tk
    from tkinter import ttk

    if bg_color is None:
        bg_color = "#f0f0f0"

    container = tk.Frame(parent, bg=bg_color)

    # Notebook
    nb = ttk.Notebook(container)
    nb.pack(fill="both", expand=True)

    # Shift+Wheel handler for tab switching
    def _on_shift_wheel(event):
        try:
            current = nb.index(nb.select())
            n_tabs = len(nb.tabs())
            if event.delta > 0:
                new_idx = max(0, current - 1)
            else:
                new_idx = min(n_tabs - 1, current + 1)
            if new_idx != current:
                nb.select(new_idx)
        except Exception:
            pass

    nb.bind("<Shift-MouseWheel>", _on_shift_wheel)
    nb.bind("<Shift-Button-4>", lambda e: nb.select(max(0, nb.index(nb.select()) - 1)))
    nb.bind("<Shift-Button-5>", lambda e: nb.select(min(len(nb.tabs()) - 1, nb.index(nb.select()) + 1)))

    return nb, container


def add_h_scrollbar_to_tree(tree_widget, parent_frame, bg_color=None):
    """
    Adds a horizontal scrollbar to a Treeview widget.
    The tree should be packed with side='right' (not fill='both').
    This adds a scrollbar at the bottom of parent_frame.
    """
    import tkinter as tk
    from tkinter import ttk

    if bg_color is None:
        bg_color = "#f0f0f0"

    h_scroll = ttk.Scrollbar(parent_frame, orient="horizontal", command=tree_widget.xview)
    h_scroll.pack(side="bottom", fill="x")
    tree_widget.configure(xscrollcommand=h_scroll.set)
    return h_scroll

