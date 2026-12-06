"""Orkestrator NURA: menyatukan otak, memori, skill, suara, dan pengingat."""

from __future__ import annotations

import sys
import threading
import time
from datetime import datetime
from typing import Any, Callable

from .brain import Brain
from .config import Config
from .memory import Memory
from .skills import build_registry
from .skills.base import SkillContext
from .utils import fmt_datetime_id
from .voice import SpeechToText, TextToSpeech


class Assistant:
    def __init__(self, config: Config):
        self.config = config
        self.memory = Memory(config.memory_file)
        self.registry = build_registry()
        self.tts = TextToSpeech(config.voice)
        self.stt = SpeechToText(config.voice)
        self.log_handler: Callable[[str], None] | None = None
        self.confirm_handler: Callable[[str], bool] | None = None

        self.ctx = SkillContext(
            config=config,
            memory=self.memory,
            speak=self.speak,
            confirm=self.confirm,
            log=self.log,
        )
        self.brain = Brain(config, self.registry, self.memory, self.ctx, log=self.log)
        self.notifier: Callable[[str], None] = print
        self._stop = threading.Event()
        self._scheduler: threading.Thread | None = None

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._scheduler and self._scheduler.is_alive():
            return
        self._scheduler = threading.Thread(target=self._scheduler_loop, name="nura-reminders", daemon=True)
        self._scheduler.start()
        self.tts.warm()

    def shutdown(self) -> None:
        self._stop.set()
        self.tts.shutdown()

    # ------------------------------------------------------------------
    def log(self, message: str) -> None:
        if self.log_handler:
            self.log_handler(message)

    def speak(self, text: str, block: bool = False) -> None:
        self.tts.speak(text, block=block)

    def stop_speaking(self) -> None:
        self.tts.stop()

    def confirm(self, prompt: str) -> bool:
        if self.confirm_handler is not None:
            try:
                return bool(self.confirm_handler(prompt))
            except Exception as exc:  # noqa: BLE001
                self.log(f"Konfirmasi gagal: {exc}")
                return False
        if not sys.stdin or not sys.stdin.isatty():
            self.log("Aksi berbahaya ditolak otomatis (mode non-interaktif).")
            return False
        try:
            answer = input(f"\n[KONFIRMASI] {prompt} [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return answer in ("y", "ya", "yes", "ok", "lanjut")

    def notify(self, text: str) -> None:
        self.notifier(text)
        self.speak(text)

    # ------------------------------------------------------------------
    def handle(self, text: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        self.memory.add_message("user", text)
        reply = self.brain.reply(text)
        self.memory.add_message("assistant", reply)
        return reply

    def listen_once(self, on_ready: Any = None, stop_event: Any = None) -> str | None:
        return self.stt.listen(on_ready=on_ready, stop_event=stop_event)

    def wait_for_wake_word(self) -> str | None:
        return self.stt.listen_for_wake_word()

    # ------------------------------------------------------------------
    def _scheduler_loop(self) -> None:
        while not self._stop.is_set():
            try:
                due = self.memory.pop_due()
                for reminder in due:
                    self.notify(
                        f"Pengingat #{reminder['id']}: {reminder['text']}"
                    )
            except Exception as exc:  # noqa: BLE001
                self.log(f"Scheduler error: {exc}")
            self._stop.wait(3.0)

    # ------------------------------------------------------------------
    def status(self) -> dict[str, str]:
        stats = self.memory.stats()
        return {
            "name": self.config.assistant.name,
            "user": self.config.assistant.user_name,
            "provider": self.brain.status(),
            "voice": "on" if self.tts.enabled else "off",
            "tts": self.tts.describe()["label"],
            "stt": "siap" if self.stt.enabled else "off",
            "memory": f"{stats['messages']} pesan · {stats['notes']} catatan · "
                      f"{stats['todos']} tugas · {stats['reminders']} pengingat",
            "time": fmt_datetime_id(datetime.now()),
        }
