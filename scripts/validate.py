#!/usr/bin/env python3
"""Valida os agentes e a configuração do repositório.

Confere o que o schema do OpenCode não cobre: coerência entre modo e modelo,
formato V2 das permissões, default_agent existente, vazamento de CJK e
divergência do bloco de revisão final entre os agentes.

Uso: python3 scripts/validate.py
Requer PyYAML (pip install pyyaml).
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("erro: PyYAML não instalado (pip install pyyaml)", file=sys.stderr)
    raise SystemExit(2) from None

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / "agents"
CONFIG = ROOT / "opencode.json"

REVIEW_HEADING = "## Revisão final (obrigatória)"
MODES = frozenset({"primary", "subagent", "all"})
EFFECTS = frozenset({"allow", "ask", "deny"})
MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*(#[A-Za-z0-9._-]+)?$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
SCHEMA_URL = "https://opencode.ai/config.json"
SKIP_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__"})


@dataclass
class Report:
    """Acumula erros e avisos encontrados durante a validação."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def ok(self) -> bool:
        return not self.errors

    def extend(self, other: Report) -> None:
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)


@dataclass
class AgentCheck:
    """Resultado da checagem de um único arquivo de agente."""

    agent_id: str
    meta: dict
    body: str
    report: Report = field(default_factory=Report)


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def parse_frontmatter(text: str) -> tuple[dict, str, str | None]:
    """Separa o frontmatter YAML do corpo.

    Retorna (meta, body, erro). ``erro`` é None quando o frontmatter é válido.
    """
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text, "sem frontmatter YAML (precisa começar com '---')"
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        return {}, text[match.end() :], f"YAML inválido no frontmatter: {exc}"
    if not isinstance(meta, dict):
        return {}, text[match.end() :], "frontmatter precisa ser um mapa de chaves"
    return meta, text[match.end() :], None


def check_permissions(permissions: object) -> list[str]:
    """Valida o formato V2 das permissões e devolve as mensagens de erro."""
    if not isinstance(permissions, list):
        return ["'permissions' precisa ser uma lista de regras"]

    messages: list[str] = []
    for index, rule in enumerate(permissions, start=1):
        if not isinstance(rule, dict):
            messages.append(f"permissions[{index}] precisa ser um mapa com action/resource/effect")
            continue
        missing = {"action", "resource", "effect"} - rule.keys()
        if missing:
            messages.append(f"permissions[{index}] sem {', '.join(sorted(missing))}")
        if rule.get("effect") not in EFFECTS:
            messages.append(f"permissions[{index}] effect inválido: {rule.get('effect')!r}")
        resource = rule.get("resource")
        if not isinstance(resource, str) or not resource:
            messages.append(f"permissions[{index}] resource precisa ser string não vazia")
    return messages


def check_agent(path: Path, root: Path = ROOT) -> AgentCheck | None:
    """Valida um arquivo de agente. Retorna None se o frontmatter não for um mapa."""
    result = AgentCheck(agent_id=path.stem, meta={}, body="")
    report = result.report
    text = path.read_text(encoding="utf-8")

    meta, body, parse_error = parse_frontmatter(text)
    result.meta = meta
    result.body = body
    if parse_error:
        report.errors.append(f"{_rel(path, root)}: {parse_error}")
        return result
    if not meta:
        return None

    description = meta.get("description")
    if not isinstance(description, str) or not description.strip():
        report.errors.append(f"{_rel(path, root)}: 'description' ausente ou vazia")
    elif len(description) > 120:
        report.warnings.append(f"{_rel(path, root)}: description longa (a UI mostra pouco texto)")

    mode = meta.get("mode")
    if mode not in MODES:
        report.errors.append(
            f"{_rel(path, root)}: mode inválido: {mode!r} (use {', '.join(sorted(MODES))})"
        )

    color = meta.get("color")
    if not isinstance(color, str) or not COLOR_RE.match(color):
        report.errors.append(
            f"{_rel(path, root)}: color precisa ser hex de 6 dígitos "
            f'(ex.: "#e63946"), recebido {color!r}'
        )

    if "permissions" not in meta:
        report.errors.append(
            f"{_rel(path, root)}: 'permissions' ausente (negue edit/shell em agentes de conteúdo)"
        )
    else:
        for message in check_permissions(meta["permissions"]):
            report.errors.append(f"{_rel(path, root)}: {message}")

    model = meta.get("model")
    if mode == "subagent" and not model:
        report.warnings.append(
            f"{_rel(path, root)}: subagent sem 'model' — herda o modelo da sessão pai"
        )
    if model is not None:
        if not isinstance(model, str) or not MODEL_RE.match(model):
            report.errors.append(
                f"{_rel(path, root)}: model deve ser 'provider/model' "
                f"(opcional #variant), recebido {model!r}"
            )
        if mode == "primary":
            report.warnings.append(
                f"{_rel(path, root)}: agente primary fixando 'model': "
                "o modelo vale para a sessão, não para o agente"
            )

    steps = meta.get("steps")
    if steps is not None and (isinstance(steps, bool) or not isinstance(steps, int) or steps < 1):
        report.errors.append(
            f"{_rel(path, root)}: steps precisa ser inteiro positivo, recebido {steps!r}"
        )

    if CJK_RE.search(text):
        report.errors.append(f"{_rel(path, root)}: contém caracteres CJK no texto")

    return result


def check_review_blocks(blocks: dict[str, str], root: Path = ROOT) -> Report:
    """Garante que o bloco de revisão final é idêntico em todos os agentes."""
    report = Report()
    if len(set(blocks.values())) <= 1:
        return report
    reference_id = sorted(blocks)[0]
    reference = blocks[reference_id]
    for agent_id, block in sorted(blocks.items()):
        if block != reference:
            report.errors.append(
                f"{_rel(root / 'agents' / f'{agent_id}.md', root)}: "
                "bloco de revisão final diverge dos demais — "
                "mantenha idêntico nos cinco agentes"
            )
    return report


def check_config(config: object, agent_ids: set[str], root: Path = ROOT) -> Report:
    """Valida o opencode.json contra os agentes encontrados."""
    report = Report()
    config_path = root / "opencode.json"

    def err(message: str) -> None:
        report.errors.append(f"{_rel(config_path, root)}: {message}")

    def warn(message: str) -> None:
        report.warnings.append(f"{_rel(config_path, root)}: {message}")

    if not isinstance(config, dict):
        err("configuração precisa ser um objeto JSON")
        return report

    if config.get("$schema") != SCHEMA_URL:
        err(f"'$schema' deve apontar para {SCHEMA_URL}")

    default_agent = config.get("default_agent")
    if not default_agent:
        warn("'default_agent' ausente — o diretor não será o agente padrão")
    elif default_agent not in agent_ids:
        err(f"default_agent {default_agent!r} não corresponde a nenhum arquivo em agents/")

    model = config.get("model")
    if model is not None and (not isinstance(model, str) or not MODEL_RE.match(model)):
        err(f"model inválido: {model!r}")

    return report


def check_default_agent_mode(
    default_agent: str | None, modes: dict[str, str], root: Path = ROOT
) -> Report:
    """Exige que o default_agent exista e seja um agente primary."""
    report = Report()
    if not default_agent or default_agent not in modes:
        return report
    if modes[default_agent] != "primary":
        report.errors.append(
            f"{_rel(root / 'opencode.json', root)}: default_agent {default_agent!r} "
            f"tem mode {modes[default_agent]!r}; só um agente primary pode ser padrão"
        )
    return report


def iter_markdown(root: Path) -> list[Path]:
    """Lista Markdown do repositório, ignorando diretórios de ferramentas."""
    paths: list[Path] = []
    for path in sorted(root.rglob("*.md")):
        parts = path.relative_to(root).parts[:-1]
        if any(part.startswith(".") or part in SKIP_DIRS for part in parts):
            continue
        paths.append(path)
    return paths


def scan_markdown_cjk(root: Path) -> Report:
    """Procura caracteres CJK em qualquer Markdown fora de agents/."""
    report = Report()
    agents_dir = root / "agents"
    for path in iter_markdown(root):
        if agents_dir in path.parents:
            continue
        if CJK_RE.search(path.read_text(encoding="utf-8")):
            report.errors.append(f"{_rel(path, root)}: contém caracteres CJK no texto")
    return report


def validate_repository(root: Path = ROOT) -> Report:
    """Executa todas as checagens e devolve o relatório consolidado."""
    root = Path(root)
    agents_dir = root / "agents"
    report = Report()

    if not agents_dir.is_dir():
        report.errors.append(f"pasta {agents_dir} não encontrada")
        return report

    agent_files = sorted(agents_dir.glob("*.md"))
    if not agent_files:
        report.errors.append("nenhum agente em agents/")
        return report

    ids: set[str] = set()
    modes: dict[str, str] = {}
    review_blocks: dict[str, str] = {}

    for path in agent_files:
        checked = check_agent(path, root)
        if checked is None:
            continue
        report.extend(checked.report)
        ids.add(checked.agent_id)

        mode = checked.meta.get("mode")
        if isinstance(mode, str):
            modes[checked.agent_id] = mode

        marker = checked.body.find(REVIEW_HEADING)
        if marker == -1:
            report.errors.append(
                f"{_rel(path, root)}: bloco '## Revisão final (obrigatória)' ausente"
            )
            continue
        review_blocks[checked.agent_id] = checked.body[marker:].strip()

    report.extend(check_review_blocks(review_blocks, root))

    config_path = root / "opencode.json"
    config: dict = {}
    if not config_path.exists():
        report.errors.append(f"{_rel(config_path, root)}: arquivo de configuração ausente")
    else:
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            report.errors.append(f"{_rel(config_path, root)}: JSON inválido: {exc}")
        else:
            report.extend(check_config(config, ids, root))
            if isinstance(config, dict):
                report.extend(check_default_agent_mode(config.get("default_agent"), modes, root))

    report.extend(scan_markdown_cjk(root))
    return report


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in {"-h", "--help"}:
        print(__doc__.strip())
        return 0

    report = validate_repository(ROOT)
    for message in report.warnings:
        print(f"aviso: {message}")
    for message in report.errors:
        print(f"erro:  {message}")

    total = len(sorted((ROOT / "agents").glob("*.md")))
    print(
        f"\n{total} agentes verificados — "
        f"{len(report.errors)} erro(s), {len(report.warnings)} aviso(s)"
    )
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
