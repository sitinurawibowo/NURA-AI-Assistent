"""Utilitas umum NURA."""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"


def fmt_datetime_id(dt: datetime | None = None) -> str:
    dt = dt or datetime.now()
    return f"{HARI[dt.weekday()]}, {dt.day} {BULAN[dt.month - 1]} {dt.year} pukul {dt:%H:%M:%S}"


def fmt_duration_id(seconds: float) -> str:
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds} detik"
    parts: list[str] = []
    for label, size in (("hari", 86400), ("jam", 3600), ("menit", 60), ("detik", 1)):
        if seconds >= size:
            qty, seconds = divmod(seconds, size)
            parts.append(f"{qty} {label}")
        if len(parts) == 2:
            break
    return " ".join(parts)


def normalize_text(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s\.\,\-\+\*/%\(\)\^:?=]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


# Angka kata sederhana -> int
_WORDS = {
    "nol": 0, "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5,
    "enam": 6, "tujuh": 7, "delapan": 8, "sembilan": 9, "sepuluh": 10,
    "sebelas": 11, "dua belas": 12, "lima belas": 15, "tiga puluh": 30,
    "satu jam": 60, "setengah jam": 30,
}


def parse_number(text: str) -> float | None:
    text = text.strip().lower()
    try:
        return float(text.replace(",", "."))
    except ValueError:
        pass
    if text in _WORDS:
        return float(_WORDS[text])
    m = re.search(r"(\d+(?:[.,]\d+)?)", text)
    return float(m.group(1).replace(",", ".")) if m else None


_DUR_UNITS = (
    (r"detik|second|sec", 1),
    (r"menit|minute|min", 60),
    (r"jam|hour|hr", 3600),
    (r"hari|day", 86400),
    (r"minggu|week", 604800),
)


def parse_duration(text: str) -> float | None:
    """'10 menit', 'dalam 2 jam', 'setengah jam' -> detik."""
    low = text.lower()
    if "setengah jam" in low:
        return 1800.0
    total: float | None = None
    for pattern, mult in _DUR_UNITS:
        m = re.search(r"(\d+(?:[.,]\d+)?|\w+)\s*(?:" + pattern + r")\b", low)
        if m:
            val = parse_number(m.group(1))
            if val is not None:
                total = (total or 0) + val * mult
    return total


def parse_hhmm(text: str) -> tuple[int, int] | None:
    m = re.search(r"\b(?:jam\s*)?(\d{1,2})[:.](\d{2})\b", text)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if 0 <= h <= 23 and 0 <= mi <= 59:
            return h, mi
    m = re.search(r"\bjam\s+(\d{1,2})\b", text, re.IGNORECASE)
    if m:
        h = int(m.group(1))
        if 0 <= h <= 23:
            return h, 0
    return None


def next_time_epoch(hh: int, mm: int) -> float:
    now = datetime.now()
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target.timestamp()


def strip_markdown(text: str) -> str:
    """Rapikan teks agar enak dibacakan TTS."""
    text = re.sub(r"```.*?```", " kode program ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^[#>*\-\s]+", "", text, flags=re.M)
    text = re.sub(r"[*_~]{1,3}", "", text)
    text = re.sub(r"\n{2,}", ". ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def truncate(text: str, limit: int = 400, suffix: str = "…") -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + suffix


def now_ts() -> float:
    return time.time()
