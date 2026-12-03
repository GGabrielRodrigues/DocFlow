"""Hooks do MkDocs: monta o hub de documentação a partir dos `docs/` do monorepo.

O MkDocs só lê um `docs_dir`. Este hook copia para ele o `README.md` da raiz (vira a
página inicial) e os diretórios `docs/` de cada módulo, **mantendo os caminhos do
repositório** — assim os links relativos entre documentos (ex.: `../apps/server/docs/x.md`)
continuam funcionando. A navegação é gerada a partir de `SECTIONS`: um documento novo
aparece no site sem editar o `mkdocs.yml`.

Links para arquivos que não fazem parte do site (código, `Makefile`, `.env.example`...)
são reescritos para o arquivo no GitHub.
"""

from __future__ import annotations

import posixpath
import re
import shutil
from pathlib import Path
from typing import Any

# Diretório de origem (relativo à raiz do repositório) -> título da seção no menu.
SECTIONS: dict[str, str] = {
    "docs": "Projeto",
    "apps/server/docs": "Backend",
    "apps/web/docs": "Frontend",
    "contracts/docs": "Contratos da API",
    "infra/docs": "Infraestrutura",
}

# Títulos de subdiretórios; os demais viram "Nome do diretório".
SUBSECTION_TITLES: dict[str, str] = {
    "modelos-documentos": "Modelos de documentos",
    "evals": "Avaliações (evals)",
    "transcriptions": "Transcrições",
}

_INDEX_NAMES = ("index.md", "README.md")
_MARKDOWN_LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)(\s+\"[^\"]*\")?\)")


def _repo_root(config: Any) -> Path:
    # infra/tools/mkdocs/mkdocs.yml -> raiz do repositório
    return Path(config["config_file_path"]).resolve().parents[3]


def _stage_sources(repo_root: Path, docs_dir: Path) -> None:
    for child in docs_dir.iterdir():
        if child.name == ".gitignore":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()

    shutil.copy2(repo_root / "README.md", docs_dir / "index.md")
    for source in SECTIONS:
        source_dir = repo_root / source
        if source_dir.is_dir():
            shutil.copytree(source_dir, docs_dir / source)


def _subsection_title(name: str) -> str:
    return SUBSECTION_TITLES.get(name, name.replace("-", " ").replace("_", " ").capitalize())


def _nav_for_dir(directory: Path, docs_dir: Path) -> list[Any]:
    entries: list[Any] = []
    pages = sorted(directory.glob("*.md"))
    # README/index abre a seção.
    pages.sort(key=lambda page: page.name not in _INDEX_NAMES)
    for page in pages:
        entries.append(page.relative_to(docs_dir).as_posix())
    for subdirectory in sorted(path for path in directory.iterdir() if path.is_dir()):
        sub_entries = _nav_for_dir(subdirectory, docs_dir)
        if sub_entries:
            entries.append({_subsection_title(subdirectory.name): sub_entries})
    return entries


def on_config(config: Any) -> Any:
    repo_root = _repo_root(config)
    docs_dir = Path(config["docs_dir"])
    _stage_sources(repo_root, docs_dir)

    nav: list[Any] = [{"Início": "index.md"}]
    for source, title in SECTIONS.items():
        section_dir = docs_dir / source
        if section_dir.is_dir():
            entries = _nav_for_dir(section_dir, docs_dir)
            if entries:
                nav.append({title: entries})
    config["nav"] = nav
    return config


def on_page_markdown(markdown: str, page: Any, config: Any, files: Any) -> str:
    repo_url = (config.get("repo_url") or "").rstrip("/")
    if not repo_url:
        return markdown
    site_paths = {file.src_uri for file in files}
    # Caminho da página no repositório (o index.md do site é o README.md da raiz).
    page_repo_path = "README.md" if page.file.src_uri == "index.md" else page.file.src_uri
    page_dir = posixpath.dirname(page_repo_path)

    def rewrite(match: re.Match[str]) -> str:
        text, target, title = match.group(1), match.group(2), match.group(3) or ""
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE) or target.startswith(
            ("#", "/")
        ):
            return match.group(0)
        path, _, anchor = target.partition("#")
        resolved = posixpath.normpath(posixpath.join(page_dir, path))
        if resolved.startswith(".."):
            return match.group(0)
        site_target = "index.md" if resolved == "README.md" else resolved
        if site_target in site_paths:
            return match.group(0)
        if f"{site_target}/README.md" in site_paths:
            # Link para um diretório com README: aponta para a página da seção.
            relative = posixpath.relpath(f"{site_target}/README.md", page_dir or ".")
            return f"[{text}]({relative}" + (f"#{anchor}" if anchor else "") + f"{title})"
        github_target = f"{repo_url}/blob/main/{resolved}" + (f"#{anchor}" if anchor else "")
        return f"[{text}]({github_target}{title})"

    return _MARKDOWN_LINK.sub(rewrite, markdown)
