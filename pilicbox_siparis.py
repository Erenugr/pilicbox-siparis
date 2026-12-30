#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PiliçBox Sipariş Takip ve Termal Fiş Yazdırma Uygulaması
Tamamen yerel (internetsiz) çalışan Python 3 / Tkinter / SQLite / RAW ESC/POS uygulaması.
"""

from __future__ import annotations

import csv
import ctypes
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

try:
    import winsound  # type: ignore[import-not-found]
except ImportError:
    winsound = None

try:
    import win32print  # type: ignore[import-not-found]
except ImportError:
    win32print = None

try:
    import pywintypes  # type: ignore[import-not-found]
except ImportError:
    pywintypes = None

try:
    import win32con  # type: ignore[import-not-found]
except ImportError:
    win32con = None

try:
    import win32gui  # type: ignore[import-not-found]
except ImportError:
    win32gui = None


# ---------------------------------------------------------------------------
# Sabitler, Yollar ve Tema Paleti
# ---------------------------------------------------------------------------

APP_TITLE = "Piliçbox Rezervasyon Portalı"
APP_VERSION = "2.8.0"

DEFAULT_UPDATE_MANIFEST_URL = (
    "https://raw.githubusercontent.com/Erenugr/pilicbox-siparis/main/version.json"
)
UPDATE_MAX_MANIFEST_BYTES = 256 * 1024
UPDATE_MAX_SCRIPT_BYTES = 10 * 1024 * 1024
UPDATE_MAX_INSTALLER_BYTES = 120 * 1024 * 1024
UPDATE_STARTUP_DELAY_MS = 1800

SPLASH_PACK_FILENAME = "pilicbox_splash.pack"
SPLASH_PACK_URL = (
    "https://raw.githubusercontent.com/Erenugr/pilicbox-siparis/v2.7.1/pilicbox_splash.pack"
)
SPLASH_PACK_SHA256 = "971074fb0f9527e68eb7665dac4899e326c4cb4aa63e41e95a1ce28eb5140545"
SPLASH_MAX_PACK_BYTES = 12 * 1024 * 1024

DB_FILENAME = "pilicbox_siparisler.db"
SETTINGS_FILENAME = "pilicbox_ayarlar.json"
BACKUP_DIRNAME = "yedekler"
MAX_BACKUPS = 20

DEFAULT_DELIVERY_DATE = "31.12.2026"
DEFAULT_DELIVERY_TIME = "18.00"
COURIER_ZONES: list[tuple[str, float]] = [
    ("Beşevler - Kültür - Konak", 200.0),
    ("Gümüştepe - Çekirge - Doburca", 250.0),
    ("İhsaniye - Esentepe - Fethiye - Barış - Karaman", 200.0),
    ("Özlüce - Altınşehir - 23 Nisan", 300.0),
    ("Yunuseli - Güneştepe - Akpınar - Korupark", 300.0),
]
CUSTOM_COURIER_ZONE_OPTION = "Diğer / Manuel (0 TL)"
DEFAULT_COURIER_ZONE = COURIER_ZONES[0][0]
PAKET_SERVIS_UCRETI = COURIER_ZONES[0][1]  # 200.0 (varsayılan bölge ücreti)
UPCOMING_ALERT_MINUTES = 30
URGENCY_REFRESH_MS = 30_000

DEFAULT_PRODUCTS: list[tuple[str, float, int]] = [
    ("Yılbaşı Menü", 1100.0, 1),
    ("Tam Tavuk Çevirme", 450.0, 2),
    ("Yarım Tavuk", 250.0, 3),
    ("İç Pilav", 180.0, 4),
]

PAYMENT_STATUSES = ("Alınmadı", "Alındı", "Bir kısmı alındı")
PAYMENT_METHODS = ("Nakit", "Kart", "IBAN")
DELIVERY_TYPES = ("Gel-Al", "Paket")
DELIVERY_STATUSES = ("Bekliyor", "Teslim Edildi")

# Yazdırma modları
PRINT_MODE_RAW = "RAW ESC/POS (Standart — Hızlı)"
PRINT_MODE_GDI = "Windows Sürücü / GDI Kısa Fiş (MutfakPOS Uyumlu)"
PRINT_MODE_TCP = "Ağ Yazıcısı (TCP/IP 9100 — Spooler'sız)"
PRINT_MODES = (PRINT_MODE_RAW, PRINT_MODE_GDI, PRINT_MODE_TCP)

# ESC/POS Türkçe kod sayfası seçenekleri: (ESC t parametresi, Python codec adı)
ESC_POS_CODEPAGES: dict[str, tuple[int | None, str]] = {
    "CP857 (ESC t 13 - Standart)": (13, "cp857"),
    "CP857 (ESC t 61 - Alternatif)": (61, "cp857"),
    "CP1254 (ESC t 48 - Win Türkçe)": (48, "cp1254"),
    "CP1254 (ESC t 62 - Alternatif)": (62, "cp1254"),
    "Kod Sayfası Gönderme (CP857)": (None, "cp857"),
}

# ESC/POS kesme komutları
ESC_POS_CUT_COMMANDS: dict[str, bytes] = {
    "GS V 66 0 (Standart)": b"\x1d\x56\x42\x00",
    "GS V 1 (Kısmi Kes - Alternatif)": b"\x1d\x56\x01",
    "GS V 0 (Tam Kes - Alternatif)": b"\x1d\x56\x00",
}

# Windows Yazıcı Öznitelik ve Durum Bit Maskeleri (platform bağımsız tanılama)
WIN_PRINTER_ATTR_DIRECT = 0x00000002
WIN_PRINTER_ATTR_WORK_OFFLINE = 0x00000400
WIN_PRINTER_ATTR_ENABLE_BIDI = 0x00000800
WIN_PRINTER_ATTR_RAW_ONLY = 0x00001000

WIN_PRINTER_STATUS_PAUSED = 0x00000001
WIN_PRINTER_STATUS_ERROR = 0x00000002
WIN_PRINTER_STATUS_PAPER_JAM = 0x00000008
WIN_PRINTER_STATUS_PAPER_OUT = 0x00000010
WIN_PRINTER_STATUS_OFFLINE = 0x00000080
WIN_PRINTER_STATUS_BUSY = 0x00000200
WIN_PRINTER_STATUS_NOT_AVAILABLE = 0x00001000
WIN_PRINTER_STATUS_USER_INTERVENTION = 0x00100000
WIN_PRINTER_STATUS_DOOR_OPEN = 0x00400000

DEFAULT_SETTINGS: dict[str, object] = {
    "yazici_adi": "",
    "yazdirma_modu": PRINT_MODE_RAW,
    "yazici_ip": "",
    "yazici_port": 9100,
    "kagit_genisligi": "80mm",
    "karakter_sayisi": 42,
    "fis_basligi": "PİLİÇBOX",
    "fis_alt_bilgi": "Mutlu Yıllar Dileriz!",
    "otomatik_kesme": True,
    "kesme_komutu": "GS V 66 0 (Standart)",
    "son_reset_gonder": False,
    "besleme_satiri": 4,
    "kod_sayfasi": "CP857 (ESC t 13 - Standart)",
    "turkce_ascii_cevir": False,
    "guncelleme_url": "",
    "otomatik_guncelleme_kontrol": True,
    "acilis_animasyonu": True,
    "acilis_sesi": True,
}

# Sıcak restoran POS teması
COLORS = {
    "header_bg": "#73161C",
    "primary": "#8B1E24",
    "primary_hover": "#A3242B",
    "primary_dark": "#641419",
    "primary_light": "#F9ECED",
    "primary_border": "#E3B8BC",
    "gold": "#D48824",
    "gold_hover": "#B87219",
    "gold_light": "#FDF4E3",
    "gold_text": "#8C5208",
    "gold_border": "#E7CFA4",
    "bg": "#F7F3EE",
    "card": "#FFFFFF",
    "surface_soft": "#FAF6F1",
    "surface_toggle": "#EDE5DC",
    "border": "#E3D9CE",
    "shadow": "#E4DAD0",
    "text": "#2B2625",
    "muted": "#6B605C",
    "sec_bg": "#F3ECE3",
    "sec_hover": "#E9DFD3",
    "sec_border": "#D8C9B8",
    "success": "#1E7A46",
    "success_hover": "#165F36",
    "success_light": "#E7F6EC",
    "danger_bg": "#FDECEC",
    "danger_fg": "#B8292F",
    "danger_border": "#F1B8BA",
    "paid_bg": "#E8F5E9",
    "paid_fg": "#1B5E20",
    "partial_bg": "#FFF3E0",
    "partial_fg": "#B45309",
    "unpaid_bg": "#FDECEC",
    "unpaid_fg": "#991B1B",
    "select_bg": "#3E3533",
    "select_fg": "#FFFFFF",
    "overdue_bg": "#FBD5D5",
    "overdue_fg": "#9B1C1C",
    "overdue_border": "#E57373",
    "upcoming_bg": "#FEF0D2",
    "upcoming_fg": "#9A4E00",
    "upcoming_border": "#E5A54B",
}

VCREDIST_X64_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def get_app_dir() -> Path:
    """PyInstaller (.exe) ve normal (.py) modlarda gerçek uygulama klasörünü döndürür."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def set_windows_dpi_awareness() -> None:
    """Windows yüksek DPI ekranlarda bulanık görünümü engeller."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _get_dpi_scale(widget: tk.Misc) -> float:
    try:
        return max(1.0, float(widget.winfo_fpixels("1i")) / 96.0)
    except Exception:
        return 1.0


def _fit_window_geometry(
    win: tk.Misc,
    base_w: int,
    base_h: int,
    min_w: int,
    min_h: int,
    center: bool = True,
) -> float:
    """Pencereyi DPI ölçeğine ve ekran boyutuna göre güvenli biçimde boyutlandırır."""
    scale = _get_dpi_scale(win)
    sw = max(800, int(win.winfo_screenwidth()))
    sh = max(600, int(win.winfo_screenheight()))
    w = min(int(round(base_w * scale)), max(min_w, sw - 40))
    h = min(int(round(base_h * scale)), max(min_h, sh - 80))
    mw = min(int(round(min_w * scale)), max(440, sw - 40))
    mh = min(int(round(min_h * scale)), max(360, sh - 80))
    win.minsize(mw, mh)
    if center:
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 12)
        win.geometry(f"{w}x{h}+{x}+{y}")
    else:
        win.geometry(f"{w}x{h}")
    return scale


# ---------------------------------------------------------------------------
# Modern Arayüz Bileşenleri (Saf Tkinter — Harici Bağımlılık Yok)
# ---------------------------------------------------------------------------

def _rounded_rect_points(
    x1: float, y1: float, x2: float, y2: float, r: float
) -> list[float]:
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1, x1 + r, y1,
        x2 - r, y1, x2 - r, y1,
        x2, y1,
        x2, y1 + r, x2, y1 + r,
        x2, y2 - r, x2, y2 - r,
        x2, y2,
        x2 - r, y2, x2 - r, y2,
        x1 + r, y2, x1 + r, y2,
        x1, y2,
        x1, y2 - r, x1, y2 - r,
        x1, y1 + r, x1, y1 + r,
        x1, y1,
    ]


class RoundedButton(tk.Canvas):
    """Yuvarlatılmış köşeli, hover ve basılma efektli modern Tkinter butonu."""

    _VARIANTS: dict[str, dict[str, str]] = {
        "primary": {
            "bg": COLORS["primary"],
            "hover": COLORS["primary_hover"],
            "press": COLORS["primary_dark"],
            "fg": "#FFFFFF",
            "border": COLORS["primary_dark"],
            "hover_fg": "#FFFFFF",
        },
        "secondary": {
            "bg": COLORS["sec_bg"],
            "hover": COLORS["sec_hover"],
            "press": "#DFD2C2",
            "fg": COLORS["text"],
            "border": COLORS["sec_border"],
            "hover_fg": COLORS["text"],
        },
        "success": {
            "bg": COLORS["success"],
            "hover": COLORS["success_hover"],
            "press": "#124A2A",
            "fg": "#FFFFFF",
            "border": COLORS["success_hover"],
            "hover_fg": "#FFFFFF",
        },
        "gold": {
            "bg": COLORS["gold"],
            "hover": COLORS["gold_hover"],
            "press": "#995C11",
            "fg": "#FFFFFF",
            "border": COLORS["gold_hover"],
            "hover_fg": "#FFFFFF",
        },
        "danger": {
            "bg": COLORS["danger_bg"],
            "hover": COLORS["danger_fg"],
            "press": "#921E23",
            "fg": COLORS["danger_fg"],
            "border": COLORS["danger_border"],
            "hover_fg": "#FFFFFF",
        },
        "header": {
            "bg": "#FFFFFF",
            "hover": COLORS["gold_light"],
            "press": "#F3E1BD",
            "fg": COLORS["primary"],
            "border": COLORS["gold_border"],
            "hover_fg": COLORS["primary_dark"],
        },
        "chip": {
            "bg": COLORS["surface_soft"],
            "hover": COLORS["primary_light"],
            "press": "#EED8DA",
            "fg": COLORS["primary"],
            "border": COLORS["border"],
            "hover_fg": COLORS["primary_dark"],
        },
    }

    def __init__(
        self,
        parent: tk.Misc,
        text: str = "",
        command=None,
        variant: str = "secondary",
        padx: int = 14,
        pady: int = 7,
        radius: int = 8,
        font_size: int = 9,
        bold: bool = True,
        min_width: int = 0,
        state: str = "normal",
        bg: str | None = None,
    ) -> None:
        self._text = text
        self._command = command
        self._variant = variant if variant in self._VARIANTS else "secondary"
        self._scale = _get_dpi_scale(parent)
        self._padx = int(round(padx * self._scale))
        self._pady = int(round(pady * self._scale))
        self._radius = int(round(radius * self._scale))
        self._min_width = int(round(min_width * self._scale))
        self._state = state
        self._hovered = False
        self._pressed = False
        self._font = tkfont.Font(
            root=parent,
            family="Segoe UI",
            size=font_size,
            weight="bold" if bold else "normal",
        )
        parent_bg = bg if bg is not None else self._resolve_bg(parent)
        w, h = self._calc_size()
        super().__init__(
            parent,
            width=w,
            height=h,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2" if state == "normal" else "arrow",
            takefocus=True,
        )
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Return>", lambda _e: self._invoke())
        self.bind("<space>", lambda _e: self._invoke())
        self._draw()

    @staticmethod
    def _resolve_bg(widget: tk.Misc) -> str:
        try:
            c = widget.cget("bg")
            if c:
                return str(c)
        except Exception:
            pass
        return COLORS["card"]

    def _calc_size(self) -> tuple[int, int]:
        tw = self._font.measure(self._text)
        th = self._font.metrics("linespace")
        return (max(self._min_width, tw + self._padx * 2 + 4), th + self._pady * 2 + 2)

    def _draw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), int(self.cget("width") or 1))
        h = max(self.winfo_height(), int(self.cget("height") or 1))
        if w < 6 or h < 6:
            return
        pal = self._VARIANTS[self._variant]
        if self._state == "disabled":
            fill, border, fg = "#E8E2DB", "#D6CEC5", "#9B918C"
        elif self._pressed:
            fill, border, fg = pal["press"], pal["border"], pal["hover_fg"]
        elif self._hovered:
            fill, border, fg = pal["hover"], pal["border"], pal["hover_fg"]
        else:
            fill, border, fg = pal["bg"], pal["border"], pal["fg"]

        pts = _rounded_rect_points(1, 1, w - 2, h - 2, self._radius)
        self.create_polygon(pts, smooth=True, splinesteps=24, fill=fill, outline=border, width=1)
        y_off = 1 if self._pressed else 0
        self.create_text(
            w / 2.0,
            h / 2.0 + y_off,
            text=self._text,
            fill=fg,
            font=self._font,
        )

    def _on_enter(self, _e=None) -> None:
        if self._state == "normal":
            self._hovered = True
            self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hovered = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None) -> None:
        if self._state == "normal":
            self._pressed = True
            self._draw()

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if (
            was_pressed
            and self._state == "normal"
            and 0 <= event.x <= self.winfo_width()
            and 0 <= event.y <= self.winfo_height()
        ):
            self._invoke()

    def _invoke(self) -> None:
        if self._state == "normal" and callable(self._command):
            self._command()

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        redraw = False
        resize = False
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        if "text" in kw:
            self._text = str(kw.pop("text"))
            resize = True
            redraw = True
        if "state" in kw:
            self._state = str(kw.pop("state"))
            super().configure(cursor="hand2" if self._state == "normal" else "arrow")
            redraw = True
        if "command" in kw:
            self._command = kw.pop("command")
        if "variant" in kw:
            v = str(kw.pop("variant"))
            if v in self._VARIANTS:
                self._variant = v
                redraw = True
        if kw:
            super().configure(**kw)
        if resize:
            w, h = self._calc_size()
            super().configure(width=w, height=h)
        if redraw:
            self._draw()

    config = configure


class SegmentedToggle(tk.Frame):
    """Radyo butonları yerine modern hap görünümlü ikili/çoklu seçici."""

    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.StringVar,
        options: list[tuple[str, str]],
        command=None,
        active_bg: str | None = None,
    ) -> None:
        super().__init__(
            parent,
            bg=COLORS["surface_toggle"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=2,
            pady=2,
        )
        self._var = variable
        self._command = command
        self._active_bg = active_bg or COLORS["primary"]
        self._items: list[tuple[str, tk.Label]] = []
        self._hovered_val: str | None = None

        for idx, (label, val) in enumerate(options):
            self.columnconfigure(idx, weight=1, uniform="seg")
            lbl = tk.Label(
                self,
                text=label,
                font=("Segoe UI", 9, "bold"),
                pady=5,
                padx=8,
                cursor="hand2",
                anchor="center",
            )
            lbl.grid(row=0, column=idx, sticky="ew", padx=1)
            lbl.bind("<Button-1>", lambda _e, v=val: self._select(v))
            lbl.bind("<Enter>", lambda _e, v=val: self._set_hover(v))
            lbl.bind("<Leave>", lambda _e: self._set_hover(None))
            self._items.append((val, lbl))

        self._var.trace_add("write", lambda *_a: self._refresh())
        self._refresh()

    def _select(self, value: str) -> None:
        if self._var.get() != value:
            self._var.set(value)
        if callable(self._command):
            self._command()

    def _set_hover(self, value: str | None) -> None:
        self._hovered_val = value
        self._refresh()

    def _refresh(self) -> None:
        current = self._var.get()
        for val, lbl in self._items:
            if val == current:
                lbl.configure(bg=self._active_bg, fg="#FFFFFF")
            elif val == self._hovered_val:
                lbl.configure(bg="#E2D7CA", fg=COLORS["text"])
            else:
                lbl.configure(bg=COLORS["surface_toggle"], fg=COLORS["muted"])


def create_elevated_card(
    parent: tk.Misc,
    bg: str | None = None,
    shadow_color: str | None = None,
    accent: str | None = None,
    padx: int = 0,
    pady: int = 0,
) -> tuple[tk.Frame, tk.Frame]:
    """İnce sıcak gölgeli ve isteğe bağlı üst vurgu şeritli beyaz kart döndürür: (outer, inner)."""
    outer = tk.Frame(parent, bg=shadow_color or COLORS["shadow"], bd=0)
    shell = tk.Frame(
        outer,
        bg=bg or COLORS["card"],
        highlightbackground=COLORS["border"],
        highlightthickness=1,
    )
    shell.pack(fill="both", expand=True, padx=(0, 1), pady=(0, 2))
    if accent:
        tk.Frame(shell, bg=accent, height=3).pack(fill="x")
    inner = tk.Frame(shell, bg=bg or COLORS["card"], padx=padx, pady=pady)
    inner.pack(fill="both", expand=True)
    return outer, inner


def section_heading(parent: tk.Misc, title: str, right_widget_factory=None) -> tk.Frame:
    """Form içi zarif bölüm başlığı ve ince alt ayırıcı."""
    row = tk.Frame(parent, bg=COLORS["card"])
    row.pack(fill="x", pady=(6, 2))
    tk.Label(
        row,
        text=title,
        bg=COLORS["card"],
        fg=COLORS["primary"],
        font=("Segoe UI", 8, "bold"),
    ).pack(side="left")
    if right_widget_factory is not None:
        right_widget_factory(row)
    tk.Frame(parent, bg=COLORS["border"], height=1).pack(fill="x", pady=(1, 4))
    return row


# ---------------------------------------------------------------------------
# Metin, Tutar, Tarih ve Sıralama Yardımcıları
# ---------------------------------------------------------------------------

TR_ASCII_TABLE = str.maketrans(
    {
        "Ç": "C",
        "ç": "c",
        "Ğ": "G",
        "ğ": "g",
        "İ": "I",
        "ı": "i",
        "Ö": "O",
        "ö": "o",
        "Ş": "S",
        "ş": "s",
        "Ü": "U",
        "ü": "u",
        "₺": "TL",
    }
)


def turkish_lower(text: str) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").lower()


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", turkish_lower(name.strip()))


def normalize_phone(phone: str) -> str:
    return re.sub(r"\D+", "", phone or "")


def phones_match(phone_a: str, phone_b: str) -> bool:
    da = normalize_phone(phone_a)
    db = normalize_phone(phone_b)
    if not da or not db:
        return False
    if da == db:
        return True
    if len(da) >= 10 and len(db) >= 10 and da[-10:] == db[-10:]:
        return True
    return False


def to_ascii_tr(text: str) -> str:
    return (text or "").translate(TR_ASCII_TABLE)


def parse_version_tuple(version_str: str) -> tuple[int, ...]:
    """'v2.10.1' gibi sürüm metnini karşılaştırılabilir tamsayı demetine çevirir."""
    clean = str(version_str or "").strip().lstrip("vV")
    if not clean:
        return (0,)
    parts: list[int] = []
    for raw_part in clean.split("."):
        m = re.match(r"(\d+)", raw_part.strip())
        if m:
            parts.append(int(m.group(1)))
        else:
            break
    return tuple(parts) if parts else (0,)


def is_newer_version(remote_version: str, current_version: str = APP_VERSION) -> bool:
    """Uzak sürüm mevcut sürümden daha yeniyse True döndürür."""
    r_tup = parse_version_tuple(remote_version)
    c_tup = parse_version_tuple(current_version)
    max_len = max(len(r_tup), len(c_tup))
    r_pad = r_tup + (0,) * (max_len - len(r_tup))
    c_pad = c_tup + (0,) * (max_len - len(c_tup))
    return r_pad > c_pad


def parse_tr_amount(raw: str | float | int) -> float:
    """Türkçe virgüllü/noktalı tutar metnini güvenli şekilde float'a çevirir."""
    if isinstance(raw, (int, float)):
        val = float(raw)
        if val < 0:
            raise ValueError("Tutar negatif olamaz.")
        return round(val, 2)

    s = str(raw or "").strip()
    s = s.replace("₺", "").replace("TL", "").replace("tl", "").replace("Tl", "")
    s = re.sub(r"\s+", "", s)
    if not s:
        return 0.0
    if s.startswith("-"):
        raise ValueError("Tutar negatif olamaz.")

    if not re.fullmatch(r"[\d.,]+", s):
        raise ValueError(f"Geçersiz tutar biçimi: {raw}")

    if "," in s and "." in s:
        # Son ayraç ondalık, diğeri binlik kabul edilir (örn. 1.100,50 veya 1,100.50).
        if s.rfind(",") > s.rfind("."):
            normalized = s.replace(".", "").replace(",", ".")
        else:
            normalized = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) > 2:
            normalized = "".join(parts[:-1]) + "." + parts[-1]
        else:
            normalized = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 2:
            normalized = "".join(parts)
        else:
            left, right = parts
            if len(right) == 3 and 1 <= len(left) <= 3:
                # Örn: 1.100 -> 1100.0
                normalized = left + right
            else:
                # Örn: 1100.50 veya 400.5
                normalized = s
    else:
        normalized = s

    val = float(normalized)
    if val < 0:
        raise ValueError("Tutar negatif olamaz.")
    return round(val, 2)


def format_tr_amount(value: float, suffix: str = "₺") -> str:
    """1100.5 -> '1.100,50 ₺' (veya suffix='TL' -> '1.100,50 TL')."""
    num = float(value or 0.0)
    formatted = f"{num:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{formatted} {suffix}".strip() if suffix else formatted


def normalize_date_str(raw: str) -> str:
    s = (raw or "").strip()
    m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", s)
    if not m:
        raise ValueError("Teslim tarihi GG.AA.YYYY biçiminde olmalıdır (örn. 31.12.2026).")
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    dt = datetime(year, month, day)
    return dt.strftime("%d.%m.%Y")


def normalize_time_str(raw: str) -> str:
    s = (raw or "").strip()
    m = re.fullmatch(r"(\d{1,2})[.:](\d{1,2})", s)
    if not m:
        raise ValueError("Teslim saati SS.DD biçiminde olmalıdır (örn. 18.00).")
    hour, minute = int(m.group(1)), int(m.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Saat 00-23, dakika 00-59 aralığında olmalıdır.")
    return f"{hour:02d}.{minute:02d}"


def date_sort_key(date_str: str) -> tuple[int, int, int]:
    try:
        dt = datetime.strptime((date_str or "").strip(), "%d.%m.%Y")
        return (dt.year, dt.month, dt.day)
    except ValueError:
        return (9999, 12, 31)


def time_sort_key(time_str: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d{1,2})[.:](\d{1,2})", (time_str or "").strip())
    if m:
        return (int(m.group(1)), int(m.group(2)))
    return (99, 99)


def order_sort_key(order: dict[str, object]) -> tuple[tuple[int, int, int], tuple[int, int], str, int]:
    return (
        date_sort_key(str(order.get("teslim_tarihi", ""))),
        time_sort_key(str(order.get("teslim_saati", ""))),
        turkish_lower(str(order.get("musteri_adi", ""))),
        int(order.get("id", 0) or 0),
    )


def compute_order_financials(order: dict[str, object]) -> tuple[float, float, float]:
    """(toplam, tahsil_edilen, kalan) döndürür."""
    toplam = max(0.0, float(order.get("toplam_tutar") or 0.0))
    durum = str(order.get("ucret_durumu") or "Alınmadı")
    alinan = max(0.0, float(order.get("alinan_miktar") or 0.0))

    if durum == "Alınmadı":
        return (round(toplam, 2), 0.0, round(toplam, 2))
    if durum == "Alındı":
        if alinan <= 0.0 and toplam > 0.0:
            alinan = toplam
        kalan = max(0.0, toplam - alinan)
        return (round(toplam, 2), round(alinan, 2), round(kalan, 2))
    # Bir kısmı alındı
    kalan = max(0.0, toplam - alinan)
    return (round(toplam, 2), round(alinan, 2), round(kalan, 2))


def compute_order_payment_breakdown(order: dict[str, object]) -> dict[str, float]:
    """Siparişin tahsil edilen tutarını ödeme yöntemlerine göre (örn. {'IBAN': 500.0, 'Nakit': 1480.0}) döndürür."""
    _, alinan, _ = compute_order_financials(order)
    if alinan <= 0.0:
        return {}

    raw_detail = str(order.get("odeme_detayi", "") or "").strip()
    if raw_detail:
        try:
            loaded = json.loads(raw_detail)
            if isinstance(loaded, dict):
                parsed: dict[str, float] = {}
                for k, v in loaded.items():
                    key = str(k).strip()
                    if key in PAYMENT_METHODS:
                        amt = round(float(v or 0.0), 2)
                        if amt > 0.0:
                            parsed[key] = amt
                if parsed and abs(sum(parsed.values()) - alinan) <= 0.05:
                    return parsed
        except (ValueError, TypeError):
            pass

    method = str(order.get("odeme_yontemi", "") or "").strip()
    if method in PAYMENT_METHODS:
        return {method: round(alinan, 2)}
    return {}


def apply_quick_payment_update(
    order: dict[str, object],
    extra_amount: float,
    extra_method: str,
    initial_method: str | None = None,
    finish_order: bool = False,
) -> dict[str, object]:
    """
    Hızlı tahsilat / sipariş bitirme penceresinden gelen güncellemeyi uygular.
    Önceden alınan kısmi ödeme ile kalan ödemenin farklı yöntemlerde (örn. IBAN + Nakit)
    kaydedilmesini destekler ve yeni sipariş sözlüğü kopyasını döndürür.
    """
    toplam, prev_alinan, prev_kalan = compute_order_financials(order)
    if extra_amount < 0.0:
        raise ValueError("Girilen tutar negatif olamaz.")
    if extra_amount > prev_kalan + 0.01:
        raise ValueError(
            f"Girilen tutar kalan tutardan ({format_tr_amount(prev_kalan, suffix='₺')}) fazla olamaz."
        )

    breakdown = dict(compute_order_payment_breakdown(order))
    if prev_alinan > 0.0:
        if initial_method in PAYMENT_METHODS and len(breakdown) <= 1:
            breakdown = {str(initial_method): round(prev_alinan, 2)}
        elif not breakdown:
            fallback_m = (
                str(initial_method)
                if initial_method in PAYMENT_METHODS
                else (extra_method if extra_method in PAYMENT_METHODS else "Nakit")
            )
            breakdown = {fallback_m: round(prev_alinan, 2)}

    if extra_amount > 0.0:
        if extra_method not in PAYMENT_METHODS:
            raise ValueError("Lütfen ödeme yöntemini (Nakit / Kart / IBAN) seçin.")
        add_amt = round(min(float(extra_amount), prev_kalan), 2)
        breakdown[extra_method] = round(breakdown.get(extra_method, 0.0) + add_amt, 2)

    clean_bd: dict[str, float] = {
        k: round(v, 2) for k, v in breakdown.items() if k in PAYMENT_METHODS and v > 0.0
    }
    new_alinan = round(sum(clean_bd.values()), 2)
    if toplam > 0.0 and new_alinan > toplam:
        new_alinan = round(toplam, 2)
    new_kalan = round(max(0.0, toplam - new_alinan), 2)

    if new_alinan <= 0.0:
        new_ucret_durumu = "Alınmadı"
        new_alinan = 0.0
        new_kalan = round(toplam, 2)
    elif new_kalan <= 0.009:
        new_ucret_durumu = "Alındı"
        new_alinan = round(toplam, 2)
        new_kalan = 0.0
    else:
        new_ucret_durumu = "Bir kısmı alındı"

    active_methods = list(clean_bd.keys())
    if len(active_methods) == 0:
        odeme_yontemi = ""
        odeme_detayi = ""
    elif len(active_methods) == 1:
        odeme_yontemi = active_methods[0]
        odeme_detayi = ""
    else:
        odeme_yontemi = " + ".join(active_methods)
        odeme_detayi = json.dumps(clean_bd, ensure_ascii=False)

    updated = dict(order)
    updated["ucret_durumu"] = new_ucret_durumu
    updated["odeme_yontemi"] = odeme_yontemi
    updated["odeme_detayi"] = odeme_detayi
    updated["alinan_miktar"] = new_alinan
    if finish_order:
        updated["teslim_durumu"] = "Teslim Edildi"
    return updated


def format_courier_zone_option(zone_name: str, fee: float) -> str:
    clean = (zone_name or "").strip()
    if not clean:
        return CUSTOM_COURIER_ZONE_OPTION
    return f"{clean} ({int(round(fee))} TL)"


def courier_zone_options() -> list[str]:
    return [format_courier_zone_option(name, fee) for name, fee in COURIER_ZONES] + [
        CUSTOM_COURIER_ZONE_OPTION
    ]


def parse_courier_zone_option(option_text: str) -> tuple[str, float]:
    raw = (option_text or "").strip()
    if not raw or raw == CUSTOM_COURIER_ZONE_OPTION:
        return ("", 0.0)
    raw_norm = normalize_name(raw)
    for name, fee in COURIER_ZONES:
        formatted = format_courier_zone_option(name, fee)
        if raw == formatted or normalize_name(formatted) == raw_norm:
            return (name, float(fee))
        if raw == name or normalize_name(name) == raw_norm:
            return (name, float(fee))
    return ("", 0.0)


def parse_order_datetime(order: dict[str, object]) -> datetime | None:
    """Siparişin teslim tarihi ve saatini datetime olarak döndürür; geçersizse None."""
    y, mo, d = date_sort_key(str(order.get("teslim_tarihi", "")))
    if (y, mo, d) == (9999, 12, 31):
        return None
    h, mi = time_sort_key(str(order.get("teslim_saati", "")))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    try:
        return datetime(y, mo, d, h, mi)
    except ValueError:
        return None


def classify_order_urgency(
    order: dict[str, object],
    now: datetime | None = None,
    upcoming_minutes: int = UPCOMING_ALERT_MINUTES,
) -> str:
    """Bekleyen siparişi 'overdue', 'upcoming' veya 'normal' olarak sınıflandırır."""
    if str(order.get("teslim_durumu", "Bekliyor")) == "Teslim Edildi":
        return "normal"
    dt = parse_order_datetime(order)
    if dt is None:
        return "normal"
    ref = now or datetime.now()
    diff_sec = (dt - ref).total_seconds()
    if diff_sec < 0:
        return "overdue"
    if diff_sec <= max(0, upcoming_minutes) * 60:
        return "upcoming"
    return "normal"


def parse_order_items(
    detail_text: str,
    products_cache: list[dict[str, object]] | None = None,
) -> tuple[list[tuple[str, int]], list[str]]:
    """
    Sipariş detayını (urun_adi, adet) listesi ve eşleşmeyen özel satırlara ayırır.
    products_cache verilmişse ürün adları katalogdaki kanonik adla birleştirilir.
    """
    canon_map: dict[str, str] = {}
    if products_cache:
        for prod in products_cache:
            ad = str(prod.get("ad", "")).strip()
            if ad:
                canon_map[normalize_name(ad)] = ad

    counts: dict[str, int] = {}
    display_names: dict[str, str] = {}
    custom_lines: list[str] = []
    pattern = re.compile(r"^\s*(\d+)\s*[xX×]\s*(.+?)(?:\s*\([^)]*\))?\s*$")

    for raw_line in (detail_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = pattern.match(line)
        if not m:
            custom_lines.append(line)
            continue
        qty = int(m.group(1))
        name_raw = m.group(2).strip()
        if qty <= 0 or not name_raw:
            custom_lines.append(line)
            continue
        norm_key = normalize_name(name_raw)
        canon = canon_map.get(norm_key, name_raw)
        display_names.setdefault(norm_key, canon)
        counts[norm_key] = counts.get(norm_key, 0) + qty

    items = [(display_names[k], v) for k, v in counts.items()]
    return (items, custom_lines)


def format_order_items_compact(
    detail_text: str,
    products_cache: list[dict[str, object]] | None = None,
) -> str:
    """Sipariş detayını fiyat parantezleri olmadan kompakt tek satır olarak döndürür."""
    items, custom_lines = parse_order_items(detail_text, products_cache)
    parts: list[str] = []
    if items:
        parts.append(", ".join(f"{qty}× {name}" for name, qty in items))
    if custom_lines:
        parts.append(" • ".join(custom_lines))
    if parts:
        return " • ".join(parts)
    return " ".join(ln.strip() for ln in (detail_text or "").splitlines() if ln.strip())


def build_hourly_production_plan(
    orders: list[dict[str, object]],
    target_date: str = "Tümü",
    only_pending: bool = True,
    products_cache: list[dict[str, object]] | None = None,
    slot_minutes: int = 60,
) -> dict[str, object]:
    """Seçili tarih/kapsam için saatlik mutfak/fırın üretim planı üretir."""
    catalog_order: dict[str, int] = {}
    if products_cache:
        for idx, prod in enumerate(products_cache):
            ad = str(prod.get("ad", "")).strip()
            if ad:
                catalog_order[normalize_name(ad)] = idx

    def _item_sort_key(pair: tuple[str, int]) -> tuple[int, int, str]:
        nk = normalize_name(pair[0])
        if nk in catalog_order:
            return (0, catalog_order[nk], turkish_lower(pair[0]))
        return (1, 0, turkish_lower(pair[0]))

    filtered: list[dict[str, object]] = []
    for o in orders:
        if target_date != "Tümü" and str(o.get("teslim_tarihi", "")) != target_date:
            continue
        if only_pending and str(o.get("teslim_durumu", "Bekliyor")) == "Teslim Edildi":
            continue
        filtered.append(o)
    filtered.sort(key=order_sort_key)

    slots_map: dict[tuple[str, int, str], dict[str, object]] = {}
    totals_map: dict[str, int] = {}
    display_map: dict[str, str] = {}
    total_gel_al = 0
    total_paket = 0
    total_units = 0
    total_notes = 0
    dates_set: set[str] = set()

    for o in filtered:
        tarih = str(o.get("teslim_tarihi", "")).strip() or "Belirsiz"
        dates_set.add(tarih)
        h, m = time_sort_key(str(o.get("teslim_saati", "")))
        if not (0 <= h <= 23 and 0 <= m <= 59):
            slot_key = 9999
            slot_label = "Belirsiz"
        elif slot_minutes == 30:
            start_m = 0 if m < 30 else 30
            end_m = 29 if m < 30 else 59
            slot_key = h * 60 + start_m
            slot_label = f"{h:02d}.{start_m:02d} - {h:02d}.{end_m:02d}"
        elif slot_minutes == 0:
            slot_key = h * 60 + m
            slot_label = f"{h:02d}.{m:02d}"
        else:
            slot_key = h * 60
            slot_label = f"{h:02d}.00 - {h:02d}.59"

        gkey = (tarih, slot_key, slot_label)
        if gkey not in slots_map:
            slots_map[gkey] = {
                "tarih": tarih,
                "slot_key": slot_key,
                "slot_label": slot_label,
                "order_count": 0,
                "gel_al_count": 0,
                "paket_count": 0,
                "items_map": {},
                "custom_lines": [],
                "kitchen_notes": [],
                "orders": [],
            }
        slot = slots_map[gkey]
        slot["order_count"] = int(slot["order_count"]) + 1  # type: ignore[arg-type]
        if str(o.get("teslim_sekli", "Gel-Al")) == "Paket":
            slot["paket_count"] = int(slot["paket_count"]) + 1  # type: ignore[arg-type]
            total_paket += 1
        else:
            slot["gel_al_count"] = int(slot["gel_al_count"]) + 1  # type: ignore[arg-type]
            total_gel_al += 1
        slot["orders"].append(o)  # type: ignore[union-attr]

        oid = int(o.get("id", 0) or 0)
        note_text = str(o.get("not_bilgisi", "") or "").strip()
        if note_text:
            slot["kitchen_notes"].append(  # type: ignore[union-attr]
                {
                    "order_id": oid,
                    "musteri_adi": str(o.get("musteri_adi", "")).strip(),
                    "teslim_saati": str(o.get("teslim_saati", "")).strip(),
                    "teslim_sekli": str(o.get("teslim_sekli", "Gel-Al")).strip(),
                    "note": note_text,
                }
            )
            total_notes += 1

        items, custom = parse_order_items(str(o.get("siparis_detayi", "")), products_cache)
        slot_items_map: dict[str, int] = slot["items_map"]  # type: ignore[assignment]
        for prod_name, qty in items:
            nk = normalize_name(prod_name)
            display_map.setdefault(nk, prod_name)
            slot_items_map[nk] = slot_items_map.get(nk, 0) + qty
            totals_map[nk] = totals_map.get(nk, 0) + qty
            total_units += qty
        for cl in custom:
            slot["custom_lines"].append(f"#{oid:04d}: {cl}")  # type: ignore[union-attr]

    slots_out: list[dict[str, object]] = []
    for (tarih, slot_key, slot_label) in sorted(
        slots_map.keys(), key=lambda k: (date_sort_key(k[0]), k[1], k[2])
    ):
        raw_slot = slots_map[(tarih, slot_key, slot_label)]
        sm: dict[str, int] = raw_slot["items_map"]  # type: ignore[assignment]
        sorted_items = sorted(
            [(display_map[k], v) for k, v in sm.items()], key=_item_sort_key
        )
        kitchen_notes: list[dict[str, object]] = list(raw_slot["kitchen_notes"])  # type: ignore[arg-type]
        slots_out.append(
            {
                "slot_id": f"{tarih}|{slot_key}|{slot_label}",
                "tarih": tarih,
                "slot_label": slot_label,
                "order_count": int(raw_slot["order_count"]),  # type: ignore[arg-type]
                "gel_al_count": int(raw_slot["gel_al_count"]),  # type: ignore[arg-type]
                "paket_count": int(raw_slot["paket_count"]),  # type: ignore[arg-type]
                "items": sorted_items,
                "custom_lines": list(raw_slot["custom_lines"]),  # type: ignore[arg-type]
                "kitchen_notes": kitchen_notes,
                "note_count": len(kitchen_notes),
                "orders": list(raw_slot["orders"]),  # type: ignore[arg-type]
            }
        )

    totals_out = sorted(
        [(display_map[k], v) for k, v in totals_map.items()], key=_item_sort_key
    )
    dates_included = sorted(dates_set, key=date_sort_key)

    return {
        "target_date": target_date,
        "only_pending": only_pending,
        "slot_minutes": slot_minutes,
        "slots": slots_out,
        "totals": totals_out,
        "total_orders": len(filtered),
        "total_gel_al": total_gel_al,
        "total_paket": total_paket,
        "total_units": total_units,
        "total_notes": total_notes,
        "dates_included": dates_included,
    }


def get_courier_orders(
    orders: list[dict[str, object]],
    target_date: str = "Tümü",
    only_pending: bool = True,
) -> list[dict[str, object]]:
    """Kurye dağıtımına girecek Paket siparişleri saat sırasıyla döndürür."""
    result: list[dict[str, object]] = []
    for o in orders:
        if str(o.get("teslim_sekli", "Gel-Al")) != "Paket":
            continue
        if target_date != "Tümü" and str(o.get("teslim_tarihi", "")) != target_date:
            continue
        if only_pending and str(o.get("teslim_durumu", "Bekliyor")) == "Teslim Edildi":
            continue
        result.append(o)
    result.sort(key=order_sort_key)
    return result


def build_end_of_day_report(
    orders: list[dict[str, object]],
    target_date: str = "Tümü",
    products_cache: list[dict[str, object]] | None = None,
    only_delivered: bool = False,
) -> dict[str, object]:
    """Seçili tarih/kapsam için gün sonu kasa kapanış raporu (Z-Raporu) verilerini üretir."""
    canon_map: dict[str, str] = {}
    price_map: dict[str, float] = {}
    catalog_order: dict[str, int] = {}
    if products_cache:
        for idx, prod in enumerate(products_cache):
            ad = str(prod.get("ad", "")).strip()
            if ad:
                nk = normalize_name(ad)
                canon_map[nk] = ad
                price_map[nk] = float(prod.get("fiyat", 0.0) or 0.0)
                catalog_order[nk] = idx

    filtered: list[dict[str, object]] = []
    for o in orders:
        if target_date != "Tümü" and str(o.get("teslim_tarihi", "")) != target_date:
            continue
        if only_delivered and str(o.get("teslim_durumu", "Bekliyor")) != "Teslim Edildi":
            continue
        filtered.append(o)
    filtered.sort(key=order_sort_key)

    delivered_count = pending_count = 0
    gel_al_count = paket_count = 0
    paid_count = partial_count = unpaid_count = 0
    total_sales = total_collected = total_remaining = 0.0
    courier_fee_total = 0.0
    unassigned_collected = 0.0
    method_totals: dict[str, float] = {m: 0.0 for m in PAYMENT_METHODS}
    zone_stats: dict[str, list[float]] = {}
    prod_qty: dict[str, int] = {}
    prod_rev: dict[str, float] = {}
    prod_display: dict[str, str] = {}
    custom_lines: list[tuple[int, str, str]] = []
    unpaid_orders: list[dict[str, object]] = []

    line_pattern = re.compile(r"^\s*(\d+)\s*[xX×]\s*(.+?)(?:\s*\(([^)]*)\))?\s*$")

    for o in filtered:
        oid = int(o.get("id", 0) or 0)
        musteri = str(o.get("musteri_adi", "")).strip()
        teslim_durumu = str(o.get("teslim_durumu", "Bekliyor"))
        teslim_sekli = str(o.get("teslim_sekli", "Gel-Al"))
        ucret_durumu = str(o.get("ucret_durumu", "Alınmadı"))

        if teslim_durumu == "Teslim Edildi":
            delivered_count += 1
        else:
            pending_count += 1

        if teslim_sekli == "Paket":
            paket_count += 1
            fee = max(0.0, float(o.get("kurye_ucreti", 0.0) or 0.0))
            courier_fee_total += fee
            zone_label = str(o.get("kurye_bolgesi", "") or "").strip() or "Diğer / Manuel"
            if zone_label not in zone_stats:
                zone_stats[zone_label] = [0.0, 0.0]
            zone_stats[zone_label][0] += 1.0
            zone_stats[zone_label][1] += fee
        else:
            gel_al_count += 1

        toplam, alinan, kalan = compute_order_financials(o)
        total_sales += toplam
        total_collected += alinan
        total_remaining += kalan

        if ucret_durumu == "Alındı":
            paid_count += 1
        elif ucret_durumu == "Bir kısmı alındı":
            partial_count += 1
        else:
            unpaid_count += 1

        bd = compute_order_payment_breakdown(o)
        assigned_sum = 0.0
        for m, amt in bd.items():
            if m in method_totals:
                method_totals[m] += amt
                assigned_sum += amt
        if alinan > assigned_sum + 0.01:
            unassigned_collected += alinan - assigned_sum

        if kalan > 0.0:
            unpaid_orders.append(
                {
                    "id": oid,
                    "musteri_adi": musteri,
                    "telefon": str(o.get("telefon", "")).strip(),
                    "teslim_tarihi": str(o.get("teslim_tarihi", "")).strip(),
                    "teslim_saati": str(o.get("teslim_saati", "")).strip(),
                    "teslim_sekli": teslim_sekli,
                    "teslim_durumu": teslim_durumu,
                    "ucret_durumu": ucret_durumu,
                    "toplam": round(toplam, 2),
                    "alinan": round(alinan, 2),
                    "kalan": round(kalan, 2),
                }
            )

        for raw_line in str(o.get("siparis_detayi", "") or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            m = line_pattern.match(line)
            if not m:
                custom_lines.append((oid, musteri, line))
                continue
            qty = int(m.group(1))
            name_raw = m.group(2).strip()
            if qty <= 0 or not name_raw:
                custom_lines.append((oid, musteri, line))
                continue
            nk = normalize_name(name_raw)
            canon = canon_map.get(nk, name_raw)
            prod_display.setdefault(nk, canon)
            line_rev: float | None = None
            paren_txt = m.group(3)
            if paren_txt:
                try:
                    line_rev = parse_tr_amount(paren_txt)
                except ValueError:
                    line_rev = None
            if line_rev is None:
                line_rev = round(qty * price_map.get(nk, 0.0), 2)
            prod_qty[nk] = prod_qty.get(nk, 0) + qty
            prod_rev[nk] = round(prod_rev.get(nk, 0.0) + line_rev, 2)

    sorted_prod_keys = sorted(
        prod_qty.keys(),
        key=lambda nk: (
            0 if nk in catalog_order else 1,
            catalog_order.get(nk, 0),
            turkish_lower(prod_display[nk]),
        ),
    )
    product_sales = [
        {
            "name": prod_display[nk],
            "qty": prod_qty[nk],
            "revenue": round(prod_rev[nk], 2),
        }
        for nk in sorted_prod_keys
    ]

    courier_zones = [
        {"zone": z, "count": int(vals[0]), "fee": round(vals[1], 2)}
        for z, vals in sorted(
            zone_stats.items(),
            key=lambda kv: (-int(kv[1][0]), turkish_lower(kv[0])),
        )
    ]

    return {
        "target_date": target_date,
        "only_delivered": bool(only_delivered),
        "total_orders": len(filtered),
        "delivered_count": delivered_count,
        "pending_count": pending_count,
        "gel_al_count": gel_al_count,
        "paket_count": paket_count,
        "paid_count": paid_count,
        "partial_count": partial_count,
        "unpaid_count": unpaid_count,
        "total_sales": round(total_sales, 2),
        "total_collected": round(total_collected, 2),
        "total_remaining": round(total_remaining, 2),
        "courier_fee_total": round(courier_fee_total, 2),
        "method_totals": {m: round(v, 2) for m, v in method_totals.items()},
        "unassigned_collected": round(unassigned_collected, 2),
        "product_sales": product_sales,
        "custom_lines": custom_lines,
        "courier_zones": courier_zones,
        "unpaid_orders": unpaid_orders,
    }


# ---------------------------------------------------------------------------
# Ayarlar Yöneticisi (pilicbox_ayarlar.json)
# ---------------------------------------------------------------------------

class SettingsManager:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data: dict[str, object] = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> dict[str, object]:
        self.data = dict(DEFAULT_SETTINGS)
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data.update(loaded)
            except Exception:
                pass
        # Güvenli tip/sınır düzeltmeleri
        width = str(self.data.get("kagit_genisligi", "80mm"))
        if width not in ("58mm", "80mm"):
            width = "80mm"
        self.data["kagit_genisligi"] = width
        try:
            chars = int(self.data.get("karakter_sayisi", 42))
        except (TypeError, ValueError):
            chars = 32 if width == "58mm" else 42
        self.data["karakter_sayisi"] = max(24, min(64, chars))
        try:
            feed = int(self.data.get("besleme_satiri", 4))
        except (TypeError, ValueError):
            feed = 4
        self.data["besleme_satiri"] = max(1, min(4, feed))
        if str(self.data.get("kod_sayfasi", "")) not in ESC_POS_CODEPAGES:
            self.data["kod_sayfasi"] = next(iter(ESC_POS_CODEPAGES))
        self.data["otomatik_kesme"] = bool(self.data.get("otomatik_kesme", True))
        self.data["turkce_ascii_cevir"] = bool(self.data.get("turkce_ascii_cevir", False))
        if not self.path.exists():
            try:
                self.save()
            except OSError:
                pass
        return self.data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data, ensure_ascii=False, indent=2)
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(self.path.parent),
                prefix=".pilicbox_ayarlar_",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp.write(payload)
                tmp.flush()
                os.fsync(tmp.fileno())
                tmp_path = tmp.name
            os.replace(tmp_path, self.path)
            tmp_path = None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def get(self, key: str, default: object = None) -> object:
        return self.data.get(key, default)

    def update(self, values: dict[str, object]) -> None:
        self.data.update(values)
        self.save()


# ---------------------------------------------------------------------------
# Veritabanı ve Otomatik Yedekleme (SQLite)
# ---------------------------------------------------------------------------

class OrderDatabase:
    def __init__(self, db_path: Path, backup_dir: Path) -> None:
        self.db_path = db_path
        self.backup_dir = backup_dir
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._owner_thread_id = threading.get_ident()
        self._init_schema()

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS siparisler (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    musteri_adi TEXT NOT NULL,
                    telefon TEXT DEFAULT '',
                    siparis_detayi TEXT NOT NULL,
                    teslim_sekli TEXT NOT NULL DEFAULT 'Gel-Al',
                    kurye_bolgesi TEXT DEFAULT '',
                    kurye_ucreti REAL NOT NULL DEFAULT 0,
                    adres TEXT DEFAULT '',
                    teslim_tarihi TEXT NOT NULL,
                    teslim_saati TEXT NOT NULL,
                    toplam_tutar REAL NOT NULL DEFAULT 0,
                    ucret_durumu TEXT NOT NULL DEFAULT 'Alınmadı',
                    odeme_yontemi TEXT DEFAULT '',
                    odeme_detayi TEXT DEFAULT '',
                    alinan_miktar REAL NOT NULL DEFAULT 0,
                    not_bilgisi TEXT DEFAULT '',
                    teslim_durumu TEXT NOT NULL DEFAULT 'Bekliyor',
                    olusturma_zamani TEXT NOT NULL,
                    guncelleme_zamani TEXT NOT NULL
                )
                """
            )
            existing_cols = {
                str(r["name"])
                for r in self.conn.execute("PRAGMA table_info(siparisler)").fetchall()
            }
            if "kurye_bolgesi" not in existing_cols:
                self.conn.execute(
                    "ALTER TABLE siparisler ADD COLUMN kurye_bolgesi TEXT DEFAULT ''"
                )
            if "kurye_ucreti" not in existing_cols:
                self.conn.execute(
                    "ALTER TABLE siparisler ADD COLUMN kurye_ucreti REAL NOT NULL DEFAULT 0"
                )
            if "odeme_detayi" not in existing_cols:
                self.conn.execute(
                    "ALTER TABLE siparisler ADD COLUMN odeme_detayi TEXT DEFAULT ''"
                )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS urunler (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ad TEXT NOT NULL UNIQUE,
                    fiyat REAL NOT NULL DEFAULT 0,
                    sira INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
                """
            )
            seeded = self.conn.execute(
                "SELECT value FROM meta WHERE key = 'seeded_default_products'"
            ).fetchone()
            if seeded is None:
                for ad, fiyat, sira in DEFAULT_PRODUCTS:
                    self.conn.execute(
                        "INSERT OR IGNORE INTO urunler (ad, fiyat, sira) VALUES (?, ?, ?)",
                        (ad, fiyat, sira),
                    )
                self.conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('seeded_default_products', '1')"
                )
            migrated_2026 = self.conn.execute(
                "SELECT value FROM meta WHERE key = 'migrated_products_2026_12'"
            ).fetchone()
            if migrated_2026 is None:
                if seeded is not None:
                    self.conn.execute(
                        "UPDATE urunler SET fiyat = 450.0 WHERE ad = 'Tam Tavuk Çevirme'"
                    )
                    self.conn.execute(
                        "INSERT OR IGNORE INTO urunler (ad, fiyat, sira) VALUES ('Yarım Tavuk', 250.0, 3)"
                    )
                    self.conn.execute(
                        "INSERT OR IGNORE INTO urunler (ad, fiyat, sira) VALUES ('İç Pilav', 180.0, 4)"
                    )
                self.conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('migrated_products_2026_12', '1')"
                )

    # --- Ürün işlemleri ---

    def list_products(self) -> list[dict[str, object]]:
        rows = self.conn.execute(
            "SELECT id, ad, fiyat, sira FROM urunler ORDER BY sira ASC, id ASC"
        ).fetchall()
        return [dict(r) for r in rows]

    def add_product(self, ad: str, fiyat: float) -> int:
        clean_name = re.sub(r"\s+", " ", ad.strip())
        if not clean_name:
            raise ValueError("Ürün adı boş olamaz.")
        if fiyat < 0:
            raise ValueError("Ürün fiyatı negatif olamaz.")
        max_order = self.conn.execute("SELECT COALESCE(MAX(sira), 0) FROM urunler").fetchone()[0]
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO urunler (ad, fiyat, sira) VALUES (?, ?, ?)",
                (clean_name, round(float(fiyat), 2), int(max_order) + 1),
            )
        return int(cur.lastrowid)

    def update_product(self, product_id: int, ad: str, fiyat: float) -> None:
        clean_name = re.sub(r"\s+", " ", ad.strip())
        if not clean_name:
            raise ValueError("Ürün adı boş olamaz.")
        if fiyat < 0:
            raise ValueError("Ürün fiyatı negatif olamaz.")
        with self.conn:
            self.conn.execute(
                "UPDATE urunler SET ad = ?, fiyat = ? WHERE id = ?",
                (clean_name, round(float(fiyat), 2), int(product_id)),
            )

    def delete_product(self, product_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM urunler WHERE id = ?", (int(product_id),))

    # --- Sipariş işlemleri ---

    def list_orders(self) -> list[dict[str, object]]:
        rows = self.conn.execute("SELECT * FROM siparisler").fetchall()
        orders = [dict(r) for r in rows]
        orders.sort(key=order_sort_key)
        return orders

    def get_order(self, order_id: int) -> dict[str, object] | None:
        row = self.conn.execute(
            "SELECT * FROM siparisler WHERE id = ?", (int(order_id),)
        ).fetchone()
        return dict(row) if row else None

    def add_order(self, data: dict[str, object]) -> int:
        now = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO siparisler (
                    musteri_adi, telefon, siparis_detayi, teslim_sekli,
                    kurye_bolgesi, kurye_ucreti, adres,
                    teslim_tarihi, teslim_saati, toplam_tutar, ucret_durumu,
                    odeme_yontemi, odeme_detayi, alinan_miktar, not_bilgisi, teslim_durumu,
                    olusturma_zamani, guncelleme_zamani
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(data["musteri_adi"]).strip(),
                    str(data.get("telefon", "")).strip(),
                    str(data["siparis_detayi"]).strip(),
                    str(data.get("teslim_sekli", "Gel-Al")),
                    str(data.get("kurye_bolgesi", "")).strip(),
                    round(float(data.get("kurye_ucreti", 0.0) or 0.0), 2),
                    str(data.get("adres", "")).strip(),
                    str(data["teslim_tarihi"]),
                    str(data["teslim_saati"]),
                    round(float(data.get("toplam_tutar", 0.0)), 2),
                    str(data.get("ucret_durumu", "Alınmadı")),
                    str(data.get("odeme_yontemi", "")),
                    str(data.get("odeme_detayi", "") or "").strip(),
                    round(float(data.get("alinan_miktar", 0.0)), 2),
                    str(data.get("not_bilgisi", "")).strip(),
                    str(data.get("teslim_durumu", "Bekliyor")),
                    now,
                    now,
                ),
            )
        return int(cur.lastrowid)

    def update_order(self, order_id: int, data: dict[str, object]) -> None:
        now = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        with self.conn:
            self.conn.execute(
                """
                UPDATE siparisler SET
                    musteri_adi = ?, telefon = ?, siparis_detayi = ?,
                    teslim_sekli = ?, kurye_bolgesi = ?, kurye_ucreti = ?,
                    adres = ?, teslim_tarihi = ?,
                    teslim_saati = ?, toplam_tutar = ?, ucret_durumu = ?,
                    odeme_yontemi = ?, odeme_detayi = ?, alinan_miktar = ?, not_bilgisi = ?,
                    teslim_durumu = ?, guncelleme_zamani = ?
                WHERE id = ?
                """,
                (
                    str(data["musteri_adi"]).strip(),
                    str(data.get("telefon", "")).strip(),
                    str(data["siparis_detayi"]).strip(),
                    str(data.get("teslim_sekli", "Gel-Al")),
                    str(data.get("kurye_bolgesi", "")).strip(),
                    round(float(data.get("kurye_ucreti", 0.0) or 0.0), 2),
                    str(data.get("adres", "")).strip(),
                    str(data["teslim_tarihi"]),
                    str(data["teslim_saati"]),
                    round(float(data.get("toplam_tutar", 0.0)), 2),
                    str(data.get("ucret_durumu", "Alınmadı")),
                    str(data.get("odeme_yontemi", "")),
                    str(data.get("odeme_detayi", "") or "").strip(),
                    round(float(data.get("alinan_miktar", 0.0)), 2),
                    str(data.get("not_bilgisi", "")).strip(),
                    str(data.get("teslim_durumu", "Bekliyor")),
                    now,
                    int(order_id),
                ),
            )

    def set_delivery_status(self, order_id: int, status: str) -> None:
        now = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        with self.conn:
            self.conn.execute(
                "UPDATE siparisler SET teslim_durumu = ?, guncelleme_zamani = ? WHERE id = ?",
                (status, now, int(order_id)),
            )

    def delete_order(self, order_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM siparisler WHERE id = ?", (int(order_id),))

    def find_duplicates(
        self, musteri_adi: str, telefon: str, exclude_id: int | None = None
    ) -> list[dict[str, object]]:
        """Aynı müşteri adı veya telefon numarasıyla kayıtlı mevcut siparişleri döndürür."""
        target_name = normalize_name(musteri_adi)
        target_phone = telefon.strip()
        matches: list[dict[str, object]] = []
        for order in self.list_orders():
            oid = int(order["id"])
            if exclude_id is not None and oid == exclude_id:
                continue
            name_hit = bool(target_name) and normalize_name(str(order["musteri_adi"])) == target_name
            phone_hit = phones_match(target_phone, str(order.get("telefon", "")))
            if name_hit or phone_hit:
                matches.append(order)
        return matches

    # --- Yedekleme ve CSV aktarım ---

    def create_backup(self, max_backups: int = MAX_BACKUPS, now: datetime | None = None) -> Path:
        """SQLite dosyasını tarih-saat etiketli yedekler ve en son max_backups adedini saklar."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        ts = now or datetime.now()
        base_name = f"pilicbox_yedek_{ts.strftime('%d-%m-%Y_%H-%M')}.db"
        dest_path = self.backup_dir / base_name
        if dest_path.exists():
            dest_path = self.backup_dir / f"pilicbox_yedek_{ts.strftime('%d-%m-%Y_%H-%M-%S')}.db"
            counter = 1
            while dest_path.exists():
                dest_path = (
                    self.backup_dir
                    / f"pilicbox_yedek_{ts.strftime('%d-%m-%Y_%H-%M-%S')}_{counter}.db"
                )
                counter += 1

        same_thread = threading.get_ident() == getattr(self, "_owner_thread_id", None)
        try:
            dest_conn = sqlite3.connect(str(dest_path))
            try:
                if same_thread:
                    self.conn.backup(dest_conn)
                else:
                    src_conn = sqlite3.connect(str(self.db_path), timeout=5.0)
                    try:
                        src_conn.backup(dest_conn)
                    finally:
                        src_conn.close()
            finally:
                dest_conn.close()
        except Exception:
            if same_thread:
                try:
                    self.conn.commit()
                except Exception:
                    pass
            shutil.copy2(self.db_path, dest_path)

        backups = sorted(
            self.backup_dir.glob("pilicbox_yedek_*.db"),
            key=lambda p: (p.stat().st_mtime_ns, p.name),
            reverse=True,
        )
        for old_file in backups[max_backups:]:
            try:
                old_file.unlink()
            except OSError:
                pass
        return dest_path

    @staticmethod
    def export_csv(orders: list[dict[str, object]], filepath: Path) -> None:
        headers = [
            "Fiş No",
            "Müşteri Adı",
            "Telefon",
            "Sipariş Detayı",
            "Teslim Şekli",
            "Kurye Bölgesi",
            "Kurye Ücreti (TL)",
            "Adres / Kurye Notu",
            "Teslim Tarihi",
            "Teslim Saati",
            "Toplam Tutar (TL)",
            "Ücret Durumu",
            "Ödeme Yöntemi",
            "Alınan Miktar (TL)",
            "Kalan Tutar (TL)",
            "Not",
            "Teslim Durumu",
            "Oluşturma Zamanı",
        ]
        with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";", lineterminator="\r\n")
            writer.writerow(headers)
            for order in orders:
                toplam, alinan, kalan = compute_order_financials(order)
                teslim_sekli = str(order.get("teslim_sekli", "Gel-Al"))
                if teslim_sekli == "Paket":
                    bolge = str(order.get("kurye_bolgesi", "") or "").strip()
                    ucret = float(order.get("kurye_ucreti", 0.0) or 0.0)
                else:
                    bolge = ""
                    ucret = 0.0
                detay = " | ".join(
                    line.strip()
                    for line in str(order.get("siparis_detayi", "")).splitlines()
                    if line.strip()
                )
                adres = " | ".join(
                    line.strip()
                    for line in str(order.get("adres", "")).splitlines()
                    if line.strip()
                )
                not_txt = " | ".join(
                    line.strip()
                    for line in str(order.get("not_bilgisi", "")).splitlines()
                    if line.strip()
                )
                writer.writerow(
                    [
                        f"#{int(order['id']):04d}",
                        str(order.get("musteri_adi", "")),
                        str(order.get("telefon", "")),
                        detay,
                        teslim_sekli,
                        bolge,
                        format_tr_amount(ucret, suffix=""),
                        adres,
                        str(order.get("teslim_tarihi", "")),
                        str(order.get("teslim_saati", "")),
                        format_tr_amount(toplam, suffix=""),
                        str(order.get("ucret_durumu", "")),
                        str(order.get("odeme_yontemi", "") or "-"),
                        format_tr_amount(alinan, suffix=""),
                        format_tr_amount(kalan, suffix=""),
                        not_txt,
                        str(order.get("teslim_durumu", "")),
                        str(order.get("olusturma_zamani", "")),
                    ]
                )


def export_end_of_day_csv(report: dict[str, object], filepath: Path) -> None:
    """Gün sonu raporunu Excel uyumlu UTF-8 BOM + noktalı virgül ayraçlı CSV olarak dışa aktarır."""
    scope_txt = "Sadece Teslim Edilenler" if report.get("only_delivered") else "Tüm Siparişler"
    method_totals = report.get("method_totals", {})
    if not isinstance(method_totals, dict):
        method_totals = {}
    unassigned = float(report.get("unassigned_collected", 0.0) or 0.0)

    with filepath.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.writer(fp, delimiter=";")
        writer.writerow(["GÜN SONU ÖZETİ", "Değer"])
        writer.writerow(["Tarih", str(report.get("target_date", "Tümü"))])
        writer.writerow(["Kapsam", scope_txt])
        writer.writerow(["Toplam Sipariş", int(report.get("total_orders", 0) or 0)])
        writer.writerow(["Gel-Al", int(report.get("gel_al_count", 0) or 0)])
        writer.writerow(["Paket", int(report.get("paket_count", 0) or 0)])
        writer.writerow(["Teslim Edilen", int(report.get("delivered_count", 0) or 0)])
        writer.writerow(["Bekleyen", int(report.get("pending_count", 0) or 0)])
        writer.writerow(["Toplam Ciro (TL)", format_tr_amount(float(report.get("total_sales", 0.0) or 0.0), suffix="")])
        writer.writerow(["Tahsil Edilen (TL)", format_tr_amount(float(report.get("total_collected", 0.0) or 0.0), suffix="")])
        writer.writerow(["Açık Kalan (TL)", format_tr_amount(float(report.get("total_remaining", 0.0) or 0.0), suffix="")])
        writer.writerow(["Kurye Ücreti Toplamı (TL)", format_tr_amount(float(report.get("courier_fee_total", 0.0) or 0.0), suffix="")])
        for m in PAYMENT_METHODS:
            writer.writerow([f"{m} (TL)", format_tr_amount(float(method_totals.get(m, 0.0) or 0.0), suffix="")])
        if unassigned > 0.0:
            writer.writerow(["Belirsiz (TL)", format_tr_amount(unassigned, suffix="")])

        writer.writerow([])
        writer.writerow(["ÜRÜN SATIŞ DAĞILIMI"])
        writer.writerow(["Ürün Adı", "Adet", "Tutar (TL)"])
        product_sales = report.get("product_sales", [])
        if isinstance(product_sales, list):
            for item in product_sales:
                writer.writerow(
                    [
                        str(item.get("name", "")),
                        int(item.get("qty", 0) or 0),
                        format_tr_amount(float(item.get("revenue", 0.0) or 0.0), suffix=""),
                    ]
                )

        courier_zones = report.get("courier_zones", [])
        if isinstance(courier_zones, list) and courier_zones:
            writer.writerow([])
            writer.writerow(["KURYE BÖLGE ÖZETİ"])
            writer.writerow(["Bölge", "Paket Sayısı", "Kurye Ücreti (TL)"])
            for z in courier_zones:
                writer.writerow(
                    [
                        str(z.get("zone", "")),
                        int(z.get("count", 0) or 0),
                        format_tr_amount(float(z.get("fee", 0.0) or 0.0), suffix=""),
                    ]
                )

        writer.writerow([])
        writer.writerow(["AÇIK KALAN HESAPLAR"])
        writer.writerow(
            [
                "Fiş No",
                "Tarih",
                "Saat",
                "Müşteri",
                "Telefon",
                "Teslim Şekli",
                "Teslim Durumu",
                "Ücret Durumu",
                "Toplam (TL)",
                "Alınan (TL)",
                "Kalan (TL)",
            ]
        )
        unpaid_orders = report.get("unpaid_orders", [])
        if isinstance(unpaid_orders, list):
            for u in unpaid_orders:
                writer.writerow(
                    [
                        f"#{int(u.get('id', 0) or 0):04d}",
                        str(u.get("teslim_tarihi", "")),
                        str(u.get("teslim_saati", "")),
                        str(u.get("musteri_adi", "")),
                        str(u.get("telefon", "")),
                        str(u.get("teslim_sekli", "")),
                        str(u.get("teslim_durumu", "")),
                        str(u.get("ucret_durumu", "")),
                        format_tr_amount(float(u.get("toplam", 0.0) or 0.0), suffix=""),
                        format_tr_amount(float(u.get("alinan", 0.0) or 0.0), suffix=""),
                        format_tr_amount(float(u.get("kalan", 0.0) or 0.0), suffix=""),
                    ]
                )


# ---------------------------------------------------------------------------
# Perkon Termal Fiş Motoru (RAW ESC/POS — Boş Kağıt Besleme Olmadan)
# ---------------------------------------------------------------------------

class ReceiptEngine:
    @staticmethod
    def _wrap_text(text: str, width: int) -> list[str]:
        width = max(16, width)
        result: list[str] = []
        for raw_line in (text or "").splitlines() or [""]:
            line = raw_line.rstrip()
            if not line:
                result.append("")
                continue
            wrapped = textwrap.wrap(
                line, width=width, break_long_words=True, break_on_hyphens=False
            )
            result.extend(wrapped if wrapped else [""])
        return result

    @staticmethod
    def _pair_line(label: str, value: str, width: int) -> list[str]:
        full = f"{label}: {value}"
        if len(full) <= width:
            return [full]
        indent = "  "
        wrapped = textwrap.wrap(
            full,
            width=width,
            subsequent_indent=indent,
            break_long_words=True,
            break_on_hyphens=False,
        )
        return wrapped if wrapped else [full[:width]]

    @staticmethod
    def _amount_line(label: str, amount: float, width: int) -> str:
        val_txt = format_tr_amount(amount, suffix="TL")
        gap = width - len(label) - len(val_txt)
        if gap >= 1:
            return f"{label}{' ' * gap}{val_txt}"
        return f"{label} {val_txt}"[:width]

    @staticmethod
    def _center_lines(text: str, width: int) -> list[str]:
        lines: list[str] = []
        for line in ReceiptEngine._wrap_text(text, width):
            lines.append(line.center(width)[:width] if line else "")
        return lines

    @classmethod
    def format_receipt_text(cls, order: dict[str, object], settings: dict[str, object]) -> str:
        width = max(24, min(64, int(settings.get("karakter_sayisi", 42) or 42)))
        header = str(settings.get("fis_basligi", "PİLİÇBOX")).strip() or "PİLİÇBOX"
        footer = str(settings.get("fis_alt_bilgi", "Mutlu Yıllar Dileriz!")).strip()
        ascii_mode = bool(settings.get("turkce_ascii_cevir", False))

        toplam, alinan, kalan = compute_order_financials(order)
        now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
        fis_no = f"#{int(order.get('id', 0) or 0):04d}"
        teslim_sekli = str(order.get("teslim_sekli") or "Gel-Al")
        odeme_yontemi = str(order.get("odeme_yontemi") or "").strip() or "-"

        lines: list[str] = []
        lines.extend(cls._center_lines(header, width))
        lines.append("=" * width)
        lines.extend(cls._pair_line("Fiş No", fis_no, width))
        lines.extend(cls._pair_line("Tarih", now_str, width))
        lines.extend(cls._pair_line("Müşteri", str(order.get("musteri_adi", "")), width))
        telefon = str(order.get("telefon", "")).strip()
        if telefon:
            lines.extend(cls._pair_line("Telefon", telefon, width))
        lines.extend(cls._pair_line("Teslim Şekli", teslim_sekli, width))
        if teslim_sekli == "Paket":
            bolge = str(order.get("kurye_bolgesi", "") or "").strip()
            ucret = float(order.get("kurye_ucreti", 0.0) or 0.0)
            if bolge:
                lines.extend(cls._pair_line("Bölge", bolge, width))
            if ucret > 0.0:
                lines.extend(cls._pair_line("Kurye Ücreti", format_tr_amount(ucret, suffix="TL"), width))
            adres = str(order.get("adres", "")).strip()
            if adres:
                lines.extend(cls._pair_line("Adres", adres, width))
        lines.extend(
            cls._pair_line(
                "Teslim",
                f"{order.get('teslim_tarihi', '')} {order.get('teslim_saati', '')}".strip(),
                width,
            )
        )
        lines.append("-" * width)
        lines.append("SİPARİŞ DETAYI:")
        lines.extend(cls._wrap_text(str(order.get("siparis_detayi", "")), width))

        not_bilgisi = str(order.get("not_bilgisi", "")).strip()
        if not_bilgisi:
            lines.append("-" * width)
            lines.append("NOT:")
            lines.extend(cls._wrap_text(not_bilgisi, width))

        lines.append("-" * width)
        lines.extend(cls._pair_line("Ücret Durumu", str(order.get("ucret_durumu", "")), width))
        lines.extend(cls._pair_line("Ödeme Yöntemi", odeme_yontemi, width))
        lines.append(cls._amount_line("TOPLAM", toplam, width))
        lines.append(cls._amount_line("ALINAN", alinan, width))
        lines.append(cls._amount_line("KALAN", kalan, width))
        lines.extend(cls._pair_line("Teslim Durumu", str(order.get("teslim_durumu", "")), width))
        lines.append("=" * width)
        if footer:
            lines.extend(cls._center_lines(footer, width))

        text = "\n".join(lines).replace("₺", "TL")
        if ascii_mode:
            text = to_ascii_tr(text)
        return text

    @classmethod
    def format_test_receipt_text(cls, settings: dict[str, object]) -> str:
        width = max(24, min(64, int(settings.get("karakter_sayisi", 42) or 42)))
        header = str(settings.get("fis_basligi", "PİLİÇBOX")).strip() or "PİLİÇBOX"
        paper = str(settings.get("kagit_genisligi", "80mm"))
        codepage = str(settings.get("kod_sayfasi", "CP857 (ESC t 13 - Standart)"))
        ascii_mode = bool(settings.get("turkce_ascii_cevir", False))

        lines = [
            *cls._center_lines(f"{header} TEST FİŞİ", width),
            "-" * width,
            *cls._wrap_text(f"Kağıt: {paper} ({width} karakter)", width),
            *cls._wrap_text(f"Kod: {'ASCII' if ascii_mode else codepage}", width),
            *cls._wrap_text("ÇĞİÖŞÜ çğıöşü 1.100,00 TL", width),
            *cls._wrap_text(datetime.now().strftime("%d.%m.%Y %H:%M"), width),
        ]
        text = "\n".join(lines).replace("₺", "TL")
        if ascii_mode:
            text = to_ascii_tr(text)
        return text

    @classmethod
    def _count_line(cls, label: str, right_text: str, width: int) -> list[str]:
        width = max(16, width)
        indent = "  " if (label or "").startswith("  ") else ""
        clean_label = indent + " ".join((label or "").split())
        right = (right_text or "").strip()
        if len(clean_label) + 1 + len(right) <= width:
            gap = width - len(clean_label) - len(right)
            return [f"{clean_label}{' ' * gap}{right}"]
        wrapped = cls._wrap_text(clean_label, width)
        if not wrapped:
            return [right.rjust(width)[:width]]
        if len(wrapped[-1]) + 1 + len(right) <= width:
            gap = width - len(wrapped[-1]) - len(right)
            wrapped[-1] = f"{wrapped[-1]}{' ' * gap}{right}"
            return wrapped
        wrapped.append(right.rjust(width)[:width])
        return wrapped

    @classmethod
    def format_kitchen_plan_receipt_text(
        cls,
        plan: dict[str, object],
        settings: dict[str, object],
        include_notes: bool = True,
    ) -> str:
        width = max(24, min(64, int(settings.get("karakter_sayisi", 42) or 42)))
        header = str(settings.get("fis_basligi", "PİLİÇBOX")).strip() or "PİLİÇBOX"
        ascii_mode = bool(settings.get("turkce_ascii_cevir", False))

        target_date = str(plan.get("target_date", "Tümü"))
        only_pending = bool(plan.get("only_pending", True))
        total_orders = int(plan.get("total_orders", 0) or 0)
        total_gel_al = int(plan.get("total_gel_al", 0) or 0)
        total_paket = int(plan.get("total_paket", 0) or 0)
        dates_included = list(plan.get("dates_included") or [])  # type: ignore[arg-type]
        multi_date = len(dates_included) > 1 or target_date == "Tümü"
        totals: list[tuple[str, int]] = list(plan.get("totals") or [])  # type: ignore[arg-type]
        slots: list[dict[str, object]] = list(plan.get("slots") or [])  # type: ignore[arg-type]

        lines: list[str] = []
        lines.extend(cls._center_lines(f"{header} - MUTFAK PLANI", width))
        lines.append("=" * width)
        lines.extend(cls._pair_line("Tarih", target_date, width))
        lines.extend(
            cls._pair_line(
                "Kapsam",
                "Bekleyen Siparişler" if only_pending else "Tüm Siparişler",
                width,
            )
        )
        lines.extend(cls._pair_line("Basım", datetime.now().strftime("%d.%m.%Y %H:%M"), width))
        lines.extend(
            cls._pair_line(
                "Sipariş",
                f"{total_orders} (Gel-Al: {total_gel_al} | Paket: {total_paket})",
                width,
            )
        )
        lines.append("-" * width)
        lines.append("GENEL ÜRÜN TOPLAMI:")
        if not totals:
            lines.extend(cls._wrap_text("Planlanacak ürün bulunamadı.", width))
        else:
            for prod_name, qty in totals:
                lines.extend(cls._count_line(prod_name, f"{qty} adet", width))

        lines.append("=" * width)
        lines.append("SAATLİK HAZIRLIK PLANI:")
        if not slots:
            lines.extend(cls._wrap_text("Bu filtrede bekleyen sipariş yok.", width))
        else:
            for slot in slots:
                tarih = str(slot.get("tarih", ""))
                slot_label = str(slot.get("slot_label", ""))
                ocnt = int(slot.get("order_count", 0) or 0)
                gcnt = int(slot.get("gel_al_count", 0) or 0)
                pcnt = int(slot.get("paket_count", 0) or 0)
                prefix = f"{tarih} " if multi_date and tarih else ""
                hdr = f"[{prefix}{slot_label}] ({ocnt} sip. G:{gcnt} P:{pcnt})"
                lines.extend(cls._wrap_text(hdr, width))

                slot_items: list[tuple[str, int]] = list(slot.get("items") or [])  # type: ignore[arg-type]
                for prod_name, qty in slot_items:
                    lines.extend(cls._count_line(f"  {prod_name}", f"{qty} adet", width))

                custom_lines: list[str] = list(slot.get("custom_lines") or [])  # type: ignore[arg-type]
                for cl in custom_lines:
                    lines.extend(cls._wrap_text(f"  * Ek: {cl}", width))

                if include_notes:
                    kitchen_notes: list[dict[str, object]] = list(slot.get("kitchen_notes") or [])  # type: ignore[arg-type]
                    for kn in kitchen_notes:
                        nid = int(kn.get("order_id", 0) or 0)
                        nm = str(kn.get("musteri_adi", "")).strip()
                        raw_note = str(kn.get("note", "") or "")
                        clean_note = " / ".join(
                            ln.strip() for ln in raw_note.splitlines() if ln.strip()
                        )
                        if clean_note:
                            note_line = f"  ! Not #{nid:04d} ({nm}): {clean_note}"
                            lines.extend(cls._wrap_text(note_line, width))
                lines.append("-" * width)

        text = "\n".join(lines).replace("₺", "TL")
        if ascii_mode:
            text = to_ascii_tr(text)
        return text

    @classmethod
    def format_courier_dispatch_receipt_text(
        cls,
        orders: list[dict[str, object]],
        settings: dict[str, object],
        target_date: str = "Tümü",
    ) -> str:
        width = max(24, min(64, int(settings.get("karakter_sayisi", 42) or 42)))
        header = str(settings.get("fis_basligi", "PİLİÇBOX")).strip() or "PİLİÇBOX"
        ascii_mode = bool(settings.get("turkce_ascii_cevir", False))

        total_collect = sum(compute_order_financials(o)[2] for o in orders)
        lines: list[str] = []
        lines.extend(cls._center_lines(f"{header} - KURYE DAĞITIM", width))
        lines.append("=" * width)
        lines.extend(cls._pair_line("Tarih", target_date, width))
        lines.extend(cls._pair_line("Basım", datetime.now().strftime("%d.%m.%Y %H:%M"), width))
        lines.extend(cls._pair_line("Paket Sayısı", str(len(orders)), width))
        lines.append(cls._amount_line("TOPLAM TAHSİLAT", total_collect, width))
        lines.append("=" * width)

        if not orders:
            lines.extend(cls._wrap_text("Dağıtıma çıkacak paket bulunamadı.", width))
        else:
            for idx, order in enumerate(orders, start=1):
                oid = int(order.get("id", 0) or 0)
                tarih = str(order.get("teslim_tarihi", "")).strip()
                saat = str(order.get("teslim_saati", "")).strip()
                musteri = str(order.get("musteri_adi", "")).strip()
                date_part = f"{tarih} " if target_date == "Tümü" and tarih else ""
                lines.extend(
                    cls._wrap_text(f"{idx}) {date_part}{saat} #{oid:04d} {musteri}", width)
                )

                tel = str(order.get("telefon", "")).strip()
                if tel:
                    lines.extend(cls._pair_line("Telefon", tel, width))

                bolge = str(order.get("kurye_bolgesi", "") or "").strip()
                if bolge:
                    lines.extend(cls._pair_line("Bölge", bolge, width))

                adres = str(order.get("adres", "")).strip() or "(Adres girilmemiş)"
                lines.extend(cls._pair_line("Adres", adres, width))

                detay = " | ".join(
                    ln.strip() for ln in str(order.get("siparis_detayi", "")).splitlines() if ln.strip()
                )
                if detay:
                    lines.extend(cls._pair_line("Sipariş", detay, width))

                not_txt = str(order.get("not_bilgisi", "")).strip()
                if not_txt:
                    lines.extend(cls._pair_line("Not", not_txt, width))

                _, alinan, kalan = compute_order_financials(order)
                odeme = str(order.get("odeme_yontemi", "")).strip() or "-"
                if kalan <= 0.0:
                    lines.extend(cls._pair_line("TAHSİLAT", f"ÖDENDİ ({odeme})", width))
                else:
                    lines.append(cls._amount_line("TAHSİL EDİLECEK", kalan, width))
                    if alinan > 0.0:
                        lines.extend(
                            cls._pair_line(
                                "Ön Ödeme",
                                f"{format_tr_amount(alinan, suffix='TL')} ({odeme})",
                                width,
                            )
                        )
                lines.append("-" * width)

        lines.append("=" * width)
        lines.append(cls._amount_line("GENEL TAHSİLAT", total_collect, width))
        lines.append("=" * width)

        text = "\n".join(lines).replace("₺", "TL")
        if ascii_mode:
            text = to_ascii_tr(text)
        return text

    @classmethod
    def format_end_of_day_receipt_text(
        cls,
        report: dict[str, object],
        settings: dict[str, object],
    ) -> str:
        width = max(24, min(64, int(settings.get("karakter_sayisi", 42) or 42)))
        header = str(settings.get("fis_basligi", "PİLİÇBOX")).strip() or "PİLİÇBOX"
        ascii_mode = bool(settings.get("turkce_ascii_cevir", False))

        target_date = str(report.get("target_date", "Tümü"))
        scope_txt = "Teslim Edilenler" if report.get("only_delivered") else "Tüm Siparişler"

        lines: list[str] = []
        lines.extend(cls._center_lines(f"{header} - GÜN SONU RAPORU", width))
        lines.append("=" * width)
        lines.extend(cls._pair_line("Tarih", target_date, width))
        lines.extend(cls._pair_line("Kapsam", scope_txt, width))
        lines.extend(cls._pair_line("Basım", datetime.now().strftime("%d.%m.%Y %H:%M"), width))
        lines.append("=" * width)

        # Sipariş Özeti
        lines.append("SİPARİŞ ÖZETİ")
        lines.append("-" * width)
        lines.extend(cls._pair_line("Toplam Sipariş", str(int(report.get("total_orders", 0) or 0)), width))
        lines.extend(
            cls._pair_line(
                "Gel-Al / Paket",
                f"{int(report.get('gel_al_count', 0) or 0)} / {int(report.get('paket_count', 0) or 0)}",
                width,
            )
        )
        lines.extend(
            cls._pair_line(
                "Teslim / Bekleyen",
                f"{int(report.get('delivered_count', 0) or 0)} / {int(report.get('pending_count', 0) or 0)}",
                width,
            )
        )
        lines.extend(
            cls._pair_line(
                "Alındı/Kısmi/Alınmadı",
                f"{int(report.get('paid_count', 0) or 0)}/"
                f"{int(report.get('partial_count', 0) or 0)}/"
                f"{int(report.get('unpaid_count', 0) or 0)}",
                width,
            )
        )
        lines.append("-" * width)

        # Kasa & Tahsilat
        lines.append("KASA VE TAHSİLAT")
        lines.append("-" * width)
        lines.append(cls._amount_line("TOPLAM CİRO", float(report.get("total_sales", 0.0) or 0.0), width))
        lines.append(cls._amount_line("TAHSİL EDİLEN", float(report.get("total_collected", 0.0) or 0.0), width))
        lines.append(cls._amount_line("AÇIK KALAN", float(report.get("total_remaining", 0.0) or 0.0), width))
        lines.append(cls._amount_line("Kurye Ücreti", float(report.get("courier_fee_total", 0.0) or 0.0), width))
        lines.append("-" * width)

        # Ödeme Yöntemleri
        lines.append("ÖDEME YÖNTEMLERİ")
        method_totals = report.get("method_totals", {})
        if not isinstance(method_totals, dict):
            method_totals = {}
        for m in PAYMENT_METHODS:
            lines.append(cls._amount_line(f"  {m}", float(method_totals.get(m, 0.0) or 0.0), width))
        unassigned = float(report.get("unassigned_collected", 0.0) or 0.0)
        if unassigned > 0.0:
            lines.append(cls._amount_line("  Belirsiz", unassigned, width))
        lines.append("-" * width)

        # Ürün Satış Dağılımı
        lines.append("ÜRÜN SATIŞ DAĞILIMI")
        product_sales = report.get("product_sales", [])
        if isinstance(product_sales, list) and product_sales:
            for item in product_sales:
                name = str(item.get("name", "")).strip()
                qty = int(item.get("qty", 0) or 0)
                rev = float(item.get("revenue", 0.0) or 0.0)
                left = f"  {name}"
                right = f"{qty} ad {format_tr_amount(rev, suffix='TL')}"
                gap = width - len(left) - len(right)
                if gap >= 1:
                    lines.append(f"{left}{' ' * gap}{right}")
                else:
                    lines.extend(cls._wrap_text(left, width))
                    lines.extend(
                        cls._pair_line(
                            f"    {qty} adet",
                            format_tr_amount(rev, suffix="TL"),
                            width,
                        )
                    )
        else:
            lines.extend(cls._wrap_text("  Ürün satışı bulunamadı.", width))

        custom_lines = report.get("custom_lines", [])
        if isinstance(custom_lines, list) and custom_lines:
            lines.extend(cls._pair_line("Özel satır", str(len(custom_lines)), width))
        lines.append("-" * width)

        # Açık Kalan Hesaplar
        unpaid_orders = report.get("unpaid_orders", [])
        if isinstance(unpaid_orders, list) and unpaid_orders:
            lines.extend(cls._wrap_text(f"AÇIK KALAN HESAPLAR ({len(unpaid_orders)}):", width))
            for u in unpaid_orders:
                oid = int(u.get("id", 0) or 0)
                musteri = str(u.get("musteri_adi", "")).strip()
                kalan = float(u.get("kalan", 0.0) or 0.0)
                left = f"#{oid:04d} {musteri}"
                right = format_tr_amount(kalan, suffix="TL")
                gap = width - len(left) - len(right)
                if gap >= 1:
                    lines.append(f"{left}{' ' * gap}{right}")
                else:
                    lines.extend(cls._wrap_text(left, width))
                    lines.append(cls._amount_line("  Kalan", kalan, width))
        else:
            lines.extend(cls._wrap_text("Açık kalan hesap yok.", width))

        lines.append("=" * width)
        text = "\n".join(lines).replace("₺", "TL")
        if ascii_mode:
            text = to_ascii_tr(text)
        return text

    @staticmethod
    def build_escpos_bytes(receipt_text: str, settings: dict[str, object]) -> bytes:
        """
        Sayfa boyutu veya FF (form feed) kullanmadan doğrudan RAW ESC/POS akışı üretir.
        Fiş bittiğinde yalnızca 1–4 LF besleme, isteğe bağlı kesme komutu ve opsiyonel
        son ESC @ sıfırlama gönderir.
        """
        ascii_mode = bool(settings.get("turkce_ascii_cevir", False))
        auto_cut = bool(settings.get("otomatik_kesme", True))
        cut_label = str(settings.get("kesme_komutu", next(iter(ESC_POS_CUT_COMMANDS))))
        cut_cmd = ESC_POS_CUT_COMMANDS.get(cut_label, b"\x1d\x56\x42\x00")
        trailing_reset = bool(settings.get("son_reset_gonder", False))
        try:
            feed_lines = max(1, min(4, int(settings.get("besleme_satiri", 4))))
        except (TypeError, ValueError):
            feed_lines = 4

        cp_label = str(settings.get("kod_sayfasi", next(iter(ESC_POS_CODEPAGES))))
        esc_t, codec = ESC_POS_CODEPAGES.get(cp_label, (13, "cp857"))

        clean_text = (receipt_text or "").replace("\f", "").replace("\r\n", "\n").replace("\r", "\n")
        clean_text = clean_text.replace("₺", "TL")
        if ascii_mode:
            clean_text = to_ascii_tr(clean_text)
            codec = "ascii"

        buf = bytearray()
        # ESC @ — Yazıcıyı başlat
        buf.extend(b"\x1b\x40")
        # ESC t n — Türkçe karakter kod sayfası
        if not ascii_mode and esc_t is not None:
            buf.extend(bytes([0x1B, 0x74, esc_t]))

        lines = clean_text.split("\n")
        for idx, line in enumerate(lines):
            encoded = line.encode(codec, errors="replace")
            if idx == 0 and line.strip():
                # Başlık satırını kalın yazdır
                buf.extend(b"\x1b\x45\x01")
                buf.extend(encoded)
                buf.extend(b"\x1b\x45\x00")
            else:
                buf.extend(encoded)
            buf.append(0x0A)  # LF

        # En fazla 4 satır kağıt besleme (asla boş rulo harcatmaz)
        buf.extend(b"\x0a" * feed_lines)

        # İsteğe bağlı otomatik kesme komutu
        if auto_cut:
            buf.extend(cut_cmd)

        # İsteğe bağlı son sıfırlama (ESC @ — boş kağıt beslemez)
        if trailing_reset:
            buf.extend(b"\x1b\x40")

        return bytes(buf)

    @staticmethod
    def list_windows_printers() -> tuple[list[str], str]:
        """Windows'ta kurulu yazıcıları ve varsayılan yazıcıyı döndürür."""
        if sys.platform != "win32":
            return ([], "")

        printers: list[str] = []
        default_printer = ""

        if win32print is not None:
            try:
                flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
                for info in win32print.EnumPrinters(flags):
                    name = str(info[2]).strip()
                    if name and name not in printers:
                        printers.append(name)
            except Exception:
                pass
            try:
                default_printer = str(win32print.GetDefaultPrinter() or "").strip()
            except Exception:
                default_printer = ""

        if not printers:
            try:
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                proc = subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-Command",
                        "Get-Printer | Select-Object -ExpandProperty Name",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=8,
                    creationflags=creationflags,
                )
                if proc.returncode == 0:
                    for line in proc.stdout.splitlines():
                        name = line.strip()
                        if name and name not in printers:
                            printers.append(name)
            except Exception:
                pass

        return (printers, default_printer)

    @staticmethod
    def analyze_printer_info(
        info: dict[str, object], current_mode: str = PRINT_MODE_RAW
    ) -> dict[str, object]:
        """
        Windows GetPrinter(handle, 2) sözlüğünü analiz eder; port tipi, çakışma riskleri
        (İki yönlü destek, Doğrudan yazdır, takılı kuyruk, COM portu) ve MutfakPOS
        uyumlu yazdırma modu önerisini döndürür.
        """
        printer_name = str(info.get("pPrinterName", "") or "").strip()
        port_name = str(info.get("pPortName", "") or "").strip()
        driver_name = str(info.get("pDriverName", "") or "").strip()
        print_processor = str(info.get("pPrintProcessor", "") or "").strip()
        datatype = str(info.get("pDatatype", "") or "").strip()
        status = int(info.get("Status", 0) or 0)
        attributes = int(info.get("Attributes", 0) or 0)
        jobs = int(info.get("cJobs", 0) or 0)

        # Port sınıfı ve varsa IPv4 tespiti
        port_type = "OTHER"
        detected_ip = ""
        ip_match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", port_name)
        if ip_match:
            candidate = ip_match.group(1)
            octets = candidate.split(".")
            if all(0 <= int(o) <= 255 for o in octets):
                port_type = "IP"
                detected_ip = candidate
        if port_type == "OTHER":
            if re.search(r"(?i)\bCOM\d+", port_name):
                port_type = "COM"
            elif re.search(r"(?i)\bUSB\d+", port_name):
                port_type = "USB"
            elif port_name.upper().startswith("WSD"):
                port_type = "WSD"

        bidi_enabled = bool(attributes & WIN_PRINTER_ATTR_ENABLE_BIDI)
        direct_print = bool(attributes & WIN_PRINTER_ATTR_DIRECT)
        work_offline = bool(attributes & WIN_PRINTER_ATTR_WORK_OFFLINE)
        raw_only = bool(attributes & WIN_PRINTER_ATTR_RAW_ONLY)

        status_labels: list[str] = []
        blocking_errors: list[str] = []

        if status & WIN_PRINTER_STATUS_PAUSED:
            lbl = "Duraklatılmış"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if (status & WIN_PRINTER_STATUS_OFFLINE) or work_offline:
            lbl = "Çevrimdışı"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_ERROR:
            lbl = "Yazıcı hatası"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_PAPER_JAM:
            lbl = "Kağıt sıkışması"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_PAPER_OUT:
            lbl = "Kağıt bitti"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_DOOR_OPEN:
            lbl = "Kapak açık"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_NOT_AVAILABLE:
            lbl = "Kullanılamıyor"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_USER_INTERVENTION:
            lbl = "Kullanıcı müdahalesi gerekiyor"
            status_labels.append(lbl)
            blocking_errors.append(lbl)
        if status & WIN_PRINTER_STATUS_BUSY:
            status_labels.append("Meşgul")

        warnings: list[str] = []
        recommended_mode: str | None = None

        if bidi_enabled:
            warnings.append(
                "İki yönlü destek (Bidirectional) AÇIK! Perkon yazıcılarda spooler kilitlenmesi "
                "ve MutfakPOS donmasının en yaygın sebebidir. Windows Yazıcı Özellikleri → "
                "Bağlantı Noktaları sekmesinden 'İki yönlü desteği etkinleştir' işaretini kaldırın."
            )
        if direct_print:
            warnings.append(
                "'Doğrudan yazıcıya yazdır' AÇIK (spooler devre dışı). "
                "Yazıcı Özellikleri → Gelişmiş sekmesinden 'Belgeleri biriktir' seçeneğine alın."
            )
        if jobs > 0:
            warnings.append(
                f"Yazdırma kuyruğunda {jobs} adet bekleyen/takılı iş var. "
                "Bu işler MutfakPOS'u kilitleyebilir; kuyruğu temizleyin."
            )
        if port_type == "COM":
            warnings.append(
                f"Yazıcı seri/sanal COM port ({port_name}) üzerinde. Windows'ta iki uygulama "
                "aynı COM portunu doğrudan paylaşamaz. MutfakPOS'un doğrudan COM yerine "
                "Windows yazıcı adını kullanması veya ayrı bir port/yazıcı atanması gerekir."
            )

        if port_type == "IP" and detected_ip:
            if current_mode != PRINT_MODE_TCP:
                recommended_mode = PRINT_MODE_TCP
                warnings.append(
                    f"Ağ yazıcısı algılandı ({detected_ip}). 'Ağ Yazıcısı (TCP/IP 9100 — Spooler'sız)' "
                    "modu Windows Yazdırma Biriktiricisi'ni tamamen atlar ve MutfakPOS ile çakışmayı önler."
                )
        elif port_type in ("USB", "WSD") and current_mode == PRINT_MODE_RAW:
            recommended_mode = PRINT_MODE_GDI
            warnings.append(
                "USB/WSD yazıcıda RAW ESC/POS ile Java/MutfakPOS sürücü baskısının karışması "
                "spooler kilitlenmesine yol açabilir. 'Windows Sürücü / GDI Kısa Fiş "
                "(MutfakPOS Uyumlu)' moduna geçilmesi önerilir."
            )

        lines = [
            f"Yazıcı: {printer_name or '-'}",
            f"Port: {port_name or '-'}  ({port_type})",
            f"Sürücü: {driver_name or '-'}",
            f"İşlemci / Veri Tipi: {print_processor or '-'} / {datatype or '-'}",
            f"Durum: {', '.join(status_labels) if status_labels else 'Hazır'}",
            f"Kuyruktaki İş Sayısı: {jobs}",
            f"İki Yönlü Destek (BIDI): {'AÇIK (Riskli)' if bidi_enabled else 'Kapalı (İyi)'}",
            f"Doğrudan Yazdır: {'AÇIK (Riskli)' if direct_print else 'Kapalı (Biriktirici aktif)'}",
            f"Seçili Mod: {current_mode}",
        ]
        if warnings:
            lines.append("")
            lines.append("Tespit Edilen Riskler ve Öneriler:")
            for w in warnings:
                lines.append(f"• {w}")
        else:
            lines.append("")
            lines.append("• Belirgin bir çakışma riski tespit edilmedi.")

        return {
            "printer_name": printer_name,
            "port_name": port_name,
            "port_type": port_type,
            "detected_ip": detected_ip,
            "driver_name": driver_name,
            "print_processor": print_processor,
            "datatype": datatype,
            "status": status,
            "status_labels": status_labels,
            "blocking_errors": blocking_errors,
            "attributes": attributes,
            "bidi_enabled": bidi_enabled,
            "direct_print": direct_print,
            "work_offline": work_offline,
            "raw_only": raw_only,
            "jobs": jobs,
            "warnings": warnings,
            "recommended_mode": recommended_mode,
            "summary_text": "\n".join(lines),
        }

    @staticmethod
    def inspect_windows_printer(printer_name: str) -> dict[str, object]:
        """Windows GetPrinter(handle, 2) bilgilerini güvenli şekilde okur."""
        if not printer_name:
            raise RuntimeError("Lütfen önce bir yazıcı seçin.")
        if sys.platform != "win32":
            raise RuntimeError("Yazıcı tanılama yalnızca Windows üzerinde çalışır.")
        if win32print is None:
            raise RuntimeError("pywin32 (win32print) modülü yüklü değil.")

        handle = win32print.OpenPrinter(printer_name)
        try:
            return dict(win32print.GetPrinter(handle, 2))
        finally:
            try:
                win32print.ClosePrinter(handle)
            except Exception:
                pass

    @staticmethod
    def print_raw_escpos(
        printer_name: str, raw_bytes: bytes, job_name: str = "PilicBox Fis"
    ) -> None:
        """RAW ESC/POS verisini doğrudan win32print üzerinden termal yazıcıya gönderir."""
        if not printer_name:
            raise RuntimeError("Lütfen önce bir termal yazıcı seçin.")
        if sys.platform != "win32":
            raise RuntimeError(
                "Doğrudan RAW termal yazdırma yalnızca Windows üzerinde çalışır.\n"
                "Fişi 'TXT Olarak Kaydet' butonuyla dışa aktarabilirsiniz."
            )
        if win32print is None:
            raise RuntimeError(
                "pywin32 (win32print) modülü yüklü değil.\n"
                "Kurmak için terminalde 'pip install pywin32' komutunu çalıştırın."
            )

        handle = win32print.OpenPrinter(printer_name)
        doc_started = False
        page_started = False
        failed = False
        try:
            # Ön kontrol: yazıcı çevrimdışı/hata/kağıt bitti durumundaysa kuyruğu kilitlemeden dur
            try:
                info = win32print.GetPrinter(handle, 2)
                if isinstance(info, dict):
                    blocking = ReceiptEngine.analyze_printer_info(info)["blocking_errors"]
                    if blocking:
                        raise RuntimeError(
                            f"Yazıcı hazır değil ({', '.join(blocking)}).\n"
                            "Kuyruğun kilitlenmemesi için yazdırma durduruldu."
                        )
            except RuntimeError:
                raise
            except Exception:
                pass

            win32print.StartDocPrinter(handle, 1, (job_name, None, "RAW"))
            doc_started = True
            win32print.StartPagePrinter(handle)
            page_started = True
            written = win32print.WritePrinter(handle, raw_bytes)
            if isinstance(written, int) and written != len(raw_bytes):
                raise RuntimeError(
                    f"Yazıcıya eksik veri gönderildi ({written}/{len(raw_bytes)} bayt)."
                )
        except Exception:
            failed = True
            raise
        finally:
            if failed and doc_started:
                try:
                    win32print.AbortPrinter(handle)
                except Exception:
                    pass
            else:
                if page_started:
                    try:
                        win32print.EndPagePrinter(handle)
                    except Exception:
                        pass
                if doc_started:
                    try:
                        win32print.EndDocPrinter(handle)
                    except Exception:
                        pass
            try:
                win32print.ClosePrinter(handle)
            except Exception:
                pass

    @staticmethod
    def print_network_escpos(
        host: str, port: int, raw_bytes: bytes, timeout: float = 5.0
    ) -> None:
        """RAW ESC/POS verisini Windows Spooler kullanmadan doğrudan TCP/IP (9100) ile gönderir."""
        clean_host = (host or "").strip()
        if not clean_host:
            raise RuntimeError("Lütfen yazıcının IP adresini girin (örn. 192.168.1.200).")
        try:
            port_num = int(port)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("Yazıcı portu geçerli bir sayı olmalıdır (varsayılan: 9100).") from exc
        if not (1 <= port_num <= 65535):
            raise RuntimeError("Yazıcı portu 1 ile 65535 arasında olmalıdır.")

        try:
            with socket.create_connection((clean_host, port_num), timeout=timeout) as sock:
                sock.settimeout(timeout)
                sock.sendall(raw_bytes)
                try:
                    sock.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
        except TimeoutError as exc:
            raise RuntimeError(
                f"Ağ yazıcısına ({clean_host}:{port_num}) bağlanırken zaman aşımı oluştu.\n"
                "IP adresini, portu ve yazıcı ağ kablosunu kontrol edin."
            ) from exc
        except OSError as exc:
            raise RuntimeError(
                f"Ağ yazıcısına ({clean_host}:{port_num}) ulaşılamadı: {exc}\n"
                "IP adresini, portu ve yazıcının açık olduğunu kontrol edin."
            ) from exc

    @staticmethod
    def compute_gdi_receipt_dimensions(
        lines: list[str], paper_width: str = "80mm"
    ) -> tuple[int, int]:
        """
        GDI kısa fiş için milimetrenin onda biri (0.1 mm) cinsinden dinamik
        (genişlik, yükseklik) döndürür. Asla sabit A4/Letter/3276 mm kullanmaz.
        """
        width_10mm = 580 if paper_width == "58mm" else 800
        line_count = max(1, len(lines))
        length_10mm = max(450, min(6000, int(round((line_count * 4.0 + 18.0) * 10))))
        return (width_10mm, length_10mm)

    @staticmethod
    def print_gdi_short_receipt(
        printer_name: str,
        receipt_text: str,
        settings: dict[str, object],
        job_name: str = "PilicBox Fis",
    ) -> None:
        """
        Windows yazıcı sürücüsü (GDI / CreateDC 'WINSPOOL') üzerinden dinamik
        kısa fiş boyutunda Unicode yazdırma yapar. Java/MutfakPOS ile aynı
        yazdırma hattını kullandığı için RAW+GDI spooler kilitlenmesini önler.
        """
        if not printer_name:
            raise RuntimeError("Lütfen önce bir termal yazıcı seçin.")
        if sys.platform != "win32":
            raise RuntimeError(
                "Windows Sürücü / GDI kısa fiş yazdırma yalnızca Windows üzerinde çalışır.\n"
                "Fişi 'TXT Olarak Kaydet' butonuyla dışa aktarabilirsiniz."
            )
        if win32print is None or win32gui is None:
            raise RuntimeError(
                "pywin32 (win32print / win32gui) modülü yüklü değil.\n"
                "Kurmak için terminalde 'pip install pywin32' komutunu çalıştırın."
            )

        clean_text = (receipt_text or "").replace("\f", "").replace("\r\n", "\n").replace("\r", "\n")
        clean_text = clean_text.replace("₺", "TL")
        if bool(settings.get("turkce_ascii_cevir", False)):
            clean_text = to_ascii_tr(clean_text)
        lines = clean_text.split("\n") or [""]

        paper_width = str(settings.get("kagit_genisligi", "80mm"))
        try:
            chars = max(24, min(64, int(settings.get("karakter_sayisi", 42) or 42)))
        except (TypeError, ValueError):
            chars = 32 if paper_width == "58mm" else 42
        width_10mm, length_10mm = ReceiptEngine.compute_gdi_receipt_dimensions(lines, paper_width)

        dm_papersize = getattr(win32con, "DM_PAPERSIZE", 2) if win32con else 2
        dm_paperlength = getattr(win32con, "DM_PAPERLENGTH", 4) if win32con else 4
        dm_paperwidth = getattr(win32con, "DM_PAPERWIDTH", 8) if win32con else 8
        dmpaper_user = getattr(win32con, "DMPAPER_USER", 256) if win32con else 256
        dm_in_buffer = getattr(win32con, "DM_IN_BUFFER", 8) if win32con else 8
        dm_out_buffer = getattr(win32con, "DM_OUT_BUFFER", 2) if win32con else 2
        logpixelsx = getattr(win32con, "LOGPIXELSX", 88) if win32con else 88
        logpixelsy = getattr(win32con, "LOGPIXELSY", 90) if win32con else 90
        horzres = getattr(win32con, "HORZRES", 8) if win32con else 8
        fw_normal = getattr(win32con, "FW_NORMAL", 400) if win32con else 400
        fw_bold = getattr(win32con, "FW_BOLD", 700) if win32con else 700
        default_charset = getattr(win32con, "DEFAULT_CHARSET", 1) if win32con else 1
        transparent = getattr(win32con, "TRANSPARENT", 1) if win32con else 1
        dt_left = getattr(win32con, "DT_LEFT", 0x0000) if win32con else 0x0000
        dt_singleline = getattr(win32con, "DT_SINGLELINE", 0x0020) if win32con else 0x0020
        dt_noprefix = getattr(win32con, "DT_NOPREFIX", 0x0800) if win32con else 0x0800
        draw_flags = dt_left | dt_singleline | dt_noprefix

        dm = None
        handle = win32print.OpenPrinter(printer_name)
        try:
            info = None
            try:
                info = win32print.GetPrinter(handle, 2)
                if isinstance(info, dict):
                    blocking = ReceiptEngine.analyze_printer_info(info)["blocking_errors"]
                    if blocking:
                        raise RuntimeError(
                            f"Yazıcı hazır değil ({', '.join(blocking)}).\n"
                            "Kuyruğun kilitlenmemesi için yazdırma durduruldu."
                        )
            except RuntimeError:
                raise
            except Exception:
                info = None

            if isinstance(info, dict) and info.get("pDevMode") is not None:
                dm = info["pDevMode"]
            elif pywintypes is not None:
                try:
                    dm_size = win32print.DocumentProperties(0, handle, printer_name, None, None, 0)
                    base_size = pywintypes.DEVMODEType().Size
                    driver_extra = max(0, int(dm_size) - int(base_size))
                    dm = pywintypes.DEVMODEType(driver_extra)
                except Exception:
                    dm = None

            if dm is not None:
                try:
                    dm.Fields = dm.Fields | dm_papersize | dm_paperwidth | dm_paperlength
                    dm.PaperSize = dmpaper_user
                    dm.PaperWidth = width_10mm
                    dm.PaperLength = length_10mm
                    win32print.DocumentProperties(
                        0, handle, printer_name, dm, dm, dm_in_buffer | dm_out_buffer
                    )
                except Exception:
                    pass
        finally:
            try:
                win32print.ClosePrinter(handle)
            except Exception:
                pass

        hdc = None
        if dm is not None:
            try:
                hdc = win32gui.CreateDC("WINSPOOL", printer_name, dm)
            except Exception:
                hdc = None
        if not hdc:
            hdc = win32gui.CreateDC("WINSPOOL", printer_name, None)
        if not hdc:
            raise RuntimeError(f"'{printer_name}' yazıcısı için GDI bağlamı oluşturulamadı.")

        hf_normal = None
        hf_bold = None
        old_font = None
        doc_started = False
        page_started = False
        failed = False
        try:
            dpi_x = max(72, int(win32print.GetDeviceCaps(hdc, logpixelsx) or 203))
            dpi_y = max(72, int(win32print.GetDeviceCaps(hdc, logpixelsy) or 203))
            horz_res = int(win32print.GetDeviceCaps(hdc, horzres) or 0)

            paper_mm = 48.0 if paper_width == "58mm" else 72.0
            target_w = int(round(paper_mm / 25.4 * dpi_x))
            printable_w = min(horz_res, target_w) if horz_res > 0 else target_w
            margin_x = max(4, int(round(dpi_x * 0.05)))
            draw_w = max(80, printable_w - 2 * margin_x)

            def _make_font(lf_height: int, weight: int) -> object:
                lf = win32gui.LOGFONT()
                lf.lfFaceName = "Consolas"
                lf.lfHeight = lf_height
                lf.lfWeight = weight
                lf.lfCharSet = default_charset
                lf.lfPitchAndFamily = 0x31  # FIXED_PITCH | FF_MODERN
                return win32gui.CreateFontIndirect(lf)

            lf_h = -max(12, int(round((draw_w / chars) * 1.82)))
            hf_normal = _make_font(lf_h, fw_normal)
            old_font = win32gui.SelectObject(hdc, hf_normal)
            measured_w, measured_h = win32gui.GetTextExtentPoint32(hdc, "W" * chars)
            if measured_w > draw_w and measured_w > 0:
                scaled_h = -max(10, int(abs(lf_h) * (draw_w - 2) / measured_w))
                win32gui.SelectObject(hdc, old_font)
                win32gui.DeleteObject(hf_normal)
                lf_h = scaled_h
                hf_normal = _make_font(lf_h, fw_normal)
                old_font = win32gui.SelectObject(hdc, hf_normal)
                _, measured_h = win32gui.GetTextExtentPoint32(hdc, "W" * chars)

            hf_bold = _make_font(lf_h, fw_bold)
            line_step = max(int(round(dpi_y * 0.12)), int(measured_h) + max(2, int(round(measured_h * 0.15))))

            win32gui.SetBkMode(hdc, transparent)
            win32gui.SetTextColor(hdc, 0x000000)

            win32print.StartDoc(hdc, (job_name, None, None, 0))
            doc_started = True
            win32print.StartPage(hdc)
            page_started = True

            y = max(4, int(round(dpi_y * 0.05)))
            for idx, line in enumerate(lines):
                win32gui.SelectObject(hdc, hf_bold if (idx == 0 and line.strip()) else hf_normal)
                if line.strip():
                    win32gui.DrawText(
                        hdc,
                        line,
                        -1,
                        (margin_x, y, margin_x + draw_w, y + line_step),
                        draw_flags,
                    )
                y += line_step
        except Exception:
            failed = True
            raise
        finally:
            if failed and doc_started:
                try:
                    win32print.AbortDoc(hdc)
                except Exception:
                    pass
            else:
                if page_started:
                    try:
                        win32print.EndPage(hdc)
                    except Exception:
                        pass
                if doc_started:
                    try:
                        win32print.EndDoc(hdc)
                    except Exception:
                        pass
            if old_font is not None:
                try:
                    win32gui.SelectObject(hdc, old_font)
                except Exception:
                    pass
            if hf_normal is not None:
                try:
                    win32gui.DeleteObject(hf_normal)
                except Exception:
                    pass
            if hf_bold is not None:
                try:
                    win32gui.DeleteObject(hf_bold)
                except Exception:
                    pass
            try:
                win32gui.DeleteDC(hdc)
            except Exception:
                pass

    @classmethod
    def print_receipt(
        cls,
        receipt_text: str,
        settings: dict[str, object],
        job_name: str = "PilicBox Fis",
    ) -> None:
        """Seçili yazdırma moduna göre (RAW / GDI Kısa Fiş / TCP 9100) fişi gönderir."""
        mode = str(settings.get("yazdirma_modu", PRINT_MODE_RAW)).strip()
        if mode == PRINT_MODE_GDI:
            cls.print_gdi_short_receipt(
                str(settings.get("yazici_adi", "")).strip(),
                receipt_text,
                settings,
                job_name,
            )
        elif mode == PRINT_MODE_TCP:
            raw = cls.build_escpos_bytes(receipt_text, settings)
            try:
                port = int(settings.get("yazici_port", 9100) or 9100)
            except (TypeError, ValueError):
                port = 9100
            cls.print_network_escpos(
                str(settings.get("yazici_ip", "")).strip(),
                port,
                raw,
            )
        else:
            raw = cls.build_escpos_bytes(receipt_text, settings)
            cls.print_raw_escpos(
                str(settings.get("yazici_adi", "")).strip(),
                raw,
                job_name,
            )


def _run_print_async(
    parent: tk.Misc,
    job_fn: Callable[[], None],
    success_title: str,
    success_msg: str,
    timeout_sec: float = 15.0,
) -> None:
    """Yazdırma işlemini arka plan iş parçacığında çalıştırıp arayüzün donmasını engeller."""
    if getattr(parent, "_print_in_flight", False):
        return
    setattr(parent, "_print_in_flight", True)
    try:
        parent.configure(cursor="watch")  # type: ignore[call-arg]
    except tk.TclError:
        pass

    state: dict[str, object] = {"done": False, "error": None}
    started = time.monotonic()

    def _worker() -> None:
        try:
            job_fn()
        except Exception as exc:
            state["error"] = exc
        finally:
            state["done"] = True

    threading.Thread(target=_worker, daemon=True).start()

    def _poll() -> None:
        try:
            if not parent.winfo_exists():
                return
        except tk.TclError:
            return

        if state["done"]:
            setattr(parent, "_print_in_flight", False)
            try:
                parent.configure(cursor="")  # type: ignore[call-arg]
            except tk.TclError:
                pass
            err = state["error"]
            if err is not None:
                messagebox.showerror("Yazdırma Hatası", str(err), parent=parent)
            else:
                messagebox.showinfo(success_title, success_msg, parent=parent)
            return

        if time.monotonic() - started > timeout_sec:
            setattr(parent, "_print_in_flight", False)
            try:
                parent.configure(cursor="")  # type: ignore[call-arg]
            except tk.TclError:
                pass
            messagebox.showwarning(
                "Yazıcı Yanıt Vermiyor",
                "Windows Yazdırma Biriktiricisi 15 saniyedir yanıt vermiyor.\n"
                "Yazıcı kuyruğunu kontrol edin veya Yazıcı Ayarları'ndan "
                "'Windows Sürücü / GDI Kısa Fiş (MutfakPOS Uyumlu)' modunu deneyin.",
                parent=parent,
            )
            return

        parent.after(60, _poll)

    parent.after(60, _poll)


# ---------------------------------------------------------------------------
# Uzaktan Güncelleme Yöneticisi (HTTPS + SHA-256 — GitHub Releases Uyumlu)
# ---------------------------------------------------------------------------

class UpdateManager:
    """İnternet varsa GitHub Releases veya HTTPS URL'den güvenli güncelleme indirir."""

    _SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

    @staticmethod
    def resolve_manifest_url(settings: dict[str, object]) -> str:
        custom = str(settings.get("guncelleme_url", "") or "").strip()
        return custom or DEFAULT_UPDATE_MANIFEST_URL

    @staticmethod
    def validate_url(url: str, allow_local_http: bool = False) -> str:
        clean = str(url or "").strip()
        if not clean:
            raise ValueError("Güncelleme adresi boş olamaz.")
        parsed = urllib.parse.urlparse(clean)
        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower()
        if scheme == "https" and host:
            return clean
        if allow_local_http and scheme == "http" and host in ("127.0.0.1", "localhost", "::1"):
            return clean
        raise ValueError(
            "Güvenlik nedeniyle yalnızca HTTPS güncelleme adresleri kabul edilir."
        )

    @staticmethod
    def compute_file_sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fp:
            while True:
                chunk = fp.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest().lower()

    @classmethod
    def parse_manifest(
        cls,
        data: dict[str, object],
        current_version: str = APP_VERSION,
        allow_local_http: bool = False,
        is_frozen: bool | None = None,
    ) -> dict[str, object]:
        if not isinstance(data, dict):
            raise ValueError("Güncelleme bildirimi geçerli bir JSON nesnesi değil.")
        remote_version = str(data.get("version", "") or "").strip()
        if not remote_version:
            raise ValueError("Güncelleme bildiriminde 'version' alanı eksik.")

        raw_notes = data.get("notes", [])
        notes: list[str] = []
        if isinstance(raw_notes, list):
            notes = [str(x).strip() for x in raw_notes if str(x).strip()]
        elif isinstance(raw_notes, str):
            notes = [ln.strip() for ln in raw_notes.splitlines() if ln.strip()]

        script_url = str(data.get("script_url", "") or "").strip()
        script_sha = str(data.get("script_sha256", "") or "").strip().lower()
        installer_url = str(data.get("installer_url", "") or "").strip()
        installer_sha = str(data.get("installer_sha256", "") or "").strip().lower()

        if script_url:
            script_url = cls.validate_url(script_url, allow_local_http=allow_local_http)
        if script_sha and not cls._SHA256_RE.match(script_sha):
            raise ValueError("script_sha256 alanı 64 karakterlik geçerli hex değer değil.")
        if installer_url:
            installer_url = cls.validate_url(installer_url, allow_local_http=allow_local_http)
        if installer_sha and not cls._SHA256_RE.match(installer_sha):
            raise ValueError("installer_sha256 alanı 64 karakterlik geçerli hex değer değil.")

        has_update = is_newer_version(remote_version, current_version)
        frozen = bool(getattr(sys, "frozen", False)) if is_frozen is None else bool(is_frozen)
        req_mode = str(data.get("mode", "script") or "script").strip().lower()

        apply_mode = ""
        if req_mode == "script" and not frozen and script_url and script_sha:
            apply_mode = "script"
        elif installer_url and installer_sha:
            apply_mode = "installer"
        elif script_url and script_sha and not frozen:
            apply_mode = "script"

        if has_update and not apply_mode:
            raise ValueError(
                "Güncelleme bildiriminde geçerli indirme adresi veya SHA-256 doğrulama kodu bulunamadı."
            )

        return {
            "version": remote_version.lstrip("vV"),
            "current_version": current_version.lstrip("vV"),
            "has_update": has_update,
            "released_at": str(data.get("released_at", "") or "").strip(),
            "notes": notes,
            "mode": req_mode,
            "apply_mode": apply_mode,
            "script_url": script_url,
            "script_sha256": script_sha,
            "installer_url": installer_url,
            "installer_sha256": installer_sha,
        }

    @classmethod
    def fetch_manifest(
        cls,
        manifest_url: str,
        current_version: str = APP_VERSION,
        timeout: float = 6.0,
        allow_local_http: bool = False,
    ) -> dict[str, object]:
        safe_url = cls.validate_url(manifest_url, allow_local_http=allow_local_http)
        req = urllib.request.Request(
            safe_url,
            headers={
                "User-Agent": f"PilicBox/{APP_VERSION}",
                "Cache-Control": "no-cache",
            },
        )
        ctx = ssl.create_default_context() if safe_url.lower().startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read(UPDATE_MAX_MANIFEST_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Güncelleme sunucusu hata döndürdü (HTTP {exc.code}).") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Güncelleme sunucusuna ulaşılamadı: {exc}") from exc

        if len(raw) > UPDATE_MAX_MANIFEST_BYTES:
            raise RuntimeError("Güncelleme bildirimi beklenenden büyük.")
        try:
            parsed_json = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Güncelleme bildirimi okunamadı: {exc}") from exc

        return cls.parse_manifest(
            parsed_json,
            current_version=current_version,
            allow_local_http=allow_local_http,
        )

    @classmethod
    def download_verified_file(
        cls,
        url: str,
        dest_path: Path,
        expected_sha256: str,
        max_bytes: int,
        timeout: float = 30.0,
        progress_cb: Callable[[int, int], None] | None = None,
        allow_local_http: bool = False,
    ) -> Path:
        safe_url = cls.validate_url(url, allow_local_http=allow_local_http)
        expected = str(expected_sha256 or "").strip().lower()
        if not cls._SHA256_RE.match(expected):
            raise RuntimeError("Beklenen SHA-256 doğrulama kodu geçersiz.")

        req = urllib.request.Request(
            safe_url,
            headers={
                "User-Agent": f"PilicBox/{APP_VERSION}",
                "Cache-Control": "no-cache",
            },
        )
        ctx = ssl.create_default_context() if safe_url.lower().startswith("https://") else None
        h = hashlib.sha256()
        downloaded = 0
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                try:
                    total_bytes = int(resp.headers.get("Content-Length", "0") or 0)
                except ValueError:
                    total_bytes = 0
                with dest_path.open("wb") as fp:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        downloaded += len(chunk)
                        if downloaded > max_bytes:
                            raise RuntimeError("İndirilen dosya izin verilen boyut sınırını aştı.")
                        h.update(chunk)
                        fp.write(chunk)
                        if callable(progress_cb):
                            progress_cb(downloaded, total_bytes)
        except RuntimeError:
            try:
                dest_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        except Exception as exc:
            try:
                dest_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise RuntimeError(f"Güncelleme dosyası indirilemedi: {exc}") from exc

        actual = h.hexdigest().lower()
        if actual != expected:
            try:
                dest_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise RuntimeError(
                "Güvenlik kontrolü başarısız: indirilen dosyanın SHA-256 özeti uyuşmuyor. "
                "Mevcut uygulamanız değiştirilmedi."
            )
        return dest_path

    @classmethod
    def apply_script_update(
        cls,
        manifest: dict[str, object],
        app_dir: Path,
        db: OrderDatabase | None = None,
        progress_cb: Callable[[int, int], None] | None = None,
        allow_local_http: bool = False,
    ) -> dict[str, object]:
        script_url = str(manifest.get("script_url", "") or "").strip()
        script_sha = str(manifest.get("script_sha256", "") or "").strip().lower()
        target_path = app_dir / "pilicbox_siparis.py"
        new_path = app_dir / "pilicbox_siparis.py.new"
        bak_path = app_dir / "pilicbox_siparis.py.bak"

        cls.download_verified_file(
            script_url,
            new_path,
            script_sha,
            max_bytes=UPDATE_MAX_SCRIPT_BYTES,
            progress_cb=progress_cb,
            allow_local_http=allow_local_http,
        )

        # Sözdizimi kontrolü: bozuk Python dosyası asla canlı dosyanın üzerine yazılmaz
        try:
            src_text = new_path.read_text(encoding="utf-8")
            compile(src_text, str(new_path), "exec")
        except (UnicodeDecodeError, SyntaxError) as exc:
            try:
                new_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise RuntimeError(
                f"İndirilen güncelleme dosyası sözdizimi kontrolünden geçemedi: {exc}"
            ) from exc

        backup_path: Path | None = None
        if db is not None:
            backup_path = db.create_backup(max_backups=MAX_BACKUPS)

        if target_path.exists():
            shutil.copy2(target_path, bak_path)

        os.replace(new_path, target_path)
        return {
            "version": str(manifest.get("version", "")),
            "target_path": target_path,
            "rollback_path": bak_path,
            "backup_path": backup_path,
        }

    @classmethod
    def download_installer_update(
        cls,
        manifest: dict[str, object],
        db: OrderDatabase | None = None,
        progress_cb: Callable[[int, int], None] | None = None,
        allow_local_http: bool = False,
    ) -> Path:
        installer_url = str(manifest.get("installer_url", "") or "").strip()
        installer_sha = str(manifest.get("installer_sha256", "") or "").strip().lower()
        clean_ver = re.sub(r"[^0-9A-Za-z._-]", "", str(manifest.get("version", "latest")))
        dest_path = Path(tempfile.gettempdir()) / f"PilicBox_Kurulum_v{clean_ver}.exe"
        cls.download_verified_file(
            installer_url,
            dest_path,
            installer_sha,
            max_bytes=UPDATE_MAX_INSTALLER_BYTES,
            progress_cb=progress_cb,
            allow_local_http=allow_local_http,
        )
        if db is not None:
            db.create_backup(max_backups=MAX_BACKUPS)
        return dest_path

    @classmethod
    def build_release_manifest(
        cls,
        version: str,
        script_path: Path,
        repo_slug: str,
        notes: list[str],
        installer_path: Path | None = None,
        released_at: str | None = None,
        mode: str = "script",
        channel: str = "releases",
    ) -> dict[str, object]:
        clean_ver = str(version).strip().lstrip("vV")
        tag = f"v{clean_ver}"
        slug = repo_slug.strip("/")
        release_base = f"https://github.com/{slug}/releases/download/{tag}"
        if str(channel or "releases").strip().lower() == "raw":
            script_url = f"https://raw.githubusercontent.com/{slug}/{tag}/{script_path.name}"
        else:
            script_url = f"{release_base}/{script_path.name}"
        payload: dict[str, object] = {
            "version": clean_ver,
            "released_at": released_at or datetime.now().strftime("%d.%m.%Y"),
            "mode": mode,
            "notes": [str(n).strip() for n in notes if str(n).strip()],
            "script_url": script_url,
            "script_sha256": cls.compute_file_sha256(script_path),
        }
        if installer_path is not None and installer_path.exists():
            payload["installer_url"] = f"{release_base}/{installer_path.name}"
            payload["installer_sha256"] = cls.compute_file_sha256(installer_path)
        return payload

    @staticmethod
    def launch_updated_app(app_dir: Path) -> None:
        if sys.platform == "win32":
            exe_path = app_dir / "PilicBox_Siparis.exe"
            if exe_path.exists():
                cmd = [str(exe_path)]
            else:
                cmd = [sys.executable, "-s", str(app_dir / "pilicbox_siparis.py")]
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            subprocess.Popen(cmd, cwd=str(app_dir), creationflags=flags)
        else:
            subprocess.Popen(
                [sys.executable, str(app_dir / "pilicbox_siparis.py")],
                cwd=str(app_dir),
            )


# ---------------------------------------------------------------------------
# Animasyonlu Açılış Ekranı (Splash Screen) ve Paket Yönetimi
# ---------------------------------------------------------------------------

def validate_splash_pack(pack_path: Path) -> dict[str, object] | None:
    """pilicbox_splash.pack arşivini doğrular ve meta/kare listesini döndürür."""
    if not pack_path.exists() or not pack_path.is_file():
        return None
    try:
        with zipfile.ZipFile(pack_path, "r") as zf:
            names = set(zf.namelist())
            if "meta.json" not in names:
                return None
            meta = json.loads(zf.read("meta.json").decode("utf-8"))
            if not isinstance(meta, dict):
                return None
            frames = sorted(
                n for n in names if n.startswith("frames/") and n.lower().endswith(".png")
            )
            if not frames:
                return None
            return {
                "meta": meta,
                "frames": frames,
                "has_audio": "audio.wav" in names,
            }
    except Exception:
        return None


def ensure_splash_pack(
    app_dir: Path,
    allow_download: bool = True,
    pack_url: str = SPLASH_PACK_URL,
    pack_sha256: str = SPLASH_PACK_SHA256,
    timeout: float = 15.0,
    allow_local_http: bool = False,
) -> Path | None:
    """Yerel animasyon paketini doğrular; eski/eksikse HTTPS + SHA-256 ile günceller, çevrimdışıysa mevcut geçerli paketi korur."""
    pack_path = app_dir / SPLASH_PACK_FILENAME
    expected = str(pack_sha256 or "").strip().lower()
    has_valid_local = validate_splash_pack(pack_path) is not None
    if has_valid_local:
        if not expected:
            return pack_path
        try:
            if UpdateManager.compute_file_sha256(pack_path) == expected:
                return pack_path
        except Exception:
            pass
    if not allow_download or not pack_url or not expected:
        return pack_path if has_valid_local else None
    tmp_path = app_dir / f"{SPLASH_PACK_FILENAME}.tmp"
    try:
        UpdateManager.download_verified_file(
            pack_url,
            tmp_path,
            expected,
            max_bytes=SPLASH_MAX_PACK_BYTES,
            timeout=timeout,
            allow_local_http=allow_local_http,
        )
        if validate_splash_pack(tmp_path) is None:
            tmp_path.unlink(missing_ok=True)
            return pack_path if has_valid_local else None
        os.replace(tmp_path, pack_path)
        return pack_path
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        return pack_path if has_valid_local else None


class SplashScreen(tk.Toplevel):
    """Şeffaf arka planlı, çerçevesiz, yazısız, sesli ve tıklama/Esc ile geçilebilir açılış logosu."""

    def __init__(
        self,
        parent: tk.Misc,
        app_dir: Path,
        play_sound: bool = True,
        on_complete: Callable[[], None] | None = None,
        allow_download: bool = True,
        pack_url: str = SPLASH_PACK_URL,
        pack_sha256: str = SPLASH_PACK_SHA256,
    ) -> None:
        super().__init__(parent)
        self.withdraw()
        self.app_dir = app_dir
        self.play_sound = bool(play_sound)
        self.on_complete = on_complete
        self._allow_download = bool(allow_download)
        self._pack_url = pack_url
        self._pack_sha256 = str(pack_sha256 or "").strip().lower()

        self._finished = False
        self._after_id: str | None = None
        self._zf: zipfile.ZipFile | None = None
        self._frames: list[str] = []
        self._fps = 16.0
        self._duration = 10.0
        self._t0 = 0.0
        self._last_idx = -1
        self._photo: tk.PhotoImage | None = None
        self._sound_started = False

        is_win = sys.platform == "win32"
        self._key_bg = "#FF00FF" if is_win else "#111111"
        self.configure(bg=self._key_bg, highlightthickness=0, bd=0)
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        if is_win:
            try:
                self.attributes("-transparentcolor", self._key_bg)
            except tk.TclError:
                pass

        self._img_lbl = tk.Label(self, bg=self._key_bg, bd=0, highlightthickness=0)
        self._img_lbl.pack(fill="both", expand=True)

        for w in (self, self._img_lbl):
            w.bind("<Button-1>", lambda _e: self._finish())
        for seq in ("<Escape>", "<Return>", "<space>"):
            self.bind(seq, lambda _e: self._finish())
        self.protocol("WM_DELETE_WINDOW", self._finish)

        pack_path = self.app_dir / SPLASH_PACK_FILENAME
        local_valid = validate_splash_pack(pack_path) is not None
        local_matches = False
        if local_valid:
            if not self._pack_sha256:
                local_matches = True
            else:
                try:
                    local_matches = (
                        UpdateManager.compute_file_sha256(pack_path) == self._pack_sha256
                    )
                except Exception:
                    local_matches = False

        if local_valid and (local_matches or not self._allow_download):
            self._start_playback(pack_path)
        elif self._allow_download:
            self._begin_download()
        else:
            self._after_id = self.after(10, self._finish)

    def _begin_download(self) -> None:
        state: dict[str, object] = {"done": False, "path": None}

        def _worker() -> None:
            try:
                state["path"] = ensure_splash_pack(
                    self.app_dir,
                    allow_download=True,
                    pack_url=self._pack_url,
                    pack_sha256=self._pack_sha256,
                )
            except Exception:
                state["path"] = None
            finally:
                state["done"] = True

        threading.Thread(target=_worker, daemon=True).start()

        def _poll() -> None:
            if self._finished:
                return
            if not state["done"]:
                self._after_id = self.after(80, _poll)
                return
            self._after_id = None
            found = state["path"]
            if isinstance(found, Path) and validate_splash_pack(found) is not None:
                self._start_playback(found)
            else:
                self._finish()

        self._after_id = self.after(80, _poll)

    def _maybe_start_audio(self) -> None:
        if not self.play_sound or winsound is None or self._zf is None:
            return
        try:
            info = self._zf.getinfo("audio.wav")
        except KeyError:
            return
        try:
            wav_path = Path(tempfile.gettempdir()) / "pilicbox_splash_audio.wav"
            if not wav_path.exists() or wav_path.stat().st_size != info.file_size:
                wav_path.write_bytes(self._zf.read("audio.wav"))
            winsound.PlaySound(
                str(wav_path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
            self._sound_started = True
        except Exception:
            self._sound_started = False

    def _start_playback(self, pack_path: Path) -> None:
        if self._finished:
            return
        parsed = validate_splash_pack(pack_path)
        if parsed is None:
            self._finish()
            return
        try:
            self._zf = zipfile.ZipFile(pack_path, "r")
        except Exception:
            self._finish()
            return

        meta = parsed["meta"]
        win_w = max(1, int(meta.get("width", 640) or 640))
        win_h = max(1, int(meta.get("height", 360) or 360))
        self.update_idletasks()
        try:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
        except tk.TclError:
            sw, sh = 1280, 720
        pos_x = max(0, (sw - win_w) // 2)
        pos_y = max(0, (sh - win_h) // 2)
        self.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")

        self._frames = list(parsed["frames"])
        self._fps = max(1.0, float(meta.get("fps", 16.0) or 16.0))
        default_dur = len(self._frames) / self._fps
        self._duration = max(0.5, float(meta.get("duration", default_dur) or default_dur))
        self._last_idx = -1
        self._t0 = time.perf_counter()
        self._render_frame(0)
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass
        self._maybe_start_audio()
        self._after_id = self.after(20, self._tick)

    def _render_frame(self, idx: int) -> None:
        if self._zf is None or not (0 <= idx < len(self._frames)):
            return
        if idx == self._last_idx:
            return
        try:
            raw_png = self._zf.read(self._frames[idx])
            photo = tk.PhotoImage(data=raw_png)
            self._img_lbl.configure(image=photo)
            self._photo = photo
            self._last_idx = idx
        except Exception:
            pass

    def _tick(self) -> None:
        if self._finished:
            return
        elapsed = time.perf_counter() - self._t0
        if elapsed >= self._duration + 0.15:
            self._finish()
            return
        target_idx = min(len(self._frames) - 1, int(elapsed * self._fps))
        self._render_frame(target_idx)
        self._after_id = self.after(20, self._tick)

    def _finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        if self._sound_started and winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
            self._sound_started = False
        if self._zf is not None:
            try:
                self._zf.close()
            except Exception:
                pass
            self._zf = None
        self._photo = None
        try:
            if self.winfo_exists():
                self.destroy()
        except tk.TclError:
            pass
        if callable(self.on_complete):
            cb = self.on_complete
            self.on_complete = None
            cb()


# ---------------------------------------------------------------------------
# Windows Çalışma Zamanı Bağımlılık Kontrolü
# ---------------------------------------------------------------------------

def _has_internet_connection(timeout: float = 3.0) -> bool:
    for host, port in (("1.1.1.1", 53), ("aka.ms", 443), ("pypi.org", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _is_vcredist_x64_installed() -> bool:
    if sys.platform != "win32":
        return True
    if (Path(sys.executable).resolve().parent / "vcruntime140.dll").exists():
        return True
    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        return True

    subkeys = (
        r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64",
        r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64",
    )
    for key_path in subkeys:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                installed, _ = winreg.QueryValueEx(key, "Installed")
                if int(installed) == 1:
                    return True
        except OSError:
            continue
    return False


def check_windows_runtime_dependencies(parent: tk.Misc | None = None) -> None:
    """
    Windows'ta eksik çalışma zamanı bileşenlerini (VC++ Redistributable x64 ve .py modunda pywin32)
    kontrol eder. Her şey kuruluysa ağ bağlantısı aramadan sessizce döner.
    """
    global win32print
    if sys.platform != "win32":
        return

    missing_vc = not _is_vcredist_x64_installed()
    missing_pywin32 = (not getattr(sys, "frozen", False)) and (win32print is None)
    if not missing_vc and not missing_pywin32:
        return

    missing_labels: list[str] = []
    if missing_vc:
        missing_labels.append("Microsoft Visual C++ Redistributable x64 (2015-2022)")
    if missing_pywin32:
        missing_labels.append("pywin32 (Perkon RAW yazdırma sürücü köprüsü)")

    approved = messagebox.askyesno(
        "Eksik Sistem Bileşenleri",
        "Aşağıdaki bileşenler bu bilgisayarda eksik görünüyor:\n\n• "
        + "\n• ".join(missing_labels)
        + "\n\nŞimdi otomatik indirip sessizce kurulsun mu?\n"
        "(Kurulum tamamlandıktan sonra uygulama tamamen internetsiz çalışır.)",
        parent=parent,
    )
    if not approved:
        return

    if not _has_internet_connection():
        messagebox.showwarning(
            "İnternet Bağlantısı Yok",
            "Eksik bileşenleri indirmek için internet bağlantısı bulunamadı.\n"
            "İnternete bağlandıktan sonra tekrar deneyebilir veya bileşenleri elle kurabilirsiniz.\n\n"
            "Sipariş takibi internet olmadan da çalışmaya devam edecektir.",
            parent=parent,
        )
        return

    errors: list[str] = []
    if missing_vc:
        tmp_exe = Path(tempfile.gettempdir()) / "vc_redist.x64.exe"
        try:
            urllib.request.urlretrieve(VCREDIST_X64_URL, str(tmp_exe))
            res = subprocess.run(
                [str(tmp_exe), "/install", "/quiet", "/norestart"],
                timeout=300,
            )
            if res.returncode not in (0, 1638, 3010):
                errors.append(f"VC++ Redistributable kurulum kodu: {res.returncode}")
        except Exception as exc:
            errors.append(f"VC++ Redistributable kurulamadı: {exc}")
        finally:
            try:
                if tmp_exe.exists():
                    tmp_exe.unlink()
            except OSError:
                pass

    if missing_pywin32:
        try:
            res = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--quiet", "pywin32"],
                timeout=300,
            )
            if res.returncode == 0:
                import win32print as _wp  # type: ignore[import-not-found]
                win32print = _wp
            else:
                errors.append(f"pywin32 kurulum kodu: {res.returncode}")
        except Exception as exc:
            errors.append(f"pywin32 kurulamadı: {exc}")

    if errors:
        messagebox.showwarning(
            "Kurulum Uyarısı",
            "Bazı bileşenler kurulamadı:\n\n• " + "\n• ".join(errors),
            parent=parent,
        )
    else:
        messagebox.showinfo(
            "Kurulum Tamamlandı",
            "Eksik bileşenler başarıyla kuruldu. Uygulama artık tamamen internetsiz çalışacaktır.",
            parent=parent,
        )


# ---------------------------------------------------------------------------
# Ürün Yönetimi Penceresi
# ---------------------------------------------------------------------------

class ProductManagerDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, db: OrderDatabase, on_change) -> None:
        super().__init__(parent)
        self.title("Ürünleri Düzenle")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        self._scale = _fit_window_geometry(self, 540, 480, 480, 450)

        self.db = db
        self.on_change = on_change
        self.selected_id: int | None = None

        self.name_var = tk.StringVar()
        self.price_var = tk.StringVar()

        self._build_ui()
        self._load_products()

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=12)
        header.pack(fill="x")
        tk.Label(
            header,
            text="◆  Hızlı Ürün Kartlarını Düzenle",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Değişiklikler SQLite veritabanında kalıcı olarak saklanır",
            bg=COLORS["header_bg"],
            fg="#F2D9DC",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        body = tk.Frame(self, bg=COLORS["bg"], padx=14, pady=12)
        body.pack(fill="both", expand=True)

        btns = tk.Frame(body, bg=COLORS["bg"])
        btns.pack(side="bottom", fill="x", pady=(10, 0))

        RoundedButton(
            btns, text="+ Yeni Ekle", command=self._add, variant="primary", padx=14, pady=6
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            btns, text="✎ Güncelle", command=self._update, variant="secondary", padx=12, pady=6
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            btns, text="✕ Sil", command=self._delete, variant="danger", padx=12, pady=6
        ).pack(side="left")
        RoundedButton(
            btns, text="Kapat", command=self.destroy, variant="secondary", padx=14, pady=6
        ).pack(side="right")

        form_outer, form = create_elevated_card(body, bg=COLORS["card"], padx=12, pady=10)
        form_outer.pack(side="bottom", fill="x", pady=(10, 0))
        form.columnconfigure(1, weight=1)

        tk.Label(
            form, text="Ürün Adı:", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")
        ).grid(row=0, column=0, sticky="w", padx=(0, 10), pady=4)
        self.name_entry = ttk.Entry(form, textvariable=self.name_var)
        self.name_entry.grid(row=0, column=1, sticky="ew", pady=4)

        tk.Label(
            form, text="Fiyat (₺):", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")
        ).grid(row=1, column=0, sticky="w", padx=(0, 10), pady=4)
        ttk.Entry(form, textvariable=self.price_var).grid(row=1, column=1, sticky="ew", pady=4)

        list_outer, list_frame = create_elevated_card(body, bg=COLORS["card"], padx=0, pady=0)
        list_outer.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(
            list_frame, columns=("ad", "fiyat"), show="headings", height=6
        )
        self.tree.heading("ad", text="Ürün Adı")
        self.tree.heading("fiyat", text="Birim Fiyat (₺)")
        self.tree.column("ad", width=int(round(310 * self._scale)), anchor="w")
        self.tree.column("fiyat", width=int(round(140 * self._scale)), anchor="e")
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def _load_products(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for p in self.db.list_products():
            self.tree.insert(
                "",
                "end",
                iid=str(p["id"]),
                values=(p["ad"], format_tr_amount(float(p["fiyat"]), suffix="₺")),
            )

    def _on_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            self.selected_id = None
            return
        pid = int(sel[0])
        self.selected_id = pid
        for p in self.db.list_products():
            if int(p["id"]) == pid:
                self.name_var.set(str(p["ad"]))
                self.price_var.set(format_tr_amount(float(p["fiyat"]), suffix=""))
                break

    def _add(self) -> None:
        name = self.name_var.get().strip()
        try:
            price = parse_tr_amount(self.price_var.get())
            self.db.add_product(name, price)
        except sqlite3.IntegrityError:
            messagebox.showwarning("Uyarı", "Bu isimde bir ürün zaten var.", parent=self)
            return
        except ValueError as exc:
            messagebox.showwarning("Uyarı", str(exc), parent=self)
            return
        self.name_var.set("")
        self.price_var.set("")
        self.selected_id = None
        self._load_products()
        self.on_change()

    def _update(self) -> None:
        if self.selected_id is None:
            messagebox.showinfo("Bilgi", "Lütfen güncellenecek ürünü seçin.", parent=self)
            return
        try:
            price = parse_tr_amount(self.price_var.get())
            self.db.update_product(self.selected_id, self.name_var.get(), price)
        except sqlite3.IntegrityError:
            messagebox.showwarning("Uyarı", "Bu isimde başka bir ürün zaten var.", parent=self)
            return
        except ValueError as exc:
            messagebox.showwarning("Uyarı", str(exc), parent=self)
            return
        self._load_products()
        self.on_change()

    def _delete(self) -> None:
        if self.selected_id is None:
            messagebox.showinfo("Bilgi", "Lütfen silinecek ürünü seçin.", parent=self)
            return
        name = self.name_var.get().strip() or "Seçili ürün"
        if not messagebox.askyesno(
            "Silme Onayı", f"'{name}' ürünü listeden kaldırılsın mı?", parent=self
        ):
            return
        self.db.delete_product(self.selected_id)
        self.selected_id = None
        self.name_var.set("")
        self.price_var.set("")
        self._load_products()
        self.on_change()


# ---------------------------------------------------------------------------
# Fiş Önizleme ve Perkon Yazıcı Ayar Penceresi
# ---------------------------------------------------------------------------

class ReceiptPreviewDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        settings: SettingsManager,
        order: dict[str, object] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Fiş Önizleme ve Yazıcı Ayarları")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        _fit_window_geometry(self, 1080, 720, 940, 620)

        self.settings = settings
        self.order = order

        saved_mode = str(settings.get("yazdirma_modu", PRINT_MODE_RAW))
        if saved_mode not in PRINT_MODES:
            saved_mode = PRINT_MODE_RAW
        saved_cut = str(settings.get("kesme_komutu", next(iter(ESC_POS_CUT_COMMANDS))))
        if saved_cut not in ESC_POS_CUT_COMMANDS:
            saved_cut = next(iter(ESC_POS_CUT_COMMANDS))

        self.mode_var = tk.StringVar(value=saved_mode)
        self.printer_var = tk.StringVar(value=str(settings.get("yazici_adi", "")))
        self.ip_var = tk.StringVar(value=str(settings.get("yazici_ip", "")))
        self.port_var = tk.StringVar(value=str(settings.get("yazici_port", 9100)))
        self.paper_var = tk.StringVar(value=str(settings.get("kagit_genisligi", "80mm")))
        self.chars_var = tk.StringVar(value=str(settings.get("karakter_sayisi", 42)))
        self.codepage_var = tk.StringVar(
            value=str(settings.get("kod_sayfasi", next(iter(ESC_POS_CODEPAGES))))
        )
        self.ascii_var = tk.BooleanVar(value=bool(settings.get("turkce_ascii_cevir", False)))
        self.autocut_var = tk.BooleanVar(value=bool(settings.get("otomatik_kesme", True)))
        self.cut_cmd_var = tk.StringVar(value=saved_cut)
        self.trailing_reset_var = tk.BooleanVar(value=bool(settings.get("son_reset_gonder", False)))
        self.feed_var = tk.StringVar(value=str(settings.get("besleme_satiri", 4)))
        self.header_var = tk.StringVar(value=str(settings.get("fis_basligi", "PİLİÇBOX")))
        self.footer_var = tk.StringVar(
            value=str(settings.get("fis_alt_bilgi", "Mutlu Yıllar Dileriz!"))
        )

        self._build_ui()
        self._refresh_printers()
        self._on_mode_change()
        self._bind_live_preview()
        self._refresh_preview()

    def _build_ui(self) -> None:
        topbar = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=12)
        topbar.pack(fill="x")
        title_txt = (
            f"▸  Fiş Önizleme — #{int(self.order['id']):04d} ({self.order['musteri_adi']})"
            if self.order
            else "◆  Termal Yazıcı Ayarları ve Test Fişi"
        )
        tk.Label(
            topbar,
            text=title_txt,
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        self.topbar_sub_lbl = tk.Label(
            topbar,
            text="RAW ESC/POS / GDI Kısa Fiş / TCP 9100 • Boş kağıt besleme korumalı",
            bg=COLORS["header_bg"],
            fg="#F2D9DC",
            font=("Segoe UI", 8),
        )
        self.topbar_sub_lbl.pack(anchor="w", pady=(2, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        # Alt buton şeridini önce side="bottom" ile sabitle (asla kesilmesin)
        bar = tk.Frame(self, bg=COLORS["bg"])
        bar.pack(side="bottom", fill="x", padx=12, pady=(0, 12))

        if self.order:
            self.print_order_btn = RoundedButton(
                bar,
                text="▸ Fişi Yazdır",
                command=self._print_order,
                variant="primary",
                padx=16,
                pady=7,
            )
            self.print_order_btn.pack(side="left", padx=(0, 6))
        else:
            self.print_order_btn = None
        RoundedButton(
            bar, text="◆ Test Fişi Yazdır", command=self._print_test, variant="gold", padx=12, pady=7
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            bar, text="↓ TXT Olarak Kaydet", command=self._save_txt, variant="secondary", padx=12, pady=7
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            bar, text="✓ Ayarları Kaydet", command=self._save_settings_with_notice, variant="success", padx=12, pady=7
        ).pack(side="left")
        RoundedButton(
            bar, text="Kapat", command=self.destroy, variant="secondary", padx=14, pady=7
        ).pack(side="right")

        main = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=12)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=5, minsize=460)
        main.columnconfigure(1, weight=5, minsize=400)
        main.rowconfigure(0, weight=1)

        # Sol: Ayarlar
        left = tk.LabelFrame(
            main,
            text=" Yazıcı & MutfakPOS Uyum Ayarları ",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=10,
        )
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(1, weight=1)

        # Satır 0: Yazdırma Modu
        tk.Label(left, text="Yazdırma Modu:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=0, column=0, sticky="w", pady=4
        )
        self.mode_combo = ttk.Combobox(
            left,
            textvariable=self.mode_var,
            values=list(PRINT_MODES),
            state="readonly",
        )
        self.mode_combo.grid(row=0, column=1, sticky="ew", pady=4)
        self.mode_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_mode_change())

        # Satır 1: Windows Yazıcı + Yenile + Tanıla
        self.win_printer_lbl = tk.Label(left, text="Yazıcı:", bg=COLORS["card"], fg=COLORS["text"])
        self.win_printer_lbl.grid(row=1, column=0, sticky="w", pady=4)
        self.win_printer_row = tk.Frame(left, bg=COLORS["card"])
        self.win_printer_row.grid(row=1, column=1, sticky="ew", pady=4)
        self.printer_combo = ttk.Combobox(self.win_printer_row, textvariable=self.printer_var)
        self.printer_combo.pack(side="left", fill="x", expand=True)
        RoundedButton(
            self.win_printer_row,
            text="↺ Yenile",
            command=self._refresh_printers,
            variant="chip",
            padx=9,
            pady=4,
            font_size=8,
        ).pack(side="left", padx=(6, 0))
        RoundedButton(
            self.win_printer_row,
            text="◆ Tanıla",
            command=self._diagnose_printer,
            variant="gold",
            padx=9,
            pady=4,
            font_size=8,
        ).pack(side="left", padx=(5, 0))

        # Satır 2: Ağ Yazıcısı (TCP/IP 9100) — yalnızca TCP modunda görünür
        self.tcp_lbl = tk.Label(left, text="Yazıcı IP / Port:", bg=COLORS["card"], fg=COLORS["text"])
        self.tcp_lbl.grid(row=2, column=0, sticky="w", pady=4)
        self.tcp_row = tk.Frame(left, bg=COLORS["card"])
        self.tcp_row.grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Entry(self.tcp_row, textvariable=self.ip_var).pack(side="left", fill="x", expand=True)
        tk.Label(self.tcp_row, text="Port:", bg=COLORS["card"], fg=COLORS["muted"]).pack(
            side="left", padx=(8, 4)
        )
        ttk.Entry(self.tcp_row, textvariable=self.port_var, width=7).pack(side="left")

        # Satır 3: Kağıt Genişliği
        tk.Label(left, text="Kağıt Genişliği:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=3, column=0, sticky="w", pady=4
        )
        w_row = tk.Frame(left, bg=COLORS["card"])
        w_row.grid(row=3, column=1, sticky="w", pady=4)
        ttk.Radiobutton(
            w_row, text="58 mm (32)", variable=self.paper_var, value="58mm", command=self._on_paper_change
        ).pack(side="left", padx=(0, 10))
        ttk.Radiobutton(
            w_row, text="80 mm (42)", variable=self.paper_var, value="80mm", command=self._on_paper_change
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            w_row, text="48 Kar.", command=lambda: self.chars_var.set("48"), variant="chip", padx=10, pady=3, font_size=8
        ).pack(side="left")

        # Satır 4: Karakter Sayısı ve Son Boşluk Satırı tek satırda
        tk.Label(left, text="Karakter / Boşluk:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=4, column=0, sticky="w", pady=4
        )
        cf_row = tk.Frame(left, bg=COLORS["card"])
        cf_row.grid(row=4, column=1, sticky="w", pady=4)
        ttk.Spinbox(cf_row, from_=24, to=64, textvariable=self.chars_var, width=7).pack(side="left")
        tk.Label(cf_row, text="  Son Boşluk (1-4):", bg=COLORS["card"], fg=COLORS["text"]).pack(
            side="left", padx=(8, 6)
        )
        ttk.Spinbox(cf_row, from_=1, to=4, textvariable=self.feed_var, width=6).pack(side="left")

        # Satır 5: Türkçe Kod Sayfası (RAW/TCP)
        tk.Label(left, text="Türkçe Kod Sayfası:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=5, column=0, sticky="w", pady=4
        )
        self.codepage_combo = ttk.Combobox(
            left,
            textvariable=self.codepage_var,
            values=list(ESC_POS_CODEPAGES.keys()),
            state="readonly",
        )
        self.codepage_combo.grid(row=5, column=1, sticky="ew", pady=4)

        # Satır 6: Kağıt Kesme (RAW/TCP)
        tk.Label(left, text="Kağıt Kesme:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=6, column=0, sticky="w", pady=4
        )
        cut_row = tk.Frame(left, bg=COLORS["card"])
        cut_row.grid(row=6, column=1, sticky="ew", pady=4)
        self.autocut_cb = ttk.Checkbutton(
            cut_row, text="Otomatik kes", variable=self.autocut_var
        )
        self.autocut_cb.pack(side="left", padx=(0, 8))
        self.cut_cmd_combo = ttk.Combobox(
            cut_row,
            textvariable=self.cut_cmd_var,
            values=list(ESC_POS_CUT_COMMANDS.keys()),
            state="readonly",
        )
        self.cut_cmd_combo.pack(side="left", fill="x", expand=True)

        # Satır 7: ASCII dönüştürme
        ttk.Checkbutton(
            left,
            text="Türkçe karakterleri ASCII'ye çevir (ğ→g, ş→s vb.)",
            variable=self.ascii_var,
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=3)

        # Satır 8: Son ESC @ sıfırlama (MutfakPOS güvenliği)
        self.trailing_reset_cb = ttk.Checkbutton(
            left,
            text="Baskı sonunda yazıcıyı sıfırla (ESC @ — MutfakPOS güvenliği)",
            variable=self.trailing_reset_var,
        )
        self.trailing_reset_cb.grid(row=8, column=0, columnspan=2, sticky="w", pady=3)

        # Satır 9: Fiş Başlığı
        tk.Label(left, text="Fiş Başlığı:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=9, column=0, sticky="w", pady=4
        )
        ttk.Entry(left, textvariable=self.header_var).grid(row=9, column=1, sticky="ew", pady=4)

        # Satır 10: Fiş Alt Bilgisi
        tk.Label(left, text="Fiş Alt Bilgisi:", bg=COLORS["card"], fg=COLORS["text"]).grid(
            row=10, column=0, sticky="w", pady=4
        )
        ttk.Entry(left, textvariable=self.footer_var).grid(row=10, column=1, sticky="ew", pady=4)

        # Satır 11: Dinamik bilgi kutusu
        self.info_box = tk.Label(
            left,
            text="",
            bg=COLORS["primary_light"],
            fg=COLORS["text"],
            justify="left",
            anchor="w",
            wraplength=440,
            padx=10,
            pady=8,
            font=("Segoe UI", 8),
        )
        self.info_box.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.info_box.bind(
            "<Configure>",
            lambda e: self.info_box.configure(wraplength=max(260, e.width - 20)),
        )

        # Sağ: Canlı Fiş Önizleme
        right = tk.LabelFrame(
            main,
            text=" Canlı Fiş Önizleme ",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 10, "bold"),
            padx=10,
            pady=8,
        )
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)

        mono_font = ("Consolas", 10) if sys.platform == "win32" else ("DejaVu Sans Mono", 10)
        self.preview_text = tk.Text(
            right,
            font=mono_font,
            bg="#FFFDF9",
            fg="#1E1B18",
            wrap="none",
            relief="solid",
            bd=1,
            padx=10,
            pady=10,
            width=48,
        )
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        vsb = ttk.Scrollbar(right, orient="vertical", command=self.preview_text.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        hsb = ttk.Scrollbar(right, orient="horizontal", command=self.preview_text.xview)
        hsb.grid(row=1, column=0, sticky="ew")
        self.preview_text.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

    def _on_mode_change(self) -> None:
        mode = self.mode_var.get()
        is_tcp = mode == PRINT_MODE_TCP
        is_gdi = mode == PRINT_MODE_GDI

        if is_tcp:
            self.win_printer_lbl.grid_remove()
            self.win_printer_row.grid_remove()
            self.tcp_lbl.grid()
            self.tcp_row.grid()
        else:
            self.tcp_lbl.grid_remove()
            self.tcp_row.grid_remove()
            self.win_printer_lbl.grid()
            self.win_printer_row.grid()

        raw_state = "disabled" if is_gdi else "readonly"
        cb_state = "disabled" if is_gdi else "normal"
        self.codepage_combo.configure(state=raw_state)
        self.cut_cmd_combo.configure(state=raw_state)
        self.autocut_cb.configure(state=cb_state)
        self.trailing_reset_cb.configure(state=cb_state)

        if is_gdi:
            self.topbar_sub_lbl.configure(
                text="Windows Sürücü / GDI Kısa Fiş • MutfakPOS uyumlu • Dinamik sayfa yüksekliği"
            )
            self.info_box.configure(
                bg=COLORS["success_light"],
                text=(
                    "GDI Kısa Fiş (MutfakPOS Uyumlu): Fişi Java/MutfakPOS ile aynı Windows sürücü "
                    "hattından dinamik kısa yükseklikle basar (A4/sürekli kağıt kullanmaz, boş kağıt "
                    "sürmez). RAW+GDI spooler kilitlenmesini önler; kağıt kesme sürücü ayarından yapılır."
                ),
            )
        elif is_tcp:
            self.topbar_sub_lbl.configure(
                text="Doğrudan Ağ Yazıcısı (TCP/IP 9100) • Windows Spooler kullanılmaz"
            )
            self.info_box.configure(
                bg=COLORS["gold_light"],
                text=(
                    "TCP/IP 9100 (Spooler'sız): Ağ/Ethernet bağlı Perkon yazıcıya doğrudan soket "
                    "üzerinden ESC/POS gönderir. Windows Yazdırma Biriktiricisi'ne hiç dokunmadığı "
                    "için MutfakPOS ile sıfır çakışma sağlar. IP adresini ◆ Tanıla ile bulabilirsiniz."
                ),
            )
        else:
            self.topbar_sub_lbl.configure(
                text="RAW ESC/POS doğrudan yazdırma • Boş kağıt besleme korumalı"
            )
            self.info_box.configure(
                bg=COLORS["primary_light"],
                text=(
                    "RAW ESC/POS: Hata durumunda AbortPrinter ile yarım iş bırakmaz. MutfakPOS "
                    "yazdırmadan sonra donuyorsa '◆ Tanıla' butonuna basın veya modu "
                    "'Windows Sürücü / GDI Kısa Fiş (MutfakPOS Uyumlu)' olarak değiştirin."
                ),
            )

    def _on_paper_change(self) -> None:
        if self.paper_var.get() == "58mm":
            self.chars_var.set("32")
        else:
            self.chars_var.set("42")

    def _refresh_printers(self) -> None:
        printers, default_printer = ReceiptEngine.list_windows_printers()
        self.printer_combo["values"] = printers
        current = self.printer_var.get().strip()
        if not current:
            perkon_hits = [p for p in printers if "perkon" in p.lower() or "pos" in p.lower()]
            if perkon_hits:
                self.printer_var.set(perkon_hits[0])
            elif default_printer:
                self.printer_var.set(default_printer)
            elif printers:
                self.printer_var.set(printers[0])

    def _diagnose_printer(self) -> None:
        if sys.platform != "win32":
            messagebox.showinfo(
                "Yazıcı Tanılama",
                "Yazıcı port, sürücü ve MutfakPOS uyum tanılama aracı Windows üzerinde çalışır.",
                parent=self,
            )
            return

        printer_name = self.printer_var.get().strip()
        if not printer_name:
            messagebox.showwarning("Yazıcı Seçilmedi", "Lütfen önce bir yazıcı seçin.", parent=self)
            return

        try:
            info = ReceiptEngine.inspect_windows_printer(printer_name)
        except Exception as exc:
            messagebox.showerror("Tanılama Hatası", str(exc), parent=self)
            return

        diag = ReceiptEngine.analyze_printer_info(info, current_mode=self.mode_var.get())
        messagebox.showinfo("Yazıcı Tanılama Raporu", str(diag["summary_text"]), parent=self)

        rec_mode = diag.get("recommended_mode")
        detected_ip = str(diag.get("detected_ip", "") or "")
        if rec_mode == PRINT_MODE_TCP and detected_ip:
            apply_tcp = messagebox.askyesno(
                "Önerilen Modu Uygula",
                f"Ağ yazıcısı algılandı ({detected_ip}).\n\n"
                "Windows Spooler'ı tamamen atlayan 'Ağ Yazıcısı (TCP/IP 9100 — Spooler'sız)' "
                "moduna geçilip ayarlar kaydedilsin mi?",
                parent=self,
            )
            if apply_tcp:
                self.mode_var.set(PRINT_MODE_TCP)
                self.ip_var.set(detected_ip)
                self.port_var.set("9100")
                self._on_mode_change()
                self._save_settings()
        elif rec_mode == PRINT_MODE_GDI and self.mode_var.get() != PRINT_MODE_GDI:
            apply_gdi = messagebox.askyesno(
                "Önerilen Modu Uygula",
                "MutfakPOS donmasını önlemek için 'Windows Sürücü / GDI Kısa Fiş "
                "(MutfakPOS Uyumlu)' moduna geçilip ayarlar kaydedilsin mi?",
                parent=self,
            )
            if apply_gdi:
                self.mode_var.set(PRINT_MODE_GDI)
                self._on_mode_change()
                self._save_settings()

    def _current_settings_dict(self) -> dict[str, object]:
        try:
            chars = max(24, min(64, int(self.chars_var.get())))
        except ValueError:
            chars = 32 if self.paper_var.get() == "58mm" else 42
        try:
            feed = max(1, min(4, int(self.feed_var.get())))
        except ValueError:
            feed = 4
        try:
            tcp_port = max(1, min(65535, int(self.port_var.get())))
        except ValueError:
            tcp_port = 9100
        mode = self.mode_var.get()
        if mode not in PRINT_MODES:
            mode = PRINT_MODE_RAW
        cut_cmd = self.cut_cmd_var.get()
        if cut_cmd not in ESC_POS_CUT_COMMANDS:
            cut_cmd = next(iter(ESC_POS_CUT_COMMANDS))
        return {
            "yazici_adi": self.printer_var.get().strip(),
            "yazdirma_modu": mode,
            "yazici_ip": self.ip_var.get().strip(),
            "yazici_port": tcp_port,
            "kagit_genisligi": self.paper_var.get(),
            "karakter_sayisi": chars,
            "kod_sayfasi": self.codepage_var.get(),
            "turkce_ascii_cevir": bool(self.ascii_var.get()),
            "otomatik_kesme": bool(self.autocut_var.get()),
            "kesme_komutu": cut_cmd,
            "son_reset_gonder": bool(self.trailing_reset_var.get()),
            "besleme_satiri": feed,
            "fis_basligi": self.header_var.get().strip() or "PİLİÇBOX",
            "fis_alt_bilgi": self.footer_var.get().strip(),
        }

    def _bind_live_preview(self) -> None:
        for var in (
            self.paper_var,
            self.chars_var,
            self.codepage_var,
            self.ascii_var,
            self.autocut_var,
            self.cut_cmd_var,
            self.trailing_reset_var,
            self.feed_var,
            self.header_var,
            self.footer_var,
        ):
            var.trace_add("write", lambda *_args: self._refresh_preview())

    def _get_preview_text(self) -> str:
        cfg = self._current_settings_dict()
        if self.order:
            return ReceiptEngine.format_receipt_text(self.order, cfg)
        return ReceiptEngine.format_test_receipt_text(cfg)

    def _refresh_preview(self) -> None:
        text = self._get_preview_text()
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", text)
        self.preview_text.configure(state="disabled")

    def _save_settings(self) -> dict[str, object]:
        cfg = self._current_settings_dict()
        self.settings.update(cfg)
        return cfg

    def _save_settings_with_notice(self) -> None:
        self._save_settings()
        messagebox.showinfo("Kaydedildi", "Yazıcı ve fiş ayarları kaydedildi.", parent=self)

    def _print_order(self) -> None:
        if not self.order:
            return
        cfg = self._save_settings()
        text = ReceiptEngine.format_receipt_text(self.order, cfg)
        oid = int(self.order["id"])
        job_name = f"PilicBox #{oid:04d}"
        _run_print_async(
            self,
            lambda: ReceiptEngine.print_receipt(text, cfg, job_name),
            "Yazdırıldı",
            f"#{oid:04d} numaralı fiş yazıcıya gönderildi.",
        )

    def _print_test(self) -> None:
        cfg = self._save_settings()
        text = ReceiptEngine.format_test_receipt_text(cfg)
        _run_print_async(
            self,
            lambda: ReceiptEngine.print_receipt(text, cfg, "PilicBox Test Fisi"),
            "Test Fişi",
            "Test fişi yazıcıya gönderildi.",
        )

    def _save_txt(self) -> None:
        default_name = (
            f"pilicbox_fis_{int(self.order['id']):04d}.txt"
            if self.order
            else "pilicbox_test_fisi.txt"
        )
        filepath = filedialog.asksaveasfilename(
            parent=self,
            title="Fişi TXT Olarak Kaydet",
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=[("Metin Dosyası", "*.txt"), ("Tüm Dosyalar", "*.*")],
        )
        if not filepath:
            return
        text = self._get_preview_text()
        Path(filepath).write_text(text + "\n", encoding="utf-8")
        messagebox.showinfo("Kaydedildi", f"Fiş kaydedildi:\n{filepath}", parent=self)


# ---------------------------------------------------------------------------
# Mutfak / Fırın Saatlik Üretim Planı Penceresi
# ---------------------------------------------------------------------------

class KitchenPlanDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        db: OrderDatabase,
        settings: SettingsManager,
        initial_date: str = "Tümü",
        on_change: Callable[[], None] | None = None,
        on_edit_order: Callable[[dict[str, object]], None] | None = None,
        on_order_deleted: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Mutfak / Fırın Saatlik Üretim Planı")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        self.scale = _fit_window_geometry(self, 1300, 760, 1040, 620)
        self.bind("<Escape>", lambda _e: self.destroy())

        self.db = db
        self.settings = settings
        self.on_change = on_change
        self.on_edit_order = on_edit_order
        self.on_order_deleted = on_order_deleted
        self.plan: dict[str, object] = {}
        self._slots_by_iid: dict[str, dict[str, object]] = {}
        self._selected_slot_id: str | None = None
        self._detail_orders_by_id: dict[int, dict[str, object]] = {}
        self._products_cache: list[dict[str, object]] = []
        self._refreshing = False

        all_orders = self.db.list_orders()
        all_dates = sorted(
            {str(o.get("teslim_tarihi", "")).strip() for o in all_orders if str(o.get("teslim_tarihi", "")).strip()},
            key=date_sort_key,
        )
        pending_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in all_orders
                if str(o.get("teslim_tarihi", "")).strip()
                and str(o.get("teslim_durumu", "Bekliyor")) != "Teslim Edildi"
            },
            key=date_sort_key,
        )
        if initial_date != "Tümü" and initial_date in all_dates:
            default_date = initial_date
        elif pending_dates:
            default_date = pending_dates[0]
        else:
            default_date = "Tümü"

        self.date_var = tk.StringVar(value=default_date)
        self.slot_var = tk.StringVar(value="60")
        self.only_pending_var = tk.BooleanVar(value=True)
        self._custom_notes_var = tk.StringVar(value="")
        self._slot_detail_title_var = tk.StringVar(value="SEÇİLİ SAAT DİLİMİ SİPARİŞLERİ & MUTFAK NOTLARI")
        self._slot_summary_var = tk.StringVar(value="İncelemek için üst tablodan bir saat dilimi seçin.")
        self._slot_notes_var = tk.StringVar(value="")
        self._slot_note_badge_var = tk.StringVar(value="")

        self._build_ui()
        self.date_var.trace_add("write", lambda *_a: self.refresh_plan())
        self.slot_var.trace_add("write", lambda *_a: self.refresh_plan())
        self.only_pending_var.trace_add("write", lambda *_a: self.refresh_plan())
        self.refresh_plan()

    def sc(self, px: int) -> int:
        return max(1, int(round(px * self.scale)))

    def _build_ui(self) -> None:
        # Üst koyu bordo başlık + altın çizgi
        topbar = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=6)
        topbar.pack(fill="x")
        tk.Label(
            topbar,
            text="◆  Mutfak / Fırın Saatlik Üretim Planı",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            topbar,
            text="Saat dilimine tıklayarak o saatteki siparişleri ve mutfak notlarını görün; çift tıklayarak hızlı işlem yapın",
            bg=COLORS["header_bg"],
            fg="#F3DCDF",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(1, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        # Alt sabit işlem çubuğu (her zaman görünür kalması için side="bottom")
        btn_bar = tk.Frame(self, bg=COLORS["surface_soft"], padx=14, pady=6)
        btn_bar.pack(side="bottom", fill="x")
        tk.Frame(self, bg=COLORS["border"], height=1).pack(side="bottom", fill="x")

        RoundedButton(
            btn_bar,
            text="▸ Mutfak Fişini Yazdır (RAW ESC/POS)",
            command=self._print_plan,
            variant="primary",
            padx=14,
            pady=5,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            btn_bar,
            text="↓ TXT Olarak Kaydet",
            command=self._save_txt,
            variant="secondary",
            padx=12,
            pady=5,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            btn_bar,
            text="◆ Yazıcı Ayarları",
            command=self._open_printer_settings,
            variant="gold",
            padx=12,
            pady=5,
            bg=COLORS["surface_soft"],
        ).pack(side="left")
        RoundedButton(
            btn_bar,
            text="Kapat",
            command=self.destroy,
            variant="secondary",
            padx=14,
            pady=5,
            bg=COLORS["surface_soft"],
        ).pack(side="right")

        # Kontroller kartı
        ctrl_wrap = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=0)
        ctrl_wrap.pack(fill="x", pady=(5, 4))
        ctrl_outer, ctrl = create_elevated_card(
            ctrl_wrap, bg=COLORS["card"], accent=COLORS["primary"], padx=12, pady=4
        )
        ctrl_outer.pack(fill="x")

        tk.Label(
            ctrl, text="Tarih:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=(0, 6))
        self.date_combo = ttk.Combobox(
            ctrl, textvariable=self.date_var, values=["Tümü"], state="readonly", width=13
        )
        self.date_combo.pack(side="left", padx=(0, 14))

        tk.Label(
            ctrl, text="Aralık:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=(0, 6))
        slot_wrap = tk.Frame(ctrl, bg=COLORS["card"])
        slot_wrap.pack(side="left", padx=(0, 14))
        self.slot_toggle = SegmentedToggle(
            slot_wrap,
            variable=self.slot_var,
            options=[("60 dk", "60"), ("30 dk", "30"), ("Tam Saat", "0")],
            active_bg=COLORS["primary"],
        )
        self.slot_toggle.pack(fill="x")

        tk.Checkbutton(
            ctrl,
            text="Sadece Bekleyen Siparişler",
            variable=self.only_pending_var,
            bg=COLORS["card"],
            activebackground=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        RoundedButton(
            ctrl,
            text="↺ Yenile",
            command=self.refresh_plan,
            variant="chip",
            padx=11,
            pady=3,
            font_size=8,
            bg=COLORS["card"],
        ).pack(side="right")

        # Genel Toplam Hap (Pill) Şeridi
        totals_wrap = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=0)
        totals_wrap.pack(fill="x", pady=(0, 4))
        totals_outer, self.totals_strip = create_elevated_card(
            totals_wrap, bg=COLORS["surface_soft"], accent=COLORS["gold"], padx=12, pady=4
        )
        totals_outer.pack(fill="x")

        # 2 Sütunlu Ana Gövde
        body = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=0)
        body.pack(fill="both", expand=True, pady=(0, 5))
        body.columnconfigure(0, weight=8, minsize=self.sc(660))
        body.columnconfigure(1, weight=4, minsize=self.sc(380))
        body.rowconfigure(0, weight=1)

        # Sol Kolon: Üstte Saatlik Özet Tablosu, Altta Seçili Dilim Siparişleri ve Mutfak Notları
        left_col = tk.Frame(body, bg=COLORS["bg"])
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_col.columnconfigure(0, weight=1)
        left_col.rowconfigure(0, weight=2)
        left_col.rowconfigure(1, weight=3)

        left_outer, left = create_elevated_card(left_col, bg=COLORS["card"], padx=10, pady=5)
        left_outer.grid(row=0, column=0, sticky="nsew")
        section_heading(left, "SAATLİK HAZIRLIK TABLOSU").pack(fill="x", pady=(0, 3))

        self._custom_lbl = tk.Label(
            left,
            textvariable=self._custom_notes_var,
            bg=COLORS["gold_light"],
            fg=COLORS["gold_text"],
            highlightbackground=COLORS["gold_border"],
            highlightthickness=1,
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            padx=8,
            pady=2,
        )

        self._tree_font = tkfont.Font(root=self, family="Segoe UI", size=9)
        style = ttk.Style(self)
        row_h = max(self.sc(24), self._tree_font.metrics("linespace") + self.sc(6))
        style.configure("Kitchen.Treeview", font=self._tree_font, rowheight=row_h)

        self._upper_tree_wrap = tk.Frame(left, bg=COLORS["card"])
        self._upper_tree_wrap.pack(fill="both", expand=True)
        cols = ("zaman", "siparis", "urunler", "not_sayisi", "adet")
        self.tree = ttk.Treeview(
            self._upper_tree_wrap,
            columns=cols,
            show="headings",
            style="Kitchen.Treeview",
            selectmode="browse",
            height=3,
        )
        specs = [
            ("zaman", "Saat Dilimi", 106, "center"),
            ("siparis", "Sipariş", 84, "center"),
            ("urunler", "Hazırlanacak Ürünler", 340, "w"),
            ("not_sayisi", "Not", 50, "center"),
            ("adet", "Adet", 54, "center"),
        ]
        for cid, heading, width, anchor in specs:
            self.tree.heading(cid, text=heading)
            self.tree.column(
                cid,
                width=self.sc(width),
                minwidth=self.sc(160 if cid == "urunler" else (48 if cid == "adet" else 42)),
                anchor=anchor,
                stretch=(cid == "urunler"),
            )
        self.tree.tag_configure("even", background="#FFFFFF", foreground=COLORS["text"])
        self.tree.tag_configure("odd", background=COLORS["surface_soft"], foreground=COLORS["text"])
        self.tree.tag_configure("has_note", background=COLORS["upcoming_bg"], foreground=COLORS["text"])
        self.tree.bind("<<TreeviewSelect>>", self._on_slot_selected)

        vsb = ttk.Scrollbar(self._upper_tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self._upper_tree_wrap.rowconfigure(0, weight=1)
        self._upper_tree_wrap.columnconfigure(0, weight=1)

        # Alt Sol Kart: Seçili Saat Dilimi Siparişleri ve Mutfak Notları
        detail_outer, detail_card = create_elevated_card(
            left_col, bg=COLORS["card"], accent=COLORS["gold"], padx=10, pady=5
        )
        detail_outer.grid(row=1, column=0, sticky="nsew", pady=(6, 0))

        # Alt işlem satırını önce side="bottom" pack et (asla kırpılmasın)
        detail_actions = tk.Frame(detail_card, bg=COLORS["card"], padx=0, pady=0)
        detail_actions.pack(side="bottom", fill="x", pady=(4, 0))
        tk.Label(
            detail_actions,
            text="Çift tık / sağ tık: Hızlı İşlem, Tahsilat ve Düzenleme",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
        ).pack(side="left")
        RoundedButton(
            detail_actions,
            text="▸ Hızlı İşlem",
            command=self._open_selected_order_quick_action,
            variant="primary",
            padx=12,
            pady=4,
            font_size=8,
            bg=COLORS["card"],
        ).pack(side="right")
        RoundedButton(
            detail_actions,
            text="✓ Teslim Durumu",
            command=self._toggle_selected_order_delivery,
            variant="success",
            padx=11,
            pady=4,
            font_size=8,
            bg=COLORS["card"],
        ).pack(side="right", padx=(0, 6))

        # Üst başlık satırı
        detail_hdr = tk.Frame(detail_card, bg=COLORS["card"])
        detail_hdr.pack(fill="x", pady=(0, 1))
        tk.Label(
            detail_hdr,
            textvariable=self._slot_detail_title_var,
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(side="left")
        self._slot_note_badge_lbl = tk.Label(
            detail_hdr,
            textvariable=self._slot_note_badge_var,
            bg=COLORS["upcoming_bg"],
            fg=COLORS["upcoming_fg"],
            highlightbackground=COLORS["upcoming_border"],
            highlightthickness=1,
            font=("Segoe UI", 8, "bold"),
            padx=7,
            pady=1,
        )
        tk.Frame(detail_card, bg=COLORS["border"], height=1).pack(fill="x", pady=(1, 3))

        # Seçili dilim tam ürün özeti (kesilmeden sarılır)
        self._slot_summary_lbl = tk.Label(
            detail_card,
            textvariable=self._slot_summary_var,
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=self.sc(640),
            padx=8,
            pady=3,
        )
        self._slot_summary_lbl.pack(fill="x", pady=(0, 3))
        self._slot_summary_lbl.bind(
            "<Configure>",
            lambda e: self._slot_summary_lbl.configure(wraplength=max(260, e.width - 18)),
        )

        # Özel mutfak notları vurgu şeridi (sadece notlu dilimde gösterilir)
        self._slot_notes_lbl = tk.Label(
            detail_card,
            textvariable=self._slot_notes_var,
            bg=COLORS["upcoming_bg"],
            fg=COLORS["upcoming_fg"],
            highlightbackground=COLORS["upcoming_border"],
            highlightthickness=1,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            justify="left",
            wraplength=self.sc(640),
            padx=8,
            pady=3,
        )
        self._slot_notes_lbl.bind(
            "<Configure>",
            lambda e: self._slot_notes_lbl.configure(wraplength=max(260, e.width - 18)),
        )

        # Seçili dilim sipariş tablosu
        self._detail_tree_font = tkfont.Font(root=self, family="Segoe UI", size=9)
        detail_row_h = max(self.sc(24), self._detail_tree_font.metrics("linespace") + self.sc(6))
        style.configure("KitchenDetail.Treeview", font=self._detail_tree_font, rowheight=detail_row_h)

        self._detail_tree_wrap = tk.Frame(detail_card, bg=COLORS["card"])
        self._detail_tree_wrap.pack(fill="both", expand=True)
        dcols = ("saat", "musteri", "sekil", "urunler", "not_bilgisi", "durum")
        self.detail_tree = ttk.Treeview(
            self._detail_tree_wrap,
            columns=dcols,
            show="headings",
            style="KitchenDetail.Treeview",
            selectmode="browse",
            height=4,
        )
        dspecs = [
            ("saat", "Saat", 48, "center", False),
            ("musteri", "Müşteri", 146, "w", False),
            ("sekil", "Teslim", 64, "center", False),
            ("urunler", "Ürünler", 200, "w", True),
            ("not_bilgisi", "Mutfak Notu", 160, "w", True),
            ("durum", "Durum", 78, "center", False),
        ]
        for cid, heading, width, anchor, stretch in dspecs:
            self.detail_tree.heading(cid, text=heading)
            min_w = 110 if cid == "urunler" else (100 if cid == "not_bilgisi" else (90 if cid == "musteri" else 42))
            self.detail_tree.column(
                cid,
                width=self.sc(width),
                minwidth=self.sc(min_w),
                anchor=anchor,
                stretch=stretch,
            )
        self.detail_tree.tag_configure("delivered", background=COLORS["paid_bg"], foreground=COLORS["paid_fg"])
        self.detail_tree.tag_configure("has_note", background=COLORS["upcoming_bg"], foreground=COLORS["upcoming_fg"])
        self.detail_tree.tag_configure("even", background="#FFFFFF", foreground=COLORS["text"])
        self.detail_tree.tag_configure("odd", background=COLORS["surface_soft"], foreground=COLORS["text"])
        self.detail_tree.bind("<Double-1>", lambda _e: self._open_selected_order_quick_action())
        self.detail_tree.bind("<Return>", lambda _e: self._open_selected_order_quick_action())
        self.detail_tree.bind("<Button-3>", self._on_detail_right_click)

        dvsb = ttk.Scrollbar(self._detail_tree_wrap, orient="vertical", command=self.detail_tree.yview)
        self.detail_tree.configure(yscrollcommand=dvsb.set)
        self.detail_tree.grid(row=0, column=0, sticky="nsew")
        dvsb.grid(row=0, column=1, sticky="ns")
        self._detail_tree_wrap.rowconfigure(0, weight=1)
        self._detail_tree_wrap.columnconfigure(0, weight=1)

        # Sağ: Canlı Mutfak Fişi Önizleme
        right_outer, right = create_elevated_card(body, bg=COLORS["card"], padx=10, pady=5)
        right_outer.grid(row=0, column=1, sticky="nsew")
        section_heading(right, "MUTFAK FİŞİ CANLI ÖNİZLEME").pack(fill="x", pady=(0, 4))

        p_wrap = tk.Frame(right, bg=COLORS["card"])
        p_wrap.pack(fill="both", expand=True)
        self.preview_text = tk.Text(
            p_wrap,
            font=("Consolas", 10) if sys.platform == "win32" else ("DejaVu Sans Mono", 9),
            bg="#FFFDF9",
            fg="#1A1716",
            wrap="none",
            relief="solid",
            bd=1,
            width=45,
            padx=8,
            pady=6,
        )
        pvsb = ttk.Scrollbar(p_wrap, orient="vertical", command=self.preview_text.yview)
        phsb = ttk.Scrollbar(p_wrap, orient="horizontal", command=self.preview_text.xview)
        self.preview_text.configure(yscrollcommand=pvsb.set, xscrollcommand=phsb.set)
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        pvsb.grid(row=0, column=1, sticky="ns")
        phsb.grid(row=1, column=0, sticky="ew")
        p_wrap.rowconfigure(0, weight=1)
        p_wrap.columnconfigure(0, weight=1)

    def refresh_plan(self) -> None:
        all_orders = self.db.list_orders()
        sorted_dates = sorted(
            {str(o.get("teslim_tarihi", "")).strip() for o in all_orders if str(o.get("teslim_tarihi", "")).strip()},
            key=date_sort_key,
        )
        valid_dates = ["Tümü", *sorted_dates]
        self.date_combo["values"] = valid_dates
        if self.date_var.get() not in valid_dates:
            self.date_var.set("Tümü")
            return

        target_date = self.date_var.get()
        only_pending = bool(self.only_pending_var.get())
        try:
            slot_minutes = int(self.slot_var.get() or "60")
        except ValueError:
            slot_minutes = 60

        self._products_cache = self.db.list_products()
        self.plan = build_hourly_production_plan(
            all_orders,
            target_date=target_date,
            only_pending=only_pending,
            products_cache=self._products_cache,
            slot_minutes=slot_minutes,
        )

        # Genel toplam haplarını yenile
        for child in self.totals_strip.winfo_children():
            child.destroy()

        total_orders = int(self.plan["total_orders"])  # type: ignore[arg-type]
        total_gel_al = int(self.plan["total_gel_al"])  # type: ignore[arg-type]
        total_paket = int(self.plan["total_paket"])  # type: ignore[arg-type]
        total_notes = int(self.plan.get("total_notes", 0) or 0)  # type: ignore[arg-type]
        summary_specs = [
            (f"Planlanan Sipariş: {total_orders}", COLORS["primary_light"], COLORS["primary"], COLORS["primary_border"]),
            (f"Gel-Al: {total_gel_al}  •  Paket: {total_paket}", COLORS["card"], COLORS["text"], COLORS["border"]),
        ]
        if total_notes > 0:
            summary_specs.append(
                (f"★ Mutfak Notlu: {total_notes}", COLORS["upcoming_bg"], COLORS["upcoming_fg"], COLORS["upcoming_border"])
            )
        for txt, bg_c, fg_c, bd_c in summary_specs:
            tk.Label(
                self.totals_strip,
                text=txt,
                bg=bg_c,
                fg=fg_c,
                highlightbackground=bd_c,
                highlightthickness=1,
                font=("Segoe UI", 8, "bold"),
                padx=9,
                pady=3,
            ).pack(side="left", padx=(0, 7))

        totals: list[tuple[str, int]] = list(self.plan["totals"])  # type: ignore[arg-type]
        for prod_name, qty in totals[:6]:
            tk.Label(
                self.totals_strip,
                text=f"{prod_name}: {qty} adet",
                bg=COLORS["gold_light"],
                fg=COLORS["gold_text"],
                highlightbackground=COLORS["gold_border"],
                highlightthickness=1,
                font=("Segoe UI", 8, "bold"),
                padx=9,
                pady=3,
            ).pack(side="left", padx=(0, 6))
        if len(totals) > 6:
            tk.Label(
                self.totals_strip,
                text=f"+{len(totals) - 6} ürün daha",
                bg=COLORS["surface_soft"],
                fg=COLORS["muted"],
                font=("Segoe UI", 8, "bold"),
            ).pack(side="left", padx=(2, 0))

        # Saatlik tabloyu doldur
        prev_slot_id = self._selected_slot_id
        self._refreshing = True
        try:
            self.tree.delete(*self.tree.get_children())
            self._slots_by_iid.clear()
            slots: list[dict[str, object]] = list(self.plan["slots"])  # type: ignore[arg-type]
            multi_date = len(list(self.plan["dates_included"])) > 1 or target_date == "Tümü"  # type: ignore[arg-type]
            self.tree.column("zaman", width=self.sc(148 if multi_date else 106))
            all_custom: list[str] = []
            for idx, slot in enumerate(slots):
                slot_id = str(slot.get("slot_id") or f"{slot['tarih']}|{slot['slot_label']}|{idx}")
                tarih = str(slot["tarih"])
                label = str(slot["slot_label"])
                zaman = f"{tarih}  {label}" if multi_date else label
                siparis_txt = f"{slot['order_count']} (G:{slot['gel_al_count']} P:{slot['paket_count']})"
                items: list[tuple[str, int]] = list(slot["items"])  # type: ignore[arg-type]
                urun_txt = ", ".join(f"{qty}× {name}" for name, qty in items) if items else "Özel satır"
                note_count = int(slot.get("note_count", 0) or 0)
                not_txt = f"★ {note_count}" if note_count > 0 else "—"
                adet_sum = sum(qty for _, qty in items)
                tag = "has_note" if note_count > 0 else ("even" if idx % 2 == 0 else "odd")
                self._slots_by_iid[slot_id] = slot
                self.tree.insert(
                    "",
                    "end",
                    iid=slot_id,
                    values=(zaman, siparis_txt, urun_txt, not_txt, adet_sum),
                    tags=(tag,),
                )
                all_custom.extend(list(slot["custom_lines"]))  # type: ignore[arg-type]

            if all_custom:
                shown = "  •  ".join(all_custom[:4])
                extra = f" (+{len(all_custom) - 4})" if len(all_custom) > 4 else ""
                self._custom_notes_var.set(f"Özel Satırlar: {shown}{extra}")
                self._custom_lbl.pack(side="bottom", fill="x", pady=(3, 0), before=self._upper_tree_wrap)
            else:
                self._custom_notes_var.set("")
                self._custom_lbl.pack_forget()

            # Önceki seçili slot varsa onu koru, yoksa ilk slotu otomatik seç
            if prev_slot_id and prev_slot_id in self._slots_by_iid:
                self._selected_slot_id = prev_slot_id
                self.tree.selection_set(prev_slot_id)
                self.tree.focus(prev_slot_id)
            elif self._slots_by_iid:
                first_id = next(iter(self._slots_by_iid.keys()))
                self._selected_slot_id = first_id
                self.tree.selection_set(first_id)
                self.tree.focus(first_id)
            else:
                self._selected_slot_id = None
        finally:
            self._refreshing = False

        self._render_selected_slot_details()

        # Canlı fiş önizlemesini yenile
        text = ReceiptEngine.format_kitchen_plan_receipt_text(
            self.plan, self.settings.data, include_notes=True
        )
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", text)
        self.preview_text.configure(state="disabled")

    def _on_slot_selected(self, _event: tk.Event | None = None) -> None:
        if self._refreshing:
            return
        sel = self.tree.selection()
        if not sel:
            self._selected_slot_id = None
        else:
            self._selected_slot_id = sel[0]
        self._render_selected_slot_details()

    def _render_selected_slot_details(self) -> None:
        self.detail_tree.delete(*self.detail_tree.get_children())
        self._detail_orders_by_id.clear()

        slot = self._slots_by_iid.get(self._selected_slot_id) if self._selected_slot_id else None
        if not slot:
            self._slot_detail_title_var.set("SEÇİLİ SAAT DİLİMİ SİPARİŞLERİ & MUTFAK NOTLARI")
            self._slot_note_badge_var.set("")
            self._slot_note_badge_lbl.pack_forget()
            self._slot_summary_var.set("Bu filtrede gösterilecek saat dilimi bulunamadı.")
            self._slot_notes_var.set("")
            self._slot_notes_lbl.pack_forget()
            return

        tarih = str(slot.get("tarih", ""))
        label = str(slot.get("slot_label", ""))
        ocnt = int(slot.get("order_count", 0) or 0)
        gcnt = int(slot.get("gel_al_count", 0) or 0)
        pcnt = int(slot.get("paket_count", 0) or 0)
        multi_date = len(list(self.plan.get("dates_included") or [])) > 1 or self.date_var.get() == "Tümü"  # type: ignore[arg-type]
        disp_label = f"{tarih}  {label}" if multi_date and tarih else label
        self._slot_detail_title_var.set(
            f"SEÇİLİ DİLİM: {disp_label}  •  {ocnt} Sipariş (G:{gcnt} • P:{pcnt})"
        )

        # Kesilmeden tam ürün özeti + bu dilimin özel satırları
        items: list[tuple[str, int]] = list(slot.get("items") or [])  # type: ignore[arg-type]
        custom_lines: list[str] = list(slot.get("custom_lines") or [])  # type: ignore[arg-type]
        summary_parts: list[str] = []
        if items:
            summary_parts.append("  •  ".join(f"{qty}× {name}" for name, qty in items))
        if custom_lines:
            summary_parts.append("Özel: " + "  |  ".join(custom_lines))
        self._slot_summary_var.set(
            "  —  ".join(summary_parts) if summary_parts else "Bu dilimde ürün detayı yok."
        )

        # Özel mutfak notları vurgu şeridi
        kitchen_notes: list[dict[str, object]] = list(slot.get("kitchen_notes") or [])  # type: ignore[arg-type]
        if kitchen_notes:
            self._slot_note_badge_var.set(f"★ {len(kitchen_notes)} Notlu")
            self._slot_note_badge_lbl.pack(side="right")
            note_chunks: list[str] = []
            for kn in kitchen_notes:
                nid = int(kn.get("order_id", 0) or 0)
                nm = str(kn.get("musteri_adi", "")).strip()
                saat = str(kn.get("teslim_saati", "")).strip()
                clean_note = " / ".join(
                    ln.strip() for ln in str(kn.get("note", "") or "").splitlines() if ln.strip()
                )
                note_chunks.append(f"#{nid:04d} {nm} ({saat}): {clean_note}")
            self._slot_notes_var.set(
                f"★ MUTFAK NOTLARI ({len(kitchen_notes)}):  " + "  |  ".join(note_chunks)
            )
            self._slot_notes_lbl.pack(fill="x", pady=(0, 5), before=self._detail_tree_wrap)
        else:
            self._slot_note_badge_var.set("")
            self._slot_note_badge_lbl.pack_forget()
            self._slot_notes_var.set("")
            self._slot_notes_lbl.pack_forget()

        # Sipariş satırları
        orders: list[dict[str, object]] = list(slot.get("orders") or [])  # type: ignore[arg-type]
        for idx, order in enumerate(orders):
            oid = int(order.get("id", 0) or 0)
            self._detail_orders_by_id[oid] = order
            saat = str(order.get("teslim_saati", "")).strip()
            musteri = f"#{oid:04d} {str(order.get('musteri_adi', '')).strip()}"
            sekil = str(order.get("teslim_sekli", "Gel-Al")).strip()
            urunler = format_order_items_compact(
                str(order.get("siparis_detayi", "")), self._products_cache
            )
            raw_note = str(order.get("not_bilgisi", "") or "").strip()
            clean_note = " / ".join(ln.strip() for ln in raw_note.splitlines() if ln.strip())
            not_disp = f"★ {clean_note}" if clean_note else "—"
            durum = str(order.get("teslim_durumu", "Bekliyor")).strip()
            if durum == "Teslim Edildi":
                tag = "delivered"
            elif clean_note:
                tag = "has_note"
            else:
                tag = "even" if idx % 2 == 0 else "odd"
            self.detail_tree.insert(
                "",
                "end",
                iid=str(oid),
                values=(saat, musteri, sekil, urunler, not_disp, durum),
                tags=(tag,),
            )

    def _get_selected_detail_order_id(self) -> int | None:
        sel = self.detail_tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    def _on_detail_right_click(self, event: tk.Event) -> None:
        row_id = self.detail_tree.identify_row(event.y)
        if not row_id:
            return
        self.detail_tree.selection_set(row_id)
        self.detail_tree.focus(row_id)
        self._open_selected_order_quick_action()

    def _open_selected_order_quick_action(self) -> None:
        oid = self._get_selected_detail_order_id()
        if oid is None:
            messagebox.showinfo("Bilgi", "Lütfen alt tablodan bir sipariş seçin.", parent=self)
            return
        fresh_order = self.db.get_order(oid)
        if not fresh_order:
            messagebox.showwarning("Bulunamadı", "Seçili sipariş artık mevcut değil.", parent=self)
            self.refresh_plan()
            return

        def _handle_change() -> None:
            if self.winfo_exists():
                self.refresh_plan()
            if callable(self.on_change):
                self.on_change()

        def _handle_edit_full(order_copy: dict[str, object]) -> None:
            if self.winfo_exists():
                self.destroy()
            if callable(self.on_edit_order):
                self.on_edit_order(order_copy)

        def _handle_deleted(deleted_oid: int) -> None:
            if callable(self.on_order_deleted):
                self.on_order_deleted(deleted_oid)

        dlg = OrderQuickActionDialog(
            self,
            self.db,
            fresh_order,
            on_change=_handle_change,
            on_edit_full=_handle_edit_full,
            on_deleted=_handle_deleted,
        )
        self.wait_window(dlg)
        if self.winfo_exists():
            try:
                self.grab_set()
            except tk.TclError:
                pass

    def _toggle_selected_order_delivery(self) -> None:
        oid = self._get_selected_detail_order_id()
        if oid is None:
            messagebox.showinfo("Bilgi", "Lütfen alt tablodan bir sipariş seçin.", parent=self)
            return
        order = self.db.get_order(oid)
        if not order:
            messagebox.showwarning("Bulunamadı", "Seçili sipariş artık mevcut değil.", parent=self)
            self.refresh_plan()
            return
        current = str(order.get("teslim_durumu", "Bekliyor"))
        new_status = "Teslim Edildi" if current != "Teslim Edildi" else "Bekliyor"
        if new_status == "Teslim Edildi":
            _, _, kalan = compute_order_financials(order)
            if kalan > 0:
                ok = messagebox.askyesno(
                    "Kalan Borç Hatırlatması",
                    f"#{oid:04d} ({order['musteri_adi']}) siparişinde "
                    f"{format_tr_amount(kalan, suffix='₺')} kalan borç bulunuyor.\n\n"
                    "Yine de 'Teslim Edildi' olarak işaretlensin mi?",
                    parent=self,
                )
                if not ok:
                    return
        self.db.set_delivery_status(oid, new_status)
        self.refresh_plan()
        if callable(self.on_change):
            self.on_change()

    def _print_plan(self) -> None:
        cfg = dict(self.settings.data)
        text = ReceiptEngine.format_kitchen_plan_receipt_text(
            self.plan, cfg, include_notes=True
        )
        _run_print_async(
            self,
            lambda: ReceiptEngine.print_receipt(text, cfg, "PilicBox Mutfak Plani"),
            "Yazdırıldı",
            "Mutfak hazırlık fişi yazıcıya gönderildi.",
        )

    def _save_txt(self) -> None:
        safe_date = self.date_var.get().replace(".", "-")
        default_name = f"pilicbox_mutfak_plani_{safe_date}.txt"
        filepath = filedialog.asksaveasfilename(
            parent=self,
            title="Mutfak Planını TXT Olarak Kaydet",
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=[("Metin Dosyası", "*.txt"), ("Tüm Dosyalar", "*.*")],
        )
        if not filepath:
            return
        text = self.preview_text.get("1.0", "end-1c")
        Path(filepath).write_text(text + "\n", encoding="utf-8")
        messagebox.showinfo("Kaydedildi", f"Mutfak planı kaydedildi:\n{filepath}", parent=self)

    def _open_printer_settings(self) -> None:
        dlg = ReceiptPreviewDialog(self, self.settings, order=None)
        self.wait_window(dlg)
        if self.winfo_exists():
            try:
                self.grab_set()
            except tk.TclError:
                pass
            self.refresh_plan()


# ---------------------------------------------------------------------------
# Kurye Paket Dağıtım Fişi Penceresi
# ---------------------------------------------------------------------------

class CourierDispatchDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        db: OrderDatabase,
        settings: SettingsManager,
        on_change=None,
        initial_date: str = "Tümü",
    ) -> None:
        super().__init__(parent)
        self.title("Kurye Paket Dağıtım Fişi")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        self.scale = _fit_window_geometry(self, 1200, 680, 960, 560)

        self.db = db
        self.settings = settings
        self.on_change = on_change
        self.courier_orders: list[dict[str, object]] = []
        self._orders_by_id: dict[int, dict[str, object]] = {}

        all_orders = self.db.list_orders()
        all_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in all_orders
                if str(o.get("teslim_sekli", "Gel-Al")) == "Paket"
                and str(o.get("teslim_tarihi", "")).strip()
            },
            key=date_sort_key,
        )
        pending_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in all_orders
                if str(o.get("teslim_sekli", "Gel-Al")) == "Paket"
                and str(o.get("teslim_durumu", "Bekliyor")) != "Teslim Edildi"
                and str(o.get("teslim_tarihi", "")).strip()
            },
            key=date_sort_key,
        )
        if initial_date != "Tümü" and initial_date in all_dates:
            default_date = initial_date
        elif pending_dates:
            default_date = pending_dates[0]
        else:
            default_date = "Tümü"

        self.date_var = tk.StringVar(value=default_date)
        self.only_pending_var = tk.BooleanVar(value=True)
        self._count_pill_var = tk.StringVar(value="Paket: 0")
        self._collect_pill_var = tk.StringVar(value="Tahsil Edilecek: 0,00 ₺")
        self._paid_pill_var = tk.StringVar(value="Ödenmiş: 0")

        self._build_ui()
        self.date_var.trace_add("write", lambda *_a: self.refresh_list())
        self.only_pending_var.trace_add("write", lambda *_a: self.refresh_list())
        self.refresh_list()

    def sc(self, px: int) -> int:
        return max(1, int(round(px * self.scale)))

    def _build_ui(self) -> None:
        topbar = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=12)
        topbar.pack(fill="x")
        tk.Label(
            topbar,
            text="▸  Kurye Paket Dağıtım Fişi",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            topbar,
            text="Bekleyen paket siparişleri adres, telefon, kalan tahsilat ve teslim saatine göre tek fişte yazdırın",
            bg=COLORS["header_bg"],
            fg="#F3DCDF",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        # Alt sabit işlem çubuğu (side="bottom")
        btn_bar = tk.Frame(self, bg=COLORS["surface_soft"], padx=14, pady=10)
        btn_bar.pack(side="bottom", fill="x")
        tk.Frame(self, bg=COLORS["border"], height=1).pack(side="bottom", fill="x")

        RoundedButton(
            btn_bar,
            text="▸ Kurye Fişini Yazdır (RAW ESC/POS)",
            command=self._print_dispatch,
            variant="primary",
            padx=14,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            btn_bar,
            text="✓ Seçiliyi Teslim Et",
            command=self.mark_selected_delivered,
            variant="success",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            btn_bar,
            text="↓ TXT Olarak Kaydet",
            command=self._save_txt,
            variant="secondary",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            btn_bar,
            text="◆ Yazıcı Ayarları",
            command=self._open_printer_settings,
            variant="gold",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left")
        RoundedButton(
            btn_bar,
            text="Kapat",
            command=self.destroy,
            variant="secondary",
            padx=14,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="right")

        # Kontroller & Canlı Özet Kartı
        ctrl_wrap = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=0)
        ctrl_wrap.pack(fill="x", pady=(10, 6))
        ctrl_outer, ctrl = create_elevated_card(
            ctrl_wrap, bg=COLORS["card"], accent=COLORS["primary"], padx=12, pady=8
        )
        ctrl_outer.pack(fill="x")

        tk.Label(
            ctrl, text="Tarih:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=(0, 6))
        self.date_combo = ttk.Combobox(
            ctrl, textvariable=self.date_var, values=["Tümü"], state="readonly", width=13
        )
        self.date_combo.pack(side="left", padx=(0, 14))

        tk.Checkbutton(
            ctrl,
            text="Sadece Bekleyen Paketler",
            variable=self.only_pending_var,
            bg=COLORS["card"],
            activebackground=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        pills = tk.Frame(ctrl, bg=COLORS["card"])
        pills.pack(side="right")
        tk.Label(
            pills,
            textvariable=self._count_pill_var,
            bg=COLORS["primary_light"],
            fg=COLORS["primary"],
            highlightbackground=COLORS["primary_border"],
            highlightthickness=1,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=3,
        ).pack(side="left", padx=(0, 6))
        tk.Label(
            pills,
            textvariable=self._collect_pill_var,
            bg=COLORS["gold_light"],
            fg=COLORS["gold_text"],
            highlightbackground=COLORS["gold_border"],
            highlightthickness=1,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=3,
        ).pack(side="left", padx=(0, 6))
        tk.Label(
            pills,
            textvariable=self._paid_pill_var,
            bg=COLORS["success_light"],
            fg=COLORS["success"],
            highlightbackground="#B7E1C4",
            highlightthickness=1,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=3,
        ).pack(side="left")

        # 2 Sütunlu Ana Gövde
        body = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=0)
        body.pack(fill="both", expand=True, pady=(0, 10))
        body.columnconfigure(0, weight=6)
        body.columnconfigure(1, weight=4, minsize=self.sc(430))
        body.rowconfigure(0, weight=1)

        left_outer, left = create_elevated_card(body, bg=COLORS["card"], padx=10, pady=8)
        left_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        section_heading(left, "KURYE DAĞITIM SIRASI  (çift tık: teslim et)").pack(fill="x", pady=(0, 6))

        self._tree_font = tkfont.Font(root=self, family="Segoe UI", size=9)
        style = ttk.Style(self)
        row_h = max(self.sc(34), self._tree_font.metrics("linespace") + self.sc(14))
        style.configure("Courier.Treeview", font=self._tree_font, rowheight=row_h)

        t_wrap = tk.Frame(left, bg=COLORS["card"])
        t_wrap.pack(fill="both", expand=True)
        cols = ("saat", "no", "musteri", "telefon", "adres", "kalan", "not")
        self.tree = ttk.Treeview(
            t_wrap, columns=cols, show="headings", style="Courier.Treeview", selectmode="browse"
        )
        specs = [
            ("saat", "Saat", 54, "center"),
            ("no", "No", 56, "center"),
            ("musteri", "Müşteri", 108, "w"),
            ("telefon", "Telefon", 115, "center"),
            ("adres", "Adres", 165, "w"),
            ("kalan", "Kalan (₺)", 82, "e"),
            ("not", "Not", 95, "w"),
        ]
        for cid, heading, width, anchor in specs:
            self.tree.heading(cid, text=heading)
            self.tree.column(
                cid,
                width=self.sc(width),
                minwidth=self.sc(48),
                anchor=anchor,
                stretch=(cid == "adres"),
            )
        self.tree.tag_configure("paid", background=COLORS["paid_bg"], foreground=COLORS["text"])
        self.tree.tag_configure("partial", background=COLORS["partial_bg"], foreground=COLORS["text"])
        self.tree.tag_configure("unpaid", background=COLORS["unpaid_bg"], foreground=COLORS["text"])
        self.tree.bind("<Double-1>", lambda _e: self.mark_selected_delivered())

        vsb = ttk.Scrollbar(t_wrap, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(t_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        t_wrap.rowconfigure(0, weight=1)
        t_wrap.columnconfigure(0, weight=1)

        right_outer, right = create_elevated_card(body, bg=COLORS["card"], padx=10, pady=8)
        right_outer.grid(row=0, column=1, sticky="nsew")
        section_heading(right, "KURYE FİŞİ CANLI ÖNİZLEME").pack(fill="x", pady=(0, 6))

        p_wrap = tk.Frame(right, bg=COLORS["card"])
        p_wrap.pack(fill="both", expand=True)
        self.preview_text = tk.Text(
            p_wrap,
            font=("Consolas", 10) if sys.platform == "win32" else ("DejaVu Sans Mono", 9),
            bg="#FFFDF9",
            fg="#1A1716",
            wrap="none",
            relief="solid",
            bd=1,
            width=48,
            padx=8,
            pady=8,
        )
        pvsb = ttk.Scrollbar(p_wrap, orient="vertical", command=self.preview_text.yview)
        phsb = ttk.Scrollbar(p_wrap, orient="horizontal", command=self.preview_text.xview)
        self.preview_text.configure(yscrollcommand=pvsb.set, xscrollcommand=phsb.set)
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        pvsb.grid(row=0, column=1, sticky="ns")
        phsb.grid(row=1, column=0, sticky="ew")
        p_wrap.rowconfigure(0, weight=1)
        p_wrap.columnconfigure(0, weight=1)

    def refresh_list(self) -> None:
        all_orders = self.db.list_orders()
        sorted_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in all_orders
                if str(o.get("teslim_sekli", "Gel-Al")) == "Paket"
                and str(o.get("teslim_tarihi", "")).strip()
            },
            key=date_sort_key,
        )
        valid_dates = ["Tümü", *sorted_dates]
        self.date_combo["values"] = valid_dates
        if self.date_var.get() not in valid_dates:
            self.date_var.set("Tümü")
            return

        target_date = self.date_var.get()
        only_pending = bool(self.only_pending_var.get())
        self.courier_orders = get_courier_orders(
            all_orders, target_date=target_date, only_pending=only_pending
        )
        self._orders_by_id = {int(o["id"]): o for o in self.courier_orders}

        self.tree.delete(*self.tree.get_children())
        total_collect = 0.0
        paid_cnt = 0
        for o in self.courier_orders:
            oid = int(o["id"])
            _, _, kalan = compute_order_financials(o)
            total_collect += kalan
            if kalan <= 0.0:
                paid_cnt += 1
            durum = str(o.get("ucret_durumu", "Alınmadı"))
            tag = "paid" if durum == "Alındı" else ("partial" if durum == "Bir kısmı alındı" else "unpaid")
            self.tree.insert(
                "",
                "end",
                iid=str(oid),
                values=(
                    o.get("teslim_saati", ""),
                    f"#{oid:04d}",
                    o.get("musteri_adi", ""),
                    o.get("telefon", ""),
                    o.get("adres", "") or "(Adres girilmemiş)",
                    format_tr_amount(kalan, suffix=""),
                    o.get("not_bilgisi", ""),
                ),
                tags=(tag,),
            )

        self._count_pill_var.set(f"Paket: {len(self.courier_orders)}")
        self._collect_pill_var.set(f"Tahsil Edilecek: {format_tr_amount(total_collect, suffix='₺')}")
        self._paid_pill_var.set(f"Ödenmiş: {paid_cnt}")

        text = ReceiptEngine.format_courier_dispatch_receipt_text(
            self.courier_orders, self.settings.data, target_date=target_date
        )
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", text)
        self.preview_text.configure(state="disabled")

    def mark_selected_delivered(self) -> None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Bilgi", "Lütfen teslim edilecek paket siparişi seçin.", parent=self)
            return
        oid = int(sel[0])
        order = self._orders_by_id.get(oid)
        if not order:
            return
        if str(order.get("teslim_durumu", "Bekliyor")) == "Teslim Edildi":
            messagebox.showinfo("Bilgi", f"#{oid:04d} zaten teslim edilmiş.", parent=self)
            return
        _, _, kalan = compute_order_financials(order)
        if kalan > 0.0:
            ok = messagebox.askyesno(
                "Kalan Borç Hatırlatması",
                f"#{oid:04d} ({order['musteri_adi']}) paketinde "
                f"{format_tr_amount(kalan, suffix='₺')} kalan tahsilat bulunuyor.\n\n"
                "Yine de 'Teslim Edildi' olarak işaretlensin mi?",
                parent=self,
            )
            if not ok:
                return
        self.db.set_delivery_status(oid, "Teslim Edildi")
        self.refresh_list()
        if callable(self.on_change):
            self.on_change()

    def _print_dispatch(self) -> None:
        cfg = dict(self.settings.data)
        text = ReceiptEngine.format_courier_dispatch_receipt_text(
            self.courier_orders, cfg, target_date=self.date_var.get()
        )
        _run_print_async(
            self,
            lambda: ReceiptEngine.print_receipt(text, cfg, "PilicBox Kurye Fisi"),
            "Yazdırıldı",
            "Kurye dağıtım fişi yazıcıya gönderildi.",
        )

    def _save_txt(self) -> None:
        safe_date = self.date_var.get().replace(".", "-")
        default_name = f"pilicbox_kurye_fisi_{safe_date}.txt"
        filepath = filedialog.asksaveasfilename(
            parent=self,
            title="Kurye Fişini TXT Olarak Kaydet",
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=[("Metin Dosyası", "*.txt"), ("Tüm Dosyalar", "*.*")],
        )
        if not filepath:
            return
        text = self.preview_text.get("1.0", "end-1c")
        Path(filepath).write_text(text + "\n", encoding="utf-8")
        messagebox.showinfo("Kaydedildi", f"Kurye fişi kaydedildi:\n{filepath}", parent=self)

    def _open_printer_settings(self) -> None:
        dlg = ReceiptPreviewDialog(self, self.settings, order=None)
        self.wait_window(dlg)
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.refresh_list()


# ---------------------------------------------------------------------------
# Sağ Tık Hızlı Sipariş İşlem ve Tahsilat Penceresi
# ---------------------------------------------------------------------------

class OrderQuickActionDialog(tk.Toplevel):
    """Tablo satırına sağ tıklandığında açılan hızlı işlem, tahsilat ve bitirme penceresi."""

    def __init__(
        self,
        parent: tk.Misc,
        db: OrderDatabase,
        order: dict[str, object],
        on_change: Callable[[], None] | None = None,
        on_edit_full: Callable[[dict[str, object]], None] | None = None,
        on_deleted: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.order = dict(order)
        self.order_id = int(order["id"])
        self.on_change = on_change
        self.on_edit_full = on_edit_full
        self.on_deleted = on_deleted

        self.toplam, self.alinan, self.kalan = compute_order_financials(self.order)
        self.ucret_durumu = str(self.order.get("ucret_durumu", "Alınmadı"))
        self.teslim_durumu = str(self.order.get("teslim_durumu", "Bekliyor"))
        self.prev_breakdown = compute_order_payment_breakdown(self.order)

        # İlk ödeme yöntemi (kısmi ödemede tek yöntem varsa düzeltmeye/belirtmeye açık)
        existing_method = str(self.order.get("odeme_yontemi", "") or "").strip()
        if len(self.prev_breakdown) == 1:
            init_m = next(iter(self.prev_breakdown.keys()))
        elif existing_method in PAYMENT_METHODS:
            init_m = existing_method
        else:
            init_m = "Nakit"

        self.initial_method_var = tk.StringVar(value=init_m)
        self.extra_amount_var = tk.StringVar(
            value=format_tr_amount(self.kalan, suffix="") if self.kalan > 0.0 else "0,00"
        )
        self.extra_method_var = tk.StringVar(value="Nakit")
        self.live_summary_lbl: tk.Label | None = None

        self.title(f"Sipariş İşlemleri — #{self.order_id:04d}")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        _fit_window_geometry(self, 720, 690, 640, 620)
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()
        if self.kalan > 0.0:
            self.extra_amount_var.trace_add("write", lambda *_a: self._refresh_live_summary())
            self.extra_method_var.trace_add("write", lambda *_a: self._refresh_live_summary())
            self.initial_method_var.trace_add("write", lambda *_a: self._refresh_live_summary())
            self._refresh_live_summary()

    def _build_ui(self) -> None:
        # 1) Üst başlık şeridi
        topbar = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=12)
        topbar.pack(fill="x")
        musteri = str(self.order.get("musteri_adi", "")).strip()
        tk.Label(
            topbar,
            text=f"▸  Sipariş İşlemleri — #{self.order_id:04d}  •  {musteri}",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tel = str(self.order.get("telefon", "")).strip() or "Telefon yok"
        tarih = str(self.order.get("teslim_tarihi", "")).strip()
        saat = str(self.order.get("teslim_saati", "")).strip()
        sekil = str(self.order.get("teslim_sekli", "Gel-Al")).strip()
        tk.Label(
            topbar,
            text=f"{tarih} {saat}  •  {sekil}  •  {tel}",
            bg=COLORS["header_bg"],
            fg="#F2D9DC",
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(2, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        # 2) Alt buton çubuğunu önce side="bottom" ile sabitle (asla kesilmesin)
        bar = tk.Frame(
            self,
            bg=COLORS["surface_soft"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        bar.pack(side="bottom", fill="x")

        RoundedButton(
            bar,
            text="✎ Siparişi Düzenle",
            command=self._edit_full,
            variant="secondary",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            bar,
            text="✕ Siparişi Sil",
            command=self._delete_order,
            variant="danger",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left")

        if self.kalan > 0.0:
            RoundedButton(
                bar,
                text="✓ Siparişi Bitir",
                command=self._finish_order,
                variant="success",
                padx=14,
                pady=7,
                bg=COLORS["surface_soft"],
            ).pack(side="right")
            RoundedButton(
                bar,
                text="✓ Kaydet",
                command=self._save_only,
                variant="primary",
                padx=14,
                pady=7,
                bg=COLORS["surface_soft"],
            ).pack(side="right", padx=(0, 6))
            RoundedButton(
                bar,
                text="Vazgeç",
                command=self.destroy,
                variant="secondary",
                padx=12,
                pady=7,
                bg=COLORS["surface_soft"],
            ).pack(side="right", padx=(0, 6))
        else:
            RoundedButton(
                bar,
                text="Kapat",
                command=self.destroy,
                variant="secondary",
                padx=14,
                pady=7,
                bg=COLORS["surface_soft"],
            ).pack(side="right")
            if self.teslim_durumu != "Teslim Edildi":
                RoundedButton(
                    bar,
                    text="✓ Siparişi Bitir",
                    command=self._finish_order,
                    variant="success",
                    padx=16,
                    pady=7,
                    bg=COLORS["surface_soft"],
                ).pack(side="right", padx=(0, 6))
            else:
                RoundedButton(
                    bar,
                    text="↺ Bekliyor Yap",
                    command=self._reopen_delivery,
                    variant="gold",
                    padx=14,
                    pady=7,
                    bg=COLORS["surface_soft"],
                ).pack(side="right", padx=(0, 6))

        # 3) Ana içerik alanı
        body = tk.Frame(self, bg=COLORS["bg"], padx=14, pady=10)
        body.pack(fill="both", expand=True)

        # Kart 1: Sipariş Özeti
        summary_outer, summary_card = create_elevated_card(
            body, bg=COLORS["card"], accent=COLORS["primary"], padx=14, pady=8
        )
        summary_outer.pack(fill="x", pady=(0, 8))

        pill_row = tk.Frame(summary_card, bg=COLORS["card"])
        pill_row.pack(fill="x", pady=(0, 5))

        def _pill(text: str, bg: str, fg: str, border: str) -> None:
            tk.Label(
                pill_row,
                text=text,
                bg=bg,
                fg=fg,
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=2,
                highlightbackground=border,
                highlightthickness=1,
            ).pack(side="left", padx=(0, 6))

        if self.teslim_durumu == "Teslim Edildi":
            _pill("✓ Teslim Edildi", COLORS["success_light"], COLORS["paid_fg"], "#B7DFC2")
        else:
            _pill("● Bekliyor", COLORS["gold_light"], COLORS["gold_text"], COLORS["gold_border"])

        if self.ucret_durumu == "Alındı":
            _pill("Ücret: Alındı", COLORS["paid_bg"], COLORS["paid_fg"], "#B7DFC2")
        elif self.ucret_durumu == "Bir kısmı alındı":
            _pill("Ücret: Bir kısmı alındı", COLORS["partial_bg"], COLORS["partial_fg"], "#F3C68F")
        else:
            _pill("Ücret: Alınmadı", COLORS["unpaid_bg"], COLORS["unpaid_fg"], COLORS["danger_border"])

        odeme_label = str(self.order.get("odeme_yontemi", "") or "").strip() or "Belirsiz"
        _pill(odeme_label, COLORS["primary_light"], COLORS["primary"], COLORS["primary_border"])
        _pill(sekil, COLORS["surface_soft"], COLORS["text"], COLORS["border"])

        detay_one = "  |  ".join(
            ln.strip() for ln in str(self.order.get("siparis_detayi", "")).splitlines() if ln.strip()
        )
        detay_lbl = tk.Label(
            summary_card,
            text=f"Sipariş: {detay_one}",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
            justify="left",
            anchor="w",
            wraplength=640,
        )
        detay_lbl.pack(fill="x", pady=(0, 3))
        detay_lbl.bind("<Configure>", lambda e: detay_lbl.configure(wraplength=max(320, e.width - 8)))

        meta_parts: list[str] = []
        if sekil == "Paket":
            bolge = str(self.order.get("kurye_bolgesi", "") or "").strip()
            k_ucret = float(self.order.get("kurye_ucreti", 0.0) or 0.0)
            if bolge:
                meta_parts.append(f"Bölge: {bolge} (+{format_tr_amount(k_ucret, suffix='₺')})")
            adres = str(self.order.get("adres", "") or "").strip()
            if adres:
                meta_parts.append(f"Adres: {adres}")
        not_txt = str(self.order.get("not_bilgisi", "") or "").strip()
        if not_txt:
            meta_parts.append(f"Not: {not_txt}")
        if meta_parts:
            meta_lbl = tk.Label(
                summary_card,
                text="  •  ".join(meta_parts),
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=("Segoe UI", 8),
                justify="left",
                anchor="w",
                wraplength=640,
            )
            meta_lbl.pack(fill="x", pady=(0, 5))
            meta_lbl.bind("<Configure>", lambda e: meta_lbl.configure(wraplength=max(320, e.width - 8)))

        # 3 sütunlu finansal özet
        fin_row = tk.Frame(
            summary_card,
            bg=COLORS["surface_soft"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=10,
            pady=5,
        )
        fin_row.pack(fill="x")
        for idx, (lbl_txt, val, fg_color) in enumerate(
            (
                ("TOPLAM TUTAR", self.toplam, COLORS["text"]),
                ("ALINAN", self.alinan, COLORS["paid_fg"]),
                ("KALAN", self.kalan, COLORS["unpaid_fg"] if self.kalan > 0 else COLORS["paid_fg"]),
            )
        ):
            fin_row.columnconfigure(idx, weight=1)
            cell = tk.Frame(fin_row, bg=COLORS["surface_soft"])
            cell.grid(row=0, column=idx, sticky="ew")
            tk.Label(
                cell, text=lbl_txt, bg=COLORS["surface_soft"], fg=COLORS["muted"], font=("Segoe UI", 7, "bold")
            ).pack(anchor="center")
            tk.Label(
                cell,
                text=format_tr_amount(val, suffix="₺"),
                bg=COLORS["surface_soft"],
                fg=fg_color,
                font=("Segoe UI", 12, "bold"),
            ).pack(anchor="center")

        # Kart 2: Ödeme & Tahsilat Paneli
        accent_color = COLORS["gold"] if self.kalan > 0.0 else COLORS["success"]
        pay_outer, pay_card = create_elevated_card(
            body, bg=COLORS["card"], accent=accent_color, padx=14, pady=10
        )
        pay_outer.pack(fill="both", expand=True)

        tk.Label(
            pay_card,
            text="ÖDEME VE TAHSİLAT",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        if self.kalan <= 0.0:
            # Ödeme tamamlanmış görünüm
            banner = tk.Frame(
                pay_card,
                bg=COLORS["success_light"],
                highlightbackground="#B7DFC2",
                highlightthickness=1,
                padx=14,
                pady=14,
            )
            banner.pack(fill="x", pady=(0, 8))
            tk.Label(
                banner,
                text=f"✓ Ödeme Tamamlandı — {format_tr_amount(self.toplam, suffix='₺')} ({odeme_label})",
                bg=COLORS["success_light"],
                fg=COLORS["paid_fg"],
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w")
            if len(self.prev_breakdown) > 1:
                parts = [f"{m}: {format_tr_amount(a, suffix='₺')}" for m, a in self.prev_breakdown.items()]
                tk.Label(
                    banner,
                    text="Ödeme Kırılımı: " + "  •  ".join(parts),
                    bg=COLORS["success_light"],
                    fg=COLORS["text"],
                    font=("Segoe UI", 9),
                ).pack(anchor="w", pady=(4, 0))

            helper_msg = (
                "Ödeme eksiksiz alınmış. Aşağıdan '✓ Siparişi Bitir' butonuna tıklayarak "
                "siparişi 'Teslim Edildi' olarak kapatabilirsiniz."
                if self.teslim_durumu != "Teslim Edildi"
                else "Bu sipariş hem ödenmiş hem de 'Teslim Edildi' olarak tamamlanmış. "
                "Gerekirse '↺ Bekliyor Yap' ile geri açabilir, düzenleyebilir veya silebilirsiniz."
            )
            helper_lbl = tk.Label(
                pay_card,
                text=helper_msg,
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=("Segoe UI", 9),
                justify="left",
                anchor="w",
                wraplength=620,
            )
            helper_lbl.pack(fill="x", pady=(4, 0))
            helper_lbl.bind("<Configure>", lambda e: helper_lbl.configure(wraplength=max(320, e.width - 8)))
            return

        # Kısmi ödemede önceden alınan kısmın yöntemini belirtme / doğrulama alanı
        if self.ucret_durumu == "Bir kısmı alındı" and self.alinan > 0.0:
            prev_box = tk.Frame(
                pay_card,
                bg=COLORS["gold_light"],
                highlightbackground=COLORS["gold_border"],
                highlightthickness=1,
                padx=10,
                pady=7,
            )
            prev_box.pack(fill="x", pady=(0, 8))
            tk.Label(
                prev_box,
                text=f"1) Önceden Alınan Kısım: {format_tr_amount(self.alinan, suffix='₺')}",
                bg=COLORS["gold_light"],
                fg=COLORS["gold_text"],
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w", pady=(0, 4))

            if len(self.prev_breakdown) <= 1:
                m_row = tk.Frame(prev_box, bg=COLORS["gold_light"])
                m_row.pack(fill="x")
                tk.Label(
                    m_row,
                    text="İlk Ödeme Yöntemi:",
                    bg=COLORS["gold_light"],
                    fg=COLORS["text"],
                    font=("Segoe UI", 9),
                ).pack(side="left", padx=(0, 10))
                init_toggle = SegmentedToggle(
                    m_row,
                    self.initial_method_var,
                    [(m, m) for m in PAYMENT_METHODS],
                    command=self._refresh_live_summary,
                    active_bg=COLORS["gold"],
                )
                init_toggle.pack(side="left", fill="x", expand=True)
            else:
                parts = [f"{m}: {format_tr_amount(a, suffix='₺')}" for m, a in self.prev_breakdown.items()]
                tk.Label(
                    prev_box,
                    text="Önceden Alınan Dağılım: " + "  •  ".join(parts),
                    bg=COLORS["gold_light"],
                    fg=COLORS["text"],
                    font=("Segoe UI", 9),
                ).pack(anchor="w")

        # Kalan tutarı tahsil etme (hem kısmi ödeme hem alınmadı için)
        collect_title = (
            "2) Kalan Tutarı Tahsil Et"
            if self.ucret_durumu == "Bir kısmı alındı"
            else "Ödeme Tahsilatı (Alınmadı)"
        )
        collect_box = tk.Frame(
            pay_card,
            bg=COLORS["surface_soft"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=10,
            pady=7,
        )
        collect_box.pack(fill="x", pady=(0, 8))
        tk.Label(
            collect_box,
            text=collect_title,
            bg=COLORS["surface_soft"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        amt_row = tk.Frame(collect_box, bg=COLORS["surface_soft"])
        amt_row.pack(fill="x", pady=(0, 8))
        tk.Label(
            amt_row,
            text="Alınan Kalan Tutar (₺):" if self.ucret_durumu == "Bir kısmı alındı" else "Alınan Tutar (₺):",
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 8))
        self.extra_entry = ttk.Entry(amt_row, textvariable=self.extra_amount_var, width=14, font=("Segoe UI", 10, "bold"))
        self.extra_entry.pack(side="left", padx=(0, 8))
        RoundedButton(
            amt_row,
            text="Tamamını Doldur",
            command=lambda: self.extra_amount_var.set(format_tr_amount(self.kalan, suffix="")),
            variant="chip",
            padx=10,
            pady=4,
            font_size=8,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 5))
        RoundedButton(
            amt_row,
            text="0 Yap",
            command=lambda: self.extra_amount_var.set("0,00"),
            variant="chip",
            padx=9,
            pady=4,
            font_size=8,
            bg=COLORS["surface_soft"],
        ).pack(side="left")

        method_row = tk.Frame(collect_box, bg=COLORS["surface_soft"])
        method_row.pack(fill="x")
        tk.Label(
            method_row,
            text="Kalan Ödeme Yöntemi:" if self.ucret_durumu == "Bir kısmı alındı" else "Ödeme Yöntemi:",
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 10))
        SegmentedToggle(
            method_row,
            self.extra_method_var,
            [(m, m) for m in PAYMENT_METHODS],
            command=self._refresh_live_summary,
            active_bg=COLORS["primary"],
        ).pack(side="left", fill="x", expand=True)

        # Canlı hesaplama özeti
        self.live_summary_lbl = tk.Label(
            pay_card,
            text="",
            bg=COLORS["success_light"],
            fg=COLORS["paid_fg"],
            font=("Segoe UI", 9, "bold"),
            justify="left",
            anchor="w",
            wraplength=600,
            padx=10,
            pady=8,
            highlightbackground="#B7DFC2",
            highlightthickness=1,
        )
        self.live_summary_lbl.pack(fill="x")
        self.live_summary_lbl.bind(
            "<Configure>",
            lambda e: self.live_summary_lbl.configure(wraplength=max(320, e.width - 20)) if self.live_summary_lbl else None,
        )

    def _parse_extra_amount(self) -> float:
        raw = self.extra_amount_var.get().strip()
        if not raw:
            return 0.0
        return parse_tr_amount(raw)

    def _initial_method_arg(self) -> str | None:
        if self.ucret_durumu == "Bir kısmı alındı" and self.alinan > 0.0 and len(self.prev_breakdown) <= 1:
            return self.initial_method_var.get()
        return None

    def _refresh_live_summary(self) -> None:
        if self.live_summary_lbl is None:
            return
        try:
            extra_amt = self._parse_extra_amount()
            updated = apply_quick_payment_update(
                self.order,
                extra_amount=extra_amt,
                extra_method=self.extra_method_var.get(),
                initial_method=self._initial_method_arg(),
                finish_order=False,
            )
        except ValueError as exc:
            self.live_summary_lbl.configure(
                text=f"! {exc}",
                bg=COLORS["danger_bg"],
                fg=COLORS["danger_fg"],
                highlightbackground=COLORS["danger_border"],
            )
            return

        _, new_alinan, new_kalan = compute_order_financials(updated)
        new_durum = str(updated["ucret_durumu"])
        new_yontem = str(updated["odeme_yontemi"] or "-")
        summary = (
            f"Yeni Toplam Alınan: {format_tr_amount(new_alinan, suffix='₺')}  •  "
            f"Yeni Kalan: {format_tr_amount(new_kalan, suffix='₺')}  •  "
            f"Ödeme: {new_yontem}  →  Durum: {new_durum}"
        )
        if new_kalan <= 0.0:
            self.live_summary_lbl.configure(
                text="✓ " + summary,
                bg=COLORS["success_light"],
                fg=COLORS["paid_fg"],
                highlightbackground="#B7DFC2",
            )
        else:
            self.live_summary_lbl.configure(
                text="● " + summary,
                bg=COLORS["partial_bg"],
                fg=COLORS["partial_fg"],
                highlightbackground="#F3C68F",
            )

    def _build_updated_order(self, finish_order: bool) -> dict[str, object] | None:
        if self.kalan <= 0.0:
            updated = dict(self.order)
            if finish_order:
                updated["teslim_durumu"] = "Teslim Edildi"
            return updated

        try:
            extra_amt = self._parse_extra_amount()
            return apply_quick_payment_update(
                self.order,
                extra_amount=extra_amt,
                extra_method=self.extra_method_var.get(),
                initial_method=self._initial_method_arg(),
                finish_order=finish_order,
            )
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Tutar / Ödeme", str(exc), parent=self)
            return None

    def _save_only(self) -> None:
        updated = self._build_updated_order(finish_order=False)
        if updated is None:
            return
        self.db.update_order(self.order_id, updated)
        if callable(self.on_change):
            self.on_change()
        self.destroy()

    def _finish_order(self) -> None:
        updated = self._build_updated_order(finish_order=True)
        if updated is None:
            return
        _, _, new_kalan = compute_order_financials(updated)
        if new_kalan > 0.0:
            ok = messagebox.askyesno(
                "Kalan Borç Hatırlatması",
                f"#{self.order_id:04d} ({self.order.get('musteri_adi', '')}) siparişinde hâlâ "
                f"{format_tr_amount(new_kalan, suffix='₺')} kalan tutar görünüyor.\n\n"
                "Yine de kaydedilip 'Teslim Edildi' olarak bitirilsin mi?",
                parent=self,
            )
            if not ok:
                return
        self.db.update_order(self.order_id, updated)
        if callable(self.on_change):
            self.on_change()
        self.destroy()

    def _reopen_delivery(self) -> None:
        self.db.set_delivery_status(self.order_id, "Bekliyor")
        if callable(self.on_change):
            self.on_change()
        self.destroy()

    def _edit_full(self) -> None:
        order_copy = dict(self.order)
        self.destroy()
        if callable(self.on_edit_full):
            self.on_edit_full(order_copy)

    def _delete_order(self) -> None:
        musteri = str(self.order.get("musteri_adi", "")).strip()
        if not messagebox.askyesno(
            "Silme Onayı",
            f"#{self.order_id:04d} — {musteri} siparişi kalıcı olarak silinsin mi?",
            parent=self,
        ):
            return
        self.db.delete_order(self.order_id)
        oid = self.order_id
        if callable(self.on_deleted):
            self.on_deleted(oid)
        if callable(self.on_change):
            self.on_change()
        self.destroy()


# ---------------------------------------------------------------------------
# Gün Sonu Kasa Kapanış Raporu (Z-Raporu) Penceresi
# ---------------------------------------------------------------------------

class EndOfDayReportDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        db: OrderDatabase,
        settings: SettingsManager,
        initial_date: str = "Tümü",
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Gün Sonu Kasa Kapanış Raporu (Z-Raporu)")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        self.scale = _fit_window_geometry(self, 1180, 700, 980, 580)
        self.bind("<Escape>", lambda _e: self.destroy())

        self.db = db
        self.settings = settings
        self.on_change = on_change
        self.report: dict[str, object] = {}

        all_orders = self.db.list_orders()
        all_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in all_orders
                if str(o.get("teslim_tarihi", "")).strip()
            },
            key=date_sort_key,
        )
        pending_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in all_orders
                if str(o.get("teslim_tarihi", "")).strip()
                and str(o.get("teslim_durumu", "Bekliyor")) != "Teslim Edildi"
            },
            key=date_sort_key,
        )
        if initial_date != "Tümü" and initial_date in all_dates:
            default_date = initial_date
        elif pending_dates:
            default_date = pending_dates[0]
        elif all_dates:
            default_date = all_dates[-1]
        else:
            default_date = "Tümü"

        self.date_var = tk.StringVar(value=default_date)
        self.scope_var = tk.StringVar(value="all")
        self.kpi_vars: dict[str, tk.StringVar] = {
            "sales": tk.StringVar(value="0,00 ₺"),
            "sales_sub": tk.StringVar(value="0 sipariş"),
            "collected": tk.StringVar(value="0,00 ₺"),
            "collected_sub": tk.StringVar(value="0 tam tahsil"),
            "remaining": tk.StringVar(value="0,00 ₺"),
            "remaining_sub": tk.StringVar(value="0 açık hesap"),
            "courier": tk.StringVar(value="0,00 ₺"),
            "courier_sub": tk.StringVar(value="0 paket"),
        }
        self.method_vars: dict[str, tk.StringVar] = {
            m: tk.StringVar(value="0,00 ₺") for m in PAYMENT_METHODS
        }
        self.delivery_summary_var = tk.StringVar(value="Teslim: 0  •  Bekleyen: 0")
        self.unassigned_var = tk.StringVar(value="")

        self._build_ui(all_dates)
        self.date_var.trace_add("write", lambda *_a: self.refresh_report())
        self.scope_var.trace_add("write", lambda *_a: self.refresh_report())
        self.refresh_report()

    def sc(self, px: int) -> int:
        return max(1, int(round(px * self.scale)))

    def _build_ui(self, initial_dates: list[str]) -> None:
        # 1) Üst başlık şeridi
        topbar = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=12)
        topbar.pack(fill="x")
        tk.Label(
            topbar,
            text="≡  Gün Sonu Kasa Kapanış Raporu (Z-Raporu)",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            topbar,
            text="Günlük ciro, Nakit / Kart / IBAN kasa kırılımı, ürün satışları ve açık hesap özeti",
            bg=COLORS["header_bg"],
            fg="#F2D9DC",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        # 2) Alt buton çubuğunu önce side="bottom" ile sabitle (asla kesilmesin)
        bar = tk.Frame(
            self,
            bg=COLORS["surface_soft"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=9,
        )
        bar.pack(side="bottom", fill="x")

        RoundedButton(
            bar,
            text="▸ Rapor Fişini Yazdır",
            command=self._print_report,
            variant="primary",
            padx=14,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            bar,
            text="↓ TXT Kaydet",
            command=self._save_txt,
            variant="secondary",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            bar,
            text="≡ Excel CSV",
            command=self._save_csv,
            variant="gold",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            bar,
            text="◆ Yazıcı Ayarları",
            command=self._open_printer_settings,
            variant="secondary",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left")
        RoundedButton(
            bar,
            text="Kapat",
            command=self.destroy,
            variant="secondary",
            padx=14,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="right")

        # 3) Filtre şeridi
        filter_bar = tk.Frame(
            self,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        filter_bar.pack(fill="x", padx=12, pady=(10, 0))

        tk.Label(
            filter_bar,
            text="Tarih:",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 6))
        self.date_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.date_var,
            values=["Tümü", *initial_dates],
            state="readonly",
            width=14,
        )
        self.date_combo.pack(side="left", padx=(0, 14))

        tk.Label(
            filter_bar,
            text="Kapsam:",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 6))
        scope_toggle = SegmentedToggle(
            filter_bar,
            self.scope_var,
            [("Tüm Siparişler", "all"), ("Sadece Teslim Edilenler", "delivered")],
            active_bg=COLORS["primary"],
        )
        scope_toggle.pack(side="left", padx=(0, 12))

        RoundedButton(
            filter_bar,
            text="↺ Yenile",
            command=self.refresh_report,
            variant="chip",
            padx=10,
            pady=4,
            font_size=8,
            bg=COLORS["card"],
        ).pack(side="right")

        # 4) Ana 2 sütunlu alan
        main = tk.Frame(self, bg=COLORS["bg"], padx=12, pady=10)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=6, minsize=self.sc(520))
        main.columnconfigure(1, weight=4, minsize=self.sc(430))
        main.rowconfigure(0, weight=1)

        # Sol sütun: KPI kartları + Kasa şeridi + 2 tablo
        left = tk.Frame(main, bg=COLORS["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        # 4 compact KPI kartı
        kpi_row = tk.Frame(left, bg=COLORS["bg"])
        kpi_row.pack(fill="x", pady=(0, 8))
        kpi_defs = [
            ("sales", "TOPLAM CİRO", COLORS["primary"]),
            ("collected", "TAHSİL EDİLEN", COLORS["paid_fg"]),
            ("remaining", "AÇIK KALAN", COLORS["unpaid_fg"]),
            ("courier", "KURYE ÜCRETİ", COLORS["gold_text"]),
        ]
        for idx, (key, title, accent) in enumerate(kpi_defs):
            kpi_row.columnconfigure(idx, weight=1, uniform="eod_kpi")
            pad_r = (0, 6) if idx < 3 else (0, 0)
            outer, card = create_elevated_card(
                kpi_row, bg=COLORS["card"], accent=accent, padx=10, pady=8
            )
            outer.grid(row=0, column=idx, sticky="nsew", padx=pad_r)
            tk.Label(
                card,
                text=title,
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=("Segoe UI", 7, "bold"),
            ).pack(anchor="w")
            tk.Label(
                card,
                textvariable=self.kpi_vars[key],
                bg=COLORS["card"],
                fg=accent,
                font=("Segoe UI", 12, "bold"),
            ).pack(anchor="w", pady=(2, 0))
            tk.Label(
                card,
                textvariable=self.kpi_vars[f"{key}_sub"],
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=("Segoe UI", 7),
            ).pack(anchor="w")

        # Kasa Ödeme Kırılım Şeridi
        strip = tk.Frame(
            left,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=10,
            pady=7,
        )
        strip.pack(fill="x", pady=(0, 8))
        tk.Label(
            strip,
            text="KASA KIRILIMI:",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left", padx=(0, 8))

        badge_styles = {
            "Nakit": (COLORS["paid_bg"], COLORS["paid_fg"], "#B7DFC2"),
            "Kart": (COLORS["gold_light"], COLORS["gold_text"], COLORS["gold_border"]),
            "IBAN": (COLORS["primary_light"], COLORS["primary"], COLORS["primary_border"]),
        }
        for m in PAYMENT_METHODS:
            bg_c, fg_c, bd_c = badge_styles[m]
            pill = tk.Frame(
                strip,
                bg=bg_c,
                highlightbackground=bd_c,
                highlightthickness=1,
                padx=8,
                pady=2,
            )
            pill.pack(side="left", padx=(0, 6))
            tk.Label(pill, text=f"{m}: ", bg=bg_c, fg=fg_c, font=("Segoe UI", 8, "bold")).pack(
                side="left"
            )
            tk.Label(
                pill, textvariable=self.method_vars[m], bg=bg_c, fg=fg_c, font=("Segoe UI", 8, "bold")
            ).pack(side="left")

        tk.Label(
            strip,
            textvariable=self.unassigned_var,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
        ).pack(side="left", padx=(4, 0))
        tk.Label(
            strip,
            textvariable=self.delivery_summary_var,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="right")

        # İki tablo alanı (eşit dikey paylaşım)
        tables_box = tk.Frame(left, bg=COLORS["bg"])
        tables_box.pack(fill="both", expand=True)
        tables_box.rowconfigure(0, weight=1)
        tables_box.rowconfigure(1, weight=1)
        tables_box.columnconfigure(0, weight=1)

        # Tablo 1: Ürün Satış Dağılımı
        prod_lf = tk.LabelFrame(
            tables_box,
            text=" Ürün Satış Dağılımı ",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=6,
        )
        prod_lf.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        prod_lf.rowconfigure(0, weight=1)
        prod_lf.columnconfigure(0, weight=1)

        self.product_tree = ttk.Treeview(
            prod_lf,
            columns=("urun", "adet", "tutar"),
            show="headings",
            selectmode="browse",
            height=5,
        )
        for cid, heading, width, anchor in (
            ("urun", "Ürün Adı", self.sc(320), "w"),
            ("adet", "Satılan Adet", self.sc(100), "center"),
            ("tutar", "Toplam Tutar (₺)", self.sc(140), "e"),
        ):
            self.product_tree.heading(cid, text=heading)
            self.product_tree.column(cid, width=width, minwidth=self.sc(70), anchor=anchor)
        self.product_tree.tag_configure("even", background="#FFFFFF", foreground=COLORS["text"])
        self.product_tree.tag_configure("odd", background=COLORS["surface_soft"], foreground=COLORS["text"])
        p_vsb = ttk.Scrollbar(prod_lf, orient="vertical", command=self.product_tree.yview)
        self.product_tree.configure(yscrollcommand=p_vsb.set)
        self.product_tree.grid(row=0, column=0, sticky="nsew")
        p_vsb.grid(row=0, column=1, sticky="ns")

        # Tablo 2: Açık Kalan Hesaplar
        unpaid_lf = tk.LabelFrame(
            tables_box,
            text=" Açık Kalan Hesaplar (Tahsil etmek için çift tıklayın) ",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=6,
        )
        unpaid_lf.grid(row=1, column=0, sticky="nsew")
        unpaid_lf.rowconfigure(0, weight=1)
        unpaid_lf.columnconfigure(0, weight=1)

        self.unpaid_tree = ttk.Treeview(
            unpaid_lf,
            columns=("id", "saat", "musteri", "durum", "alinan", "kalan"),
            show="headings",
            selectmode="browse",
            height=5,
        )
        for cid, heading, width, anchor in (
            ("id", "No", self.sc(58), "center"),
            ("saat", "Saat", self.sc(58), "center"),
            ("musteri", "Müşteri Adı", self.sc(165), "w"),
            ("durum", "Ücret Durumu", self.sc(110), "center"),
            ("alinan", "Alınan (₺)", self.sc(92), "e"),
            ("kalan", "Kalan (₺)", self.sc(92), "e"),
        ):
            self.unpaid_tree.heading(cid, text=heading)
            self.unpaid_tree.column(cid, width=width, minwidth=self.sc(48), anchor=anchor)
        self.unpaid_tree.tag_configure("partial", background=COLORS["partial_bg"], foreground=COLORS["text"])
        self.unpaid_tree.tag_configure("unpaid", background=COLORS["unpaid_bg"], foreground=COLORS["text"])
        self.unpaid_tree.bind("<Double-1>", lambda _e: self._open_selected_unpaid())
        u_vsb = ttk.Scrollbar(unpaid_lf, orient="vertical", command=self.unpaid_tree.yview)
        self.unpaid_tree.configure(yscrollcommand=u_vsb.set)
        self.unpaid_tree.grid(row=0, column=0, sticky="nsew")
        u_vsb.grid(row=0, column=1, sticky="ns")

        # Sağ sütun: Canlı Z-Raporu Fiş Önizleme
        right = tk.LabelFrame(
            main,
            text=" Canlı Z-Raporu Fiş Önizleme ",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 10, "bold"),
            padx=10,
            pady=8,
        )
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)

        mono_font = ("Consolas", 10) if sys.platform == "win32" else ("DejaVu Sans Mono", 9)
        self.preview_text = tk.Text(
            right,
            font=mono_font,
            bg="#FFFDF9",
            fg="#1E1B18",
            wrap="none",
            relief="solid",
            bd=1,
            padx=10,
            pady=10,
            width=48,
        )
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        r_vsb = ttk.Scrollbar(right, orient="vertical", command=self.preview_text.yview)
        r_hsb = ttk.Scrollbar(right, orient="horizontal", command=self.preview_text.xview)
        self.preview_text.configure(yscrollcommand=r_vsb.set, xscrollcommand=r_hsb.set)
        r_vsb.grid(row=0, column=1, sticky="ns")
        r_hsb.grid(row=1, column=0, sticky="ew")

    def refresh_report(self) -> None:
        orders = self.db.list_orders()
        products = self.db.list_products()

        all_dates = sorted(
            {
                str(o.get("teslim_tarihi", "")).strip()
                for o in orders
                if str(o.get("teslim_tarihi", "")).strip()
            },
            key=date_sort_key,
        )
        if hasattr(self, "date_combo"):
            self.date_combo["values"] = ["Tümü", *all_dates]

        target_date = self.date_var.get()
        if target_date != "Tümü" and target_date not in all_dates:
            target_date = "Tümü"

        only_delivered = self.scope_var.get() == "delivered"
        self.report = build_end_of_day_report(
            orders,
            target_date=target_date,
            products_cache=products,
            only_delivered=only_delivered,
        )

        # KPI güncelle
        self.kpi_vars["sales"].set(
            format_tr_amount(float(self.report["total_sales"]), suffix="₺")
        )
        self.kpi_vars["sales_sub"].set(
            f"{self.report['total_orders']} sipariş ({self.report['gel_al_count']} Gel-Al / {self.report['paket_count']} Paket)"
        )
        self.kpi_vars["collected"].set(
            format_tr_amount(float(self.report["total_collected"]), suffix="₺")
        )
        self.kpi_vars["collected_sub"].set(
            f"{self.report['paid_count']} tam • {self.report['partial_count']} kısmi"
        )
        self.kpi_vars["remaining"].set(
            format_tr_amount(float(self.report["total_remaining"]), suffix="₺")
        )
        self.kpi_vars["remaining_sub"].set(
            f"{len(self.report['unpaid_orders'])} açık hesap"
        )
        self.kpi_vars["courier"].set(
            format_tr_amount(float(self.report["courier_fee_total"]), suffix="₺")
        )
        self.kpi_vars["courier_sub"].set(f"{self.report['paket_count']} paket sipariş")

        method_totals = self.report.get("method_totals", {})
        if isinstance(method_totals, dict):
            for m in PAYMENT_METHODS:
                self.method_vars[m].set(
                    format_tr_amount(float(method_totals.get(m, 0.0) or 0.0), suffix="₺")
                )
        unassigned = float(self.report.get("unassigned_collected", 0.0) or 0.0)
        self.unassigned_var.set(
            f"Belirsiz: {format_tr_amount(unassigned, suffix='₺')}" if unassigned > 0.0 else ""
        )
        self.delivery_summary_var.set(
            f"Teslim: {self.report['delivered_count']}  •  Bekleyen: {self.report['pending_count']}"
        )

        # Ürün satış tablosu
        self.product_tree.delete(*self.product_tree.get_children())
        product_sales = self.report.get("product_sales", [])
        if isinstance(product_sales, list):
            for idx, item in enumerate(product_sales):
                tag = "even" if idx % 2 == 0 else "odd"
                self.product_tree.insert(
                    "",
                    "end",
                    values=(
                        str(item["name"]),
                        int(item["qty"]),
                        format_tr_amount(float(item["revenue"]), suffix=""),
                    ),
                    tags=(tag,),
                )

        # Açık kalan hesaplar tablosu
        self.unpaid_tree.delete(*self.unpaid_tree.get_children())
        unpaid_orders = self.report.get("unpaid_orders", [])
        if isinstance(unpaid_orders, list):
            for u in unpaid_orders:
                oid = int(u["id"])
                durum = str(u["ucret_durumu"])
                tag = "partial" if durum == "Bir kısmı alındı" else "unpaid"
                self.unpaid_tree.insert(
                    "",
                    "end",
                    iid=str(oid),
                    values=(
                        f"#{oid:04d}",
                        str(u["teslim_saati"]),
                        str(u["musteri_adi"]),
                        durum,
                        format_tr_amount(float(u["alinan"]), suffix=""),
                        format_tr_amount(float(u["kalan"]), suffix=""),
                    ),
                    tags=(tag,),
                )

        # Canlı Z-raporu fiş önizlemesi
        text = ReceiptEngine.format_end_of_day_receipt_text(self.report, self.settings.data)
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", text)
        self.preview_text.configure(state="disabled")

    def _open_selected_unpaid(self) -> None:
        sel = self.unpaid_tree.selection()
        if not sel:
            return
        oid = int(sel[0])
        order = self.db.get_order(oid)
        if not order:
            self.refresh_report()
            return

        def _after_change() -> None:
            self.refresh_report()
            if callable(self.on_change):
                self.on_change()

        dlg = OrderQuickActionDialog(
            self,
            self.db,
            order,
            on_change=_after_change,
        )
        self.wait_window(dlg)
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _print_report(self) -> None:
        cfg = dict(self.settings.data)
        text = ReceiptEngine.format_end_of_day_receipt_text(self.report, cfg)
        _run_print_async(
            self,
            lambda: ReceiptEngine.print_receipt(text, cfg, "PilicBox Gun Sonu Raporu"),
            "Yazdırıldı",
            "Gün sonu raporu fişi yazıcıya gönderildi.",
        )

    def _save_txt(self) -> None:
        safe_date = self.date_var.get().replace(".", "-")
        filepath = filedialog.asksaveasfilename(
            parent=self,
            title="Gün Sonu Raporunu TXT Olarak Kaydet",
            initialfile=f"pilicbox_gun_sonu_{safe_date}.txt",
            defaultextension=".txt",
            filetypes=[("Metin Dosyası", "*.txt"), ("Tüm Dosyalar", "*.*")],
        )
        if not filepath:
            return
        text = self.preview_text.get("1.0", "end-1c")
        Path(filepath).write_text(text + "\n", encoding="utf-8")
        messagebox.showinfo("Kaydedildi", f"Gün sonu raporu kaydedildi:\n{filepath}", parent=self)

    def _save_csv(self) -> None:
        safe_date = self.date_var.get().replace(".", "-")
        filepath = filedialog.asksaveasfilename(
            parent=self,
            title="Gün Sonu Raporunu Excel CSV Olarak Kaydet",
            initialfile=f"pilicbox_gun_sonu_{safe_date}.csv",
            defaultextension=".csv",
            filetypes=[("Excel CSV", "*.csv"), ("Tüm Dosyalar", "*.*")],
        )
        if not filepath:
            return
        try:
            export_end_of_day_csv(self.report, Path(filepath))
            messagebox.showinfo(
                "Kaydedildi",
                f"Excel uyumlu gün sonu CSV raporu kaydedildi:\n{filepath}",
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror("Aktarım Hatası", str(exc), parent=self)

    def _open_printer_settings(self) -> None:
        dlg = ReceiptPreviewDialog(self, self.settings, order=None)
        self.wait_window(dlg)
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.refresh_report()


# ---------------------------------------------------------------------------
# Uzaktan Güncelleme Merkezi Penceresi
# ---------------------------------------------------------------------------

class UpdateDialog(tk.Toplevel):
    """GitHub Releases veya HTTPS version.json kaynağından güvenli güncelleme penceresi."""

    def __init__(
        self,
        parent: tk.Misc,
        settings: SettingsManager,
        app_dir: Path,
        db: OrderDatabase,
        prefetched_manifest: dict[str, object] | None = None,
        on_restart_script: Callable[[], None] | None = None,
        on_launch_installer: Callable[[Path], None] | None = None,
        auto_check: bool = True,
    ) -> None:
        super().__init__(parent)
        self.title("Uzaktan Güncelleme Merkezi")
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        _fit_window_geometry(self, 700, 635, 620, 560)
        self.bind("<Escape>", lambda _e: self.destroy())

        self.settings = settings
        self.app_dir = app_dir
        self.db = db
        self.manifest: dict[str, object] | None = None
        self.on_restart_script = on_restart_script
        self.on_launch_installer = on_launch_installer
        self._busy = False

        saved_url = str(settings.get("guncelleme_url", "") or "").strip()
        self.url_var = tk.StringVar(value=saved_url or DEFAULT_UPDATE_MANIFEST_URL)
        self.auto_check_var = tk.BooleanVar(
            value=bool(settings.get("otomatik_guncelleme_kontrol", True))
        )
        self.splash_enabled_var = tk.BooleanVar(
            value=bool(settings.get("acilis_animasyonu", True))
        )
        self.splash_sound_var = tk.BooleanVar(
            value=bool(settings.get("acilis_sesi", True))
        )
        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_text_var = tk.StringVar(value="")

        self._build_ui()
        if prefetched_manifest is not None:
            self._show_manifest(prefetched_manifest)
        elif not self.url_var.get().strip():
            self._set_status(
                "● Güncelleme adresi henüz tanımlanmadı.\n"
                "GitHub Releases bağlantısı eklendiğinde buradan tek tıkla güncelleyebilirsiniz.",
                COLORS["gold_light"],
                COLORS["gold_text"],
                COLORS["gold_border"],
            )
            self._set_notes(
                [
                    "Uygulamanız internetsiz olarak sorunsuz çalışmaya devam eder.",
                    "Aşağıdaki 'Güncelleme Adresi (version.json)' alanına GitHub Releases "
                    "veya kendi HTTPS sitenizin version.json adresini kaydedebilirsiniz.",
                ]
            )
        elif auto_check:
            self._set_status(
                "↺ Güncellemeler kontrol ediliyor...",
                COLORS["surface_soft"],
                COLORS["text"],
                COLORS["border"],
            )
            self.after(150, self._check_now)

    def _build_ui(self) -> None:
        # 1) Üst başlık şeridi
        topbar = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=12)
        topbar.pack(fill="x")
        tk.Label(
            topbar,
            text="↺  Uzaktan Güncelleme Merkezi",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            topbar,
            text=f"Mevcut Sürüm: v{APP_VERSION}  •  HTTPS + SHA-256 korumalı  •  İnternetsiz çalışma korunur",
            bg=COLORS["header_bg"],
            fg="#F2D9DC",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 0))
        tk.Frame(self, bg=COLORS["gold"], height=3).pack(fill="x")

        # 2) Alt buton çubuğu (önce side="bottom" ile sabitle)
        bar = tk.Frame(
            self,
            bg=COLORS["surface_soft"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=9,
        )
        bar.pack(side="bottom", fill="x")

        self.check_btn = RoundedButton(
            bar,
            text="↺ Şimdi Kontrol Et",
            command=self._check_now,
            variant="secondary",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        )
        self.check_btn.pack(side="left", padx=(0, 6))
        RoundedButton(
            bar,
            text="✓ Ayarı Kaydet",
            command=self._save_prefs_with_notice,
            variant="secondary",
            padx=12,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="left")

        RoundedButton(
            bar,
            text="Kapat",
            command=self.destroy,
            variant="secondary",
            padx=14,
            pady=7,
            bg=COLORS["surface_soft"],
        ).pack(side="right")
        self.apply_btn = RoundedButton(
            bar,
            text="↓ İndir ve Güncelle",
            command=self._apply_update,
            variant="success",
            padx=14,
            pady=7,
            state="disabled",
            bg=COLORS["surface_soft"],
        )
        self.apply_btn.pack(side="right", padx=(0, 6))

        # 3) Ana gövde
        body = tk.Frame(self, bg=COLORS["bg"], padx=14, pady=12)
        body.pack(fill="both", expand=True)

        # Kart 1: Sürüm durumu ve yenilikler
        status_outer, status_card = create_elevated_card(
            body, bg=COLORS["card"], accent=COLORS["primary"], padx=14, pady=12
        )
        status_outer.pack(fill="both", expand=True, pady=(0, 10))

        tk.Label(
            status_card,
            text="SÜRÜM DURUMU VE YENİLİKLER",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        self.status_lbl = tk.Label(
            status_card,
            text=f"Mevcut sürüm: v{APP_VERSION}",
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
            justify="left",
            anchor="w",
            wraplength=600,
            padx=10,
            pady=8,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self.status_lbl.pack(fill="x", pady=(0, 8))
        self.status_lbl.bind(
            "<Configure>",
            lambda e: self.status_lbl.configure(wraplength=max(320, e.width - 20)),
        )

        notes_wrap = tk.Frame(status_card, bg=COLORS["card"])
        notes_wrap.pack(fill="both", expand=True, pady=(0, 8))
        notes_wrap.rowconfigure(0, weight=1)
        notes_wrap.columnconfigure(0, weight=1)

        self.notes_text = tk.Text(
            notes_wrap,
            height=7,
            wrap="word",
            bg="#FFFDF9",
            fg=COLORS["text"],
            font=("Segoe UI", 9),
            relief="solid",
            bd=1,
            padx=10,
            pady=8,
            state="disabled",
        )
        self.notes_text.grid(row=0, column=0, sticky="nsew")
        n_vsb = ttk.Scrollbar(notes_wrap, orient="vertical", command=self.notes_text.yview)
        n_vsb.grid(row=0, column=1, sticky="ns")
        self.notes_text.configure(yscrollcommand=n_vsb.set)

        self.progress_bar = ttk.Progressbar(
            status_card, variable=self.progress_var, mode="determinate", maximum=100
        )
        self.progress_bar.pack(fill="x", pady=(0, 3))
        tk.Label(
            status_card,
            textvariable=self.progress_text_var,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w")

        # Kart 2: Uygulama ve güncelleme kaynağı ayarları
        cfg_outer, cfg_card = create_elevated_card(
            body, bg=COLORS["card"], accent=COLORS["gold"], padx=14, pady=10
        )
        cfg_outer.pack(fill="x")

        tk.Label(
            cfg_card,
            text="UYGULAMA VE GÜNCELLEME AYARLARI",
            bg=COLORS["card"],
            fg=COLORS["gold_text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        tk.Label(
            cfg_card,
            text="Güncelleme Adresi (version.json):",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", pady=(0, 2))
        ttk.Entry(cfg_card, textvariable=self.url_var).pack(fill="x", pady=(0, 6))

        ttk.Checkbutton(
            cfg_card,
            text="Açılışta yeni sürümü arka planda kontrol et (internet varsa, sessiz)",
            variable=self.auto_check_var,
        ).pack(anchor="w", pady=(0, 6))

        splash_row = tk.Frame(cfg_card, bg=COLORS["card"])
        splash_row.pack(fill="x")
        ttk.Checkbutton(
            splash_row,
            text="Açılış animasyonunu göster",
            variable=self.splash_enabled_var,
        ).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(
            splash_row,
            text="Sesli",
            variable=self.splash_sound_var,
        ).pack(side="left")
        RoundedButton(
            splash_row,
            text="▸ Önizle",
            command=self._preview_splash,
            variant="outline",
            padx=10,
            pady=4,
            bg=COLORS["card"],
        ).pack(side="right")

    def _preview_splash(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass
        dlg = SplashScreen(
            self,
            app_dir=self.app_dir,
            play_sound=bool(self.splash_sound_var.get()),
            on_complete=lambda: None,
        )
        try:
            dlg.grab_set()
        except tk.TclError:
            pass
        self.wait_window(dlg)
        try:
            if self.winfo_exists():
                self.grab_set()
        except tk.TclError:
            pass

    def _set_status(self, text: str, bg: str, fg: str, border: str) -> None:
        self.status_lbl.configure(text=text, bg=bg, fg=fg, highlightbackground=border)

    def _set_notes(self, lines: list[str]) -> None:
        self.notes_text.configure(state="normal")
        self.notes_text.delete("1.0", "end")
        if lines:
            self.notes_text.insert("1.0", "\n".join(f"• {ln}" for ln in lines))
        else:
            self.notes_text.insert("1.0", "Sürüm notu belirtilmemiş.")
        self.notes_text.configure(state="disabled")

    def _save_prefs(self) -> str:
        raw_url = self.url_var.get().strip()
        if raw_url:
            UpdateManager.validate_url(raw_url)
        self.settings.update(
            {
                "guncelleme_url": raw_url,
                "otomatik_guncelleme_kontrol": bool(self.auto_check_var.get()),
                "acilis_animasyonu": bool(self.splash_enabled_var.get()),
                "acilis_sesi": bool(self.splash_sound_var.get()),
            }
        )
        return raw_url or DEFAULT_UPDATE_MANIFEST_URL

    def _save_prefs_with_notice(self) -> None:
        try:
            self._save_prefs()
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Adres", str(exc), parent=self)
            return
        messagebox.showinfo("Kaydedildi", "Güncelleme ayarları kaydedildi.", parent=self)

    def _show_manifest(self, manifest: dict[str, object]) -> None:
        self.manifest = manifest
        remote_ver = str(manifest.get("version", ""))
        released_at = str(manifest.get("released_at", "") or "")
        notes = list(manifest.get("notes", []) or [])
        has_update = bool(manifest.get("has_update", False))
        apply_mode = str(manifest.get("apply_mode", "") or "")

        if has_update:
            mode_label = (
                "Hızlı Kod Güncellemesi (~320 KB, otomatik yeniden başlatma)"
                if apply_mode == "script"
                else "Tam Kurulum Paketi (PilicBox_Kurulum.exe)"
            )
            date_part = f"  •  Tarih: {released_at}" if released_at else ""
            self._set_status(
                f"✓ Yeni sürüm hazır: v{APP_VERSION}  →  v{remote_ver}{date_part}\n"
                f"Yöntem: {mode_label}",
                COLORS["success_light"],
                COLORS["paid_fg"],
                "#B7DFC2",
            )
            self.apply_btn.configure(state="normal")
        else:
            date_part = f" ({released_at})" if released_at else ""
            self._set_status(
                f"✓ Uygulamanız güncel — Mevcut sürüm v{APP_VERSION} (yayındaki son sürüm: v{remote_ver}{date_part}).",
                COLORS["surface_soft"],
                COLORS["paid_fg"],
                COLORS["border"],
            )
            self.apply_btn.configure(state="disabled")

        self._set_notes([str(n) for n in notes])

    def _check_now(self) -> None:
        if self._busy:
            return
        url = self.url_var.get().strip() or DEFAULT_UPDATE_MANIFEST_URL
        if not url:
            self._set_status(
                "● Güncelleme adresi henüz tanımlanmadı.\n"
                "Lütfen önce bir HTTPS version.json adresi girin.",
                COLORS["gold_light"],
                COLORS["gold_text"],
                COLORS["gold_border"],
            )
            return
        try:
            UpdateManager.validate_url(url)
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Adres", str(exc), parent=self)
            return

        self._busy = True
        self.check_btn.configure(state="disabled")
        self.apply_btn.configure(state="disabled")
        self.progress_var.set(0.0)
        self.progress_text_var.set("Sunucuyla bağlantı kuruluyor...")
        self._set_status(
            "↺ Yeni sürüm kontrol ediliyor...",
            COLORS["surface_soft"],
            COLORS["text"],
            COLORS["border"],
        )

        state: dict[str, object] = {"done": False, "manifest": None, "error": None}

        def _worker() -> None:
            try:
                state["manifest"] = UpdateManager.fetch_manifest(url, current_version=APP_VERSION)
            except Exception as exc:
                state["error"] = exc
            finally:
                state["done"] = True

        threading.Thread(target=_worker, daemon=True).start()

        def _poll() -> None:
            if not self.winfo_exists():
                return
            if not state["done"]:
                self.after(60, _poll)
                return
            self._busy = False
            self.check_btn.configure(state="normal")
            self.progress_text_var.set("")
            err = state["error"]
            if err is not None:
                self._set_status(
                    f"! Güncelleme kontrolü yapılamadı (çevrimdışı olabilirsiniz):\n{err}",
                    COLORS["danger_bg"],
                    COLORS["danger_fg"],
                    COLORS["danger_border"],
                )
                return
            manifest = state["manifest"]
            if isinstance(manifest, dict):
                self._show_manifest(manifest)

        self.after(60, _poll)

    def _apply_update(self) -> None:
        if self._busy or not self.manifest or not bool(self.manifest.get("has_update")):
            return
        remote_ver = str(self.manifest.get("version", ""))
        apply_mode = str(self.manifest.get("apply_mode", ""))
        if apply_mode == "script":
            prompt_msg = (
                f"v{remote_ver} sürümü indirilecek, SHA-256 doğrulamasından geçirilecek ve "
                "önce otomatik veritabanı yedeği alındıktan sonra uygulama yeniden başlatılacaktır.\n\n"
                "Şimdi güncellensin mi?"
            )
        else:
            prompt_msg = (
                f"v{remote_ver} kurulum paketi indirilecek, SHA-256 doğrulamasından geçirilecek ve "
                "önce otomatik veritabanı yedeği alındıktan sonra kurulum başlatılacaktır.\n\n"
                "Şimdi indirilsin mi?"
            )
        if not messagebox.askyesno("Güncellemeyi Onayla", prompt_msg, parent=self):
            return

        try:
            self.db.create_backup(max_backups=MAX_BACKUPS)
        except Exception as exc:
            messagebox.showerror(
                "Yedekleme Hatası",
                f"Güncelleme öncesi otomatik veritabanı yedeği alınamadı:\n{exc}",
                parent=self,
            )
            return

        self._busy = True
        self.check_btn.configure(state="disabled")
        self.apply_btn.configure(state="disabled")
        self.progress_var.set(0.0)
        self.progress_text_var.set("İndirme başlatılıyor...")

        state: dict[str, object] = {
            "done": False,
            "error": None,
            "pct": 0.0,
            "label": "İndiriliyor...",
            "installer_path": None,
        }
        manifest_copy = dict(self.manifest)

        def _on_progress(downloaded: int, total: int) -> None:
            if total > 0:
                pct = min(100.0, (downloaded / total) * 100.0)
                state["pct"] = pct
                state["label"] = f"İndiriliyor: %{pct:.0f} ({downloaded // 1024} / {total // 1024} KB)"
            else:
                state["label"] = f"İndiriliyor: {downloaded // 1024} KB"

        def _worker() -> None:
            try:
                if apply_mode == "script":
                    UpdateManager.apply_script_update(
                        manifest_copy,
                        self.app_dir,
                        db=None,
                        progress_cb=_on_progress,
                    )
                else:
                    path = UpdateManager.download_installer_update(
                        manifest_copy,
                        db=None,
                        progress_cb=_on_progress,
                    )
                    state["installer_path"] = path
                state["pct"] = 100.0
                state["label"] = "SHA-256 doğrulandı."
            except Exception as exc:
                state["error"] = exc
            finally:
                state["done"] = True

        threading.Thread(target=_worker, daemon=True).start()

        def _poll() -> None:
            if not self.winfo_exists():
                return
            self.progress_var.set(float(state["pct"]))
            self.progress_text_var.set(str(state["label"]))
            if not state["done"]:
                self.after(60, _poll)
                return

            self._busy = False
            self.check_btn.configure(state="normal")
            err = state["error"]
            if err is not None:
                self.apply_btn.configure(state="normal")
                self._set_status(
                    f"! Güncelleme tamamlanamadı:\n{err}",
                    COLORS["danger_bg"],
                    COLORS["danger_fg"],
                    COLORS["danger_border"],
                )
                messagebox.showerror("Güncelleme Hatası", str(err), parent=self)
                return

            if apply_mode == "script":
                messagebox.showinfo(
                    "Güncelleme Hazır",
                    f"v{remote_ver} başarıyla kuruldu ve veritabanı yedeği alındı.\n"
                    "Uygulama şimdi yeniden başlatılacak.",
                    parent=self,
                )
                self.destroy()
                if callable(self.on_restart_script):
                    self.on_restart_script()
            else:
                installer_path = state["installer_path"]
                messagebox.showinfo(
                    "Kurulum Paketi Hazır",
                    f"v{remote_ver} kurulum dosyası doğrulandı ve veritabanı yedeği alındı.\n"
                    "Kurulum sihirbazı şimdi açılacak.",
                    parent=self,
                )
                self.destroy()
                if isinstance(installer_path, Path) and callable(self.on_launch_installer):
                    self.on_launch_installer(installer_path)

        self.after(60, _poll)


# ---------------------------------------------------------------------------
# Ana Uygulama Penceresi
# ---------------------------------------------------------------------------

class PilicBoxApp:
    def __init__(self, root: tk.Tk, app_dir: Path | None = None) -> None:
        self.root = root
        self.app_dir = app_dir or get_app_dir()
        self.db_path = self.app_dir / DB_FILENAME
        self.settings_path = self.app_dir / SETTINGS_FILENAME
        self.backup_dir = self.app_dir / BACKUP_DIRNAME

        self.settings = SettingsManager(self.settings_path)
        self.db = OrderDatabase(self.db_path, self.backup_dir)

        self.editing_order_id: int | None = None
        self.product_counts: dict[int, int] = {}
        self.product_badge_labels: dict[int, tk.Label] = {}
        self.products_cache: list[dict[str, object]] = []
        self._orders_by_id: dict[int, dict[str, object]] = {}
        self._updating_payment_ui = False
        self._updating_delivery_ui = False
        self._applied_paket_fee: float = 0.0
        self._editing_payment_snapshot: tuple[float, str, str, float, str] | None = None
        self._now_provider = datetime.now
        self._urgency_after_id: str | None = None
        self._urgency_by_id: dict[int, str] = {}
        self._update_after_id: str | None = None
        self._prefetched_update: dict[str, object] | None = None
        self.scale = _get_dpi_scale(self.root)

        # Form değişkenleri
        self.form_title_var = tk.StringVar(value="Yeni Sipariş")
        self.musteri_var = tk.StringVar()
        self.telefon_var = tk.StringVar()
        self.teslim_sekli_var = tk.StringVar(value="Gel-Al")
        self.kurye_bolgesi_var = tk.StringVar(
            value=format_courier_zone_option(DEFAULT_COURIER_ZONE, PAKET_SERVIS_UCRETI)
        )
        self.paket_fee_banner_var = tk.StringVar(value="")
        self.adres_var = tk.StringVar()
        self.tarih_var = tk.StringVar(value=DEFAULT_DELIVERY_DATE)
        self.saat_var = tk.StringVar(value=DEFAULT_DELIVERY_TIME)
        self.toplam_var = tk.StringVar(value="0,00")
        self.ucret_durumu_var = tk.StringVar(value="Alınmadı")
        self.odeme_yontemi_var = tk.StringVar(value="")
        self.alinan_var = tk.StringVar(value="0,00")
        self.kalan_label_var = tk.StringVar(value="Kalan: 0,00 ₺")
        self.teslim_durumu_var = tk.StringVar(value="Bekliyor")

        # Filtre değişkenleri
        self.search_var = tk.StringVar()
        self.filter_ucret_var = tk.StringVar(value="Tümü")
        self.filter_odeme_var = tk.StringVar(value="Tümü")
        self.filter_teslim_sekli_var = tk.StringVar(value="Tümü")
        self.filter_teslim_durumu_var = tk.StringVar(value="Tümü")
        self.filter_tarih_var = tk.StringVar(value="Tümü")
        self.filter_aciliyet_var = tk.StringVar(value="Tümü")
        self.filter_count_var = tk.StringVar(value="Gösterilen: 0 / 0")
        self.next_delivery_var = tk.StringVar(value="")

        # KPI değişkenleri
        self.kpi_vars: dict[str, tk.StringVar] = {
            "total": tk.StringVar(value="0"),
            "paid": tk.StringVar(value="0"),
            "partial": tk.StringVar(value="0"),
            "unpaid": tk.StringVar(value="0"),
            "collected": tk.StringVar(value="0,00 ₺"),
            "remaining": tk.StringVar(value="0,00 ₺"),
        }
        self.method_vars: dict[str, tk.StringVar] = {
            "Nakit": tk.StringVar(value="0,00 ₺"),
            "Kart": tk.StringVar(value="0,00 ₺"),
            "IBAN": tk.StringVar(value="0,00 ₺"),
        }

        self._configure_root()
        self._configure_styles()
        self._build_layout()
        self._bind_events()

        self.rebuild_product_cards()
        self._sync_delivery_type_ui()
        self._sync_payment_ui()
        self.refresh_orders()
        self._schedule_urgency_refresh()
        self._schedule_silent_update_check()
        self.root.after_idle(lambda: self.form_canvas.yview_moveto(0.0))

    def sc(self, px: int) -> int:
        return max(1, int(round(px * self.scale)))

    @property
    def _paket_fee_applied(self) -> bool:
        return self._applied_paket_fee > 0.0

    @_paket_fee_applied.setter
    def _paket_fee_applied(self, value: bool) -> None:
        if not value:
            self._applied_paket_fee = 0.0
        elif self._applied_paket_fee <= 0.0:
            self._applied_paket_fee = self._current_selected_courier_zone_and_fee()[1]

    def _configure_root(self) -> None:
        self.root.title(f"{APP_TITLE} v{APP_VERSION}")
        self.root.configure(bg=COLORS["bg"])
        if sys.platform == "win32":
            ico_path = self.app_dir / "pilicbox.ico"
            if ico_path.exists():
                try:
                    self.root.iconbitmap(str(ico_path))
                except Exception:
                    pass
        self.scale = _fit_window_geometry(self.root, 1420, 840, 960, 600, center=True)
        if sys.platform == "win32":
            try:
                self.root.state("zoomed")
            except tk.TclError:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self._body_font = tkfont.Font(root=self.root, family="Segoe UI", size=9)
        self._body_bold_font = tkfont.Font(root=self.root, family="Segoe UI", size=9, weight="bold")
        self._head_font = tkfont.Font(root=self.root, family="Segoe UI", size=9, weight="bold")
        body_font = self._body_font
        head_font = self._head_font
        row_h = max(self.sc(32), body_font.metrics("linespace") + self.sc(12))

        style.configure(".", font=body_font, background=COLORS["bg"], foreground=COLORS["text"])
        style.configure(
            "Primary.TButton",
            background=COLORS["primary"],
            foreground="#FFFFFF",
            font=head_font,
            padding=(self.sc(10), self.sc(6)),
            borderwidth=0,
        )
        style.map(
            "Primary.TButton",
            background=[("active", COLORS["primary_dark"]), ("pressed", COLORS["primary_dark"])],
            foreground=[("active", "#FFFFFF")],
        )
        style.configure(
            "Header.TButton",
            background="#FFFFFF",
            foreground=COLORS["primary"],
            font=head_font,
            padding=(self.sc(10), self.sc(5)),
            borderwidth=0,
        )
        style.map(
            "Header.TButton",
            background=[("active", COLORS["primary_light"])],
            foreground=[("active", COLORS["primary_dark"])],
        )
        style.configure(
            "Treeview",
            background="#FFFFFF",
            fieldbackground="#FFFFFF",
            foreground=COLORS["text"],
            rowheight=row_h,
            font=body_font,
        )
        style.configure(
            "Treeview.Heading",
            background=COLORS["primary"],
            foreground="#FFFFFF",
            font=head_font,
            padding=(self.sc(6), self.sc(6)),
            relief="flat",
        )
        style.map(
            "Treeview.Heading",
            background=[("active", COLORS["primary_dark"])],
        )
        style.map(
            "Treeview",
            background=[("selected", COLORS["select_bg"])],
            foreground=[("selected", COLORS["select_fg"])],
        )

    def _build_layout(self) -> None:
        # 1) Üst Başlık Çubuğu (derin bordo + 3px altın vurgu şeridi)
        header = tk.Frame(self.root, bg=COLORS["header_bg"], padx=16, pady=10)
        header.pack(fill="x")

        brand = tk.Frame(header, bg=COLORS["header_bg"])
        brand.pack(side="left")

        self._brand_photo = None
        brand_png = self.app_dir / "pilicbox_brand.png"
        if brand_png.exists():
            try:
                self._brand_photo = tk.PhotoImage(file=str(brand_png))
                tk.Label(
                    brand, image=self._brand_photo, bg=COLORS["header_bg"], bd=0
                ).pack(side="left", padx=(0, 12))
            except Exception:
                self._brand_photo = None

        tk.Label(
            brand,
            text="Piliçbox Rezervasyon Portalı",
            bg=COLORS["header_bg"],
            fg="#FFFFFF",
            font=("Segoe UI", 16, "bold"),
        ).pack(side="left")

        h_btns = tk.Frame(header, bg=COLORS["header_bg"])
        h_btns.pack(side="right")
        RoundedButton(
            h_btns,
            text="◆ Mutfak Planı",
            command=self.open_kitchen_plan,
            variant="gold",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            h_btns,
            text="▸ Kurye Fişi",
            command=self.open_courier_dispatch,
            variant="header",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            h_btns,
            text="≡ Gün Sonu",
            command=self.open_end_of_day_report,
            variant="header",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            h_btns,
            text="◆ Yazıcı",
            command=self.open_printer_settings,
            variant="header",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            h_btns,
            text="↓ Yedek Al",
            command=self.manual_backup,
            variant="header",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            h_btns,
            text="≡ Excel CSV",
            command=self.export_csv_dialog,
            variant="header",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        ).pack(side="left", padx=(0, 6))
        self.update_header_btn = RoundedButton(
            h_btns,
            text="↺ Güncelle",
            command=self.open_update_dialog,
            variant="header",
            padx=10,
            pady=6,
            bg=COLORS["header_bg"],
        )
        self.update_header_btn.pack(side="left")

        tk.Frame(self.root, bg=COLORS["gold"], height=3).pack(fill="x")

        # 2) Yükseltilmiş KPI Kartları
        kpi_wrap = tk.Frame(self.root, bg=COLORS["bg"])
        kpi_wrap.pack(fill="x", padx=12, pady=(10, 4))
        kpi_defs = [
            ("total", "Toplam Sipariş", "kayıtlı sipariş", COLORS["primary"]),
            ("paid", "Ücreti Alındı", "tam tahsil", COLORS["paid_fg"]),
            ("partial", "Kısmi Ödeme", "kalan takipli", COLORS["partial_fg"]),
            ("unpaid", "Alınmadı", "ödeme bekliyor", COLORS["unpaid_fg"]),
            ("collected", "Tahsil Edilen (₺)", "kasa girişi", COLORS["paid_fg"]),
            ("remaining", "Beklenen Kalan (₺)", "tahsil edilecek", COLORS["gold"]),
        ]
        for col, (key, title, sub, accent) in enumerate(kpi_defs):
            kpi_wrap.columnconfigure(col, weight=1, uniform="kpi")
            card_outer, card = create_elevated_card(
                kpi_wrap, bg=COLORS["card"], accent=accent, padx=12, pady=7
            )
            card_outer.grid(row=0, column=col, sticky="ew", padx=4)
            tk.Label(
                card,
                text=title,
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=("Segoe UI", 8, "bold"),
            ).pack(anchor="w")
            tk.Label(
                card,
                textvariable=self.kpi_vars[key],
                bg=COLORS["card"],
                fg=COLORS["primary"] if key == "remaining" else accent,
                font=("Segoe UI", 16, "bold"),
            ).pack(anchor="w", pady=(1, 0))
            tk.Label(
                card,
                text=sub,
                bg=COLORS["card"],
                fg="#92857F",
                font=("Segoe UI", 8),
            ).pack(anchor="w")

        # 3) Ödeme Yöntemi Kırılımı Şeridi (pill rozetli)
        strip_outer, strip = create_elevated_card(
            self.root, bg=COLORS["card"], padx=12, pady=5
        )
        strip_outer.pack(fill="x", padx=16, pady=(3, 8))
        tk.Label(
            strip,
            text="TAHSİLAT KIRILIMI",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left", padx=(0, 12))

        method_colors = {
            "Nakit": (COLORS["success_light"], COLORS["success"]),
            "Kart": (COLORS["gold_light"], COLORS["gold_text"]),
            "IBAN": (COLORS["primary_light"], COLORS["primary"]),
        }
        for method in PAYMENT_METHODS:
            pbg, pfg = method_colors.get(method, (COLORS["surface_soft"], COLORS["primary"]))
            pill = tk.Frame(
                strip,
                bg=pbg,
                highlightbackground=COLORS["border"],
                highlightthickness=1,
                padx=8,
                pady=2,
            )
            pill.pack(side="left", padx=(0, 8))
            tk.Label(
                pill, text=f"{method}:", bg=pbg, fg=COLORS["text"], font=("Segoe UI", 9, "bold")
            ).pack(side="left")
            tk.Label(
                pill,
                textvariable=self.method_vars[method],
                bg=pbg,
                fg=pfg,
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left", padx=(5, 0))

        tk.Frame(strip, bg=COLORS["border"], width=1, height=20).pack(side="left", padx=(4, 12))

        self.overdue_pill_btn = RoundedButton(
            strip,
            text="Geciken: 0",
            command=lambda: self.toggle_urgency_filter("Geciken"),
            variant="secondary",
            padx=9,
            pady=2,
            font_size=8,
            bg=COLORS["card"],
        )
        self.overdue_pill_btn.pack(side="left", padx=(0, 6))

        self.upcoming_pill_btn = RoundedButton(
            strip,
            text="Yaklaşan: 0",
            command=lambda: self.toggle_urgency_filter("Yaklaşan"),
            variant="secondary",
            padx=9,
            pady=2,
            font_size=8,
            bg=COLORS["card"],
        )
        self.upcoming_pill_btn.pack(side="left", padx=(0, 10))

        self.next_delivery_lbl = tk.Label(
            strip,
            textvariable=self.next_delivery_var,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        )
        self.next_delivery_lbl.pack(side="left")

        count_pill = tk.Frame(
            strip,
            bg=COLORS["surface_soft"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=9,
            pady=2,
        )
        count_pill.pack(side="right")
        tk.Label(
            count_pill,
            textvariable=self.filter_count_var,
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            font=("Segoe UI", 8, "bold"),
        ).pack()

        # 4) Ana Yatay Panel (Sol: Form | Sağ: Liste + Seçili Sipariş Özeti)
        paned = ttk.PanedWindow(self.root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self._build_form_panel(paned)
        self._build_list_panel(paned)

    def _build_form_panel(self, paned: ttk.PanedWindow) -> None:
        form_w = min(self.sc(435), max(self.sc(365), int(self.root.winfo_screenwidth() * 0.31)))
        self.form_outer = tk.Frame(
            paned,
            bg=COLORS["shadow"],
            width=form_w,
        )
        self.form_outer.pack_propagate(False)
        paned.add(self.form_outer, weight=0)

        outer = tk.Frame(
            self.form_outer,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        outer.pack(fill="both", expand=True, padx=(0, 1), pady=(0, 2))

        # Sabit başlık (yeni siparişte bordo ton, düzenlemede sıcak altın ton)
        self.form_head_frame = tk.Frame(outer, bg=COLORS["primary_light"], padx=12, pady=8)
        self.form_head_frame.pack(fill="x")
        self.form_title_lbl = tk.Label(
            self.form_head_frame,
            textvariable=self.form_title_var,
            bg=COLORS["primary_light"],
            fg=COLORS["primary"],
            font=("Segoe UI", 11, "bold"),
        )
        self.form_title_lbl.pack(side="left")
        self.form_hint_lbl = tk.Label(
            self.form_head_frame,
            text="Ctrl+P: Fiş  •  Del: Sil",
            bg=COLORS["primary_light"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
        )
        self.form_hint_lbl.pack(side="right")

        # Sabit alt buton çubuğu (kaydırılsa bile hep görünür)
        f_foot = tk.Frame(outer, bg=COLORS["surface_soft"], padx=12, pady=9, bd=0)
        f_foot.pack(side="bottom", fill="x")
        tk.Frame(outer, bg=COLORS["border"], height=1).pack(side="bottom", fill="x")

        self.save_btn = RoundedButton(
            f_foot,
            text="✓ Siparişi Kaydet",
            command=self.save_order,
            variant="primary",
            padx=14,
            pady=8,
            bg=COLORS["surface_soft"],
        )
        self.save_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        RoundedButton(
            f_foot,
            text="↺ Temizle",
            command=self.clear_form,
            variant="secondary",
            padx=12,
            pady=8,
            bg=COLORS["surface_soft"],
        ).pack(side="right")

        # Kaydırılabilir form alanı
        canvas_wrap = tk.Frame(outer, bg=COLORS["card"])
        canvas_wrap.pack(fill="both", expand=True)

        self.form_canvas = tk.Canvas(
            canvas_wrap, bg=COLORS["card"], highlightthickness=0, bd=0
        )
        vsb = ttk.Scrollbar(canvas_wrap, orient="vertical", command=self.form_canvas.yview)
        self.form_inner = tk.Frame(self.form_canvas, bg=COLORS["card"], padx=12, pady=4)

        self.form_window_id = self.form_canvas.create_window(
            (0, 0), window=self.form_inner, anchor="nw"
        )
        self.form_canvas.configure(yscrollcommand=vsb.set)
        self.form_canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.form_inner.bind(
            "<Configure>",
            lambda _e: self.form_canvas.configure(scrollregion=self.form_canvas.bbox("all")),
        )
        self.form_canvas.bind(
            "<Configure>",
            lambda e: self.form_canvas.itemconfigure(self.form_window_id, width=e.width),
        )

        p = self.form_inner

        # Bölüm 1: Müşteri Bilgileri
        section_heading(p, "MÜŞTERİ BİLGİLERİ")
        tk.Label(p, text="Müşteri Adı *", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.musteri_entry = ttk.Entry(p, textvariable=self.musteri_var)
        self.musteri_entry.pack(fill="x", pady=(1, 4))

        tk.Label(p, text="Telefon (opsiyonel)", bg=COLORS["card"], fg=COLORS["muted"]).pack(anchor="w")
        ttk.Entry(p, textvariable=self.telefon_var).pack(fill="x", pady=(1, 2))

        # Bölüm 2: Hızlı Ürün Seçimi (tıklanabilir kartlar, - / + butonu yok)
        section_heading(
            p,
            "HIZLI ÜRÜN SEÇİMİ",
            right_widget_factory=lambda row: RoundedButton(
                row,
                text="✎ Ürünleri Düzenle",
                command=self.open_product_manager,
                variant="chip",
                padx=9,
                pady=2,
                radius=6,
                font_size=8,
                bg=COLORS["card"],
            ).pack(side="right"),
        )
        tk.Label(
            p,
            text="Sol tık: +1 adet   •   Sağ tık: −1 adet",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(0, 2))

        self.products_frame = tk.Frame(p, bg=COLORS["card"])
        self.products_frame.pack(fill="x", pady=(0, 4))

        # Sipariş Detayı
        tk.Label(p, text="Sipariş Detayı *", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.detay_text = tk.Text(
            p,
            height=3,
            font=("Segoe UI", 9),
            bg="#FFFDF9",
            fg=COLORS["text"],
            relief="solid",
            bd=1,
            highlightthickness=0,
            wrap="word",
        )
        self.detay_text.pack(fill="x", pady=(1, 2))

        # Bölüm 3: Teslimat & Zaman
        section_heading(p, "TESLİMAT & ZAMAN")
        self.delivery_type_frame = tk.Frame(p, bg=COLORS["card"])
        self.delivery_type_frame.pack(fill="x", pady=(0, 4))
        self.delivery_toggle = SegmentedToggle(
            self.delivery_type_frame,
            self.teslim_sekli_var,
            [("Gel-Al", "Gel-Al"), ("Paket (Kurye)", "Paket")],
            command=self._on_delivery_type_changed,
            active_bg=COLORS["primary"],
        )
        self.delivery_toggle.pack(fill="x")

        # Teslimat Bölgesi ve Adres / Kurye Notu (yalnızca Paket seçiliyse görünür)
        self.address_frame = tk.Frame(p, bg=COLORS["card"])
        tk.Label(
            self.address_frame,
            text="Teslimat Bölgesi (Kurye Ücreti)",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")
        self.bolge_combo = ttk.Combobox(
            self.address_frame,
            textvariable=self.kurye_bolgesi_var,
            values=courier_zone_options(),
            state="readonly",
        )
        self.bolge_combo.pack(fill="x", pady=(1, 3))
        self.bolge_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_courier_zone_changed())
        self.kurye_bolgesi_var.trace_add("write", lambda *_a: self._on_courier_zone_changed())

        self.paket_fee_banner_lbl = tk.Label(
            self.address_frame,
            textvariable=self.paket_fee_banner_var,
            bg=COLORS["gold_light"],
            fg=COLORS["gold_text"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            justify="left",
            wraplength=self.sc(340),
            padx=7,
            pady=3,
        )
        self.paket_fee_banner_lbl.pack(fill="x", pady=(0, 4))
        self.address_frame.bind(
            "<Configure>",
            lambda e: self.paket_fee_banner_lbl.configure(
                wraplength=max(self.sc(180), e.width - self.sc(18))
            ),
        )

        tk.Label(
            self.address_frame,
            text="Adres / Kurye Notu",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")
        self.adres_entry = ttk.Entry(self.address_frame, textvariable=self.adres_var)
        self.adres_entry.pack(fill="x", pady=(1, 3))
        self._update_paket_fee_banner()

        # Teslim Tarihi ve Saati
        dt_row = tk.Frame(p, bg=COLORS["card"])
        dt_row.pack(fill="x", pady=(1, 2))
        dt_row.columnconfigure(0, weight=1)
        dt_row.columnconfigure(1, weight=1)
        tk.Label(dt_row, text="Teslim Tarihi (GG.AA.YYYY)", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8)).grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        tk.Label(dt_row, text="Teslim Saati (SS.DD)", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8)).grid(
            row=0, column=1, sticky="w"
        )
        ttk.Entry(dt_row, textvariable=self.tarih_var).grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(1, 0))
        ttk.Entry(dt_row, textvariable=self.saat_var).grid(row=1, column=1, sticky="ew", pady=(1, 0))

        # Bölüm 4: Ödeme & Tahsilat
        section_heading(p, "ÖDEME & TAHSİLAT")
        pay_row = tk.Frame(p, bg=COLORS["card"])
        pay_row.pack(fill="x", pady=(0, 4))
        pay_row.columnconfigure(0, weight=1)
        pay_row.columnconfigure(1, weight=1)
        tk.Label(pay_row, text="Toplam Tutar (₺)", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")).grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        tk.Label(pay_row, text="Ücret Durumu", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")).grid(
            row=0, column=1, sticky="w"
        )
        self.toplam_entry = ttk.Entry(pay_row, textvariable=self.toplam_var)
        self.toplam_entry.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(1, 0))
        self.ucret_combo = ttk.Combobox(
            pay_row, textvariable=self.ucret_durumu_var, values=list(PAYMENT_STATUSES), state="readonly"
        )
        self.ucret_combo.grid(row=1, column=1, sticky="ew", pady=(1, 0))

        pm_row = tk.Frame(p, bg=COLORS["card"])
        pm_row.pack(fill="x", pady=(0, 4))
        pm_row.columnconfigure(0, weight=1)
        pm_row.columnconfigure(1, weight=1)
        tk.Label(pm_row, text="Ödeme Yöntemi", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8)).grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        tk.Label(pm_row, text="Alınan Miktar (₺)", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8)).grid(
            row=0, column=1, sticky="w"
        )
        self.odeme_combo = ttk.Combobox(
            pm_row, textvariable=self.odeme_yontemi_var, values=list(PAYMENT_METHODS), state="readonly"
        )
        self.odeme_combo.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(1, 0))
        self.alinan_entry = ttk.Entry(pm_row, textvariable=self.alinan_var)
        self.alinan_entry.grid(row=1, column=1, sticky="ew", pady=(1, 0))

        self.kalan_lbl = tk.Label(
            p,
            textvariable=self.kalan_label_var,
            bg=COLORS["primary_light"],
            fg=COLORS["primary"],
            font=("Segoe UI", 10, "bold"),
            anchor="e",
            padx=10,
            pady=4,
            highlightbackground=COLORS["primary_border"],
            highlightthickness=1,
        )
        self.kalan_lbl.pack(fill="x", pady=(1, 5))

        # Not ve Teslim Durumu
        tk.Label(p, text="Not (opsiyonel)", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8)).pack(anchor="w")
        self.not_var = tk.StringVar()
        ttk.Entry(p, textvariable=self.not_var).pack(fill="x", pady=(1, 5))

        tk.Label(p, text="Teslim Durumu", bg=COLORS["card"], fg=COLORS["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        self.delivery_status_toggle = SegmentedToggle(
            p,
            self.teslim_durumu_var,
            [("Bekliyor", "Bekliyor"), ("✓ Teslim Edildi", "Teslim Edildi")],
            active_bg=COLORS["success"],
        )
        self.delivery_status_toggle.pack(fill="x", pady=(0, 8))

    def _build_list_panel(self, paned: ttk.PanedWindow) -> None:
        right_outer, right = create_elevated_card(paned, bg=COLORS["card"], padx=0, pady=0)
        paned.add(right_outer, weight=1)

        # Arama & Filtre Çubuğu
        fbox = tk.Frame(right, bg=COLORS["surface_soft"], padx=12, pady=9)
        fbox.pack(fill="x")
        tk.Frame(right, bg=COLORS["border"], height=1).pack(fill="x")

        s_row = tk.Frame(fbox, bg=COLORS["surface_soft"])
        s_row.pack(fill="x", pady=(0, 7))
        tk.Label(
            s_row,
            text="Ara (Ctrl+F):",
            bg=COLORS["surface_soft"],
            fg=COLORS["primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 8))
        self.search_entry = ttk.Entry(s_row, textvariable=self.search_var)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        RoundedButton(
            s_row,
            text="✕ Temizle",
            command=self.clear_filters,
            variant="secondary",
            padx=11,
            pady=4,
            font_size=8,
            bg=COLORS["surface_soft"],
        ).pack(side="right")

        flt_row = tk.Frame(fbox, bg=COLORS["surface_soft"])
        flt_row.pack(fill="x")

        filters = [
            ("Ücret:", self.filter_ucret_var, ["Tümü", *PAYMENT_STATUSES], 14),
            ("Ödeme:", self.filter_odeme_var, ["Tümü", *PAYMENT_METHODS, "Belirsiz"], 10),
            ("Teslim:", self.filter_teslim_sekli_var, ["Tümü", *DELIVERY_TYPES], 9),
            ("Durum:", self.filter_teslim_durumu_var, ["Tümü", *DELIVERY_STATUSES], 12),
            ("Tarih:", self.filter_tarih_var, ["Tümü"], 11),
        ]
        self.filter_date_combo: ttk.Combobox | None = None
        for idx, (label, var, values, width) in enumerate(filters):
            tk.Label(
                flt_row,
                text=label,
                bg=COLORS["surface_soft"],
                fg=COLORS["muted"],
                font=("Segoe UI", 8, "bold"),
            ).pack(side="left", padx=(0 if idx == 0 else 10, 4))
            cb = ttk.Combobox(flt_row, textvariable=var, values=values, state="readonly", width=width)
            cb.pack(side="left")
            if label == "Tarih:":
                self.filter_date_combo = cb

        # Tablo (Treeview) — alt kart ve işlem çubuğundan sonra kalan alanı kaplaması için aşağıda pack edilir
        self.tree_wrap = tk.Frame(right, bg=COLORS["card"], padx=10, pady=0)
        tree_wrap = self.tree_wrap

        columns = (
            "no",
            "tarih",
            "saat",
            "musteri",
            "telefon",
            "teslim_sekli",
            "siparis",
            "toplam",
            "ucret_durumu",
            "odeme_yontemi",
            "alinan",
            "kalan",
            "teslim_durumu",
        )
        self.tree = ttk.Treeview(tree_wrap, columns=columns, show="headings", selectmode="browse")
        col_specs = [
            ("no", "No", 68, "center"),
            ("tarih", "Tarih", 106, "center"),
            ("saat", "Saat", 66, "center"),
            ("musteri", "Müşteri Adı", 140, "w"),
            ("telefon", "Telefon", 142, "center"),
            ("teslim_sekli", "Teslim Şekli", 112, "center"),
            ("siparis", "Sipariş Detayı", 240, "w"),
            ("toplam", "Toplam (₺)", 104, "e"),
            ("ucret_durumu", "Ücret Durumu", 134, "center"),
            ("odeme_yontemi", "Ödeme", 84, "center"),
            ("alinan", "Alınan (₺)", 100, "e"),
            ("kalan", "Kalan (₺)", 100, "e"),
            ("teslim_durumu", "Teslim Durumu", 126, "center"),
        ]
        for cid, heading, width, anchor in col_specs:
            self.tree.heading(cid, text=heading)
            self.tree.column(
                cid,
                width=self.sc(width),
                minwidth=self.sc(48),
                anchor=anchor,
                stretch=(cid == "siparis"),
            )

        self.tree.tag_configure("paid", background=COLORS["paid_bg"], foreground=COLORS["text"])
        self.tree.tag_configure("partial", background=COLORS["partial_bg"], foreground=COLORS["text"])
        self.tree.tag_configure("unpaid", background=COLORS["unpaid_bg"], foreground=COLORS["text"])
        self.tree.tag_configure(
            "overdue",
            background=COLORS["overdue_bg"],
            foreground=COLORS["overdue_fg"],
            font=self._body_bold_font,
        )
        self.tree.tag_configure(
            "upcoming",
            background=COLORS["upcoming_bg"],
            foreground=COLORS["upcoming_fg"],
            font=self._body_bold_font,
        )

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_wrap.rowconfigure(0, weight=1)
        tree_wrap.columnconfigure(0, weight=1)

        # Alt İşlem Çubuğu (modern renkli butonlar) — her zaman görünür kalması için side="bottom"
        actions = tk.Frame(right, bg=COLORS["surface_soft"], padx=12, pady=9)
        actions.pack(side="bottom", fill="x")
        tk.Frame(right, bg=COLORS["border"], height=1).pack(side="bottom", fill="x")

        # Seçili Sipariş Özeti Kartı
        self.detail_card_wrap = tk.Frame(right, bg=COLORS["card"], padx=10, pady=0)
        self.detail_card_wrap.pack(side="bottom", fill="x", pady=(4, 8))
        detail_outer, self.detail_card_frame = create_elevated_card(
            self.detail_card_wrap, bg=COLORS["surface_soft"], accent=COLORS["gold"], padx=12, pady=8
        )
        detail_outer.pack(fill="x")
        self._build_selected_detail_placeholder()

        # Tablo artık kalan tüm dikey alanı kaplar
        self.tree_wrap.pack(fill="both", expand=True, pady=(8, 4))
        RoundedButton(
            actions,
            text="✎ Düzenle",
            command=self.edit_selected,
            variant="secondary",
            padx=12,
            pady=6,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            actions,
            text="✓ Teslim Durumu",
            command=self.toggle_selected_delivery,
            variant="success",
            padx=12,
            pady=6,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            actions,
            text="✕ Sil",
            command=self.delete_selected,
            variant="danger",
            padx=12,
            pady=6,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            actions,
            text="▸ Fiş Yazdır",
            command=self.print_selected,
            variant="primary",
            padx=14,
            pady=6,
            bg=COLORS["surface_soft"],
        ).pack(side="left", padx=(0, 6))
        RoundedButton(
            actions,
            text="≡ CSV Aktar",
            command=self.export_csv_dialog,
            variant="secondary",
            padx=12,
            pady=6,
            bg=COLORS["surface_soft"],
        ).pack(side="right", padx=(6, 0))
        RoundedButton(
            actions,
            text="↓ Yedek Al",
            command=self.manual_backup,
            variant="gold",
            padx=12,
            pady=6,
            bg=COLORS["surface_soft"],
        ).pack(side="right")

    def _build_selected_detail_placeholder(self) -> None:
        for child in self.detail_card_frame.winfo_children():
            child.destroy()
        hdr = tk.Frame(self.detail_card_frame, bg=COLORS["surface_soft"])
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text="SEÇİLİ SİPARİŞ ÖZETİ",
            bg=COLORS["surface_soft"],
            fg=COLORS["primary"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left")
        tk.Label(
            hdr,
            text=f"v{APP_VERSION}",
            bg=COLORS["surface_soft"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="right")
        tk.Label(
            self.detail_card_frame,
            text=(
                "Tablodan bir sipariş seçerek tüm detayları, adresi ve ödeme özetini burada görüntüleyebilirsiniz.  "
                "•  Sağ tık: Hızlı İşlem / Tahsilat  •  Çift tık: Düzenle  •  Ctrl+F: Ara  •  Ctrl+P: Fiş Yazdır  •  Ctrl+R: Gün Sonu  •  Del: Sil"
            ),
            bg=COLORS["surface_soft"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(anchor="w", pady=(3, 0))

    def _update_selected_detail_panel(self) -> None:
        order = self._get_selected_order()
        if not order:
            self._build_selected_detail_placeholder()
            return

        for child in self.detail_card_frame.winfo_children():
            child.destroy()

        toplam, alinan, kalan = compute_order_financials(order)
        oid = int(order["id"])
        teslim_sekli = str(order.get("teslim_sekli", "Gel-Al"))
        odeme_yontemi = str(order.get("odeme_yontemi", "")).strip() or "Belirsiz"
        teslim_durumu = str(order.get("teslim_durumu", "Bekliyor"))
        tel = str(order.get("telefon", "")).strip() or "Telefon yok"

        # Üst özet şeridi
        top = tk.Frame(self.detail_card_frame, bg=COLORS["surface_soft"])
        top.pack(fill="x")
        tk.Label(
            top,
            text=f"#{oid:04d}  •  {order.get('musteri_adi', '')}  •  {tel}  •  {order.get('teslim_tarihi', '')} {order.get('teslim_saati', '')}",
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")

        pills = tk.Frame(top, bg=COLORS["surface_soft"])
        pills.pack(side="right")
        urgency = classify_order_urgency(order, now=self._now_provider())
        badge_specs: list[tuple[str, str, str, str]] = []
        if urgency == "overdue":
            badge_specs.append(("! GECİKTİ", COLORS["overdue_bg"], COLORS["overdue_fg"], COLORS["overdue_border"]))
        elif urgency == "upcoming":
            badge_specs.append(("● YAKLAŞIYOR", COLORS["upcoming_bg"], COLORS["upcoming_fg"], COLORS["upcoming_border"]))
        badge_specs.extend(
            [
                (teslim_sekli, COLORS["gold_light"], COLORS["gold_text"], COLORS["gold_border"])
                if teslim_sekli == "Paket"
                else (teslim_sekli, COLORS["sec_bg"], COLORS["text"], COLORS["border"]),
                (odeme_yontemi, COLORS["primary_light"], COLORS["primary"], COLORS["primary_border"]),
                (
                    teslim_durumu,
                    COLORS["success_light"] if teslim_durumu == "Teslim Edildi" else COLORS["partial_bg"],
                    COLORS["success"] if teslim_durumu == "Teslim Edildi" else COLORS["partial_fg"],
                    COLORS["border"],
                ),
            ]
        )
        for btxt, bbg, bfg, bbd in badge_specs:
            tk.Label(
                pills,
                text=btxt,
                bg=bbg,
                fg=bfg,
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=2,
                highlightbackground=bbd,
                highlightthickness=1,
            ).pack(side="left", padx=(5, 0))

        # Alt 2 sütun: Sol sipariş detayı/adres/not | Sağ tutar özeti
        body = tk.Frame(self.detail_card_frame, bg=COLORS["surface_soft"])
        body.pack(fill="x", pady=(6, 0))
        body.columnconfigure(0, weight=1)

        left_col = tk.Frame(body, bg=COLORS["surface_soft"])
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        detay_one = "  |  ".join(
            ln.strip() for ln in str(order.get("siparis_detayi", "")).splitlines() if ln.strip()
        )
        tk.Label(
            left_col,
            text=f"Sipariş: {detay_one}",
            bg=COLORS["surface_soft"],
            fg=COLORS["text"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=self.sc(520),
        ).pack(anchor="w")

        extras: list[str] = []
        bolge = str(order.get("kurye_bolgesi", "") or "").strip()
        kurye_ucreti = float(order.get("kurye_ucreti", 0.0) or 0.0)
        adres = str(order.get("adres", "")).strip()
        not_txt = str(order.get("not_bilgisi", "")).strip()
        if teslim_sekli == "Paket" and bolge:
            if kurye_ucreti > 0.0:
                extras.append(f"Bölge: {bolge} (+{format_tr_amount(kurye_ucreti, '₺')})")
            else:
                extras.append(f"Bölge: {bolge}")
        if teslim_sekli == "Paket" and adres:
            extras.append(f"Adres: {adres}")
        if not_txt:
            extras.append(f"Not: {not_txt}")
        if extras:
            tk.Label(
                left_col,
                text="   •   ".join(extras),
                bg=COLORS["surface_soft"],
                fg=COLORS["muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=self.sc(520),
            ).pack(anchor="w", pady=(2, 0))

        right_col = tk.Frame(
            body,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=10,
            pady=4,
        )
        right_col.grid(row=0, column=1, sticky="e")

        for col_idx, (lbl, val, color) in enumerate(
            [
                ("Toplam", format_tr_amount(toplam, "₺"), COLORS["text"]),
                ("Alınan", format_tr_amount(alinan, "₺"), COLORS["success"]),
                ("Kalan", format_tr_amount(kalan, "₺"), COLORS["primary"] if kalan > 0 else COLORS["success"]),
            ]
        ):
            box = tk.Frame(right_col, bg=COLORS["card"], padx=8)
            box.grid(row=0, column=col_idx)
            tk.Label(box, text=lbl, bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 7, "bold")).pack()
            tk.Label(box, text=val, bg=COLORS["card"], fg=color, font=("Segoe UI", 9, "bold")).pack()

    def _bind_events(self) -> None:
        self.ucret_durumu_var.trace_add("write", lambda *_a: self._sync_payment_ui())
        self.toplam_var.trace_add("write", lambda *_a: self._on_amount_change(source="toplam"))
        self.alinan_var.trace_add("write", lambda *_a: self._on_amount_change(source="alinan"))

        for var in (
            self.search_var,
            self.filter_ucret_var,
            self.filter_odeme_var,
            self.filter_teslim_sekli_var,
            self.filter_teslim_durumu_var,
            self.filter_tarih_var,
            self.filter_aciliyet_var,
        ):
            var.trace_add("write", lambda *_a: self._render_filtered_orders())

        self.tree.bind("<Double-1>", lambda _e: self.edit_selected())
        self.tree.bind("<Button-3>", self._on_tree_right_click)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_selected_detail_panel())

        self.root.bind("<Control-f>", self._shortcut_search)
        self.root.bind("<Control-F>", self._shortcut_search)
        self.root.bind("<Control-p>", self._shortcut_print)
        self.root.bind("<Control-P>", self._shortcut_print)
        self.root.bind("<Control-m>", lambda _e: self.open_kitchen_plan())
        self.root.bind("<Control-M>", lambda _e: self.open_kitchen_plan())
        self.root.bind("<Control-k>", lambda _e: self.open_courier_dispatch())
        self.root.bind("<Control-K>", lambda _e: self.open_courier_dispatch())
        self.root.bind("<Control-r>", lambda _e: self.open_end_of_day_report())
        self.root.bind("<Control-R>", lambda _e: self.open_end_of_day_report())
        self.root.bind("<Delete>", self._shortcut_delete)
        self.root.bind_all("<MouseWheel>", self._on_global_mousewheel)
        self.root.bind_all("<Button-4>", self._on_global_mousewheel)
        self.root.bind_all("<Button-5>", self._on_global_mousewheel)

    @staticmethod
    def _is_descendant(widget: tk.Misc | None, ancestor: tk.Misc | None) -> bool:
        cur = widget
        while cur is not None:
            if cur == ancestor:
                return True
            cur = getattr(cur, "master", None)
        return False

    def _on_global_mousewheel(self, event: tk.Event) -> str | None:
        try:
            target = self.root.winfo_containing(event.x_root, event.y_root) or event.widget
        except Exception:
            target = getattr(event, "widget", None)
        if target is None:
            return None

        # Modal / alt pencere (Fiş Önizleme, Ürün Düzenle vb.) kendi kaydırmasını kullansın
        try:
            top = target.winfo_toplevel()
        except Exception:
            return None
        if top != self.root:
            return None

        num = getattr(event, "num", None)
        delta = getattr(event, "delta", 0)
        if num == 4:
            units = -2
        elif num == 5:
            units = 2
        elif delta:
            step = -int(delta / 120)
            if step == 0:
                step = -1 if delta > 0 else 1
            units = step * 2
        else:
            return None

        if self._is_descendant(target, self.form_outer):
            if target == self.detay_text and self.detay_text.yview() != (0.0, 1.0):
                return None
            if self.form_canvas.yview() != (0.0, 1.0):
                self.form_canvas.yview_scroll(units, "units")
                return "break"
            return None

        if self._is_descendant(target, self.tree_wrap):
            if getattr(event, "state", 0) & 0x0001:
                self.tree.xview_scroll(units, "units")
            else:
                self.tree.yview_scroll(units, "units")
            return "break"

        return None

    def _shortcut_search(self, _event=None) -> str:
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, "end")
        return "break"

    def _shortcut_print(self, _event=None) -> str:
        self.print_selected()
        return "break"

    def _shortcut_delete(self, _event=None) -> str | None:
        focused = self.root.focus_get()
        if isinstance(focused, (tk.Entry, ttk.Entry, tk.Text, ttk.Combobox, ttk.Spinbox)):
            return None
        self.delete_selected()
        return "break"

    # --- Hızlı Ürün Kartları ---

    def rebuild_product_cards(self) -> None:
        for child in self.products_frame.winfo_children():
            child.destroy()
        self.product_badge_labels.clear()
        self._product_card_widgets: dict[int, tuple[tk.Frame, tk.Label, tk.Label]] = {}

        self.products_cache = self.db.list_products()
        valid_ids = {int(p["id"]) for p in self.products_cache}
        self.product_counts = {
            pid: qty for pid, qty in self.product_counts.items() if pid in valid_ids and qty > 0
        }

        if not self.products_cache:
            tk.Label(
                self.products_frame,
                text="Henüz ürün yok. 'Ürünleri Düzenle' ile ekleyin.",
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=("Segoe UI", 9),
            ).pack(anchor="w", pady=4)
            return

        self.products_frame.columnconfigure(0, weight=1, uniform="prod")
        self.products_frame.columnconfigure(1, weight=1, uniform="prod")

        for idx, prod in enumerate(self.products_cache):
            pid = int(prod["id"])
            row, col = divmod(idx, 2)
            card = tk.Frame(
                self.products_frame,
                bg=COLORS["surface_soft"],
                highlightbackground=COLORS["border"],
                highlightthickness=1,
                padx=10,
                pady=9,
                cursor="hand2",
            )
            card.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
            card.columnconfigure(0, weight=1)

            name_lbl = tk.Label(
                card,
                text=str(prod["ad"]),
                bg=COLORS["surface_soft"],
                fg=COLORS["text"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=self.sc(135),
                cursor="hand2",
            )
            name_lbl.grid(row=0, column=0, sticky="ew", padx=(0, self.sc(24)))
            card.bind(
                "<Configure>",
                lambda e, lbl=name_lbl: lbl.configure(
                    wraplength=max(self.sc(90), e.width - self.sc(42))
                ),
            )

            price_lbl = tk.Label(
                card,
                text=format_tr_amount(float(prod["fiyat"]), suffix="TL"),
                bg=COLORS["gold_light"],
                fg=COLORS["gold_text"],
                highlightbackground=COLORS["gold_border"],
                highlightthickness=1,
                font=("Segoe UI", 8, "bold"),
                padx=6,
                pady=1,
                anchor="w",
                cursor="hand2",
            )
            price_lbl.grid(row=1, column=0, sticky="w", pady=(5, 0))

            badge = tk.Label(
                card,
                text="",
                bg=COLORS["primary"],
                fg="#FFFFFF",
                font=("Segoe UI", 8, "bold"),
                width=3,
                pady=1,
                cursor="hand2",
            )
            badge.place(relx=1.0, rely=0.0, anchor="ne", x=3, y=-3)
            self.product_badge_labels[pid] = badge
            self._product_card_widgets[pid] = (card, name_lbl, price_lbl)
            self._update_product_badge(pid)

            for widget in (card, name_lbl, price_lbl, badge):
                widget.bind("<Button-1>", lambda _e, p_id=pid: self.adjust_product_qty(p_id, 1))
                widget.bind("<Button-3>", lambda _e, p_id=pid: self.adjust_product_qty(p_id, -1))
                widget.bind(
                    "<Enter>",
                    lambda _e, p_id=pid: self._style_product_card(p_id, hover=True),
                )
                widget.bind(
                    "<Leave>",
                    lambda _e, p_id=pid: self._style_product_card(p_id, hover=False),
                )

    def _style_product_card(self, product_id: int, hover: bool) -> None:
        widgets = getattr(self, "_product_card_widgets", {}).get(product_id)
        if not widgets:
            return
        card, name_lbl, price_lbl = widgets
        active = self.product_counts.get(product_id, 0) > 0
        if active:
            bg = "#F9E5E7" if hover else "#FDF1F2"
            border = COLORS["primary"]
            name_fg = COLORS["primary_dark"]
        else:
            bg = COLORS["primary_light"] if hover else COLORS["surface_soft"]
            border = COLORS["primary_border"] if hover else COLORS["border"]
            name_fg = COLORS["text"]
        card.configure(bg=bg, highlightbackground=border)
        name_lbl.configure(bg=bg, fg=name_fg)
        price_lbl.configure(
            bg=COLORS["gold_light"],
            fg=COLORS["gold_text"],
            highlightbackground=COLORS["gold_border"],
        )

    def _update_product_badge(self, product_id: int) -> None:
        badge = self.product_badge_labels.get(product_id)
        if not badge:
            return
        qty = self.product_counts.get(product_id, 0)
        if qty > 0:
            badge.configure(text=str(qty), bg=COLORS["primary"], fg="#FFFFFF")
            badge.place(relx=1.0, rely=0.0, anchor="ne", x=3, y=-3)
        else:
            badge.configure(text="")
            badge.place_forget()
        self._style_product_card(product_id, hover=False)

    def _is_quick_product_line(self, line: str) -> int | None:
        m = re.match(r"^\s*(\d+)\s*x\s*(.+?)(?:\s*\([^)]*\))?\s*$", line)
        if not m:
            return None
        name_part = normalize_name(m.group(2))
        for prod in self.products_cache:
            if normalize_name(str(prod["ad"])) == name_part:
                return int(prod["id"])
        return None

    def adjust_product_qty(self, product_id: int, delta: int) -> None:
        current = self.product_counts.get(product_id, 0)
        new_qty = max(0, current + delta)
        if new_qty == 0:
            self.product_counts.pop(product_id, None)
        else:
            self.product_counts[product_id] = new_qty
        self._update_product_badge(product_id)
        self._sync_order_from_products()

    def _sync_order_from_products(self) -> None:
        existing_lines = self.detay_text.get("1.0", "end-1c").splitlines()
        custom_lines = [
            line.strip()
            for line in existing_lines
            if line.strip() and self._is_quick_product_line(line) is None
        ]

        product_lines: list[str] = []
        total = 0.0
        for prod in self.products_cache:
            pid = int(prod["id"])
            qty = self.product_counts.get(pid, 0)
            if qty > 0:
                price = float(prod["fiyat"])
                line_total = qty * price
                total += line_total
                product_lines.append(
                    f"{qty} x {prod['ad']} ({format_tr_amount(line_total, suffix='TL')})"
                )

        combined = product_lines + custom_lines
        self.detay_text.delete("1.0", "end")
        if combined:
            self.detay_text.insert("1.0", "\n".join(combined))

        if self.teslim_sekli_var.get() == "Paket":
            _, fee = self._current_selected_courier_zone_and_fee()
            total += fee
            self._applied_paket_fee = fee
        else:
            self._applied_paket_fee = 0.0

        self.toplam_var.set(format_tr_amount(total, suffix=""))
        self._on_amount_change(source="toplam")

    def _parse_products_from_detail(self, detail_text: str) -> None:
        self.product_counts.clear()
        for line in (detail_text or "").splitlines():
            m = re.match(r"^\s*(\d+)\s*x\s*(.+?)(?:\s*\([^)]*\))?\s*$", line)
            if not m:
                continue
            qty = int(m.group(1))
            name_part = normalize_name(m.group(2))
            for prod in self.products_cache:
                if normalize_name(str(prod["ad"])) == name_part and qty > 0:
                    pid = int(prod["id"])
                    self.product_counts[pid] = self.product_counts.get(pid, 0) + qty
                    break
        for prod in self.products_cache:
            self._update_product_badge(int(prod["id"]))

    # --- Dinamik Form Durumları ---

    def _current_selected_courier_zone_and_fee(self) -> tuple[str, float]:
        if self.teslim_sekli_var.get() != "Paket":
            return ("", 0.0)
        return parse_courier_zone_option(self.kurye_bolgesi_var.get())

    def _update_paket_fee_banner(self) -> None:
        zone, fee = parse_courier_zone_option(self.kurye_bolgesi_var.get())
        if fee > 0.0:
            self.paket_fee_banner_var.set(
                f"◆ +{format_tr_amount(fee, suffix='TL')} kurye ücreti ({zone}) toplama otomatik eklenir."
            )
        else:
            self.paket_fee_banner_var.set(
                "◆ Kurye ücreti: Manuel (0,00 TL) — toplam tutarı elle düzenleyebilirsiniz."
            )

    def _apply_target_courier_fee(self, target_fee: float) -> None:
        if self.product_counts:
            self._sync_order_from_products()
            return
        delta = target_fee - self._applied_paket_fee
        self._applied_paket_fee = target_fee
        if abs(delta) > 1e-9:
            try:
                current = parse_tr_amount(self.toplam_var.get())
            except ValueError:
                current = 0.0
            self.toplam_var.set(format_tr_amount(max(0.0, current + delta), suffix=""))
            self._on_amount_change(source="toplam")

    def _on_delivery_type_changed(self) -> None:
        self._sync_delivery_type_ui()
        self._update_paket_fee_banner()
        if self._updating_delivery_ui:
            return
        _, target_fee = self._current_selected_courier_zone_and_fee()
        self._apply_target_courier_fee(target_fee)

    def _on_courier_zone_changed(self) -> None:
        if self._updating_delivery_ui or self.teslim_sekli_var.get() != "Paket":
            return
        self._update_paket_fee_banner()
        _, target_fee = self._current_selected_courier_zone_and_fee()
        self._apply_target_courier_fee(target_fee)

    def _sync_delivery_type_ui(self) -> None:
        self._update_paket_fee_banner()
        if self.teslim_sekli_var.get() == "Paket":
            self.address_frame.pack(fill="x", pady=(0, 6), after=self.delivery_type_frame)
        else:
            self.address_frame.pack_forget()

    def _sync_payment_ui(self) -> None:
        if self._updating_payment_ui:
            return
        self._updating_payment_ui = True
        try:
            durum = self.ucret_durumu_var.get()
            if durum == "Alınmadı":
                self.odeme_yontemi_var.set("")
                self.odeme_combo.configure(state="disabled")
                self.alinan_var.set("0,00")
                self.alinan_entry.configure(state="disabled")
            elif durum == "Alındı":
                self.odeme_combo.configure(state="readonly")
                if not self.odeme_yontemi_var.get():
                    self.odeme_yontemi_var.set("Nakit")
                self.alinan_entry.configure(state="normal")
                try:
                    toplam = parse_tr_amount(self.toplam_var.get())
                    self.alinan_var.set(format_tr_amount(toplam, suffix=""))
                except ValueError:
                    pass
            else:
                # Bir kısmı alındı
                self.odeme_combo.configure(state="readonly")
                if not self.odeme_yontemi_var.get():
                    self.odeme_yontemi_var.set("Nakit")
                self.alinan_entry.configure(state="normal")
        finally:
            self._updating_payment_ui = False
        self._update_remaining_label()

    def _on_amount_change(self, source: str) -> None:
        if self._updating_payment_ui:
            return
        if source == "toplam" and self.ucret_durumu_var.get() == "Alındı":
            self._updating_payment_ui = True
            try:
                toplam = parse_tr_amount(self.toplam_var.get())
                self.alinan_var.set(format_tr_amount(toplam, suffix=""))
            except ValueError:
                pass
            finally:
                self._updating_payment_ui = False
        self._update_remaining_label()

    def _update_remaining_label(self) -> None:
        try:
            toplam = parse_tr_amount(self.toplam_var.get())
        except ValueError:
            self.kalan_label_var.set("Kalan: geçersiz toplam")
            self.kalan_lbl.configure(
                bg=COLORS["danger_bg"],
                fg=COLORS["danger_fg"],
                highlightbackground=COLORS["danger_border"],
            )
            return
        durum = self.ucret_durumu_var.get()
        if durum == "Alınmadı":
            kalan = toplam
        else:
            try:
                alinan = parse_tr_amount(self.alinan_var.get())
            except ValueError:
                self.kalan_label_var.set("Kalan: geçersiz alınan miktar")
                self.kalan_lbl.configure(
                    bg=COLORS["danger_bg"],
                    fg=COLORS["danger_fg"],
                    highlightbackground=COLORS["danger_border"],
                )
                return
            kalan = max(0.0, toplam - alinan)
        self.kalan_label_var.set(f"Kalan: {format_tr_amount(kalan, suffix='₺')}")
        if kalan == 0 and toplam > 0:
            self.kalan_lbl.configure(
                bg=COLORS["success_light"],
                fg=COLORS["success"],
                highlightbackground="#B7E1C4",
            )
        else:
            self.kalan_lbl.configure(
                bg=COLORS["primary_light"],
                fg=COLORS["primary"],
                highlightbackground=COLORS["primary_border"],
            )

    # --- Form Doğrulama ve Kayıt ---

    def _collect_and_validate_form(self) -> dict[str, object] | None:
        musteri = self.musteri_var.get().strip()
        if not musteri:
            messagebox.showwarning("Eksik Bilgi", "Müşteri Adı alanı zorunludur.", parent=self.root)
            self.musteri_entry.focus_set()
            return None

        detay = self.detay_text.get("1.0", "end-1c").strip()
        if not detay:
            messagebox.showwarning("Eksik Bilgi", "Sipariş Detayı alanı zorunludur.", parent=self.root)
            self.detay_text.focus_set()
            return None

        try:
            tarih = normalize_date_str(self.tarih_var.get())
            saat = normalize_time_str(self.saat_var.get())
            toplam = parse_tr_amount(self.toplam_var.get())
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Giriş", str(exc), parent=self.root)
            return None

        ucret_durumu = self.ucret_durumu_var.get()
        odeme_yontemi = ""
        alinan = 0.0
        if ucret_durumu == "Alınmadı":
            odeme_yontemi = ""
            alinan = 0.0
        elif ucret_durumu == "Alındı":
            odeme_yontemi = self.odeme_yontemi_var.get().strip() or "Nakit"
            try:
                alinan = parse_tr_amount(self.alinan_var.get())
            except ValueError as exc:
                messagebox.showwarning("Geçersiz Giriş", str(exc), parent=self.root)
                return None
            if alinan <= 0 and toplam > 0:
                alinan = toplam
        else:
            # Bir kısmı alındı
            odeme_yontemi = self.odeme_yontemi_var.get().strip() or "Nakit"
            try:
                alinan = parse_tr_amount(self.alinan_var.get())
            except ValueError as exc:
                messagebox.showwarning("Geçersiz Giriş", str(exc), parent=self.root)
                return None
            if alinan <= 0:
                messagebox.showwarning(
                    "Eksik Bilgi",
                    "'Bir kısmı alındı' durumunda Alınan Miktar 0'dan büyük olmalıdır.",
                    parent=self.root,
                )
                self.alinan_entry.focus_set()
                return None
            if toplam > 0 and alinan > toplam:
                messagebox.showwarning(
                    "Geçersiz Tutar",
                    "Alınan miktar toplam tutardan büyük olamaz.",
                    parent=self.root,
                )
                return None

        teslim_sekli = self.teslim_sekli_var.get()
        kurye_bolgesi, kurye_ucreti = self._current_selected_courier_zone_and_fee()
        adres = self.adres_var.get().strip() if teslim_sekli == "Paket" else ""

        odeme_detayi = ""
        if self.editing_order_id is not None and self._editing_payment_snapshot is not None:
            snap_top, snap_durum, snap_yontem, snap_alinan, snap_detay = self._editing_payment_snapshot
            if snap_detay:
                snap_bd = compute_order_payment_breakdown(
                    {
                        "toplam_tutar": snap_top,
                        "ucret_durumu": snap_durum,
                        "odeme_yontemi": snap_yontem,
                        "alinan_miktar": snap_alinan,
                        "odeme_detayi": snap_detay,
                    }
                )
                primary_m = next(iter(snap_bd.keys()), "")
                if (
                    abs(toplam - snap_top) <= 0.01
                    and ucret_durumu == snap_durum
                    and abs(alinan - snap_alinan) <= 0.01
                    and (odeme_yontemi == primary_m or odeme_yontemi == snap_yontem)
                ):
                    odeme_yontemi = snap_yontem
                    odeme_detayi = snap_detay

        return {
            "musteri_adi": musteri,
            "telefon": self.telefon_var.get().strip(),
            "siparis_detayi": detay,
            "teslim_sekli": teslim_sekli,
            "kurye_bolgesi": kurye_bolgesi,
            "kurye_ucreti": kurye_ucreti,
            "adres": adres,
            "teslim_tarihi": tarih,
            "teslim_saati": saat,
            "toplam_tutar": toplam,
            "ucret_durumu": ucret_durumu,
            "odeme_yontemi": odeme_yontemi,
            "odeme_detayi": odeme_detayi,
            "alinan_miktar": alinan,
            "not_bilgisi": self.not_var.get().strip(),
            "teslim_durumu": self.teslim_durumu_var.get(),
        }

    def save_order(self) -> None:
        data = self._collect_and_validate_form()
        if data is None:
            return

        # Çift kayıt uyarısı (düzenleme modunda kendisi hariç)
        dups = self.db.find_duplicates(
            str(data["musteri_adi"]),
            str(data["telefon"]),
            exclude_id=self.editing_order_id,
        )
        if dups:
            preview = "\n".join(
                f"• #{int(d['id']):04d} — {d['musteri_adi']} ({d['telefon'] or 'tel yok'}) / "
                f"{d['teslim_tarihi']} {d['teslim_saati']}"
                for d in dups[:5]
            )
            proceed = messagebox.askyesno(
                "Çift Kayıt Uyarısı",
                "Bu isim/telefonla mevcut bir sipariş var. Yine de yeni kayıt eklensin mi?\n\n"
                + preview,
                parent=self.root,
            )
            if not proceed:
                return

        if self.editing_order_id is None:
            self.db.add_order(data)
        else:
            self.db.update_order(self.editing_order_id, data)

        self.clear_form()
        self.refresh_orders()

    def clear_form(self) -> None:
        self.editing_order_id = None
        self._editing_payment_snapshot = None
        self.form_title_var.set("Yeni Sipariş")
        self.form_head_frame.configure(bg=COLORS["primary_light"])
        self.form_title_lbl.configure(bg=COLORS["primary_light"], fg=COLORS["primary"])
        self.form_hint_lbl.configure(bg=COLORS["primary_light"], fg=COLORS["muted"])
        self.save_btn.configure(text="✓ Siparişi Kaydet", variant="primary")
        self._updating_delivery_ui = True
        try:
            self.musteri_var.set("")
            self.telefon_var.set("")
            self.detay_text.delete("1.0", "end")
            self.teslim_sekli_var.set("Gel-Al")
            self.kurye_bolgesi_var.set(
                format_courier_zone_option(DEFAULT_COURIER_ZONE, PAKET_SERVIS_UCRETI)
            )
            self.adres_var.set("")
            self.tarih_var.set(DEFAULT_DELIVERY_DATE)
            self.saat_var.set(DEFAULT_DELIVERY_TIME)
            self.toplam_var.set("0,00")
            self.ucret_durumu_var.set("Alınmadı")
            self.odeme_yontemi_var.set("")
            self.alinan_var.set("0,00")
            self.not_var.set("")
            self.teslim_durumu_var.set("Bekliyor")
            self._applied_paket_fee = 0.0
        finally:
            self._updating_delivery_ui = False

        self.product_counts.clear()
        for prod in self.products_cache:
            self._update_product_badge(int(prod["id"]))
        self._sync_delivery_type_ui()
        self._update_paket_fee_banner()
        self._sync_payment_ui()
        self.form_canvas.yview_moveto(0.0)

    def load_order_into_form(self, order: dict[str, object]) -> None:
        self.editing_order_id = int(order["id"])
        self.form_title_var.set(f"Sipariş Düzenle — #{self.editing_order_id:04d}")
        self.form_head_frame.configure(bg=COLORS["gold_light"])
        self.form_title_lbl.configure(bg=COLORS["gold_light"], fg=COLORS["gold_text"])
        self.form_hint_lbl.configure(bg=COLORS["gold_light"], fg=COLORS["gold_text"])
        self.save_btn.configure(text="✓ Değişiklikleri Kaydet", variant="gold")

        self._updating_payment_ui = True
        self._updating_delivery_ui = True
        try:
            self.musteri_var.set(str(order.get("musteri_adi", "")))
            self.telefon_var.set(str(order.get("telefon", "")))
            self.detay_text.delete("1.0", "end")
            detay = str(order.get("siparis_detayi", ""))
            self.detay_text.insert("1.0", detay)
            teslim_sekli = str(order.get("teslim_sekli", "Gel-Al"))
            self.teslim_sekli_var.set(teslim_sekli)
            if teslim_sekli == "Paket":
                bolge = str(order.get("kurye_bolgesi", "") or "").strip()
                ucret = float(order.get("kurye_ucreti", 0.0) or 0.0)
                if bolge:
                    matched_name, matched_fee = parse_courier_zone_option(bolge)
                    if matched_name:
                        self.kurye_bolgesi_var.set(
                            format_courier_zone_option(matched_name, matched_fee)
                        )
                        self._applied_paket_fee = ucret if ucret > 0.0 else matched_fee
                    else:
                        self.kurye_bolgesi_var.set(CUSTOM_COURIER_ZONE_OPTION)
                        self._applied_paket_fee = ucret
                else:
                    # Eski sürümden gelen bölgelemesiz Paket siparişi: toplam tutarı bozma
                    self.kurye_bolgesi_var.set(CUSTOM_COURIER_ZONE_OPTION)
                    self._applied_paket_fee = ucret
            else:
                self.kurye_bolgesi_var.set(
                    format_courier_zone_option(DEFAULT_COURIER_ZONE, PAKET_SERVIS_UCRETI)
                )
                self._applied_paket_fee = 0.0
            self.adres_var.set(str(order.get("adres", "")))
            self.tarih_var.set(str(order.get("teslim_tarihi", DEFAULT_DELIVERY_DATE)))
            self.saat_var.set(str(order.get("teslim_saati", DEFAULT_DELIVERY_TIME)))
            self.toplam_var.set(format_tr_amount(float(order.get("toplam_tutar", 0.0)), suffix=""))
            self.ucret_durumu_var.set(str(order.get("ucret_durumu", "Alınmadı")))
            raw_method = str(order.get("odeme_yontemi", "") or "").strip()
            raw_detail = str(order.get("odeme_detayi", "") or "").strip()
            self._editing_payment_snapshot = (
                float(order.get("toplam_tutar", 0.0) or 0.0),
                str(order.get("ucret_durumu", "Alınmadı")),
                raw_method,
                float(order.get("alinan_miktar", 0.0) or 0.0),
                raw_detail,
            )
            if raw_method and raw_method not in PAYMENT_METHODS:
                bd = compute_order_payment_breakdown(order)
                self.odeme_yontemi_var.set(next(iter(bd.keys()), "Nakit"))
            else:
                self.odeme_yontemi_var.set(raw_method)
            self.alinan_var.set(format_tr_amount(float(order.get("alinan_miktar", 0.0)), suffix=""))
            self.not_var.set(str(order.get("not_bilgisi", "")))
            self.teslim_durumu_var.set(str(order.get("teslim_durumu", "Bekliyor")))
        finally:
            self._updating_delivery_ui = False
            self._updating_payment_ui = False

        self._parse_products_from_detail(str(order.get("siparis_detayi", "")))
        self._sync_delivery_type_ui()
        self._update_paket_fee_banner()
        self._sync_payment_ui()
        self.form_canvas.yview_moveto(0.0)

    # --- Liste, KPI ve Filtreleme ---

    def refresh_orders(self) -> None:
        all_orders = self.db.list_orders()
        self._orders_by_id = {int(o["id"]): o for o in all_orders}

        # KPI ve ödeme yöntemi kırılımı (tüm siparişler)
        paid_cnt = partial_cnt = unpaid_cnt = 0
        collected_sum = remaining_sum = 0.0
        method_totals = {m: 0.0 for m in PAYMENT_METHODS}

        dates: set[str] = set()
        for o in all_orders:
            dates.add(str(o.get("teslim_tarihi", "")))
            _, alinan, kalan = compute_order_financials(o)
            collected_sum += alinan
            remaining_sum += kalan
            durum = str(o.get("ucret_durumu", "Alınmadı"))
            if durum == "Alındı":
                paid_cnt += 1
            elif durum == "Bir kısmı alındı":
                partial_cnt += 1
            else:
                unpaid_cnt += 1

            for m, amt in compute_order_payment_breakdown(o).items():
                if m in method_totals:
                    method_totals[m] += amt

        self.kpi_vars["total"].set(str(len(all_orders)))
        self.kpi_vars["paid"].set(str(paid_cnt))
        self.kpi_vars["partial"].set(str(partial_cnt))
        self.kpi_vars["unpaid"].set(str(unpaid_cnt))
        self.kpi_vars["collected"].set(format_tr_amount(collected_sum, suffix="₺"))
        self.kpi_vars["remaining"].set(format_tr_amount(remaining_sum, suffix="₺"))
        for m in PAYMENT_METHODS:
            self.method_vars[m].set(format_tr_amount(method_totals[m], suffix="₺"))

        if self.filter_date_combo is not None:
            sorted_dates = sorted((d for d in dates if d), key=date_sort_key)
            current = self.filter_tarih_var.get()
            self.filter_date_combo["values"] = ["Tümü", *sorted_dates]
            if current not in ("Tümü", *sorted_dates):
                self.filter_tarih_var.set("Tümü")

        self._render_filtered_orders()

    def _update_urgency_badges(self, now: datetime | None = None) -> None:
        ref = now or self._now_provider()
        overdue_cnt = 0
        upcoming_cnt = 0
        self._urgency_by_id = {}
        next_dt: datetime | None = None
        next_order: dict[str, object] | None = None

        for oid, o in self._orders_by_id.items():
            urg = classify_order_urgency(o, now=ref)
            self._urgency_by_id[oid] = urg
            if urg == "overdue":
                overdue_cnt += 1
            elif urg == "upcoming":
                upcoming_cnt += 1

            if str(o.get("teslim_durumu", "Bekliyor")) != "Teslim Edildi":
                dt = parse_order_datetime(o)
                if dt is not None and dt >= ref:
                    if next_dt is None or dt < next_dt:
                        next_dt = dt
                        next_order = o

        active_urg = self.filter_aciliyet_var.get()
        if active_urg == "Geciken":
            self.overdue_pill_btn.configure(text=f"✕ Geciken: {overdue_cnt}", variant="primary")
        elif overdue_cnt > 0:
            self.overdue_pill_btn.configure(text=f"! Geciken: {overdue_cnt}", variant="danger")
        else:
            self.overdue_pill_btn.configure(text="Geciken: 0", variant="secondary")

        if active_urg == "Yaklaşan":
            self.upcoming_pill_btn.configure(text=f"✕ Yaklaşan: {upcoming_cnt}", variant="gold")
        elif upcoming_cnt > 0:
            self.upcoming_pill_btn.configure(text=f"● Yaklaşan: {upcoming_cnt}", variant="gold")
        else:
            self.upcoming_pill_btn.configure(text="Yaklaşan: 0", variant="secondary")

        if next_dt is not None and next_order is not None:
            saat = str(next_order.get("teslim_saati", ""))
            tarih = str(next_order.get("teslim_tarihi", ""))
            if next_dt.date() == ref.date():
                self.next_delivery_var.set(f"Sıradaki: {saat}")
            else:
                self.next_delivery_var.set(f"Sıradaki: {tarih[:5]} {saat}")
        else:
            self.next_delivery_var.set("")

    def toggle_urgency_filter(self, mode: str) -> None:
        if self.filter_aciliyet_var.get() == mode:
            self.filter_aciliyet_var.set("Tümü")
        else:
            self.filter_aciliyet_var.set(mode)

    def _get_filtered_orders(self) -> list[dict[str, object]]:
        all_orders = list(self._orders_by_id.values())
        all_orders.sort(key=order_sort_key)

        now = self._now_provider()
        q = turkish_lower(self.search_var.get().strip())
        f_ucret = self.filter_ucret_var.get()
        f_odeme = self.filter_odeme_var.get()
        f_sekil = self.filter_teslim_sekli_var.get()
        f_durum = self.filter_teslim_durumu_var.get()
        f_tarih = self.filter_tarih_var.get()
        f_aciliyet = self.filter_aciliyet_var.get()

        result: list[dict[str, object]] = []
        for o in all_orders:
            if f_ucret != "Tümü" and str(o.get("ucret_durumu", "")) != f_ucret:
                continue
            odeme = str(o.get("odeme_yontemi", "")).strip()
            if f_odeme != "Tümü":
                if f_odeme == "Belirsiz":
                    if odeme:
                        continue
                elif odeme != f_odeme and f_odeme not in compute_order_payment_breakdown(o):
                    continue
            if f_sekil != "Tümü" and str(o.get("teslim_sekli", "Gel-Al")) != f_sekil:
                continue
            if f_durum != "Tümü" and str(o.get("teslim_durumu", "")) != f_durum:
                continue
            if f_tarih != "Tümü" and str(o.get("teslim_tarihi", "")) != f_tarih:
                continue
            if f_aciliyet != "Tümü":
                urg = classify_order_urgency(o, now=now)
                if f_aciliyet == "Geciken" and urg != "overdue":
                    continue
                if f_aciliyet == "Yaklaşan" and urg != "upcoming":
                    continue
            if q:
                haystack = turkish_lower(
                    " ".join(
                        [
                            str(o.get("musteri_adi", "")),
                            str(o.get("telefon", "")),
                            str(o.get("siparis_detayi", "")),
                            str(o.get("adres", "")),
                            str(o.get("not_bilgisi", "")),
                        ]
                    )
                )
                if q not in haystack:
                    continue
            result.append(o)
        return result

    def _render_filtered_orders(self) -> None:
        now = self._now_provider()
        self._update_urgency_badges(now=now)
        prev_sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        filtered = self._get_filtered_orders()
        for o in filtered:
            oid = int(o["id"])
            toplam, alinan, kalan = compute_order_financials(o)
            durum = str(o.get("ucret_durumu", "Alınmadı"))
            urg = self._urgency_by_id.get(oid, classify_order_urgency(o, now=now))
            teslim_txt = str(o.get("teslim_durumu", "Bekliyor"))
            if urg == "overdue":
                tag = "overdue"
                teslim_txt = "! Gecikti"
            elif urg == "upcoming":
                tag = "upcoming"
                teslim_txt = "● Yaklaşıyor"
            else:
                tag = "paid" if durum == "Alındı" else ("partial" if durum == "Bir kısmı alındı" else "unpaid")
            detay_one_line = " | ".join(
                line.strip() for line in str(o.get("siparis_detayi", "")).splitlines() if line.strip()
            )
            self.tree.insert(
                "",
                "end",
                iid=str(oid),
                values=(
                    f"#{oid:04d}",
                    o.get("teslim_tarihi", ""),
                    o.get("teslim_saati", ""),
                    o.get("musteri_adi", ""),
                    o.get("telefon", ""),
                    o.get("teslim_sekli", "Gel-Al"),
                    detay_one_line,
                    format_tr_amount(toplam, suffix=""),
                    durum,
                    o.get("odeme_yontemi", "") or "-",
                    format_tr_amount(alinan, suffix=""),
                    format_tr_amount(kalan, suffix=""),
                    teslim_txt,
                ),
                tags=(tag,),
            )
        existing_sel = [iid for iid in prev_sel if self.tree.exists(iid)]
        if existing_sel:
            self.tree.selection_set(existing_sel)
        self.filter_count_var.set(f"Gösterilen: {len(filtered)} / {len(self._orders_by_id)}")
        self._update_selected_detail_panel()

    def clear_filters(self) -> None:
        self.search_var.set("")
        self.filter_ucret_var.set("Tümü")
        self.filter_odeme_var.set("Tümü")
        self.filter_teslim_sekli_var.set("Tümü")
        self.filter_teslim_durumu_var.set("Tümü")
        self.filter_tarih_var.set("Tümü")
        self.filter_aciliyet_var.set("Tümü")
        self._update_urgency_badges()

    # --- Seçili Satır İşlemleri ---

    def _get_selected_order(self) -> dict[str, object] | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return self._orders_by_id.get(int(sel[0]))

    def _on_tree_right_click(self, event: tk.Event) -> None:
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        self.tree.selection_set(row_id)
        self.tree.focus(row_id)
        self._update_selected_detail_panel()
        order = self._orders_by_id.get(int(row_id))
        if order:
            self.open_quick_action_dialog(order)

    def open_quick_action_dialog(self, order: dict[str, object]) -> OrderQuickActionDialog:
        return OrderQuickActionDialog(
            self.root,
            self.db,
            order,
            on_change=self._on_quick_action_changed,
            on_edit_full=self._on_quick_action_edit_full,
            on_deleted=self._on_quick_action_deleted,
        )

    def _on_quick_action_changed(self) -> None:
        self.refresh_orders()
        if self.editing_order_id is not None and self.editing_order_id in self._orders_by_id:
            self.load_order_into_form(self._orders_by_id[self.editing_order_id])

    def _on_quick_action_edit_full(self, order: dict[str, object]) -> None:
        self.load_order_into_form(order)
        self.musteri_entry.focus_set()

    def _on_quick_action_deleted(self, oid: int) -> None:
        if self.editing_order_id == oid:
            self.clear_form()

    def edit_selected(self) -> None:
        order = self._get_selected_order()
        if not order:
            messagebox.showinfo("Bilgi", "Lütfen düzenlenecek siparişi seçin.", parent=self.root)
            return
        self.load_order_into_form(order)

    def toggle_selected_delivery(self) -> None:
        order = self._get_selected_order()
        if not order:
            messagebox.showinfo("Bilgi", "Lütfen bir sipariş seçin.", parent=self.root)
            return
        oid = int(order["id"])
        current = str(order.get("teslim_durumu", "Bekliyor"))
        new_status = "Teslim Edildi" if current != "Teslim Edildi" else "Bekliyor"

        if new_status == "Teslim Edildi":
            _, _, kalan = compute_order_financials(order)
            if kalan > 0:
                ok = messagebox.askyesno(
                    "Kalan Borç Hatırlatması",
                    f"#{oid:04d} ({order['musteri_adi']}) siparişinde "
                    f"{format_tr_amount(kalan, suffix='₺')} kalan borç bulunuyor.\n\n"
                    "Yine de 'Teslim Edildi' olarak işaretlensin mi?",
                    parent=self.root,
                )
                if not ok:
                    return

        self.db.set_delivery_status(oid, new_status)
        if self.editing_order_id == oid:
            self.teslim_durumu_var.set(new_status)
        self.refresh_orders()

    def delete_selected(self) -> None:
        order = self._get_selected_order()
        if not order:
            messagebox.showinfo("Bilgi", "Lütfen silinecek siparişi seçin.", parent=self.root)
            return
        oid = int(order["id"])
        if not messagebox.askyesno(
            "Silme Onayı",
            f"#{oid:04d} — {order['musteri_adi']} siparişi kalıcı olarak silinsin mi?",
            parent=self.root,
        ):
            return
        self.db.delete_order(oid)
        if self.editing_order_id == oid:
            self.clear_form()
        self.refresh_orders()

    def print_selected(self) -> None:
        order = self._get_selected_order()
        if not order:
            messagebox.showinfo("Bilgi", "Lütfen fişini yazdırmak istediğiniz siparişi seçin.", parent=self.root)
            return
        ReceiptPreviewDialog(self.root, self.settings, order=order)

    def open_printer_settings(self) -> None:
        ReceiptPreviewDialog(self.root, self.settings, order=self._get_selected_order())

    def open_product_manager(self) -> None:
        ProductManagerDialog(self.root, self.db, on_change=self.rebuild_product_cards)

    def open_kitchen_plan(self) -> None:
        KitchenPlanDialog(
            self.root,
            self.db,
            self.settings,
            initial_date=self.filter_tarih_var.get(),
            on_change=self._on_quick_action_changed,
            on_edit_order=self._on_quick_action_edit_full,
            on_order_deleted=self._on_quick_action_deleted,
        )

    def open_courier_dispatch(self) -> None:
        CourierDispatchDialog(
            self.root,
            self.db,
            self.settings,
            on_change=self.refresh_orders,
            initial_date=self.filter_tarih_var.get(),
        )

    def open_end_of_day_report(self) -> EndOfDayReportDialog:
        return EndOfDayReportDialog(
            self.root,
            self.db,
            self.settings,
            initial_date=self.filter_tarih_var.get(),
            on_change=self.refresh_orders,
        )

    def open_update_dialog(
        self,
        prefetched_manifest: dict[str, object] | None = None,
        auto_check: bool = True,
    ) -> UpdateDialog:
        manifest = prefetched_manifest if prefetched_manifest is not None else self._prefetched_update
        return UpdateDialog(
            self.root,
            self.settings,
            self.app_dir,
            self.db,
            prefetched_manifest=manifest,
            on_restart_script=self._restart_after_script_update,
            on_launch_installer=self._launch_installer_and_exit,
            auto_check=auto_check,
        )

    def _schedule_silent_update_check(self) -> None:
        if not bool(self.settings.get("otomatik_guncelleme_kontrol", True)):
            return
        manifest_url = UpdateManager.resolve_manifest_url(self.settings.data)
        if not manifest_url:
            return
        if self._update_after_id is not None:
            try:
                self.root.after_cancel(self._update_after_id)
            except Exception:
                pass
            self._update_after_id = None
        try:
            self._update_after_id = self.root.after(
                UPDATE_STARTUP_DELAY_MS, self._start_silent_update_check
            )
        except Exception:
            self._update_after_id = None

    def _start_silent_update_check(self) -> None:
        self._update_after_id = None
        manifest_url = UpdateManager.resolve_manifest_url(self.settings.data)
        if not manifest_url:
            return
        state: dict[str, object] = {"done": False, "manifest": None}

        def _worker() -> None:
            try:
                state["manifest"] = UpdateManager.fetch_manifest(
                    manifest_url, current_version=APP_VERSION, timeout=5.0
                )
            except Exception:
                # Çevrimdışıysa veya sunucu yanıt vermiyorsa tamamen sessiz geç
                state["manifest"] = None
            finally:
                state["done"] = True

        threading.Thread(target=_worker, daemon=True).start()

        def _poll() -> None:
            try:
                if not self.root.winfo_exists():
                    return
            except tk.TclError:
                return
            if not state["done"]:
                self._update_after_id = self.root.after(150, _poll)
                return
            self._update_after_id = None
            manifest = state["manifest"]
            if isinstance(manifest, dict) and bool(manifest.get("has_update")):
                self._on_silent_update_found(manifest)

        self._update_after_id = self.root.after(150, _poll)

    def _on_silent_update_found(self, manifest: dict[str, object]) -> None:
        self._prefetched_update = dict(manifest)
        new_ver = str(manifest.get("version", "")).strip().lstrip("vV")
        if hasattr(self, "update_header_btn") and new_ver:
            self.update_header_btn.configure(text=f"↺ v{new_ver}", variant="gold")

    def _restart_after_script_update(self) -> None:
        self.db.close()
        try:
            UpdateManager.launch_updated_app(self.app_dir)
        except Exception as exc:
            messagebox.showwarning(
                "Yeniden Başlatma",
                f"Güncelleme tamamlandı ancak uygulama otomatik açılamadı: {exc}\n"
                "Lütfen uygulamayı kapatıp yeniden açın.",
                parent=self.root,
            )
            self._on_close(skip_backup=True)
            return
        self._on_close(skip_backup=True)

    def _launch_installer_and_exit(self, installer_path: Path) -> None:
        self.db.close()
        try:
            if sys.platform == "win32":
                flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                    subprocess, "CREATE_NEW_PROCESS_GROUP", 0
                )
                subprocess.Popen([str(installer_path)], creationflags=flags)
            else:
                subprocess.Popen([str(installer_path)])
        except Exception as exc:
            messagebox.showwarning(
                "Kurulum Başlatılamadı",
                f"Kurulum dosyası indirildi ({installer_path}) ancak otomatik açılamadı: {exc}",
                parent=self.root,
            )
            self._on_close(skip_backup=True)
            return
        self._on_close(skip_backup=True)

    def _schedule_urgency_refresh(self) -> None:
        if self._urgency_after_id is not None:
            try:
                self.root.after_cancel(self._urgency_after_id)
            except Exception:
                pass
            self._urgency_after_id = None
        try:
            self._urgency_after_id = self.root.after(URGENCY_REFRESH_MS, self._on_urgency_tick)
        except Exception:
            self._urgency_after_id = None

    def _on_urgency_tick(self) -> None:
        self._urgency_after_id = None
        try:
            if not self.root.winfo_exists():
                return
            self._render_filtered_orders()
            self._schedule_urgency_refresh()
        except Exception:
            pass

    def export_csv_dialog(self) -> None:
        default_name = f"pilicbox_siparisler_{datetime.now().strftime('%d-%m-%Y_%H-%M')}.csv"
        filepath = filedialog.asksaveasfilename(
            parent=self.root,
            title="Excel Uyumlu CSV Dışa Aktar",
            initialfile=default_name,
            defaultextension=".csv",
            filetypes=[("CSV (Excel)", "*.csv"), ("Tüm Dosyalar", "*.*")],
        )
        if not filepath:
            return
        try:
            self.db.export_csv(self._get_filtered_orders(), Path(filepath))
            messagebox.showinfo(
                "Aktarıldı",
                f"Siparişler Excel uyumlu CSV olarak kaydedildi:\n{filepath}",
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Aktarım Hatası", str(exc), parent=self.root)

    def manual_backup(self) -> None:
        try:
            path = self.db.create_backup(max_backups=MAX_BACKUPS)
            messagebox.showinfo(
                "Yedek Alındı",
                f"Veritabanı yedeği başarıyla alındı:\n{path}",
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Yedekleme Hatası", str(exc), parent=self.root)

    def _on_close(self, skip_backup: bool = False) -> None:
        if self._urgency_after_id is not None:
            try:
                self.root.after_cancel(self._urgency_after_id)
            except Exception:
                pass
            self._urgency_after_id = None
        if self._update_after_id is not None:
            try:
                self.root.after_cancel(self._update_after_id)
            except Exception:
                pass
            self._update_after_id = None
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.root.unbind_all(seq)
            except Exception:
                pass
        if not skip_backup:
            try:
                self.db.create_backup(max_backups=MAX_BACKUPS)
            except Exception:
                pass
        self.db.close()
        self.root.destroy()


def main() -> None:
    set_windows_dpi_awareness()
    root = tk.Tk()
    app_dir = get_app_dir()
    boot_settings = SettingsManager(app_dir / SETTINGS_FILENAME)

    started = {"done": False}

    def _start_main_window() -> None:
        if started["done"]:
            return
        started["done"] = True
        try:
            if sys.platform == "win32":
                check_windows_runtime_dependencies(parent=root)
            PilicBoxApp(root, app_dir=app_dir)
            root.deiconify()
            root.lift()
        except Exception:
            try:
                root.deiconify()
            except Exception:
                pass
            raise

    if bool(boot_settings.get("acilis_animasyonu", True)):
        root.withdraw()
        SplashScreen(
            root,
            app_dir=app_dir,
            play_sound=bool(boot_settings.get("acilis_sesi", True)),
            on_complete=_start_main_window,
            allow_download=True,
        )
    else:
        _start_main_window()
    root.mainloop()


if __name__ == "__main__":
    main()
