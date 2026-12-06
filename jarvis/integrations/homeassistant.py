"""Klien Home Assistant (REST API) + pencocokan nama entitas.

Hanya memakai API resmi Home Assistant. Tidak ada akses ke perangkat
di luar instance yang dikonfigurasi pengguna.
"""

from __future__ import annotations

import re
import time
from typing import Any

import requests

from ..config import HomeAssistantConfig

# Kata Indonesia/Inggris -> domain Home Assistant
DOMAIN_WORDS: dict[str, str] = {
    "lampu": "light", "light": "light", "lights": "light",
    "saklar": "switch", "stopkontak": "switch", "switch": "switch",
    "ac": "climate", "pendingin": "climate", "klim": "climate",
    "thermostat": "climate", "climate": "climate",
    "kipas": "fan", "fan": "fan",
    "tv": "media_player", "televisi": "media_player",
    "speaker": "media_player", "musik": "media_player",
    "pintu": "cover", "gerbang": "cover", "tirai": "cover",
    "gorden": "cover", "cover": "cover", "blind": "cover",
    "kunci": "lock", "lock": "lock",
    "scene": "scene", "adegan": "scene", "suasana": "scene",
    "sensor": "sensor", "kamera": "camera", "camera": "camera",
}

STOPWORDS = {
    "yang", "di", "ke", "untuk", "the", "a", "an", "dan", "dengan",
    "saya", "itu", "ini", "rumah", "semua", "all", "tolong", "please",
    "bisa", "kamu", "nura", "dong", "ya",
}


class HomeAssistantError(RuntimeError):
    pass


def guess_domain(query: str) -> str | None:
    low = query.lower()
    for word, domain in DOMAIN_WORDS.items():
        if re.search(rf"\b{re.escape(word)}\b", low):
            return domain
    return None


def _friendly(state: dict[str, Any]) -> str:
    return (
        state.get("attributes", {}).get("friendly_name")
        or state.get("entity_id", "?")
    )


def match_entities(states: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    """Cocokkan pertanyaan bahasa alami ke entitas HA, terbaik lebih dulu."""
    q = " ".join(query.lower().split())
    if not q:
        return []
    domain = guess_domain(q)
    tokens = [
        w for w in re.findall(r"\w+", q)
        if len(w) >= 2 and w not in STOPWORDS and w not in DOMAIN_WORDS
    ]

    candidates = states
    if domain:
        candidates = [s for s in states if str(s.get("entity_id", "")).startswith(domain + ".")]

    scored: list[tuple[int, dict[str, Any]]] = []
    for s in candidates:
        eid = str(s.get("entity_id", "")).lower()
        fname = _friendly(s).lower()
        if q in (eid, fname):
            score = 1000
        elif not tokens:
            score = 1 if domain else 0
        else:
            blob = f"{eid} {fname}"
            hits = sum(1 for t in tokens if t in blob)
            if hits == 0:
                continue
            score = hits * 10
            if all(t in blob for t in tokens):
                score += 30
        scored.append((score, s))

    scored.sort(key=lambda x: -x[0])
    return [s for score, s in scored if score > 0]


class HomeAssistant:
    def __init__(self, config: HomeAssistantConfig):
        self.config = config
        self._states: list[dict[str, Any]] = []
        self._states_at = 0.0
        self._cache_seconds = 4.0

    # ------------------------------------------------------------------
    @property
    def configured(self) -> bool:
        return bool(self.config.enabled and self.config.base_url and self.config.token)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        if not self.configured:
            raise HomeAssistantError(
                "Home Assistant belum dikonfigurasi. Isi integrations.homeassistant "
                "(enabled, base_url, token) di config.yaml / .env."
            )
        url = self.config.base_url.rstrip("/") + path
        try:
            res = requests.request(
                method, url, headers=self._headers(),
                timeout=self.config.timeout, **kwargs,
            )
        except requests.RequestException as exc:
            raise HomeAssistantError(f"Tidak bisa menghubungi Home Assistant: {exc}") from exc
        if res.status_code == 401:
            raise HomeAssistantError("Token Home Assistant ditolak (401). Periksa HA_TOKEN.")
        if res.status_code >= 400:
            raise HomeAssistantError(f"Home Assistant error {res.status_code}: {res.text[:200]}")
        if not res.content:
            return None
        try:
            return res.json()
        except ValueError:
            return res.text

    # ------------------------------------------------------------------
    def states(self, force: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if force or not self._states or now - self._states_at > self._cache_seconds:
            data = self._request("GET", "/api/states")
            if isinstance(data, list):
                self._states = data
                self._states_at = now
        return self._states

    def find(self, query: str) -> list[dict[str, Any]]:
        return match_entities(self.states(), query)

    def get(self, entity_id: str) -> dict[str, Any] | None:
        for s in self.states():
            if s.get("entity_id") == entity_id:
                return s
        return None

    def call(self, domain: str, service: str, data: dict[str, Any] | None = None) -> Any:
        result = self._request(
            "POST", f"/api/services/{domain}/{service}", json=data or {}
        )
        self._states_at = 0.0  # invalidasi cache
        return result

    # ------------------------------------------------------------------
    def turn_on(self, entity_id: str, **attrs: Any) -> None:
        domain = entity_id.split(".", 1)[0]
        payload = {"entity_id": entity_id, **attrs}
        self.call(domain, "turn_on", payload)

    def turn_off(self, entity_id: str) -> None:
        domain = entity_id.split(".", 1)[0]
        self.call(domain, "turn_off", {"entity_id": entity_id})

    def toggle(self, entity_id: str) -> None:
        domain = entity_id.split(".", 1)[0]
        self.call(domain, "toggle", {"entity_id": entity_id})

    def set_brightness(self, entity_id: str, percent: int) -> None:
        self.call("light", "turn_on", {"entity_id": entity_id, "brightness_pct": percent})

    def set_temperature(self, entity_id: str, temperature: float) -> None:
        self.call(
            "climate", "set_temperature",
            {"entity_id": entity_id, "temperature": temperature},
        )

    def set_cover_position(self, entity_id: str, position: int) -> None:
        self.call(
            "cover", "set_cover_position",
            {"entity_id": entity_id, "position": position},
        )

    def activate_scene(self, entity_id: str) -> None:
        self.call("scene", "turn_on", {"entity_id": entity_id})

    # ------------------------------------------------------------------
    def summary(self, limit: int = 6) -> str:
        states = self.states(force=True)
        if not states:
            return "Home Assistant terhubung, tetapi belum ada entitas."

        by_domain: dict[str, int] = {}
        for s in states:
            domain = str(s.get("entity_id", "")).split(".", 1)[0]
            by_domain[domain] = by_domain.get(domain, 0) + 1

        lines = [f"Home Assistant terhubung · {len(states)} entitas."]
        top = sorted(by_domain.items(), key=lambda x: -x[1])[:8]
        lines.append("Domain: " + ", ".join(f"{d} ({n})" for d, n in top))

        lights = [s for s in states if s.get("entity_id", "").startswith("light.")]
        on_lights = [s for s in lights if s.get("state") == "on"]
        if lights:
            lines.append(f"Lampu: {len(on_lights)} dari {len(lights)} menyala.")

        climates = [s for s in states if s.get("entity_id", "").startswith("climate.")]
        for c in climates[:3]:
            attrs = c.get("attributes", {})
            temp = attrs.get("current_temperature")
            target = attrs.get("temperature")
            lines.append(
                f"• {_friendly(c)}: {c.get('state')}"
                + (f", suhu {temp}°C" if temp is not None else "")
                + (f", target {target}°C" if target is not None else "")
            )

        scenes = [s for s in states if s.get("entity_id", "").startswith("scene.")]
        if scenes:
            names = ", ".join(_friendly(s) for s in scenes[:limit])
            lines.append(f"Scene: {names}")

        return "\n".join(lines)
