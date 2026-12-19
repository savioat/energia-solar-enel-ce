from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.models import (
    LogProcessamentoRecord,
    ParsedInvoiceBundle,
    TABLE_SCHEMAS,
)


def build_typed_dataframe(table_name: str, rows: list[dict[str, Any]]) -> pd.DataFrame:
    schema = TABLE_SCHEMAS[table_name]
    columns = [col for col, _ in schema]

    if rows:
        df = pd.DataFrame(rows)
        for col in columns:
            if col not in df.columns:
                df[col] = None
        df = df[columns]
    else:
        df = pd.DataFrame({col: pd.Series(dtype=dtype) for col, dtype in schema})
        return df

    for col, dtype in schema:
        if dtype == "float64":
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
        elif dtype == "Int64":
            df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")
        elif dtype == "boolean":
            df[col] = df[col].astype("boolean")
        else:
            df[col] = df[col].astype("string")

    return df


import re
from collections import Counter


def _is_boleto_short_address(addr: str) -> bool:
    """Identifica endereços abreviados de boleto (terminam em CEP numérico sem bairro/UF CE)."""
    return bool(re.search(r"\b\d{5}-\d{3}$", addr.strip())) and " CE" not in addr.upper()


def sanitize_address_text(addr: str | None) -> str | None:
    """Padroniza o texto do endereço removendo ruídos de cabeçalho, CEP solto e duplicações."""
    if not addr:
        return None
    cleaned = str(addr).strip()
    if not cleaned:
        return None
    cleaned = re.sub(
        r"\b(?:UNIDADE\s+CONSUMIDORA|INSTALA[CÇ][AÃ]O|CLASSIFICA[CÇ][AÃ]O)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\bCEP\s*:?\s*\d{5}-?\d{3}\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(\d{3,6})\s+\1\b", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;-").upper()
    cleaned = re.sub(r"^RU\s+", "RUA ", cleaned)
    cleaned = re.sub(r"^AV\.?\s+", "AVENIDA ", cleaned)
    return cleaned or None


def _canonicalize_addresses_per_uc(fatura_rows: list[dict[str, Any]]) -> None:
    """Padroniza todos os endereços e garante exatamente um endereço canônico por UC em toda carga."""
    addrs_by_uc: dict[str, list[str]] = {}
    for row in fatura_rows:
        cleaned = sanitize_address_text(row.get("endereco"))
        row["endereco"] = cleaned
        uc = str(row.get("uc") or "").strip()
        if uc and cleaned:
            addrs_by_uc.setdefault(uc, []).append(cleaned)

    canonical_by_uc: dict[str, str] = {}
    for uc, addrs in addrs_by_uc.items():
        # Descarta endereços curtos de boleto quando houver endereço completo de instalação
        full_addrs = [a for a in addrs if not _is_boleto_short_address(a)]
        pool = full_addrs if full_addrs else addrs
        counts = Counter(pool)
        # Escolhe o mais completo e frequente (prioriza presença de UF "CE", maior frequência e maior detalhe)
        best = max(
            counts.keys(),
            key=lambda a: (
                1 if " CE" in a.upper() else 0,
                counts[a],
                len(a),
            ),
        )
        canonical_by_uc[uc] = best

    for row in fatura_rows:
        uc = str(row.get("uc") or "").strip()
        if uc and uc in canonical_by_uc:
            row["endereco"] = canonical_by_uc[uc]


def bundles_to_dataframes(
    bundles: list[ParsedInvoiceBundle],
    logs: list[LogProcessamentoRecord],
) -> dict[str, pd.DataFrame]:
    raw_tables: dict[str, list[dict[str, Any]]] = {
        "faturas": [],
        "itens_fatura": [],
        "leituras": [],
        "creditos_gd": [],
        "historico_consumo": [],
        "tributos": [],
        "tabelas_brutas": [],
        "log_processamento": [log.to_dict() for log in logs],
    }

    # Deduplica faturas pelo fatura_id mantendo a última ocorrência
    dedup_bundles: dict[str, ParsedInvoiceBundle] = {}
    for bundle in bundles:
        dedup_bundles[bundle.fatura.fatura_id] = bundle

    for bundle in dedup_bundles.values():
        raw_tables["faturas"].append(bundle.fatura.to_dict())
        raw_tables["itens_fatura"].extend(item.to_dict() for item in bundle.itens_fatura)
        raw_tables["leituras"].extend(lt.to_dict() for lt in bundle.leituras)
        raw_tables["creditos_gd"].extend(gd.to_dict() for gd in bundle.creditos_gd)
        raw_tables["historico_consumo"].extend(h.to_dict() for h in bundle.historico_consumo)
        raw_tables["tributos"].extend(t.to_dict() for t in bundle.tributos)
        raw_tables["tabelas_brutas"].extend(c.to_dict() for c in bundle.tabelas_brutas)

    _canonicalize_addresses_per_uc(raw_tables["faturas"])

    dfs = {name: build_typed_dataframe(name, rows) for name, rows in raw_tables.items()}

    # Ordenação determinística para consumo em dashboards
    if not dfs["faturas"].empty:
        dfs["faturas"] = dfs["faturas"].sort_values(
            by=["uc", "referencia", "arquivo_pdf"], na_position="last"
        ).reset_index(drop=True)
    if not dfs["itens_fatura"].empty:
        dfs["itens_fatura"] = dfs["itens_fatura"].sort_values(
            by=["fatura_id", "ordem"], na_position="last"
        ).reset_index(drop=True)
    if not dfs["historico_consumo"].empty:
        dfs["historico_consumo"] = dfs["historico_consumo"].sort_values(
            by=["uc", "mes_referencia", "referencia_fatura"], na_position="last"
        ).reset_index(drop=True)

    return dfs


def export_tables(
    dfs: dict[str, pd.DataFrame],
    config: PipelineConfig,
) -> dict[str, dict[str, Any]]:
    config.ensure_dirs()
    manifest: dict[str, Any] = {
        "gerado_em": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "formatos": {
            "parquet": config.export_parquet,
            "csv": config.export_csv,
        },
        "tabelas": {},
    }

    for name, df in dfs.items():
        table_info: dict[str, Any] = {
            "linhas": int(len(df)),
            "colunas": [{"nome": col, "tipo": dtype} for col, dtype in TABLE_SCHEMAS[name]],
            "arquivos": {},
        }

        if config.export_parquet:
            parquet_path = config.parquet_dir / f"{name}.parquet"
            df.to_parquet(parquet_path, engine="pyarrow", index=False)
            table_info["arquivos"]["parquet"] = str(parquet_path)

        if config.export_csv:
            csv_path = config.csv_dir / f"{name}.csv"
            df.to_csv(csv_path, index=False, encoding="utf-8")
            table_info["arquivos"]["csv"] = str(csv_path)

        manifest["tabelas"][name] = table_info

    manifest_path = config.output_dir / "schema_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest
