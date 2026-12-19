from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv_if_present(dotenv_path: Path | None = None) -> None:
    """Carrega variáveis de um arquivo .env local (sem sobrescrever variáveis já definidas no SO)."""
    path = dotenv_path or Path(".env")
    if not path.is_file():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        return


def parse_password_candidates(raw: str | list[str] | None) -> list[str]:
    """Extrai senhas candidatas (separadas por vírgula, ponto e vírgula ou quebra de linha) e deriva prefixos de CPF/CNPJ."""
    tokens: list[str] = []
    if raw is None:
        env_val = os.getenv("ENEL_PDF_PASSWORDS") or os.getenv("ENEL_PDF_PASSWORD") or ""
        if env_val.strip():
            tokens.extend(re.split(r"[,;\n]+", env_val))
    elif isinstance(raw, str):
        if raw.strip():
            tokens.extend(re.split(r"[,;\n]+", raw))
    else:
        for item in raw:
            if item and item.strip():
                tokens.extend(re.split(r"[,;\n]+", item))

    candidates: list[str] = []
    seen: set[str] = set()

    def _add(pwd: str) -> None:
        if pwd and pwd not in seen:
            seen.add(pwd)
            candidates.append(pwd)

    for tok in tokens:
        cleaned = tok.strip()
        if not cleaned:
            continue
        _add(cleaned)
        # Se o usuário colar CPF/CNPJ formatado (ex.: 123.456.789-00), tenta também só dígitos e prefixos comuns da Enel
        digits = re.sub(r"\D", "", cleaned)
        if digits and digits != cleaned:
            _add(digits)
        if len(digits) in {11, 14}:
            _add(digits[:5])
            _add(digits[:6])
            _add(digits[:4])

    return candidates


@dataclass(slots=True)
class PipelineConfig:
    """Configuração de diretórios e execução do pipeline de extração."""

    input_dir: Path = field(default_factory=lambda: Path("data/input"))
    source_dir: Path | None = None
    processed_dir: Path = field(default_factory=lambda: Path("data/processed"))
    duplicates_dir: Path = field(default_factory=lambda: Path("data/duplicates"))
    intermediate_dir: Path = field(default_factory=lambda: Path("data/intermediate"))
    output_dir: Path = field(default_factory=lambda: Path("data/output"))
    archive_processed: bool = True
    move_source_files: bool = True
    enable_ocr: bool = False
    enable_table_structure: bool = True
    force_docling: bool = False
    device: str = "auto"
    artifacts_path: Path | None = None
    pdf_passwords: list[str] = field(default_factory=list)
    export_csv: bool = True
    export_parquet: bool = True
    recursive: bool = True

    @property
    def csv_dir(self) -> Path:
        return self.output_dir / "csv"

    @property
    def parquet_dir(self) -> Path:
        return self.output_dir / "parquet"

    def ensure_dirs(self) -> None:
        self.input_dir.mkdir(parents=True, exist_ok=True)
        if self.archive_processed:
            self.processed_dir.mkdir(parents=True, exist_ok=True)
            self.duplicates_dir.mkdir(parents=True, exist_ok=True)
        self.intermediate_dir.mkdir(parents=True, exist_ok=True)
        if self.export_csv:
            self.csv_dir.mkdir(parents=True, exist_ok=True)
        if self.export_parquet:
            self.parquet_dir.mkdir(parents=True, exist_ok=True)
