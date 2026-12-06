"""GUI desktop NURA — antarmuka HUD bergaya J.A.R.V.I.S.

Fitur tampilan:
  • arc reactor animasi yang berdenyut dan berputar,
  • radar sweep, waveform suara, dan bar telemetri CPU/RAM/disk,
  • boot sequence holografik saat aplikasi dibuka,
  • log percakapan ala terminal dengan efek mengetik,
  • chip status: jaringan, mode, LLM, suara, dan integrasi,
  • saklar **MODE ONLINE / OFFLINE** + dialog "Hubungkan AI Online",
  • dialog konfirmasi bergaya HUD.

Semua pekerjaan berat (LLM, tool, STT, jaringan) berjalan di thread terpisah.
Pembaruan widget selalu dijadwalkan ke main thread lewat queue.
"""

from __future__ import annotations

import json
import math
import queue
import random
import re
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

import customtkinter as ctk
import psutil
import requests

from ..assistant import Assistant
from ..config import ROOT
from ..llm_presets import (
    CUSTOM_LABEL,
    DUMMY_KEYS,
    base_urls,
    by_base_url,
    by_label,
    labels as preset_labels,
)

# ------------------------------------------------------------------ palet
BG = "#03060c"
BG_SIDE = "#050a12"
PANEL = "#060d17"
PANEL_2 = "#0a1421"
PANEL_3 = "#0f1e30"
LINE = "#122a40"
LINE_SOFT = "#0d1d2c"
CYAN = "#3fe3f5"
CYAN_DIM = "#0e7f95"
CYAN_DARK = "#0a3a47"
TEXT = "#d7ebff"
DIM = "#6b88a6"
FAINT = "#3a5875"
GREEN = "#3df2a6"
AMBER = "#ffc857"
RED = "#ff5d6c"
GOLD = "#e8c46a"

FONT_BRAND = ("Bahnschrift SemiBold", 24)
FONT_H1 = ("Bahnschrift", 15)
FONT_H2 = ("Bahnschrift", 12)
FONT_LABEL = ("Consolas", 9)
FONT_DATA = ("Consolas", 10)
FONT_MONO = ("Consolas", 11)
FONT_BODY = ("Segoe UI", 12)
FONT_BTN = ("Bahnschrift", 11)

WRAP_BOT = 720
QUICK_ACTIONS = [
    ("STATUS", "status sistem"),
    ("CUACA", "cuaca di Jakarta"),
    ("BERITA", "berita teknologi"),
    ("CATATAN", "daftar catatan"),
    ("TUGAS", "daftar tugas"),
    ("KEAMANAN", "audit keamanan"),
    ("RUMAH", "status rumah"),
    ("BANTUAN", "bantuan"),
]


def _clean(text: str) -> str:
    """Bersihkan markdown ringan untuk tampilan terminal."""
    text = text or ""
    text = re.sub(r"```.*?```", "[kode]", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"[*_~]{1,3}", "", text)
    return text.strip()


def _probe_network() -> bool:
    for url in (
        "https://www.google.com/generate_204",
        "https://connectivitycheck.gstatic.com/generate_204",
    ):
        try:
            res = requests.get(url, timeout=3)
            if res.status_code < 500:
                return True
        except requests.RequestException:
            continue
    return False


# ======================================================================
#  Widget animasi
# ======================================================================
class ArcReactor(tk.Canvas):
    """Reaktor busur NURA: cincin berputar, pulsa inti, partikel orbit."""

    def __init__(self, master: Any, size: int = 190, online: bool = True):
        super().__init__(
            master, width=size, height=size, bg=BG_SIDE,
            highlightthickness=0, bd=0,
        )
        self.size = size
        self.cx = size / 2
        self.cy = size / 2
        self.angle = 0.0
        self.pulse = 0.0
        self.online = online
        self._job: str | None = None
        self._tick()

    def set_online(self, online: bool) -> None:
        self.online = bool(online)

    def stop(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:  # noqa: BLE001
                pass
            self._job = None

    def _tick(self) -> None:
        self.delete("all")
        self._draw()
        self.angle = (self.angle + 2.2) % 360
        self.pulse += 0.13
        self._job = self.after(45, self._tick)

    def _draw(self) -> None:
        cx, cy = self.cx, self.cy
        accent = CYAN if self.online else FAINT
        glow = CYAN_DARK if self.online else LINE
        breathe = (math.sin(self.pulse) + 1) / 2

        # cincin glow bertingkat
        for radius, width, color in (
            (92, 12, "#041820"),
            (92, 7, glow),
            (92, 2, accent),
            (80, 1, LINE),
            (66, 1, LINE_SOFT),
        ):
            self.create_oval(
                cx - radius, cy - radius, cx + radius, cy + radius,
                outline=color, width=width,
            )

        # tick ring
        ticks = 72
        for i in range(ticks):
            a = math.radians(i * (360 / ticks) - 90)
            outer = 87 if i % 6 == 0 else 84
            inner = 78
            color = accent if i % 6 == 0 else LINE
            self.create_line(
                cx + inner * math.cos(a), cy + inner * math.sin(a),
                cx + outer * math.cos(a), cy + outer * math.sin(a),
                fill=color, width=1,
            )

        # busur berputar
        arcs = (
            (72, 8, 70, 2, accent, 1.0),
            (72, 150, 42, 1, CYAN_DIM, -1.0),
            (58, 210, 96, 3, CYAN_DIM, 1.0),
            (58, 40, 24, 1, accent, -1.6),
            (44, 300, 120, 1, glow, 1.2),
        )
        for radius, start, extent, width, color, speed in arcs:
            a = self.angle * speed + start
            self.create_arc(
                cx - radius, cy - radius, cx + radius, cy + radius,
                start=a, extent=extent, style="arc", outline=color, width=width,
            )

        # partikel orbit
        for i, (radius, speed, size) in enumerate(
            ((76, 1.7, 2), (76, 1.7, 2), (62, -2.4, 2), (98, 0.9, 1))
        ):
            a = math.radians(self.angle * speed + i * 91)
            x = cx + radius * math.cos(a)
            y = cy + radius * math.sin(a)
            self.create_oval(
                x - size, y - size, x + size, y + size,
                fill=accent, outline="",
            )

        # inti berdenyut
        core = 30 + 4 * breathe
        for radius, color in (
            (core + 16, "#041a22"),
            (core + 10, "#062d39"),
            (core + 6, glow),
            (core, CYAN_DIM if self.online else FAINT),
        ):
            self.create_oval(
                cx - radius, cy - radius, cx + radius, cy + radius,
                fill=color, outline="",
            )
        bright = 12 + 3 * breathe
        self.create_oval(
            cx - bright, cy - bright, cx + bright, cy + bright,
            fill=CYAN if self.online else FAINT, outline="",
        )
        self.create_oval(
            cx - 4, cy - 4, cx + 4, cy + 4,
            fill="#e9fdff" if self.online else FAINT, outline="",
        )


class RadarSweep(tk.Canvas):
    """Radar pemindaian dengan jejak sapuan dan sinyal."""

    def __init__(self, master: Any, width: int = 210, height: int = 150):
        super().__init__(
            master, width=width, height=height, bg=PANEL,
            highlightthickness=0, bd=0,
        )
        self.w = width
        self.h = height
        self.cx = width / 2
        self.cy = height / 2
        self.radius = min(width, height) / 2 - 12
        self.angle = 0.0
        self.online = True
        rng = random.Random(7)
        self.signals = [
            (rng.uniform(0, 360), rng.uniform(0.25, 0.92), rng.uniform(0.6, 1.0))
            for _ in range(9)
        ]
        self._job: str | None = None
        self._tick()

    def stop(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:  # noqa: BLE001
                pass
            self._job = None

    def _tick(self) -> None:
        self.delete("all")
        self._draw()
        self.angle = (self.angle + 7) % 360
        self._job = self.after(55, self._tick)

    def _draw(self) -> None:
        cx, cy, r = self.cx, self.cy, self.radius
        accent = CYAN if self.online else FAINT

        for frac, color in ((1.0, LINE), (0.66, LINE_SOFT), (0.33, LINE_SOFT)):
            self.create_oval(
                cx - r * frac, cy - r * frac, cx + r * frac, cy + r * frac,
                outline=color, width=1,
            )
        self.create_line(cx - r, cy, cx + r, cy, fill=LINE_SOFT)
        self.create_line(cx, cy - r, cx, cy + r, fill=LINE_SOFT)

        # jejak sapuan
        for offset, color, width in (
            (0, accent, 2), (8, CYAN_DIM, 2), (16, CYAN_DARK, 1),
            (24, "#07222c", 1), (32, "#061922", 1),
        ):
            self.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=self.angle - offset, extent=7, style="arc",
                outline=color, width=width,
            )

        # sinyal
        for angle, dist, power in self.signals:
            delta = abs((self.angle - angle) % 360)
            if delta > 180:
                delta = 360 - delta
            intensity = max(0.0, 1.0 - delta / 70) * power
            a = math.radians(angle)
            x = cx + r * dist * math.cos(a)
            y = cy + r * dist * math.sin(a)
            if intensity > 0.15:
                self.create_oval(
                    x - 3, y - 3, x + 3, y + 3,
                    fill=accent if intensity > 0.6 else CYAN_DIM, outline="",
                )
            else:
                self.create_oval(x - 1, y - 1, x + 1, y + 1, fill=LINE, outline="")

        self.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="")


class Waveform(tk.Canvas):
    """Visualizer gelombang suara di bawah kolom chat."""

    BARS = 40

    def __init__(self, master: Any, height: int = 42):
        super().__init__(
            master, height=height, bg=PANEL, highlightthickness=0, bd=0,
        )
        self.h = height
        self.phase = 0.0
        self.level = 0.12
        self._job: str | None = None
        self._tick()

    def set_level(self, level: float) -> None:
        self.level = max(0.05, min(1.0, level))

    def stop(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:  # noqa: BLE001
                pass
            self._job = None

    def _tick(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 200)
        mid = self.h / 2
        gap = 2
        bar_w = max(2, (w - self.BARS * gap) / self.BARS)

        self.create_line(0, mid, w, mid, fill=LINE_SOFT)
        for i in range(self.BARS):
            wave = abs(math.sin(self.phase + i * 0.42))
            height = 3 + wave * (self.h - 12) * self.level
            x = i * (bar_w + gap)
            color = CYAN if wave > 0.55 else CYAN_DIM
            self.create_rectangle(
                x, mid - height / 2, x + bar_w, mid + height / 2,
                fill=color, outline="",
            )
        self.phase += 0.24
        self._job = self.after(50, self._tick)


class SegBar(tk.Canvas):
    """Bar telemetri bersegmen."""

    SEGMENTS = 26

    def __init__(self, master: Any, width: int = 170, height: int = 12):
        super().__init__(
            master, width=width, height=height, bg=PANEL,
            highlightthickness=0, bd=0,
        )
        self.w = width
        self.h = height
        self.value = 0.0
        self.set(0)

    def set(self, percent: float) -> None:
        self.value = max(0.0, min(100.0, float(percent)))
        self.delete("all")
        gap = 2
        seg_w = max(2, (self.w - self.SEGMENTS * gap) / self.SEGMENTS)
        lit = int(round(self.SEGMENTS * self.value / 100))
        for i in range(self.SEGMENTS):
            x = i * (seg_w + gap)
            if i < lit:
                if self.value >= 90:
                    color = RED
                elif self.value >= 75:
                    color = AMBER
                else:
                    color = CYAN
            else:
                color = LINE_SOFT
            self.create_rectangle(
                x, 1, x + seg_w, self.h - 1, fill=color, outline="",
            )


class SweepLine(tk.Canvas):
    """Garis pemindai tipis di bawah header."""

    def __init__(self, master: Any):
        super().__init__(
            master, height=3, bg=BG, highlightthickness=0, bd=0,
        )
        self.pos = 0.0
        self._job: str | None = None
        self._tick()

    def stop(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:  # noqa: BLE001
                pass
            self._job = None

    def _tick(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 400)
        self.create_line(0, 1, w, 1, fill=LINE)
        x = (self.pos % 1.0) * w
        seg = 120
        for i, alpha in enumerate((0.12, 0.3, 1.0)):
            length = seg * (1 - i * 0.35)
            color = (LINE, CYAN_DIM, CYAN)[i]
            self.create_line(
                max(0, x - length * (i + 1)), 1, x, 1,
                fill=color, width=1,
            )
        self.pos += 0.012
        self._job = self.after(40, self._tick)


# ======================================================================
#  GUI utama
# ======================================================================
class NuraGUI:
    def __init__(self, assistant: Assistant):
        self.assistant = assistant
        self.busy = False
        self.online_mode = True
        self._mode_busy = False
        self._net_online: bool | None = None
        self._thinking = False
        self._mic_stop: threading.Event | None = None
        self._mic_auto = False
        self._auto_resume = threading.Event()

        self._ui_queue: queue.Queue[Any] = queue.Queue()
        self._confirm_event: threading.Event | None = None
        self._start = time.time()

        self._tw_queue: deque[str] = deque()
        self._tw_active = False
        self._tw_job: str | None = None
        self._tw_text = ""
        self._tw_pos = 0

        self._history: list[str] = []
        self._history_idx = 0

        self._state_path = Path(assistant.config.data_dir) / "ui_state.json"
        saved = self._load_state()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.root = ctk.CTk()
        self.root.title("N.U.R.A. · Neural Unified Response Assistant")
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(1240, max(1000, screen_w - 60))
        win_h = min(840, max(640, screen_h - 40))
        self.root.geometry(f"{win_w}x{win_h}")
        self.root.minsize(min(1000, win_w), min(620, win_h))
        self.root.configure(fg_color=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.root.grid_rowconfigure(2, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        self._init_fonts()
        self._build_header()
        self._build_sweep()
        self._build_body()
        self._build_footer()
        self._wire_assistant()
        self._bind_keys()

        self._apply_mode(bool(saved.get("online", True)), announce=False)
        self._refresh_status()

        self._build_boot()
        self._poll_queue()
        self._tick_clock()
        self._tick_telemetry()
        self._schedule_net_check(initial=True)

    # ------------------------------------------------------------------
    def _init_fonts(self) -> None:
        self.font_brand = ctk.CTkFont(*FONT_BRAND)
        self.font_h1 = ctk.CTkFont(*FONT_H1)
        self.font_h2 = ctk.CTkFont(*FONT_H2)
        self.font_label = ctk.CTkFont(*FONT_LABEL)
        self.font_data = ctk.CTkFont(*FONT_DATA)
        self.font_mono = ctk.CTkFont(*FONT_MONO)
        self.font_body = ctk.CTkFont(*FONT_BODY)
        self.font_btn = ctk.CTkFont(*FONT_BTN)

    # ------------------------------------------------------------------
    # Header
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self.root, height=64, fg_color=BG, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        header.grid_columnconfigure(1, weight=1)

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=(22, 0), pady=(7, 3))

        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(anchor="w")
        ctk.CTkLabel(
            row, text="N.U.R.A.", font=self.font_brand, text_color=CYAN,
        ).pack(side="left")
        ctk.CTkLabel(
            row, text="v2.0", font=self.font_label, text_color=GOLD,
        ).pack(side="left", padx=(8, 0), pady=(12, 0))
        ctk.CTkLabel(
            left, text="NEURAL UNIFIED RESPONSE ASSISTANT",
            font=("Consolas", 9), text_color=DIM, anchor="w",
        ).pack(anchor="w", pady=(0, 0))

        chips = ctk.CTkFrame(header, fg_color="transparent")
        chips.grid(row=0, column=1, sticky="e", padx=(0, 14))
        self.chip_net = self._chip(chips, "NET · …", DIM, 104)
        self.chip_mode = self._chip(chips, "MODE · ONLINE", GREEN, 132)
        self.chip_llm = self._chip(chips, "LLM · …", DIM, 118)
        self.chip_voice = self._chip(chips, "VOICE · ON", CYAN, 108)

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=2, sticky="e", padx=(0, 20))
        self.clock_label = ctk.CTkLabel(
            actions, text="--:--:--", font=("Consolas", 13, "bold"),
            text_color=CYAN,
        )
        self.clock_label.pack(side="right", padx=(12, 0))
        self._hud_button(actions, "SKILLS", self._show_skills, 74)
        self._hud_button(actions, "PENGATURAN", self._open_settings, 96)
        self._hud_button(actions, "BERSIHKAN", self._clear_chat, 88)
        self.voice_btn = self._hud_button(
            actions, "VOICE ON", self._toggle_voice, 86,
        )

    def _chip(self, parent: Any, text: str, color: str, width: int) -> ctk.CTkLabel:
        frame = ctk.CTkFrame(
            parent, fg_color=PANEL_2, corner_radius=8,
            border_width=1, border_color=LINE, height=28,
        )
        frame.pack(side="left", padx=3)
        label = ctk.CTkLabel(
            frame, text=text, font=("Consolas", 9, "bold"),
            text_color=color, width=width, height=26,
        )
        label.pack(padx=6, pady=0)
        return label

    def _hud_button(
        self, parent: Any, text: str, command: Any, width: int = 80,
    ) -> ctk.CTkButton:
        btn = ctk.CTkButton(
            parent, text=text, command=command, width=width, height=28,
            corner_radius=6, fg_color=PANEL_2, hover_color=PANEL_3,
            border_width=1, border_color=LINE, text_color=DIM,
            font=("Consolas", 9, "bold"),
        )
        btn.pack(side="right", padx=3)
        return btn

    def _build_sweep(self) -> None:
        self.sweep = SweepLine(self.root)
        self.sweep.grid(row=1, column=0, sticky="ew")

    # ------------------------------------------------------------------
    # Body
    def _build_body(self) -> None:
        body = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        body.grid(row=2, column=0, sticky="nsew", padx=14, pady=(6, 0))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        self._build_left(body)
        self._build_center(body)
        self._build_right(body)

    def _build_left(self, parent: Any) -> None:
        side = ctk.CTkFrame(
            parent, width=252, corner_radius=14, fg_color=PANEL,
            border_width=1, border_color=LINE,
        )
        side.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        side.grid_propagate(False)
        side.pack_propagate(False)

        ctk.CTkLabel(
            side, text="NURA CORE", font=self.font_label, text_color=DIM,
        ).pack(anchor="w", padx=18, pady=(14, 0))

        self.reactor = ArcReactor(side, size=184, online=True)
        self.reactor.pack(pady=(2, 0))

        ctk.CTkLabel(
            side, text="NEURAL CORE · STABLE", font=("Consolas", 9),
            text_color=CYAN_DIM,
        ).pack(pady=(0, 8))

        self.mode_btn = ctk.CTkButton(
            side, text="◉  ONLINE MODE", command=self._toggle_online,
            height=42, corner_radius=9, fg_color=PANEL_2,
            hover_color=PANEL_3, border_width=1, border_color=GREEN,
            text_color=GREEN, font=("Bahnschrift", 13, "bold"),
        )
        self.mode_btn.pack(fill="x", padx=16)

        self.mode_sub = ctk.CTkLabel(
            side, text="INTERNET · NEURAL TTS · LLM",
            font=("Consolas", 8), text_color=DIM,
        )
        self.mode_sub.pack(pady=(4, 8))

        self.ai_btn = ctk.CTkButton(
            side, text="⚙  HUBUNGKAN AI ONLINE", command=self._open_ai_dialog,
            height=30, corner_radius=7, fg_color="transparent",
            hover_color=PANEL_2, border_width=1, border_color=LINE,
            text_color=GOLD, font=("Consolas", 9, "bold"),
        )
        self.ai_btn.pack(fill="x", padx=16)

        ctk.CTkFrame(side, height=1, fg_color=LINE).pack(fill="x", padx=16, pady=10)

        ctk.CTkLabel(
            side, text="QUICK COMMAND", font=self.font_label, text_color=DIM,
        ).pack(anchor="w", padx=18, pady=(0, 2))

        quick = ctk.CTkFrame(side, fg_color="transparent")
        quick.pack(fill="x", padx=12)
        quick.grid_columnconfigure((0, 1), weight=1, uniform="quick")
        for index, (label, command) in enumerate(QUICK_ACTIONS):
            ctk.CTkButton(
                quick, text=f"▸ {label}",
                command=lambda c=command: self._send_text(c),
                height=26, corner_radius=5, fg_color="transparent",
                hover_color=PANEL_2, border_width=0,
                text_color=TEXT, font=("Consolas", 9), anchor="w",
            ).grid(
                row=index // 2, column=index % 2, sticky="ew",
                padx=(0, 2) if index % 2 == 0 else (2, 0), pady=1,
            )

        ctk.CTkLabel(
            side, text="v2.0 · SECURE INTERFACE", font=("Consolas", 8),
            text_color=FAINT,
        ).pack(side="bottom", pady=10)

    def _build_center(self, parent: Any) -> None:
        center = ctk.CTkFrame(parent, fg_color="transparent")
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_rowconfigure(1, weight=1)
        center.grid_columnconfigure(0, weight=1)

        # --- judul log
        head = ctk.CTkFrame(center, fg_color="transparent", height=30)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(
            head, text="// COMMUNICATION LOG", font=self.font_h2,
            text_color=CYAN,
        ).pack(side="left", padx=4)
        self.log_state = ctk.CTkLabel(
            head, text="● LIVE", font=("Consolas", 9, "bold"),
            text_color=GREEN,
        )
        self.log_state.pack(side="right", padx=4)

        # --- area chat
        chat_wrap = ctk.CTkFrame(
            center, corner_radius=14, fg_color=PANEL,
            border_width=1, border_color=LINE,
        )
        chat_wrap.grid(row=1, column=0, sticky="nsew")
        chat_wrap.grid_rowconfigure(0, weight=1)
        chat_wrap.grid_columnconfigure(0, weight=1)

        self.chat = tk.Text(
            chat_wrap, bg=PANEL, fg=TEXT, insertbackground=CYAN,
            selectbackground=CYAN_DARK, selectforeground="#e9fdff",
            relief="flat", bd=0, padx=16, pady=12, wrap="word",
            font=("Consolas", 11), spacing1=2, spacing3=2,
            cursor="arrow",
        )
        self.chat.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        self.chat_scroll = ctk.CTkScrollbar(
            chat_wrap, command=self.chat.yview, width=12,
            fg_color=PANEL, button_color=LINE, button_hover_color=CYAN_DIM,
        )
        self.chat_scroll.grid(row=0, column=1, sticky="ns", padx=(0, 6), pady=8)
        self.chat.configure(yscrollcommand=self.chat_scroll.set)

        self.chat.tag_configure("time", foreground=FAINT, font=("Consolas", 9))
        self.chat.tag_configure(
            "user_h", foreground=CYAN, font=("Consolas", 10, "bold"),
        )
        self.chat.tag_configure(
            "user", foreground="#bfe9ff", font=("Consolas", 11), spacing3=10,
        )
        self.chat.tag_configure(
            "nura_h", foreground=GOLD, font=("Consolas", 10, "bold"),
        )
        self.chat.tag_configure(
            "nura", foreground=TEXT, font=("Consolas", 11), spacing3=10,
        )
        self.chat.tag_configure(
            "sys", foreground=DIM, font=("Consolas", 9), spacing3=6,
        )
        self.chat.tag_configure(
            "ok", foreground=GREEN, font=("Consolas", 9), spacing3=6,
        )
        self.chat.tag_configure(
            "warn", foreground=AMBER, font=("Consolas", 9), spacing3=6,
        )
        self.chat.tag_configure(
            "err", foreground=RED, font=("Consolas", 9), spacing3=6,
        )
        self.chat.configure(state="disabled")

        # --- waveform
        self.wave = Waveform(chat_wrap, height=40)
        self.wave.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 2))

        # --- input
        composer = ctk.CTkFrame(center, fg_color="transparent")
        composer.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        composer.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            composer, text="›", font=("Consolas", 22, "bold"), text_color=CYAN,
        ).grid(row=0, column=0, padx=(6, 8), sticky="w")

        box = ctk.CTkFrame(
            composer, fg_color=PANEL_2, corner_radius=10,
            border_width=1, border_color=LINE,
        )
        box.grid(row=0, column=1, sticky="ew")
        box.grid_columnconfigure(0, weight=1)

        self.entry = ctk.CTkEntry(
            box, placeholder_text="Perintah untuk NURA…",
            fg_color="transparent", border_width=0, height=42,
            text_color=TEXT, placeholder_text_color=FAINT,
            font=("Consolas", 12),
        )
        self.entry.grid(row=0, column=0, sticky="ew", padx=(12, 4), pady=6)
        self.entry.bind("<Return>", lambda _e: self._on_send())

        self.mic_btn = ctk.CTkButton(
            box, text="MIC", command=self._on_mic, width=52, height=32,
            corner_radius=7, fg_color=PANEL_3, hover_color=CYAN_DARK,
            border_width=1, border_color=LINE, text_color=CYAN,
            font=("Consolas", 9, "bold"),
        )
        self.mic_btn.grid(row=0, column=1, padx=4, pady=6)

        self.send_btn = ctk.CTkButton(
            box, text="KIRIM ▸", command=self._on_send, width=92, height=32,
            corner_radius=7, fg_color=CYAN, hover_color="#8af4ff",
            text_color="#02131a", font=("Bahnschrift", 11, "bold"),
        )
        self.send_btn.grid(row=0, column=2, padx=(2, 6), pady=6)

        self.footer_status = ctk.CTkLabel(
            center, text="SISTEM NOMINAL · AKSI BERBAHAYA PERLU KONFIRMASI",
            font=("Consolas", 8), text_color=FAINT, anchor="w",
        )
        self.footer_status.grid(row=3, column=0, sticky="ew", padx=6, pady=(4, 0))

    def _build_right(self, parent: Any) -> None:
        side = ctk.CTkFrame(
            parent, width=244, corner_radius=14, fg_color=PANEL,
            border_width=1, border_color=LINE,
        )
        side.grid(row=0, column=2, sticky="nse", padx=(12, 0))
        side.grid_propagate(False)
        side.pack_propagate(False)

        ctk.CTkLabel(
            side, text="TACTICAL SCAN", font=self.font_label, text_color=DIM,
        ).pack(anchor="w", padx=16, pady=(14, 2))
        self.radar = RadarSweep(side, width=212, height=148)
        self.radar.pack(padx=10)
        self.net_label = ctk.CTkLabel(
            side, text="SCANNING NETWORK…", font=("Consolas", 8, "bold"),
            text_color=DIM,
        )
        self.net_label.pack(pady=(0, 8))

        ctk.CTkFrame(side, height=1, fg_color=LINE).pack(fill="x", padx=14)

        ctk.CTkLabel(
            side, text="SYSTEM TELEMETRY", font=self.font_label, text_color=DIM,
        ).pack(anchor="w", padx=16, pady=(10, 4))

        self.tel_cpu, self.tel_cpu_val = self._telemetry_row(side, "CPU")
        self.tel_mem, self.tel_mem_val = self._telemetry_row(side, "RAM")
        self.tel_disk, self.tel_disk_val = self._telemetry_row(side, "DISK")

        ctk.CTkFrame(side, height=1, fg_color=LINE).pack(fill="x", padx=14, pady=(10, 8))

        ctk.CTkLabel(
            side, text="LINK STATUS", font=self.font_label, text_color=DIM,
        ).pack(anchor="w", padx=16, pady=(0, 4))

        self.link_mode = self._status_row(side, "MODE", "ONLINE")
        self.link_brain = self._status_row(side, "BRAIN", "OFFLINE")
        self.link_voice = self._status_row(side, "VOICE", "…")
        self.link_mem = self._status_row(side, "MEMORY", "0 MSG")
        self.link_integ = self._status_row(side, "INTEGR", "0/3")

        ctk.CTkButton(
            side, text="◼  HENTIKAN SUARA", command=self._stop_speaking,
            height=30, corner_radius=7, fg_color="transparent",
            hover_color=PANEL_2, border_width=1, border_color=LINE,
            text_color=RED, font=("Consolas", 9, "bold"),
        ).pack(side="bottom", fill="x", padx=14, pady=(0, 6))

        self.uptime_label = ctk.CTkLabel(
            side, text="UPTIME 00:00:00", font=("Consolas", 8),
            text_color=FAINT,
        )
        self.uptime_label.pack(side="bottom", pady=(0, 10))

    def _telemetry_row(self, parent: Any, label: str) -> tuple[SegBar, ctk.CTkLabel]:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=2)
        ctk.CTkLabel(
            row, text=label, font=("Consolas", 9), text_color=DIM, width=38,
            anchor="w",
        ).pack(side="left")
        value = ctk.CTkLabel(
            row, text="0%", font=("Consolas", 9), text_color=TEXT, width=34,
            anchor="e",
        )
        value.pack(side="right")
        bar = SegBar(row, width=132, height=10)
        bar.pack(side="right", padx=(0, 6))
        return bar, value

    def _status_row(self, parent: Any, key: str, value: str) -> ctk.CTkLabel:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=1)
        ctk.CTkLabel(
            row, text=key, font=("Consolas", 8), text_color=DIM, width=54,
            anchor="w",
        ).pack(side="left")
        label = ctk.CTkLabel(
            row, text=value, font=("Consolas", 8), text_color=TEXT,
            anchor="e", justify="right", wraplength=150,
        )
        label.pack(side="right", fill="x", expand=True)
        return label

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self.root, height=24, fg_color=BG, corner_radius=0)
        footer.grid(row=3, column=0, sticky="ew")
        footer.grid_propagate(False)
        ctk.CTkLabel(
            footer, text="N.U.R.A. v2.0 · NEURAL INTERFACE · MODE AMAN",
            font=("Consolas", 8), text_color=FAINT,
        ).pack(side="left", padx=20)
        ctk.CTkLabel(
            footer,
            text="[ESC] HENTIKAN SUARA   [CTRL+L] BERSIHKAN   [F1] SKILLS",
            font=("Consolas", 8), text_color=FAINT,
        ).pack(side="right", padx=20)

    # ------------------------------------------------------------------
    # Boot sequence
    def _build_boot(self) -> None:
        self.boot = tk.Canvas(
            self.root, bg=BG, highlightthickness=0, bd=0,
        )
        self.boot.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.boot.tk.call("raise", self.boot._w)
        self._boot_lines = [
            "NURA KERNEL v2.0 ............................ OK",
            "NEURAL CORE CALIBRATION ..................... OK",
            f"SKILL REGISTRY .............................. {len(self.assistant.registry.names())} MODUL",
            f"VOICE ENGINE ................................ {self.assistant.tts.describe()['label'].upper()}",
            f"BRAIN PROVIDER .............................. {self.assistant.brain.provider.upper()}",
            "SECURITY LAYER .............................. AKTIF",
            "ALL SYSTEMS NOMINAL. SELAMAT DATANG, BOS.",
        ]
        self._boot_i = 0
        self._boot_angle = 0.0
        self._boot_start = time.time()
        self._boot_tick()

    def _boot_tick(self) -> None:
        try:
            w = self.boot.winfo_width()
            h = self.boot.winfo_height()
        except Exception:  # noqa: BLE001
            w, h = 1240, 810
        if w < 50:
            w, h = 1240, 810

        self.boot.delete("all")
        cx, cy = w / 2, h / 2 - 60
        accent = CYAN

        # cincin boot
        for radius, width, color in (
            (118, 1, LINE),
            (104, 1, LINE_SOFT),
            (88, 2, CYAN_DARK),
        ):
            self.boot.create_oval(
                cx - radius, cy - radius, cx + radius, cy + radius,
                outline=color, width=width,
            )
        for i in range(3):
            angle = self._boot_angle * (1 + i * 0.4) + i * 120
            self.boot.create_arc(
                cx - 88, cy - 88, cx + 88, cy + 88,
                start=angle, extent=56, style="arc",
                outline=accent if i == 0 else CYAN_DIM,
                width=3 if i == 0 else 1,
            )
        self.boot.create_oval(
            cx - 6, cy - 6, cx + 6, cy + 6, fill=accent, outline="",
        )

        self.boot.create_text(
            cx, cy - 160, text="N.U.R.A.", fill=CYAN,
            font=("Bahnschrift SemiBold", 34),
        )
        self.boot.create_text(
            cx, cy - 128, text="NEURAL UNIFIED RESPONSE ASSISTANT",
            fill=DIM, font=("Consolas", 9),
        )

        # baris boot
        elapsed = time.time() - self._boot_start
        reveal = min(len(self._boot_lines), int(elapsed / 0.22) + 1)
        y = cy + 134
        for i in range(reveal):
            color = GREEN if i == len(self._boot_lines) - 1 else DIM
            self.boot.create_text(
                cx - 220, y + i * 19, text=self._boot_lines[i],
                fill=color, font=("Consolas", 9), anchor="w",
            )

        # progress
        progress = min(1.0, elapsed / 1.9)
        bar_w = 440
        self.boot.create_line(
            cx - bar_w / 2, cy + 122, cx + bar_w / 2, cy + 122, fill=LINE,
        )
        self.boot.create_line(
            cx - bar_w / 2, cy + 122,
            cx - bar_w / 2 + bar_w * progress, cy + 122,
            fill=CYAN, width=2,
        )

        self._boot_angle = (self._boot_angle + 4) % 360
        if elapsed < 2.2:
            self.root.after(45, self._boot_tick)
        else:
            try:
                self.boot.destroy()
            except Exception:  # noqa: BLE001
                pass
            self._welcome()

    def _welcome(self) -> None:
        self._sys("KONEKSI AMAN TERBENTUK · SEMUA SISTEM SIAP", "ok")
        self._type_reply(
            "Halo Bos. NURA aktif dan siap membantu.\n"
            "Ketik perintah, klik quick command di kiri, atau tekan MIC untuk mode suara otomatis "
            "(langsung memproses setiap kali ada suara).\n"
            "Ketik 'bantuan' untuk melihat semua kemampuan."
        )

    # ------------------------------------------------------------------
    def _wire_assistant(self) -> None:
        self.assistant.notifier = self._notify
        self.assistant.log_handler = self._log
        self.assistant.confirm_handler = self._confirm

    def _bind_keys(self) -> None:
        self.root.bind("<Escape>", lambda _e: self._stop_speaking())
        self.root.bind("<Control-l>", lambda _e: self._clear_chat())
        self.root.bind("<F1>", lambda _e: self._show_skills())
        self.entry.bind("<Up>", self._history_prev)
        self.entry.bind("<Down>", self._history_next)

    # ------------------------------------------------------------------
    # Queue thread-safe
    def _post(self, fn: Any, *args: Any) -> None:
        self._ui_queue.put((fn, args))

    def _poll_queue(self) -> None:
        try:
            while True:
                fn, args = self._ui_queue.get_nowait()
                try:
                    fn(*args)
                except Exception as exc:  # noqa: BLE001
                    self._sys(f"UI error: {exc}", "err")
        except queue.Empty:
            pass
        self.root.after(60, self._poll_queue)

    # ------------------------------------------------------------------
    # Log percakapan
    def _chat_insert(self, text: str, *tags: str) -> None:
        self.chat.configure(state="normal")
        if tags:
            self.chat.insert("end", text, tags)
        else:
            self.chat.insert("end", text)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _sys(self, text: str, kind: str = "sys") -> None:
        self._flush_typing()
        ts = datetime.now().strftime("%H:%M:%S")
        self.chat.configure(state="normal")
        self.chat.insert("end", f"[{ts}] ", "time")
        self.chat.insert("end", f"— {text} —\n\n", kind)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _append_user(self, text: str) -> None:
        self._flush_typing()
        ts = datetime.now().strftime("%H:%M:%S")
        self.chat.configure(state="normal")
        self.chat.insert("end", f"[{ts}] ", "time")
        self.chat.insert("end", "KAMU\n", "user_h")
        self.chat.insert("end", text.rstrip() + "\n\n", "user")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _type_reply(self, text: str) -> None:
        text = _clean(text)
        if not text:
            return
        self._tw_queue.append(text)
        if not self._tw_active:
            self._tw_start()

    def _tw_start(self) -> None:
        if not self._tw_queue:
            self._tw_active = False
            return
        self._tw_active = True
        text = self._tw_queue.popleft()
        ts = datetime.now().strftime("%H:%M:%S")
        self.chat.configure(state="normal")
        self.chat.insert("end", f"[{ts}] ", "time")
        self.chat.insert("end", "NURA\n", "nura_h")
        self.chat.configure(state="disabled")
        self._tw_text = text
        self._tw_pos = 0
        self._tw_step()

    def _tw_step(self) -> None:
        if not self._tw_active:
            return
        remaining = len(self._tw_text) - self._tw_pos
        if remaining <= 0:
            self._chat_insert("\n\n", "nura")
            self._tw_active = False
            if self._tw_queue:
                self._tw_job = self.root.after(140, self._tw_start)
            else:
                self._tw_job = None
            return

        size = max(1, min(6, remaining // 50 + 1))
        chunk = self._tw_text[self._tw_pos:self._tw_pos + size]
        self._tw_pos += size
        self._chat_insert(chunk, "nura")
        self._tw_job = self.root.after(16, self._tw_step)

    def _cancel_typing(self) -> None:
        if self._tw_job is not None:
            try:
                self.root.after_cancel(self._tw_job)
            except Exception:  # noqa: BLE001
                pass
        self._tw_job = None
        self._tw_active = False
        self._tw_queue.clear()

    def _flush_typing(self) -> None:
        """Selesaikan balasan yang sedang diketik sebelum baris baru masuk."""
        if not self._tw_active:
            return
        remaining = self._tw_text[self._tw_pos:]
        if remaining:
            self._chat_insert(remaining, "nura")
        self._chat_insert("\n\n", "nura")
        if self._tw_job is not None:
            try:
                self.root.after_cancel(self._tw_job)
            except Exception:  # noqa: BLE001
                pass
            self._tw_job = None
        self._tw_active = False
        if self._tw_queue:
            self._tw_job = self.root.after(120, self._tw_start)

    # ------------------------------------------------------------------
    # Kirim pesan
    def _send_text(self, text: str) -> None:
        text = (text or "").strip()
        if not text or self.busy:
            return
        self._history.append(text)
        self._history_idx = len(self._history)
        self._append_user(text)
        self._start_work(text)

    def _on_send(self) -> None:
        if self.busy:
            return
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self._send_text(text)

    def _start_work(self, text: str) -> None:
        self.busy = True
        self._thinking = True
        self.send_btn.configure(state="disabled")
        if not self._mic_auto:
            self.mic_btn.configure(state="disabled")
        self.log_state.configure(text="● PROCESSING", text_color=AMBER)
        self.footer_status.configure(
            text="NURA SEDANG MENGANALISIS PERMINTAAN …", text_color=AMBER,
        )
        threading.Thread(target=self._work, args=(text,), daemon=True).start()

    def _work(self, text: str) -> None:
        try:
            reply = self.assistant.handle(text)
        except Exception as exc:  # noqa: BLE001
            reply = f"Maaf, terjadi kesalahan: {exc}"
        self._post(self._finish_work, reply)

    def _finish_work(self, reply: str) -> None:
        self.busy = False
        self._thinking = False
        self.send_btn.configure(state="normal")
        self.mic_btn.configure(state="normal")
        self.log_state.configure(text="● LIVE", text_color=GREEN)
        self.footer_status.configure(
            text="SISTEM NOMINAL · AKSI BERBAHAYA PERLU KONFIRMASI",
            text_color=FAINT,
        )
        self._type_reply(reply)
        if self.assistant.tts.enabled and reply.strip():
            self.assistant.speak(reply)
        self.entry.focus_set()
        self._refresh_status()
        if self._mic_auto:
            self.footer_status.configure(
                text="MENDENGARKAN OTOMATIS · BICARA KAPAN SAJA",
                text_color=GREEN,
            )
            self._auto_resume.set()

    # ------------------------------------------------------------------
    def _history_prev(self, _event: Any) -> str:
        if not self._history:
            return "break"
        self._history_idx = max(0, self._history_idx - 1)
        self.entry.delete(0, "end")
        self.entry.insert(0, self._history[self._history_idx])
        return "break"

    def _history_next(self, _event: Any) -> str:
        if not self._history:
            return "break"
        self._history_idx = min(len(self._history), self._history_idx + 1)
        self.entry.delete(0, "end")
        if self._history_idx < len(self._history):
            self.entry.insert(0, self._history[self._history_idx])
        return "break"

    # ------------------------------------------------------------------
    # Mikrofon — mode suara otomatis (deteksi suara / VAD)
    def _on_mic(self) -> None:
        """Klik MIC = aktifkan/matikan mode dengar otomatis."""
        if self._mic_auto:
            self._stop_auto_listen()
            return
        if self.busy:
            return
        if not self.assistant.stt.enabled:
            self._sys("STT nonaktif. Aktifkan voice.stt_enabled di config.yaml.", "warn")
            return
        if not self.online_mode:
            self._sys("STT Google butuh internet. Aktifkan MODE ONLINE dulu.", "warn")
            return
        ok, info = self.assistant.stt.available()
        if not ok:
            self._sys(info, "warn")
            return
        self._mic_auto = True
        self._mic_stop = threading.Event()
        self.mic_btn.configure(
            state="normal", text="AUTO ●", fg_color="#052e1a",
            hover_color="#0b3d24", border_color=GREEN, text_color=GREEN,
        )
        self._sys(
            f"MODE SUARA OTOMATIS AKTIF ({info}). Bicara kapan saja; "
            "klik MIC lagi untuk berhenti.",
            "ok",
        )
        self.footer_status.configure(
            text="MENDENGARKAN OTOMATIS · BICARA KAPAN SAJA", text_color=GREEN,
        )
        threading.Thread(
            target=self._auto_listen_loop, args=(self._mic_stop,), daemon=True
        ).start()

    def _stop_auto_listen(self) -> None:
        self._mic_auto = False
        if self._mic_stop is not None:
            self._mic_stop.set()
        self._mic_stop = None
        self._auto_resume.set()      # lepaskan loop yang sedang menunggu
        self.mic_btn.configure(
            state="normal", text="MIC", fg_color=PANEL_3,
            hover_color=CYAN_DARK, border_color=LINE, text_color=CYAN,
        )
        self.footer_status.configure(
            text="SISTEM NOMINAL · AKSI BERBAHAYA PERLU KONFIRMASI",
            text_color=FAINT,
        )
        self._sys("Mode suara otomatis dimatikan.", "sys")

    def _auto_listen_loop(self, stop_event: threading.Event) -> None:
        """Dengar terus-menerus; olah otomatis setiap kali terdeteksi suara."""
        while not stop_event.is_set():
            # jangan merekam saat NURA memproses atau sedang bersuara (TTS)
            while (
                not stop_event.is_set()
                and (self.busy or self.assistant.tts.is_speaking())
            ):
                stop_event.wait(0.15)
            if stop_event.is_set():
                break
            stop_event.wait(0.15)         # jeda lebih pendek untuk mengejar gema TTS
            if stop_event.is_set():
                break
            # TTS bisa baru mulai setelah jeda; pastikan benar-benar selesai
            while (
                not stop_event.is_set()
                and (self.busy or self.assistant.tts.is_speaking())
            ):
                stop_event.wait(0.15)
            if stop_event.is_set():
                break
            try:
                heard = self.assistant.listen_once(stop_event=stop_event)
            except Exception as exc:  # noqa: BLE001
                if stop_event.is_set():
                    break
                self._post(self._auto_failed, str(exc))
                return
            if stop_event.is_set():
                break
            if not heard:
                continue
            self._auto_resume.clear()
            self._post(self._auto_heard, heard)
            self._auto_resume.wait()      # tunggu balasan selesai
            self._auto_resume.clear()

    def _auto_heard(self, heard: str) -> None:
        if not self._mic_auto or not heard or self.busy:
            self._auto_resume.set()
            return
        voice = self.assistant.stt.config
        if getattr(voice, "require_wake_word", False):
            wake = (getattr(voice, "wake_word", "") or "").lower()
            if wake and wake not in heard.lower():
                self._auto_resume.set()
                return
        self._append_user(heard)
        self._start_work(heard)

    def _auto_failed(self, message: str) -> None:
        self._mic_auto = False
        if self._mic_stop is not None:
            self._mic_stop.set()
        self._mic_stop = None
        self._auto_resume.set()
        self.mic_btn.configure(
            state="normal", text="MIC", fg_color=PANEL_3,
            hover_color=CYAN_DARK, border_color=LINE, text_color=CYAN,
        )
        self.footer_status.configure(
            text="SISTEM NOMINAL · AKSI BERBAHAYA PERLU KONFIRMASI",
            text_color=FAINT,
        )
        self._sys(f"Mode suara otomatis berhenti: {message}", "warn")

    # ------------------------------------------------------------------
    # Mode online / offline
    def _toggle_online(self) -> None:
        if self._mode_busy:
            return
        if self.online_mode:
            self._apply_mode(False, announce=True)
            return
        self._mode_busy = True
        self.mode_btn.configure(
            text="◌  MENGHUBUNGKAN …", state="disabled", text_color=AMBER,
            border_color=AMBER,
        )
        self.mode_sub.configure(text="MEMERIKSA JARINGAN …")
        threading.Thread(target=self._connect_online_work, daemon=True).start()

    def _connect_online_work(self) -> None:
        online = _probe_network()
        provider = "offline"
        if online:
            try:
                self.assistant.config.llm.provider = "auto"
                provider = self.assistant.brain.refresh_provider("auto")
            except Exception:  # noqa: BLE001
                provider = "offline"
        self._post(self._connect_online_done, online, provider)

    def _connect_online_done(self, online: bool, provider: str) -> None:
        self._mode_busy = False
        self.mode_btn.configure(state="normal")
        if online:
            self._apply_mode(True, announce=False, refresh=False, provider=provider)
            if provider == "offline":
                self._sys(
                    "MODE ONLINE AKTIF · internet, cuaca, berita, pencarian, dan "
                    "suara neural siap. Untuk obrolan AI bebas, klik HUBUNGKAN AI.",
                    "ok",
                )
            else:
                self._sys(
                    f"MODE ONLINE AKTIF · otak {self.assistant.brain.status()}.", "ok"
                )
        else:
            self._apply_mode(False, announce=False, refresh=True)
            self._sys(
                "TIDAK DAPAT TERHUBUNG KE INTERNET · NURA tetap di mode offline.", "warn"
            )

    def _apply_mode(
        self, online: bool, announce: bool = False, refresh: bool = True,
        provider: str | None = None,
    ) -> None:
        self.online_mode = bool(online)
        cfg = self.assistant.config
        if self.online_mode:
            cfg.llm.provider = "auto"
            cfg.voice.tts_engine = "auto"
        else:
            cfg.llm.provider = "offline"
            cfg.voice.tts_engine = "sapi"
            try:
                self.assistant.tts.stop()
            except Exception:  # noqa: BLE001
                pass

        if refresh:
            try:
                self.assistant.brain.refresh_provider(cfg.llm.provider)
            except Exception:  # noqa: BLE001
                pass

        if self.online_mode:
            self.mode_btn.configure(
                text="◉  ONLINE MODE", text_color=GREEN, border_color=GREEN,
                state="normal",
            )
            self.mode_sub.configure(
                text="INTERNET · NEURAL TTS · LLM",
                text_color=DIM,
            )
        else:
            self.mode_btn.configure(
                text="○  OFFLINE MODE", text_color=AMBER, border_color=AMBER,
                state="normal",
            )
            self.mode_sub.configure(
                text="LOKAL · SAPI · RULE ENGINE",
                text_color=AMBER,
            )

        self.reactor.set_online(self.online_mode)
        self.radar.online = self.online_mode
        self._save_state()
        self._refresh_status()

        if announce:
            if self.online_mode:
                self._sys(
                    f"MODE ONLINE · otak {self.assistant.brain.status()}.", "ok"
                )
            else:
                self._sys(
                    "MODE OFFLINE · rule engine lokal + SAPI. STT butuh internet.", "warn"
                )

    # ------------------------------------------------------------------
    # Dialog Hubungkan AI
    def _open_ai_dialog(self) -> None:
        win = ctk.CTkToplevel(self.root)
        win.title("Hubungkan AI Online")
        win.geometry("600x620")
        win.configure(fg_color=BG)
        win.transient(self.root)
        win.resizable(False, False)
        win.after(100, win.lift)
        try:
            win.grab_set()
        except Exception:  # noqa: BLE001
            pass

        ctk.CTkLabel(
            win, text="HUBUNGKAN AI ONLINE", font=self.font_h1, text_color=CYAN,
        ).pack(anchor="w", padx=24, pady=(20, 2))
        ctk.CTkLabel(
            win,
            text="Pilih penyedia gratis, lalu sesuaikan Base URL dan model bila perlu.",
            font=("Consolas", 9), text_color=DIM,
        ).pack(anchor="w", padx=24, pady=(0, 14))

        form = ctk.CTkFrame(win, fg_color=PANEL, corner_radius=12,
                            border_width=1, border_color=LINE)
        form.pack(fill="x", padx=20)

        def make_label(text: str, top: int = 10) -> None:
            ctk.CTkLabel(
                form, text=text, font=("Consolas", 9, "bold"),
                text_color=DIM, anchor="w",
            ).pack(fill="x", padx=14, pady=(top, 2))

        def make_combo(values: list[str],
                       variable: ctk.StringVar) -> ctk.CTkComboBox:
            box = ctk.CTkComboBox(
                form, values=values or [""], variable=variable,
                height=34, corner_radius=7, fg_color=PANEL_2,
                border_width=1, border_color=LINE, button_color=PANEL_3,
                button_hover_color=CYAN_DARK, text_color=TEXT,
                font=("Consolas", 10), dropdown_fg_color=PANEL_2,
                dropdown_hover_color=PANEL_3, dropdown_text_color=TEXT,
                dropdown_font=("Consolas", 10), state="normal",
            )
            box.pack(fill="x", padx=14)
            return box

        def make_entry(label_text: str, value: str, placeholder: str = "",
                       show: str | None = None) -> ctk.CTkEntry:
            make_label(label_text)
            entry = ctk.CTkEntry(
                form, height=34, corner_radius=7, fg_color=PANEL_2,
                border_width=1, border_color=LINE, text_color=TEXT,
                placeholder_text=placeholder, font=("Consolas", 10),
                show=show or "",
            )
            entry.pack(fill="x", padx=14)
            entry.insert(0, value)
            return entry

        cfg = self.assistant.config
        fallback = {
            "label": CUSTOM_LABEL, "mode": "openai", "base_url": "",
            "models": [], "needs_key": True, "note": "",
        }
        if (cfg.llm.provider or "").lower() == "ollama":
            start = by_label("Ollama · lokal") or fallback
            start_base, start_model = cfg.ollama.base_url, cfg.ollama.model
        else:
            start = by_base_url(cfg.llm.base_url) or fallback
            start_base, start_model = cfg.llm.base_url, cfg.llm.model

        provider_var = ctk.StringVar(value=start["label"])
        make_label("PROVIDER", 12)
        provider_menu = ctk.CTkOptionMenu(
            form, values=preset_labels(), variable=provider_var,
            height=34, corner_radius=7, fg_color=PANEL_2,
            button_color=PANEL_3, button_hover_color=CYAN_DARK,
            text_color=TEXT, font=("Consolas", 10),
        )
        provider_menu.pack(fill="x", padx=14)

        base_var = ctk.StringVar(value=start_base)
        make_label("BASE URL")
        base_combo = make_combo(base_urls(), base_var)

        model_var = ctk.StringVar(value=start_model)
        make_label("MODEL")
        model_combo = make_combo(list(start["models"]), model_var)

        key_entry = make_entry(
            "API KEY", cfg.llm.api_key, "sk-…", show="•",
        )

        note = ctk.CTkLabel(
            form, text="", font=("Consolas", 8), text_color=FAINT,
            wraplength=520, justify="left", anchor="w",
        )
        note.pack(fill="x", padx=14, pady=(6, 10))

        status = ctk.CTkLabel(
            win, text="", font=("Consolas", 9), text_color=DIM,
            wraplength=540, justify="left",
        )
        status.pack(fill="x", padx=24, pady=(12, 4))

        def show_note(text: str) -> None:
            note.configure(text=text or "")

        def sync_key(needs_key: bool, dummy: str = "") -> None:
            if needs_key:
                if key_entry.get().strip() in DUMMY_KEYS:
                    key_entry.delete(0, "end")
                key_entry.configure(state="normal")
                return
            key_entry.configure(state="disabled")
            if dummy:
                key_entry.configure(state="normal")
                key_entry.delete(0, "end")
                key_entry.insert(0, dummy)
                key_entry.configure(state="disabled")

        def apply_preset(preset: dict[str, Any]) -> None:
            base_var.set(str(preset.get("base_url") or ""))
            models = list(preset.get("models") or [])
            model_combo.configure(values=models or [""])
            model_var.set(models[0] if models else "")
            sync_key(
                bool(preset.get("needs_key", True)),
                str(preset.get("dummy_key") or ""),
            )
            show_note(str(preset.get("note") or ""))

        def on_provider(value: str) -> None:
            preset = by_label(value)
            if preset:
                apply_preset(preset)

        def on_base_url(value: str) -> None:
            preset = by_base_url(value)
            if preset:
                provider_var.set(str(preset["label"]))
                models = list(preset.get("models") or [])
                model_combo.configure(values=models or [""])
                model_var.set(models[0] if models else "")
                sync_key(
                    bool(preset.get("needs_key", True)),
                    str(preset.get("dummy_key") or ""),
                )
                show_note(str(preset.get("note") or ""))
            else:
                provider_var.set(CUSTOM_LABEL)
                sync_key(True)
                show_note("Base URL kustom · isi model sendiri.")

        provider_menu.configure(command=on_provider)
        base_combo.configure(command=on_base_url)
        sync_key(
            bool(start.get("needs_key", True)),
            str(start.get("dummy_key") or ""),
        )
        show_note(str(start.get("note") or ""))

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(8, 0))

        def save() -> None:
            base = base_var.get().strip().rstrip("/")
            model = model_var.get().strip()
            key = key_entry.get().strip()
            preset = by_base_url(base) or by_label(provider_var.get()) or {}
            is_ollama = str(preset.get("mode", "openai")) == "ollama"
            needs_key = bool(preset.get("needs_key", True))
            if not key and preset.get("dummy_key"):
                key = str(preset["dummy_key"])
            if not base or not model:
                status.configure(text="Base URL dan model wajib diisi.", text_color=RED)
                return
            if "{account_id}" in base:
                status.configure(
                    text="Ganti {account_id} dengan Account ID Cloudflare.",
                    text_color=RED,
                )
                return
            if needs_key and not key:
                status.configure(text="API key wajib untuk penyedia online.", text_color=RED)
                return

            values: dict[str, str] = {
                "NURA_PROVIDER": "ollama" if is_ollama else "openai",
            }
            if is_ollama:
                cfg.ollama.base_url = base
                cfg.ollama.model = model
                cfg.llm.provider = "ollama"
                values["NURA_OLLAMA_URL"] = base
                values["NURA_OLLAMA_MODEL"] = model
                self.assistant.brain._ollama_ok = None
            else:
                cfg.llm.base_url = base
                cfg.llm.model = model
                cfg.llm.api_key = key
                cfg.llm.provider = "auto"
                values["OPENAI_BASE_URL"] = base
                values["NURA_MODEL"] = model
                values["OPENAI_API_KEY"] = key
                self.assistant.brain._client = None
                self.assistant.brain._ollama_ok = None

            self._write_env(values)
            status.configure(text="Menyimpan & memeriksa koneksi…", text_color=AMBER)

            def work() -> None:
                provider = self.assistant.brain.refresh_provider(cfg.llm.provider)
                self._post(finish, provider)

            def finish(provider: str) -> None:
                if provider in ("openai", "ollama"):
                    status.configure(
                        text=f"Tersambung: {self.assistant.brain.status()}",
                        text_color=GREEN,
                    )
                    self._apply_mode(True, announce=False, refresh=False,
                                     provider=provider)
                    self._sys(
                        f"OTAK ONLINE TERSAMBUNG · {self.assistant.brain.status()}", "ok"
                    )
                else:
                    status.configure(
                        text=("Belum tersambung. Periksa API key / server Ollama, "
                              "lalu simpan lagi."),
                        text_color=RED,
                    )
                self._refresh_status()

            threading.Thread(target=work, daemon=True).start()

        ctk.CTkButton(
            btns, text="SIMPAN & SAMBUNGKAN", command=save, width=210,
            height=36, corner_radius=8, fg_color=CYAN, hover_color="#8af4ff",
            text_color="#02131a", font=("Bahnschrift", 11, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            btns, text="TUTUP", command=win.destroy, width=96, height=36,
            corner_radius=8, fg_color=PANEL_2, hover_color=PANEL_3,
            text_color=TEXT, font=("Bahnschrift", 11),
        ).pack(side="right")
        ctk.CTkLabel(
            win,
            text="Kunci disimpan di .env lokal. Jangan bagikan file .env.",
            font=("Consolas", 8), text_color=FAINT,
        ).pack(anchor="w", padx=24, pady=(8, 0))

    @staticmethod
    def _write_env(values: dict[str, str]) -> None:
        path = ROOT / ".env"
        lines: list[str] = []
        if path.exists():
            lines = path.read_text(encoding="utf-8").splitlines()
        keys = set(values)
        out: list[str] = []
        seen: set[str] = set()
        for line in lines:
            stripped = line.strip()
            if "=" in stripped and not stripped.startswith("#"):
                key = stripped.split("=", 1)[0].strip()
                if key in keys:
                    out.append(f"{key}={values[key]}")
                    seen.add(key)
                    continue
            out.append(line)
        for key in values:
            if key not in seen:
                out.append(f"{key}={values[key]}")
        path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Jaringan & telemetri
    def _schedule_net_check(self, initial: bool = False) -> None:
        def run() -> None:
            ok = _probe_network()
            self._post(self._net_result, ok, initial)

        threading.Thread(target=run, daemon=True).start()
        self.root.after(30000, self._schedule_net_check, False)

    def _net_result(self, ok: bool, initial: bool) -> None:
        self._net_online = ok
        if ok:
            self.chip_net.configure(text="NET · ONLINE", text_color=GREEN)
            self.net_label.configure(text="LINK STABLE · ENCRYPTED", text_color=GREEN)
        else:
            self.chip_net.configure(text="NET · OFFLINE", text_color=RED)
            self.net_label.configure(text="NO LINK · LOCAL MODE", text_color=RED)
            if initial and self.online_mode:
                self._apply_mode(False, announce=False, refresh=True)
                self._sys(
                    "TIDAK ADA INTERNET · beralih otomatis ke MODE OFFLINE.", "warn"
                )

    def _tick_telemetry(self) -> None:
        try:
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory().percent
            try:
                disk = psutil.disk_usage(str(self.assistant.config.data_dir)).percent
            except Exception:  # noqa: BLE001
                disk = 0.0
        except Exception:  # noqa: BLE001
            cpu = mem = disk = 0.0

        self.tel_cpu.set(cpu)
        self.tel_cpu_val.configure(text=f"{cpu:.0f}%")
        self.tel_mem.set(mem)
        self.tel_mem_val.configure(text=f"{mem:.0f}%")
        self.tel_disk.set(disk)
        self.tel_disk_val.configure(text=f"{disk:.0f}%")

        if self._thinking:
            self.wave.set_level(0.6)
        elif self.assistant.tts.is_speaking():
            self.wave.set_level(0.92)
        else:
            self.wave.set_level(0.12)

        self.root.after(1500, self._tick_telemetry)

    def _tick_clock(self) -> None:
        self.clock_label.configure(text=datetime.now().strftime("%H:%M:%S"))
        elapsed = int(time.time() - self._start)
        h, rem = divmod(elapsed, 3600)
        m, s = divmod(rem, 60)
        self.uptime_label.configure(text=f"UPTIME {h:02d}:{m:02d}:{s:02d}")
        self.root.after(1000, self._tick_clock)

    # ------------------------------------------------------------------
    # Status
    def _refresh_status(self) -> None:
        st = self.assistant.status()
        tts_info = self.assistant.tts.describe()
        provider = self.assistant.brain.provider

        self.chip_mode.configure(
            text=f"MODE · {'ONLINE' if self.online_mode else 'OFFLINE'}",
            text_color=GREEN if self.online_mode else AMBER,
        )
        self.chip_llm.configure(
            text=f"LLM · {provider.upper()}",
            text_color=CYAN if provider != "offline" else AMBER,
        )
        self.chip_voice.configure(
            text=f"VOICE · {'ON' if self.assistant.tts.enabled else 'OFF'}",
            text_color=CYAN if self.assistant.tts.enabled else FAINT,
        )
        self.voice_btn.configure(
            text=f"VOICE {'ON' if self.assistant.tts.enabled else 'OFF'}",
            text_color=CYAN if self.assistant.tts.enabled else DIM,
        )

        self.link_mode.configure(
            text="ONLINE" if self.online_mode else "OFFLINE",
            text_color=GREEN if self.online_mode else AMBER,
        )
        self.link_brain.configure(
            text=provider.upper(),
            text_color=CYAN if provider != "offline" else AMBER,
        )
        self.link_voice.configure(
            text=tts_info["label"],
            text_color=(AMBER if tts_info.get("indonesian") is False else GREEN)
            if self.assistant.tts.enabled else DIM,
        )

        mem = st.get("memory", "")
        first = mem.split("·")[0].strip() if mem else "0 pesan"
        self.link_mem.configure(text=first.upper())

        integ = self.assistant.config.integrations
        items = (
            bool(integ.telegram.enabled and integ.telegram.bot_token),
            bool(integ.whatsapp.enabled and integ.whatsapp.access_token),
            bool(integ.homeassistant.enabled and integ.homeassistant.token),
        )
        self.link_integ.configure(text=f"{sum(items)}/3 AKTIF")

    # ------------------------------------------------------------------
    # Voice
    def _toggle_voice(self) -> None:
        enabled = not self.assistant.tts.enabled
        self.assistant.tts.enabled = enabled
        if not enabled:
            self.assistant.tts.stop()
        self._refresh_status()
        if enabled:
            self.assistant.speak("Suara NURA aktif.")

    def _stop_speaking(self) -> None:
        try:
            self.assistant.tts.stop()
            self._sys("SUARA DIHENTIKAN", "warn")
        except Exception as exc:  # noqa: BLE001
            self._sys(f"Gagal menghentikan suara: {exc}", "err")

    # ------------------------------------------------------------------
    # Pengaturan (dashboard web: Audio)
    def _open_settings(self) -> None:
        import socket
        import webbrowser

        api = self.assistant.config.integrations.api
        host = api.host if api.host not in ("0.0.0.0", "::") else "127.0.0.1"
        url = f"http://{host}:{api.port}/#pengaturan"

        def reachable() -> bool:
            try:
                with socket.create_connection((host, api.port), timeout=0.4):
                    return True
            except OSError:
                return False

        def worker() -> None:
            if not reachable():
                try:
                    import uvicorn

                    from ..server import create_app

                    cfg = uvicorn.Config(
                        create_app(self.assistant), host=api.host,
                        port=api.port, log_level="warning",
                    )
                    server = uvicorn.Server(cfg)
                    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
                    threading.Thread(
                        target=server.run, name="nura-api", daemon=True
                    ).start()
                    for _ in range(50):
                        time.sleep(0.1)
                        if reachable():
                            break
                except Exception as exc:  # noqa: BLE001
                    self._post(self._sys, f"API pengaturan gagal dimulai: {exc}", "err")
                    return
            webbrowser.open(url)

        self._sys("Membuka halaman pengaturan di browser…", "sys")
        threading.Thread(target=worker, name="nura-settings", daemon=True).start()

    # ------------------------------------------------------------------
    # Skill & bersihkan
    def _show_skills(self) -> None:
        win = ctk.CTkToplevel(self.root)
        win.title("Skill NURA")
        win.geometry("840x660")
        win.configure(fg_color=BG)
        win.transient(self.root)
        win.after(120, win.lift)

        head = ctk.CTkFrame(win, fg_color="transparent")
        head.pack(fill="x", padx=24, pady=(18, 6))
        ctk.CTkLabel(
            head, text="// SKILL REGISTRY", font=self.font_h1, text_color=CYAN,
        ).pack(side="left")
        ctk.CTkLabel(
            head, text=f"{len(self.assistant.registry.names())} MODUL",
            font=("Consolas", 9), text_color=DIM,
        ).pack(side="right")

        scroll = ctk.CTkScrollableFrame(
            win, fg_color="transparent", scrollbar_button_color=LINE,
            scrollbar_button_hover_color=CYAN_DIM,
        )
        scroll.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        for category, skills in self.assistant.registry.grouped().items():
            ctk.CTkLabel(
                scroll, text=f"▸ {category.upper()}", font=("Consolas", 9, "bold"),
                text_color=GOLD, anchor="w",
            ).pack(fill="x", padx=8, pady=(14, 4))
            for skill in skills:
                card = ctk.CTkFrame(
                    scroll, fg_color=PANEL, corner_radius=8,
                    border_width=1, border_color=LINE,
                )
                card.pack(fill="x", pady=2, padx=4)
                color = AMBER if skill.dangerous else CYAN
                suffix = "   ⚠ KONFIRMASI" if skill.dangerous else ""
                ctk.CTkLabel(
                    card, text=skill.name.upper() + suffix,
                    font=("Consolas", 10, "bold"), text_color=color, anchor="w",
                ).pack(fill="x", padx=12, pady=(7, 0))
                ctk.CTkLabel(
                    card, text=skill.description, font=("Consolas", 9),
                    text_color=DIM, anchor="w", justify="left", wraplength=730,
                ).pack(fill="x", padx=12, pady=(1, 7))

    def _clear_chat(self) -> None:
        self._cancel_typing()
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self._sys("COMMUNICATION LOG DIBERSIHKAN", "ok")

    # ------------------------------------------------------------------
    # Callback assistant
    def _notify(self, text: str) -> None:
        self._post(self._type_reply, text)

    def _log(self, message: str) -> None:
        text = str(message).replace("\n", " ")
        if len(text) > 280:
            text = text[:277] + "…"
        self._post(self._sys, text)

    def _confirm(self, prompt: str) -> bool:
        if threading.current_thread() is threading.main_thread():
            return bool(self._ask_confirm_sync(prompt))

        event = threading.Event()
        box: dict[str, bool] = {}
        self._confirm_event = event
        self._post(self._open_confirm, prompt, event, box)
        event.wait(timeout=120)
        return bool(box.get("value", False))

    def _confirm_window(self, prompt: str) -> tuple[ctk.CTkToplevel, dict[str, bool]]:
        win = ctk.CTkToplevel(self.root)
        win.title("KONFIRMASI NURA")
        win.geometry("480x250")
        win.configure(fg_color=BG)
        win.transient(self.root)
        win.resizable(False, False)
        win.after(80, win.lift)
        result: dict[str, bool] = {"value": False}
        return win, result

    def _ask_confirm_sync(self, prompt: str) -> bool:
        win, box = self._confirm_window(prompt)

        def finish(value: bool) -> None:
            box["value"] = value
            win.destroy()

        self._render_confirm(win, prompt, finish)
        win.wait_window()
        return bool(box["value"])

    def _open_confirm(
        self, prompt: str, event: threading.Event, box: dict[str, bool],
    ) -> None:
        win, _ = self._confirm_window(prompt)

        def finish(value: bool) -> None:
            box["value"] = value
            try:
                win.grab_release()
            except Exception:  # noqa: BLE001
                pass
            win.destroy()
            event.set()

        self._render_confirm(win, prompt, finish)

    def _render_confirm(self, win: Any, prompt: str, finish: Any) -> None:
        try:
            win.grab_set()
        except Exception:  # noqa: BLE001
            pass
        ctk.CTkLabel(
            win, text="⚠  KONFIRMASI AKSI", font=self.font_h2, text_color=AMBER,
        ).pack(pady=(24, 8))
        ctk.CTkLabel(
            win, text=prompt, font=("Consolas", 10), text_color=TEXT,
            wraplength=410, justify="center",
        ).pack(padx=26, pady=(0, 20))

        buttons = ctk.CTkFrame(win, fg_color="transparent")
        buttons.pack(pady=(0, 10))
        ctk.CTkButton(
            buttons, text="BATAL", command=lambda: finish(False), width=120,
            height=36, corner_radius=8, fg_color=PANEL_2, hover_color=PANEL_3,
            border_width=1, border_color=LINE, text_color=TEXT,
            font=("Bahnschrift", 11),
        ).pack(side="left", padx=6)
        ctk.CTkButton(
            buttons, text="YA, LANJUTKAN", command=lambda: finish(True), width=170,
            height=36, corner_radius=8, fg_color=AMBER, hover_color="#ffd98a",
            text_color="#1a1200", font=("Bahnschrift", 11, "bold"),
        ).pack(side="left", padx=6)
        win.protocol("WM_DELETE_WINDOW", lambda: finish(False))

    # ------------------------------------------------------------------
    def _load_state(self) -> dict[str, Any]:
        try:
            return json.loads(self._state_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _save_state(self) -> None:
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            self._state_path.write_text(
                json.dumps({"online": self.online_mode}, indent=2),
                encoding="utf-8",
            )
        except Exception:  # noqa: BLE001
            pass

    def _on_close(self) -> None:
        self._cancel_typing()
        if self._mic_stop is not None:
            self._mic_stop.set()
        self._mic_auto = False
        self._auto_resume.set()
        for widget in (self.reactor, self.radar, self.wave, self.sweep):
            try:
                widget.stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.assistant.shutdown()
        finally:
            try:
                self.root.destroy()
            except Exception:  # noqa: BLE001
                pass

    def run(self) -> None:
        self.assistant.start()
        self.root.mainloop()


def run_gui(assistant: Assistant) -> None:
    NuraGUI(assistant).run()
