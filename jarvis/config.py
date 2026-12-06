"""Konfigurasi NURA: membaca config.yaml + variabel lingkungan (.env)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"

_SAFE_ENV = re.compile(r"^[A-Za-z0-9_\-.:/@+,]*$")


def _build(cls: type, data: dict[str, Any] | None):
    """Bangun dataclass dari dict, abaikan key yang tidak dikenal."""
    data = data or {}
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in known})


def _env_str(name: str, default: str) -> str:
    v = os.getenv(name)
    return v.strip() if v and v.strip() else default


def _env_bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or not v.strip():
        return default
    return v.strip().lower() in ("1", "true", "yes", "ya", "on")


def _env_line(key: str, value: str) -> str:
    """Format satu baris KEY=value untuk file .env."""
    if value and _SAFE_ENV.match(value):
        return f"{key}={value}"
    escaped = (
        str(value)
        .replace("\\", "\\\\")
        .replace("\r", "")
        .replace("\n", "\\n")
        .replace('"', '\\"')
    )
    return f'{key}="{escaped}"'


def save_env(updates: dict[str, str | None]) -> Path:
    """Perbarui variabel di .env tanpa menghapus komentar/baris lain.

    Nilai ``None`` (atau string kosong) menghapus variabel tersebut dari file.
    Mengembalikan path file .env.
    """
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if ENV_FILE.exists():
        lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()

    pending = {k: v for k, v in updates.items() if k}
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            out.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        if key in pending:
            value = pending.pop(key)
            if value is not None and str(value) != "":
                out.append(_env_line(key, str(value)))
            # nilai kosong/None = hapus baris
        else:
            out.append(line)

    if pending:
        if out and out[-1].strip():
            out.append("")
        for key, value in pending.items():
            if value is not None and str(value) != "":
                out.append(_env_line(key, str(value)))

    text = "\n".join(out).rstrip("\n") + "\n"
    ENV_FILE.write_text(text, encoding="utf-8")
    return ENV_FILE


def _str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()]
    return [str(x).strip() for x in value if str(x).strip()]


@dataclass
class AssistantConfig:
    name: str = "NURA"
    user_name: str = "Bos"
    language: str = "id-ID"
    personality: str = (
        "Sopan, tenang, cerdas, efisien, dan sedikit humor kering seperti JARVIS. "
        "Selalu jujur jika tidak tahu. Jangan bertele-tele."
    )


@dataclass
class LLMConfig:
    provider: str = "auto"
    model: str = "gpt-4o-mini"
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    temperature: float = 0.6
    max_tool_rounds: int = 6
    timeout: int = 60
    history_messages: int = 16


@dataclass
class OllamaConfig:
    base_url: str = "http://localhost:11434"
    model: str = "llama3.1"


@dataclass
class VoiceConfig:
    enabled: bool = True
    tts_enabled: bool = True
    stt_enabled: bool = True
    input_device: str = ""            # index atau potongan nama mikrofon (opsional)
    tts_rate: int = 180
    tts_volume: float = 1.0
    tts_engine: str = "auto"          # auto | edge | sapi
    tts_voice: str = "id-ID-GadisNeural"
    language: str = "id-ID"
    wake_word: str = "nura"
    require_wake_word: bool = False
    listen_timeout: float = 8.0
    silence_threshold: float = 0.014
    silence_duration: float = 0.65
    max_utterance: float = 20.0


@dataclass
class SecurityConfig:
    confirm_destructive: bool = True
    allow_shell: bool = False
    workspace: str = "."
    allowed_apps: list[str] = field(
        default_factory=lambda: [
            "notepad", "notepad++", "calc", "mspaint", "explorer", "cmd",
            "powershell", "wt", "code", "chrome", "msedge", "firefox",
            "spotify", "word", "excel", "powerpnt", "taskmgr", "control",
            "vlc", "discord", "steam", "telegram", "whatsapp",
        ]
    )
    blocked_commands: list[str] = field(default_factory=list)


@dataclass
class TelegramConfig:
    enabled: bool = False
    bot_token: str = ""
    allowed_chat_ids: list[str] = field(default_factory=list)
    poll_timeout: int = 25


@dataclass
class WhatsAppConfig:
    enabled: bool = False
    access_token: str = ""
    phone_number_id: str = ""
    verify_token: str = "nura-verify"
    app_secret: str = ""
    api_version: str = "v21.0"
    allowed_numbers: list[str] = field(default_factory=list)


@dataclass
class HomeAssistantConfig:
    enabled: bool = False
    base_url: str = "http://homeassistant.local:8123"
    token: str = ""
    timeout: int = 10
    allow_lock_control: bool = False


@dataclass
class APIConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    api_key: str = ""
    allow_cors: bool = True


@dataclass
class IntegrationsConfig:
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)
    homeassistant: HomeAssistantConfig = field(default_factory=HomeAssistantConfig)
    api: APIConfig = field(default_factory=APIConfig)


@dataclass
class PathsConfig:
    data_dir: str = "data"
    memory_file: str = "data/memory.json"
    screenshots_dir: str = "data/screenshots"

    def resolve(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (ROOT / p)


@dataclass
class Config:
    assistant: AssistantConfig = field(default_factory=AssistantConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    integrations: IntegrationsConfig = field(default_factory=IntegrationsConfig)
    root: Path = ROOT
    source: Path | None = None

    # -- turunan -------------------------------------------------
    @property
    def data_dir(self) -> Path:
        return self.paths.resolve(self.paths.data_dir)

    @property
    def memory_file(self) -> Path:
        return self.paths.resolve(self.paths.memory_file)

    @property
    def screenshots_dir(self) -> Path:
        return self.paths.resolve(self.paths.screenshots_dir)

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.screenshots_dir):
            p.mkdir(parents=True, exist_ok=True)

    def system_prompt(self) -> str:
        a, llm = self.assistant, self.llm
        lang = "Bahasa Indonesia" if self.voice.language.lower().startswith("id") else "Bahasa Inggris"
        ha_line = ""
        if self.integrations.homeassistant.enabled:
            ha_line = (
                "- Kamu terhubung ke Home Assistant. Gunakan tools ha_* untuk menyalakan/mematikan "
                "lampu, AC, saklar, mengatur kecerahan/suhu, atau menjalankan scene bila diminta.\n"
            )
        return (
            f"Kamu adalah {a.name}, asisten AI personal bergaya JARVIS yang berjalan di komputer Windows milik {a.user_name}.\n"
            f"Kepribadian: {a.personality}\n"
            f"Aturan:\n"
            f"- Selalu jawab dalam {lang}, kecuali diminta bahasa lain.\n"
            f"- Sapa pengguna dengan sebutan '{a.user_name}' bila wajar.\n"
            f"- Jawaban singkat, jelas, maksimal 3-6 kalimat. Gunakan poin bila membantu.\n"
            f"- Kamu punya akses ke tools (skill) untuk mengendalikan komputer, mencari file, cuaca, berita, catatan, pengingat, dll. "
            f"Gunakan tool secara proaktif saat tugas membutuhkannya, lalu rangkum hasilnya.\n"
            f"{ha_line}"
            f"- Jangan mengarang hasil tool. Jika tool gagal, jelaskan apa adanya.\n"
            f"- Tolak dengan sopan permintaan untuk meretas, mencuri data, menyebar malware, atau aktivitas ilegal lain. "
            f"Untuk keamanan, bantu hanya hal defensif atau pengujian yang diizinkan pada perangkat sendiri.\n"
            f"- Tanggal hari ini: {{date}}.\n"
        )


def load_config(path: str | Path | None = None) -> Config:
    load_dotenv(ROOT / ".env")

    cfg_path = Path(path) if path else (ROOT / "config.yaml")
    raw: dict[str, Any] = {}
    if cfg_path.exists():
        with open(cfg_path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

    cfg = Config(
        assistant=_build(AssistantConfig, raw.get("assistant")),
        llm=_build(LLMConfig, raw.get("llm")),
        ollama=_build(OllamaConfig, raw.get("ollama")),
        voice=_build(VoiceConfig, raw.get("voice")),
        security=_build(SecurityConfig, raw.get("security")),
        paths=_build(PathsConfig, raw.get("paths")),
        source=cfg_path,
    )

    integ_raw = raw.get("integrations") or {}
    cfg.integrations = IntegrationsConfig(
        telegram=_build(TelegramConfig, integ_raw.get("telegram")),
        whatsapp=_build(WhatsAppConfig, integ_raw.get("whatsapp")),
        homeassistant=_build(HomeAssistantConfig, integ_raw.get("homeassistant")),
        api=_build(APIConfig, integ_raw.get("api")),
    )
    cfg.integrations.telegram.allowed_chat_ids = _str_list(cfg.integrations.telegram.allowed_chat_ids)
    cfg.integrations.whatsapp.allowed_numbers = _str_list(cfg.integrations.whatsapp.allowed_numbers)

    # --- override dari .env ---
    cfg.llm.api_key = _env_str("OPENAI_API_KEY", cfg.llm.api_key)
    cfg.llm.base_url = _env_str("OPENAI_BASE_URL", cfg.llm.base_url)
    cfg.llm.model = _env_str("NURA_MODEL", cfg.llm.model)
    cfg.ollama.base_url = _env_str("NURA_OLLAMA_URL", cfg.ollama.base_url)
    cfg.ollama.model = _env_str("NURA_OLLAMA_MODEL", cfg.ollama.model)
    cfg.llm.provider = _env_str("NURA_PROVIDER", cfg.llm.provider).lower()
    cfg.assistant.user_name = _env_str("NURA_USER_NAME", cfg.assistant.user_name)

    tg = cfg.integrations.telegram
    tg.enabled = _env_bool("TELEGRAM_ENABLED", tg.enabled)
    tg.bot_token = _env_str("TELEGRAM_BOT_TOKEN", tg.bot_token)
    tg.allowed_chat_ids = _str_list(os.getenv("TELEGRAM_ALLOWED_CHAT_IDS")) or tg.allowed_chat_ids
    tg.poll_timeout = int(tg.poll_timeout)

    wa = cfg.integrations.whatsapp
    wa.enabled = _env_bool("WHATSAPP_ENABLED", wa.enabled)
    wa.access_token = _env_str("WHATSAPP_ACCESS_TOKEN", wa.access_token)
    wa.phone_number_id = _env_str("WHATSAPP_PHONE_NUMBER_ID", wa.phone_number_id)
    wa.verify_token = _env_str("WHATSAPP_VERIFY_TOKEN", wa.verify_token)
    wa.app_secret = _env_str("WHATSAPP_APP_SECRET", wa.app_secret)
    wa.allowed_numbers = _str_list(os.getenv("WHATSAPP_ALLOWED_NUMBERS")) or wa.allowed_numbers

    ha = cfg.integrations.homeassistant
    ha.enabled = _env_bool("HA_ENABLED", ha.enabled)
    ha.base_url = _env_str("HA_BASE_URL", ha.base_url)
    ha.token = _env_str("HA_TOKEN", ha.token)
    ha.timeout = int(ha.timeout)
    ha.allow_lock_control = _env_bool("HA_ALLOW_LOCK", ha.allow_lock_control)

    api = cfg.integrations.api
    api.host = _env_str("NURA_API_HOST", api.host)
    api.port = int(_env_str("NURA_API_PORT", str(api.port)))
    api.api_key = _env_str("NURA_API_KEY", api.api_key)
    api.allow_cors = _env_bool("NURA_API_ALLOW_CORS", api.allow_cors)

    cfg.llm.temperature = float(cfg.llm.temperature)
    cfg.llm.max_tool_rounds = int(cfg.llm.max_tool_rounds)
    cfg.llm.timeout = int(cfg.llm.timeout)
    cfg.llm.history_messages = int(cfg.llm.history_messages)
    cfg.voice.tts_rate = int(_env_str("NURA_TTS_RATE", str(cfg.voice.tts_rate)))
    cfg.voice.tts_volume = float(_env_str("NURA_TTS_VOLUME", str(cfg.voice.tts_volume)))
    cfg.voice.tts_engine = _env_str("NURA_TTS_ENGINE", cfg.voice.tts_engine).lower()
    cfg.voice.tts_voice = _env_str("NURA_TTS_VOICE", cfg.voice.tts_voice)
    cfg.voice.language = _env_str("NURA_VOICE_LANGUAGE", cfg.voice.language)
    cfg.voice.wake_word = _env_str("NURA_WAKE_WORD", cfg.voice.wake_word)
    cfg.voice.require_wake_word = _env_bool(
        "NURA_REQUIRE_WAKE_WORD", cfg.voice.require_wake_word
    )
    cfg.voice.enabled = _env_bool("NURA_VOICE_ENABLED", cfg.voice.enabled)
    cfg.voice.tts_enabled = _env_bool("NURA_TTS_ENABLED", cfg.voice.tts_enabled)
    cfg.voice.stt_enabled = _env_bool("NURA_STT_ENABLED", cfg.voice.stt_enabled)
    cfg.voice.input_device = _env_str("NURA_MIC_DEVICE", cfg.voice.input_device)
    cfg.voice.listen_timeout = float(cfg.voice.listen_timeout)
    cfg.voice.silence_threshold = float(cfg.voice.silence_threshold)
    cfg.voice.silence_duration = float(cfg.voice.silence_duration)
    cfg.voice.max_utterance = float(cfg.voice.max_utterance)

    cfg.ensure_dirs()
    return cfg
