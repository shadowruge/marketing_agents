# Imagem de ferramentas do repositório.
# Estágio "runtime": valida os agentes. Estágio "test": roda a suíte de testes.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS base

LABEL org.opencontainers.image.title="marketing-agents" \
      org.opencontainers.image.description="Agentes de marketing do OpenCode V2: validação e testes" \
      org.opencontainers.image.source="https://github.com/shadowruge/marketing_agents" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

COPY requirements.txt ./
RUN pip install --no-cache-dir --no-compile -r requirements.txt

COPY --chown=app:app scripts/ ./scripts/
COPY --chown=app:app agents/ ./agents/
COPY --chown=app:app examples/ ./examples/
COPY --chown=app:app install.sh README.md opencode.json ./

FROM base AS test

COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir --no-compile -r requirements-dev.txt

COPY --chown=app:app tests/ ./tests/

USER 10001:10001
ENTRYPOINT ["python3", "-m", "pytest"]

FROM base AS runtime

USER 10001:10001
ENTRYPOINT ["python3", "scripts/validate.py"]
