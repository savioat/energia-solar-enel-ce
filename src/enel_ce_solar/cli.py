from __future__ import annotations

import argparse
import sys
from pathlib import Path

from enel_ce_solar.config import PipelineConfig, load_dotenv_if_present, parse_password_candidates
from enel_ce_solar.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enel-extract",
        description="Extrai faturas PDF da Enel CE (energia solar / GD) via Docling para Parquet e CSV.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/input"),
        help="Pasta de entrada com novos PDFs da Enel CE (padrão: data/input).",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=None,
        help="Pasta externa adicional para verificar todos os arquivos como possíveis faturas.",
    )
    parser.add_argument(
        "--copy-only",
        action="store_true",
        help="Ao importar de --source-dir, copia as faturas para data/processed sem mover os originais.",
    )
    parser.add_argument(
        "--processed",
        type=Path,
        default=Path("data/processed"),
        help="Pasta de destino hierárquica uc/ano/mes/enel_uc_yyyymm.pdf (padrão: data/processed).",
    )
    parser.add_argument(
        "--duplicates",
        type=Path,
        default=Path("data/duplicates"),
        help="Pasta de destino para duplicatas ignoradas (padrão: data/duplicates).",
    )
    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="Mantém os PDFs na pasta de entrada sem mover nem renomear.",
    )
    parser.add_argument(
        "--intermediate",
        type=Path,
        default=Path("data/intermediate"),
        help="Pasta de cache JSON/Markdown do Docling (padrão: data/intermediate).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/output"),
        help="Pasta de saída para Parquet, CSV e manifesto (padrão: data/output).",
    )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Ativa OCR do Docling (use se os PDFs forem digitalizados/sem texto selecionável).",
    )
    parser.add_argument(
        "--force-docling",
        action="store_true",
        help="Ignora o cache intermediário e reconverte os PDFs com o Docling.",
    )
    parser.add_argument(
        "--device",
        choices=("auto", "cpu", "cuda", "mps"),
        default="auto",
        help="Dispositivo de inferência do Docling (padrão: auto, com fallback para CPU se GPU for incompatível).",
    )
    parser.add_argument(
        "--artifacts-path",
        type=Path,
        default=None,
        help="Pasta de modelos locais do Docling (usa ~/.cache/docling/models se existir).",
    )
    parser.add_argument(
        "--pdf-password",
        default=None,
        help="Senha (ou senhas separadas por vírgula) para PDFs protegidos da Enel CE. Também lê ENEL_PDF_PASSWORDS.",
    )
    parser.add_argument(
        "--no-csv",
        action="store_true",
        help="Não grava arquivos CSV.",
    )
    parser.add_argument(
        "--no-parquet",
        action="store_true",
        help="Não grava arquivos Parquet.",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Procura PDFs apenas na raiz da pasta de entrada.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv_if_present()
    args = build_parser().parse_args(argv)
    config = PipelineConfig(
        input_dir=args.input,
        source_dir=args.source_dir,
        processed_dir=args.processed,
        duplicates_dir=args.duplicates,
        intermediate_dir=args.intermediate,
        output_dir=args.output,
        archive_processed=not args.no_archive,
        move_source_files=not args.copy_only,
        enable_ocr=args.ocr,
        force_docling=args.force_docling,
        device=args.device,
        artifacts_path=args.artifacts_path,
        pdf_passwords=parse_password_candidates(args.pdf_password),
        export_csv=not args.no_csv,
        export_parquet=not args.no_parquet,
        recursive=not args.no_recursive,
    )

    result = run_pipeline(config)

    print(
        f"Arquivos verificados: {result.pdf_count} | "
        f"OK: {result.ok_count} | Parciais/Revisar: {result.partial_count} | "
        f"Duplicatas: {result.duplicate_count} | Ignorados: {result.ignored_count} | Erros: {result.error_count}"
    )
    for name, meta in result.manifest["tabelas"].items():
        print(f"  - {name}: {meta['linhas']} linha(s)")
    print(f"Manifesto gravado em: {config.output_dir / 'schema_manifest.json'}")

    return 1 if result.error_count > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
