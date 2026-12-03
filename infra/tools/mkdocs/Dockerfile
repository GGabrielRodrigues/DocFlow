# Hub de documentação do DocFlow (MkDocs Material servido por Nginx sem root).
# O contexto de build é a RAIZ do repositório:
#   docker build -f infra/tools/mkdocs/Dockerfile -t docflow-docs .
# O Dockerfile.dockerignore ao lado limita o contexto aos arquivos que o site usa.

# Etapa 1: build do site estático
FROM python:3.12-slim AS builder

WORKDIR /repo

COPY infra/tools/mkdocs/requirements.txt infra/tools/mkdocs/requirements.txt
RUN pip install --no-cache-dir -r infra/tools/mkdocs/requirements.txt

# Mesma árvore do repositório: o hooks.py monta o site a partir dela.
COPY CONTRIBUTING.md CONTRIBUTING.md
COPY docs docs
COPY apps/server/README.md apps/server/README.md
COPY apps/server/docs apps/server/docs
COPY apps/web/docs apps/web/docs
COPY contracts/docs contracts/docs
COPY infra/README.md infra/README.md
COPY infra/docs infra/docs
COPY infra/tools/mkdocs infra/tools/mkdocs

RUN mkdocs build -f infra/tools/mkdocs/mkdocs.yml -d /site

# Etapa 2: servidor estático sem privilégios (escuta na 8080)
FROM nginxinc/nginx-unprivileged:1.27-alpine AS runner

COPY --chown=101:101 infra/tools/mkdocs/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder --chown=101:101 /site /usr/share/nginx/html

USER 101
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
