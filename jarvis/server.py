"""Server web NURA: REST API + dashboard + webhook WhatsApp.

Jalankan:
    python main.py --api
    python main.py --api --api-host 0.0.0.0 --api-port 8765

Default hanya 127.0.0.1 supaya tidak terbuka ke jaringan tanpa sengaja.
Jika `integrations.api.api_key` diisi, semua endpoint /api/* wajib header
`X-API-Key`.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from .assistant import Assistant
from .config import ENV_FILE, save_env
from .integrations.whatsapp import WhatsAppClient, WhatsAppError
from .llm_presets import PRESETS as LLM_PRESETS

log = logging.getLogger("nura.api")
DASHBOARD = Path(__file__).resolve().parent / "ui" / "dashboard.html"

LANGUAGES = [
    {"code": "id-ID", "label": "Bahasa Indonesia"},
    {"code": "en-US", "label": "English (US)"},
    {"code": "en-GB", "label": "English (UK)"},
    {"code": "ms-MY", "label": "Bahasa Melayu"},
    {"code": "zh-CN", "label": "中文 (Mandarin)"},
    {"code": "ja-JP", "label": "日本語 (Jepang)"},
]

VOICES: dict[str, list[dict[str, str]]] = {
    "id-ID": [
        {"id": "id-ID-ArdiNeural", "label": "Ardi — pria Indonesia · ramah, positif (neural)"},
        {"id": "id-ID-GadisNeural", "label": "Gadis — wanita Indonesia · ramah, positif (neural)"},
    ],
    "en-US": [
        {"id": "en-US-AvaNeural", "label": "Ava — perempuan · ekspresif, peduli (neural)"},
        {"id": "en-US-AndrewNeural", "label": "Andrew — laki-laki · hangat, percaya diri (neural)"},
        {"id": "en-US-EmmaNeural", "label": "Emma — perempuan · ceria, jelas (neural)"},
        {"id": "en-US-BrianNeural", "label": "Brian — laki-laki · mudah didekati, santai (neural)"},
        {"id": "en-US-AnaNeural", "label": "Ana — perempuan · imut (neural)"},
        {"id": "en-US-AndrewMultilingualNeural", "label": "Andrew — laki-laki · hangat, percaya diri · multibahasa (neural)"},
        {"id": "en-US-AriaNeural", "label": "Aria — perempuan · positif, percaya diri (neural)"},
        {"id": "en-US-AvaMultilingualNeural", "label": "Ava — perempuan · ekspresif, peduli · multibahasa (neural)"},
        {"id": "en-US-BrianMultilingualNeural", "label": "Brian — laki-laki · mudah didekati, santai · multibahasa (neural)"},
        {"id": "en-US-ChristopherNeural", "label": "Christopher — laki-laki · andal, berwibawa (neural)"},
        {"id": "en-US-EmmaMultilingualNeural", "label": "Emma — perempuan · ceria, jelas · multibahasa (neural)"},
        {"id": "en-US-EricNeural", "label": "Eric — laki-laki · rasional (neural)"},
        {"id": "en-US-GuyNeural", "label": "Guy — laki-laki · bersemangat (neural)"},
        {"id": "en-US-JennyNeural", "label": "Jenny — perempuan · ramah, perhatian (neural)"},
        {"id": "en-US-MichelleNeural", "label": "Michelle — perempuan · ramah, menyenangkan (neural)"},
        {"id": "en-US-RogerNeural", "label": "Roger — laki-laki · hidup (neural)"},
        {"id": "en-US-SteffanNeural", "label": "Steffan — laki-laki · rasional (neural)"},
    ],
    "en-GB": [
        {"id": "en-GB-LibbyNeural", "label": "Libby — perempuan · ramah, positif (neural)"},
        {"id": "en-GB-MaisieNeural", "label": "Maisie — perempuan · ramah, positif (neural)"},
        {"id": "en-GB-RyanNeural", "label": "Ryan — laki-laki · ramah, positif (neural)"},
        {"id": "en-GB-SoniaNeural", "label": "Sonia — perempuan · ramah, positif (neural)"},
        {"id": "en-GB-ThomasNeural", "label": "Thomas — laki-laki · ramah, positif (neural)"},
    ],
    "ms-MY": [
        {"id": "ms-MY-OsmanNeural", "label": "Osman — laki-laki · ramah, positif (neural)"},
        {"id": "ms-MY-YasminNeural", "label": "Yasmin — perempuan · ramah, positif (neural)"},
    ],
    "zh-CN": [
        {"id": "zh-CN-XiaoxiaoNeural", "label": "Xiaoxiao — perempuan · hangat (neural)"},
        {"id": "zh-CN-XiaoyiNeural", "label": "Xiaoyi — perempuan · hidup (neural)"},
        {"id": "zh-CN-YunjianNeural", "label": "Yunjian — laki-laki · bersemangat (neural)"},
        {"id": "zh-CN-YunxiNeural", "label": "Yunxi — laki-laki · hidup, ceria (neural)"},
        {"id": "zh-CN-YunxiaNeural", "label": "Yunxia — laki-laki · imut (neural)"},
        {"id": "zh-CN-YunyangNeural", "label": "Yunyang — laki-laki · profesional, andal (neural)"},
    ],
    "ja-JP": [
        {"id": "ja-JP-KeitaNeural", "label": "Keita — laki-laki · ramah, positif (neural)"},
        {"id": "ja-JP-NanamiNeural", "label": "Nanami — perempuan · ramah, positif (neural)"},
    ],
}

_LANG_RE = re.compile(r"^[a-z]{2,3}-[A-Za-z]{2}$")
_PROVIDERS = ("auto", "openai", "ollama", "offline")
_ENGINES = ("auto", "edge", "sapi")


def _secret(value: str | None) -> dict[str, Any]:
    value = (value or "").strip()
    if not value:
        return {"set": False, "hint": ""}
    hint = ("••••" + value[-4:]) if len(value) >= 8 else "••••"
    return {"set": True, "hint": hint}


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _secret_input(value: Any) -> str | None:
    """Kembalikan None bila tidak diubah, "" bila dihapus, atau nilai baru."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.upper() in ("__CLEAR__", "CLEAR", "-"):
        return ""
    return text


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "ya", "on")


def _as_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float, low: float, high: float) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return default


def _split_ids(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return [x.strip() for x in re.split(r"[,;\s]+", str(value or "")) if x.strip()]


def _error(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


def create_app(assistant: Assistant) -> FastAPI:
    config = assistant.config
    wa_client = WhatsAppClient(config.integrations.whatsapp)

    # API tidak punya konfirmasi interaktif: tolak aksi berbahaya.
    # Jika GUI sudah memasang handler konfirmasi, biarkan (pengguna melihat dialog).
    if assistant.confirm_handler is None:
        assistant.confirm_handler = lambda prompt: False

    app = FastAPI(
        title="NURA API",
        description="REST API + dashboard untuk asisten personal NURA.",
        version="1.0.0",
    )

    if config.integrations.api.allow_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # ------------------------------------------------------------------
    def require_key(x_api_key: str | None = Header(default=None)) -> None:
        expected = config.integrations.api.api_key
        if expected and x_api_key != expected:
            raise HTTPException(status_code=401, detail="X-API-Key tidak valid.")

    # ------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> HTMLResponse:
        if DASHBOARD.exists():
            return HTMLResponse(DASHBOARD.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>NURA API</h1><p>Dashboard tidak ditemukan.</p>")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "name": config.assistant.name}

    @app.get("/api/status")
    def api_status(_: None = Depends(require_key)) -> dict[str, Any]:
        st = assistant.status()
        st["integrations"] = {
            "telegram": bool(config.integrations.telegram.enabled
                             and config.integrations.telegram.bot_token),
            "whatsapp": wa_client.configured,
            "homeassistant": bool(config.integrations.homeassistant.enabled
                                  and config.integrations.homeassistant.token),
        }
        return {"ok": True, "status": st}

    @app.get("/api/data")
    def api_data(_: None = Depends(require_key)) -> dict[str, Any]:
        from datetime import datetime

        from .utils import fmt_datetime_id

        mem = assistant.memory
        reminders = [
            {
                **r,
                "when": fmt_datetime_id(datetime.fromtimestamp(r["due"])),
            }
            for r in mem.reminders()
        ]
        return {
            "ok": True,
            "notes": mem.notes(limit=50),
            "todos": mem.todos(only_open=False),
            "reminders": reminders,
            "facts": mem.recall(),
            "stats": mem.stats(),
        }

    @app.get("/api/skills")
    def api_skills(_: None = Depends(require_key)) -> dict[str, Any]:
        groups: dict[str, list[dict[str, Any]]] = {}
        for category, skills in assistant.registry.grouped().items():
            groups[category] = [
                {
                    "name": s.name,
                    "description": s.description,
                    "dangerous": s.dangerous,
                    "parameters": s.parameters,
                }
                for s in skills
            ]
        return {"ok": True, "categories": groups}

    # ------------------------------------------------------------------
    # Pengaturan: audio & API key
    def _settings_snapshot() -> dict[str, Any]:
        v = config.voice
        llm = config.llm
        tg = config.integrations.telegram
        wa = config.integrations.whatsapp
        ha = config.integrations.homeassistant
        api = config.integrations.api
        return {
            "audio": {
                "language": v.language,
                "tts_voice": v.tts_voice,
                "tts_engine": v.tts_engine,
                "tts_rate": v.tts_rate,
                "tts_volume": v.tts_volume,
                "voice_enabled": v.enabled,
                "tts_enabled": v.tts_enabled,
                "stt_enabled": v.stt_enabled,
                "wake_word": v.wake_word,
                "require_wake_word": v.require_wake_word,
                "input_device": v.input_device,
                "status": assistant.tts.describe(),
            },
            "languages": LANGUAGES,
            "voices": VOICES,
            "llm": {
                "provider": llm.provider,
                "model": llm.model,
                "base_url": llm.base_url,
                "temperature": llm.temperature,
                "api_key": _secret(llm.api_key),
                "ollama_base_url": config.ollama.base_url,
                "ollama_model": config.ollama.model,
            },
            "llm_presets": [
                {
                    "id": p["id"],
                    "label": p["label"],
                    "mode": p.get("mode", "openai"),
                    "base_url": p.get("base_url", ""),
                    "models": list(p.get("models") or []),
                    "needs_key": bool(p.get("needs_key", True)),
                    "note": p.get("note", ""),
                }
                for p in LLM_PRESETS
            ],
            "telegram": {
                "enabled": tg.enabled,
                "bot_token": _secret(tg.bot_token),
                "allowed_chat_ids": ", ".join(tg.allowed_chat_ids),
            },
            "whatsapp": {
                "enabled": wa.enabled,
                "access_token": _secret(wa.access_token),
                "phone_number_id": wa.phone_number_id,
                "verify_token": wa.verify_token,
                "app_secret": _secret(wa.app_secret),
                "allowed_numbers": ", ".join(wa.allowed_numbers),
            },
            "homeassistant": {
                "enabled": ha.enabled,
                "base_url": ha.base_url,
                "token": _secret(ha.token),
                "allow_lock_control": ha.allow_lock_control,
            },
            "api": {
                "host": api.host,
                "port": api.port,
                "api_key": _secret(api.api_key),
                "allow_cors": api.allow_cors,
            },
            "env_file": str(ENV_FILE),
        }

    @app.get("/api/settings")
    def api_settings(_: None = Depends(require_key)) -> dict[str, Any]:
        return {"ok": True, "settings": _settings_snapshot()}

    @app.post("/api/settings/audio")
    async def api_settings_audio(
        request: Request, _: None = Depends(require_key)
    ) -> Any:
        try:
            data = await request.json()
        except json.JSONDecodeError:
            return _error("Body harus JSON.")
        if not isinstance(data, dict):
            return _error("Body harus objek JSON.")

        v = config.voice
        before = {
            "NURA_VOICE_LANGUAGE": v.language,
            "NURA_TTS_VOICE": v.tts_voice,
            "NURA_TTS_ENGINE": v.tts_engine,
            "NURA_TTS_RATE": str(v.tts_rate),
            "NURA_TTS_VOLUME": str(v.tts_volume),
            "NURA_VOICE_ENABLED": "1" if v.enabled else "0",
            "NURA_TTS_ENABLED": "1" if v.tts_enabled else "0",
            "NURA_STT_ENABLED": "1" if v.stt_enabled else "0",
            "NURA_WAKE_WORD": v.wake_word,
            "NURA_REQUIRE_WAKE_WORD": "1" if v.require_wake_word else "0",
            "NURA_MIC_DEVICE": v.input_device,
        }
        language = _text(data.get("language"), v.language)
        if not _LANG_RE.match(language):
            return _error("Kode bahasa tidak valid (contoh: id-ID atau en-US).")

        engine = _text(data.get("tts_engine"), v.tts_engine).lower()
        if engine not in _ENGINES:
            return _error("Mesin suara harus salah satu: auto, edge, sapi.")

        voice = _text(data.get("tts_voice"), v.tts_voice)
        if not voice:
            return _error("Nama voice tidak boleh kosong.")
        wake_word = _text(data.get("wake_word"), v.wake_word)
        if not wake_word:
            return _error("Kata kunci tidak boleh kosong.")

        v.language = language
        v.tts_engine = engine
        v.tts_voice = voice
        v.tts_rate = _as_int(data.get("tts_rate"), v.tts_rate, 80, 350)
        v.tts_volume = round(_as_float(data.get("tts_volume"), v.tts_volume, 0.0, 2.0), 2)
        v.enabled = _as_bool(data.get("voice_enabled"), v.enabled)
        v.tts_enabled = _as_bool(data.get("tts_enabled"), v.tts_enabled)
        v.stt_enabled = _as_bool(data.get("stt_enabled"), v.stt_enabled)
        v.wake_word = wake_word
        v.require_wake_word = _as_bool(
            data.get("require_wake_word"), v.require_wake_word
        )
        v.input_device = _text(data.get("input_device"), v.input_device)
        config.assistant.language = language

        assistant.tts.refresh()
        assistant.stt.enabled = bool(v.enabled and v.stt_enabled)

        after = {
            "NURA_VOICE_LANGUAGE": v.language,
            "NURA_TTS_VOICE": v.tts_voice,
            "NURA_TTS_ENGINE": v.tts_engine,
            "NURA_TTS_RATE": str(v.tts_rate),
            "NURA_TTS_VOLUME": str(v.tts_volume),
            "NURA_VOICE_ENABLED": "1" if v.enabled else "0",
            "NURA_TTS_ENABLED": "1" if v.tts_enabled else "0",
            "NURA_STT_ENABLED": "1" if v.stt_enabled else "0",
            "NURA_WAKE_WORD": v.wake_word,
            "NURA_REQUIRE_WAKE_WORD": "1" if v.require_wake_word else "0",
            "NURA_MIC_DEVICE": v.input_device,
        }
        changes = {k: val for k, val in after.items() if before.get(k) != val}
        if changes:
            save_env(changes)
        return {"ok": True, "settings": _settings_snapshot()}

    @app.post("/api/settings/audio/test")
    async def api_settings_audio_test(
        request: Request, _: None = Depends(require_key)
    ) -> Any:
        import asyncio

        try:
            data = await request.json()
        except json.JSONDecodeError:
            data = {}
        text = _text((data or {}).get("text")) or "Halo Bos, suara NURA sudah siap."
        if not assistant.tts.enabled:
            return _error("Suara NURA sedang nonaktif. Aktifkan TTS lalu simpan.", 409)
        await asyncio.to_thread(assistant.tts.speak, text)
        return {"ok": True, "spoken": text}

    @app.post("/api/settings/keys")
    async def api_settings_keys(
        request: Request, _: None = Depends(require_key)
    ) -> Any:
        try:
            data = await request.json()
        except json.JSONDecodeError:
            return _error("Body harus JSON.")
        if not isinstance(data, dict):
            return _error("Body harus objek JSON.")

        restart = False
        llm_in = data.get("llm") or {}
        tg_in = data.get("telegram") or {}
        wa_in = data.get("whatsapp") or {}
        ha_in = data.get("homeassistant") or {}
        api_in = data.get("api") or {}

        llm, ollama = config.llm, config.ollama
        tg = config.integrations.telegram
        wa = config.integrations.whatsapp
        ha = config.integrations.homeassistant
        api = config.integrations.api

        before = {
            "NURA_PROVIDER": llm.provider,
            "NURA_MODEL": llm.model,
            "OPENAI_BASE_URL": llm.base_url,
            "OPENAI_API_KEY": llm.api_key,
            "NURA_OLLAMA_URL": ollama.base_url,
            "NURA_OLLAMA_MODEL": ollama.model,
            "TELEGRAM_ENABLED": "1" if tg.enabled else "0",
            "TELEGRAM_BOT_TOKEN": tg.bot_token,
            "TELEGRAM_ALLOWED_CHAT_IDS": ",".join(tg.allowed_chat_ids),
            "WHATSAPP_ENABLED": "1" if wa.enabled else "0",
            "WHATSAPP_ACCESS_TOKEN": wa.access_token,
            "WHATSAPP_PHONE_NUMBER_ID": wa.phone_number_id,
            "WHATSAPP_VERIFY_TOKEN": wa.verify_token,
            "WHATSAPP_APP_SECRET": wa.app_secret,
            "WHATSAPP_ALLOWED_NUMBERS": ",".join(wa.allowed_numbers),
            "HA_ENABLED": "1" if ha.enabled else "0",
            "HA_BASE_URL": ha.base_url,
            "HA_TOKEN": ha.token,
            "HA_ALLOW_LOCK": "1" if ha.allow_lock_control else "0",
            "NURA_API_KEY": api.api_key,
            "NURA_API_HOST": api.host,
            "NURA_API_PORT": str(api.port),
            "NURA_API_ALLOW_CORS": "1" if api.allow_cors else "0",
        }

        # --- LLM / Ollama ---
        if "provider" in llm_in:
            provider = _text(llm_in.get("provider")).lower()
            if provider not in _PROVIDERS:
                return _error("Provider harus: auto, openai, ollama, offline.")
            llm.provider = provider
        if _text(llm_in.get("model")):
            llm.model = _text(llm_in.get("model"))
        if _text(llm_in.get("base_url")):
            llm.base_url = _text(llm_in.get("base_url"))
        llm.temperature = round(
            _as_float(llm_in.get("temperature"), llm.temperature, 0.0, 2.0), 2
        )
        new_openai_key = _secret_input(llm_in.get("api_key"))
        if new_openai_key is not None:
            llm.api_key = new_openai_key
        if _text(llm_in.get("ollama_base_url")):
            ollama.base_url = _text(llm_in.get("ollama_base_url"))
        if _text(llm_in.get("ollama_model")):
            ollama.model = _text(llm_in.get("ollama_model"))

        # --- Telegram ---
        tg.enabled = _as_bool(tg_in.get("enabled"), tg.enabled)
        new_tg = _secret_input(tg_in.get("bot_token"))
        if new_tg is not None:
            tg.bot_token = new_tg
        if "allowed_chat_ids" in tg_in:
            tg.allowed_chat_ids = _split_ids(tg_in.get("allowed_chat_ids"))

        # --- WhatsApp ---
        wa.enabled = _as_bool(wa_in.get("enabled"), wa.enabled)
        new_wa = _secret_input(wa_in.get("access_token"))
        if new_wa is not None:
            wa.access_token = new_wa
        if _text(wa_in.get("phone_number_id")):
            wa.phone_number_id = _text(wa_in.get("phone_number_id"))
        if _text(wa_in.get("verify_token")):
            wa.verify_token = _text(wa_in.get("verify_token"))
        new_secret = _secret_input(wa_in.get("app_secret"))
        if new_secret is not None:
            wa.app_secret = new_secret
        if "allowed_numbers" in wa_in:
            wa.allowed_numbers = _split_ids(wa_in.get("allowed_numbers"))

        # --- Home Assistant ---
        ha.enabled = _as_bool(ha_in.get("enabled"), ha.enabled)
        if _text(ha_in.get("base_url")):
            ha.base_url = _text(ha_in.get("base_url"))
        new_ha = _secret_input(ha_in.get("token"))
        if new_ha is not None:
            ha.token = new_ha
        ha.allow_lock_control = _as_bool(
            ha_in.get("allow_lock_control"), ha.allow_lock_control
        )

        # --- API server ---
        new_api_key = _secret_input(api_in.get("api_key"))
        if new_api_key is not None:
            api.api_key = new_api_key
        host = _text(api_in.get("host"))
        if host and host != api.host:
            api.host = host
            restart = True
        try:
            port = int(api_in.get("port")) if "port" in api_in else api.port
            if port != api.port:
                api.port = port
                restart = True
        except (TypeError, ValueError):
            return _error("Port API harus angka.")
        api.allow_cors = _as_bool(api_in.get("allow_cors"), api.allow_cors)

        after = {
            "NURA_PROVIDER": llm.provider,
            "NURA_MODEL": llm.model,
            "OPENAI_BASE_URL": llm.base_url,
            "OPENAI_API_KEY": llm.api_key,
            "NURA_OLLAMA_URL": ollama.base_url,
            "NURA_OLLAMA_MODEL": ollama.model,
            "TELEGRAM_ENABLED": "1" if tg.enabled else "0",
            "TELEGRAM_BOT_TOKEN": tg.bot_token,
            "TELEGRAM_ALLOWED_CHAT_IDS": ",".join(tg.allowed_chat_ids),
            "WHATSAPP_ENABLED": "1" if wa.enabled else "0",
            "WHATSAPP_ACCESS_TOKEN": wa.access_token,
            "WHATSAPP_PHONE_NUMBER_ID": wa.phone_number_id,
            "WHATSAPP_VERIFY_TOKEN": wa.verify_token,
            "WHATSAPP_APP_SECRET": wa.app_secret,
            "WHATSAPP_ALLOWED_NUMBERS": ",".join(wa.allowed_numbers),
            "HA_ENABLED": "1" if ha.enabled else "0",
            "HA_BASE_URL": ha.base_url,
            "HA_TOKEN": ha.token,
            "HA_ALLOW_LOCK": "1" if ha.allow_lock_control else "0",
            "NURA_API_KEY": api.api_key,
            "NURA_API_HOST": api.host,
            "NURA_API_PORT": str(api.port),
            "NURA_API_ALLOW_CORS": "1" if api.allow_cors else "0",
        }
        changes = {k: val for k, val in after.items() if before.get(k) != val}
        if changes:
            save_env(changes)

        # Terapkan otak dengan key/URL baru tanpa restart.
        assistant.brain.reload()

        return {
            "ok": True,
            "restart_required": restart,
            "provider": assistant.brain.provider,
            "settings": _settings_snapshot(),
        }

    @app.post("/api/settings/llm/test")
    async def api_settings_llm_test(
        request: Request, _: None = Depends(require_key)
    ) -> Any:
        import asyncio

        import requests

        try:
            data = await request.json()
        except json.JSONDecodeError:
            data = {}
        if not isinstance(data, dict):
            data = {}

        provider = _text(data.get("provider"), config.llm.provider).lower()
        base_url = _text(data.get("base_url"), config.llm.base_url).rstrip("/")
        model = _text(data.get("model"), config.llm.model)
        key = _secret_input(data.get("api_key"))
        if key is None:
            key = config.llm.api_key

        if provider == "offline":
            return {
                "ok": True, "provider": "offline",
                "message": "Mode offline aktif — tidak perlu API key.",
            }

        if provider == "ollama":
            url = _text(
                data.get("ollama_base_url"), config.ollama.base_url
            ).rstrip("/")
            target = _text(data.get("ollama_model"), config.ollama.model)
            try:
                res = await asyncio.to_thread(
                    lambda: requests.get(f"{url}/api/tags", timeout=8)
                )
            except requests.RequestException as exc:
                return {
                    "ok": False, "reachable": False,
                    "error": f"Ollama tidak bisa dihubungi di {url}: {exc}",
                }
            if res.status_code != 200:
                return {
                    "ok": False, "reachable": True, "status": res.status_code,
                    "error": f"HTTP {res.status_code}: {res.text[:300]}",
                }
            names = [str(m.get("name", "")) for m in (res.json().get("models") or [])]
            available = target in names or any(
                n.split(":")[0] == target for n in names
            )
            return {
                "ok": True, "reachable": True, "provider": "ollama",
                "model_available": available, "models": names[:20],
                "message": (
                    f"Ollama OK · {len(names)} model terpasang."
                    + ("" if available else f" Model '{target}' belum di-pull.")
                ),
            }

        if not key:
            return _error("API key masih kosong. Isi dulu API key OpenAI/kompatibel.")

        base_url = base_url or "https://api.openai.com/v1"
        headers = {"Authorization": f"Bearer {key}"}
        if base_url.lower().startswith("https://api.anthropic.com"):
            headers = {
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
            }
        try:
            res = await asyncio.to_thread(
                lambda: requests.get(
                    f"{base_url}/models",
                    headers=headers,
                    timeout=10,
                )
            )
        except requests.RequestException as exc:
            return {
                "ok": False, "reachable": False,
                "error": f"Tidak bisa menghubungi {base_url}: {exc}",
            }
        if res.status_code != 200:
            try:
                detail = res.json().get("error", {}).get("message", "")
            except (ValueError, AttributeError):
                detail = ""
            detail = detail or res.text[:300]
            return {
                "ok": False, "reachable": True, "status": res.status_code,
                "error": f"HTTP {res.status_code}: {detail}",
            }
        try:
            payload = res.json()
        except ValueError:
            payload = {}
        ids = [
            str(m.get("id", ""))
            for m in (payload.get("data") or [])
            if isinstance(m, dict)
        ]
        listed = model in ids if ids else None
        message = "Koneksi & API key valid."
        if listed is False and ids:
            message += f" Model '{model}' tidak ada di daftar — cek nama model."
        return {
            "ok": True, "reachable": True, "provider": provider,
            "status": 200, "model": model, "model_available": listed,
            "models": ids[:15], "message": message,
        }

    @app.post("/api/chat")
    async def api_chat(request: Request, _: None = Depends(require_key)) -> Any:
        import asyncio

        try:
            payload = await request.json()
        except json.JSONDecodeError:
            return _error("Body harus JSON.")
        text = str(payload.get("text", "")).strip()
        if not text:
            return _error("Field 'text' wajib diisi.")
        reply = await asyncio.to_thread(assistant.handle, text)
        return {"ok": True, "reply": reply, "text": text}

    @app.post("/api/skill")
    async def api_skill(request: Request, _: None = Depends(require_key)) -> Any:
        import asyncio

        try:
            payload = await request.json()
        except json.JSONDecodeError:
            return _error("Body harus JSON.")
        name = str(payload.get("name", "")).strip()
        args = payload.get("args") or {}
        if not isinstance(args, dict):
            return _error("Field 'args' harus objek.")
        if not name:
            return _error("Field 'name' wajib diisi.")
        if assistant.registry.get(name) is None:
            return _error(f"Skill '{name}' tidak ditemukan.", 404)
        result = await asyncio.to_thread(
            assistant.registry.execute, name, args, assistant.ctx
        )
        return {"ok": True, "result": result}

    # ------------------------------------------------------------------
    # WhatsApp webhook
    @app.get("/webhook/whatsapp", response_class=PlainTextResponse)
    async def wa_verify(request: Request) -> PlainTextResponse:
        mode = request.query_params.get("hub.mode", "")
        token = request.query_params.get("hub.verify_token", "")
        challenge = request.query_params.get("hub.challenge", "")
        result = wa_client.verify_webhook(mode, token, challenge)
        if result is None:
            raise HTTPException(status_code=403, detail="Verifikasi webhook gagal.")
        return PlainTextResponse(result)

    @app.post("/webhook/whatsapp")
    async def wa_webhook(request: Request) -> Any:
        import asyncio

        body = await request.body()
        signature = request.headers.get("X-Hub-Signature-256")
        if not wa_client.valid_signature(body, signature):
            raise HTTPException(status_code=403, detail="Signature tidak valid.")

        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _error("Payload bukan JSON.")

        messages = wa_client.parse_webhook(data)
        for msg in messages:
            sender, text = msg["from"], msg["text"]
            if not wa_client.authorized(sender):
                try:
                    await asyncio.to_thread(
                        wa_client.send, sender,
                        "Maaf, nomor ini belum diizinkan. "
                        "Tambahkan ke WHATSAPP_ALLOWED_NUMBERS / config.yaml.",
                    )
                except WhatsAppError:
                    pass
                continue
            try:
                reply = await asyncio.to_thread(assistant.handle, text)
                await asyncio.to_thread(wa_client.send, sender, reply)
            except WhatsAppError as exc:
                log.error("WhatsApp kirim gagal: %s", exc)
            except Exception as exc:  # noqa: BLE001
                log.exception("WhatsApp handler error: %s", exc)

        # WhatsApp mengharapkan 200 OK cepat
        return {"ok": True, "handled": len(messages)}

    return app


def run_api(assistant: Assistant) -> None:
    import uvicorn

    api = assistant.config.integrations.api
    app = create_app(assistant)
    print(f"NURA API + dashboard: http://{api.host}:{api.port}")
    if api.api_key:
        print("API key aktif — sertakan header X-API-Key.")
    else:
        print("PERINGATAN: API key kosong. Jangan buka ke jaringan publik.")
    uvicorn.run(app, host=api.host, port=api.port, log_level="info")
