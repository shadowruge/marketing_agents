#!/usr/bin/env bash
# Instala os agentes de marketing do OpenCode.
# Uso: ./install.sh [--global | --project [DIR]]
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$REPO_DIR/agents"

usage() {
  cat <<'EOF'
Uso: ./install.sh [OPÇÕES]

Sem opções, instala no projeto atual: ./.opencode/agents/

Opções:
  --project [DIR]   instala em DIR/.opencode/agents (DIR padrão: diretório atual)
  --project=DIR     mesma coisa, sem espaço
  --global          instala em ${XDG_CONFIG_HOME:-$HOME/.config}/opencode/agents
  -h, --help        mostra esta ajuda

Nunca altera opencode.json e nunca copia README.md ou examples/.
EOF
}

die() {
  echo "erro: $*" >&2
  exit 1
}

if [[ ! -d "$SRC_DIR" ]]; then
  die "pasta $SRC_DIR não encontrada. Rode o script a partir do repositório."
fi

DEST_DIR=""
SCOPE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --global)
      if [[ -n "$SCOPE" && "$SCOPE" != "global" ]]; then
        die "--global e --project são mutuamente exclusivos"
      fi
      SCOPE="global"
      DEST_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/opencode/agents"
      shift
      ;;
    --project)
      if [[ -n "$SCOPE" && "$SCOPE" != "projeto" ]]; then
        die "--global e --project são mutuamente exclusivos"
      fi
      SCOPE="projeto"
      shift
      if [[ $# -gt 0 && "$1" != -* ]]; then
        DEST_DIR="$1/.opencode/agents"
        shift
      else
        DEST_DIR="$PWD/.opencode/agents"
      fi
      ;;
    --project=*)
      if [[ -n "$SCOPE" && "$SCOPE" != "projeto" ]]; then
        die "--global e --project são mutuamente exclusivos"
      fi
      value="${1#--project=}"
      [[ -n "$value" ]] || die "--project= precisa de um diretório"
      SCOPE="projeto"
      DEST_DIR="$value/.opencode/agents"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "opção desconhecida '$1' (use --global, --project [DIR] ou nada para instalar no projeto)"
      ;;
  esac
done

if [[ -z "$DEST_DIR" ]]; then
  SCOPE="projeto"
  DEST_DIR="$PWD/.opencode/agents"
fi

mkdir -p -- "$DEST_DIR"

# Nunca copia README.md nem examples/: qualquer .md em agents/ vira um agente.
# Preserva nomes e sobrescreve apenas os cinco arquivos de agente.
count=0
for file in "$SRC_DIR"/*.md; do
  name="$(basename "$file")"
  if [[ -e "$DEST_DIR/$name" ]]; then
    echo "substituindo $DEST_DIR/$name"
  else
    echo "instalando  $DEST_DIR/$name"
  fi
  cp -- "$file" "$DEST_DIR/$name"
  count=$((count + 1))
done

echo
echo "$count agentes instalados (escopo: $SCOPE) em $DEST_DIR"

if [[ "$SCOPE" == "projeto" ]]; then
  echo
  echo "Para o diretor ser o agente padrão, garanta no opencode.json do projeto:"
  echo '  "default_agent": "diretor-de-marketing"'
  echo '  "model": "opencode/deepseek-v4.1-flash-free"'
else
  echo
  echo "Instalação global não altera ~/.config/opencode/opencode.json."
  echo "Adicione lá, se quiser o diretor como padrão:"
  echo '  "default_agent": "diretor-de-marketing"'
fi
