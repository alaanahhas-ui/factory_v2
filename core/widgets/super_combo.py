# -*- coding: utf-8 -*-
"""
SuperCombo v3 — supermarket-style searchable dropdown widget.
"""
import tkinter as tk


class SuperCombo(tk.Frame):
    def __init__(self, master=None, values=None, textvariable=None,
                 state="normal", width=20, height=10,
                 postcommand=None, **kw):

        super().__init__(master, **kw)

        self._all_values = [str(v) for v in (values or [])]
        self._var = textvariable if textvariable is not None else tk.StringVar()
        self._mapping = {}
        self._max_dropdown_items = height

        # Entry
        self._entry = tk.Entry(
            self, textvariable=self._var, width=width,
            font=("Segoe UI", 10), relief="solid", bd=1,
        )
        self._entry.pack(side="left", fill="both", expand=True)

        # Arrow
        self._arrow = tk.Label(
            self, text="▼", bg="#f0f0f0", width=2,
            font=("Arial", 8), cursor="hand2",
        )
        self._arrow.pack(side="right", fill="y")

        # Popup
        self._popup = None
        self._listbox = None
        self._current_filtered = []
        self._suppress_trace = False
        self._post_command = postcommand

        # Bindings
        self._var.trace_add("write", self._on_var_change)
        self._entry.bind("<KeyPress>", self._on_keypress, add="+")
        self._entry.bind("<KeyRelease>", self._on_keyrelease, add="+")
        self._entry.bind("<Down>", self._on_down, add="+")
        self._entry.bind("<Up>", self._on_up, add="+")
        self._entry.bind("<Return>", self._on_enter, add="+")
        self._entry.bind("<Escape>", self._on_escape, add="+")
        self._entry.bind("<FocusIn>", self._on_focus, add="+")
        self._entry.bind("<FocusOut>", self._on_blur, add="+")
        self._arrow.bind("<Button-1>", self._toggle, add="+")
        
        # Force focus on any click within the widget frame
        self.bind("<Button-1>", lambda e: self._entry.focus_set())

    # --- SearchableCombobox API Compatibility ---
    def set_items(self, items):
        """items: list of (id, label)"""
        self._mapping = {str(label): item_id for item_id, label in items}
        self._all_values = list(self._mapping.keys())
        self.configure(values=self._all_values)

    def set_selected_id(self, item_id):
        for label, id_val in self._mapping.items():
            if str(id_val) == str(item_id):
                self.set(label)
                self._suppress_trace = True
                self._var.set(label)
                self._suppress_trace = False
                return

    def get_selected_id(self):
        if hasattr(self, "_mapping"):
            return self._mapping.get(self.get())
        return None
    # --------------------------------------------

    # --- Public API ---
    def get(self): return self._var.get()
    def set(self, value): self._var.set(value)
    
    def current(self, index=None):
        if index is None:
            try: return self._all_values.index(self._var.get())
            except ValueError: return -1
        if 0 <= index < len(self._all_values):
            self._suppress_trace = True
            self._var.set(self._all_values[index])
            self._suppress_trace = False

    def configure(self, cnf=None, **kw):
        if "values" in kw:
            self._all_values = [str(v) for v in (kw.pop("values") or [])]
        if "state" in kw:
            kw.pop("state") # Ignore state to allow typing
        if "textvariable" in kw:
            self._var = kw.pop("textvariable")
            self._entry.configure(textvariable=self._var)
        if "width" in kw:
            self._entry.configure(width=kw.pop("width"))
        return super().configure(cnf, **kw) if cnf or kw else None

    config = configure

    def bind(self, sequence=None, func=None, add=None):
        if sequence in ("<<ComboboxSelected>>", "<FocusOut>", "<FocusIn>",
                        "<KeyPress>", "<KeyRelease>", "<Return>", "<Escape>",
                        "<Down>", "<Up>"):
            return self._entry.bind(sequence, func, add)
        return super().bind(sequence, func, add)

    def __setitem__(self, key, value): self.configure(**{key: value})
    def __getitem__(self, key):
        if key == "values": return tuple(self._all_values)
        return super().__getitem__(key)

    # --- Events ---
    def _on_keypress(self, event):
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Left", "Right"):
            return
        self.after_idle(self._show_popup)

    def _on_keyrelease(self, event):
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Left", "Right"):
            return
        self._update_listbox_filter()

    def _on_var_change(self, *args):
        if self._suppress_trace: return
        if self._popup and self._listbox:
            self._update_listbox_filter()

    def _on_focus(self, event): pass # تم الإصلاح: لا تفتح القائمة تلقائياً
    def _on_blur(self, event): self.after(150, self._hide_popup_safe)

    def _on_down(self, event):
        if not self._popup: self._show_popup(); return "break"
        if self._listbox and self._listbox.size() > 0:
            cur = self._listbox.curselection()
            idx = (cur[0] + 1) if cur else 0
            if idx >= self._listbox.size(): idx = self._listbox.size() - 1
            self._listbox.selection_clear(0, tk.END)
            self._listbox.selection_set(idx)
            self._listbox.activate(idx)
            self._listbox.see(idx)
        return "break"

    def _on_up(self, event):
        if not self._popup: return "break"
        if self._listbox and self._listbox.size() > 0:
            cur = self._listbox.curselection()
            idx = (cur[0] - 1) if cur else 0
            if idx < 0: idx = 0
            self._listbox.selection_clear(0, tk.END)
            self._listbox.selection_set(idx)
            self._listbox.activate(idx)
            self._listbox.see(idx)
        return "break"

    def _on_enter(self, event):
        if self._listbox and self._popup:
            cur = self._listbox.curselection()
            if cur: self._commit(self._current_filtered[cur[0]]); return "break"
            if self._current_filtered: self._commit(self._current_filtered[0]); return "break"
        self._hide_popup()
        return "break"

    def _on_escape(self, event): self._hide_popup(); return "break"

    def _on_global_click(self, event):
        if not self._popup: return
        x, y = event.x_root, event.y_root
        px, py = self._popup.winfo_rootx(), self._popup.winfo_rooty()
        pw, ph = self._popup.winfo_width(), self._popup.winfo_height()
        ex, ey = self._entry.winfo_rootx(), self._entry.winfo_rooty()
        ew, eh = self._entry.winfo_width(), self._entry.winfo_height()
        
        in_popup = (px <= x <= px+pw) and (py <= y <= py+ph)
        in_entry = (ex <= x <= ex+ew) and (ey <= y <= ey+eh)
        
        if not in_popup and not in_entry:
            self._hide_popup()

    def _on_parent_move(self, event):
        self._hide_popup()

    def _toggle(self, event=None):
        if self._popup: self._hide_popup()
        else:
            self._show_popup()
            if self._listbox and self._listbox.size() > 0:
                self._listbox.focus_set()

    # --- Popup ---
    def _show_popup(self):
        if self._popup: self._update_listbox_filter(); return
        if self._post_command:
            try: self._post_command()
            except: pass

        self.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height()
        w = max(self.winfo_width(), 200)

        self._popup = tk.Toplevel(self)
        self._popup.wm_overrideredirect(True)
        try: self._popup.attributes("-topmost", True)
        except: pass

        frame = tk.Frame(self._popup, bg="#1f4e79", bd=0)
        frame.pack(fill="both", expand=True)

        self._listbox = tk.Listbox(
            frame, font=("Segoe UI", 10), selectbackground="#1f4e79", selectforeground="white",
            activestyle="none", exportselection=False, relief="solid", bd=1,
        )
        sb = tk.Scrollbar(frame, orient="vertical", command=self._listbox.yview)
        self._listbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._listbox.pack(side="left", fill="both", expand=True)

        self._listbox.bind("<ButtonRelease-1>", self._on_listbox_click)
        self._listbox.bind("<Return>", self._on_enter)
        self._listbox.bind("<Escape>", self._on_escape)
        self._listbox.bind("<Double-Button-1>", self._on_listbox_click)
        self._listbox.bind("<KeyPress>", self._on_listbox_keypress)

        self._popup.geometry(f"{w}x{20 * self._max_dropdown_items + 4}+{x}+{y}")
        self._popup.lift()
        self._update_listbox_filter()
        
        # Robust close: check focus periodically or on events
        self._popup.bind("<FocusOut>", self._on_popup_focus_out)
        self._entry.bind("<FocusOut>", self._on_entry_focus_out)
        self._popup.focus_set()
        
        # Bind global events to close popup
        try:
            self._root_bind_id = self.winfo_toplevel().bind("<Button-1>", self._on_global_click, add="+")
            self._parent_move_id = self.winfo_toplevel().bind("<Configure>", self._on_parent_move, add="+")
        except Exception:
            pass

    def _update_listbox_filter(self):
        if not self._popup or not self._listbox: return
        typed = self._var.get().strip().lower()
        filtered = [v for v in self._all_values if typed in v.lower()] if typed else list(self._all_values)

        self._listbox.delete(0, tk.END)
        for v in filtered: self._listbox.insert(tk.END, v)
        self._current_filtered = filtered

        if filtered:
            self._listbox.selection_clear(0, tk.END)
            self._listbox.selection_set(0)
            self._listbox.activate(0)
            self._listbox.see(0)

        try:
            h = min(len(filtered), self._max_dropdown_items) * 20 + 4
            if h < 22: h = 22
            x = self.winfo_rootx()
            y = self.winfo_rooty() + self.winfo_height()
            w = max(self.winfo_width(), 200)
            self._popup.geometry(f"{w}x{h}+{x}+{y}")
        except: pass

    def _on_listbox_click(self, event=None):
        if not self._listbox: return
        cur = self._listbox.curselection()
        if cur: self._commit(self._current_filtered[cur[0]])

    def _on_listbox_keypress(self, event):
        if event.keysym in ("Return", "Escape", "Up", "Down"): return
        if event.char and event.char.isprintable():
            self._entry.focus_set()
            self._entry.insert(tk.END, event.char)
            return "break"

    def _commit(self, value):
        self._suppress_trace = True
        try:
            old_state = self._entry.cget("state")
            self._entry.configure(state="normal")
            self._var.set(value)
            self._entry.configure(state=old_state)
            try: self._entry.icursor(tk.END)
            except: pass
        finally: self._suppress_trace = False
        self._hide_popup()
        try: self._entry.event_generate("<<ComboboxSelected>>")
        except: pass

    def _hide_popup_safe(self):
        try: focus = self.focus_get()
        except: focus = None
        if focus in (self._entry, self._listbox): return
        self._hide_popup()

    def _on_popup_focus_out(self, event):
        # Delay slightly to allow clicking inside the popup
        self.after(150, self._check_focus_loss)

    def _on_entry_focus_out(self, event):
        self.after(150, self._check_focus_loss)

    def _check_focus_loss(self):
        if not self._popup: return
        try:
            focused = self.winfo_toplevel().focus_get()
        except Exception:
            focused = None
        if focused not in (self._entry, self._listbox, self._popup):
            self._hide_popup()

    def _hide_popup(self):
        if self._popup:
            try: self._popup.destroy()
            except: pass
        self._popup = None
        self._listbox = None
        self._current_filtered = []

SmartCombo = SuperCombo
