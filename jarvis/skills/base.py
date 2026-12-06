"""Kerangka dasar Skill (tool) untuk NURA."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..config import Config
from ..memory import Memory


@dataclass
class SkillContext:
    config: Config
    memory: Memory
    speak: Callable[[str], None] | None = None
    confirm: Callable[[str], bool] | None = None
    log: Callable[[str], None] | None = None
    home: Any = None


@dataclass
class Skill:
    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]
    dangerous: bool = False
    category: str = "umum"

    def spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def run(self, ctx: SkillContext, args: dict[str, Any] | None = None) -> str:
        args = dict(args or {})
        if self.dangerous and ctx.config.security.confirm_destructive:
            if ctx.confirm is None or not ctx.confirm(
                f"NURA ingin menjalankan '{self.name}' dengan argumen {args}. Lanjutkan?"
            ):
                return "Dibatalkan oleh pengguna."
        try:
            result = self.func(ctx, **args)
        except TypeError as exc:
            return f"Argumen untuk {self.name} tidak valid: {exc}"
        except Exception as exc:  # noqa: BLE001 - tool tidak boleh mematikan asisten
            return f"Gagal menjalankan {self.name}: {exc}"
        if isinstance(result, str):
            return result
        if result is None:
            return "Selesai."
        return str(result)


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        self._skills[skill.name] = skill

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    def names(self) -> list[str]:
        return sorted(self._skills)

    def specs(self) -> list[dict[str, Any]]:
        return [s.spec() for s in self._skills.values()]

    def execute(self, name: str, args: dict[str, Any] | None, ctx: SkillContext) -> str:
        skill = self.get(name)
        if not skill:
            return f"Skill '{name}' tidak ditemukan."
        return skill.run(ctx, args)

    def grouped(self) -> dict[str, list[Skill]]:
        out: dict[str, list[Skill]] = {}
        for skill in self._skills.values():
            out.setdefault(skill.category, []).append(skill)
        for items in out.values():
            items.sort(key=lambda s: s.name)
        return out


def no_args() -> dict[str, Any]:
    """Skema parameter kosong."""
    return {"type": "object", "properties": {}, "required": []}
