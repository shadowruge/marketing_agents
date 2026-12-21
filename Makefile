PYTHON ?= python3
COMPOSE ?= docker compose

.DEFAULT_GOAL := help

.PHONY: help validate test test-cov lint format build docker-validate docker-test clean

help: ## Mostra os alvos disponíveis
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| sort \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

validate: ## Valida agentes e opencode.json (requer PyYAML)
	$(PYTHON) scripts/validate.py

test: ## Roda a suíte de testes (requer requirements-dev.txt)
	$(PYTHON) -m pytest

test-cov: ## Roda os testes com cobertura mínima de 85%
	$(PYTHON) -m pytest --cov=scripts --cov-report=term-missing --cov-fail-under=85

lint: ## ruff + shellcheck
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	shellcheck install.sh

format: ## Formata o Python com ruff
	$(PYTHON) -m ruff format .

build: ## Constrói a imagem de validação
	$(COMPOSE) build validate

docker-validate: ## Valida os agentes dentro do container (somente leitura)
	$(COMPOSE) run --rm validate

docker-test: ## Roda os testes dentro do container (somente leitura)
	$(COMPOSE) run --rm test

clean: ## Remove caches locais
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov
