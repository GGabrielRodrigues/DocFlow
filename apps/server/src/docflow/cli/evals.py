"""CLI para execução e comparação da suíte de avaliação de IA (WK-08 / RNF-12)."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from docflow.application.evals import run_eval_suite
from docflow.cli.openapi import find_repo_root
from docflow.core.config import get_settings
from docflow.domain.evals import (
    EvalReport,
    compare_eval_reports,
    render_comparison_markdown,
    render_report_markdown,
)
from docflow.domain.ports.llm import LLMProvider
from docflow.infra.llm import create_llm_provider


def get_default_dataset_dir() -> Path:
    return find_repo_root() / "docs" / "modelos-documentos" / "evals"


def _cmd_run(args: argparse.Namespace) -> int:
    dataset_dir: Path = (
        args.dataset.resolve() if args.dataset is not None else get_default_dataset_dir()
    )
    llm_provider: LLMProvider | None = None
    if args.provider == "gemini":
        settings = get_settings().model_copy(update={"llm_provider": "gemini"})
        if args.model:
            settings = settings.model_copy(update={"gemini_model": args.model})
        llm_provider = create_llm_provider(settings)
    elif args.provider != "fake":
        sys.stderr.write(f"Provedor não suportado: {args.provider}\n")
        return 2

    report = asyncio.run(
        run_eval_suite(
            dataset_dir=dataset_dir,
            llm_provider=llm_provider,
            run_id=args.run_id,
        )
    )

    json_payload = report.model_dump_json(indent=2) + "\n"
    markdown_payload = render_report_markdown(report)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json_payload, encoding="utf-8")

    if args.markdown is not None:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(markdown_payload, encoding="utf-8")

    sys.stdout.write(markdown_payload)

    if args.fail_on_threshold:
        doc_ok = report.document_summary.passed_thresholds
        tr_ok = (
            report.transcription_summary.passed_thresholds
            if report.transcription_summary is not None
            else True
        )
        if not (doc_ok and tr_ok):
            return 1
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    baseline = EvalReport.model_validate_json(args.baseline.read_text(encoding="utf-8"))
    candidate = EvalReport.model_validate_json(args.candidate.read_text(encoding="utf-8"))
    comparison = compare_eval_reports(baseline, candidate)
    markdown = render_comparison_markdown(comparison)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(markdown, encoding="utf-8")

    if args.json_output is not None:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(comparison.model_dump_json(indent=2) + "\n", encoding="utf-8")

    sys.stdout.write(markdown)
    if args.fail_on_regression and comparison.has_regression:
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Executa e compara avaliações da IA do DocFlow (WK-08 / RNF-12).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Executa a suíte de avaliação de IA.")
    run_parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Diretório com os casos anonimizados (default: docs/modelos-documentos/evals).",
    )
    run_parser.add_argument(
        "--provider",
        choices=("fake", "gemini"),
        default="fake",
        help="Provedor de LLM para execução (fake usa o gabarito determinístico).",
    )
    run_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Sobrescreve o modelo LLM configurado (ex.: gemini-3.5-flash-lite).",
    )
    run_parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Identificador customizado para o relatório.",
    )
    run_parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Salva o relatório estruturado em JSON.",
    )
    run_parser.add_argument(
        "--markdown",
        "-m",
        type=Path,
        default=None,
        help="Salva o relatório formatado em Markdown.",
    )
    run_parser.add_argument(
        "--fail-on-threshold",
        action="store_true",
        help="Retorna código 1 se alguma meta de qualidade não for atingida.",
    )

    compare_parser = subparsers.add_parser(
        "compare",
        help="Compara dois relatórios JSON (ex.: versões diferentes de prompt ou modelo).",
    )
    compare_parser.add_argument("baseline", type=Path, help="Relatório JSON de referência.")
    compare_parser.add_argument("candidate", type=Path, help="Relatório JSON candidato.")
    compare_parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Salva a tabela comparativa em Markdown.",
    )
    compare_parser.add_argument(
        "--json-output",
        type=Path,
        default=None,
        help="Salva o comparativo estruturado em JSON.",
    )
    compare_parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Retorna código 1 se houver regressão em alguma métrica.",
    )

    args = parser.parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "compare":
        return _cmd_compare(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
