"""Skill file & folder: cari, baca, tulis, ukuran disk."""

from __future__ import annotations

import os
from pathlib import Path

import psutil

from ..skills.base import Skill, SkillContext, no_args
from ..utils import fmt_bytes, truncate

SKIP_DIRS = {
    "$recycle.bin", "system volume information", "windows", "winsxs",
    "node_modules", ".git", "__pycache__", "appdata", "program files",
    "program files (x86)", "programdata",
}


def _resolve(ctx: SkillContext, raw: str, default_home: bool = True) -> Path:
    raw = os.path.expandvars(os.path.expanduser((raw or "").strip().strip('"')))
    if not raw:
        return Path.home() if default_home else ctx.config.root
    p = Path(raw)
    if not p.is_absolute():
        p = ctx.config.root / p
    return p


def search_files(ctx: SkillContext, query: str, path: str = "", extension: str = "",
                 limit: int = 30) -> str:
    base = _resolve(ctx, path)
    if not base.exists():
        return f"Folder '{base}' tidak ditemukan."
    query_low = query.lower().strip()
    ext = extension.lower().lstrip(".")
    found: list[Path] = []
    scanned = 0
    for root, dirs, files in os.walk(base, topdown=True):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith("$")]
        for f in files:
            scanned += 1
            if query_low in f.lower() and (not ext or f.lower().endswith("." + ext)):
                found.append(Path(root) / f)
                if len(found) >= max(1, min(limit, 100)):
                    break
        if len(found) >= limit or scanned > 200_000:
            break
    if not found:
        return f"Tidak ada file cocok dengan '{query}' di {base}."
    lines = [f"Ditemukan {len(found)} file (dipindai {scanned}):"]
    for p in found[:limit]:
        try:
            lines.append(f"• {p}  ({fmt_bytes(p.stat().st_size)})")
        except OSError:
            lines.append(f"• {p}")
    return "\n".join(lines)


def list_directory(ctx: SkillContext, path: str = "") -> str:
    p = _resolve(ctx, path)
    if not p.exists():
        return f"'{p}' tidak ditemukan."
    if p.is_file():
        return f"{p} adalah file ({fmt_bytes(p.stat().st_size)})."
    lines = [f"Isi folder {p}:"]
    try:
        entries = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
    except OSError as exc:
        return f"Tidak bisa membaca folder: {exc}"
    for e in entries[:100]:
        try:
            if e.is_dir():
                lines.append(f"[DIR]  {e.name}/")
            else:
                lines.append(f"       {e.name}  ({fmt_bytes(e.stat().st_size)})")
        except OSError:
            lines.append(f"       {e.name}")
    if len(entries) > 100:
        lines.append(f"... dan {len(entries) - 100} item lain.")
    return "\n".join(lines)


def read_text_file(ctx: SkillContext, path: str, max_chars: int = 4000) -> str:
    p = _resolve(ctx, path)
    if not p.is_file():
        return f"File '{p}' tidak ditemukan."
    if p.suffix.lower() not in {".txt", ".md", ".py", ".js", ".json", ".yaml", ".yml",
                                ".csv", ".log", ".ini", ".toml", ".html", ".css", ".xml"}:
        return f"Tipe file {p.suffix} tidak didukung untuk dibaca sebagai teks."
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"Gagal membaca file: {exc}"
    note = "" if len(text) <= max_chars else f"\n... (dipotong, total {len(text)} karakter)"
    return truncate(text, max_chars, "") + note


def write_text_file(ctx: SkillContext, path: str, content: str) -> str:
    p = _resolve(ctx, path)
    # guard: tidak boleh menulis ke folder sistem
    from ..security import SecurityGuard

    SecurityGuard(ctx.config).assert_writable(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"File ditulis: {p} ({len(content)} karakter)."


def find_large_files(ctx: SkillContext, path: str = "", min_mb: float = 100,
                     limit: int = 20) -> str:
    base = _resolve(ctx, path)
    threshold = max(0.1, float(min_mb)) * 1024 * 1024
    rows: list[tuple[int, Path]] = []
    scanned = 0
    for root, dirs, files in os.walk(base, topdown=True):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
        for f in files:
            scanned += 1
            try:
                fp = Path(root) / f
                size = fp.stat().st_size
                if size >= threshold:
                    rows.append((size, fp))
            except OSError:
                continue
        if scanned > 300_000:
            break
    if not rows:
        return f"Tidak ada file lebih besar dari {min_mb} MB di {base}."
    rows.sort(reverse=True)
    lines = [f"{len(rows)} file > {min_mb} MB di {base}:"]
    for size, fp in rows[:limit]:
        lines.append(f"• {fmt_bytes(size):>10}  {fp}")
    return "\n".join(lines)


def disk_usage(ctx: SkillContext, path: str = "") -> str:
    lines = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts.lower() or not part.fstype:
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        lines.append(
            f"{part.device:<4} {fmt_bytes(u.used):>9} / {fmt_bytes(u.total):>9} "
            f"({u.percent}% terpakai, {fmt_bytes(u.free)} bebas)"
        )
    return "\n".join(lines) if lines else "Tidak ada disk terdeteksi."


def open_path(ctx: SkillContext, path: str) -> str:
    p = _resolve(ctx, path)
    if not p.exists():
        return f"'{p}' tidak ditemukan."
    os.startfile(str(p))
    return f"Membuka {p}."


def register(registry) -> None:
    registry.register(Skill(
        "search_files", "Cari file berdasarkan nama di folder tertentu.",
        {"type": "object", "properties": {
            "query": {"type": "string", "description": "Bagian nama file"},
            "path": {"type": "string", "description": "Folder awal (default home)", "default": ""},
            "extension": {"type": "string", "description": "Filter ekstensi, mis. pdf", "default": ""},
            "limit": {"type": "integer", "default": 30},
        }, "required": ["query"]},
        search_files, category="file",
    ))
    registry.register(Skill(
        "list_directory", "Tampilkan isi sebuah folder.",
        {"type": "object", "properties": {
            "path": {"type": "string", "default": "", "description": "Path folder"},
        }, "required": []},
        list_directory, category="file",
    ))
    registry.register(Skill(
        "read_text_file", "Baca isi file teks.",
        {"type": "object", "properties": {
            "path": {"type": "string"},
            "max_chars": {"type": "integer", "default": 4000},
        }, "required": ["path"]},
        read_text_file, category="file",
    ))
    registry.register(Skill(
        "write_text_file", "Tulis teks ke file (butuh konfirmasi).",
        {"type": "object", "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        }, "required": ["path", "content"]},
        write_text_file, dangerous=True, category="file",
    ))
    registry.register(Skill(
        "find_large_files", "Temukan file besar untuk bersih-bersih disk.",
        {"type": "object", "properties": {
            "path": {"type": "string", "default": ""},
            "min_mb": {"type": "number", "default": 100},
            "limit": {"type": "integer", "default": 20},
        }, "required": []},
        find_large_files, category="file",
    ))
    registry.register(Skill(
        "disk_usage", "Tampilkan kapasitas semua drive.", no_args(),
        disk_usage, category="file",
    ))
    registry.register(Skill(
        "open_path", "Buka file atau folder dengan aplikasi default.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        open_path, dangerous=True, category="file",
    ))
