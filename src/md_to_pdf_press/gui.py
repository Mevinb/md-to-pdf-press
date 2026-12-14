#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md2pdf_gui.py — Local Zero-Token Markdown-to-PDF Press Studio (Windows Desktop GUI)
===================================================================================
- 100% Offline · 0 Tokens · $0.00 Forever
- Native Windows Explorer Drag & Drop (WM_DROPFILES via Win32 shell32/user32 — zero extra pip packages)
- Supports single .md files, full recursive folders, batch individual PDFs, and merged indexed books
- Supports "--quick" mode for instant 1-click conversion from Windows Right-Click -> Send To menu
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

# Ensure local sibling import works regardless of working directory
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from md2pdf_engine import (
    ConvertOptions,
    ConvertResult,
    convert_batch,
    discover_markdown_files,
)


# Enable Crisp High-DPI Rendering on Windows 10/11
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# Win32 Native WM_DROPFILES Drag-and-Drop Hook (64-bit & 32-bit safe)
WM_DROPFILES = 0x0233
GWL_WNDPROC = -4
LRESULT = ctypes.c_ssize_t
WNDPROC_TYPE = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class Win32FileDropHook:
    """Hooks WM_DROPFILES on a Tkinter window handle so Explorer files/folders drop natively."""

    def __init__(self, widget: tk.Misc, on_drop_callback):
        self.widget = widget
        self.on_drop = on_drop_callback
        self._old_wndproc = None
        self._new_wndproc = None
        self._installed = False

    def install(self) -> bool:
        if sys.platform != "win32" or self._installed:
            return False
        try:
            self.widget.update_idletasks()
            hwnd = self.widget.winfo_id()
            shell32 = ctypes.windll.shell32
            user32 = ctypes.windll.user32

            shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
            shell32.DragAcceptFiles.restype = None

            shell32.DragQueryFileW.argtypes = [
                wintypes.HANDLE,
                wintypes.UINT,
                wintypes.LPWSTR,
                wintypes.UINT,
            ]
            shell32.DragQueryFileW.restype = wintypes.UINT

            shell32.DragFinish.argtypes = [wintypes.HANDLE]
            shell32.DragFinish.restype = None

            is_64 = sys.maxsize > 2**32
            set_wndproc = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW
            set_wndproc.argtypes = [wintypes.HWND, ctypes.c_int, WNDPROC_TYPE]
            set_wndproc.restype = LRESULT

            call_wndproc = user32.CallWindowProcW
            call_wndproc.argtypes = [
                LRESULT,
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            call_wndproc.restype = LRESULT

            def _wnd_proc(h_wnd, msg, w_param, l_param):
                if msg == WM_DROPFILES:
                    h_drop = wintypes.HANDLE(w_param)
                    count = shell32.DragQueryFileW(h_drop, 0xFFFFFFFF, None, 0)
                    paths: List[str] = []
                    for i in range(count):
                        length = shell32.DragQueryFileW(h_drop, i, None, 0) + 1
                        buf = ctypes.create_unicode_buffer(length)
                        shell32.DragQueryFileW(h_drop, i, buf, length)
                        if buf.value:
                            paths.append(buf.value)
                    shell32.DragFinish(h_drop)
                    if paths:
                        self.widget.after(10, lambda p=paths: self.on_drop(p))
                    return 0
                return call_wndproc(self._old_wndproc, h_wnd, msg, w_param, l_param)

            self._new_wndproc = WNDPROC_TYPE(_wnd_proc)
            shell32.DragAcceptFiles(hwnd, True)
            self._old_wndproc = set_wndproc(hwnd, GWL_WNDPROC, self._new_wndproc)
            self._installed = True
            return True
        except Exception:
            return False


# Palette — Editorial Press Desk (Dark Carbon + Warm Brass + Crisp Bone Ink)
BG_ROOT = "#0E1218"
BG_PANEL = "#151B24"
BG_ELEVATED = "#1C2430"
BG_CHIP_IDLE = "#1E2736"
BORDER_SUBTLE = "#283344"
BRASS_ACCENT = "#E09F1F"
BRASS_HOVER = "#F2B338"
INK_PRIMARY = "#ECF1F8"
INK_SECONDARY = "#9AA6B8"
INK_DARK = "#0D1117"
OK_GREEN = "#2EA043"
ERR_RED = "#F85149"


class PillToggleGroup(tk.Frame):
    """Tactile single-click press toggle pills (replaces clunky combobox dropdowns)."""

    def __init__(self, parent, options: List[tuple[str, str]], initial: str, on_change=None):
        super().__init__(parent, bg=BG_PANEL)
        self.options = options
        self.value = tk.StringVar(value=initial)
        self.on_change = on_change
        self.buttons: dict[str, tk.Button] = {}

        for idx, (val, label) in enumerate(options):
            btn = tk.Button(
                self,
                text=label,
                font=("Segoe UI Semibold", 9),
                bd=0,
                relief="flat",
                cursor="hand2",
                padx=13,
                pady=6,
                command=lambda v=val: self.select(v),
            )
            btn.pack(side="right", padx=(6 if idx < len(options) - 1 else 0, 0))
            self.buttons[val] = btn

        self._refresh_styles()

    def select(self, val: str):
        self.value.set(val)
        self._refresh_styles()
        if self.on_change:
            self.on_change(val)

    def get(self) -> str:
        return self.value.get()

    def _refresh_styles(self):
        cur = self.value.get()
        for val, btn in self.buttons.items():
            if val == cur:
                btn.configure(
                    bg=BRASS_ACCENT,
                    fg=INK_DARK,
                    activebackground=BRASS_HOVER,
                    activeforeground=INK_DARK,
                )
            else:
                btn.configure(
                    bg=BG_CHIP_IDLE,
                    fg=INK_SECONDARY,
                    activebackground=BG_ELEVATED,
                    activeforeground=INK_PRIMARY,
                )


class Md2PdfStudioApp:
    def __init__(
        self,
        root: tk.Tk,
        initial_inputs: Optional[List[str]] = None,
        auto_run_quick: bool = False,
        cli_cfg: Optional[Dict[str, Any]] = None,
    ):
        self.root = root
        self.auto_run_quick = auto_run_quick
        self.cli_cfg = cli_cfg or {}
        self.root.title("MD → PDF Press Studio (0 Tokens · Offline)")
        self.root.configure(bg=BG_ROOT)
        self.root.geometry("940x690")
        self.root.minsize(820, 610)

        icon_path = SCRIPT_DIR.parent / "assets" / "md2pdf.ico"
        if icon_path.is_file():
            try:
                self.root.iconbitmap(str(icon_path))
            except Exception:
                pass

        self.files: List[Path] = []
        self.last_output_folder: Optional[Path] = None
        self.is_converting = False

        self.var_page_nums = tk.BooleanVar(value=not bool(self.cli_cfg.get("no_page_numbers", False)))
        self.var_cover_toc = tk.BooleanVar(value=bool(self.cli_cfg.get("cover_toc", False)))
        self.var_recursive = tk.BooleanVar(value=not bool(self.cli_cfg.get("no_recursive", False)))

        self._configure_ttk_styles()
        self._build_ui()

        # Apply optional CLI presets onto the live Studio toggle pills
        if self.cli_cfg.get("theme") in ("light", "dark"):
            self.grp_theme.select(self.cli_cfg["theme"])
        if self.cli_cfg.get("orientation") in ("portrait", "landscape"):
            self.grp_orient.select(self.cli_cfg["orientation"])
        if self.cli_cfg.get("mode") in ("individual", "merged", "both"):
            self.grp_mode.select(self.cli_cfg["mode"])
            if self.cli_cfg.get("cover_toc"):
                self.var_cover_toc.set(True)

        # Install native Windows Explorer Drag & Drop on root window
        self.drop_hook = Win32FileDropHook(self.root, self.on_files_dropped)
        self.root.after(80, self.drop_hook.install)

        if initial_inputs:
            self.add_inputs(initial_inputs)
            if (self.auto_run_quick or self.cli_cfg.get("auto_convert")) and self.files:
                self._bring_to_front()
                self.root.after(240, self.start_conversion)

    def _bring_to_front(self):
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(450, lambda: self.root.attributes("-topmost", False))
        except Exception:
            pass

    def _configure_ttk_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Press.Treeview",
            background=BG_PANEL,
            foreground=INK_PRIMARY,
            fieldbackground=BG_PANEL,
            borderwidth=0,
            rowheight=29,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Press.Treeview.Heading",
            background=BG_ELEVATED,
            foreground=BRASS_ACCENT,
            borderwidth=0,
            relief="flat",
            font=("Segoe UI Semibold", 9),
            padding=(8, 6),
        )
        style.map(
            "Press.Treeview",
            background=[("selected", "#263449")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.configure(
            "Brass.Horizontal.TProgressbar",
            troughcolor=BG_PANEL,
            background=BRASS_ACCENT,
            bordercolor=BG_PANEL,
            lightcolor=BRASS_ACCENT,
            darkcolor=BRASS_ACCENT,
            thickness=8,
        )

    def _build_ui(self):
        # 1. Top Masthead Bar
        hdr = tk.Frame(self.root, bg=BG_ROOT, padx=22, pady=15)
        hdr.pack(fill="x")

        badge = tk.Label(
            hdr,
            text="⚡ 100% OFFLINE · 0 TOKENS · $0.00",
            bg="#1F291E",
            fg="#6EE7B7",
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
        )
        badge.pack(side="left", anchor="n")

        title_box = tk.Frame(hdr, bg=BG_ROOT)
        title_box.pack(side="right")
        tk.Label(
            title_box,
            text="MD → PDF PRESS STUDIO",
            bg=BG_ROOT,
            fg=INK_PRIMARY,
            font=("Segoe UI Black", 16),
            anchor="e",
        ).pack(anchor="e")
        tk.Label(
            title_box,
            text="محوّل Markdown المحلي الفوري — دعم كامل للعربية RTL ومخططات Mermaid والجداول والصور",
            bg=BG_ROOT,
            fg=INK_SECONDARY,
            font=("Segoe UI", 9),
            anchor="e",
        ).pack(anchor="e", pady=(2, 0))

        # Thin brass rule under header
        tk.Frame(self.root, bg=BRASS_ACCENT, height=2).pack(fill="x", padx=22)

        # 2. Drop Zone + Toolbar Card
        drop_card = tk.Frame(
            self.root,
            bg=BG_PANEL,
            highlightbackground=BRASS_ACCENT,
            highlightthickness=1,
            padx=16,
            pady=12,
        )
        drop_card.pack(fill="x", padx=22, pady=(14, 10))

        drop_top = tk.Frame(drop_card, bg=BG_PANEL)
        drop_top.pack(fill="x")

        tk.Label(
            drop_top,
            text="📥 اسحب وأفلت ملفات .md أو مجلداً كاملاً هنا في أي مكان داخل النافذة",
            bg=BG_PANEL,
            fg=BRASS_ACCENT,
            font=("Segoe UI Semibold", 10),
        ).pack(side="right")

        btn_bar = tk.Frame(drop_top, bg=BG_PANEL)
        btn_bar.pack(side="left")

        self._make_tool_btn(btn_bar, "+ إضافة ملفات .md", self.pick_files).pack(side="right", padx=(6, 0))
        self._make_tool_btn(btn_bar, "📁 إضافة مجلد كامل", self.pick_folder).pack(side="right", padx=(6, 0))
        self._make_tool_btn(btn_bar, "مسح القائمة", self.clear_files, muted=True).pack(side="right")

        # 3. File Queue Ledger (Treeview)
        table_wrap = tk.Frame(
            self.root,
            bg=BG_PANEL,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
        )
        table_wrap.pack(fill="both", expand=True, padx=22, pady=(0, 10))

        cols = ("status", "size", "folder", "name", "idx")
        self.tree = ttk.Treeview(
            table_wrap,
            columns=cols,
            show="headings",
            style="Press.Treeview",
            selectmode="extended",
        )
        self.tree.heading("idx", text="#")
        self.tree.heading("name", text="ملف Markdown")
        self.tree.heading("folder", text="المجلد")
        self.tree.heading("size", text="الحجم")
        self.tree.heading("status", text="الحالة")

        self.tree.column("idx", width=42, anchor="center", stretch=False)
        self.tree.column("name", width=290, anchor="e")
        self.tree.column("folder", width=270, anchor="e")
        self.tree.column("size", width=85, anchor="center", stretch=False)
        self.tree.column("status", width=165, anchor="center", stretch=False)

        vsb = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)
        self.tree.bind("<Double-1>", self._on_row_double_click)
        self.tree.bind("<Delete>", self._remove_selected_rows)

        # 4. Press Controls Panel (Theme, Orientation, Output Mode, Book Extras)
        ctrl = tk.Frame(
            self.root,
            bg=BG_PANEL,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=16,
            pady=12,
        )
        ctrl.pack(fill="x", padx=22, pady=(0, 12))

        # Row 1: Theme + Page Orientation
        r1 = tk.Frame(ctrl, bg=BG_PANEL)
        r1.pack(fill="x", pady=(0, 9))

        tk.Label(
            r1, text=":القالب البصري", bg=BG_PANEL, fg=INK_PRIMARY, font=("Segoe UI Semibold", 9)
        ).pack(side="right", padx=(10, 0))
        self.grp_theme = PillToggleGroup(
            r1,
            options=[
                ("light", "☀ فاتح تحريري (للطباعة والقراءة)"),
                ("dark", "🌙 داكن عصري (للشاشات)"),
            ],
            initial="light",
        )
        self.grp_theme.pack(side="right")

        tk.Label(
            r1, text=":اتجاه الصفحة", bg=BG_PANEL, fg=INK_PRIMARY, font=("Segoe UI Semibold", 9)
        ).pack(side="right", padx=(22, 10))
        self.grp_orient = PillToggleGroup(
            r1,
            options=[
                ("portrait", "A4 عمودي"),
                ("landscape", "A4 أفقي (للجداول العريضة)"),
            ],
            initial="portrait",
        )
        self.grp_orient.pack(side="right")

        # Row 2: Output Mode
        r2 = tk.Frame(ctrl, bg=BG_PANEL)
        r2.pack(fill="x", pady=(0, 8))

        tk.Label(
            r2, text=":طريقة الإخراج", bg=BG_PANEL, fg=INK_PRIMARY, font=("Segoe UI Semibold", 9)
        ).pack(side="right", padx=(10, 0))
        self.grp_mode = PillToggleGroup(
            r2,
            options=[
                ("individual", "📄 PDF مستقل لكل ملف"),
                ("merged", "📚 دمج في كتاب PDF واحد مفهرس"),
                ("both", "⭐ الاثنان معاً (مستقل + كتاب مجمّع)"),
            ],
            initial="individual",
            on_change=self._on_mode_changed,
        )
        self.grp_mode.pack(side="right")

        # Row 3: Checkboxes
        r3 = tk.Frame(ctrl, bg=BG_PANEL)
        r3.pack(fill="x")

        chk_cfg = dict(
            bg=BG_PANEL,
            fg=INK_SECONDARY,
            selectcolor=BG_ELEVATED,
            activebackground=BG_PANEL,
            activeforeground=INK_PRIMARY,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        tk.Checkbutton(
            r3,
            text="ترقيم الصفحات + فهرس علامات PDF الجانبي (Bookmarks)",
            variable=self.var_page_nums,
            **chk_cfg,
        ).pack(side="right", padx=(0, 14))

        tk.Checkbutton(
            r3,
            text="إضافة صفحة غلاف وفهرس محتويات تلقائي (Cover + TOC)",
            variable=self.var_cover_toc,
            **chk_cfg,
        ).pack(side="right", padx=(0, 14))

        tk.Checkbutton(
            r3,
            text="فحص المجلدات الفرعية تلقائياً",
            variable=self.var_recursive,
            **chk_cfg,
        ).pack(side="right")

        # 5. Bottom Action & Progress Bar
        bot = tk.Frame(self.root, bg=BG_ROOT, padx=22, pady=4)
        bot.pack(fill="x", pady=(0, 12))

        self.progress = ttk.Progressbar(
            bot, orient="horizontal", mode="determinate", style="Brass.Horizontal.TProgressbar"
        )
        self.progress.pack(fill="x", pady=(0, 10))

        act_row = tk.Frame(bot, bg=BG_ROOT)
        act_row.pack(fill="x")

        self.btn_convert = tk.Button(
            act_row,
            text="⚡ تحويل الآن إلى PDF (0 Tokens)",
            bg=BRASS_ACCENT,
            fg=INK_DARK,
            activebackground=BRASS_HOVER,
            activeforeground=INK_DARK,
            font=("Segoe UI Bold", 11),
            bd=0,
            relief="flat",
            cursor="hand2",
            padx=24,
            pady=9,
            command=self.start_conversion,
        )
        self.btn_convert.pack(side="right")

        self.btn_open_dir = tk.Button(
            act_row,
            text="📂 فتح مجلد الـ PDF",
            bg=BG_ELEVATED,
            fg=INK_PRIMARY,
            activebackground=BORDER_SUBTLE,
            activeforeground=INK_PRIMARY,
            font=("Segoe UI Semibold", 9),
            bd=0,
            relief="flat",
            cursor="hand2",
            padx=14,
            pady=9,
            state="disabled",
            command=self.open_last_folder,
        )
        self.btn_open_dir.pack(side="right", padx=(0, 10))

        self.lbl_status = tk.Label(
            act_row,
            text="جاهز — أضف أو اسحب ملفات Markdown للبدء (يعمل 100% أوفلاين بدون إنترنت)",
            bg=BG_ROOT,
            fg=INK_SECONDARY,
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.lbl_status.pack(side="left", fill="x", expand=True)

    def _make_tool_btn(self, parent, text: str, command, muted: bool = False) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            bg=BG_CHIP_IDLE if muted else BG_ELEVATED,
            fg=INK_SECONDARY if muted else INK_PRIMARY,
            activebackground=BORDER_SUBTLE,
            activeforeground=INK_PRIMARY,
            font=("Segoe UI Semibold", 9),
            bd=0,
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=5,
            command=command,
        )

    def _on_mode_changed(self, mode_val: str):
        if mode_val in ("merged", "both"):
            self.var_cover_toc.set(True)

    def on_files_dropped(self, raw_paths: List[str]):
        self.add_inputs(raw_paths)

    def pick_files(self):
        selected = filedialog.askopenfilenames(
            title="اختر ملفات Markdown",
            filetypes=[("Markdown Files", "*.md *.markdown"), ("All Files", "*.*")],
        )
        if selected:
            self.add_inputs(list(selected))

    def pick_folder(self):
        folder = filedialog.askdirectory(title="اختر مجلداً يحتوي على ملفات Markdown")
        if folder:
            self.add_inputs([folder])

    def add_inputs(self, inputs: List[str]):
        discovered = discover_markdown_files(inputs, recursive=self.var_recursive.get())
        existing = {str(p).lower() for p in self.files}
        added = 0
        for f in discovered:
            k = str(f).lower()
            if k not in existing:
                existing.add(k)
                self.files.append(f)
                added += 1

        if len(self.files) > 1 and self.grp_mode.get() == "individual":
            # Keep user's mode, just update status cleanly
            pass

        self._refresh_table()
        if added > 0:
            self.lbl_status.configure(
                text=f"تمت إضافة {added} ملف — الإجمالي في القائمة: {len(self.files)} ملف Markdown",
                fg=INK_PRIMARY,
            )
        else:
            self.lbl_status.configure(
                text="لم يتم العثور على ملفات .md جديدة في المسار المحدد.",
                fg=INK_SECONDARY,
            )

    def clear_files(self):
        if self.is_converting:
            return
        self.files.clear()
        self._refresh_table()
        self.progress["value"] = 0
        self.lbl_status.configure(text="تم مسح القائمة.", fg=INK_SECONDARY)

    def _remove_selected_rows(self, _event=None):
        if self.is_converting:
            return
        sel = self.tree.selection()
        if not sel:
            return
        indices = sorted([int(self.tree.item(item, "values")[4]) - 1 for item in sel], reverse=True)
        for idx in indices:
            if 0 <= idx < len(self.files):
                self.files.pop(idx)
        self._refresh_table()

    def _on_row_double_click(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(self.tree.item(sel[0], "values")[4]) - 1
        if 0 <= idx < len(self.files):
            pdf_candidate = self.files[idx].with_suffix(".pdf")
            target = pdf_candidate if pdf_candidate.is_file() else self.files[idx]
            try:
                os.startfile(str(target))
            except Exception:
                pass

    def _refresh_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for idx, f in enumerate(self.files, start=1):
            kb = f.stat().st_size / 1024.0 if f.exists() else 0.0
            pdf_exists = f.with_suffix(".pdf").is_file()
            status = "جاهز (يوجد PDF سابق)" if pdf_exists else "جاهز للتحويل"
            self.tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(status, f"{kb:,.1f} KB", f.parent.name, f.name, str(idx)),
            )

    def start_conversion(self):
        if self.is_converting:
            return
        if not self.files:
            messagebox.showinfo("MD → PDF Studio", "المرجو إضافة أو سحب ملف Markdown (.md) واحد على الأقل.")
            return

        self.is_converting = True
        self.btn_convert.configure(state="disabled", text="⏳ جاري التحويل محلياً...")
        self.progress["value"] = 2

        opts = ConvertOptions(
            theme=self.grp_theme.get(),
            orientation=self.grp_orient.get(),
            paper="A4",
            direction="auto",
            page_numbers=self.var_page_nums.get(),
            include_cover=self.var_cover_toc.get(),
            include_toc=self.var_cover_toc.get(),
            book_title=self.cli_cfg.get("title"),
            book_subtitle=self.cli_cfg.get("subtitle"),
        )
        mode = self.grp_mode.get()
        files_snapshot = list(self.files)
        merged_out = Path(self.cli_cfg["merged_out"]) if self.cli_cfg.get("merged_out") else None
        out_dir = Path(self.cli_cfg["out_dir"]) if self.cli_cfg.get("out_dir") else None

        def _worker():
            t_start = time.perf_counter()

            def _on_prog(done: int, total: int, msg: str):
                pct = (done / max(1, total)) * 100.0
                self.root.after(0, lambda p=pct, m=msg: self._update_progress_ui(p, m))

            try:
                results = convert_batch(
                    md_files=files_snapshot,
                    opts=opts,
                    mode=mode,
                    merged_output=merged_out,
                    output_dir=out_dir,
                    on_progress=_on_prog,
                )
                total_sec = time.perf_counter() - t_start
                self.root.after(0, lambda r=results, s=total_sec: self._on_conversion_done(r, s))
            except Exception as exc:
                self.root.after(0, lambda e=str(exc): self._on_conversion_error(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _update_progress_ui(self, pct: float, msg: str):
        self.progress["value"] = max(4.0, min(100.0, pct))
        self.lbl_status.configure(text=msg, fg=BRASS_ACCENT)

    def _write_report_json(self, ok: bool, results: List[ConvertResult], total_sec: float, err: str = ""):
        report_path = self.cli_cfg.get("report_json")
        if not report_path:
            return
        try:
            rp = Path(report_path)
            rp.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "ok": ok,
                "total_sec": round(total_sec, 3),
                "error": err,
                "results": [
                    {
                        "sources": [str(s) for s in r.source_paths],
                        "output_pdf": str(r.output_pdf),
                        "pages": r.pages,
                        "size_bytes": r.size_bytes,
                        "elapsed_sec": round(r.elapsed_sec, 3),
                        "ok": r.ok,
                        "error": r.error,
                    }
                    for r in results
                ],
            }
            tmp = rp.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(rp)
        except Exception:
            pass

    def _on_conversion_error(self, err_msg: str):
        self.is_converting = False
        self.btn_convert.configure(state="normal", text="⚡ تحويل الآن إلى PDF (0 Tokens)")
        self.lbl_status.configure(text=f"خطأ: {err_msg}", fg=ERR_RED)
        self._write_report_json(False, [], 0.0, err=err_msg)
        if not self.cli_cfg.get("auto_close"):
            messagebox.showerror("خطأ في التحويل", err_msg)
        else:
            self.root.after(400, self.root.destroy)

    def _on_conversion_done(self, results: List[ConvertResult], total_sec: float):
        self.is_converting = False
        self.btn_convert.configure(state="normal", text="⚡ تحويل الآن إلى PDF (0 Tokens)")
        self.progress["value"] = 100

        # Update per-row statuses
        by_src = {}
        for r in results:
            if len(r.source_paths) == 1:
                by_src[str(r.source_paths[0]).lower()] = r

        for idx, f in enumerate(self.files, start=1):
            iid = str(idx)
            if not self.tree.exists(iid):
                continue
            vals = list(self.tree.item(iid, "values"))
            r = by_src.get(str(f).lower())
            if r:
                vals[0] = f"✓ تم ({r.pages} ص · {r.elapsed_sec:.1f}ث)" if r.ok else "✗ فشل"
                self.tree.item(iid, values=vals)

        ok_res = [r for r in results if r.ok]
        fail_res = [r for r in results if not r.ok]

        if ok_res:
            self.last_output_folder = ok_res[-1].output_pdf.parent
            self.btn_open_dir.configure(state="normal")

        total_pages = sum(r.pages for r in ok_res)
        self._write_report_json(len(fail_res) == 0, results, total_sec)

        if not fail_res:
            self.lbl_status.configure(
                text=f"✓ اكتمل بنجاح: {len(ok_res)} ملف PDF ({total_pages} صفحة إجمالاً) في {total_sec:.2f} ثانية · التكلفة: 0 Tokens",
                fg="#6EE7B7",
            )
            if self.auto_run_quick and len(ok_res) == 1:
                # In quick Send-To mode for a single file, open the resulting PDF directly
                try:
                    os.startfile(str(ok_res[0].output_pdf))
                except Exception:
                    pass
                self.root.after(1200, self.root.destroy)
            elif self.auto_run_quick and len(ok_res) > 1 and self.last_output_folder:
                try:
                    os.startfile(str(self.last_output_folder))
                except Exception:
                    pass
                self.root.after(1400, self.root.destroy)
            elif self.cli_cfg.get("auto_close"):
                self.root.after(1100, self.root.destroy)
        else:
            self.lbl_status.configure(
                text=f"اكتمل {len(ok_res)} وفشل {len(fail_res)} — راجع القائمة",
                fg=ERR_RED,
            )
            if self.cli_cfg.get("auto_close"):
                self.root.after(1500, self.root.destroy)

    def open_last_folder(self):
        folder = self.last_output_folder
        if not folder and self.files:
            folder = self.files[0].parent
        if folder and folder.exists():
            try:
                os.startfile(str(folder))
            except Exception:
                subprocess.Popen(["explorer.exe", str(folder)])


def main() -> int:
    parser = argparse.ArgumentParser(description="MD -> PDF Press Studio GUI")
    parser.add_argument("inputs", nargs="*", help="Optional .md files or folders passed via Drag & Drop / SendTo")
    parser.add_argument("--quick", action="store_true", help="Convert immediately and open output (for SendTo menu)")
    parser.add_argument("--auto-convert", action="store_true", help="Open Studio app visibly and start conversion automatically")
    parser.add_argument("--auto-close", action="store_true", help="Close Studio window ~1.1s after auto-conversion finishes")
    parser.add_argument("--theme", choices=["light", "dark"], default=None)
    parser.add_argument("--orientation", choices=["portrait", "landscape"], default=None)
    parser.add_argument("--mode", choices=["individual", "merged", "both"], default=None)
    parser.add_argument("--cover-toc", action="store_true", help="Enable Cover Page + Clickable TOC")
    parser.add_argument("--no-page-numbers", action="store_true", help="Disable page numbers")
    parser.add_argument("--no-recursive", action="store_true", help="Do not scan subfolders")
    parser.add_argument("--merged-out", default=None, help="Output PDF path for merged book")
    parser.add_argument("--out-dir", default=None, help="Optional output directory for individual PDFs")
    parser.add_argument("--title", default=None, help="Custom book title")
    parser.add_argument("--subtitle", default=None, help="Custom book subtitle")
    parser.add_argument("--report-json", default=None, help="Write JSON completion report to path")
    args = parser.parse_args()

    cli_cfg = {
        "auto_convert": args.auto_convert,
        "auto_close": args.auto_close,
        "theme": args.theme,
        "orientation": args.orientation,
        "mode": args.mode,
        "cover_toc": args.cover_toc,
        "no_page_numbers": args.no_page_numbers,
        "no_recursive": args.no_recursive,
        "merged_out": args.merged_out,
        "out_dir": args.out_dir,
        "title": args.title,
        "subtitle": args.subtitle,
        "report_json": args.report_json,
    }

    root = tk.Tk()
    Md2PdfStudioApp(root, initial_inputs=args.inputs, auto_run_quick=args.quick, cli_cfg=cli_cfg)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
