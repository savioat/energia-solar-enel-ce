import shutil
from pathlib import Path

import pandas as pd

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.pipeline import run_pipeline


def test_end_to_end_docling_pipeline_to_parquet_and_csv(tmp_path: Path, synthetic_enel_pdf):
    input_dir = tmp_path / "input"
    processed_dir = tmp_path / "processed"
    duplicates_dir = tmp_path / "duplicates"
    intermediate_dir = tmp_path / "intermediate"
    output_dir = tmp_path / "output"
    input_dir.mkdir()

    pdf_path = synthetic_enel_pdf(input_dir / "enel_ce_2025_09.pdf")

    config = PipelineConfig(
        input_dir=input_dir,
        processed_dir=processed_dir,
        duplicates_dir=duplicates_dir,
        intermediate_dir=intermediate_dir,
        output_dir=output_dir,
        enable_ocr=False,
        enable_table_structure=True,
    )

    # 1ª execução: converte com Docling real e organiza em uc/ano/mes/enel_uc_yyyymm.pdf
    original_bytes = pdf_path.read_bytes()
    result1 = run_pipeline(config)
    assert result1.pdf_count == 1
    assert result1.error_count == 0
    assert result1.ok_count == 1
    assert result1.duplicate_count == 0
    assert result1.logs[0].usou_cache_docling is False

    archived_pdf = processed_dir / "20987654" / "2025" / "09" / "enel_20987654_202509.pdf"
    assert archived_pdf.exists()
    assert archived_pdf.read_bytes() == original_bytes  # PDF intacto, sem tratamento
    assert not pdf_path.exists()

    # Verifica Parquet e CSV gerados para todas as tabelas
    expected_tables = [
        "faturas",
        "itens_fatura",
        "leituras",
        "creditos_gd",
        "historico_consumo",
        "tributos",
        "tabelas_brutas",
        "log_processamento",
    ]
    for name in expected_tables:
        parquet_file = output_dir / "parquet" / f"{name}.parquet"
        csv_file = output_dir / "csv" / f"{name}.csv"
        assert parquet_file.exists(), f"Faltou {parquet_file}"
        assert csv_file.exists(), f"Faltou {csv_file}"

    df_faturas = pd.read_parquet(output_dir / "parquet" / "faturas.parquet")
    assert len(df_faturas) == 1
    row = df_faturas.iloc[0]
    assert row["uc"] == "20987654"
    assert row["arquivo_pdf"] == "20987654/2025/09/enel_20987654_202509.pdf"
    assert row["referencia"] == "2025-09"
    assert row["data_vencimento"] == "2025-10-20"
    assert abs(float(row["valor_total"]) - 98.50) < 0.01
    assert abs(float(row["desconto_solar_rs"]) - 331.50) < 0.01
    assert abs(float(row["consumo_kwh"]) - 480.0) < 0.01
    assert abs(float(row["energia_injetada_kwh"]) - 520.0) < 0.01
    assert abs(float(row["energia_compensada_kwh"]) - 390.0) < 0.01
    assert abs(float(row["saldo_creditos_kwh"]) - 330.0) < 0.01

    df_itens = pd.read_parquet(output_dir / "parquet" / "itens_fatura.parquet")
    assert len(df_itens) == 4
    assert "energia_injetada_gd" in set(df_itens["categoria"])

    # 2ª execução: aponta source_dir externo com arquivo não-PDF + duplicata com nome diferente
    external_dir = tmp_path / "pasta_antiga" / "subpasta"
    external_dir.mkdir(parents=True)
    non_pdf = external_dir / "anotacoes.txt"
    non_pdf.write_text("nao e uma fatura", encoding="utf-8")
    dup_copy = external_dir / "fatura_antiga_renomeada.pdf"
    shutil.copyfile(archived_pdf, dup_copy)

    config.source_dir = tmp_path / "pasta_antiga"
    result2 = run_pipeline(config)
    assert result2.error_count == 0
    assert result2.ok_count == 1
    assert result2.duplicate_count == 1
    assert result2.ignored_count == 1
    assert result2.logs[0].usou_cache_docling is True
    assert non_pdf.exists()  # arquivo não-PDF permanece intacto na origem
    assert not dup_copy.exists()
    assert (duplicates_dir / "fatura_antiga_renomeada.pdf").exists()
    assert len(pd.read_parquet(output_dir / "parquet" / "faturas.parquet")) == 1
