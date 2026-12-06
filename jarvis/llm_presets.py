"""Katalog preset LLM untuk dialog "Hubungkan AI Online".

Provider di katalog memakai format OpenAI-compatible. Provider lain bisa
diatur manual melalui preset Custom bila menyediakan format tersebut.
"""

from __future__ import annotations

from typing import Any

CUSTOM_LABEL = "Custom · provider/model lain"

PRESETS: list[dict[str, Any]] = [
    {
        "id": "openai",
        "label": "OpenAI",
        "mode": "openai",
        "base_url": "https://api.openai.com/v1",
        "models": [
            "gpt-6.2-astra",
            "gpt-6.2-sol",
            "gpt-6.1-terra",
            "gpt-6-luna",
        ],
        "needs_key": True,
        "note": "Buat API key di https://platform.openai.com/api-keys",
    },
    {
        "id": "claude",
        "label": "Claude",
        "mode": "openai",
        "base_url": "https://api.anthropic.com/v1",
        "models": [
            "claude-opus-5-5",
            "claude-sonnet-5-5",
            "claude-haiku-5-5",
            "claude-fable-5-2",
        ],
        "needs_key": True,
        "note": "Buat API key di https://platform.claude.com/keys/api-keys",
    },
    {
        "id": "deepseek",
        "label": "DeepSeek",
        "mode": "openai",
        "base_url": "https://api.deepseek.com",
        "models": [
            "deepseek-v4-pro",
            "deepseek-flash",
        ],
        "needs_key": True,
        "note": "Buat API key di https://platform.deepseek.com/api_keys",
    },
    {
        "id": "custom",
        "label": CUSTOM_LABEL,
        "mode": "openai",
        "base_url": "",
        "models": [],
        "needs_key": True,
        "note": "Untuk provider/model lain yang mendukung API OpenAI-compatible.",
    },
]

DUMMY_KEYS: set[str] = set()


def labels() -> list[str]:
    """Label semua preset, urut sesuai katalog."""
    return [p["label"] for p in PRESETS]


def by_label(label: str) -> dict[str, Any] | None:
    """Cari preset berdasarkan label menu Provider."""
    for preset in PRESETS:
        if preset["label"] == label:
            return preset
    return None


def by_base_url(url: str) -> dict[str, Any] | None:
    """Cari preset berdasarkan Base URL (abaikan garis miring di akhir)."""
    base = (url or "").strip().rstrip("/")
    if not base:
        return None
    for preset in PRESETS:
        preset_base = (preset.get("base_url") or "").rstrip("/")
        if preset_base and preset_base == base:
            return preset
        prefix = (preset.get("match_prefix") or "").rstrip("/")
        if prefix and base.startswith(prefix):
            return preset
    return None


def base_urls() -> list[str]:
    """Semua Base URL yang terdaftar, untuk isi dropdown."""
    return [p["base_url"] for p in PRESETS if p.get("base_url")]
