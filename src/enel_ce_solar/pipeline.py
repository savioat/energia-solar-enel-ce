from __future__ import annotations

import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.docling_reader import DoclingPDFReader, ExtractedDoclingDocument, compute_sha256
from enel_ce_solar.exporter import bundles_to_dataframes, export_tables
from enel_ce_solar.models import FaturaRecord, LogProcessamentoRecord, ParsedInvoiceBundle
from enel_ce_solar.parsers.br_numbers import strip_accents
from enel_ce_solar.parsers.enel_ce import parse_enel_ce_document

EventCallback = Callable[[dict[str, Any]], None]

_INVOICE_KEYWORDS = (
    "enel",
    "energia eletrica",
    "nota fiscal de energia",
    "nf3-e",
    "nf3e",
    "unidade consumidora",
    "itens de fatura",
    "descricao do faturamento",
    "companhia energetica",
    "kwh",
)


@dataclass(slots=True)
class PipelineResult:
    pdf_count: int
    ok_count: int
    partial_count: int
    duplicate_count: int
    ignored_count: int
    error_count: int
    manifest: dict[str, Any]
    logs: list[LogProcessamentoRecord]


def is_pdf_file(path: Path) -> bool:
    """Verifica pela assinatura binária `%PDF-` se o arquivo é um PDF real (mesmo sem extensão .pdf)."""
    try:
        with path.open("rb") as fh:
            header = fh.read(8)
        return header.startswith(b"%PDF-")
    except OSError:
        return False


def discover_pdfs(input_dir: Path, recursive: bool = True) -> list[Path]:
    """Descobre arquivos PDF em uma pasta (por extensão .pdf)."""
    if not input_dir.exists():
        return []
    pattern = "**/*.pdf" if recursive else "*.pdf"
    pdfs = [p for p in input_dir.glob(pattern) if p.is_file()]
    pdfs_upper = [p for p in input_dir.glob(pattern.replace(".pdf", ".PDF")) if p.is_file()]
    unique = {p.resolve(): p for p in pdfs + pdfs_upper}
    return sorted(unique.values(), key=lambda p: str(p).lower())


def discover_all_files(root_dir: Path, recursive: bool = True) -> list[Path]:
    """Descobre todos os arquivos de uma pasta para verificação como possíveis faturas."""
    if not root_dir.exists():
        return []
    iterator = root_dir.rglob("*") if recursive else root_dir.glob("*")
    files = [
        p
        for p in iterator
        if p.is_file() and not p.name.startswith(".") and p.name != ".gitkeep"
    ]
    unique = {p.resolve(): p for p in files}
    return sorted(unique.values(), key=lambda p: str(p).lower())


def is_recognized_invoice(doc: ExtractedDoclingDocument, bundle: ParsedInvoiceBundle) -> bool:
    """Verifica se o PDF lido pelo Docling corresponde de fato a uma fatura de energia."""
    f = bundle.fatura
    if f.uc and (f.referencia or f.valor_total is not None or f.data_vencimento):
        return True
    if bundle.itens_fatura or bundle.leituras:
        return True

    sample = strip_accents(f"{doc.plain_text[:4000]}\n{doc.markdown[:4000]}").lower()
    hits = sum(1 for kw in _INVOICE_KEYWORDS if kw in sample)
    return hits >= 2


def build_standardized_relative_path(fatura: FaturaRecord) -> Path:
    """Padroniza a hierarquia `<uc>/<ano>/<mes>/enel_<uc>_<yyyymm>.pdf`."""
    uc_clean = re.sub(r"[^A-Za-z0-9\-]+", "", fatura.uc or "").strip("-")
    ref_match = re.match(r"^(\d{4})-(\d{2})$", (fatura.referencia or "").strip())
    if not ref_match:
        ref_match = re.match(r"^(\d{4})-(\d{2})-\d{2}$", (fatura.data_vencimento or "").strip())

    if uc_clean and ref_match:
        ano, mes = ref_match.group(1), ref_match.group(2)
        return Path(uc_clean) / ano / mes / f"enel_{uc_clean}_{ano}{mes}.pdf"

    if uc_clean:
        return Path(uc_clean) / "sem_data" / f"enel_{uc_clean}_{fatura.arquivo_hash[:8]}.pdf"

    if ref_match:
        ano, mes = ref_match.group(1), ref_match.group(2)
        return Path("sem_uc") / ano / mes / f"enel_sem_uc_{ano}{mes}_{fatura.arquivo_hash[:6]}.pdf"

    return Path("sem_uc") / "sem_data" / f"enel_{fatura.arquivo_hash[:12]}.pdf"


def build_standardized_pdf_name(fatura: FaturaRecord) -> str:
    """Retorna apenas o nome de arquivo padronizado `enel_<uc>_<yyyymm>.pdf`."""
    return build_standardized_relative_path(fatura).name


def _set_bundle_filename(bundle: ParsedInvoiceBundle, relative_posix_path: str) -> None:
    bundle.fatura.arquivo_pdf = relative_posix_path
    for it in bundle.itens_fatura:
        it.arquivo_pdf = relative_posix_path
    for lt in bundle.leituras:
        lt.arquivo_pdf = relative_posix_path
    for gd in bundle.creditos_gd:
        gd.arquivo_pdf = relative_posix_path
    for h in bundle.historico_consumo:
        h.arquivo_pdf = relative_posix_path
    for tr in bundle.tributos:
        tr.arquivo_pdf = relative_posix_path
    for cell in bundle.tabelas_brutas:
        cell.arquivo_pdf = relative_posix_path


def _transfer_file(src: Path, dst: Path, *, move: bool) -> None:
    """Move ou copia o PDF original intacto (sem alterar bytes do arquivo)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() == dst.resolve():
        return
    if move:
        shutil.move(str(src), str(dst))
    else:
        shutil.copy2(str(src), str(dst))


def _move_with_collision_suffix(src: Path, dest_dir: Path, preferred_name: str, *, move: bool = True) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    candidate = dest_dir / preferred_name
    if not candidate.exists():
        _transfer_file(src, candidate, move=move)
        return candidate

    stem = Path(preferred_name).stem
    suffix = Path(preferred_name).suffix or ".pdf"
    idx = 2
    while True:
        alt = dest_dir / f"{stem}_dup{idx}{suffix}"
        if not alt.exists():
            _transfer_file(src, alt, move=move)
            return alt
        idx += 1


def _emit(callback: EventCallback | None, **payload: Any) -> None:
    if callback is None:
        return
    event = {
        "ts": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        **payload,
    }
    callback(event)


def run_pipeline(
    config: PipelineConfig,
    on_event: EventCallback | None = None,
) -> PipelineResult:
    """Executa leitura com Docling, verificação de faturas, deduplicação, organização uc/ano/mes e exportação."""
    config.ensure_dirs()

    processed_root = config.processed_dir.resolve()
    processed_pdfs: list[Path] = []
    if config.archive_processed:
        processed_pdfs = discover_pdfs(config.processed_dir, recursive=True)
    processed_resolved = {p.resolve() for p in processed_pdfs}

    # Coleta arquivos novos em data/input e (se informada) na pasta externa apontada pelo usuário
    incoming_items: list[tuple[Path, bool]] = []  # (path, should_move_on_archive)
    seen_incoming: set[Path] = set()

    for p in discover_all_files(config.input_dir, recursive=config.recursive):
        rp = p.resolve()
        if rp not in processed_resolved and rp not in seen_incoming:
            seen_incoming.add(rp)
            incoming_items.append((p, True))

    if config.source_dir is not None:
        if not config.source_dir.exists() or not config.source_dir.is_dir():
            raise FileNotFoundError(f"Pasta de origem não encontrada: {config.source_dir}")
        for p in discover_all_files(config.source_dir, recursive=config.recursive):
            rp = p.resolve()
            if rp not in processed_resolved and rp not in seen_incoming:
                seen_incoming.add(rp)
                incoming_items.append((p, config.move_source_files))

    # Fila: (path, is_archived, should_move_on_archive)
    queue_items: list[tuple[Path, bool, bool]] = [
        (p, True, True) for p in processed_pdfs
    ] + [(p, False, move_flag) for p, move_flag in incoming_items]
    total = len(queue_items)

    source_desc = f" + pasta externa {config.source_dir}" if config.source_dir else ""
    _emit(
        on_event,
        stage="discover",
        level="info",
        total=total,
        processed=0,
        message=(
            f"Encontrados {len(incoming_items)} arquivo(s) para verificar (entrada{source_desc}) "
            f"e {len(processed_pdfs)} fatura(s) já arquivada(s) em {config.processed_dir}."
        ),
    )

    reader = DoclingPDFReader(
        intermediate_dir=config.intermediate_dir,
        enable_ocr=config.enable_ocr,
        enable_table_structure=config.enable_table_structure,
        force_docling=config.force_docling,
        device=config.device,
        artifacts_path=config.artifacts_path,
        pdf_passwords=config.pdf_passwords,
    )

    bundles: list[ParsedInvoiceBundle] = []
    logs: list[LogProcessamentoRecord] = []
    known_hashes: dict[str, str] = {}
    known_fatura_ids: dict[str, str] = {}

    ok_count = 0
    partial_count = 0
    duplicate_count = 0
    ignored_count = 0
    error_count = 0

    for idx, (file_path, is_archived, should_move) in enumerate(queue_items, start=1):
        started = time.perf_counter()
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        orig_name = file_path.name
        origin_tag = "arquivado" if is_archived else "novo"

        # 0. Verifica se é realmente um PDF (ignora imagens, planilhas, txt etc. sem mover)
        if not is_pdf_file(file_path):
            ignored_count += 1
            _emit(
                on_event,
                stage="file_done",
                level="info",
                file=orig_name,
                index=idx,
                total=total,
                processed=idx,
                status="ignorado",
                ok_count=ok_count,
                partial_count=partial_count,
                duplicate_count=duplicate_count,
                ignored_count=ignored_count,
                error_count=error_count,
                message=f"[{idx}/{total}] {orig_name} -> IGNORADO (não é arquivo PDF).",
            )
            continue

        _emit(
            on_event,
            stage="file_start",
            level="info",
            file=orig_name,
            index=idx,
            total=total,
            processed=idx - 1,
            message=f"[{idx}/{total}] Verificando {orig_name} ({origin_tag})...",
        )

        try:
            file_hash = compute_sha256(file_path)

            # 1. Deduplicação imediata por conteúdo (SHA-256), mesmo com nome diferente
            if file_hash in known_hashes:
                canonical = known_hashes[file_hash]
                duplicate_count += 1
                moved_note = ""
                if config.archive_processed and should_move:
                    dup_dest = _move_with_collision_suffix(file_path, config.duplicates_dir, orig_name, move=True)
                    moved_note = f" (movido para {config.duplicates_dir.name}/{dup_dest.name})"
                elapsed = round(time.perf_counter() - started, 3)
                logs.append(
                    LogProcessamentoRecord(
                        arquivo_pdf=orig_name,
                        arquivo_hash=file_hash,
                        fatura_id=None,
                        status="duplicata",
                        usou_cache_docling=True,
                        tempo_segundos=elapsed,
                        mensagem_erro=f"Duplicata exata de {canonical}",
                        processado_em=now_iso,
                    )
                )
                _emit(
                    on_event,
                    stage="file_done",
                    level="warning",
                    file=orig_name,
                    index=idx,
                    total=total,
                    processed=idx,
                    status="duplicata",
                    ok_count=ok_count,
                    partial_count=partial_count,
                    duplicate_count=duplicate_count,
                    ignored_count=ignored_count,
                    error_count=error_count,
                    message=f"[{idx}/{total}] {orig_name} -> DUPLICATA ignorada (mesmo conteúdo de {canonical}){moved_note}.",
                )
                continue

            extracted = reader.read(file_path)
            bundle = parse_enel_ce_document(extracted)

            # 2. Verifica se o PDF realmente é uma fatura de energia antes de organizar/gravar
            if not is_archived and not is_recognized_invoice(extracted, bundle):
                ignored_count += 1
                elapsed = round(time.perf_counter() - started, 3)
                logs.append(
                    LogProcessamentoRecord(
                        arquivo_pdf=orig_name,
                        arquivo_hash=extracted.arquivo_hash,
                        fatura_id=None,
                        status="ignorado",
                        usou_cache_docling=extracted.usou_cache_docling,
                        qtd_paginas=extracted.qtd_paginas,
                        qtd_tabelas_docling=len(extracted.tables),
                        tempo_segundos=elapsed,
                        mensagem_erro="PDF não reconhecido como fatura de energia (mantido na origem).",
                        processado_em=now_iso,
                    )
                )
                _emit(
                    on_event,
                    stage="file_done",
                    level="warning",
                    file=orig_name,
                    index=idx,
                    total=total,
                    processed=idx,
                    status="ignorado",
                    ok_count=ok_count,
                    partial_count=partial_count,
                    duplicate_count=duplicate_count,
                    ignored_count=ignored_count,
                    error_count=error_count,
                    message=f"[{idx}/{total}] {orig_name} -> IGNORADO (PDF não reconhecido como fatura de energia; mantido no local original).",
                )
                continue

            fatura_id = bundle.fatura.fatura_id
            rel_path = build_standardized_relative_path(bundle.fatura)
            rel_posix = rel_path.as_posix()
            target_path = config.processed_dir / rel_path

            # 3. Deduplicação lógica por fatura_id (UC + referência) ou caminho padronizado já existente
            if fatura_id in known_fatura_ids or (
                not is_archived
                and config.archive_processed
                and target_path.exists()
            ):
                canonical = known_fatura_ids.get(fatura_id, rel_posix)
                duplicate_count += 1
                moved_note = ""
                if config.archive_processed and should_move:
                    dup_dest = _move_with_collision_suffix(file_path, config.duplicates_dir, orig_name, move=True)
                    moved_note = f" (movido para {config.duplicates_dir.name}/{dup_dest.name})"
                elapsed = round(time.perf_counter() - started, 3)
                logs.append(
                    LogProcessamentoRecord(
                        arquivo_pdf=orig_name,
                        arquivo_hash=extracted.arquivo_hash,
                        fatura_id=fatura_id,
                        status="duplicata",
                        usou_cache_docling=extracted.usou_cache_docling,
                        qtd_paginas=extracted.qtd_paginas,
                        qtd_tabelas_docling=len(extracted.tables),
                        tempo_segundos=elapsed,
                        mensagem_erro=f"Fatura {fatura_id} já existe em {canonical}",
                        processado_em=now_iso,
                    )
                )
                _emit(
                    on_event,
                    stage="file_done",
                    level="warning",
                    file=orig_name,
                    index=idx,
                    total=total,
                    processed=idx,
                    status="duplicata",
                    ok_count=ok_count,
                    partial_count=partial_count,
                    duplicate_count=duplicate_count,
                    ignored_count=ignored_count,
                    error_count=error_count,
                    message=f"[{idx}/{total}] {orig_name} -> DUPLICATA ignorada (fatura {fatura_id} já existe em {canonical}){moved_note}.",
                )
                continue

            # 4. Organização hierárquica uc/ano/mes/enel_uc_yyyymm.pdf (sem alterar o PDF)
            final_ref_name = orig_name
            archived_note = ""
            if config.archive_processed:
                if not is_archived:
                    _transfer_file(file_path, target_path, move=should_move)
                    final_ref_name = rel_posix
                    verb = "organizado em" if should_move else "copiado para"
                    archived_note = f" | {verb} {config.processed_dir.name}/{rel_posix}"
                else:
                    if file_path.resolve() != target_path.resolve() and not target_path.exists():
                        _transfer_file(file_path, target_path, move=True)
                        archived_note = f" | reorganizado em {rel_posix}"
                    try:
                        final_ref_name = (
                            target_path.resolve().relative_to(processed_root).as_posix()
                            if target_path.exists()
                            else file_path.resolve().relative_to(processed_root).as_posix()
                        )
                    except ValueError:
                        final_ref_name = rel_posix

            if final_ref_name != bundle.fatura.arquivo_pdf:
                _set_bundle_filename(bundle, final_ref_name)

            known_hashes[extracted.arquivo_hash] = final_ref_name
            known_fatura_ids[fatura_id] = final_ref_name
            bundles.append(bundle)

            status = bundle.fatura.status_extracao
            if status == "ok":
                ok_count += 1
            else:
                partial_count += 1

            elapsed = round(time.perf_counter() - started, 3)
            logs.append(
                LogProcessamentoRecord(
                    arquivo_pdf=final_ref_name,
                    arquivo_hash=extracted.arquivo_hash,
                    fatura_id=fatura_id,
                    status=status,
                    usou_cache_docling=extracted.usou_cache_docling,
                    qtd_paginas=extracted.qtd_paginas,
                    qtd_tabelas_docling=len(extracted.tables),
                    qtd_itens_fatura=len(bundle.itens_fatura),
                    qtd_leituras=len(bundle.leituras),
                    qtd_creditos_gd=len(bundle.creditos_gd),
                    qtd_historico=len(bundle.historico_consumo),
                    qtd_tributos=len(bundle.tributos),
                    tempo_segundos=elapsed,
                    mensagem_erro=None,
                    processado_em=now_iso,
                )
            )
            cache_note = "cache Docling" if extracted.usou_cache_docling else "Docling"
            missing_note = (
                f" | faltando: {bundle.fatura.campos_faltantes}"
                if bundle.fatura.campos_faltantes
                else ""
            )
            _emit(
                on_event,
                stage="file_done",
                level="info" if status == "ok" else "warning",
                file=final_ref_name,
                index=idx,
                total=total,
                processed=idx,
                status=status,
                ok_count=ok_count,
                partial_count=partial_count,
                duplicate_count=duplicate_count,
                ignored_count=ignored_count,
                error_count=error_count,
                message=(
                    f"[{idx}/{total}] {orig_name} -> {status.upper()} ({cache_note}, "
                    f"{len(extracted.tables)} tabela(s), {len(bundle.itens_fatura)} item(ns), "
                    f"{elapsed:.2f}s){archived_note}{missing_note}"
                ),
            )
        except Exception as exc:
            error_count += 1
            elapsed = round(time.perf_counter() - started, 3)
            file_hash = compute_sha256(file_path) if file_path.exists() else ""
            err_msg = f"{type(exc).__name__}: {exc}"
            logs.append(
                LogProcessamentoRecord(
                    arquivo_pdf=orig_name,
                    arquivo_hash=file_hash,
                    fatura_id=None,
                    status="erro",
                    usou_cache_docling=False,
                    tempo_segundos=elapsed,
                    mensagem_erro=err_msg,
                    processado_em=now_iso,
                )
            )
            _emit(
                on_event,
                stage="file_error",
                level="error",
                file=orig_name,
                index=idx,
                total=total,
                processed=idx,
                ok_count=ok_count,
                partial_count=partial_count,
                duplicate_count=duplicate_count,
                ignored_count=ignored_count,
                error_count=error_count,
                message=f"[{idx}/{total}] ERRO em {orig_name}: {err_msg}",
            )

    # Remove diretórios vazios remanescentes após reorganização (ex.: sem_uc/ antigo)
    if config.archive_processed and config.processed_dir.exists():
        for dirpath in sorted(
            (p for p in config.processed_dir.rglob("*") if p.is_dir()),
            key=lambda p: len(p.parts),
            reverse=True,
        ):
            try:
                if not any(dirpath.iterdir()):
                    dirpath.rmdir()
            except OSError:
                pass

    _emit(
        on_event,
        stage="export",
        level="info",
        total=total,
        processed=total,
        message="Consolidando DataFrames tipados e gravando arquivos Parquet e CSV...",
    )
    dfs = bundles_to_dataframes(bundles, logs)
    manifest = export_tables(dfs, config)

    _emit(
        on_event,
        stage="done",
        level="info" if error_count == 0 else "warning",
        total=total,
        processed=total,
        ok_count=ok_count,
        partial_count=partial_count,
        duplicate_count=duplicate_count,
        ignored_count=ignored_count,
        error_count=error_count,
        table_counts={k: v["linhas"] for k, v in manifest["tabelas"].items()},
        message=(
            f"Execução finalizada: {total} arquivo(s) | OK: {ok_count} | "
            f"Parciais: {partial_count} | Duplicatas: {duplicate_count} | "
            f"Ignorados: {ignored_count} | Erros: {error_count}."
        ),
    )

    return PipelineResult(
        pdf_count=total,
        ok_count=ok_count,
        partial_count=partial_count,
        duplicate_count=duplicate_count,
        ignored_count=ignored_count,
        error_count=error_count,
        manifest=manifest,
        logs=logs,
    )
