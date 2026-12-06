"""Skill keamanan DEFENSIF untuk perangkat sendiri.

Modul ini sengaja hanya berisi hal yang legal & aman:
- audit status antivirus/firewall
- daftar port yang terbuka di komputer ini
- daftar aplikasi startup
- cek kekuatan kata sandi & generator
- tips keamanan

Tidak ada fitur eksploitasi, pencurian kredensial, atau penyerangan
ke perangkat/jaringan orang lain.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from datetime import datetime

import psutil

from ..skills.base import Skill, SkillContext
from ..utils import truncate


def _ps_json(script: str) -> object | None:
    cmd = [
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-Command", "$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script,
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                             encoding="utf-8", errors="replace")
    except (subprocess.SubprocessError, OSError):
        return None
    raw = out.stdout.strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _as_list(data) -> list:
    if data is None:
        return []
    return data if isinstance(data, list) else [data]


def _fmt_ps_date(value: object) -> str:
    """PowerShell JSON bisa mengembalikan '/Date(1234567890000)/'."""
    text = str(value or "?")
    m = re.search(r"/Date\((\d+)\)/", text)
    if m:
        try:
            return datetime.fromtimestamp(int(m.group(1)) / 1000).strftime("%Y-%m-%d")
        except (ValueError, OSError):
            return text
    return text


def scan_local_ports(ctx: SkillContext, limit: int = 30) -> str:
    rows = []
    seen = set()
    try:
        conns = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError) as exc:
        return f"Tidak bisa membaca koneksi: {exc}"
    for c in conns:
        if c.status != psutil.CONN_LISTEN or not c.laddr:
            continue
        key = (c.laddr.port, c.pid)
        if key in seen:
            continue
        seen.add(key)
        name = "?"
        if c.pid:
            try:
                name = psutil.Process(c.pid).name()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                name = "?"
        host = c.laddr.ip
        scope = "lokal" if host in ("127.0.0.1", "::1") else "SEMUA INTERFACE"
        rows.append((c.laddr.port, name, scope))
    rows.sort()
    if not rows:
        return "Tidak ada port yang sedang mendengarkan."
    lines = [f"{len(rows)} port terbuka (listening) di komputer ini:", ""]
    for port, name, scope in rows[:limit]:
        lines.append(f"• Port {port:<6} {name:<28} [{scope}]")
    if len(rows) > limit:
        lines.append(f"... dan {len(rows) - limit} port lain.")
    lines.append("")
    lines.append("Catatan: 'SEMUA INTERFACE' berarti port bisa diakses dari jaringan lain. "
                 "Pastikan itu memang aplikasi yang kamu percaya.")
    return "\n".join(lines)


def security_audit(ctx: SkillContext) -> str:
    lines = ["=== AUDIT KEAMANAN PERANGKAT INI ===", ""]

    # Defender
    defender = _ps_json(
        "Get-MpComputerStatus | Select-Object AntivirusEnabled,RealTimeProtectionEnabled,"
        "AntivirusSignatureLastUpdated | ConvertTo-Json -Compress"
    )
    if isinstance(defender, dict):
        av = "aktif" if defender.get("AntivirusEnabled") else "NONAKTIF"
        rt = "aktif" if defender.get("RealTimeProtectionEnabled") else "NONAKTIF"
        lines.append(f"• Microsoft Defender: {av}; real-time protection: {rt}")
        lines.append(f"  Signature terakhir: {_fmt_ps_date(defender.get('AntivirusSignatureLastUpdated'))}")
    else:
        lines.append("• Status Defender: tidak bisa dibaca (cmdlet tidak tersedia).")

    # Firewall
    fw = _as_list(_ps_json(
        "Get-NetFirewallProfile | Select-Object Name,Enabled | ConvertTo-Json -Compress"
    ))
    if fw:
        for p in fw:
            if isinstance(p, dict):
                state = "aktif" if p.get("Enabled") else "MATI"
                lines.append(f"• Firewall {p.get('Name')}: {state}")
    else:
        lines.append("• Status firewall: tidak bisa dibaca.")

    # Update terakhir
    hotfix = _as_list(_ps_json(
        "Get-HotFix | Sort-Object InstalledOn -Descending | "
        "Select-Object -First 3 HotFixID,InstalledOn | ConvertTo-Json -Compress"
    ))
    if hotfix:
        ids = ", ".join(str(h.get("HotFixID")) for h in hotfix if isinstance(h, dict))
        lines.append(f"• Update terpasang terakhir: {ids}")

    # Startup
    startup = _as_list(_ps_json(
        "Get-CimInstance Win32_StartupCommand | Select-Object Name,Location | "
        "ConvertTo-Json -Compress"
    ))
    if startup:
        lines.append(f"• Aplikasi startup: {len(startup)} entri "
                     f"(gunakan 'startup apps' untuk daftar lengkap)")

    # Port
    try:
        listeners = [c for c in psutil.net_connections(kind='inet') if c.status == psutil.CONN_LISTEN]
        public = [c for c in listeners if c.laddr and c.laddr.ip not in ('127.0.0.1', '::1')]
        lines.append(f"• Port listening: {len(listeners)} total, {len(public)} terbuka ke jaringan.")
    except (psutil.AccessDenied, OSError):
        lines.append("• Port listening: tidak bisa dibaca.")

    lines.append("")
    lines.append("Skor kasar: periksa item yang NONAKTIF/MATI dan port 'SEMUA INTERFACE'.")
    return "\n".join(lines)


def list_startup_apps(ctx: SkillContext, limit: int = 30) -> str:
    data = _as_list(_ps_json(
        "Get-CimInstance Win32_StartupCommand | Select-Object Name,Command,Location | "
        "ConvertTo-Json -Compress"
    ))
    if not data:
        return "Tidak bisa membaca daftar startup (butuh PowerShell)."
    lines = [f"{len(data)} aplikasi startup:"]
    for item in data[:limit]:
        if isinstance(item, dict):
            lines.append(f"• {item.get('Name')}  [{item.get('Location')}]")
            cmd = str(item.get("Command") or "")
            if cmd:
                lines.append(f"  {truncate(cmd, 110)}")
    if len(data) > limit:
        lines.append(f"... dan {len(data) - limit} lainnya.")
    return "\n".join(lines)


COMMON_PASSWORDS = {
    "password", "123456", "12345678", "qwerty", "abc123", "111111", "123123",
    "admin", "letmein", "welcome", "monkey", "dragon", "iloveyou", "000000",
    "password1", "qwerty123", "nama123", "bismillah", "sayang",
}


def check_password_strength(ctx: SkillContext, password: str) -> str:
    if not password:
        return "Kata sandi kosong."
    length = len(password)
    pools = 0
    if re.search(r"[a-z]", password):
        pools += 26
    if re.search(r"[A-Z]", password):
        pools += 26
    if re.search(r"\d", password):
        pools += 10
    if re.search(r"[^a-zA-Z0-9]", password):
        pools += 32
    entropy = length * math.log2(max(pools, 1))

    issues = []
    if length < 12:
        issues.append("kurang dari 12 karakter")
    if password.lower() in COMMON_PASSWORDS:
        issues.append("termasuk kata sandi yang sangat umum")
    if re.search(r"(.)\1{2,}", password):
        issues.append("ada karakter berulang")
    if re.search(r"^(19|20)\d{2}$", password):
        issues.append("hanya berupa tahun")
    if re.fullmatch(r"[a-zA-Z]+", password):
        issues.append("tidak ada angka/simbol")

    if entropy < 40:
        level = "LEMAH"
    elif entropy < 60:
        level = "SEDANG"
    elif entropy < 80:
        level = "KUAT"
    else:
        level = "SANGAT KUAT"

    lines = [
        f"Kekuatan: {level} (±{entropy:.0f} bit entropi, {length} karakter, {pools} jenis karakter)."
    ]
    lines.append("Saran: " + ("; ".join(issues) if issues else "sudah baik, simpan dengan aman."))
    lines.append("Tips: gunakan passphrase 4+ kata acak dan password manager. Jangan pakai ulang kata sandi.")
    return "\n".join(lines)


TIPS = {
    "umum": [
        "Aktifkan autentikasi dua faktor (2FA) di email, bank, dan akun kerja.",
        "Pakai password manager; jangan pakai kata sandi yang sama di banyak situs.",
        "Update Windows, browser, dan aplikasi rutin — banyak serangan memanfaatkan celah lama.",
        "Waspadai link/attachment tak diminta, terutama yang mendesak minta data.",
        "Backup data penting dengan aturan 3-2-1 (3 salinan, 2 media, 1 di luar rumah).",
    ],
    "wifi": [
        "Gunakan WPA2/WPA3, bukan WEP/WPA.",
        "Ganti kata sandi admin router bawaan.",
        "Matikan WPS dan remote management jika tidak dipakai.",
        "Buat guest network terpisah untuk perangkat IoT/tamu.",
    ],
    "privasi": [
        "Periksa izin aplikasi di ponsel; cabut yang tidak perlu.",
        "Gunakan DNS terenkripsi (DoH) dan VPN tepercaya di WiFi publik.",
        "Jangan bagikan data pribadi berlebihan di media sosial.",
        "Kunci layar otomatis dan enkripsi disk (BitLocker).",
    ],
}


def security_tips(ctx: SkillContext, topic: str = "umum") -> str:
    key = topic.lower().strip() or "umum"
    tips = TIPS.get(key, TIPS["umum"])
    return f"Tips keamanan ({key}):\n" + "\n".join(f"• {t}" for t in tips)


def register(registry) -> None:
    registry.register(Skill(
        "scan_local_ports", "Tampilkan port yang terbuka di komputer ini beserta prosesnya (defensif).",
        {"type": "object", "properties": {"limit": {"type": "integer", "default": 30}}, "required": []},
        scan_local_ports, category="keamanan",
    ))
    registry.register(Skill(
        "security_audit", "Audit keamanan PC: Defender, firewall, update, port, startup.",
        {"type": "object", "properties": {}, "required": []},
        security_audit, category="keamanan",
    ))
    registry.register(Skill(
        "list_startup_apps", "Daftar aplikasi yang otomatis jalan saat Windows menyala.",
        {"type": "object", "properties": {"limit": {"type": "integer", "default": 30}}, "required": []},
        list_startup_apps, category="keamanan",
    ))
    registry.register(Skill(
        "check_password_strength", "Cek kekuatan kata sandi secara lokal (tidak dikirim ke mana pun).",
        {"type": "object", "properties": {"password": {"type": "string"}}, "required": ["password"]},
        check_password_strength, category="keamanan",
    ))
    registry.register(Skill(
        "security_tips", "Tips keamanan praktis (umum/wifi/privasi).",
        {"type": "object", "properties": {
            "topic": {"type": "string", "enum": ["umum", "wifi", "privasi"], "default": "umum"},
        }, "required": []},
        security_tips, category="keamanan",
    ))
