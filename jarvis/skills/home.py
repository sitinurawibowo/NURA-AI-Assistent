"""Skill Home Assistant: kontrol lampu, AC, saklar, scene, dll."""

from __future__ import annotations

import json
from typing import Any

from ..integrations.homeassistant import (
    HomeAssistant,
    HomeAssistantError,
    _friendly,
)
from ..skills.base import Skill, SkillContext, no_args

LOCK_DOMAINS = {"lock", "alarm_control_panel"}


def _client(ctx: SkillContext) -> HomeAssistant:
    client = getattr(ctx, "home", None)
    if client is None:
        client = HomeAssistant(ctx.config.integrations.homeassistant)
        ctx.home = client
    return client


def _not_configured() -> str:
    return (
        "Home Assistant belum dikonfigurasi. Isi bagian integrations.homeassistant "
        "di config.yaml (enabled: true, base_url, token) atau variabel HA_BASE_URL/HA_TOKEN."
    )


def _names(items: list[str], limit: int = 8) -> str:
    labels = items[:limit]
    more = f" dan {len(items) - limit} lainnya" if len(items) > limit else ""
    return ", ".join(labels) + more


def ha_status(ctx: SkillContext) -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    try:
        return client.summary()
    except HomeAssistantError as exc:
        return str(exc)


def ha_list_entities(ctx: SkillContext, domain: str = "", limit: int = 40) -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    try:
        states = client.states(force=True)
    except HomeAssistantError as exc:
        return str(exc)
    if domain:
        states = [s for s in states if str(s.get("entity_id", "")).startswith(domain + ".")]
    if not states:
        return f"Tidak ada entitas{f' domain {domain}' if domain else ''}."
    rows = [f"{len(states)} entitas{f' domain {domain}' if domain else ''}:"]
    for s in sorted(states, key=lambda x: str(x.get("entity_id")))[: max(1, min(limit, 100))]:
        rows.append(f"• {s.get('entity_id')} — {_friendly(s)} [{s.get('state')}]")
    return "\n".join(rows)


def ha_control(ctx: SkillContext, target: str, action: str = "toggle") -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    action = (action or "toggle").lower()
    if action not in ("on", "off", "toggle"):
        return f"Aksi '{action}' tidak dikenal (pakai on/off/toggle)."
    try:
        found = client.find(target)
    except HomeAssistantError as exc:
        return str(exc)
    if not found:
        return f"Tidak menemukan perangkat yang cocok dengan '{target}'. Coba 'daftar perangkat rumah'."

    done: list[str] = []
    skipped: list[str] = []
    for state in found[:20]:
        eid = str(state.get("entity_id", ""))
        domain = eid.split(".", 1)[0]
        if domain in LOCK_DOMAINS:
            if not client.config.allow_lock_control:
                skipped.append(f"{_friendly(state)} (kontrol kunci dinonaktifkan)")
                continue
            if not (ctx.confirm and ctx.confirm(
                f"Home Assistant: {action} pada {_friendly(state)}?"
            )):
                skipped.append(f"{_friendly(state)} (dibatalkan)")
                continue

        try:
            if domain == "scene":
                client.activate_scene(eid)
            elif domain == "lock":
                client.call("lock", "unlock" if action == "on" else "lock", {"entity_id": eid})
            elif domain == "cover":
                service = {"on": "open_cover", "off": "close_cover"}.get(action)
                if service:
                    client.call("cover", service, {"entity_id": eid})
                else:
                    client.call("cover", "toggle", {"entity_id": eid})
            elif action == "on":
                client.turn_on(eid)
            elif action == "off":
                client.turn_off(eid)
            else:
                client.toggle(eid)
            done.append(_friendly(state))
        except HomeAssistantError as exc:
            skipped.append(f"{_friendly(state)}: {exc}")

    verb = {"on": "Menyalakan", "off": "Mematikan", "toggle": "Mengubah"}[action]
    lines = []
    if done:
        lines.append(f"{verb} {_names(done)}.")
    if skipped:
        lines.append("Dilewati: " + "; ".join(skipped[:6]))
    return "\n".join(lines) or "Tidak ada perangkat yang diubah."


def ha_set_brightness(ctx: SkillContext, target: str, percent: int) -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    percent = max(0, min(100, int(percent)))
    try:
        found = [s for s in client.find(target) if str(s.get("entity_id", "")).startswith("light.")]
    except HomeAssistantError as exc:
        return str(exc)
    if not found:
        return f"Tidak menemukan lampu yang cocok dengan '{target}'."
    done = []
    for state in found[:20]:
        try:
            client.set_brightness(str(state["entity_id"]), percent)
            done.append(_friendly(state))
        except HomeAssistantError as exc:
            return f"Gagal mengatur {_friendly(state)}: {exc}"
    return f"Kecerahan {_names(done)} diatur ke {percent}%."


def ha_set_temperature(ctx: SkillContext, target: str, temperature: float) -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    try:
        found = [s for s in client.find(target) if str(s.get("entity_id", "")).startswith("climate.")]
    except HomeAssistantError as exc:
        return str(exc)
    if not found:
        return f"Tidak menemukan AC/thermostat yang cocok dengan '{target}'."
    done = []
    for state in found[:10]:
        try:
            client.set_temperature(str(state["entity_id"]), float(temperature))
            done.append(_friendly(state))
        except HomeAssistantError as exc:
            return f"Gagal mengatur {_friendly(state)}: {exc}"
    return f"Suhu {_names(done)} diatur ke {temperature}°C."


def ha_set_cover(ctx: SkillContext, target: str, position: int) -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    position = max(0, min(100, int(position)))
    try:
        found = [s for s in client.find(target) if str(s.get("entity_id", "")).startswith("cover.")]
    except HomeAssistantError as exc:
        return str(exc)
    if not found:
        return f"Tidak menemukan pintu/tirai yang cocok dengan '{target}'."
    for state in found[:10]:
        try:
            client.set_cover_position(str(state["entity_id"]), position)
        except HomeAssistantError as exc:
            return f"Gagal mengatur {_friendly(state)}: {exc}"
    return f"Posisi {_names([_friendly(s) for s in found])} diatur ke {position}%."


def ha_scene(ctx: SkillContext, name: str) -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    try:
        found = [s for s in client.find(name) if str(s.get("entity_id", "")).startswith("scene.")]
    except HomeAssistantError as exc:
        return str(exc)
    if not found:
        return f"Scene '{name}' tidak ditemukan. Coba 'daftar perangkat rumah'."
    state = found[0]
    try:
        client.activate_scene(str(state["entity_id"]))
    except HomeAssistantError as exc:
        return str(exc)
    return f"Scene '{_friendly(state)}' dijalankan."


def ha_call_service(ctx: SkillContext, domain: str, service: str,
                    entity_id: str = "", data: str = "") -> str:
    client = _client(ctx)
    if not client.configured:
        return _not_configured()
    payload: dict[str, Any] = {}
    if entity_id:
        payload["entity_id"] = entity_id
    if data:
        try:
            extra = json.loads(data)
            if not isinstance(extra, dict):
                return "Parameter data harus berupa objek JSON."
            payload.update(extra)
        except json.JSONDecodeError as exc:
            return f"JSON data tidak valid: {exc}"
    try:
        client.call(domain, service, payload)
    except HomeAssistantError as exc:
        return str(exc)
    return f"Service {domain}.{service} dijalankan."


def register(registry) -> None:
    registry.register(Skill(
        "ha_status", "Ringkasan Home Assistant: jumlah entitas, lampu, AC, scene.",
        no_args(), ha_status, category="rumah",
    ))
    registry.register(Skill(
        "ha_list_entities", "Daftar perangkat/entitas Home Assistant (opsional per domain).",
        {"type": "object", "properties": {
            "domain": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 40},
        }, "required": []},
        ha_list_entities, category="rumah",
    ))
    registry.register(Skill(
        "ha_control", "Nyalakan/matikan/toggle perangkat Home Assistant (lampu, AC, saklar, TV, dll).",
        {"type": "object", "properties": {
            "target": {"type": "string", "description": "Nama perangkat, mis. 'lampu ruang tamu'"},
            "action": {"type": "string", "enum": ["on", "off", "toggle"], "default": "toggle"},
        }, "required": ["target"]},
        ha_control, category="rumah",
    ))
    registry.register(Skill(
        "ha_set_brightness", "Atur kecerahan lampu Home Assistant (0-100%).",
        {"type": "object", "properties": {
            "target": {"type": "string"},
            "percent": {"type": "integer", "minimum": 0, "maximum": 100},
        }, "required": ["target", "percent"]},
        ha_set_brightness, category="rumah",
    ))
    registry.register(Skill(
        "ha_set_temperature", "Atur suhu target AC/thermostat Home Assistant.",
        {"type": "object", "properties": {
            "target": {"type": "string"},
            "temperature": {"type": "number"},
        }, "required": ["target", "temperature"]},
        ha_set_temperature, category="rumah",
    ))
    registry.register(Skill(
        "ha_set_cover", "Atur posisi pintu/tirai/gerbang Home Assistant (0-100%).",
        {"type": "object", "properties": {
            "target": {"type": "string"},
            "position": {"type": "integer", "minimum": 0, "maximum": 100},
        }, "required": ["target", "position"]},
        ha_set_cover, category="rumah",
    ))
    registry.register(Skill(
        "ha_scene", "Jalankan scene/suasana Home Assistant.",
        {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
        ha_scene, category="rumah",
    ))
    registry.register(Skill(
        "ha_call_service", "Panggil service Home Assistant secara generik (untuk pengguna mahir).",
        {"type": "object", "properties": {
            "domain": {"type": "string"},
            "service": {"type": "string"},
            "entity_id": {"type": "string", "default": ""},
            "data": {"type": "string", "description": "JSON objek tambahan", "default": ""},
        }, "required": ["domain", "service"]},
        ha_call_service, dangerous=True, category="rumah",
    ))
