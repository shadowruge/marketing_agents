"""Testes de integração do install.sh em diretórios temporários."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import AGENTS_DIR, INSTALL_SH

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash indisponível")

EXPECTED_FILES = {path.name for path in AGENTS_DIR.glob("*.md")}


def run_install(cwd: Path, *args: str, xdg: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["HOME"] = str(cwd / "home")
    env["XDG_CONFIG_HOME"] = str(xdg if xdg is not None else cwd / "xdg")
    return subprocess.run(  # noqa: S603
        ["bash", str(INSTALL_SH), *args],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def installed_files(directory: Path) -> set[str]:
    return {path.name for path in directory.glob("*.md")}


def test_default_installs_in_current_project(tmp_path: Path) -> None:
    result = run_install(tmp_path)
    assert result.returncode == 0, result.stderr
    dest = tmp_path / ".opencode" / "agents"
    assert installed_files(dest) == EXPECTED_FILES
    assert "5 agentes instalados (escopo: projeto)" in result.stdout


def test_project_with_directory(tmp_path: Path) -> None:
    target = tmp_path / "cliente"
    result = run_install(tmp_path, "--project", str(target))
    assert result.returncode == 0, result.stderr
    assert installed_files(target / ".opencode" / "agents") == EXPECTED_FILES


def test_project_with_relative_directory(tmp_path: Path) -> None:
    result = run_install(tmp_path, "--project", "cliente")
    assert result.returncode == 0, result.stderr
    assert installed_files(tmp_path / "cliente" / ".opencode" / "agents") == EXPECTED_FILES


def test_project_equals_syntax(tmp_path: Path) -> None:
    target = tmp_path / "cliente"
    result = run_install(tmp_path, f"--project={target}")
    assert result.returncode == 0, result.stderr
    assert installed_files(target / ".opencode" / "agents") == EXPECTED_FILES


def test_project_without_directory_uses_cwd(tmp_path: Path) -> None:
    result = run_install(tmp_path, "--project")
    assert result.returncode == 0, result.stderr
    assert installed_files(tmp_path / ".opencode" / "agents") == EXPECTED_FILES


def test_global_install_uses_xdg_config_home(tmp_path: Path) -> None:
    xdg = tmp_path / "xdg"
    result = run_install(tmp_path, "--global", xdg=xdg)
    assert result.returncode == 0, result.stderr
    assert installed_files(xdg / "opencode" / "agents") == EXPECTED_FILES
    assert "escopo: global" in result.stdout
    assert not (tmp_path / ".opencode").exists()


def test_help_does_not_install(tmp_path: Path) -> None:
    result = run_install(tmp_path, "--help")
    assert result.returncode == 0
    assert "Uso:" in result.stdout
    assert not (tmp_path / ".opencode").exists()


def test_unknown_option_fails(tmp_path: Path) -> None:
    result = run_install(tmp_path, "--turbo")
    assert result.returncode == 1
    assert "opção desconhecida" in result.stderr
    assert not (tmp_path / ".opencode").exists()


def test_conflicting_scopes_fail(tmp_path: Path) -> None:
    result = run_install(tmp_path, "--global", "--project")
    assert result.returncode == 1
    assert "mutuamente exclusivos" in result.stderr


def test_empty_project_value_fails(tmp_path: Path) -> None:
    result = run_install(tmp_path, "--project=")
    assert result.returncode == 1
    assert "--project= precisa de um diretório" in result.stderr


def test_overwrites_agents_and_reports_it(tmp_path: Path) -> None:
    dest = tmp_path / ".opencode" / "agents"
    dest.mkdir(parents=True)
    (dest / "copywriter.md").write_text("versão antiga", encoding="utf-8")

    result = run_install(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "substituindo" in result.stdout
    assert (dest / "copywriter.md").read_bytes() == (AGENTS_DIR / "copywriter.md").read_bytes()


def test_does_not_copy_readme_or_examples(tmp_path: Path) -> None:
    result = run_install(tmp_path)
    assert result.returncode == 0, result.stderr
    dest = tmp_path / ".opencode" / "agents"
    assert installed_files(dest) == EXPECTED_FILES
    assert not (dest / "README.md").exists()
    assert not (dest / "plano-cafeteria-30dias.md").exists()


def test_does_not_touch_opencode_json(tmp_path: Path) -> None:
    config = tmp_path / "opencode.json"
    config.write_text('{"model": "meu/modelo"}', encoding="utf-8")
    result = run_install(tmp_path)
    assert result.returncode == 0, result.stderr
    assert config.read_text(encoding="utf-8") == '{"model": "meu/modelo"}'


def test_missing_agents_directory_fails(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    script = repo / "install.sh"
    shutil.copy2(INSTALL_SH, script)

    result = subprocess.run(  # noqa: S603
        ["bash", str(script)],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 1
    assert "não encontrada" in result.stderr
