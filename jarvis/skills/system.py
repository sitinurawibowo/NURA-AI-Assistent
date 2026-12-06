"""Skill sistem: status, aplikasi, volume, media, screenshot, clipboard, daya."""

from __future__ import annotations

import ctypes
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

import psutil
import requests

from ..skills.base import Skill, SkillContext, no_args
from ..utils import fmt_bytes, fmt_datetime_id, fmt_duration_id, truncate

# ---------------------------------------------------------------- helpers
ALIASES = {
    "notepad": "notepad.exe",
    "notepad++": "notepad++.exe",
    "notepad plus plus": "notepad++.exe",
    "calc": "calc.exe",
    "calculator": "calc.exe",
    "kalkulator": "calc.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "code": "code",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe",
    "spotify": "spotify.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "task manager": "taskmgr.exe",
    "taskmgr": "taskmgr.exe",
    "settings": "ms-settings:",
    "pengaturan": "ms-settings:",
    "control panel": "control.exe",
    "vlc": "vlc.exe",
    "discord": "discord.exe",
    "steam": "steam.exe",
    "telegram": "telegram.exe",
    "whatsapp": "whatsapp.exe",
    "camera": "microsoft.windows.camera:",
    "kamera": "microsoft.windows.camera:",
    "photos": "ms-photos:",
    "store": "ms-windows-store:",
}

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT = 0xB0
VK_MEDIA_PREV = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_LWIN = 0x5B
VK_D = 0x44

# URI sistem yang diizinkan (jangan izinkan skema sembarangan)
ALLOWED_URIS = {
    "ms-settings:",
    "ms-photos:",
    "microsoft.windows.camera:",
    "ms-windows-store:",
}


def _key(vk: int, extended: bool = False) -> None:
    flags = 0x0001 if extended else 0
    ctypes.windll.user32.keybd_event(vk, 0, flags, 0)
    time.sleep(0.03)
    ctypes.windll.user32.keybd_event(vk, 0, flags | 0x0002, 0)


def _ps(script: str, timeout: int = 20) -> str:
    """Jalankan PowerShell dan kembalikan stdout."""
    cmd = [
        "powershell.exe", "-NoProfile", "-NonInteractive",
        "-ExecutionPolicy", "Bypass", "-Command", script,
    ]
    out = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout,
        encoding="utf-8", errors="replace",
    )
    if out.returncode != 0 and not out.stdout.strip():
        raise RuntimeError((out.stderr or "PowerShell gagal").strip())
    return out.stdout.strip()


def _volume():
    from pycaw.pycaw import AudioUtilities

    return AudioUtilities.GetSpeakers().EndpointVolume


# ---------------------------------------------------------------- skills
def get_datetime(ctx: SkillContext) -> str:
    now = datetime.now()
    return f"Sekarang {fmt_datetime_id(now)}."


def system_status(ctx: SkillContext) -> str:
    cpu = psutil.cpu_percent(interval=0.4)
    mem = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage("C:\\")
        disk_txt = f"{fmt_bytes(disk.used)} / {fmt_bytes(disk.total)} ({disk.percent}%)"
    except OSError:
        disk_txt = "tidak tersedia"
    try:
        uptime = fmt_duration_id(time.time() - psutil.boot_time())
    except Exception:
        uptime = "tidak diketahui"

    lines = [
        f"CPU: {cpu}% ({psutil.cpu_count(logical=True)} logis)",
        f"RAM: {mem.percent}% terpakai ({fmt_bytes(mem.used)} / {fmt_bytes(mem.total)})",
        f"Disk C: {disk_txt}",
        f"Uptime: {uptime}",
    ]
    batt = psutil.sensors_battery()
    if batt:
        status = "mengisi daya" if batt.power_plugged else "pakai baterai"
        lines.append(f"Baterai: {round(batt.percent)}% ({status})")
    return "\n".join(lines)


def llm_status(ctx: SkillContext) -> str:
    config = ctx.config
    provider = (config.llm.provider or "auto").lower()

    if provider == "offline":
        return "Provider disetel ke mode offline; tidak ada API LLM online yang aktif."

    if provider == "ollama":
        url = f"{config.ollama.base_url.rstrip('/')}/api/tags"
        model = config.ollama.model
        try:
            response = requests.get(url, timeout=8)
        except requests.RequestException as exc:
            return f"Ollama tidak bisa dihubungi: {exc}"
        if response.status_code != 200:
            return f"Ollama merespons HTTP {response.status_code}."
        try:
            models = [
                str(item.get("name", ""))
                for item in (response.json().get("models") or [])
                if isinstance(item, dict)
            ]
        except (ValueError, AttributeError):
            return "Ollama merespons, tetapi daftar modelnya tidak valid."
        available = model in models or any(
            name.split(":")[0] == model for name in models
        )
        return (
            f"Ollama terhubung; model '{model}' "
            f"{'tersedia' if available else 'belum terpasang'}."
        )

    if not config.llm.api_key:
        if provider == "auto":
            return (
                "API key OpenAI-compatible belum diisi; provider otomatis "
                "akan memakai Ollama bila tersedia, atau mode offline."
            )
        return "API key untuk provider OpenAI-compatible belum diisi."

    base_url = config.llm.base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {config.llm.api_key}"}
    if base_url.lower().startswith("https://api.anthropic.com"):
        headers = {
            "x-api-key": config.llm.api_key,
            "anthropic-version": "2023-06-01",
        }
    try:
        response = requests.get(
            f"{base_url}/models",
            headers=headers,
            timeout=8,
        )
    except requests.RequestException as exc:
        return f"API tidak bisa dihubungi di {base_url}: {exc}"

    if response.status_code == 401:
        return "Endpoint API terjangkau, tetapi API key ditolak (HTTP 401)."
    if response.status_code == 403:
        return "Endpoint API terjangkau, tetapi akses ditolak (HTTP 403)."
    if response.status_code == 429:
        return "Endpoint API terjangkau, tetapi kuota atau batas laju tercapai (HTTP 429)."
    if response.status_code != 200:
        return f"Endpoint API merespons HTTP {response.status_code}."

    try:
        models = [
            str(item.get("id", ""))
            for item in (response.json().get("data") or [])
            if isinstance(item, dict)
        ]
    except (ValueError, AttributeError):
        return "Endpoint API merespons, tetapi daftar modelnya tidak valid."
    model = config.llm.model
    if models and model not in models:
        return (
            f"API terhubung dan key diterima, tetapi model '{model}' "
            "tidak ditemukan di daftar model akun."
        )
    return f"API terhubung; key diterima dan model '{model}' tersedia."


def battery_status(ctx: SkillContext) -> str:
    batt = psutil.sensors_battery()
    if not batt:
        return "Sensor baterai tidak tersedia (mungkin ini PC desktop)."
    status = "sedang mengisi daya" if batt.power_plugged else "tidak mengisi daya"
    extra = ""
    if batt.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) and batt.secsleft > 0:
        extra = f", sisa sekitar {fmt_duration_id(batt.secsleft)}"
    return f"Baterai {round(batt.percent)}%, {status}{extra}."


def list_processes(ctx: SkillContext, limit: int = 10, sort: str = "memory") -> str:
    rows = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            info = p.info
            rss = info["memory_info"].rss if info["memory_info"] else 0
            rows.append((info["name"] or "?", info["pid"], rss, info["cpu_percent"] or 0.0))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    key = (lambda r: r[2]) if sort != "cpu" else (lambda r: r[3])
    rows.sort(key=key, reverse=True)
    lines = [f"{'Nama':<28} {'PID':>6} {'RAM':>10} {'CPU':>6}"]
    for name, pid, rss, cpu in rows[: max(1, min(limit, 30))]:
        lines.append(f"{truncate(name, 28, ''):<28} {pid:>6} {fmt_bytes(rss):>10} {cpu:>5.1f}%")
    return "\n".join(lines)


def open_app(ctx: SkillContext, app: str) -> str:
    raw = app.strip()
    if any(ch in raw for ch in ("\\", "/")) or ".." in raw:
        raise PermissionError(
            "Demi keamanan, hanya nama aplikasi (bukan path file) yang diizinkan."
        )
    key = raw.lower()
    target = ALIASES.get(key, raw)
    allowed = {a.lower() for a in ctx.config.security.allowed_apps}

    if target in ALLOWED_URIS:
        os.startfile(target)
        return f"Membuka {app}."

    guard_key = Path(target).stem.lower() if "." in target else target.lower()
    if not (guard_key in allowed or key in allowed):
        raise PermissionError(
            f"Aplikasi '{app}' tidak ada di allowlist. Tambahkan di config.yaml -> security.allowed_apps."
        )
    subprocess.Popen(f'start "" "{target}"', shell=True)
    return f"Membuka {app}."


def close_app(ctx: SkillContext, name: str) -> str:
    q = name.lower().replace(".exe", "").strip()
    killed = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            pname = (p.info["name"] or "").lower()
            if q and q in pname:
                p.terminate()
                killed.append(f"{pname} (PID {p.info['pid']})")
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not killed:
        return f"Tidak menemukan proses yang cocok dengan '{name}'."
    return "Dihentikan: " + ", ".join(killed[:10])


def set_volume(ctx: SkillContext, level: int) -> str:
    level = max(0, min(100, int(level)))
    v = _volume()
    v.SetMasterVolumeLevelScalar(level / 100.0, None)
    if level > 0 and v.GetMute():
        v.SetMute(0, None)
    return f"Volume diatur ke {level}%."


def volume_step(ctx: SkillContext, direction: str) -> str:
    v = _volume()
    if direction in ("mute", "bisu", "senyap"):
        muted = not bool(v.GetMute())
        v.SetMute(int(muted), None)
        return "Volume dibisukan." if muted else "Volume dinyalakan."
    current = round(v.GetMasterVolumeLevelScalar() * 100)
    delta = 10 if direction in ("up", "naik", "naikkan") else -10
    new = max(0, min(100, current + delta))
    v.SetMasterVolumeLevelScalar(new / 100.0, None)
    return f"Volume sekarang {new}%."


def media_control(ctx: SkillContext, action: str) -> str:
    mapping = {
        "play": VK_MEDIA_PLAY_PAUSE, "pause": VK_MEDIA_PLAY_PAUSE,
        "play_pause": VK_MEDIA_PLAY_PAUSE, "toggle": VK_MEDIA_PLAY_PAUSE,
        "next": VK_MEDIA_NEXT, "berikutnya": VK_MEDIA_NEXT,
        "prev": VK_MEDIA_PREV, "previous": VK_MEDIA_PREV, "sebelumnya": VK_MEDIA_PREV,
        "stop": VK_MEDIA_STOP, "berhenti": VK_MEDIA_STOP,
    }
    vk = mapping.get(action.lower().strip())
    if vk is None:
        return f"Aksi media '{action}' tidak dikenal."
    _key(vk, extended=True)
    return f"Media: {action}."


def screenshot(ctx: SkillContext, name: str = "") -> str:
    ctx.config.screenshots_dir.mkdir(parents=True, exist_ok=True)
    fname = name.strip() or f"screenshot_{datetime.now():%Y%m%d_%H%M%S}.png"
    if not fname.lower().endswith(".png"):
        fname += ".png"
    path = (ctx.config.screenshots_dir / fname).resolve()
    script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$bmp.Save('{str(path).replace("'", "''")}', [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
"""
    _ps(script, timeout=30)
    return f"Screenshot disimpan di {path}"


def clipboard(ctx: SkillContext, action: str = "get", text: str = "") -> str:
    if action == "set":
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command",
             "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
            input=text, text=True, capture_output=True, timeout=15,
        )
        return "Teks disalin ke clipboard."
    out = _ps("Get-Clipboard -Raw")
    return f"Isi clipboard:\n{truncate(out, 2000)}" if out else "Clipboard kosong."


def lock_screen(ctx: SkillContext) -> str:
    ctypes.windll.user32.LockWorkStation()
    return "Layar dikunci."


def power(ctx: SkillContext, action: str) -> str:
    a = action.lower().strip()
    if a in ("shutdown", "matikan", "mati"):
        subprocess.Popen("shutdown /s /t 0", shell=True)
        return "Mematikan komputer dalam beberapa detik..."
    if a in ("restart", "reboot", "ulang"):
        subprocess.Popen("shutdown /r /t 0", shell=True)
        return "Me-restart komputer..."
    if a in ("sleep", "tidur", "suspend"):
        subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
        return "Masuk mode tidur..."
    if a in ("cancel", "batal"):
        subprocess.run("shutdown /a", shell=True)
        return "Perintah shutdown dibatalkan."
    return f"Aksi daya '{action}' tidak dikenal."


def window_action(ctx: SkillContext, action: str) -> str:
    a = action.lower()
    if a in ("show_desktop", "minimize_all", "desktop"):
        _key(VK_LWIN)
        _key(VK_D)
        return "Menampilkan desktop."
    return f"Aksi jendela '{action}' tidak dikenal."


# ---------------------------------------------------------------- registrasi
def register(registry) -> None:
    registry.register(Skill(
        "get_datetime", "Ambil tanggal dan jam saat ini.", no_args(),
        get_datetime, category="sistem",
    ))
    registry.register(Skill(
        "system_status", "Status CPU, RAM, disk, uptime, dan baterai.", no_args(),
        system_status, category="sistem",
    ))
    registry.register(Skill(
        "llm_status", "Periksa koneksi provider LLM dan ketersediaan model.",
        no_args(), llm_status, category="sistem",
    ))
    registry.register(Skill(
        "battery_status", "Cek kondisi baterai.", no_args(),
        battery_status, category="sistem",
    ))
    registry.register(Skill(
        "list_processes", "Tampilkan proses yang paling boros CPU/RAM.",
        {"type": "object", "properties": {
            "limit": {"type": "integer", "description": "Jumlah proses", "default": 10},
            "sort": {"type": "string", "enum": ["memory", "cpu"], "default": "memory"},
        }, "required": []},
        list_processes, category="sistem",
    ))
    registry.register(Skill(
        "open_app", "Buka aplikasi di Windows (harus ada di allowlist).",
        {"type": "object", "properties": {
            "app": {"type": "string", "description": "Nama aplikasi, mis. notepad, chrome, spotify"},
        }, "required": ["app"]},
        open_app, category="sistem",
    ))
    registry.register(Skill(
        "close_app", "Tutup/hentikan aplikasi berdasarkan nama proses.",
        {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
        close_app, dangerous=True, category="sistem",
    ))
    registry.register(Skill(
        "set_volume", "Atur volume speaker ke persentase tertentu (0-100).",
        {"type": "object", "properties": {
            "level": {"type": "integer", "minimum": 0, "maximum": 100},
        }, "required": ["level"]},
        set_volume, category="sistem",
    ))
    registry.register(Skill(
        "volume_step", "Naikkan/turunkan/bisukan volume.",
        {"type": "object", "properties": {
            "direction": {"type": "string", "enum": ["up", "down", "mute"], "default": "up"},
        }, "required": []},
        volume_step, category="sistem",
    ))
    registry.register(Skill(
        "media_control", "Kontrol pemutar musik/video (play, pause, next, prev, stop).",
        {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["play", "pause", "play_pause", "next", "prev", "stop"]},
        }, "required": ["action"]},
        media_control, category="sistem",
    ))
    registry.register(Skill(
        "screenshot", "Ambil tangkapan layar dan simpan sebagai PNG.",
        {"type": "object", "properties": {"name": {"type": "string", "default": ""}}, "required": []},
        screenshot, category="sistem",
    ))
    registry.register(Skill(
        "clipboard", "Baca atau tulis isi clipboard.",
        {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["get", "set"], "default": "get"},
            "text": {"type": "string", "default": ""},
        }, "required": []},
        clipboard, category="sistem",
    ))
    registry.register(Skill(
        "lock_screen", "Kunci layar Windows.", no_args(),
        lock_screen, dangerous=True, category="sistem",
    ))
    registry.register(Skill(
        "power", "Shutdown, restart, sleep, atau batalkan shutdown.",
        {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["shutdown", "restart", "sleep", "cancel"]},
        }, "required": ["action"]},
        power, dangerous=True, category="sistem",
    ))
    registry.register(Skill(
        "window_action", "Aksi jendela: tampilkan desktop / minimize semua.",
        {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["show_desktop", "minimize_all"]},
        }, "required": ["action"]},
        window_action, category="sistem",
    ))
