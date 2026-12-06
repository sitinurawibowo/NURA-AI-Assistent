"""Otak NURA: integrasi LLM (OpenAI-compatible / Ollama) + fallback offline."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Callable

import requests

from .config import Config
from .memory import Memory
from .offline import OfflineBrain
from .skills.base import SkillContext, SkillRegistry


class Brain:
    def __init__(self, config: Config, registry: SkillRegistry, memory: Memory,
                 ctx: SkillContext, log: Callable[[str], None] | None = None):
        self.config = config
        self.registry = registry
        self.memory = memory
        self.ctx = ctx
        self.log = log or (lambda msg: None)
        self.offline = OfflineBrain(config, registry, memory, ctx)
        self._client = None
        self._ollama_ok: bool | None = None
        self.provider = self._detect_provider()

    # ------------------------------------------------------------------
    def _detect_provider(self) -> str:
        requested = (self.config.llm.provider or "auto").lower()
        if requested == "offline":
            return "offline"
        if requested == "openai":
            if self.config.llm.api_key:
                return "openai"
            self.log("Provider 'openai' dipilih tapi API key kosong -> fallback offline.")
            return "offline"
        if requested == "ollama":
            return "ollama" if self._check_ollama() else "offline"

        # auto
        if self.config.llm.api_key:
            return "openai"
        if self._check_ollama():
            return "ollama"
        return "offline"

    def _check_ollama(self) -> bool:
        if self._ollama_ok is not None:
            return self._ollama_ok
        try:
            r = requests.get(f"{self.config.ollama.base_url.rstrip('/')}/api/tags", timeout=1.5)
            self._ollama_ok = r.status_code == 200
        except requests.RequestException:
            self._ollama_ok = False
        return self._ollama_ok

    def refresh_provider(self, provider: str | None = None) -> str:
        if provider:
            self.config.llm.provider = provider
            self._ollama_ok = None
        self.provider = self._detect_provider()
        return self.provider

    def reload(self, provider: str | None = None) -> str:
        """Terapkan perubahan API key/URL/model tanpa restart proses."""
        self._client = None
        self._ollama_ok = None
        return self.refresh_provider(provider)

    def status(self) -> str:
        if self.provider == "openai":
            return f"OpenAI-compatible · {self.config.llm.model}"
        if self.provider == "ollama":
            return f"Ollama · {self.config.ollama.model}"
        return "Offline (mesin aturan lokal)"

    # ------------------------------------------------------------------
    def _system_message(self) -> dict[str, str]:
        prompt = self.config.system_prompt().replace(
            "{date}", datetime.now().strftime("%A, %d %B %Y")
        )
        return {"role": "system", "content": prompt}

    def _messages(self, text: str) -> list[dict[str, Any]]:
        history = self.memory.history(self.config.llm.history_messages)
        if not history or history[-1]["content"] != text:
            history = history + [{"role": "user", "content": text}]
        return [self._system_message()] + history

    # ------------------------------------------------------------------
    def reply(self, text: str) -> str:
        if re.search(
            r"\b(?:tes|test|cek|periksa|status)\b.{0,40}\b"
            r"(?:api|openai|llm|provider|koneksi)\b|"
            r"\b(?:api|openai|llm|provider|koneksi)\b.{0,40}\b"
            r"(?:tes|test|cek|periksa|status|online|aktif|terhubung|jalan)\b",
            text.lower(),
        ):
            return self.registry.execute("llm_status", {}, self.ctx)

        if self.provider == "offline":
            return self._offline_reply(text)

        try:
            if self.provider == "openai":
                answer = self._reply_openai(text)
            else:
                answer = self._reply_ollama(text)
            if answer and answer.strip():
                return answer.strip()
            raise RuntimeError("LLM mengembalikan jawaban kosong")
        except Exception as exc:  # noqa: BLE001
            self.log(
                f"LLM ({self.provider}) gagal: {exc} ({self._error_hint(exc)})"
            )
            offline = self.offline.reply(text)
            if offline:
                return offline
            return "Maaf, saya belum bisa memproses itu sekarang."

    @staticmethod
    def _error_hint(exc: Exception) -> str:
        """Ringkas penyebab umum kegagalan API agar mudah ditindaklanjuti."""
        text = str(exc).lower()
        status = getattr(exc, "status_code", None)
        if status == 429 or "no credits" in text or "quota" in text or "rate limit" in text:
            return "kuota/kredit API habis atau kena batas laju"
        if status == 401 or "incorrect api key" in text or "invalid api key" in text:
            return "API key tidak valid"
        if status == 404 or "model" in text and ("not found" in text or "does not exist" in text):
            return "model tidak ditemukan di provider"
        if "timed out" in text or "timeout" in text:
            return "waktu koneksi habis"
        if "connection" in text or "resolve" in text or "network" in text:
            return "jaringan tidak tersedia"
        return "layanan menolak permintaan"

    def _offline_reply(self, text: str) -> str:
        result = self.offline.reply(text)
        if result:
            return result
        return (
            "Saya belum paham perintah itu dalam mode offline.\n"
            "Ketik /help untuk melihat yang bisa saya lakukan, atau isi OPENAI_API_KEY / jalankan Ollama "
            "agar saya bisa mengobrol bebas."
        )

    # ------------------------------------------------------------------
    def _reply_openai(self, text: str) -> str:
        from openai import OpenAI

        if self._client is None:
            self._client = OpenAI(
                api_key=self.config.llm.api_key,
                base_url=self.config.llm.base_url,
                timeout=self.config.llm.timeout,
            )
        messages: list[dict[str, Any]] = self._messages(text)
        tools = self.registry.specs()

        for _ in range(max(1, self.config.llm.max_tool_rounds)):
            request: dict[str, Any] = {
                "model": self.config.llm.model,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
                "temperature": self.config.llm.temperature,
            }
            if self.config.llm.model.lower().startswith("gpt-6"):
                request["reasoning_effort"] = "none"
            resp = self._client.chat.completions.create(**request)
            msg = resp.choices[0].message
            if not msg.tool_calls:
                return msg.content or ""

            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in msg.tool_calls
                ],
            })
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = self.registry.execute(tc.function.name, args, self.ctx)
                self.log(f"tool: {tc.function.name}({args}) -> {result[:160]}")
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

        return "Saya butuh terlalu banyak langkah untuk menyelesaikan itu. Coba permintaan yang lebih spesifik."

    # ------------------------------------------------------------------
    def _reply_ollama(self, text: str) -> str:
        url = f"{self.config.ollama.base_url.rstrip('/')}/api/chat"
        messages: list[dict[str, Any]] = self._messages(text)
        tools = self.registry.specs()

        for _ in range(max(1, self.config.llm.max_tool_rounds)):
            payload = {
                "model": self.config.ollama.model,
                "messages": messages,
                "tools": tools,
                "stream": False,
                "options": {"temperature": self.config.llm.temperature},
            }
            r = requests.post(url, json=payload, timeout=self.config.llm.timeout)
            r.raise_for_status()
            message = r.json().get("message", {})
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                return message.get("content") or ""

            messages.append({
                "role": "assistant",
                "content": message.get("content") or "",
                "tool_calls": tool_calls,
            })
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                args = fn.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                result = self.registry.execute(name, args or {}, self.ctx)
                self.log(f"tool: {name}({args}) -> {result[:160]}")
                messages.append({"role": "tool", "content": result})

        return "Saya butuh terlalu banyak langkah untuk menyelesaikan itu. Coba permintaan yang lebih spesifik."
