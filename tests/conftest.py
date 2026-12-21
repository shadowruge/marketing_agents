"""Fixtures compartilhadas dos testes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

AGENTS_DIR = ROOT / "agents"
INSTALL_SH = ROOT / "install.sh"

REVIEW_BLOCK = """## Revisão final (obrigatória)

Antes de entregar, revise e corrija:
- Nada.
"""

DEFAULT_PERMISSIONS = [
    {"action": "edit", "resource": "*", "effect": "deny"},
    {"action": "shell", "resource": "*", "effect": "deny"},
]


def build_agent(
    *,
    description: str = "Agente de teste para a suíte",
    mode: str = "subagent",
    model: str | None = "opencode/deepseek-v4.1-flash-free",
    color: str = "#457b9d",
    permissions: object = DEFAULT_PERMISSIONS,
    steps: object = None,
    body: str = "Você é um agente de teste.\n",
    review: str = REVIEW_BLOCK,
    extra: dict | None = None,
) -> str:
    """Monta um arquivo de agente válido (ou quase) para os testes."""
    meta: dict = {"description": description, "mode": mode, "color": color}
    if model is not None:
        meta["model"] = model
    if permissions is not None:
        meta["permissions"] = permissions
    if steps is not None:
        meta["steps"] = steps
    if extra:
        meta.update(extra)
    frontmatter = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    return f"---\n{frontmatter}---\n\n{body}\n{review}"


def write_repo(
    root: Path,
    agents: dict[str, str] | None = None,
    config: object | None = None,
) -> Path:
    """Cria um repositório temporário com agents/ e opencode.json."""
    agents_dir = root / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)

    if agents is None:
        agents = {
            "diretor": build_agent(
                description="Diretor de teste",
                mode="primary",
                model=None,
                steps=12,
                body="Você é o diretor.\n",
            ),
            "copywriter": build_agent(body="Você escreve textos.\n"),
        }
    for agent_id, text in agents.items():
        (agents_dir / f"{agent_id}.md").write_text(text, encoding="utf-8")

    if config is None:
        config = {
            "$schema": "https://opencode.ai/config.json",
            "model": "opencode/deepseek-v4.1-flash-free",
            "default_agent": "diretor",
        }
    (root / "opencode.json").write_text(
        config if isinstance(config, str) else json.dumps(config),
        encoding="utf-8",
    )
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Repositório temporário válido."""
    return write_repo(tmp_path)
