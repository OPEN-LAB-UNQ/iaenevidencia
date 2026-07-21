from __future__ import annotations

import argparse
import asyncio

from tabulate import tabulate

from .audit import AuditLogger
from .config import load_settings
from .db import Store
from .extractor import ClaimExtractor
from .pipeline import run_question
from .providers import build_providers
from .reporting import build_question_report, print_question_table
from .briefing import build_policy_brief, write_brief_outputs


def main() -> None:
    parser = argparse.ArgumentParser(prog="verificador", description="Validador de modelos sobre Argentina")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Ejecuta una pregunta y genera reporte")
    run.add_argument("question")
    run.add_argument("--models", default="demo", help="Lista separada por coma: chatgpt,claude,gemini,deepseek,ollama,demo")
    run.add_argument("--runs", type=int, default=1, help="Repeticiones por modelo para detectar inconsistencia")

    sub.add_parser("aggregate", help="Muestra precision agregada por modelo")

    brief = sub.add_parser("brief", help="Genera lectura IA en Evidencia desde un texto")
    brief.add_argument("text_file")
    brief.add_argument("--stem", default="brief_ia", help="Nombre base para los archivos de salida")

    args = parser.parse_args()
    if args.command == "run":
        asyncio.run(_run(args.question, args.models, args.runs))
    elif args.command == "aggregate":
        _aggregate()
    elif args.command == "brief":
        _brief(args.text_file, args.stem)


async def _run(question: str, models: str, runs: int) -> None:
    settings = load_settings()
    store = Store(settings.db_path)
    audit = AuditLogger(settings.audit_log)
    extractor = ClaimExtractor(settings.openai_api_key)
    providers = build_providers(settings, [item for item in models.split(",") if item.strip()])
    question_id, rows = await run_question(question, providers, runs, store, extractor, audit)
    path = build_question_report(question_id, question, rows, settings.report_dir)
    print_question_table(rows)
    print(f"\nReporte JSON: {path}")


def _aggregate() -> None:
    settings = load_settings()
    store = Store(settings.db_path)
    rows = store.aggregate()
    table = []
    for row in rows:
        total = row["total_claims"] or 0
        correctos = row["correctos"] or 0
        falsos = row["falsos"] or 0
        table.append(
            [
                row["model_name"],
                total,
                round(correctos / total * 100, 2) if total else 0.0,
                round(falsos / total * 100, 2) if total else 0.0,
                row["parciales"] or 0,
            ]
        )
    print(tabulate(table, headers=["Modelo", "Claims", "Precision %", "Alucinacion %", "Parciales"]))


def _brief(text_file: str, stem: str) -> None:
    settings = load_settings()
    text = open(text_file, "r", encoding="utf-8", errors="replace").read()
    brief = build_policy_brief(text)
    json_path, md_path = write_brief_outputs(brief, settings.report_dir, stem)
    print(f"Informe JSON: {json_path}")
    print(f"Informe Markdown: {md_path}")
    print("\nRespuesta publica sugerida:\n")
    print(brief.public_response)


if __name__ == "__main__":
    main()
