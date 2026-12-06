"""Bot Telegram resmi (Bot API, long polling).

Tidak butuh library tambahan; memakai HTTPS API Telegram via requests.
Keamanan: hanya chat ID di allowlist yang dilayani.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

import requests

from ..config import TelegramConfig


class TelegramBot:
    def __init__(self, config: TelegramConfig, assistant, log: Callable[[str], None] | None = None):
        self.config = config
        self.assistant = assistant
        self.log = log or (lambda msg: None)
        self.offset = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------------
    @property
    def configured(self) -> bool:
        return bool(self.config.enabled and self.config.bot_token)

    @property
    def _base(self) -> str:
        return f"https://api.telegram.org/bot{self.config.bot_token}"

    def _call(self, method: str, http_timeout: int = 20, **params: Any) -> Any:
        try:
            res = requests.post(
                f"{self._base}/{method}", json=params, timeout=http_timeout
            )
            data = res.json()
        except requests.RequestException as exc:
            raise RuntimeError(f"Telegram tidak bisa dihubungi: {exc}") from exc
        except ValueError as exc:
            raise RuntimeError("Respons Telegram bukan JSON.") from exc
        if not data.get("ok"):
            raise RuntimeError(f"Telegram API error: {data.get('description', 'unknown')}")
        return data.get("result")

    # ------------------------------------------------------------------
    def send(self, chat_id: int | str, text: str) -> None:
        text = (text or "").strip() or "(kosong)"
        for i in range(0, len(text), 3800):
            chunk = text[i:i + 3800]
            try:
                self._call(
                    "sendMessage", chat_id=chat_id, text=chunk,
                    disable_web_page_preview=True,
                )
            except RuntimeError as exc:
                self.last_error = str(exc)
                self.log(f"Telegram send gagal: {exc}")
                break

    def _authorized(self, chat_id: int | str) -> bool:
        allowed = {str(x).strip() for x in self.config.allowed_chat_ids}
        return str(chat_id) in allowed

    def _typing(self, chat_id: int | str) -> None:
        try:
            self._call("sendChatAction", chat_id=chat_id, action="typing")
        except RuntimeError:
            pass

    # ------------------------------------------------------------------
    def _handle_update(self, update: dict[str, Any]) -> None:
        message = update.get("message") or update.get("edited_message") or {}
        chat = message.get("chat", {})
        chat_id = chat.get("id")
        text = (message.get("text") or "").strip()
        if not chat_id or not text:
            return

        command = text.split()[0].lower() if text.startswith("/") else ""

        if command == "/start":
            self.send(
                chat_id,
                f"Halo! Saya {self.assistant.config.assistant.name}, asisten AI Anda.\n"
                f"Chat ID Anda: {chat_id}\n"
                f"Tambahkan ID ini ke integrations.telegram.allowed_chat_ids di config.yaml "
                f"lalu restart agar saya bisa melayani Anda.",
            )
            return

        if not self._authorized(chat_id):
            self.send(
                chat_id,
                f"Maaf, chat ini belum diizinkan.\nChat ID Anda: {chat_id}\n"
                f"Tambahkan ke integrations.telegram.allowed_chat_ids di config.yaml.",
            )
            return

        if command == "/status":
            st = self.assistant.status()
            self.send(chat_id, "\n".join(f"{k}: {v}" for k, v in st.items()))
            return
        if command == "/reset":
            n = self.assistant.memory.clear_history()
            self.send(chat_id, f"Riwayat dihapus ({n} pesan).")
            return
        if command in ("/help", "/start"):
            self.send(
                chat_id,
                "Kirim pesan biasa dan saya akan menjawab.\n"
                "Perintah: /status, /reset, /help.\n"
                "Contoh: 'status sistem', 'cuaca Jakarta', 'nyalakan lampu ruang tamu'.",
            )
            return

        self._typing(chat_id)
        try:
            reply = self.assistant.handle(text)
        except Exception as exc:  # noqa: BLE001
            reply = f"Maaf, terjadi kesalahan: {exc}"
        self.send(chat_id, reply)

    # ------------------------------------------------------------------
    def run_polling(self) -> None:
        if not self.configured:
            raise RuntimeError(
                "Telegram belum aktif. Isi bot_token dan set enabled: true "
                "(atau TELEGRAM_BOT_TOKEN di .env)."
            )
        self.log("Telegram bot mulai polling...")
        while not self._stop.is_set():
            try:
                updates = self._call(
                    "getUpdates",
                    http_timeout=self.config.poll_timeout + 10,
                    offset=self.offset,
                    timeout=self.config.poll_timeout,
                    allowed_updates=["message", "edited_message"],
                )
                for update in updates or []:
                    self.offset = int(update["update_id"]) + 1
                    try:
                        self._handle_update(update)
                    except Exception as exc:  # noqa: BLE001
                        self.last_error = str(exc)
                        self.log(f"Telegram update error: {exc}")
            except RuntimeError as exc:
                self.last_error = str(exc)
                self.log(str(exc))
                time.sleep(3)
            except Exception as exc:  # noqa: BLE001
                self.last_error = str(exc)
                self.log(f"Telegram loop error: {exc}")
                time.sleep(3)
        self.log("Telegram bot berhenti.")

    def start_background(self) -> bool:
        if not self.configured:
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._stop.clear()
        self._thread = threading.Thread(
            target=self.run_polling, name="nura-telegram", daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
