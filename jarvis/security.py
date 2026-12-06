"""Lapisan keamanan: allowlist aplikasi, blokir perintah berbahaya,
dan validasi path tulis.

Prinsip: aman secara default. Aksi berbahaya harus dikonfirmasi.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .config import Config, ROOT


class SecurityError(PermissionError):
    pass


# Root yang tidak boleh ditulisi / dihapus oleh asisten
PROTECTED_ROOTS = [
    Path(os.environ.get("SystemRoot", r"C:\Windows")),
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    Path(os.environ.get("ProgramData", r"C:\ProgramData")),
]


class SecurityGuard:
    def __init__(self, config: Config):
        self.config = config
        self.allowed_apps = {a.lower().strip() for a in config.security.allowed_apps}
        self.blocked = [b.lower() for b in config.security.blocked_commands]

    # -- aplikasi -----------------------------------------------------
    def is_app_allowed(self, name: str) -> bool:
        return name.lower().strip() in self.allowed_apps

    def assert_app_allowed(self, name: str) -> None:
        if not self.is_app_allowed(name):
            raise SecurityError(
                f"Aplikasi '{name}' tidak ada di allowlist keamanan. "
                f"Tambahkan ke security.allowed_apps di config.yaml jika memang aman."
            )

    # -- perintah shell ----------------------------------------------
    def blocked_reason(self, command: str) -> str | None:
        low = " ".join(command.lower().split())
        for pattern in self.blocked:
            if pattern and pattern in low:
                return f"Perintah diblokir karena mengandung pola berbahaya: '{pattern}'"
        # pola destruktif umum
        if re.search(r"\bformat\s+[a-z]:", low):
            return "Perintah format drive diblokir."
        if re.search(r"\brm\s+-rf\s+/(\s|$)", low):
            return "Perintah hapus root diblokir."
        return None

    def assert_shell_allowed(self, command: str) -> None:
        if not self.config.security.allow_shell:
            raise SecurityError(
                "Eksekusi shell bebas dinonaktifkan (security.allow_shell=false)."
            )
        reason = self.blocked_reason(command)
        if reason:
            raise SecurityError(reason)

    # -- path ---------------------------------------------------------
    def _protected(self, path: Path) -> bool:
        try:
            resolved = path.resolve()
        except OSError:
            return True
        for root in PROTECTED_ROOTS:
            try:
                resolved.relative_to(root.resolve())
                return True
            except (ValueError, OSError):
                continue
        return False

    def assert_writable(self, path: str | Path) -> Path:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = ROOT / p
        if self._protected(p):
            raise SecurityError(
                f"Menulis ke '{p}' diblokir karena berada di folder sistem yang dilindungi."
            )
        return p

    def assert_can_delete(self, path: str | Path) -> Path:
        p = self.assert_writable(path)
        # jangan izinkan hapus root drive / folder penting
        if p.parent == p or len(p.parts) <= 2:
            raise SecurityError(f"Menghapus '{p}' diblokir (terlalu berisiko).")
        return p

    def is_destructive_allowed(self) -> bool:
        return not self.config.security.confirm_destructive
