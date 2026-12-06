"""Klien WhatsApp Cloud API (Meta) — resmi, bukan WhatsApp Web ilegal.

Dipakai untuk:
  • mengirim balasan teks ke pengguna,
  • memverifikasi webhook (GET),
  • membaca pesan masuk dari webhook (POST).

Tidak ada scraping WhatsApp Web, tidak ada penyadapan, tidak ada pengiriman
massal. Hanya nomor yang Anda izinkan.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

import requests

from ..config import WhatsAppConfig


class WhatsAppError(RuntimeError):
    pass


def _norm_number(number: str) -> str:
    digits = "".join(ch for ch in str(number) if ch.isdigit())
    return digits


class WhatsAppClient:
    def __init__(self, config: WhatsAppConfig):
        self.config = config
        self.last_error: str | None = None

    # ------------------------------------------------------------------
    @property
    def configured(self) -> bool:
        return bool(self.config.enabled and self.config.access_token
                    and self.config.phone_number_id)

    @property
    def _messages_url(self) -> str:
        return (
            f"https://graph.facebook.com/{self.config.api_version}/"
            f"{self.config.phone_number_id}/messages"
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.access_token}",
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------
    def authorized(self, number: str) -> bool:
        allowed = {_norm_number(n) for n in self.config.allowed_numbers}
        if not allowed:
            return True  # kosong = semua (diperbolehkan, tapi disarankan diisi)
        return _norm_number(number) in allowed

    def send(self, to: str, text: str) -> None:
        if not self.configured:
            raise WhatsAppError(
                "WhatsApp belum dikonfigurasi. Isi integrations.whatsapp "
                "(enabled, access_token, phone_number_id)."
            )
        text = (text or "").strip() or "(kosong)"
        # WhatsApp membatasi ~4096 karakter per pesan
        for i in range(0, len(text), 3800):
            chunk = text[i:i + 3800]
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": _norm_number(to),
                "type": "text",
                "text": {"preview_url": True, "body": chunk},
            }
            try:
                res = requests.post(
                    self._messages_url, headers=self._headers(),
                    json=payload, timeout=20,
                )
            except requests.RequestException as exc:
                self.last_error = str(exc)
                raise WhatsAppError(f"Tidak bisa menghubungi WhatsApp: {exc}") from exc
            if res.status_code >= 400:
                self.last_error = res.text[:300]
                raise WhatsAppError(
                    f"WhatsApp API error {res.status_code}: {res.text[:200]}"
                )

    # ------------------------------------------------------------------
    def verify_webhook(self, mode: str, token: str, challenge: str) -> str | None:
        """Kembalikan challenge jika verifikasi Meta valid, selain itu None."""
        if mode == "subscribe" and token == self.config.verify_token:
            return challenge
        return None

    def valid_signature(self, body: bytes, signature: str | None) -> bool:
        """Validasi header X-Hub-Signature-256 (jika app_secret diisi)."""
        if not self.config.app_secret:
            return True  # tidak bisa divalidasi; biarkan (dokumentasikan risikonya)
        if not signature or not signature.startswith("sha256="):
            return False
        expected = hmac.new(
            self.config.app_secret.encode("utf-8"), body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature.split("=", 1)[1])

    @staticmethod
    def parse_webhook(data: dict[str, Any]) -> list[dict[str, str]]:
        """Ambil daftar {from, text} dari payload webhook WhatsApp."""
        out: list[dict[str, str]] = []
        for entry in data.get("entry", []) or []:
            for change in entry.get("changes", []) or []:
                value = change.get("value", {}) or {}
                for msg in value.get("messages", []) or []:
                    if msg.get("type") != "text":
                        continue
                    sender = str(msg.get("from", "")).strip()
                    text = str((msg.get("text") or {}).get("body", "")).strip()
                    if sender and text:
                        out.append({"from": sender, "text": text})
        return out

    @staticmethod
    def mark_read(message_id: str) -> None:
        # Disediakan untuk kompatibilitas; implementasi read receipt opsional.
        _ = message_id


def timestamp() -> int:
    return int(time.time())
