"""Portable agent skill loader with symlink, path-traversal, and exec/eval bans."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.models.actions import ActionType

_FORBIDDEN_CODE_EXEC_RE = re.compile(r"\b(?:exec|eval|compile|__import__)\s*\(", re.IGNORECASE)


class SkillManifest(BaseModel):
    """Frozen Pydantic v2 frontmatter contract for skills/<name>/SKILL.md."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")
    version: str = Field(min_length=1, max_length=32)
    description: str = Field(min_length=1, max_length=500)
    allowed_actions: tuple[ActionType, ...] = Field(min_length=1)
    max_risk_tier: int = Field(ge=1, le=5)
    entrypoint_type: Literal["declarative"] = "declarative"


def load_skill_manifest(skill_name: str, skills_dir: Path) -> tuple[SkillManifest, str]:
    """Load and validate a skill manifest and body from skills/<skill_name>/SKILL.md."""
    base_dir = skills_dir.resolve()
    skill_dir = skills_dir / skill_name
    if skill_dir.is_symlink():
        raise ValueError(f"Symlink skill directory forbidden: {skill_dir}")

    skill_file = skill_dir / "SKILL.md"
    if skill_file.is_symlink():
        raise ValueError(f"Symlink SKILL.md forbidden: {skill_file}")

    resolved_file = skill_file.resolve()
    if not resolved_file.is_relative_to(base_dir):
        raise ValueError(f"Path traversal forbidden for skill: {skill_name}")
    if not resolved_file.is_file():
        raise FileNotFoundError(f"Skill manifest not found: {resolved_file}")

    raw_text = resolved_file.read_text(encoding="utf-8")
    if _FORBIDDEN_CODE_EXEC_RE.search(raw_text):
        raise ValueError(f"Forbidden dynamic code execution pattern in skill: {skill_name}")

    if not raw_text.startswith("---"):
        raise ValueError(f"Missing YAML frontmatter in skill: {skill_name}")
    parts = raw_text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"Malformed YAML frontmatter in skill: {skill_name}")

    frontmatter_raw = yaml.safe_load(parts[1])
    if not isinstance(frontmatter_raw, dict):
        raise ValueError(f"Frontmatter must be a mapping in skill: {skill_name}")

    manifest = SkillManifest.model_validate(frontmatter_raw)
    body = parts[2].strip()
    return manifest, body
