"""Hooks do MkDocs: monta o hub de documentação a partir do monorepo.

O MkDocs só lê um `docs_dir`. A cada build, este hook preenche o `site-src/` com:

- as páginas editoriais do hub (`pages/`: início, visão geral, trilhas, arquitetura),
  que ficam na raiz do site;
- os documentos dos módulos, **nos mesmos caminhos do repositório** — assim os links
  relativos entre eles (ex.: `../apps/server/docs/x.md`) continuam funcionando.

A ordem e os títulos do menu ficam no `nav` do `mkdocs.yml`. Um documento novo num
diretório copiado aparece como aviso no build até ser incluído no menu.

Links para arquivos que não fazem parte do site (código, `Makefile`, `.env.example`,
documentos excluídos) são reescritos para o arquivo no GitHub.
"""

from __future__ import annotations

import fnmatch
import posixpath
import re
import shutil
from pathlib import Path
from typing import Any

# Diretórios e arquivos do repositório publicados no hub.
SOURCE_DIRS = (
    "docs",
    "apps/server/docs",
    "apps/web/docs",
    "contracts/docs",
    "infra/docs",
)
SOURCE_FILES = (
    "CONTRIBUTING.md",
    "apps/server/README.md",
    "infra/README.md",
)

# Ficam no repositório, mas fora do hub: planejamento, textos jurídicos para o usuário
# final e os dados brutos dos evals.
EXCLUDED = (
    "docs/backlog-issues.md",
    "docs/termos-de-uso.md",
    "docs/politica-de-privacidade.md",
    "docs/modelos-documentos/evals/*.json",
    "docs/modelos-documentos/evals/**/*.json",
)

EDITORIAL_DIR = "pages"
# Blocos de código e código inline vêm primeiro na alternância: são preservados como
# estão, para não reescrever exemplos de link dentro de código.
_CODE_OR_LINK = re.compile(
    r"(?P<code>```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]+`)"
    r"|(?<!!)\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)(?P<title>\s+\"[^\"]*\")?\)"
)


def _config_dir(config: Any) -> Path:
    return Path(config["config_file_path"]).resolve().parent


def _repo_root(config: Any) -> Path:
    # infra/tools/mkdocs/mkdocs.yml -> raiz do repositório
    return _config_dir(config).parents[2]


def _is_excluded(relative_path: str) -> bool:
    return any(fnmatch.fnmatch(relative_path, pattern) for pattern in EXCLUDED)


def _clean(docs_dir: Path) -> None:
    for child in docs_dir.iterdir():
        if child.name == ".gitignore":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _editorial_pages(config: Any) -> set[str]:
    editorial_dir = _config_dir(config) / EDITORIAL_DIR
    return {
        path.relative_to(editorial_dir).as_posix()
        for path in editorial_dir.rglob("*")
        if path.is_file()
    }


def on_config(config: Any) -> Any:
    repo_root = _repo_root(config)
    docs_dir = Path(config["docs_dir"])
    _clean(docs_dir)

    for source in SOURCE_DIRS:
        for path in sorted((repo_root / source).rglob("*")):
            relative = path.relative_to(repo_root).as_posix()
            if path.is_file() and not _is_excluded(relative):
                _copy(path, docs_dir / relative)
    for source in SOURCE_FILES:
        if (repo_root / source).is_file():
            _copy(repo_root / source, docs_dir / source)

    editorial_dir = _config_dir(config) / EDITORIAL_DIR
    for page in _editorial_pages(config):
        _copy(editorial_dir / page, docs_dir / page)
    return config


def _repo_path(src_uri: str, editorial: set[str]) -> str:
    """Caminho do arquivo de origem no repositório."""
    if src_uri in editorial:
        return f"infra/tools/mkdocs/{EDITORIAL_DIR}/{src_uri}"
    return src_uri


def on_page_markdown(markdown: str, page: Any, config: Any, files: Any) -> str:
    repo_url = (config.get("repo_url") or "").rstrip("/")
    if not repo_url:
        return markdown
    site_paths = {file.src_uri for file in files}
    editorial = _editorial_pages(config)
    src_uri = page.file.src_uri
    # Páginas editoriais linkam a partir da raiz do site; documentos, a partir do repo.
    page_dir = posixpath.dirname(src_uri)
    page.edit_url = f"{repo_url}/edit/main/{_repo_path(src_uri, editorial)}"

    def rewrite(match: re.Match[str]) -> str:
        if match.group("code"):
            return match.group(0)
        text, target = match.group("text"), match.group("target")
        title = match.group("title") or ""
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE) or target.startswith(
            ("#", "/")
        ):
            return match.group(0)
        path, _, anchor = target.partition("#")
        suffix = f"#{anchor}" if anchor else ""
        resolved = posixpath.normpath(posixpath.join(page_dir, path))
        if resolved.startswith(".."):
            return match.group(0)
        if resolved in site_paths:
            return match.group(0)
        if resolved == "README.md":
            # O README da raiz não entra no hub: a página inicial cumpre esse papel.
            relative = posixpath.relpath("index.md", page_dir or ".")
            return f"[{text}]({relative}{suffix}{title})"
        if f"{resolved}/README.md" in site_paths:
            # Link para um diretório com README: aponta para a página da seção.
            relative = posixpath.relpath(f"{resolved}/README.md", page_dir or ".")
            return f"[{text}]({relative}{suffix}{title})"
        return f"[{text}]({repo_url}/blob/main/{resolved}{suffix}{title})"

    return _CODE_OR_LINK.sub(rewrite, markdown)
