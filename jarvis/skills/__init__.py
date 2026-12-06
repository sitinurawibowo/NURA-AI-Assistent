"""Registrasi semua skill NURA."""

from __future__ import annotations

from .base import Skill, SkillContext, SkillRegistry
from . import files, home, productivity, security_audit, system, web


def build_registry() -> SkillRegistry:
    registry = SkillRegistry()
    for module in (system, files, web, productivity, security_audit, home):
        module.register(registry)
    return registry


__all__ = ["Skill", "SkillContext", "SkillRegistry", "build_registry"]
