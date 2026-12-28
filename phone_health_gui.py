#!/usr/bin/env python3
"""PhoneCare — Giao diện hiện đại cho Bộ Kiểm Tra Sức Khỏe, Xóa App Rác & Tối Ưu Android (ADB).

Thuần thư viện chuẩn Python + Tkinter (không cần cài gói bên thứ ba).
Hỗ trợ 2 giao diện Sáng / Tối, điều hướng Sidebar hiện đại, đồng hồ điểm sức khỏe,
trình gỡ app rác có khóa bảo vệ & sao lưu/khôi phục, và công cụ tối ưu máy an toàn.
"""

from __future__ import annotations

import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from phone_health import (
    ALL_MODULES,
    MODULE_TITLES,
    STATUS_LABELS,
    AdbDevice,
    HealthReport,
    SectionResult,
    _weights_explanation,
    find_adb,
    format_bytes_gb,
    format_report_html,
    format_report_text,
    inspect_device_health,
    list_devices,
    set_nfc_enabled,
    stream_nfc_logcat,
)
from phone_i18n import load_language, load_theme, save_language, save_theme, tr
from phone_optimizer import (
    ActionRecord,
    AppPackage,
    OptimizeResult,
    RunningProcess,
    batch_package_action,
    export_package_list,
    get_animation_scales,
    is_protected_package,
    kill_background_processes,
    list_device_packages,
    list_heavy_running_apps,
    load_action_history,
    reboot_device,
    run_dexopt_optimize,
    run_quick_optimize,
    set_animation_scales,
    trim_app_caches,
)


THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F1F5F9",
        "surface": "#FFFFFF",
        "surface_alt": "#F8FAFC",
        "sidebar": "#0F172A",
        "sidebar_hover": "#1E293B",
        "sidebar_active": "#1D4ED8",
        "sidebar_text": "#CBD5E1",
        "sidebar_muted": "#64748B",
        "sidebar_heading": "#475569",
        "border": "#E2E8F0",
        "border_strong": "#CBD5E1",
        "text": "#0F172A",
        "text_sec": "#334155",
        "muted": "#64748B",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "accent_soft": "#EFF6FF",
        "btn_bg": "#FFFFFF",
        "btn_hover": "#F1F5F9",
        "btn_danger": "#DC2626",
        "btn_danger_hover": "#B91C1C",
        "good_bg": "#ECFDF5",
        "good_fg": "#047857",
        "good_bar": "#10B981",
        "warn_bg": "#FFFBEB",
        "warn_fg": "#B45309",
        "warn_bar": "#F59E0B",
        "critical_bg": "#FEF2F2",
        "critical_fg": "#B91C1C",
        "critical_bar": "#EF4444",
        "info_bg": "#EFF6FF",
        "info_fg": "#1D4ED8",
        "info_bar": "#3B82F6",
        "na_bg": "#F1F5F9",
        "na_fg": "#475569",
        "na_bar": "#94A3B8",
        "track": "#E2E8F0",
        "tree_sel": "#DBEAFE",
        "tree_sel_fg": "#0F172A",
        "tree_alt": "#F8FAFC",
        "console_bg": "#0B1120",
        "console_fg": "#E2E8F0",
    },
    "dark": {
        "bg": "#0F172A",
        "surface": "#1E293B",
        "surface_alt": "#162032",
        "sidebar": "#090E1A",
        "sidebar_hover": "#172033",
        "sidebar_active": "#2563EB",
        "sidebar_text": "#CBD5E1",
        "sidebar_muted": "#64748B",
        "sidebar_heading": "#475569",
        "border": "#334155",
        "border_strong": "#475569",
        "text": "#F1F5F9",
        "text_sec": "#CBD5E1",
        "muted": "#94A3B8",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "accent_soft": "#172554",
        "btn_bg": "#273549",
        "btn_hover": "#334155",
        "btn_danger": "#DC2626",
        "btn_danger_hover": "#EF4444",
        "good_bg": "#064E3B",
        "good_fg": "#6EE7B7",
        "good_bar": "#10B981",
        "warn_bg": "#451A03",
        "warn_fg": "#FCD34D",
        "warn_bar": "#F59E0B",
        "critical_bg": "#450A0A",
        "critical_fg": "#FCA5A5",
        "critical_bar": "#EF4444",
        "info_bg": "#172554",
        "info_fg": "#93C5FD",
        "info_bar": "#3B82F6",
        "na_bg": "#1E293B",
        "na_fg": "#94A3B8",
        "na_bar": "#64748B",
        "track": "#334155",
        "tree_sel": "#1D4ED8",
        "tree_sel_fg": "#FFFFFF",
        "tree_alt": "#1A2538",
        "console_bg": "#070B14",
        "console_fg": "#E2E8F0",
    },
}

NAV_ITEMS: list[tuple[str, str, str, str]] = [
    # (page_key, group, icon, label)
    ("overview", "CHẨN ĐOÁN", "◉", "Tổng quan"),
    ("battery", "CHẨN ĐOÁN", "⚡", "Pin & Nhiệt độ"),
    ("storage", "CHẨN ĐOÁN", "▤", "Bộ nhớ & Hiệu năng"),
    ("debloat", "TỐI ƯU & DỌN DẸP", "⌫", "Xóa app rác"),
    ("optimize", "TỐI ƯU & DỌN DẸP", "✦", "Tối ưu máy"),
    ("nfc", "HỆ THỐNG", "◈", "Kết nối & NFC"),
    ("hardware", "HỆ THỐNG", "▣", "Phần cứng & Bảo mật"),
    ("raw", "HỆ THỐNG", "≡", "Chi tiết & Raw"),
]

PAGE_META: dict[str, tuple[str, str]] = {
    "overview": ("Tổng quan sức khỏe", "Chẩn đoán nhanh toàn bộ trạng thái phần cứng, pin, bộ nhớ và bảo mật"),
    "battery": ("Pin & Nhiệt độ", "Theo dõi mức pin, độ chai pin, dòng sạc và cảm biến nhiệt HAL"),
    "storage": ("Bộ nhớ & Hiệu năng", "Phân tích dung lượng trống, độ trễ ghi, RAM và tải CPU"),
    "debloat": ("Xóa app rác (Debloater)", "Gỡ hoặc vô hiệu hóa app rác an toàn — khóa bảo vệ lõi & hỗ trợ khôi phục"),
    "optimize": ("Tối ưu máy", "Dọn cache, giải phóng RAM nền, chỉnh tốc độ hiệu ứng và tối ưu ART"),
    "nfc": ("Kết nối & NFC", "Kiểm tra Wi-Fi, Bluetooth, SIM, NFC và theo dõi quét thẻ trực tiếp"),
    "hardware": ("Phần cứng & Bảo mật", "Thông số màn hình, cảm biến, Verified Boot, SELinux và lịch sử crash"),
    "raw": ("Chi tiết & Dữ liệu gốc", "Tìm kiếm mọi chỉ số chẩn đoán và xem output thô từ ADB"),
}

MODULE_TO_PAGE: dict[str, str] = {
    "device": "overview",
    "battery": "battery",
    "thermal": "battery",
    "storage": "storage",
    "performance": "storage",
    "connectivity": "nfc",
    "nfc": "nfc",
    "hardware": "hardware",
    "stability": "hardware",
}


def _enable_windows_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# ==========================
# Custom Vector Widgets
# ==========================

class BrandLogo(tk.Canvas):
    """Logo vector sắc nét: khiên/huy hiệu bo tròn kèm nhịp sức khỏe."""

    def __init__(self, parent: tk.Widget, size: int = 38, bg: str = "#0F172A") -> None:
        super().__init__(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
        r = 10
        s = size
        # Bo tròn bằng 4 góc + hình chữ nhật
        c = "#2563EB"
        self.create_oval(0, 0, r * 2, r * 2, fill=c, outline=c)
        self.create_oval(s - r * 2, 0, s, r * 2, fill=c, outline=c)
        self.create_oval(0, s - r * 2, r * 2, s, fill=c, outline=c)
        self.create_oval(s - r * 2, s - r * 2, s, s, fill=c, outline=c)
        self.create_rectangle(r, 0, s - r, s, fill=c, outline=c)
        self.create_rectangle(0, r, s, s - r, fill=c, outline=c)
        # Đường nhịp sức khỏe (emerald pulse)
        self.create_line(
            6, s * 0.56,
            s * 0.30, s * 0.56,
            s * 0.42, s * 0.28,
            s * 0.56, s * 0.74,
            s * 0.68, s * 0.46,
            s * 0.78, s * 0.56,
            s - 6, s * 0.56,
            fill="#6EE7B7", width=2.4, capstyle="round", joinstyle="round",
        )


class ScoreGauge(tk.Canvas):
    """Đồng hồ điểm sức khỏe dạng vòng tròn hiện đại."""

    def __init__(self, parent: tk.Widget, size: int = 116) -> None:
        super().__init__(parent, width=size, height=size, highlightthickness=0, bd=0)
        self.size = size
        self._score: Optional[int] = None
        self._status = "na"
        self._palette = THEMES["light"]
        self._bg_override: Optional[str] = None
        self._empty_text = "Chưa quét"
        self.redraw()

    def update_state(
        self,
        score: Optional[int],
        status: str,
        palette: dict[str, str],
        bg: Optional[str] = None,
        empty_text: Optional[str] = None,
    ) -> None:
        self._score = score
        self._status = status
        self._palette = palette
        self._bg_override = bg
        if empty_text is not None:
            self._empty_text = empty_text
        self.redraw()

    def redraw(self) -> None:
        p = self._palette
        st = self._status if self._status in ("good", "warn", "critical", "info") else "na"
        s_bg = self._bg_override or p["surface"]
        s_fg = p[f"{st}_fg"]
        s_bar = p[f"{st}_bar"]
        self.configure(bg=s_bg)
        self.delete("all")
        s = self.size
        pad = 10
        # Nền vòng tròn tinh gọn
        self.create_oval(pad - 1, pad - 1, s - pad + 1, s - pad + 1, outline=p["track"], width=10, fill=p["surface_alt"])
        if self._score is not None:
            pct = max(0, min(100, self._score))
            if pct > 0:
                extent = -(pct / 100.0) * 359.8
                self.create_arc(
                    pad - 1, pad - 1, s - pad + 1, s - pad + 1,
                    start=90, extent=extent, style="arc", outline=s_bar, width=10,
                )
            self.create_text(s / 2, s / 2 - 7, text=str(self._score), fill=s_fg, font=("Segoe UI", 26, "bold"))
            self.create_text(s / 2, s / 2 + 20, text="/ 100", fill=p["muted"], font=("Segoe UI", 9))
        else:
            self.create_text(s / 2, s / 2 - 5, text="—", fill=s_fg, font=("Segoe UI", 26, "bold"))
            self.create_text(s / 2, s / 2 + 20, text=self._empty_text, fill=p["muted"], font=("Segoe UI", 8))


class RoundedBar(tk.Frame):
    """Thanh đo tỷ lệ sử dụng hiện đại bo đầu tròn."""

    def __init__(self, parent: tk.Widget, title: str, palette: dict[str, str]) -> None:
        super().__init__(parent, bg=palette["surface"])
        self._palette = palette
        self._pct: Optional[float] = None
        self._status = "na"

        head = tk.Frame(self, bg=palette["surface"])
        head.pack(fill="x")
        self.head = head
        self.lbl_title = tk.Label(head, text=title, bg=palette["surface"], fg=palette["text"], font=("Segoe UI", 10, "bold"))
        self.lbl_title.pack(side="left")
        self.lbl_val = tk.Label(head, text="—", bg=palette["surface"], fg=palette["muted"], font=("Segoe UI", 9))
        self.lbl_val.pack(side="right")

        self.canvas = tk.Canvas(self, height=14, bg=palette["surface"], highlightthickness=0, bd=0)
        self.canvas.pack(fill="x", pady=(6, 0))
        self.canvas.bind("<Configure>", lambda _e: self._redraw())

    def apply_theme(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.configure(bg=palette["surface"])
        self.head.configure(bg=palette["surface"])
        self.lbl_title.configure(bg=palette["surface"], fg=palette["text"])
        self.lbl_val.configure(bg=palette["surface"], fg=palette["muted"])
        self.canvas.configure(bg=palette["surface"])
        self._redraw()

    def set_value(self, pct: Optional[float], label: str, status: str) -> None:
        self._pct = max(0.0, min(100.0, pct)) if pct is not None else None
        self._status = status
        self.lbl_val.config(text=label)
        self._redraw()

    def _redraw(self) -> None:
        self.canvas.delete("all")
        w = max(16, self.canvas.winfo_width())
        h = 12
        r = h / 2
        p = self._palette
        # Nền bo tròn
        self._draw_pill(0, 1, w, h + 1, r, p["track"])
        if self._pct is not None and self._pct > 0:
            fw = max(h, (self._pct / 100.0) * w)
            st = self._status if self._status in ("good", "warn", "critical", "info") else "na"
            self._draw_pill(0, 1, min(w, fw), h + 1, r, p[f"{st}_bar"])

    def _draw_pill(self, x1: float, y1: float, x2: float, y2: float, r: float, color: str) -> None:
        if x2 - x1 < r * 2:
            self.canvas.create_oval(x1, y1, x2, y2, fill=color, outline="")
            return
        self.canvas.create_oval(x1, y1, x1 + r * 2, y2, fill=color, outline="")
        self.canvas.create_oval(x2 - r * 2, y1, x2, y2, fill=color, outline="")
        self.canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=color, outline="")


class BatteryGraphic(tk.Canvas):
    """Hình minh họa pin trực quan kèm phần trăm & tia sét khi đang sạc."""

    def __init__(self, parent: tk.Widget, palette: dict[str, str]) -> None:
        super().__init__(parent, width=150, height=74, bg=palette["surface"], highlightthickness=0, bd=0)
        self._palette = palette
        self._pct: Optional[int] = None
        self._charging = False
        self._status = "na"
        self.redraw()

    def update_state(self, pct: Optional[int], charging: bool, status: str, palette: dict[str, str]) -> None:
        self._pct = pct
        self._charging = charging
        self._status = status
        self._palette = palette
        self.redraw()

    def redraw(self) -> None:
        p = self._palette
        self.configure(bg=p["surface"])
        self.delete("all")
        # Thân pin
        self.create_rectangle(8, 12, 128, 62, outline=p["border_strong"], width=3, fill=p["surface_alt"])
        # Đầu cực dương
        self.create_rectangle(129, 26, 138, 48, outline=p["border_strong"], width=0, fill=p["border_strong"])
        st = self._status if self._status in ("good", "warn", "critical", "info") else "na"
        color = p[f"{st}_bar"]
        if self._pct is not None:
            pct_clamped = max(0, min(100, self._pct))
            fill_w = max(4, (pct_clamped / 100.0) * 110)
            self.create_rectangle(13, 17, 13 + fill_w, 57, fill=color, outline="")
            txt = f"⚡ {self._pct}%" if self._charging else f"{self._pct}%"
            # Đảm bảo tương phản cao ngay cả khi thanh pin gần 50%
            if 35 <= pct_clamped <= 68:
                self.create_rectangle(36, 25, 100, 49, fill=p["surface"], outline=p["border"], width=1)
                txt_fg = p["text"]
            else:
                txt_fg = "#FFFFFF" if pct_clamped > 68 else p["text"]
            self.create_text(68, 37, text=txt, fill=txt_fg, font=("Segoe UI", 12, "bold"))
        else:
            self.create_text(68, 37, text="—", fill=p["muted"], font=("Segoe UI", 14, "bold"))


# ==========================
# Main Application
# ==========================

class PhoneCareApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PhoneCare — Kiểm Tra Sức Khỏe, Xóa App Rác & Tối Ưu Android")
        self.root.geometry("1220x790")
        self.root.minsize(1020, 680)

        self.theme_name = load_theme()
        self.p = THEMES[self.theme_name]
        self.lang = load_language()
        self.active_page = "overview"
        self._tr_callbacks: list[Callable[[], None]] = []
        self._toast_after_id: Optional[str] = None
        self._tree_sort_state: dict[int, tuple[str, bool]] = {}
        self._tree_base_headings: dict[tuple[int, str], str] = {}
        self._hero_status = "na"
        self._hero_score: Optional[int] = None

        self.adb_path: Optional[str] = find_adb()
        self.devices: list[AdbDevice] = []
        self.current_report: Optional[HealthReport] = None
        self.packages: list[AppPackage] = []
        self.filtered_packages: list[AppPackage] = []
        self.selected_pkgs: set[str] = set()
        self.running_procs: list[RunningProcess] = []
        self.anim_scales: dict[str, Optional[float]] = {}
        self.busy = False
        self.dexopt_stop: Optional[threading.Event] = None

        self.monitor_stop: Optional[threading.Event] = None
        self.monitor_thread: Optional[threading.Thread] = None
        self.monitor_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.monitor_lines = 0
        self.monitor_tags = 0

        # Tk variables
        self.device_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Sẵn sàng")
        self.toast_var = tk.StringVar(value="")
        self.tag_only_var = tk.BooleanVar(value=False)
        self.search_var = tk.StringVar(value="")
        self.raw_key_var = tk.StringVar(value="")

        self.pkg_filter_var = tk.StringVar(value="safe_or_all")
        self.pkg_vendor_var = tk.StringVar(value="Tất cả hãng")
        self.pkg_search_var = tk.StringVar(value="")
        self.keep_data_var = tk.BooleanVar(value=True)
        self.opt_anim_var = tk.BooleanVar(value=True)
        self.opt_dexopt_var = tk.BooleanVar(value=False)

        self.nav_buttons: dict[str, dict[str, tk.Widget]] = {}
        self.pages: dict[str, tk.Frame] = {}
        self.overview_cards: dict[str, dict[str, tk.Widget]] = {}
        self.pkg_kpi_labels: dict[str, tk.Label] = {}
        self.filter_pills: dict[str, tk.Label] = {}
        self.themed_frames: list[tuple[tk.Widget, str]] = []
        self.themed_labels: list[tuple[tk.Label, str, str]] = []
        self.themed_trees: list[ttk.Treeview] = []
        self.themed_texts: list[tuple[tk.Text, str]] = []

        self._configure_ttk_styles()
        self._build_shell()
        self._build_all_pages()
        self._apply_theme()
        self._apply_language()
        self._bind_shortcuts()
        self._show_page("overview")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.root.after(150, self.refresh_devices_and_scan)
        self.root.after(120, self._drain_monitor_queue)

    # ============== Theme & Styling ==============

    def _configure_ttk_styles(self) -> None:
        p = self.p
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        base = ("Segoe UI", 9)
        bold = ("Segoe UI", 9, "bold")
        self.root.option_add("*Font", base)

        style.configure("TFrame", background=p["bg"])
        style.configure("TLabel", background=p["bg"], foreground=p["text"])
        style.configure("TButton", background=p["btn_bg"], foreground=p["text"], bordercolor=p["border_strong"], padding=(11, 6), font=base)
        style.map("TButton", background=[("active", p["btn_hover"]), ("disabled", p["na_bg"])], foreground=[("disabled", p["muted"])])

        style.configure(
            "Primary.TButton",
            background=p["accent"],
            foreground="#FFFFFF",
            bordercolor=p["accent"],
            padding=(13, 6),
            font=bold,
        )
        style.map(
            "Primary.TButton",
            background=[("active", p["accent_hover"]), ("disabled", p["na_bar"])],
            foreground=[("disabled", "#E2E8F0")],
        )

        style.configure(
            "Danger.TButton",
            background=p["btn_danger"],
            foreground="#FFFFFF",
            bordercolor=p["btn_danger"],
            padding=(11, 6),
            font=bold,
        )
        style.map(
            "Danger.TButton",
            background=[("active", p["btn_danger_hover"]), ("disabled", p["na_bar"])],
            foreground=[("disabled", "#E2E8F0")],
        )

        style.configure(
            "Success.TButton",
            background=p["good_bar"],
            foreground="#FFFFFF",
            bordercolor=p["good_bar"],
            padding=(13, 6),
            font=bold,
        )
        style.map(
            "Success.TButton",
            background=[("active", "#059669"), ("disabled", p["na_bar"])],
            foreground=[("disabled", "#E2E8F0")],
        )

        style.configure(
            "TCheckbutton",
            background=p["surface"],
            foreground=p["text"],
            font=base,
            indicatorbackground=p["surface_alt"],
            indicatorforeground=p["accent"],
            focuscolor=p["surface"],
        )
        style.map(
            "TCheckbutton",
            background=[("active", p["surface"])],
            indicatorbackground=[("selected", p["accent"]), ("active", p["track"])],
            indicatorforeground=[("selected", "#FFFFFF")],
        )

        style.configure("TCombobox", fieldbackground=p["surface_alt"], background=p["btn_bg"], foreground=p["text"], bordercolor=p["border_strong"], padding=4)
        style.map("TCombobox", fieldbackground=[("readonly", p["surface_alt"])], foreground=[("readonly", p["text"])])

        style.configure("TEntry", fieldbackground=p["surface_alt"], foreground=p["text"], bordercolor=p["border_strong"], padding=4)
        style.configure("Horizontal.TProgressbar", background=p["accent"], troughcolor=p["track"], bordercolor=p["track"], thickness=6)

        style.configure(
            "Treeview",
            background=p["surface"],
            fieldbackground=p["surface"],
            foreground=p["text"],
            rowheight=27,
            borderwidth=0,
            font=base,
        )
        style.map("Treeview", background=[("selected", p["tree_sel"])], foreground=[("selected", p["tree_sel_fg"])])
        style.configure(
            "Treeview.Heading",
            background=p["surface_alt"],
            foreground=p["text_sec"],
            relief="flat",
            padding=(8, 6),
            font=bold,
        )
        style.map("Treeview.Heading", background=[("active", p["border"])])

        style.configure("Vertical.TScrollbar", background=p["border_strong"], troughcolor=p["surface_alt"], bordercolor=p["surface_alt"], arrowcolor=p["muted"])
        style.configure("TPanedwindow", background=p["bg"])

    def _reg_frame(self, w: tk.Widget, role: str = "bg") -> tk.Widget:
        self.themed_frames.append((w, role))
        return w

    def _reg_label(self, w: tk.Label, fg_role: str = "text", bg_role: str = "surface") -> tk.Label:
        self.themed_labels.append((w, fg_role, bg_role))
        return w

    def _make_card(self, parent: tk.Widget, padx: int = 16, pady: int = 14) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=self.p["surface"],
            highlightbackground=self.p["border"],
            highlightthickness=1,
            padx=padx,
            pady=pady,
        )
        self._reg_frame(card, "card")
        return card

    def _t(self, key: str, **kwargs: object) -> str:
        return tr(key, self.lang, **kwargs)

    def _bind_text(self, widget: tk.Widget, key: str, **kwargs: object) -> tk.Widget:
        def _upd() -> None:
            widget.config(text=self._t(key, **kwargs))  # type: ignore[call-arg]
        self._tr_callbacks.append(_upd)
        _upd()
        return widget

    def _toggle_language(self) -> None:
        self.lang = "en" if self.lang == "vi" else "vi"
        save_language(self.lang)
        self._apply_language()
        self._show_toast(self._t("toast_lang_changed"), "info")

    def _apply_language(self) -> None:
        self.root.title(self._t("app_title"))
        for cb in self._tr_callbacks:
            cb()
        # Cập nhật động nút giao diện, ngôn ngữ, ADB, tiêu đề trang, pill kết nối
        self.btn_theme.config(
            text=self._t("theme_to_light") if self.theme_name == "dark" else self._t("theme_to_dark")
        )
        self.btn_lang.config(text=self._t("lang_switch_btn"))
        adb_short = os.path.basename(self.adb_path) if self.adb_path else self._t("adb_missing")
        self.sb_adb_lbl.config(text=f"ADB: {adb_short}\n{self._t('ios_note')}")
        self.page_title_lbl.config(text=self._t(f"page_{self.active_page}_title"))
        self.page_sub_lbl.config(text=self._t(f"page_{self.active_page}_sub"))
        self._update_conn_pill()
        if self.packages:
            self.pkg_count_lbl.config(
                text=self._t("pkg_count", shown=len(self.filtered_packages), total=len(self.packages))
            )
            self._update_selected_count()
        else:
            self.btn_debloat_rm.config(text=self._t("btn_rm_selected", count=len(self.selected_pkgs)))
        vals = [v for v in self.anim_scales.values() if v is not None]
        if vals:
            self.anim_status_lbl.config(text=self._t("anim_current", val=f"{sum(vals) / len(vals):g}×"))
        else:
            self.anim_status_lbl.config(text=self._t("anim_current", val="—"))
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.btn_monitor.config(text=self._t("btn_nfc_stop"))
        else:
            self.btn_monitor.config(text=self._t("btn_nfc_mon"))
        self.monitor_counter_lbl.config(text=self._t("nfc_counter", count=self.monitor_tags))
        self.gauge.update_state(
            self._hero_score,
            self._hero_status,
            self.p,
            bg=self.p["surface"],
            empty_text=self._t("gauge_not_scanned"),
        )
        if self.current_report:
            self.render_report(self.current_report)
        elif not self.devices:
            self._set_hero(
                None,
                "na",
                self._t("hero_no_device"),
                self._t("hero_no_device_meta"),
                self._t("hero_no_device_ios"),
            )
            self.status_var.set(self._t("status_no_device"))
            for w in self.overview_cards.values():
                w["summary"].config(text=self._t("card_no_device"))  # type: ignore[union-attr]

    def _toggle_theme(self) -> None:
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        save_theme(self.theme_name)
        self.p = THEMES[self.theme_name]
        self._configure_ttk_styles()
        self._apply_theme()
        self.btn_theme.config(
            text=self._t("theme_to_light") if self.theme_name == "dark" else self._t("theme_to_dark")
        )
        if self.current_report:
            self.render_report(self.current_report)
        else:
            self._set_hero(
                None,
                "na",
                self._t("hero_no_device"),
                self._t("hero_no_device_meta"),
                self._t("hero_no_device_ios"),
            )
            for w in self.overview_cards.values():
                w["badge"].config(bg=self.p["na_bg"], fg=self.p["na_fg"])  # type: ignore[union-attr]
                w["bar_bg"].config(bg=self.p["track"])  # type: ignore[union-attr]
                w["bar_fill"].config(bg=self.p["na_bar"])  # type: ignore[union-attr]
        self._refresh_filter_pills()
        self._refresh_debloat_tree()
        self._update_conn_pill()
        self._show_toast(
            self._t("toast_theme_dark") if self.theme_name == "dark" else self._t("toast_theme_light"),
            "info",
        )

    def _apply_theme(self) -> None:
        p = self.p
        self.root.configure(bg=p["bg"])
        self.sidebar.configure(bg=p["sidebar"])
        self.brand_frame.configure(bg=p["sidebar"])
        self.brand_frame_inner.configure(bg=p["sidebar"])
        self.brand_logo.configure(bg=p["sidebar"])
        self.brand_title.configure(bg=p["sidebar"])
        self.brand_sub.configure(bg=p["sidebar"])
        self.sb_footer.configure(bg=p["sidebar"])
        self.sb_adb_lbl.configure(bg=p["sidebar"], fg=p["sidebar_muted"])
        self.btn_theme.configure(bg=p["sidebar_hover"], fg="#E2E8F0", activebackground=p["sidebar_active"], activeforeground="#FFFFFF")
        self.btn_lang.configure(bg=p["sidebar_hover"], fg="#E2E8F0", activebackground=p["sidebar_active"], activeforeground="#FFFFFF")
        self.btn_adb.configure(bg=p["sidebar_hover"], fg="#CBD5E1", activebackground=p["sidebar_active"], activeforeground="#FFFFFF")
        for g_lbl in self.nav_group_labels:
            g_lbl.configure(bg=p["sidebar"], fg=p["sidebar_muted"])

        for w, role in self.themed_frames:
            if role == "bg":
                w.configure(bg=p["bg"])
            elif role == "surface":
                w.configure(bg=p["surface"])
            elif role == "surface_alt":
                w.configure(bg=p["surface_alt"])
            elif role == "card":
                w.configure(bg=p["surface"], highlightbackground=p["border"])
            elif role == "card_alt":
                w.configure(bg=p["surface_alt"], highlightbackground=p["border"])
            elif role == "header":
                w.configure(bg=p["surface"], highlightbackground=p["border"])

        for lbl, fg_role, bg_role in self.themed_labels:
            lbl.configure(fg=p[fg_role], bg=p[bg_role])

        for tree in self.themed_trees:
            tree.tag_configure("odd", background=p["tree_alt"])
            tree.tag_configure("even", background=p["surface"])
            tree.tag_configure("good", foreground=p["good_fg"])
            tree.tag_configure("warn", foreground=p["warn_fg"])
            tree.tag_configure("critical", foreground=p["critical_fg"])
            tree.tag_configure("info", foreground=p["info_fg"])
            tree.tag_configure("na", foreground=p["muted"])
            tree.tag_configure("safe", foreground=p["good_fg"])
            tree.tag_configure("caution", foreground=p["warn_fg"])
            tree.tag_configure("protected", foreground=p["muted"])
            tree.tag_configure("user", foreground=p["text"])
            tree.tag_configure("system", foreground=p["text_sec"])

        for txt, mode in self.themed_texts:
            if mode == "console":
                txt.configure(bg=p["console_bg"], fg=p["console_fg"], insertbackground=p["console_fg"])
            else:
                txt.configure(bg=p["surface_alt"], fg=p["text"], insertbackground=p["text"])

        self.storage_bar.apply_theme(p)
        self.ram_bar.apply_theme(p)
        self._update_battery_visual()
        self._style_nav_active()

    # ============== Shell Layout (Sidebar + Topbar + Content Stack) ==============

    def _build_shell(self) -> None:
        # Sidebar trái
        self.sidebar = tk.Frame(self.root, width=236, bg=self.p["sidebar"])
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.brand_frame = tk.Frame(self.sidebar, bg=self.p["sidebar"], padx=16, pady=18)
        self.brand_frame.pack(fill="x")
        self.brand_logo = BrandLogo(self.brand_frame, size=38, bg=self.p["sidebar"])
        self.brand_logo.pack(side="left")
        bt = tk.Frame(self.brand_frame, bg=self.p["sidebar"])
        bt.pack(side="left", padx=(10, 0))
        self.brand_title = tk.Label(bt, text="PhoneCare", bg=self.p["sidebar"], fg="#FFFFFF", font=("Segoe UI", 13, "bold"))
        self.brand_title.pack(anchor="w")
        self.brand_sub = tk.Label(bt, text="Health & Optimizer", bg=self.p["sidebar"], fg="#94A3B8", font=("Segoe UI", 8))
        self._bind_text(self.brand_sub, "brand_sub")
        self.brand_sub.pack(anchor="w")
        self.brand_frame_inner = bt

        # Nav items
        self.nav_group_labels: list[tk.Label] = []
        group_keys = {"CHẨN ĐOÁN": "grp_diag", "TỐI ƯU & DỌN DẸP": "grp_opt", "HỆ THỐNG": "grp_sys"}
        last_group = ""
        for page_key, group, icon, label in NAV_ITEMS:
            if group != last_group:
                gl = tk.Label(
                    self.sidebar,
                    text=group,
                    bg=self.p["sidebar"],
                    fg=self.p["sidebar_muted"],
                    font=("Segoe UI", 7, "bold"),
                    anchor="w",
                    padx=18,
                    pady=4,
                )
                self._bind_text(gl, group_keys.get(group, group))
                gl.pack(fill="x", pady=(10 if last_group else 4, 2))
                self.nav_group_labels.append(gl)
                last_group = group

            row = tk.Frame(self.sidebar, bg=self.p["sidebar"], cursor="hand2")
            row.pack(fill="x", padx=10, pady=2)
            bar = tk.Frame(row, width=4, bg=self.p["sidebar"])
            bar.pack(side="left", fill="y")
            ico = tk.Label(row, text=icon, width=3, bg=self.p["sidebar"], fg=self.p["sidebar_text"], font=("Segoe UI", 10))
            ico.pack(side="left", pady=7)
            lbl = tk.Label(row, text=label, bg=self.p["sidebar"], fg=self.p["sidebar_text"], font=("Segoe UI", 9, "bold"), anchor="w")
            self._bind_text(lbl, f"nav_{page_key}")
            lbl.pack(side="left", fill="x", expand=True, pady=7)
            badge = tk.Label(row, text="", bg=self.p["sidebar"], fg="#FFFFFF", font=("Segoe UI", 8, "bold"), padx=6, pady=1)
            badge.pack(side="right", padx=(0, 8))

            for w in (row, ico, lbl, badge):
                w.bind("<Button-1>", lambda _e, k=page_key: self._show_page(k))
                w.bind("<Enter>", lambda _e, k=page_key: self._hover_nav(k, True))
                w.bind("<Leave>", lambda _e, k=page_key: self._hover_nav(k, False))

            self.nav_buttons[page_key] = {"row": row, "bar": bar, "ico": ico, "lbl": lbl, "badge": badge}

        # Footer sidebar
        self.sb_footer = tk.Frame(self.sidebar, bg=self.p["sidebar"], padx=12, pady=12)
        self.sb_footer.pack(side="bottom", fill="x")

        self.btn_lang = tk.Button(
            self.sb_footer,
            text=self._t("lang_switch_btn"),
            relief="flat",
            bd=0,
            bg=self.p["sidebar_hover"],
            fg="#E2E8F0",
            font=("Segoe UI", 9),
            pady=6,
            cursor="hand2",
            command=self._toggle_language,
        )
        self.btn_lang.pack(fill="x", pady=(0, 6))

        self.btn_theme = tk.Button(
            self.sb_footer,
            text=self._t("theme_to_dark"),
            relief="flat",
            bd=0,
            bg=self.p["sidebar_hover"],
            fg="#E2E8F0",
            font=("Segoe UI", 9),
            pady=7,
            cursor="hand2",
            command=self._toggle_theme,
        )
        self.btn_theme.pack(fill="x", pady=(0, 6))

        self.btn_adb = tk.Button(
            self.sb_footer,
            text=self._t("choose_adb"),
            relief="flat",
            bd=0,
            bg=self.p["sidebar_hover"],
            fg="#CBD5E1",
            font=("Segoe UI", 8),
            pady=5,
            cursor="hand2",
            command=self._choose_adb,
        )
        self._bind_text(self.btn_adb, "choose_adb")
        self.btn_adb.pack(fill="x", pady=(0, 6))
        for sb_btn in (self.btn_lang, self.btn_theme, self.btn_adb):
            sb_btn.bind("<Enter>", lambda _e, b=sb_btn: b.configure(bg=self.p["sidebar_active"], fg="#FFFFFF"))
            sb_btn.bind("<Leave>", lambda _e, b=sb_btn: b.configure(bg=self.p["sidebar_hover"], fg="#CBD5E1" if b is self.btn_adb else "#E2E8F0"))

        adb_short = os.path.basename(self.adb_path) if self.adb_path else "Chưa thấy ADB"
        self.sb_adb_lbl = tk.Label(
            self.sb_footer,
            text=f"ADB: {adb_short}\n(iOS không hỗ trợ USB chẩn đoán)",
            bg=self.p["sidebar"],
            fg=self.p["sidebar_muted"],
            font=("Segoe UI", 7),
            justify="left",
            anchor="w",
        )
        self.sb_adb_lbl.pack(fill="x")

        # Main right column
        right = tk.Frame(self.root, bg=self.p["bg"])
        right.pack(side="left", fill="both", expand=True)
        self._reg_frame(right, "bg")

        # Top header bar
        topbar = tk.Frame(right, bg=self.p["surface"], highlightbackground=self.p["border"], highlightthickness=1, padx=20, pady=12)
        topbar.pack(fill="x")
        self._reg_frame(topbar, "header")

        left_tb = tk.Frame(topbar, bg=self.p["surface"])
        left_tb.pack(side="left", fill="x", expand=True)
        self._reg_frame(left_tb, "surface")
        self.page_title_lbl = self._reg_label(
            tk.Label(left_tb, text="", font=("Segoe UI", 14, "bold"), anchor="w"), "text", "surface"
        )
        self.page_title_lbl.pack(anchor="w")
        self.page_sub_lbl = self._reg_label(
            tk.Label(left_tb, text="", font=("Segoe UI", 8), anchor="w"), "muted", "surface"
        )
        self.page_sub_lbl.pack(anchor="w")

        right_tb = tk.Frame(topbar, bg=self.p["surface"])
        right_tb.pack(side="right")
        self._reg_frame(right_tb, "surface")

        self.conn_pill = tk.Label(right_tb, text="● Chưa kết nối", font=("Segoe UI", 8, "bold"), padx=10, pady=4)
        self.conn_pill.pack(side="left", padx=(0, 8))

        self.device_combo = ttk.Combobox(right_tb, textvariable=self.device_var, state="readonly", width=24)
        self.device_combo.pack(side="left", padx=(0, 8))
        self.device_combo.bind("<<ComboboxSelected>>", lambda _e: self.scan_selected_device())

        self.btn_scan = ttk.Button(right_tb, text=self._t("btn_scan_all"), style="Primary.TButton", command=self.refresh_devices_and_scan)
        self._bind_text(self.btn_scan, "btn_scan_all")
        self.btn_scan.pack(side="left", padx=(0, 6))
        self.btn_export = ttk.Button(right_tb, text=self._t("btn_export"), command=self._export_report, state="disabled")
        self._bind_text(self.btn_export, "btn_export")
        self.btn_export.pack(side="left")

        # Progress bar + toast banner
        self.progress = ttk.Progressbar(right, mode="determinate", maximum=len(ALL_MODULES))
        self.progress.pack(fill="x")

        self.toast_bar = tk.Frame(right, bg=self.p["info_bg"], padx=18, pady=6)
        self.toast_lbl = tk.Label(self.toast_bar, textvariable=self.toast_var, bg=self.p["info_bg"], fg=self.p["info_fg"], font=("Segoe UI", 9, "bold"), anchor="w")
        self.toast_lbl.pack(side="left", fill="x", expand=True)
        self.toast_close = tk.Label(self.toast_bar, text="✕", bg=self.p["info_bg"], fg=self.p["info_fg"], cursor="hand2", padx=6)
        self.toast_close.pack(side="right")
        self.toast_close.bind("<Button-1>", lambda _e: self._dismiss_toast())

        # Content container (stack of pages)
        self.content = tk.Frame(right, bg=self.p["bg"], padx=16, pady=12)
        self.content.pack(fill="both", expand=True)
        self._reg_frame(self.content, "bg")
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)

        # Status bar
        sb = tk.Frame(right, bg=self.p["surface"], highlightbackground=self.p["border"], highlightthickness=1, padx=16, pady=5)
        sb.pack(fill="x")
        self._reg_frame(sb, "header")
        self._reg_label(tk.Label(sb, textvariable=self.status_var, font=("Segoe UI", 8), anchor="w"), "muted", "surface").pack(side="left")
        safety_lbl = self._reg_label(
            tk.Label(sb, text=self._t("footer_safety"), font=("Segoe UI", 8)),
            "muted",
            "surface",
        )
        self._bind_text(safety_lbl, "footer_safety")
        safety_lbl.pack(side="right")

        self._update_conn_pill()

    def _hover_nav(self, key: str, enter: bool) -> None:
        if key == self.active_page:
            return
        p = self.p
        nb = self.nav_buttons[key]
        bg = p["sidebar_hover"] if enter else p["sidebar"]
        nb["row"].configure(bg=bg)  # type: ignore[union-attr]
        nb["bar"].configure(bg=bg)  # type: ignore[union-attr]
        nb["ico"].configure(bg=bg)  # type: ignore[union-attr]
        nb["lbl"].configure(bg=bg)  # type: ignore[union-attr]

    def _style_nav_active(self) -> None:
        p = self.p
        for key, nb in self.nav_buttons.items():
            if key == self.active_page:
                nb["row"].configure(bg=p["sidebar_hover"])  # type: ignore[union-attr]
                nb["bar"].configure(bg="#3B82F6")  # type: ignore[union-attr]
                nb["ico"].configure(bg=p["sidebar_hover"], fg="#60A5FA")  # type: ignore[union-attr]
                nb["lbl"].configure(bg=p["sidebar_hover"], fg="#FFFFFF")  # type: ignore[union-attr]
            else:
                nb["row"].configure(bg=p["sidebar"])  # type: ignore[union-attr]
                nb["bar"].configure(bg=p["sidebar"])  # type: ignore[union-attr]
                nb["ico"].configure(bg=p["sidebar"], fg=p["sidebar_text"])  # type: ignore[union-attr]
                nb["lbl"].configure(bg=p["sidebar"], fg=p["sidebar_text"])  # type: ignore[union-attr]

    def _show_page(self, key: str) -> None:
        if key not in self.pages:
            return
        self.active_page = key
        self.page_title_lbl.config(text=self._t(f"page_{key}_title"))
        self.page_sub_lbl.config(text=self._t(f"page_{key}_sub"))
        self.pages[key].tkraise()
        self._style_nav_active()

        # Tự nạp dữ liệu lần đầu khi người dùng mở trang Xóa app rác hoặc Tối ưu máy
        dev = self._selected_device()
        if dev and dev.state == "device" and not self.busy:
            if key == "debloat" and not self.packages:
                self.scan_packages()
            elif key == "optimize" and not self.anim_scales and not self.running_procs:
                self.refresh_optimizer_state()

    def _bind_shortcuts(self) -> None:
        self.root.bind("<F5>", lambda _e: self.refresh_devices_and_scan())
        self.root.bind("<Control-f>", self._focus_active_search)
        self.root.bind("<Control-F>", self._focus_active_search)
        self.root.bind("<Escape>", lambda _e: self._dismiss_toast())

    def _focus_active_search(self, _event: Optional[tk.Event] = None) -> str:
        if self.active_page == "debloat":
            self.pkg_search_entry.focus_set()
            self.pkg_search_entry.selection_range(0, "end")
        elif self.active_page == "raw":
            self.raw_search_entry.focus_set()
            self.raw_search_entry.selection_range(0, "end")
        return "break"

    def _bind_wrap(self, label: tk.Label, container: tk.Widget, pad: int = 28) -> None:
        def _upd(event: tk.Event) -> None:
            w = max(120, event.width - pad)
            label.configure(wraplength=w)
        container.bind("<Configure>", _upd, add="+")

    def _start_indeterminate_progress(self) -> None:
        self.progress.stop()
        self.progress.configure(mode="indeterminate", maximum=100, value=0)
        self.progress.start(12)

    def _stop_progress(self, reset: bool = True) -> None:
        self.progress.stop()
        self.progress.configure(mode="determinate", maximum=len(ALL_MODULES))
        if reset:
            self.progress.configure(value=0)

    def _dismiss_toast(self) -> None:
        if self._toast_after_id is not None:
            try:
                self.root.after_cancel(self._toast_after_id)
            except Exception:
                pass
            self._toast_after_id = None
        self.toast_bar.pack_forget()

    def _show_toast(self, message: str, kind: str = "info") -> None:
        p = self.p
        st = kind if kind in ("good", "warn", "critical", "info") else "info"
        bg, fg = p[f"{st}_bg"], p[f"{st}_fg"]
        self.toast_bar.configure(bg=bg)
        self.toast_lbl.configure(bg=bg, fg=fg)
        self.toast_close.configure(bg=bg, fg=fg)
        self.toast_var.set(message)
        self.toast_bar.pack(fill="x", before=self.content)
        if self._toast_after_id is not None:
            try:
                self.root.after_cancel(self._toast_after_id)
            except Exception:
                pass
            self._toast_after_id = None
        if st in ("info", "good"):
            self._toast_after_id = self.root.after(6000, self._dismiss_toast)

    def _update_conn_pill(self) -> None:
        dev = self._selected_device()
        p = self.p
        if not dev:
            txt, st = self._t("conn_disconnected"), "na"
        elif dev.state == "device":
            txt, st = self._t("conn_ready"), "good"
        elif dev.state == "unauthorized":
            txt, st = self._t("conn_unauth"), "warn"
        else:
            txt, st = f"● {dev.state}", "critical"
        self.conn_pill.configure(text=txt, bg=p[f"{st}_bg"], fg=p[f"{st}_fg"])

    def _bind_heading(self, tree: ttk.Treeview, col: str, key: str) -> None:
        tid = id(tree)

        def _upd() -> None:
            base = self._t(key)
            self._tree_base_headings[(tid, col)] = base
            cur = self._tree_sort_state.get(tid)
            suffix = ""
            if cur and cur[0] == col:
                suffix = " ▼" if cur[1] else " ▲"
            tree.heading(col, text=base + suffix, command=lambda t=tree, c=col: self._sort_tree(t, c))

        self._tr_callbacks.append(_upd)
        _upd()

    def _sort_tree(self, tree: ttk.Treeview, col: str) -> None:
        tid = id(tree)
        cur = self._tree_sort_state.get(tid)
        reverse = (not cur[1]) if (cur and cur[0] == col) else False
        self._tree_sort_state[tid] = (col, reverse)

        def _sort_key(iid: str) -> tuple[int, float, str]:
            val = str(tree.set(iid, col)).strip()
            # Ưu tiên sắp xếp theo số cho cột PID / RAM / CPU / phần trăm
            cleaned = val.replace("%", "").replace(" MB", "").replace(" GB", "").replace(",", "").strip()
            try:
                return (0, float(cleaned), "")
            except ValueError:
                return (1, 0.0, val.lower())

        children = list(tree.get_children(""))
        children.sort(key=_sort_key, reverse=reverse)
        for idx, iid in enumerate(children):
            tree.move(iid, "", idx)
            self._apply_row_stripe(tree, iid, idx)

        for c in tree["columns"]:
            base = self._tree_base_headings.get((tid, c), tree.heading(c, "text").rstrip(" ▲▼"))
            suffix = (" ▼" if reverse else " ▲") if c == col else ""
            tree.heading(c, text=base + suffix, command=lambda t=tree, cc=c: self._sort_tree(t, cc))

    def _apply_row_stripe(self, tree: ttk.Treeview, iid: str, idx: int) -> None:
        existing = [tg for tg in tree.item(iid, "tags") if tg not in ("odd", "even")]
        existing.append("odd" if idx % 2 else "even")
        tree.item(iid, tags=tuple(existing))

    def _make_tree(self, parent: tk.Widget, columns: tuple[str, ...], headings: dict[str, tuple[str, int, str]]) -> ttk.Treeview:
        wrap = tk.Frame(parent, bg=self.p["surface"])
        wrap.pack(fill="both", expand=True)
        self._reg_frame(wrap, "surface")
        sy = ttk.Scrollbar(wrap)
        sy.pack(side="right", fill="y")
        tree = ttk.Treeview(wrap, columns=columns, show="headings", yscrollcommand=sy.set)
        tid = id(tree)
        for col in columns:
            txt, width, anchor = headings[col]
            self._tree_base_headings[(tid, col)] = txt
            tree.heading(col, text=txt, anchor=anchor, command=lambda t=tree, c=col: self._sort_tree(t, c))
            tree.column(col, width=width, anchor=anchor)
        tree.pack(side="left", fill="both", expand=True)
        sy.config(command=tree.yview)
        self.themed_trees.append(tree)
        return tree

    def _build_all_pages(self) -> None:
        builders = [
            ("overview", self._build_overview_page),
            ("battery", self._build_battery_page),
            ("storage", self._build_storage_page),
            ("debloat", self._build_debloat_page),
            ("optimize", self._build_optimize_page),
            ("nfc", self._build_nfc_page),
            ("hardware", self._build_hardware_page),
            ("raw", self._build_raw_page),
        ]
        for key, fn in builders:
            frame = tk.Frame(self.content, bg=self.p["bg"])
            frame.grid(row=0, column=0, sticky="nsew")
            self._reg_frame(frame, "bg")
            self.pages[key] = frame
            fn(frame)

    # ============== Page 1: Overview Dashboard ==============

    def _build_overview_page(self, parent: tk.Frame) -> None:
        # Hero Card (nền sạch + viền accent trái tinh tế)
        self.hero = tk.Frame(parent, bg=self.p["surface"], highlightbackground=self.p["border"], highlightthickness=1)
        self.hero.pack(fill="x", pady=(0, 10))
        self.hero_accent = tk.Frame(self.hero, width=5, bg=self.p["na_bar"])
        self.hero_accent.pack(side="left", fill="y")
        self.hero_inner = tk.Frame(self.hero, bg=self.p["surface"], padx=18, pady=14)
        self.hero_inner.pack(side="left", fill="both", expand=True)

        self.gauge = ScoreGauge(self.hero_inner, size=110)
        self.gauge.pack(side="left", padx=(0, 20))

        self.hero_mid = tk.Frame(self.hero_inner, bg=self.p["surface"])
        self.hero_mid.pack(side="left", fill="both", expand=True)
        self.hero_title = tk.Label(self.hero_mid, text="Đang chuẩn bị kiểm tra...", bg=self.p["surface"], fg=self.p["text"], font=("Segoe UI", 16, "bold"), anchor="w")
        self.hero_title.pack(fill="x")
        self.hero_meta = tk.Label(self.hero_mid, text="Cắm điện thoại Android (bật USB Debugging) để bắt đầu chẩn đoán.", bg=self.p["surface"], fg=self.p["muted"], font=("Segoe UI", 9), anchor="w")
        self.hero_meta.pack(fill="x", pady=(3, 6))
        self.hero_recs = tk.Label(self.hero_mid, text="", bg=self.p["surface"], fg=self.p["text_sec"], font=("Segoe UI", 9), anchor="w", justify="left", wraplength=740)
        self.hero_recs.pack(fill="x")
        self._bind_wrap(self.hero_recs, self.hero_mid, pad=12)

        # Quick actions strip
        qa = tk.Frame(parent, bg=self.p["bg"])
        qa.pack(fill="x", pady=(0, 10))
        self._reg_frame(qa, "bg")
        for col in range(4):
            qa.columnconfigure(col, weight=1, uniform="qa")

        quick_defs = [
            ("qa_debloat_title", "qa_debloat_desc", lambda: self._show_page("debloat")),
            ("qa_opt_title", "qa_opt_desc", lambda: self._show_page("optimize")),
            ("qa_nfc_title", "qa_nfc_desc", lambda: self._show_page("nfc")),
            ("qa_raw_title", "qa_raw_desc", lambda: self._show_page("raw")),
        ]
        for idx, (tk_title, tk_desc, cmd) in enumerate(quick_defs):
            c = self._make_card(qa, padx=12, pady=10)
            c.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 5, 0 if idx == 3 else 5))
            c.configure(cursor="hand2")
            t = self._reg_label(tk.Label(c, text="", font=("Segoe UI", 9, "bold"), anchor="w"), "text", "surface")
            self._bind_text(t, tk_title)
            t.pack(anchor="w")
            d = self._reg_label(tk.Label(c, text="", font=("Segoe UI", 8), anchor="w"), "muted", "surface")
            self._bind_text(d, tk_desc)
            d.pack(anchor="w", pady=(2, 0))
            for w in (c, t, d):
                w.bind("<Button-1>", lambda _e, fn=cmd: fn())
                w.bind("<Enter>", lambda _e, cd=c: cd.configure(highlightbackground=self.p["accent"]))
                w.bind("<Leave>", lambda _e, cd=c: cd.configure(highlightbackground=self.p["border"]))

        # 3x3 Health Cards Grid
        grid = tk.Frame(parent, bg=self.p["bg"])
        grid.pack(fill="both", expand=True)
        self._reg_frame(grid, "bg")
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform="hc")
        for r in range(3):
            grid.rowconfigure(r, weight=1, uniform="hc")

        for idx, mod in enumerate(ALL_MODULES):
            r, c = divmod(idx, 3)
            card = self._make_card(grid, padx=14, pady=12)
            card.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else 5, 0 if c == 2 else 5), pady=(0 if r == 0 else 5, 0 if r == 2 else 5))
            card.configure(cursor="hand2")

            top = tk.Frame(card, bg=self.p["surface"])
            top.pack(fill="x")
            self._reg_frame(top, "surface")
            title_lbl = self._reg_label(tk.Label(top, text=MODULE_TITLES[mod], font=("Segoe UI", 10, "bold"), anchor="w"), "text", "surface")
            self._bind_text(title_lbl, f"mod_{mod}")
            title_lbl.pack(side="left")
            badge_lbl = tk.Label(top, text="—", bg=self.p["na_bg"], fg=self.p["na_fg"], font=("Segoe UI", 8, "bold"), padx=8, pady=2)
            badge_lbl.pack(side="right")

            sum_lbl = self._reg_label(
                tk.Label(card, text="Chưa kiểm tra", font=("Segoe UI", 9), anchor="w", justify="left", wraplength=260),
                "muted",
                "surface",
            )
            sum_lbl.pack(fill="x", pady=(8, 6))
            self._bind_wrap(sum_lbl, card, pad=30)

            bar_bg = tk.Frame(card, bg=self.p["track"], height=5)
            bar_bg.pack(side="bottom", fill="x")
            bar_fill = tk.Frame(bar_bg, bg=self.p["na_bar"], height=5)
            bar_fill.place(x=0, y=0, relwidth=0.0, relheight=1.0)

            target_page = MODULE_TO_PAGE.get(mod, "overview")
            for w in (card, top, title_lbl, badge_lbl, sum_lbl):
                w.bind("<Button-1>", lambda _e, pg=target_page: self._show_page(pg))
                w.bind("<Enter>", lambda _e, cd=card: cd.configure(highlightbackground=self.p["accent"]))
                w.bind("<Leave>", lambda _e, cd=card: cd.configure(highlightbackground=self.p["border"]))

            self.overview_cards[mod] = {"card": card, "badge": badge_lbl, "summary": sum_lbl, "bar_bg": bar_bg, "bar_fill": bar_fill}

        self._reg_label(
            tk.Label(parent, text=_weights_explanation(), font=("Segoe UI", 7), anchor="w", justify="left", wraplength=940),
            "muted",
            "bg",
        ).pack(fill="x", pady=(6, 0))

    # ============== Page 2: Battery & Thermal ==============

    def _build_battery_page(self, parent: tk.Frame) -> None:
        top_card = self._make_card(parent, padx=18, pady=14)
        top_card.pack(fill="x", pady=(0, 10))
        self.bat_graphic = BatteryGraphic(top_card, self.p)
        self.bat_graphic.pack(side="left", padx=(0, 20))

        kpi_grid = tk.Frame(top_card, bg=self.p["surface"])
        kpi_grid.pack(side="left", fill="both", expand=True)
        self._reg_frame(kpi_grid, "surface")
        self.bat_kpis: dict[str, tk.Label] = {}
        defs = [
            ("status", "Trạng thái"),
            ("health", "Tình trạng pin"),
            ("wear", "Độ chai / Dung lượng"),
            ("cycle", "Số chu kỳ sạc"),
            ("temp", "Nhiệt độ pin"),
            ("voltage", "Điện áp"),
        ]
        for i, (k, lbl) in enumerate(defs):
            r, c = divmod(i, 3)
            kpi_grid.columnconfigure(c, weight=1)
            box = tk.Frame(kpi_grid, bg=self.p["surface"])
            box.grid(row=r, column=c, sticky="w", padx=(0, 18), pady=4)
            self._reg_frame(box, "surface")
            cap = self._reg_label(tk.Label(box, text=lbl, font=("Segoe UI", 8)), "muted", "surface")
            self._bind_text(cap, f"bat_kpi_{k}")
            cap.pack(anchor="w")
            v = self._reg_label(tk.Label(box, text="—", font=("Segoe UI", 11, "bold")), "text", "surface")
            v.pack(anchor="w")
            self.bat_kpis[k] = v

        split = tk.Frame(parent, bg=self.p["bg"])
        split.pack(fill="both", expand=True)
        self._reg_frame(split, "bg")
        split.rowconfigure(0, weight=1)
        split.columnconfigure(0, weight=3)
        split.columnconfigure(1, weight=2)

        left_c = self._make_card(split, padx=12, pady=10)
        left_c.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._bind_text(self._reg_label(tk.Label(left_c, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "bat_sec_detail").pack(anchor="w", pady=(0, 6))
        self.battery_tree = self._make_tree(
            left_c,
            ("label", "value", "status", "detail"),
            {"label": ("Hạng mục", 200, "w"), "value": ("Giá trị", 160, "w"), "status": ("Đánh giá", 95, "center"), "detail": ("Ghi chú", 220, "w")},
        )
        self._bind_heading(self.battery_tree, "label", "col_label")
        self._bind_heading(self.battery_tree, "value", "col_value")
        self._bind_heading(self.battery_tree, "status", "col_status")
        self._bind_heading(self.battery_tree, "detail", "col_detail")

        right_c = self._make_card(split, padx=12, pady=10)
        right_c.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._bind_text(self._reg_label(tk.Label(right_c, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "bat_sec_thermal").pack(anchor="w", pady=(0, 6))
        self.thermal_tree = self._make_tree(
            right_c,
            ("label", "value", "status"),
            {"label": ("Cảm biến", 170, "w"), "value": ("Nhiệt độ", 100, "center"), "status": ("Đánh giá", 95, "center")},
        )
        self._bind_heading(self.thermal_tree, "label", "col_sensor")
        self._bind_heading(self.thermal_tree, "value", "col_temp")
        self._bind_heading(self.thermal_tree, "status", "col_status")

    # ============== Page 3: Storage & Performance ==============

    def _build_storage_page(self, parent: tk.Frame) -> None:
        meters = tk.Frame(parent, bg=self.p["bg"])
        meters.pack(fill="x", pady=(0, 10))
        self._reg_frame(meters, "bg")
        meters.columnconfigure(0, weight=1, uniform="mt")
        meters.columnconfigure(1, weight=1, uniform="mt")

        sc = self._make_card(meters, padx=16, pady=14)
        sc.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.storage_bar = RoundedBar(sc, self._t("bar_storage"), self.p)
        self._bind_text(self.storage_bar.lbl_title, "bar_storage")
        self.storage_bar.pack(fill="x")

        rc = self._make_card(meters, padx=16, pady=14)
        rc.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.ram_bar = RoundedBar(rc, self._t("bar_ram"), self.p)
        self._bind_text(self.ram_bar.lbl_title, "bar_ram")
        self.ram_bar.pack(fill="x")

        split = tk.Frame(parent, bg=self.p["bg"])
        split.pack(fill="both", expand=True)
        self._reg_frame(split, "bg")
        split.rowconfigure(0, weight=1)
        split.columnconfigure(0, weight=1, uniform="sp")
        split.columnconfigure(1, weight=1, uniform="sp")

        c1 = self._make_card(split, padx=12, pady=10)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._bind_text(self._reg_label(tk.Label(c1, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "sec_storage_detail").pack(anchor="w", pady=(0, 6))
        self.storage_tree = self._make_tree(
            c1,
            ("label", "value", "status", "detail"),
            {"label": ("Hạng mục", 170, "w"), "value": ("Giá trị", 130, "w"), "status": ("Đánh giá", 85, "center"), "detail": ("Ghi chú", 140, "w")},
        )
        for ck, tk_k in (("label", "col_label"), ("value", "col_value"), ("status", "col_status"), ("detail", "col_detail")):
            self._bind_heading(self.storage_tree, ck, tk_k)

        c2 = self._make_card(split, padx=12, pady=10)
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._bind_text(self._reg_label(tk.Label(c2, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "sec_perf_detail").pack(anchor="w", pady=(0, 6))
        self.perf_tree = self._make_tree(
            c2,
            ("label", "value", "status", "detail"),
            {"label": ("Hạng mục", 140, "w"), "value": ("Giá trị", 160, "w"), "status": ("Đánh giá", 80, "center"), "detail": ("Chi tiết", 160, "w")},
        )
        for ck, tk_k in (("label", "col_label"), ("value", "col_value"), ("status", "col_status"), ("detail", "col_detail")):
            self._bind_heading(self.perf_tree, ck, tk_k)

    # ============== Page 4: Debloater (Xóa app rác) ==============

    def _build_debloat_page(self, parent: tk.Frame) -> None:
        # KPI strip
        kpi_row = tk.Frame(parent, bg=self.p["bg"])
        kpi_row.pack(fill="x", pady=(0, 10))
        self._reg_frame(kpi_row, "bg")
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1, uniform="pkpi")

        for idx, (k, title, fg_role) in enumerate(
            [
                ("total", "Tổng ứng dụng", "text"),
                ("safe", "Rác an toàn", "good_fg"),
                ("caution", "Cân nhắc", "warn_fg"),
                ("inactive", "Đã tắt / Đã gỡ", "info_fg"),
            ]
        ):
            card = self._make_card(kpi_row, padx=14, pady=10)
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 5, 0 if idx == 3 else 5))
            self._bind_text(self._reg_label(tk.Label(card, text=title, font=("Segoe UI", 8)), "muted", "surface"), f"pkg_kpi_{k}").pack(anchor="w")
            v = self._reg_label(tk.Label(card, text="—", font=("Segoe UI", 16, "bold")), fg_role, "surface")
            v.pack(anchor="w")
            self.pkg_kpi_labels[k] = v

        # Main card containing filters, actions, table, details
        main = self._make_card(parent, padx=14, pady=12)
        main.pack(fill="both", expand=True)

        # Row 1: Filter pills (full width, never clipped at 1020px)
        f_row = tk.Frame(main, bg=self.p["surface"])
        f_row.pack(fill="x", pady=(0, 6))
        self._reg_frame(f_row, "surface")

        pills = [
            ("safe_or_all", "Gợi ý rác"),
            ("safe", "Rác an toàn"),
            ("caution", "Cân nhắc"),
            ("user", "Người dùng"),
            ("system", "Hệ thống"),
            ("disabled", "Đã tắt"),
            ("removed", "Đã gỡ"),
            ("all", "Tất cả"),
        ]
        for key, label in pills:
            pl = tk.Label(f_row, text=label, font=("Segoe UI", 8, "bold"), padx=10, pady=4, cursor="hand2")
            self._bind_text(pl, f"pill_{key}")
            pl.pack(side="left", padx=(0, 4))
            pl.bind("<Button-1>", lambda _e, fk=key: self._set_pkg_filter(fk))
            self.filter_pills[key] = pl

        # Row 1b: Search & vendor filter (cleanly aligned)
        s_row = tk.Frame(main, bg=self.p["surface"])
        s_row.pack(fill="x", pady=(0, 8))
        self._reg_frame(s_row, "surface")

        self._bind_text(self._reg_label(tk.Label(s_row, text="", font=("Segoe UI", 8, "bold")), "muted", "surface"), "lbl_search").pack(side="left", padx=(0, 6))
        self.pkg_search_entry = ttk.Entry(s_row, textvariable=self.pkg_search_var, width=28)
        self.pkg_search_entry.pack(side="left")
        self.pkg_search_var.trace_add("write", lambda *_: self._refresh_debloat_tree())

        self.pkg_vendor_combo = ttk.Combobox(
            s_row,
            textvariable=self.pkg_vendor_var,
            state="readonly",
            width=16,
            values=("Tất cả hãng", "Samsung", "Xiaomi", "OPPO/Realme", "Vivo", "Google", "Facebook/Meta", "Microsoft", "Bên thứ 3"),
        )
        self.pkg_vendor_combo.pack(side="left", padx=(10, 0))
        self.pkg_vendor_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_debloat_tree())
        self._bind_text(self._reg_label(tk.Label(s_row, text="", font=("Segoe UI", 8)), "muted", "surface"), "sort_hint").pack(side="right")

        # Row 2: Batch actions
        a_row = tk.Frame(main, bg=self.p["surface"])
        a_row.pack(fill="x", pady=(0, 8))
        self._reg_frame(a_row, "surface")

        self.btn_scan_pkg = ttk.Button(a_row, text="", style="Primary.TButton", command=self.scan_packages)
        self._bind_text(self.btn_scan_pkg, "btn_scan_pkg")
        self.btn_scan_pkg.pack(side="left", padx=(0, 6))
        self._bind_text(ttk.Button(a_row, text="", command=self._select_all_safe_bloat), "btn_sel_safe").pack(side="left", padx=(0, 4))
        self._bind_text(ttk.Button(a_row, text="", command=self._clear_pkg_selection), "btn_clear_sel").pack(side="left", padx=(0, 10))

        self.btn_debloat_rm = ttk.Button(a_row, text=self._t("btn_rm_selected", count=0), style="Danger.TButton", command=lambda: self._confirm_pkg_batch("uninstall"))
        self.btn_debloat_rm.pack(side="left", padx=(0, 4))
        self.btn_debloat_dis = ttk.Button(a_row, text="", command=lambda: self._confirm_pkg_batch("disable"))
        self._bind_text(self.btn_debloat_dis, "btn_disable")
        self.btn_debloat_dis.pack(side="left", padx=(0, 4))
        self.btn_debloat_res = ttk.Button(a_row, text="", command=self._restore_selected_packages)
        self._bind_text(self.btn_debloat_res, "btn_restore")
        self.btn_debloat_res.pack(side="left", padx=(0, 8))

        self._bind_text(ttk.Button(a_row, text="", command=self._export_packages), "btn_export_list").pack(side="right")
        self._bind_text(ttk.Button(a_row, text="", command=self._open_history_modal), "btn_history").pack(side="right", padx=(0, 6))

        # Safety option
        opt_row = tk.Frame(main, bg=self.p["surface"])
        opt_row.pack(fill="x", pady=(0, 6))
        self._reg_frame(opt_row, "surface")
        self._bind_text(ttk.Checkbutton(opt_row, text="", variable=self.keep_data_var), "chk_keep_data").pack(side="left")
        self.pkg_count_lbl = self._reg_label(tk.Label(opt_row, text=self._t("pkg_hint_scan"), font=("Segoe UI", 8)), "muted", "surface")
        self.pkg_count_lbl.pack(side="right")

        # Table
        table_box = tk.Frame(main, bg=self.p["surface"])
        table_box.pack(fill="both", expand=True)
        self._reg_frame(table_box, "surface")
        self.pkg_tree = self._make_tree(
            table_box,
            ("sel", "label", "package", "vendor", "risk", "state"),
            {
                "sel": ("Chọn", 50, "center"),
                "label": ("Tên ứng dụng", 190, "w"),
                "package": ("Tên gói (Package)", 260, "w"),
                "vendor": ("Nhóm / Hãng", 105, "center"),
                "risk": ("Phân loại", 115, "center"),
                "state": ("Trạng thái", 130, "center"),
            },
        )
        for ck, tk_k in (("sel", "col_sel"), ("label", "col_app_name"), ("package", "col_package"), ("vendor", "col_vendor"), ("risk", "col_risk"), ("state", "col_state")):
            self._bind_heading(self.pkg_tree, ck, tk_k)
        self.pkg_tree.bind("<Button-1>", self._on_pkg_tree_click)
        self.pkg_tree.bind("<space>", self._on_pkg_tree_space)
        self.pkg_tree.bind("<<TreeviewSelect>>", self._on_pkg_focus_change)

        # Detail footer
        foot = tk.Frame(main, bg=self.p["surface_alt"], highlightbackground=self.p["border"], highlightthickness=1, padx=10, pady=8)
        foot.pack(fill="x", pady=(8, 0))
        self._reg_frame(foot, "card_alt")
        self.pkg_detail_lbl = self._reg_label(
            tk.Label(foot, text=self._t("pkg_footer_hint"), font=("Segoe UI", 8), anchor="w", justify="left", wraplength=580),
            "text_sec",
            "surface_alt",
        )
        self._bind_text(self.pkg_detail_lbl, "pkg_footer_hint")
        self.pkg_detail_lbl.pack(side="left", fill="x", expand=True)
        self._bind_wrap(self.pkg_detail_lbl, foot, pad=300)
        self._bind_text(ttk.Button(foot, text="", command=lambda: self._single_focused_pkg_action("open_info")), "btn_open_info").pack(side="right", padx=(4, 0))
        self._bind_text(ttk.Button(foot, text="", command=lambda: self._single_focused_pkg_action("restrict_bg")), "btn_restrict_bg").pack(side="right", padx=(4, 0))
        self._bind_text(ttk.Button(foot, text="", command=lambda: self._single_focused_pkg_action("force_stop")), "btn_force_stop").pack(side="right", padx=(4, 0))

        self._refresh_filter_pills()

    # ============== Page 5: Optimizer (Tối ưu máy) ==============

    def _build_optimize_page(self, parent: tk.Frame) -> None:
        # Hero Quick Optimize card
        hero = self._make_card(parent, padx=18, pady=16)
        hero.pack(fill="x", pady=(0, 10))
        left = tk.Frame(hero, bg=self.p["surface"])
        left.pack(side="left", fill="both", expand=True)
        self._reg_frame(left, "surface")
        self._bind_text(self._reg_label(tk.Label(left, text="", font=("Segoe UI", 13, "bold"), anchor="w"), "text", "surface"), "opt_hero_title").pack(anchor="w")
        self._bind_text(
            self._reg_label(tk.Label(left, text="", font=("Segoe UI", 9), anchor="w"), "muted", "surface"),
            "opt_hero_desc",
        ).pack(anchor="w", pady=(2, 8))
        opts = tk.Frame(left, bg=self.p["surface"])
        opts.pack(anchor="w")
        self._reg_frame(opts, "surface")
        self._bind_text(ttk.Checkbutton(opts, text="", variable=self.opt_anim_var), "opt_chk_anim").pack(side="left", padx=(0, 16))
        self._bind_text(ttk.Checkbutton(opts, text="", variable=self.opt_dexopt_var), "opt_chk_dexopt").pack(side="left")

        right_btn = tk.Frame(hero, bg=self.p["surface"])
        right_btn.pack(side="right", padx=(16, 0))
        self._reg_frame(right_btn, "surface")
        self.btn_quick_opt = ttk.Button(right_btn, text="", style="Success.TButton", command=self._run_quick_optimize)
        self._bind_text(self.btn_quick_opt, "btn_opt_now")
        self.btn_quick_opt.pack(anchor="e")
        self.opt_result_lbl = self._reg_label(tk.Label(right_btn, text="", font=("Segoe UI", 8), anchor="e"), "good_fg", "surface")
        self.opt_result_lbl.pack(anchor="e", pady=(4, 0))

        # 2x2 utility cards
        grid = tk.Frame(parent, bg=self.p["bg"])
        grid.pack(fill="x", pady=(0, 10))
        self._reg_frame(grid, "bg")
        grid.columnconfigure(0, weight=1, uniform="og")
        grid.columnconfigure(1, weight=1, uniform="og")

        # Card 1: Cache trimmer
        c1 = self._make_card(grid, padx=14, pady=12)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 8))
        self._bind_text(self._reg_label(tk.Label(c1, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "opt_c1_title").pack(anchor="w")
        self._bind_text(self._reg_label(tk.Label(c1, text="", font=("Segoe UI", 8), wraplength=390, justify="left"), "muted", "surface"), "opt_c1_desc").pack(anchor="w", pady=(3, 8))
        self._bind_text(ttk.Button(c1, text="", command=lambda: self._run_opt_task("trim")), "btn_trim_cache").pack(anchor="w")

        # Card 2: Kill bg processes
        c2 = self._make_card(grid, padx=14, pady=12)
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 8))
        self._bind_text(self._reg_label(tk.Label(c2, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "opt_c2_title").pack(anchor="w")
        self._bind_text(self._reg_label(tk.Label(c2, text="", font=("Segoe UI", 8), wraplength=390, justify="left"), "muted", "surface"), "opt_c2_desc").pack(anchor="w", pady=(3, 8))
        self._bind_text(ttk.Button(c2, text="", command=lambda: self._run_opt_task("kill")), "btn_kill_ram").pack(anchor="w")

        # Card 3: Animation Scale
        c3 = self._make_card(grid, padx=14, pady=12)
        c3.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        head3 = tk.Frame(c3, bg=self.p["surface"])
        head3.pack(fill="x")
        self._reg_frame(head3, "surface")
        self._bind_text(self._reg_label(tk.Label(head3, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "opt_c3_title").pack(side="left")
        self.anim_status_lbl = self._reg_label(tk.Label(head3, text=self._t("anim_current", val="—"), font=("Segoe UI", 8, "bold")), "info_fg", "surface")
        self.anim_status_lbl.pack(side="right")
        self._bind_text(self._reg_label(tk.Label(c3, text="", font=("Segoe UI", 8), wraplength=390, justify="left"), "muted", "surface"), "opt_c3_desc").pack(anchor="w", pady=(3, 8))
        anim_btns = tk.Frame(c3, bg=self.p["surface"])
        anim_btns.pack(anchor="w")
        self._reg_frame(anim_btns, "surface")
        self._bind_text(ttk.Button(anim_btns, text="", command=lambda: self._set_anim(0.0)), "btn_anim_0").pack(side="left", padx=(0, 5))
        self._bind_text(ttk.Button(anim_btns, text="", style="Primary.TButton", command=lambda: self._set_anim(0.5)), "btn_anim_05").pack(side="left", padx=(0, 5))
        self._bind_text(ttk.Button(anim_btns, text="", command=lambda: self._set_anim(1.0)), "btn_anim_1").pack(side="left")

        # Card 4: ART Dexopt + Reboot
        c4 = self._make_card(grid, padx=14, pady=12)
        c4.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        self._bind_text(self._reg_label(tk.Label(c4, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "opt_c4_title").pack(anchor="w")
        self._bind_text(self._reg_label(tk.Label(c4, text="", font=("Segoe UI", 8), wraplength=390, justify="left"), "muted", "surface"), "opt_c4_desc").pack(anchor="w", pady=(3, 8))
        d_btns = tk.Frame(c4, bg=self.p["surface"])
        d_btns.pack(anchor="w")
        self._reg_frame(d_btns, "surface")
        self.btn_dexopt = ttk.Button(d_btns, text="", command=self._run_dexopt)
        self._bind_text(self.btn_dexopt, "btn_dexopt")
        self.btn_dexopt.pack(side="left", padx=(0, 6))
        self.btn_dexopt_cancel = ttk.Button(d_btns, text="", command=self._cancel_dexopt, state="disabled")
        self._bind_text(self.btn_dexopt_cancel, "btn_cancel")
        self.btn_dexopt_cancel.pack(side="left")
        btn_reboot = ttk.Button(d_btns, text="", style="Danger.TButton", command=self._confirm_reboot)
        self._bind_text(btn_reboot, "btn_reboot")
        btn_reboot.pack(side="right")
        d_btns.pack_configure(fill="x")
        self._bind_text(self._reg_label(tk.Label(c4, text="", font=("Segoe UI", 7)), "muted", "surface"), "opt_reboot_warn").pack(anchor="e", pady=(4, 0))

        # Heavy running apps card
        proc_card = self._make_card(parent, padx=14, pady=12)
        proc_card.pack(fill="both", expand=True)
        ptop = tk.Frame(proc_card, bg=self.p["surface"])
        ptop.pack(fill="x", pady=(0, 6))
        self._reg_frame(ptop, "surface")
        self._bind_text(self._reg_label(tk.Label(ptop, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "opt_proc_title").pack(side="left")
        self._bind_text(ttk.Button(ptop, text="", command=lambda: self._proc_action("allow_bg")), "btn_allow_bg").pack(side="right", padx=(4, 0))
        self._bind_text(ttk.Button(ptop, text="", command=lambda: self._proc_action("restrict_bg")), "btn_restrict_bg").pack(side="right", padx=(4, 0))
        self._bind_text(ttk.Button(ptop, text="", command=lambda: self._proc_action("force_stop")), "btn_force_stop").pack(side="right", padx=(4, 0))
        self._bind_text(ttk.Button(ptop, text="", command=self.refresh_optimizer_state), "btn_refresh").pack(side="right", padx=(0, 6))

        self.proc_tree = self._make_tree(
            proc_card,
            ("pid", "name", "ram", "cpu", "protect"),
            {
                "pid": ("PID", 70, "center"),
                "name": ("Tên gói ứng dụng", 390, "w"),
                "ram": ("RAM (RSS)", 110, "center"),
                "cpu": ("CPU %", 85, "center"),
                "protect": ("Ghi chú an toàn", 190, "w"),
            },
        )
        self._bind_heading(self.proc_tree, "name", "col_package")
        self._bind_heading(self.proc_tree, "ram", "col_ram")
        self._bind_heading(self.proc_tree, "protect", "col_protect")

    # ============== Page 6: Connectivity & NFC ==============

    def _build_nfc_page(self, parent: tk.Frame) -> None:
        split = tk.Frame(parent, bg=self.p["bg"])
        split.pack(fill="both", expand=True, pady=(0, 10))
        self._reg_frame(split, "bg")
        split.rowconfigure(0, weight=1)
        split.columnconfigure(0, weight=1, uniform="nf")
        split.columnconfigure(1, weight=1, uniform="nf")

        c1 = self._make_card(split, padx=12, pady=10)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._bind_text(self._reg_label(tk.Label(c1, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "sec_conn").pack(anchor="w", pady=(0, 6))
        self.conn_tree = self._make_tree(
            c1,
            ("label", "value", "detail"),
            {"label": ("Kết nối", 130, "w"), "value": ("Trạng thái", 160, "w"), "detail": ("Chi tiết", 180, "w")},
        )
        for ck, tk_k in (("label", "col_conn"), ("value", "col_state"), ("detail", "col_detail")):
            self._bind_heading(self.conn_tree, ck, tk_k)

        c2 = self._make_card(split, padx=12, pady=10)
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        nhead = tk.Frame(c2, bg=self.p["surface"])
        nhead.pack(fill="x", pady=(0, 6))
        self._reg_frame(nhead, "surface")
        self._bind_text(self._reg_label(tk.Label(nhead, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "sec_nfc").pack(side="left")
        self.btn_nfc_off = ttk.Button(nhead, text="", command=lambda: self._toggle_nfc(False), state="disabled")
        self._bind_text(self.btn_nfc_off, "btn_nfc_off")
        self.btn_nfc_off.pack(side="right", padx=(4, 0))
        self.btn_nfc_on = ttk.Button(nhead, text="", command=lambda: self._toggle_nfc(True), state="disabled")
        self._bind_text(self.btn_nfc_on, "btn_nfc_on")
        self.btn_nfc_on.pack(side="right")

        self.nfc_tree = self._make_tree(
            c2,
            ("label", "value", "detail"),
            {"label": ("Hạng mục", 170, "w"), "value": ("Giá trị", 160, "w"), "detail": ("Ghi chú", 140, "w")},
        )
        for ck, tk_k in (("label", "col_label"), ("value", "col_value"), ("detail", "col_detail")):
            self._bind_heading(self.nfc_tree, ck, tk_k)

        # Live Tag Monitor card
        mon = self._make_card(parent, padx=12, pady=10)
        mon.pack(fill="x")
        ctrl = tk.Frame(mon, bg=self.p["surface"])
        ctrl.pack(fill="x", pady=(0, 6))
        self._reg_frame(ctrl, "surface")
        self.btn_monitor = ttk.Button(ctrl, text=self._t("btn_nfc_mon"), style="Primary.TButton", command=self._toggle_monitor, state="disabled")
        self.btn_monitor.pack(side="left", padx=(0, 6))
        self._bind_text(ttk.Button(ctrl, text="", command=self._clear_monitor_log), "btn_clear_log").pack(side="left", padx=(0, 10))
        self._bind_text(ttk.Checkbutton(ctrl, text="", variable=self.tag_only_var), "chk_tag_only").pack(side="left")
        self.monitor_counter_lbl = self._reg_label(tk.Label(ctrl, text="Thẻ/RF: 0", font=("Segoe UI", 9, "bold")), "good_fg", "surface")
        self.monitor_counter_lbl.pack(side="right")

        lbox = tk.Frame(mon, height=160, bg=self.p["console_bg"])
        lbox.pack(fill="x")
        lbox.pack_propagate(False)
        sy = ttk.Scrollbar(lbox)
        sy.pack(side="right", fill="y")
        self.monitor_text = tk.Text(lbox, wrap="none", bg=self.p["console_bg"], fg=self.p["console_fg"], font=("Consolas", 9), padx=10, pady=8, bd=0, yscrollcommand=sy.set)
        self.monitor_text.tag_configure("tag_event", foreground="#4ADE80", font=("Consolas", 9, "bold"))
        self.monitor_text.tag_configure("status", foreground="#93C5FD")
        self.monitor_text.pack(side="left", fill="both", expand=True)
        sy.config(command=self.monitor_text.yview)
        self.monitor_text.config(state="disabled")
        self.themed_texts.append((self.monitor_text, "console"))

    # ============== Page 7: Hardware & Stability ==============

    def _build_hardware_page(self, parent: tk.Frame) -> None:
        split = tk.Frame(parent, bg=self.p["bg"])
        split.pack(fill="both", expand=True)
        self._reg_frame(split, "bg")
        split.rowconfigure(0, weight=1)
        split.columnconfigure(0, weight=1, uniform="hs")
        split.columnconfigure(1, weight=1, uniform="hs")

        c1 = self._make_card(split, padx=12, pady=10)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._bind_text(self._reg_label(tk.Label(c1, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "sec_hw").pack(anchor="w")
        self._bind_text(
            self._reg_label(tk.Label(c1, text="", font=("Segoe UI", 8), wraplength=420, justify="left"), "muted", "surface"),
            "hw_note",
        ).pack(anchor="w", pady=(2, 6))
        self.hw_tree = self._make_tree(
            c1,
            ("label", "value", "status", "detail"),
            {"label": ("Hạng mục", 170, "w"), "value": ("Giá trị", 120, "w"), "status": ("Trạng thái", 85, "center"), "detail": ("Chi tiết", 160, "w")},
        )
        for ck, tk_k in (("label", "col_label"), ("value", "col_value"), ("status", "col_status"), ("detail", "col_detail")):
            self._bind_heading(self.hw_tree, ck, tk_k)

        c2 = self._make_card(split, padx=12, pady=10)
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._bind_text(self._reg_label(tk.Label(c2, text="", font=("Segoe UI", 10, "bold")), "text", "surface"), "sec_stab").pack(anchor="w", pady=(0, 6))
        self.stab_tree = self._make_tree(
            c2,
            ("label", "value", "status", "detail"),
            {"label": ("Hạng mục", 170, "w"), "value": ("Giá trị", 180, "w"), "status": ("Đánh giá", 85, "center"), "detail": ("Ghi chú", 170, "w")},
        )
        for ck, tk_k in (("label", "col_label"), ("value", "col_value"), ("status", "col_status"), ("detail", "col_detail")):
            self._bind_heading(self.stab_tree, ck, tk_k)

    # ============== Page 8: All Details & Raw ==============

    def _build_raw_page(self, parent: tk.Frame) -> None:
        card = self._make_card(parent, padx=12, pady=10)
        card.pack(fill="both", expand=True)

        top = tk.Frame(card, bg=self.p["surface"])
        top.pack(fill="x", pady=(0, 8))
        self._reg_frame(top, "surface")
        self._bind_text(self._reg_label(tk.Label(top, text="", font=("Segoe UI", 9, "bold")), "text", "surface"), "lbl_filter").pack(side="left", padx=(0, 6))
        self.raw_search_entry = ttk.Entry(top, textvariable=self.search_var, width=32)
        self.raw_search_entry.pack(side="left", padx=(0, 14))
        self.search_var.trace_add("write", lambda *_: self._refresh_all_items_tree())

        self._bind_text(self._reg_label(tk.Label(top, text="", font=("Segoe UI", 9, "bold")), "text", "surface"), "lbl_raw_src").pack(side="left", padx=(0, 6))
        self.raw_combo = ttk.Combobox(top, textvariable=self.raw_key_var, state="readonly", width=18)
        self.raw_combo.pack(side="left", padx=(0, 6))
        self.raw_combo.bind("<<ComboboxSelected>>", lambda _e: self._show_selected_raw())
        self._bind_text(ttk.Button(top, text="", command=self._copy_raw), "btn_copy_raw").pack(side="left")

        paned = ttk.PanedWindow(card, orient="vertical")
        paned.pack(fill="both", expand=True)

        tp = tk.Frame(paned, bg=self.p["surface"])
        paned.add(tp, weight=3)
        self.all_tree = self._make_tree(
            tp,
            ("section", "label", "value", "status", "detail"),
            {
                "section": ("Nhóm", 145, "w"),
                "label": ("Hạng mục", 210, "w"),
                "value": ("Giá trị", 220, "w"),
                "status": ("Đánh giá", 95, "center"),
                "detail": ("Ghi chú", 240, "w"),
            },
        )
        for ck, tk_k in (("section", "col_section"), ("label", "col_label"), ("value", "col_value"), ("status", "col_status"), ("detail", "col_detail")):
            self._bind_heading(self.all_tree, ck, tk_k)

        bp = tk.Frame(paned, bg=self.p["surface_alt"])
        paned.add(bp, weight=2)
        sy = ttk.Scrollbar(bp)
        sy.pack(side="right", fill="y")
        self.raw_text = tk.Text(bp, wrap="none", bg=self.p["surface_alt"], fg=self.p["text"], font=("Consolas", 9), padx=10, pady=8, bd=0, yscrollcommand=sy.set)
        self.raw_text.pack(side="left", fill="both", expand=True)
        sy.config(command=self.raw_text.yview)
        self.raw_text.config(state="disabled")
        self.themed_texts.append((self.raw_text, "raw"))

    # ============== Health Scan Logic ==============

    def _selected_device(self) -> Optional[AdbDevice]:
        idx = self.device_combo.current()
        if 0 <= idx < len(self.devices):
            return self.devices[idx]
        return None

    def _set_ready_controls(self, ready: bool) -> None:
        st = "normal" if ready else "disabled"
        self.btn_nfc_on.config(state=st)
        self.btn_nfc_off.config(state=st)
        self.btn_export.config(state="normal" if self.current_report else "disabled")
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.btn_monitor.config(state="normal")
        else:
            self.btn_monitor.config(state=st)

    def _choose_adb(self) -> None:
        ftypes = [("ADB executable", "adb.exe"), ("Tất cả", "*.*")] if os.name == "nt" else [("Tất cả", "*")]
        path = filedialog.askopenfilename(title="Chọn file adb / adb.exe", filetypes=ftypes)
        if not path:
            return
        resolved = find_adb(path)
        if not resolved:
            messagebox.showerror("Không hợp lệ", "Không tìm thấy ADB tại đường dẫn đã chọn.")
            return
        self.adb_path = resolved
        self.sb_adb_lbl.config(text=f"ADB: {os.path.basename(resolved)}\n(iOS không hỗ trợ USB chẩn đoán)")
        self.refresh_devices_and_scan()

    def refresh_devices_and_scan(self) -> None:
        if self.busy:
            return
        if not self.adb_path:
            self.adb_path = find_adb()
        if not self.adb_path:
            self._set_hero(None, "critical", "KHÔNG TÌM THẤY ADB", "Cài Android SDK Platform-Tools hoặc bấm 'Chọn adb.exe...' ở góc trái dưới.", "")
            self.status_var.set("Thiếu adb.exe")
            return
        self.busy = True
        self.btn_scan.config(state="disabled")
        self.progress.configure(value=0)
        self.status_var.set("Đang dò thiết bị Android qua ADB...")
        prev_serial = self._selected_device().serial if self._selected_device() else None
        adb_path = self.adb_path

        def worker() -> None:
            devices, err = list_devices(adb_path)
            if err:
                self.root.after(0, lambda: self._on_scan_error(err))
                return
            if not devices:
                self.root.after(0, self._on_no_devices)
                return
            target = next((d for d in devices if d.serial == prev_serial), devices[0])
            report = inspect_device_health(
                adb_path,
                target,
                on_progress=lambda msg, cur, tot: self.root.after(0, lambda m=msg, c=cur, t=tot: self._update_progress(m, c, t)),
            )
            self.root.after(0, lambda: self._on_scan_done(devices, target, report))

        threading.Thread(target=worker, daemon=True).start()

    def scan_selected_device(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or self.busy:
            return
        self.busy = True
        self.btn_scan.config(state="disabled")
        self.progress.configure(value=0)
        adb_path = self.adb_path
        # Reset caches when switching device
        self.packages = []
        self.selected_pkgs.clear()
        self.anim_scales = {}
        self.running_procs = []

        def worker() -> None:
            report = inspect_device_health(
                adb_path,
                dev,
                on_progress=lambda msg, cur, tot: self.root.after(0, lambda m=msg, c=cur, t=tot: self._update_progress(m, c, t)),
            )
            self.root.after(0, lambda: self._on_scan_done(self.devices, dev, report))

        threading.Thread(target=worker, daemon=True).start()

    def _update_progress(self, msg: str, cur: int, tot: int) -> None:
        self.status_var.set(msg)
        self.progress.configure(maximum=max(1, tot), value=cur)

    def _set_hero(self, score: Optional[int], status: str, title: str, meta: str, recs: str) -> None:
        self._hero_score = score
        self._hero_status = status
        p = self.p
        st = status if status in ("good", "warn", "critical", "info") else "na"
        fg, bar = p[f"{st}_fg"], p[f"{st}_bar"]
        self.hero.configure(bg=p["surface"], highlightbackground=p["border"])
        self.hero_accent.configure(bg=bar)
        self.hero_inner.configure(bg=p["surface"])
        self.hero_mid.configure(bg=p["surface"])
        self.gauge.update_state(score, status, p, bg=p["surface"], empty_text=self._t("gauge_not_scanned"))
        self.hero_title.configure(text=title, bg=p["surface"], fg=fg if st != "na" else p["text"])
        self.hero_meta.configure(text=meta, bg=p["surface"], fg=p["muted"])
        self.hero_recs.configure(text=recs, bg=p["surface"], fg=p["text_sec"])

    def _on_scan_error(self, err: str) -> None:
        self.busy = False
        self.btn_scan.config(state="normal")
        self._set_hero(None, "critical", "LỖI KẾT NỐI ADB", err, "")
        self.status_var.set("Lỗi ADB")
        self._set_ready_controls(False)
        self._update_conn_pill()

    def _on_no_devices(self) -> None:
        self.busy = False
        self.btn_scan.config(state="normal")
        self.devices = []
        self.current_report = None
        self.device_combo["values"] = []
        self.device_var.set("")
        self.progress.configure(value=0)
        self._set_hero(
            None,
            "na",
            "CHƯA PHÁT HIỆN ĐIỆN THOẠI ANDROID",
            "1. Dùng cáp USB truyền dữ liệu  •  2. Bật Gỡ lỗi USB (USB Debugging)  •  3. Bấm 'Cho phép' trên điện thoại",
            "Lưu ý: iPhone (iOS) không mở API chẩn đoán pin/nhiệt độ/NFC hay xóa app qua USB trên Windows.",
        )
        for mod, w in self.overview_cards.items():
            w["badge"].config(text="—", bg=self.p["na_bg"], fg=self.p["na_fg"])  # type: ignore[union-attr]
            w["summary"].config(text="Chưa kết nối thiết bị")  # type: ignore[union-attr]
            w["bar_fill"].place_configure(relwidth=0.0)  # type: ignore[union-attr]
        for t in (self.battery_tree, self.thermal_tree, self.storage_tree, self.perf_tree, self.conn_tree, self.nfc_tree, self.hw_tree, self.stab_tree, self.all_tree, self.pkg_tree, self.proc_tree):
            self._clear_tree(t)
        self.storage_bar.set_value(None, "—", "na")
        self.ram_bar.set_value(None, "—", "na")
        self._update_battery_visual()
        self.status_var.set("Chưa có thiết bị kết nối")
        self._set_ready_controls(False)
        self._update_conn_pill()

    def _on_scan_done(self, devices: list[AdbDevice], selected: AdbDevice, report: HealthReport) -> None:
        self.busy = False
        self.btn_scan.config(state="normal")
        self.devices = devices
        self.current_report = report
        self.device_combo["values"] = [d.display_name for d in devices]
        idx = next((i for i, d in enumerate(devices) if d.serial == selected.serial), 0)
        self.device_combo.current(idx)
        self.render_report(report)
        self.status_var.set(f"Hoàn tất quét lúc {report.checked_at} — {selected.serial}")
        self._set_ready_controls(selected.state == "device")
        self._update_conn_pill()

    def _clear_tree(self, tree: ttk.Treeview) -> None:
        for item in tree.get_children():
            tree.delete(item)

    def _fill_section_tree(self, tree: ttk.Treeview, sec: Optional[SectionResult], cols: tuple[str, ...]) -> None:
        self._clear_tree(tree)
        if not sec:
            return
        for idx, it in enumerate(sec.items):
            st_text = self._t(f"st_{it.status}") if it.status in ("good", "warn", "critical", "info", "na") else STATUS_LABELS.get(it.status, it.status)
            row_map = {"label": it.label, "value": it.value, "status": st_text, "detail": it.detail}
            stripe = "odd" if idx % 2 else "even"
            tree.insert("", "end", values=tuple(row_map[c] for c in cols), tags=(it.status, stripe))

    def _update_battery_visual(self) -> None:
        bat = self.current_report.sections.get("battery") if self.current_report else None
        if not bat or not bat.data:
            self.bat_graphic.update_state(None, False, "na", self.p)
            for lbl in self.bat_kpis.values():
                lbl.config(text="—")
            return
        d = bat.data
        pct = d.get("level_pct")
        charging = "đang sạc" in str(d.get("status", "")).lower()
        self.bat_graphic.update_state(pct, charging, bat.status, self.p)
        self.bat_kpis["status"].config(text=f"{d.get('status', '—')} ({d.get('power_source', '')})")
        self.bat_kpis["health"].config(text=d.get("health_label", "—"))
        wear = d.get("wear_capacity_pct")
        self.bat_kpis["wear"].config(text=f"{wear:.0f}%" if wear is not None else "Không rõ")
        cyc = d.get("cycle_count")
        self.bat_kpis["cycle"].config(text=f"~{round(cyc)} chu kỳ" if cyc is not None else "Không rõ")
        tmp = d.get("temperature_c")
        self.bat_kpis["temp"].config(text=f"{tmp:.1f} °C" if tmp is not None else "—")
        vol = d.get("voltage_mv")
        self.bat_kpis["voltage"].config(text=f"{vol} mV" if vol is not None else "—")

    def render_report(self, report: HealthReport) -> None:
        meta_parts = [report.device_label]
        if report.android_version:
            meta_parts.append(f"Android {report.android_version}")
        if report.platform:
            meta_parts.append(report.platform)
        meta_parts.append(f"Serial: {report.serial}")
        meta_parts.append(f"Lúc {report.checked_at}")

        recs_text = report.overall_summary
        if report.recommendations:
            top = report.recommendations[:3]
            recs_text += "\nKhuyến nghị nổi bật: " + " | ".join(top)
            if len(report.recommendations) > 3:
                recs_text += f" (+{len(report.recommendations) - 3} lưu ý khác)"
        self._set_hero(report.overall_score, report.overall_status, report.overall_label, "  •  ".join(meta_parts), recs_text)

        p = self.p
        for mod in ALL_MODULES:
            sec = report.sections.get(mod)
            w = self.overview_cards[mod]
            if not sec:
                w["badge"].config(text="—", bg=p["na_bg"], fg=p["na_fg"])  # type: ignore[union-attr]
                w["summary"].config(text="Không kiểm tra")  # type: ignore[union-attr]
                w["bar_bg"].config(bg=p["track"])  # type: ignore[union-attr]
                w["bar_fill"].config(bg=p["na_bar"])  # type: ignore[union-attr]
                w["bar_fill"].place_configure(relwidth=0.0)  # type: ignore[union-attr]
                continue
            st = sec.status if sec.status in ("good", "warn", "critical", "info") else "na"
            badge_txt = f"{sec.score}/100" if sec.score is not None else self._t(f"st_{st}")
            w["badge"].config(text=badge_txt, bg=p[f"{st}_bg"], fg=p[f"{st}_fg"])  # type: ignore[union-attr]
            w["summary"].config(text=sec.summary or "Đã kiểm tra")  # type: ignore[union-attr]
            w["bar_bg"].config(bg=p["track"])  # type: ignore[union-attr]
            w["bar_fill"].config(bg=p[f"{st}_bar"])  # type: ignore[union-attr]
            w["bar_fill"].place_configure(relwidth=(sec.score / 100.0) if sec.score is not None else 0.0)  # type: ignore[union-attr]

        self._update_battery_visual()
        self._fill_section_tree(self.battery_tree, report.sections.get("battery"), ("label", "value", "status", "detail"))
        self._fill_section_tree(self.thermal_tree, report.sections.get("thermal"), ("label", "value", "status"))

        st_sec = report.sections.get("storage")
        pf_sec = report.sections.get("performance")
        if st_sec and st_sec.data.get("internal"):
            d = st_sec.data["internal"]
            pct = float(d["use_pct"])
            sc = "critical" if pct >= 92 else "warn" if pct >= 82 else "good"
            self.storage_bar.set_value(pct, f"{format_bytes_gb(d['used_bytes'])} / {format_bytes_gb(d['total_bytes'])} ({pct:.0f}%)", sc)
        else:
            self.storage_bar.set_value(None, "Không có dữ liệu", "na")
        if pf_sec and pf_sec.data.get("memory"):
            m = pf_sec.data["memory"]
            pct = float(m["use_pct"])
            mc = "critical" if pct >= 92 else "warn" if pct >= 82 else "good"
            self.ram_bar.set_value(pct, f"{format_bytes_gb(m['used_bytes'])} / {format_bytes_gb(m['total_bytes'])} ({pct:.0f}%)", mc)
        else:
            self.ram_bar.set_value(None, "Không có dữ liệu", "na")

        self._fill_section_tree(self.storage_tree, st_sec, ("label", "value", "status", "detail"))
        self._fill_section_tree(self.perf_tree, pf_sec, ("label", "value", "status", "detail"))
        self._fill_section_tree(self.conn_tree, report.sections.get("connectivity"), ("label", "value", "detail"))
        self._fill_section_tree(self.nfc_tree, report.sections.get("nfc"), ("label", "value", "detail"))
        self._fill_section_tree(self.hw_tree, report.sections.get("hardware"), ("label", "value", "status", "detail"))
        self._fill_section_tree(self.stab_tree, report.sections.get("stability"), ("label", "value", "status", "detail"))

        self._refresh_all_items_tree()
        raw_keys = sorted(report.raw_outputs.keys())
        self.raw_combo["values"] = raw_keys
        if raw_keys:
            self.raw_key_var.set(raw_keys[0])
            self._show_selected_raw()
        else:
            self.raw_key_var.set("")
            self._set_raw_text("Không có dữ liệu gốc.")

    # ============== Debloater Logic ==============

    def _set_pkg_filter(self, key: str) -> None:
        self.pkg_filter_var.set(key)
        self._refresh_filter_pills()
        self._refresh_debloat_tree()

    def _refresh_filter_pills(self) -> None:
        p = self.p
        cur = self.pkg_filter_var.get()
        for key, lbl in self.filter_pills.items():
            if key == cur:
                lbl.configure(bg=p["accent"], fg="#FFFFFF")
            else:
                lbl.configure(bg=p["surface_alt"], fg=p["text_sec"])

    def scan_packages(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device":
            self._show_toast("Hãy kết nối một điện thoại Android ở trạng thái Sẵn sàng trước khi quét app.", "warn")
            return
        if self.busy:
            return
        self.busy = True
        self.btn_scan_pkg.config(state="disabled")
        self._start_indeterminate_progress()
        self.status_var.set(self._t("status_scanning_apps"))
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            pkgs, err = list_device_packages(adb_path, serial)
            self.root.after(0, lambda: self._on_packages_loaded(pkgs, err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_packages_loaded(self, pkgs: list[AppPackage], err: Optional[str]) -> None:
        self.busy = False
        self._stop_progress()
        self.btn_scan_pkg.config(state="normal")
        if err:
            self._show_toast(err, "critical")
            self.status_var.set("Lỗi quét ứng dụng")
            return
        self.packages = pkgs
        # Giữ lại selection cho gói còn tồn tại
        valid = {x.package for x in pkgs}
        self.selected_pkgs &= valid
        safe_active = sum(1 for x in pkgs if x.risk == "safe" and x.installed and not x.disabled)
        caution_active = sum(1 for x in pkgs if x.risk == "caution" and x.installed and not x.disabled)
        inactive = sum(1 for x in pkgs if x.disabled or not x.installed)

        self.pkg_kpi_labels["total"].config(text=str(len(pkgs)))
        self.pkg_kpi_labels["safe"].config(text=str(safe_active))
        self.pkg_kpi_labels["caution"].config(text=str(caution_active))
        self.pkg_kpi_labels["inactive"].config(text=str(inactive))

        # Cập nhật badge trên sidebar
        badge = self.nav_buttons["debloat"]["badge"]
        if safe_active > 0:
            badge.config(text=str(safe_active), bg="#059669", fg="#FFFFFF")  # type: ignore[union-attr]
        else:
            badge.config(text="", bg=self.p["sidebar"])  # type: ignore[union-attr]

        self._refresh_debloat_tree()
        self.status_var.set(f"Đã nạp {len(pkgs)} ứng dụng ({safe_active} rác an toàn gợi ý).")
        if safe_active > 0:
            self._show_toast(f"Phát hiện {safe_active} ứng dụng rác an toàn có thể gỡ/tắt và {caution_active} mục cân nhắc.", "good")

    def _refresh_debloat_tree(self) -> None:
        self._clear_tree(self.pkg_tree)
        fk = self.pkg_filter_var.get()
        vendor_f = self.pkg_vendor_var.get()
        q = self.pkg_search_var.get().strip().lower()

        filtered: list[AppPackage] = []
        for app in self.packages:
            if fk == "safe_or_all" and not (app.risk in ("safe", "caution") and app.installed and not app.disabled):
                continue
            elif fk == "safe" and not (app.risk == "safe" and app.installed and not app.disabled):
                continue
            elif fk == "caution" and not (app.risk == "caution" and app.installed and not app.disabled):
                continue
            elif fk == "user" and not (app.risk == "user" and app.installed):
                continue
            elif fk == "system" and not (app.is_system and app.installed):
                continue
            elif fk == "disabled" and not (app.installed and app.disabled):
                continue
            elif fk == "removed" and app.installed:
                continue
            if vendor_f != "Tất cả hãng" and app.vendor != vendor_f:
                continue
            if q and q not in f"{app.label} {app.package} {app.vendor} {app.note}".lower():
                continue
            filtered.append(app)

        self.filtered_packages = filtered
        for idx, app in enumerate(filtered):
            if app.risk == "protected":
                chk = "🔒"
            else:
                chk = "☑" if app.package in self.selected_pkgs else "☐"
            stripe = "odd" if idx % 2 else "even"
            self.pkg_tree.insert(
                "",
                "end",
                iid=app.package,
                values=(chk, app.label, app.package, app.vendor, app.risk_label, app.state_label),
                tags=(app.risk, stripe),
            )

        self.pkg_count_lbl.config(text=self._t("pkg_count", shown=len(filtered), total=len(self.packages)))
        self._update_selected_count()

    def _update_selected_count(self) -> None:
        n = len(self.selected_pkgs)
        self.btn_debloat_rm.config(text=self._t("btn_rm_selected", count=n), state="normal" if n > 0 else "disabled")
        self.btn_debloat_dis.config(state="normal" if n > 0 else "disabled")
        self.btn_debloat_res.config(state="normal" if n > 0 else "disabled")

    def _toggle_pkg_check(self, pkg: str) -> None:
        app = next((a for a in self.packages if a.package == pkg), None)
        if not app or app.risk == "protected":
            return
        if pkg in self.selected_pkgs:
            self.selected_pkgs.remove(pkg)
        else:
            self.selected_pkgs.add(pkg)
        if self.pkg_tree.exists(pkg):
            chk = "☑" if pkg in self.selected_pkgs else "☐"
            self.pkg_tree.set(pkg, "sel", chk)
        self._update_selected_count()

    def _on_pkg_tree_click(self, event: tk.Event) -> None:
        col = self.pkg_tree.identify_column(event.x)
        row = self.pkg_tree.identify_row(event.y)
        if row and col == "#1":
            self._toggle_pkg_check(row)

    def _on_pkg_tree_space(self, _event: tk.Event) -> str:
        sel = self.pkg_tree.selection()
        for pkg in sel:
            self._toggle_pkg_check(pkg)
        return "break"

    def _on_pkg_focus_change(self, _event: tk.Event) -> None:
        sel = self.pkg_tree.selection()
        if not sel:
            return
        app = next((a for a in self.packages if a.package == sel[0]), None)
        if not app:
            return
        self.pkg_detail_lbl.config(
            text=f"{app.label} ({app.package}) — {app.risk_label}\n{app.note}"
        )

    def _select_all_safe_bloat(self) -> None:
        count = 0
        for app in self.filtered_packages:
            if app.risk == "safe" and app.installed and not app.disabled:
                self.selected_pkgs.add(app.package)
                if self.pkg_tree.exists(app.package):
                    self.pkg_tree.set(app.package, "sel", "☑")
                count += 1
        self._update_selected_count()
        self._show_toast(f"Đã chọn {count} ứng dụng rác an toàn trong danh sách hiện tại (không tự chọn mục Cân nhắc).", "info")

    def _clear_pkg_selection(self) -> None:
        self.selected_pkgs.clear()
        for app in self.filtered_packages:
            if app.risk != "protected" and self.pkg_tree.exists(app.package):
                self.pkg_tree.set(app.package, "sel", "☐")
        self._update_selected_count()

    def _confirm_pkg_batch(self, action: str) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device":
            return
        chosen = [a for a in self.packages if a.package in self.selected_pkgs and a.risk != "protected"]
        if not chosen:
            return

        # Modal xác nhận an toàn
        modal = tk.Toplevel(self.root)
        modal.title("Xác nhận thao tác ứng dụng")
        modal.geometry("560x440")
        modal.transient(self.root)
        modal.grab_set()
        modal.configure(bg=self.p["surface"])

        verb = "Gỡ cài đặt" if action == "uninstall" else "Vô hiệu hóa (Disable)"
        caution_n = sum(1 for a in chosen if a.risk in ("caution", "system"))
        user_n = sum(1 for a in chosen if not a.is_system)

        tk.Label(modal, text=f"{verb} {len(chosen)} ứng dụng?", bg=self.p["surface"], fg=self.p["text"], font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x", padx=18, pady=(16, 4))
        warn_lines = []
        if action == "uninstall":
            warn_lines.append("• App hệ thống chỉ gỡ cho người dùng hiện tại (--user 0) — khôi phục được trong mục Lịch sử.")
            if user_n > 0:
                warn_lines.append(f"• Có {user_n} app NGƯỜI DÙNG: gỡ sẽ phải cài lại từ CH Play/kho ứng dụng.")
        else:
            warn_lines.append("• Vô hiệu hóa sẽ ẩn và dừng app ngay — bật lại 1 chạm bất cứ lúc nào.")
        if caution_n > 0:
            warn_lines.append(f"• Lưu ý: có {caution_n} mục thuộc nhóm 'Cân nhắc' hoặc 'Hệ thống'. Kiểm tra kỹ danh sách!")
        tk.Label(modal, text="\n".join(warn_lines), bg=self.p["warn_bg"], fg=self.p["warn_fg"], font=("Segoe UI", 8), justify="left", anchor="w", padx=10, pady=8).pack(fill="x", padx=18, pady=(6, 10))

        lst_box = tk.Frame(modal, bg=self.p["surface_alt"], highlightbackground=self.p["border"], highlightthickness=1)
        lst_box.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        sy = ttk.Scrollbar(lst_box)
        sy.pack(side="right", fill="y")
        txt = tk.Text(lst_box, bg=self.p["surface_alt"], fg=self.p["text"], font=("Consolas", 9), bd=0, padx=10, pady=8, yscrollcommand=sy.set)
        for a in chosen:
            txt.insert("end", f"[{a.risk_label}] {a.label} — {a.package}\n")
        txt.config(state="disabled")
        txt.pack(side="left", fill="both", expand=True)
        sy.config(command=txt.yview)

        btn_row = tk.Frame(modal, bg=self.p["surface"])
        btn_row.pack(fill="x", padx=18, pady=(0, 14))

        def proceed() -> None:
            modal.destroy()
            self._execute_pkg_batch(chosen, action)

        ttk.Button(btn_row, text="Hủy", command=modal.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(btn_row, text=f"Xác nhận {verb}", style="Danger.TButton" if action == "uninstall" else "Primary.TButton", command=proceed).pack(side="right")

    def _restore_selected_packages(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device":
            return
        chosen = [a for a in self.packages if a.package in self.selected_pkgs]
        if not chosen:
            return
        removed = [a for a in chosen if not a.installed]
        disabled = [a for a in chosen if a.installed and a.disabled]
        if not removed and not disabled:
            self._show_toast("Các app đã chọn hiện đều đang hoạt động bình thường.", "info")
            return
        if removed:
            self._execute_pkg_batch(removed, "restore")
        elif disabled:
            self._execute_pkg_batch(disabled, "enable")

    def _execute_pkg_batch(self, target_apps: list[AppPackage], action: str) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or self.busy:
            return
        self.busy = True
        self.progress.configure(value=0, maximum=max(1, len(target_apps)))
        adb_path, serial = self.adb_path, dev.serial
        keep_data = self.keep_data_var.get()

        def worker() -> None:
            records = batch_package_action(
                adb_path,
                serial,
                target_apps,
                action,
                keep_data=keep_data,
                on_progress=lambda msg, cur, tot: self.root.after(0, lambda m=msg, c=cur, t=tot: self._update_progress(m, c, t)),
            )
            self.root.after(0, lambda: self._on_pkg_batch_done(action, records))

        threading.Thread(target=worker, daemon=True).start()

    def _on_pkg_batch_done(self, action: str, records: list[ActionRecord]) -> None:
        self.busy = False
        ok_n = sum(1 for r in records if r.ok)
        fail = [r for r in records if not r.ok]
        self.selected_pkgs.clear()
        verb = {"uninstall": "Gỡ", "disable": "Vô hiệu hóa", "enable": "Bật lại", "restore": "Khôi phục"}.get(action, action)
        if fail:
            detail = "; ".join(f"{r.package}: {r.message[:60]}" for r in fail[:2])
            self._show_toast(f"{verb}: {ok_n} thành công, {len(fail)} thất bại ({detail}).", "warn")
        else:
            self._show_toast(f"{verb} thành công {ok_n}/{len(records)} ứng dụng!", "good")
        # Tự quét lại để cập nhật trạng thái thực tế
        self.scan_packages()

    def _single_focused_pkg_action(self, action: str) -> None:
        dev = self._selected_device()
        sel = self.pkg_tree.selection()
        if not dev or not self.adb_path or dev.state != "device" or not sel or self.busy:
            return
        app = next((a for a in self.packages if a.package == sel[0]), None)
        if not app:
            return
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            recs = batch_package_action(adb_path, serial, [app], action)
            rec = recs[0]
            self.root.after(0, lambda: self._show_toast(f"{app.label}: {rec.message}", "good" if rec.ok else "warn"))

        threading.Thread(target=worker, daemon=True).start()

    def _export_packages(self) -> None:
        dev = self._selected_device()
        if not self.packages or not dev:
            return
        path = filedialog.asksaveasfilename(
            title="Xuất danh sách ứng dụng",
            initialfile=f"apps_{dev.serial}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            defaultextension=".json",
            filetypes=[("JSON (.json)", "*.json")],
        )
        if not path:
            return
        try:
            export_package_list(Path(path), self.filtered_packages or self.packages, dev.serial)
            self._show_toast(f"Đã xuất danh sách ứng dụng tại {Path(path).name}", "good")
        except OSError as exc:
            messagebox.showerror("Lỗi xuất file", str(exc))

    def _open_history_modal(self) -> None:
        dev = self._selected_device()
        if not dev:
            return
        records = load_action_history(dev.serial)
        modal = tk.Toplevel(self.root)
        modal.title(f"Lịch sử & Khôi phục — {dev.serial}")
        modal.geometry("760x480")
        modal.transient(self.root)
        modal.grab_set()
        modal.configure(bg=self.p["surface"])

        tk.Label(modal, text="Lịch sử gỡ / tắt / hạn chế nền đã lưu", bg=self.p["surface"], fg=self.p["text"], font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x", padx=16, pady=(14, 2))
        tk.Label(modal, text="Chọn các dòng bên dưới để khôi phục/bật lại ngay trên thiết bị.", bg=self.p["surface"], fg=self.p["muted"], font=("Segoe UI", 8), anchor="w").pack(fill="x", padx=16, pady=(0, 8))

        h_box = tk.Frame(modal, bg=self.p["surface"])
        h_box.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        tree = self._make_tree(
            h_box,
            ("time", "action", "package", "note"),
            {"time": ("Thời điểm", 145, "w"), "action": ("Thao tác", 100, "center"), "package": ("Package", 260, "w"), "note": ("Kết quả", 200, "w")},
        )
        # Hiển thị mới nhất lên đầu
        action_labels = {"uninstall": "Đã gỡ", "disable": "Đã tắt", "enable": "Đã bật lại", "restore": "Đã khôi phục", "restrict_bg": "Hạn chế nền", "allow_bg": "Mở nền"}
        for idx, rec in enumerate(reversed(records)):
            tree.insert("", "end", iid=str(idx), values=(rec.timestamp, action_labels.get(rec.action, rec.action), rec.package, rec.message))

        row = tk.Frame(modal, bg=self.p["surface"])
        row.pack(fill="x", padx=16, pady=(0, 14))
        rev_records = list(reversed(records))

        def restore_chosen() -> None:
            sel = tree.selection()
            if not sel or not self.adb_path or dev.state != "device":
                return
            to_restore: list[tuple[AppPackage, str]] = []
            seen: set[str] = set()
            for iid in sel:
                r = rev_records[int(iid)]
                if r.package in seen:
                    continue
                seen.add(r.package)
                act = "restore" if r.action == "uninstall" else "enable" if r.action == "disable" else "allow_bg" if r.action == "restrict_bg" else ""
                if act:
                    to_restore.append((AppPackage(package=r.package, is_system=r.is_system, label=r.package), act))
            if not to_restore:
                return
            modal.destroy()
            adb_path, serial = self.adb_path, dev.serial

            def worker() -> None:
                done_ok = 0
                for app_obj, act in to_restore:
                    recs = batch_package_action(adb_path, serial, [app_obj], act)
                    if recs and recs[0].ok:
                        done_ok += 1
                self.root.after(0, lambda: (self._show_toast(f"Đã khôi phục/bật lại {done_ok}/{len(to_restore)} mục!", "good"), self.scan_packages()))

            threading.Thread(target=worker, daemon=True).start()

        ttk.Button(row, text="Đóng", command=modal.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(row, text="Khôi phục / Bật lại mục đã chọn", style="Primary.TButton", command=restore_chosen).pack(side="right")

    # ============== Optimizer Logic ==============

    def refresh_optimizer_state(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device":
            return
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            scales = get_animation_scales(adb_path, serial)
            procs = list_heavy_running_apps(adb_path, serial)
            self.root.after(0, lambda: self._on_opt_state_loaded(scales, procs))

        threading.Thread(target=worker, daemon=True).start()

    def _on_opt_state_loaded(self, scales: dict[str, Optional[float]], procs: list[RunningProcess]) -> None:
        self.anim_scales = scales
        vals = [v for v in scales.values() if v is not None]
        if vals:
            avg = sum(vals) / len(vals)
            self.anim_status_lbl.config(text=self._t("anim_current", val=f"{avg:g}×"))
        else:
            self.anim_status_lbl.config(text=self._t("anim_current", val="—"))

        self.running_procs = procs
        self._clear_tree(self.proc_tree)
        for idx, pr in enumerate(procs):
            prot = is_protected_package(pr.name)
            cpu_txt = f"{pr.cpu_pct:.1f}%" if pr.cpu_pct is not None else "—"
            stripe = "odd" if idx % 2 else "even"
            self.proc_tree.insert(
                "",
                "end",
                iid=pr.name,
                values=(pr.pid, pr.name, f"{pr.ram_mb:.1f} MB", cpu_txt, "🔒 Cốt lõi (khóa)" if prot else "Có thể dừng/hạn chế"),
                tags=("protected" if prot else "user", stripe),
            )

    def _run_opt_task(self, kind: str) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device" or self.busy:
            self._show_toast("Chưa có điện thoại sẵn sàng.", "warn")
            return
        self.busy = True
        self._start_indeterminate_progress()
        self.status_var.set(self._t("status_optimizing"))
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            res = trim_app_caches(adb_path, serial) if kind == "trim" else kill_background_processes(adb_path, serial)
            self.root.after(0, lambda: self._on_single_opt_done(res))

        threading.Thread(target=worker, daemon=True).start()

    def _on_single_opt_done(self, res: OptimizeResult) -> None:
        self.busy = False
        self._stop_progress()
        self.status_var.set(res.title)
        self._show_toast(res.summary, "good" if res.ok else "warn")
        self.refresh_optimizer_state()

    def _set_anim(self, scale: float) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device" or self.busy:
            return
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            res = set_animation_scales(adb_path, serial, scale)
            self.root.after(0, lambda: (self._show_toast(res.summary, "good" if res.ok else "warn"), self.refresh_optimizer_state()))

        threading.Thread(target=worker, daemon=True).start()

    def _run_quick_optimize(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device" or self.busy:
            self._show_toast("Hãy kết nối một điện thoại Android sẵn sàng.", "warn")
            return
        self.busy = True
        self.btn_quick_opt.config(state="disabled")
        self.progress.configure(value=0)
        adb_path, serial = self.adb_path, dev.serial
        do_anim = self.opt_anim_var.get()
        do_dex = self.opt_dexopt_var.get()

        def worker() -> None:
            results = run_quick_optimize(
                adb_path,
                serial,
                apply_fast_anim=do_anim,
                run_dexopt=do_dex,
                on_progress=lambda msg, cur, tot: self.root.after(0, lambda m=msg, c=cur, t=tot: self._update_progress(m, c, t)),
            )
            self.root.after(0, lambda: self._on_quick_opt_done(results))

        threading.Thread(target=worker, daemon=True).start()

    def _on_quick_opt_done(self, results: list[OptimizeResult]) -> None:
        self.busy = False
        self.btn_quick_opt.config(state="normal")
        freed_st = sum(r.freed_storage_mb for r in results)
        freed_ram = sum(r.freed_ram_mb for r in results)
        ok_n = sum(1 for r in results if r.ok)
        parts = [f"Hoàn tất {ok_n}/{len(results)} bước"]
        if freed_st >= 1:
            parts.append(f"Cache +{freed_st:.0f} MB")
        if freed_ram >= 5:
            parts.append(f"RAM +{freed_ram:.0f} MB")
        msg = " • ".join(parts)
        self.opt_result_lbl.config(text=msg)
        self._show_toast(msg + " — " + " | ".join(r.summary for r in results if r.ok)[:140], "good" if ok_n == len(results) else "warn")
        self.refresh_optimizer_state()

    def _run_dexopt(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device" or self.busy:
            return
        self.busy = True
        stop_ev = threading.Event()
        self.dexopt_stop = stop_ev
        self.btn_dexopt.config(state="disabled")
        self.btn_dexopt_cancel.config(state="normal")
        self._start_indeterminate_progress()
        self.status_var.set(self._t("status_dexopt"))
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            res = run_dexopt_optimize(adb_path, serial, stop_event=stop_ev)
            self.root.after(0, lambda: self._on_dexopt_done(res))

        threading.Thread(target=worker, daemon=True).start()

    def _cancel_dexopt(self) -> None:
        if self.dexopt_stop:
            self.dexopt_stop.set()

    def _on_dexopt_done(self, res: OptimizeResult) -> None:
        self.busy = False
        self._stop_progress()
        self.btn_dexopt.config(state="normal")
        self.btn_dexopt_cancel.config(state="disabled")
        self.status_var.set(res.title)
        self._show_toast(res.summary, "good" if res.ok else "warn")

    def _proc_action(self, action: str) -> None:
        dev = self._selected_device()
        sel = self.proc_tree.selection()
        if not dev or not self.adb_path or dev.state != "device" or not sel or self.busy:
            return
        pkg = sel[0]
        if is_protected_package(pkg) and action != "allow_bg":
            self._show_toast(f"Bị chặn: {pkg} là tiến trình cốt lõi của hệ thống.", "warn")
            return
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            recs = batch_package_action(adb_path, serial, [AppPackage(package=pkg, label=pkg)], action)
            rec = recs[0]
            self.root.after(0, lambda: (self._show_toast(f"{pkg}: {rec.message}", "good" if rec.ok else "warn"), self.refresh_optimizer_state()))

        threading.Thread(target=worker, daemon=True).start()

    def _confirm_reboot(self) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device":
            return
        if not messagebox.askyesno("Khởi động lại máy", f"Bạn có chắc muốn khởi động lại thiết bị {dev.serial}?"):
            return
        ok, msg = reboot_device(self.adb_path, dev.serial)
        self._show_toast(msg, "good" if ok else "critical")

    # ============== NFC & Raw Logic ==============

    def _refresh_all_items_tree(self) -> None:
        self._clear_tree(self.all_tree)
        if not self.current_report:
            return
        q = self.search_var.get().strip().lower()
        row_idx = 0
        for sec in self.current_report.sections.values():
            for it in sec.items:
                if q and q not in f"{sec.title} {it.label} {it.value} {it.detail}".lower():
                    continue
                st_lbl = self._t(f"st_{it.status}") if it.status in ("good", "warn", "critical", "info", "na") else STATUS_LABELS.get(it.status, it.status)
                stripe = "odd" if row_idx % 2 else "even"
                self.all_tree.insert("", "end", values=(sec.title, it.label, it.value, st_lbl, it.detail), tags=(it.status, stripe))
                row_idx += 1

    def _show_selected_raw(self) -> None:
        if not self.current_report:
            return
        self._set_raw_text(self.current_report.raw_outputs.get(self.raw_key_var.get(), ""))

    def _set_raw_text(self, text: str) -> None:
        self.raw_text.config(state="normal")
        self.raw_text.delete("1.0", "end")
        self.raw_text.insert("1.0", text)
        self.raw_text.config(state="disabled")

    def _copy_raw(self) -> None:
        content = self.raw_text.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self._show_toast(self._t("toast_raw_copied"), "info")

    def _toggle_nfc(self, enable: bool) -> None:
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device" or self.busy:
            return
        self.busy = True
        self._set_ready_controls(False)
        adb_path = self.adb_path

        def worker() -> None:
            ok, msg = set_nfc_enabled(adb_path, dev.serial, enable=enable)
            self.root.after(0, lambda: self._on_nfc_toggled(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_nfc_toggled(self, ok: bool, msg: str) -> None:
        self.busy = False
        self._show_toast(msg, "good" if ok else "warn")
        if ok:
            self.root.after(900, self.scan_selected_device)
        else:
            dev = self._selected_device()
            self._set_ready_controls(bool(dev and dev.state == "device"))

    def _toggle_monitor(self) -> None:
        if self.monitor_thread and self.monitor_thread.is_alive():
            if self.monitor_stop:
                self.monitor_stop.set()
            self.btn_monitor.config(text=self._t("btn_nfc_mon"))
            self._append_monitor(f"[{datetime.now().strftime('%H:%M:%S')}] Đã dừng theo dõi.", "status")
            return
        dev = self._selected_device()
        if not dev or not self.adb_path or dev.state != "device":
            return
        stop_event = threading.Event()
        self.monitor_stop = stop_event
        self.btn_monitor.config(text=self._t("btn_nfc_stop"))
        self._append_monitor(f"[{datetime.now().strftime('%H:%M:%S')}] Đang lắng nghe trên {dev.serial}...", "status")
        adb_path, serial = self.adb_path, dev.serial

        def worker() -> None:
            stream_nfc_logcat(
                adb_path,
                serial,
                stop_event,
                on_line=lambda line, is_tag: self.monitor_queue.put(("line", (line, is_tag))),
                on_status=lambda s: self.monitor_queue.put(("status", s)),
                tag_events_only=False,
            )
            self.monitor_queue.put(("done", stop_event))

        self.monitor_thread = threading.Thread(target=worker, daemon=True)
        self.monitor_thread.start()

    def _drain_monitor_queue(self) -> None:
        try:
            while True:
                kind, payload = self.monitor_queue.get_nowait()
                if kind == "line":
                    line, is_tag = payload  # type: ignore[misc]
                    if self.tag_only_var.get() and not is_tag:
                        continue
                    self._append_monitor(("[THẺ/RF] " if is_tag else "") + str(line), "tag_event" if is_tag else None)
                    if is_tag:
                        self.monitor_tags += 1
                        self.monitor_counter_lbl.config(text=self._t("nfc_counter", count=self.monitor_tags))
                elif kind == "status":
                    self._append_monitor(str(payload), "status")
                elif kind == "done" and payload is self.monitor_stop:
                    self.btn_monitor.config(text=self._t("btn_nfc_mon"))
                    dev = self._selected_device()
                    self._set_ready_controls(bool(dev and dev.state == "device"))
        except queue.Empty:
            pass
        self.root.after(120, self._drain_monitor_queue)

    def _append_monitor(self, text: str, tag: Optional[str] = None) -> None:
        self.monitor_text.config(state="normal")
        if self.monitor_lines >= 400:
            self.monitor_text.delete("1.0", "51.0")
            self.monitor_lines -= 50
        self.monitor_text.insert("end", text + "\n", tag if tag else ())
        self.monitor_lines += 1
        self.monitor_text.see("end")
        self.monitor_text.config(state="disabled")

    def _clear_monitor_log(self) -> None:
        self.monitor_text.config(state="normal")
        self.monitor_text.delete("1.0", "end")
        self.monitor_text.config(state="disabled")
        self.monitor_lines = 0
        self.monitor_tags = 0
        self.monitor_counter_lbl.config(text=self._t("nfc_counter", count=0))

    def _export_report(self) -> None:
        if not self.current_report:
            return
        safe_serial = "".join(c if c.isalnum() or c in "-_" else "_" for c in self.current_report.serial)
        path = filedialog.asksaveasfilename(
            title="Xuất báo cáo sức khỏe điện thoại",
            initialfile=f"suc_khoe_{safe_serial}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html",
            defaultextension=".html",
            filetypes=[("Báo cáo HTML (.html)", "*.html"), ("Văn bản (.txt)", "*.txt"), ("JSON (.json)", "*.json")],
        )
        if not path:
            return
        target = Path(path)
        try:
            ext = target.suffix.lower()
            if ext == ".html":
                target.write_text(format_report_html(self.current_report), encoding="utf-8")
            elif ext == ".json":
                target.write_text(json.dumps(self.current_report.to_dict(include_raw=True), ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                target.write_text(format_report_text(self.current_report, include_raw=True), encoding="utf-8")
            self._show_toast(f"Đã xuất báo cáo: {target.name}", "good")
        except OSError as exc:
            messagebox.showerror("Lỗi lưu file", f"Không thể lưu báo cáo: {exc}")

    def _on_close(self) -> None:
        if self.monitor_stop:
            self.monitor_stop.set()
        if self.dexopt_stop:
            self.dexopt_stop.set()
        self.root.destroy()


def _resource_path(rel_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel_path


def _load_window_icon(root: tk.Tk) -> None:
    try:
        png = _resource_path("assets/phonecare.png")
        if png.is_file():
            img = tk.PhotoImage(file=str(png))
            root.iconphoto(True, img)
            root._phonecare_icon_ref = img  # type: ignore[attr-defined]
    except Exception:
        pass


def main() -> int:
    _enable_windows_dpi_awareness()
    root = tk.Tk()
    if "--smoke-test" in sys.argv:
        root.withdraw()
        PhoneCareApp(root)
        root.update_idletasks()
        root.destroy()
        if "--smoke-test-out" in sys.argv:
            idx = sys.argv.index("--smoke-test-out")
            if idx + 1 < len(sys.argv):
                Path(sys.argv[idx + 1]).write_text("PHONECARE_FROZEN_SMOKE_OK", encoding="utf-8")
        return 0
    _load_window_icon(root)
    PhoneCareApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
