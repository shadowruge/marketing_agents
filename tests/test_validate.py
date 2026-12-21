"""Testes unitários do validador (scripts/validate.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts import validate as v

from conftest import AGENTS_DIR, ROOT, build_agent, write_repo


def _check(tmp_path: Path, text: str, name: str = "agente") -> v.AgentCheck:
    agents = tmp_path / "agents"
    agents.mkdir(exist_ok=True)
    path = agents / f"{name}.md"
    path.write_text(text, encoding="utf-8")
    checked = v.check_agent(path, tmp_path)
    assert checked is not None
    return checked


def _errors(checked: v.AgentCheck) -> str:
    return "\n".join(checked.report.errors)


# --- repositório real -------------------------------------------------------


def test_real_repository_is_valid() -> None:
    report = v.validate_repository(ROOT)
    assert report.errors == []


def test_real_repository_has_five_agents() -> None:
    assert len(list(AGENTS_DIR.glob("*.md"))) == 5


# --- frontmatter ------------------------------------------------------------


def test_parse_frontmatter_ok() -> None:
    meta, body, error = v.parse_frontmatter(build_agent())
    assert error is None
    assert meta["mode"] == "subagent"
    assert "agente de teste" in body


def test_parse_frontmatter_missing() -> None:
    meta, _, error = v.parse_frontmatter("sem frontmatter")
    assert meta == {}
    assert error is not None
    assert "sem frontmatter" in error


def test_parse_frontmatter_unclosed() -> None:
    _, _, error = v.parse_frontmatter("---\nmode: subagent\n")
    assert error is not None


def test_parse_frontmatter_invalid_yaml() -> None:
    _, _, error = v.parse_frontmatter("---\nmode: [\n---\ncorpo")
    assert error is not None
    assert "YAML" in error


def test_parse_frontmatter_non_mapping() -> None:
    _, _, error = v.parse_frontmatter("---\n- item\n---\ncorpo")
    assert error is not None
    assert "mapa" in error


def test_parse_frontmatter_keeps_separator_in_body() -> None:
    text = build_agent(body="linha\n\n---\n\nmais")
    meta, body, error = v.parse_frontmatter(text)
    assert error is None
    assert meta["mode"] == "subagent"
    assert "mais" in body


# --- permissões -------------------------------------------------------------


@pytest.mark.parametrize(
    ("permissions", "expected"),
    [
        ("nao-e-lista", "'permissions' precisa ser uma lista"),
        (["regra"], "precisa ser um mapa"),
        ([{"action": "edit", "resource": "*"}], "sem effect"),
        ([{"action": "edit", "resource": "*", "effect": "talvez"}], "effect inválido"),
        ([{"action": "edit", "resource": "", "effect": "deny"}], "resource precisa"),
    ],
)
def test_check_permissions(permissions: object, expected: str) -> None:
    messages = v.check_permissions(permissions)
    assert any(expected in message for message in messages)


def test_missing_permissions_is_error(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(permissions=None))
    assert "permissions" in _errors(checked)


# --- campos do agente -------------------------------------------------------


def test_invalid_mode(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(mode="super"))
    assert "mode inválido" in _errors(checked)


def test_invalid_color(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(color="vermelho"))
    assert "color precisa ser hex" in _errors(checked)


def test_missing_description(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(description=""))
    assert "description" in _errors(checked)


def test_long_description_warns(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(description="x" * 121))
    assert any("description longa" in w for w in checked.report.warnings)


def test_invalid_model_format(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(model="sem-barra"))
    assert "model deve ser" in _errors(checked)


def test_subagent_without_model_warns(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(model=None))
    assert any("subagent sem 'model'" in w for w in checked.report.warnings)


def test_primary_with_model_warns(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(mode="primary"))
    assert any("primary fixando 'model'" in w for w in checked.report.warnings)


@pytest.mark.parametrize("steps", [0, -1, "12", True, 1.5])
def test_invalid_steps(tmp_path: Path, steps: object) -> None:
    checked = _check(tmp_path, build_agent(steps=steps))
    assert "steps precisa ser inteiro positivo" in _errors(checked)


def test_valid_steps(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(steps=12))
    assert checked.report.errors == []


# --- CJK --------------------------------------------------------------------


def test_cjk_in_agent(tmp_path: Path) -> None:
    checked = _check(tmp_path, build_agent(body="texto 你好 aqui"))
    assert "CJK" in _errors(checked)


def test_cjk_in_readme(tmp_path: Path) -> None:
    write_repo(tmp_path)
    (tmp_path / "README.md").write_text("conteúdo 你好", encoding="utf-8")
    report = v.validate_repository(tmp_path)
    assert any("README.md" in e and "CJK" in e for e in report.errors)


def test_cjk_not_duplicated_for_agents(tmp_path: Path) -> None:
    write_repo(tmp_path, agents={"agente": build_agent(body="你好")})
    report = v.validate_repository(tmp_path)
    cjk_errors = [e for e in report.errors if "CJK" in e]
    assert len(cjk_errors) == 1


@pytest.mark.parametrize("folder", [".git", ".venv", "node_modules"])
def test_cjk_ignored_in_tool_dirs(tmp_path: Path, folder: str) -> None:
    write_repo(tmp_path)
    tool_dir = tmp_path / folder
    tool_dir.mkdir()
    (tool_dir / "doc.md").write_text("你好", encoding="utf-8")
    report = v.validate_repository(tmp_path)
    assert report.errors == []


def test_iter_markdown_lists_visible_files(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("ok", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.md").write_text("ok", encoding="utf-8")
    names = [path.name for path in v.iter_markdown(tmp_path)]
    assert names == ["a.md", "b.md"]


# --- bloco de revisão final -------------------------------------------------


def test_review_block_missing(tmp_path: Path) -> None:
    write_repo(tmp_path, agents={"agente": build_agent(review="")})
    report = v.validate_repository(tmp_path)
    assert any("Revisão final" in e for e in report.errors)


def test_review_blocks_diverge(tmp_path: Path) -> None:
    agents = {
        "a": build_agent(),
        "b": build_agent(review="## Revisão final (obrigatória)\n\nOutro texto.\n"),
    }
    report = v.validate_repository(write_repo(tmp_path, agents=agents))
    assert any("diverge" in e for e in report.errors)


def test_review_blocks_identical(tmp_path: Path) -> None:
    agents = {
        "diretor": build_agent(mode="primary", model=None),
        "copywriter": build_agent(),
    }
    report = v.validate_repository(write_repo(tmp_path, agents=agents))
    assert report.errors == []


# --- opencode.json ----------------------------------------------------------


def test_config_missing(tmp_path: Path) -> None:
    write_repo(tmp_path)
    (tmp_path / "opencode.json").unlink()
    report = v.validate_repository(tmp_path)
    assert any("arquivo de configuração ausente" in e for e in report.errors)


def test_config_invalid_json(tmp_path: Path) -> None:
    write_repo(tmp_path, config="{invalido")
    report = v.validate_repository(tmp_path)
    assert any("JSON inválido" in e for e in report.errors)


def test_config_not_an_object(tmp_path: Path) -> None:
    write_repo(tmp_path, config="[]")
    report = v.validate_repository(tmp_path)
    assert any("objeto JSON" in e for e in report.errors)


def test_config_wrong_schema(tmp_path: Path) -> None:
    config = {
        "$schema": "https://exemplo.invalido/config.json",
        "default_agent": "diretor",
    }
    report = v.validate_repository(write_repo(tmp_path, config=config))
    assert any("$schema" in e for e in report.errors)


def test_config_unknown_default_agent(tmp_path: Path) -> None:
    config = {
        "$schema": "https://opencode.ai/config.json",
        "default_agent": "nao-existe",
    }
    report = v.validate_repository(write_repo(tmp_path, config=config))
    assert any("não corresponde a nenhum arquivo" in e for e in report.errors)


def test_config_default_agent_must_be_primary(tmp_path: Path) -> None:
    config = {
        "$schema": "https://opencode.ai/config.json",
        "default_agent": "copywriter",
    }
    report = v.validate_repository(write_repo(tmp_path, config=config))
    assert any("só um agente primary" in e for e in report.errors)


def test_config_missing_default_agent_warns(tmp_path: Path) -> None:
    config = {"$schema": "https://opencode.ai/config.json"}
    report = v.validate_repository(write_repo(tmp_path, config=config))
    assert report.errors == []
    assert any("default_agent" in w for w in report.warnings)


def test_config_invalid_model(tmp_path: Path) -> None:
    config = {
        "$schema": "https://opencode.ai/config.json",
        "model": "sem-barra",
        "default_agent": "diretor",
    }
    report = v.validate_repository(write_repo(tmp_path, config=config))
    assert any("model inválido" in e for e in report.errors)


# --- estrutura --------------------------------------------------------------


def test_missing_agents_dir(tmp_path: Path) -> None:
    report = v.validate_repository(tmp_path)
    assert any("não encontrada" in e for e in report.errors)


def test_empty_agents_dir(tmp_path: Path) -> None:
    (tmp_path / "agents").mkdir()
    (tmp_path / "opencode.json").write_text(
        json.dumps({"$schema": "https://opencode.ai/config.json"}), encoding="utf-8"
    )
    report = v.validate_repository(tmp_path)
    assert any("nenhum agente" in e for e in report.errors)


# --- CLI --------------------------------------------------------------------


def test_main_real_repository(capsys: pytest.CaptureFixture[str]) -> None:
    assert v.main([]) == 0
    output = capsys.readouterr().out
    assert "5 agentes verificados" in output
    assert "0 erro(s)" in output


def test_main_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert v.main(["--help"]) == 0
    assert "Valida os agentes" in capsys.readouterr().out


def test_main_returns_one_on_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_repo(tmp_path, config="{invalido")
    monkeypatch.setattr(v, "ROOT", tmp_path)
    assert v.main([]) == 1
    assert "erro:" in capsys.readouterr().out
