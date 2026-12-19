from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd


class PDFPasswordError(RuntimeError):
    """Erro lançado quando um PDF está protegido por senha e nenhuma senha candidata funcionou."""


@dataclass(slots=True)
class TextSpan:
    page: int | None
    l: float
    t: float
    r: float
    b: float
    text: str

    @property
    def y_center(self) -> float:
        return (self.t + self.b) / 2.0


@dataclass(slots=True)
class ExtractedTable:
    index: int
    page: int | None
    headers: list[str]
    rows: list[list[str]]
    dataframe: pd.DataFrame


@dataclass(slots=True)
class ExtractedDoclingDocument:
    pdf_path: Path
    arquivo_pdf: str
    arquivo_hash: str
    usou_cache_docling: bool
    qtd_paginas: int | None
    markdown: str
    plain_text: str
    tables: list[ExtractedTable]
    json_cache_path: Path
    md_cache_path: Path
    text_spans: list[TextSpan] = field(default_factory=list)


def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _flatten_columns(df: pd.DataFrame) -> list[str]:
    headers: list[str] = []
    for col in df.columns:
        if isinstance(col, tuple):
            parts = [str(p).strip() for p in col if str(p).strip() and str(p).strip().lower() != "nan"]
            headers.append(" | ".join(parts))
        else:
            headers.append(str(col).strip())
    return headers


def _extract_tables_from_doc(doc: Any) -> list[ExtractedTable]:
    extracted: list[ExtractedTable] = []
    for idx, table in enumerate(getattr(doc, "tables", []) or []):
        page_no: int | None = None
        prov = getattr(table, "prov", None)
        if prov and len(prov) > 0:
            page_no = getattr(prov[0], "page_no", None)

        df = table.export_to_dataframe(doc=doc)
        headers = _flatten_columns(df)
        rows: list[list[str]] = []
        for row_idx in range(len(df)):
            row_vals = []
            for col_idx in range(len(headers)):
                val = df.iloc[row_idx, col_idx]
                row_vals.append("" if pd.isna(val) else str(val).strip())
            rows.append(row_vals)

        # Quando o Docling não identifica header explícito (colunas 0, 1, 2...),
        # promove a primeira linha textual para cabeçalho se houver linhas de dados abaixo.
        if (
            headers
            and all(h.isdigit() for h in headers)
            and len(rows) >= 2
            and any(rows[0])
            and not any(c.replace(".", "").replace(",", "").replace("-", "").isdigit() for c in rows[0] if c)
        ):
            headers = rows[0]
            rows = rows[1:]

        extracted.append(
            ExtractedTable(
                index=idx,
                page=page_no,
                headers=headers,
                rows=rows,
                dataframe=df,
            )
        )
    return extracted


def _extract_plain_text_from_doc(doc: Any, markdown: str) -> str:
    lines: list[str] = []
    for item in getattr(doc, "texts", []) or []:
        text = getattr(item, "text", None)
        if text:
            cleaned = str(text).strip()
            if cleaned:
                lines.append(cleaned)
    return "\n".join(lines) if lines else markdown


def _extract_text_spans_from_doc(doc: Any) -> list[TextSpan]:
    spans: list[TextSpan] = []
    for item in getattr(doc, "texts", []) or []:
        text = getattr(item, "text", None)
        if not text or not str(text).strip():
            continue
        prov = getattr(item, "prov", None)
        if not prov or len(prov) == 0:
            continue
        p0 = prov[0]
        bbox = getattr(p0, "bbox", None)
        if bbox is None:
            continue
        spans.append(
            TextSpan(
                page=getattr(p0, "page_no", None),
                l=float(getattr(bbox, "l", 0.0)),
                t=float(getattr(bbox, "t", 0.0)),
                r=float(getattr(bbox, "r", 0.0)),
                b=float(getattr(bbox, "b", 0.0)),
                text=str(text).strip(),
            )
        )
    return spans


def _probe_pdf_password(pdf_path: Path, candidates: list[str]) -> tuple[bool, str | None]:
    """Verifica com pypdfium2 se o PDF exige senha e encontra a primeira senha candidata válida.

    Retorna `(esta_criptografado, senha_valida)`.
    """
    import pypdfium2

    try:
        pdf = pypdfium2.PdfDocument(str(pdf_path))
        pdf.close()
        return False, None
    except Exception as exc:
        msg = str(exc).lower()
        if "password" not in msg and "incorrect" not in msg and "encrypt" not in msg:
            # Deixa o Docling lidar com outros tipos de erro de arquivo
            return False, None

    for pwd in candidates:
        try:
            pdf = pypdfium2.PdfDocument(str(pdf_path), password=pwd)
            pdf.close()
            return True, pwd
        except Exception:
            continue

    if not candidates:
        raise PDFPasswordError(
            f"{pdf_path.name} está protegido por senha. Informe a senha dos PDFs "
            "(na Enel CE costuma ser os primeiros dígitos do CPF/CNPJ) e execute novamente."
        )
    raise PDFPasswordError(
        f"Nenhuma das senhas informadas abriu {pdf_path.name}. Verifique a senha e tente novamente."
    )


class DoclingPDFReader:
    """Leitor de PDFs baseado na biblioteca Python `docling` com cache intermediário e suporte a senha."""

    def __init__(
        self,
        intermediate_dir: Path,
        *,
        enable_ocr: bool = False,
        enable_table_structure: bool = True,
        force_docling: bool = False,
        device: str = "auto",
        artifacts_path: Path | None = None,
        pdf_passwords: list[str] | None = None,
    ) -> None:
        self.intermediate_dir = intermediate_dir
        self.enable_ocr = enable_ocr
        self.enable_table_structure = enable_table_structure
        self.force_docling = force_docling
        self.device = device
        self.artifacts_path = artifacts_path
        self.pdf_passwords = list(pdf_passwords or [])
        self._converters: dict[str | None, Any] = {}

    def _resolve_artifacts_path(self) -> Path | None:
        if self.artifacts_path is not None:
            return self.artifacts_path
        env_dir = (os.getenv("DOCLING_ARTIFACTS_PATH") or os.getenv("ENEL_DOCLING_MODELS_DIR") or "").strip()
        if env_dir:
            env_path = Path(env_dir).expanduser()
            if env_path.is_dir() and any(env_path.iterdir()):
                return env_path
        default_cache = Path.home() / ".cache" / "docling" / "models"
        if default_cache.is_dir() and any(default_cache.iterdir()):
            return default_cache
        return None

    def _resolve_accelerator_device(self) -> Any:
        from docling.datamodel.accelerator_options import AcceleratorDevice

        requested = (self.device or "auto").strip().lower()
        if requested == "cpu":
            return AcceleratorDevice.CPU
        if requested == "cuda":
            return AcceleratorDevice.CUDA
        if requested == "mps":
            return AcceleratorDevice.MPS

        # Modo "auto": verifica se CUDA está disponível e tem kernel compatível com a GPU local
        try:
            import torch

            if torch.cuda.is_available():
                major, minor = torch.cuda.get_device_capability(0)
                arch = f"sm_{major}{minor}"
                supported = set(torch.cuda.get_arch_list() or [])
                if not supported or arch in supported:
                    return AcceleratorDevice.CUDA
        except Exception:
            pass
        return AcceleratorDevice.CPU

    def _get_converter(self, password: str | None = None) -> Any:
        if password not in self._converters:
            from docling.datamodel.accelerator_options import AcceleratorOptions
            from docling.datamodel.backend_options import PdfBackendOptions
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
            from pydantic import SecretStr

            artifacts = self._resolve_artifacts_path()
            accel_device = self._resolve_accelerator_device()
            pipeline_options = PdfPipelineOptions(
                do_ocr=self.enable_ocr,
                do_table_structure=self.enable_table_structure,
                artifacts_path=artifacts,
                accelerator_options=AcceleratorOptions(device=accel_device),
            )
            backend_options = (
                PdfBackendOptions(password=SecretStr(password))
                if password is not None
                else PdfBackendOptions()
            )
            self._converters[password] = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(
                        pipeline_options=pipeline_options,
                        backend_options=backend_options,
                    )
                }
            )
        return self._converters[password]

    def _convert_pdf(self, pdf_path: Path) -> Any:
        encrypted, working_password = _probe_pdf_password(pdf_path, self.pdf_passwords)
        converter = self._get_converter(password=working_password)
        try:
            result = converter.convert(str(pdf_path))
            return result.document
        except Exception:
            if not encrypted or working_password is None:
                raise
            # Fallback: se o docling-parse não aceitar a cifra específica do PDF mesmo com senha correta,
            # gera cópia temporária descriptografada via pypdfium2 apenas durante a conversão.
            import pypdfium2

            with tempfile.TemporaryDirectory(prefix="enel_dec_", ignore_cleanup_errors=True) as tmp_dir:
                decrypted_path = Path(tmp_dir) / pdf_path.name
                pdf = pypdfium2.PdfDocument(str(pdf_path), password=working_password)
                try:
                    pdf.save(str(decrypted_path))
                finally:
                    pdf.close()
                plain_converter = self._get_converter(password=None)
                result = plain_converter.convert(str(decrypted_path))
                return result.document

    def _find_cached_pair(self, pdf_path: Path, hash_short: str) -> tuple[Path, Path]:
        preferred_stem = f"{pdf_path.stem}__{hash_short}"
        preferred_json = self.intermediate_dir / f"{preferred_stem}.docling.json"
        preferred_md = self.intermediate_dir / f"{preferred_stem}.md"
        if preferred_json.exists():
            return preferred_json, preferred_md
        # Reaproveita o cache pelo hash SHA-256 mesmo depois que o PDF foi renomeado/arquivado
        for existing_json in sorted(self.intermediate_dir.glob(f"*__{hash_short}.docling.json")):
            existing_md = existing_json.with_name(existing_json.name.replace(".docling.json", ".md"))
            return existing_json, existing_md
        return preferred_json, preferred_md

    def read(self, pdf_path: Path) -> ExtractedDoclingDocument:
        self.intermediate_dir.mkdir(parents=True, exist_ok=True)
        arquivo_hash = compute_sha256(pdf_path)
        json_cache_path, md_cache_path = self._find_cached_pair(pdf_path, arquivo_hash[:12])

        usou_cache = False
        if not self.force_docling and json_cache_path.exists():
            from docling_core.types.doc import DoclingDocument

            payload = json.loads(json_cache_path.read_text(encoding="utf-8"))
            doc = DoclingDocument.model_validate(payload)
            usou_cache = True
            markdown = (
                md_cache_path.read_text(encoding="utf-8")
                if md_cache_path.exists()
                else doc.export_to_markdown()
            )
        else:
            doc = self._convert_pdf(pdf_path)
            markdown = doc.export_to_markdown()
            json_cache_path.write_text(
                json.dumps(doc.export_to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            md_cache_path.write_text(markdown, encoding="utf-8")

        pages = getattr(doc, "pages", None)
        qtd_paginas = len(pages) if pages is not None else None
        tables = _extract_tables_from_doc(doc)
        plain_text = _extract_plain_text_from_doc(doc, markdown)
        text_spans = _extract_text_spans_from_doc(doc)

        return ExtractedDoclingDocument(
            pdf_path=pdf_path,
            arquivo_pdf=pdf_path.name,
            arquivo_hash=arquivo_hash,
            usou_cache_docling=usou_cache,
            qtd_paginas=qtd_paginas,
            markdown=markdown,
            plain_text=plain_text,
            tables=tables,
            json_cache_path=json_cache_path,
            md_cache_path=md_cache_path,
            text_spans=text_spans,
        )
