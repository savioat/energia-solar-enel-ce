from pathlib import Path

import pandas as pd

from enel_ce_solar.docling_reader import ExtractedDoclingDocument, ExtractedTable, TextSpan
from enel_ce_solar.parsers.enel_ce import parse_enel_ce_document


def _make_table(index: int, headers: list[str], rows: list[list[str]], page: int = 1) -> ExtractedTable:
    df = pd.DataFrame(rows, columns=headers)
    return ExtractedTable(index=index, page=page, headers=headers, rows=rows, dataframe=df)


def test_parse_enel_ce_document_complete_solar_bill():
    tables = [
        _make_table(
            0,
            ["Nº do Cliente", "Referência", "Vencimento", "Total a Pagar"],
            [["10458923", "08/2025", "18/09/2025", "R$ 112,45"]],
        ),
        _make_table(
            1,
            ["Itens de Fatura", "Unid.", "Quant.", "Tarifa (R$)", "Valor (R$)", "Base ICMS", "Aliq. %", "ICMS (R$)"],
            [
                ["Consumo Ativo TUSD", "kWh", "520", "0,51234", "266,42", "266,42", "20,00", "53,28"],
                ["Consumo Ativo TE", "kWh", "520", "0,34110", "177,37", "177,37", "20,00", "35,47"],
                ["Energia Ativa Injetada SCEE", "kWh", "420", "0,85344", "-358,44", "0,00", "0,00", "0,00"],
                ["Parcela Fio B GD", "kWh", "420", "0,03100", "13,02", "13,02", "20,00", "2,60"],
                ["CIP Iluminação Pública", "UN", "1", "14,08", "14,08", "0,00", "0,00", "0,00"],
            ],
        ),
        _make_table(
            2,
            ["Medidor", "Grandeza", "Leitura Anterior", "Leitura Atual", "Const.", "Medido kWh", "Faturado kWh"],
            [
                ["ENEL-99812", "Energia Ativa", "12.400", "12.920", "1", "520", "520"],
                ["ENEL-99812", "Energia Injetada", "8.100", "8.680", "1", "580", "580"],
            ],
        ),
        _make_table(
            3,
            ["UC", "Papel", "Energia Injetada", "Energia Compensada", "Saldo Anterior", "Saldo Atual", "A Expirar 30 dias"],
            [["10458923", "Geradora", "580", "420", "640", "800", "0"]],
        ),
        _make_table(
            4,
            ["Mês/Ano", "Consumo kWh", "Dias", "Média kWh/dia"],
            [
                ["AGO/2025", "520", "31", "16,77"],
                ["JUL/2025", "490", "30", "16,33"],
                ["JUN/2025", "465", "30", "15,50"],
            ],
        ),
        _make_table(
            5,
            ["Tributo", "Base de Cálculo", "Alíquota (%)", "Valor (R$)"],
            [
                ["ICMS", "456,81", "20,00", "91,35"],
                ["PIS", "112,45", "0,95", "1,07"],
                ["COFINS", "112,45", "4,40", "4,95"],
            ],
        ),
    ]

    plain_text = (
        "ENEL DISTRIBUICAO CEARA\n"
        "Titular: MARIA DA SILVA SOLAR\n"
        "CPF/CNPJ: 123.456.789-00\n"
        "Endereco: RUA EXEMPLO, 100 - FORTALEZA/CE\n"
        "Classe: RESIDENCIAL | TRIFASICO | CONVENCIONAL\n"
        "Data de Emissao: 03/09/2025\n"
        "Leitura Anterior: 02/08/2025 | Leitura Atual: 02/09/2025 | Proxima Leitura: 02/10/2025\n"
        "Dias Faturados: 31\n"
        "Bandeira Tarifaria: Verde\n"
        "Nota Fiscal: 000458912 Serie: 1\n"
    )

    doc = ExtractedDoclingDocument(
        pdf_path=Path("fatura_2025_08.pdf"),
        arquivo_pdf="fatura_2025_08.pdf",
        arquivo_hash="abc123def4567890",
        usou_cache_docling=False,
        qtd_paginas=2,
        markdown=plain_text,
        plain_text=plain_text,
        tables=tables,
        json_cache_path=Path("cache.json"),
        md_cache_path=Path("cache.md"),
    )

    bundle = parse_enel_ce_document(doc)
    f = bundle.fatura

    assert f.fatura_id == "10458923_2025-08"
    assert f.uc == "10458923"
    assert f.referencia == "2025-08"
    assert f.data_vencimento == "2025-09-18"
    assert f.data_emissao == "2025-09-03"
    assert f.dias_faturamento == 31
    assert f.valor_total == 112.45
    assert f.desconto_solar_rs == 358.44
    assert f.valor_sem_solar_estimado_rs == 470.89
    assert f.consumo_kwh == 520.0
    assert f.energia_injetada_kwh == 580.0
    assert f.energia_compensada_kwh == 420.0
    assert f.saldo_creditos_kwh == 800.0
    assert f.creditos_a_expirar_kwh == 0.0
    assert f.tipo_fornecimento == "TRIFASICO"
    assert f.bandeira_tarifaria == "Verde"
    assert f.status_extracao == "ok"
    assert f.campos_faltantes == ""

    assert len(bundle.itens_fatura) == 5
    assert bundle.itens_fatura[2].categoria == "energia_injetada_gd"
    assert bundle.itens_fatura[3].categoria == "fio_b"
    assert bundle.itens_fatura[4].categoria == "iluminacao_publica"
    assert len(bundle.leituras) == 2
    assert len(bundle.creditos_gd) == 1
    assert len(bundle.historico_consumo) == 3
    assert len(bundle.tributos) == 3


def test_parse_enel_ce_2023_2024_nf3e_header_spans_and_address_normalization():
    tables = [
        _make_table(
            0,
            ["11/2023", "05/12/2023", "R$ 148,15"],
            [],
        ),
        _make_table(
            1,
            ["Itens de Fatura", "Unid.", "Quant.", "Tarifa (R$)", "Valor (R$)"],
            [
                ["Consumo Ativo TUSD", "kWh", "251", "0,50000", "125,50"],
                ["Consumo Ativo TE", "kWh", "251", "0,40000", "100,40"],
                ["Energia Atv Inj SCEE", "kWh", "221", "-0,45000", "-99,45"],
                ["CIP Iluminação Pública", "UN", "1", "21,70", "21,70"],
            ],
        ),
    ]
    spans = [
        TextSpan(page=1, l=216.5, t=720.3, r=250.0, b=712.0, text="9876543"),
        TextSpan(page=1, l=47.7, t=739.5, r=180.0, b=733.0, text="CLIENTE EXEMPLO TESTE"),
        TextSpan(page=1, l=47.7, t=732.4, r=185.0, b=726.0, text="AV CENTRAL 02450 02450 AP 101"),
        TextSpan(page=1, l=47.7, t=725.3, r=185.0, b=719.0, text="CENTRO FORTALEZA CE"),
        TextSpan(page=1, l=318.0, t=755.0, r=360.0, b=748.0, text="14/10/2023"),
        TextSpan(page=1, l=380.0, t=755.0, r=420.0, b=748.0, text="16/11/2023"),
        TextSpan(page=1, l=430.0, t=755.0, r=445.0, b=748.0, text="33"),
        TextSpan(page=1, l=460.0, t=755.0, r=500.0, b=748.0, text="14/12/2023"),
    ]
    plain_text = (
        "DOCUMENTO AUXILIAR DA NOTA FISCAL DE ENERGIA ELETRICA ELETRONICA\n"
        "PAGADOR: CLIENTE EXEMPLO TESTE\n"
        "AV BOLETO CURTO 00100 60110-000\n"
        "Valor do Documento R$ 148,15\n"
    )
    doc = ExtractedDoclingDocument(
        pdf_path=Path("fatura_2023_11.pdf"),
        arquivo_pdf="fatura_2023_11.pdf",
        arquivo_hash="ff11223344556677",
        usou_cache_docling=False,
        qtd_paginas=1,
        markdown=plain_text,
        plain_text=plain_text,
        tables=tables,
        text_spans=spans,
        json_cache_path=Path("cache.json"),
        md_cache_path=Path("cache.md"),
    )

    bundle = parse_enel_ce_document(doc)
    f = bundle.fatura
    assert f.uc == "9876543"
    assert f.referencia == "2023-11"
    assert f.data_vencimento == "2023-12-05"
    assert f.valor_total == 148.15
    assert f.dias_faturamento == 33
    assert f.endereco == "AV CENTRAL 02450 AP 101 CENTRO FORTALEZA CE"
    assert f.status_extracao == "ok"


def test_parse_enel_ce_generator_separates_own_compensation_from_pool_used():
    tables = [
        _make_table(
            0,
            ["Nº do Cliente", "Referência", "Vencimento", "Total a Pagar"],
            [["1654796", "11/2026", "10/12/2026", "R$ 65,58"]],
        ),
        _make_table(
            1,
            ["Itens de Fatura", "Unid.", "Quant.", "Tarifa (R$)", "Valor (R$)"],
            [
                ["Energia Consumida Faturada TE", "kWh", "30", "0,27367", "8,21"],
                ["Energia Ativa Fornecida TE", "kWh", "217", "0,27378", "59,41"],
                ["Energia Atv Inj TE mUC 11/2026 mPT GD1", "kWh", "217", "-0,27378", "-59,41"],
                ["Energia Atv Inj TUSD mUC 11/2026 mPT GD1", "kWh", "217", "-0,50184", "-108,90"],
                ["Energia Ativa Fornecida TUSD", "kWh", "217", "0,62728", "136,12"],
                ["Energia Consumida Faturada TUSD", "kWh", "30", "0,62700", "18,81"],
                ["CIP ILUM PUB", "UN", "1", "38,56", "38,56"],
            ],
        ),
    ]
    plain_text = (
        "ENEL CE\n"
        "Energia Injetada HFP no mes: 1.385.00 kWh. "
        "Saldo utilizado no mes: 1.326.60 kWh. "
        "Saldo atualizado: 5.428.68 kWh. "
        "Creditos a Expirar no proximo mes: 0 kWh.\n"
    )
    doc = ExtractedDoclingDocument(
        pdf_path=Path("gen_2026_11.pdf"),
        arquivo_pdf="gen_2026_11.pdf",
        arquivo_hash="aa99887766554433",
        usou_cache_docling=False,
        qtd_paginas=1,
        markdown=plain_text,
        plain_text=plain_text,
        tables=tables,
        json_cache_path=Path("cache.json"),
        md_cache_path=Path("cache.md"),
    )

    bundle = parse_enel_ce_document(doc)
    f = bundle.fatura
    assert f.consumo_kwh == 247.0
    assert f.energia_injetada_kwh == 1385.0
    # Compensação própria da geradora = 217 kWh (não 1326.60 kWh do pool total!)
    assert f.energia_compensada_kwh == 217.0
    assert f.saldo_creditos_kwh == 5428.68
    assert f.creditos_a_expirar_kwh == 0.0
    assert len(bundle.creditos_gd) == 1
    assert bundle.creditos_gd[0].saldo_anterior_kwh == 5370.28


def test_parse_enel_ce_2026_01_pair_uc_and_strips_unidade_consumidora_from_address():
    spans = [
        TextSpan(page=1, l=44.3, t=738.0, r=150.0, b=733.0, text="TITULAR EXEMPLO"),
        TextSpan(page=1, l=44.3, t=732.2, r=160.0, b=727.0, text="Avenida VIS DO RIO BRANCO 02450 02450"),
        TextSpan(page=1, l=44.3, t=726.5, r=160.0, b=721.0, text="JOAQUIM TAVORA FORTALEZA CE"),
        TextSpan(page=1, l=186.4, t=726.8, r=250.0, b=721.0, text="UNIDADE CONSUMIDORA"),
        TextSpan(page=1, l=74.5, t=663.2, r=150.0, b=656.0, text="174419 / 57157544"),
        TextSpan(page=1, l=219.5, t=722.8, r=250.0, b=716.0, text="01/2026"),
        TextSpan(page=1, l=213.0, t=693.5, r=255.0, b=687.0, text="10/02/2026"),
        TextSpan(page=1, l=207.4, t=663.6, r=255.0, b=656.0, text="R$ 234,59"),
    ]
    tables = [
        _make_table(
            0,
            ["Itens de Fatura", "Unid.", "Quant.", "Tarifa (R$)", "Valor (R$)"],
            [["Consumo Ativo TE", "kWh", "380", "0,61734", "234,59"]],
        )
    ]
    doc = ExtractedDoclingDocument(
        pdf_path=Path("fatura_2026_01.pdf"),
        arquivo_pdf="fatura_2026_01.pdf",
        arquivo_hash="cc11223344556677",
        usou_cache_docling=False,
        qtd_paginas=1,
        markdown="DOCUMENTO AUXILIAR DA NOTA FISCAL DE ENERGIA ELETRICA ELETRONICA",
        plain_text="DOCUMENTO AUXILIAR DA NOTA FISCAL DE ENERGIA ELETRICA ELETRONICA",
        tables=tables,
        text_spans=spans,
        json_cache_path=Path("cache.json"),
        md_cache_path=Path("cache.md"),
    )

    bundle = parse_enel_ce_document(doc)
    f = bundle.fatura
    assert f.uc == "174419"
    assert f.referencia == "2026-01"
    assert f.data_vencimento == "2026-02-10"
    assert f.valor_total == 234.59
    assert "UNIDADE CONSUMIDORA" not in (f.endereco or "")
    assert f.endereco == "AVENIDA VIS DO RIO BRANCO 02450 JOAQUIM TAVORA FORTALEZA CE"
    assert f.status_extracao == "ok"
    assert len(bundle.tabelas_brutas) > 0


def test_parse_enel_ce_document_fused_composite_table():
    """Garante que tabelas fundidas pelo Docling (com subcabeçalhos internos) sejam separadas."""
    composite = _make_table(
        0,
        ["do Cliente - N 20987654", "Referencia - 09/2025", "Vencimento - 20/10/2025", "Total a Pagar - R$ 98,50", "", ""],
        [
            ["Itens de Fatura", "Unid.", "Quant.", "Tarifa (R$)", "Valor (R$)", "ICMS (R$)"],
            ["Consumo Ativo", "kWh", "480", "0,85000", "408,00", "81,60"],
            ["Energia Ativa Injetada SCEE", "kWh", "390", "0,85000", "-331,50", "0,00"],
            ["Medidor", "Grandeza", "Leitura Anterior", "Leitura Atual", "Const.", "Medido kWh"],
            ["MED-5541", "Energia Ativa", "10.000", "10.480", "1", "480"],
            ["MED-5541", "Energia Injetada", "5.000", "5.520", "1", "520"],
            ["Mes/Ano", "Consumo kWh", "Dias", "Media", "", ""],
            ["SET/2025", "480", "30", "16,00", "", ""],
            ["AGO/2025", "510", "31", "16,45", "", ""],
        ],
    )
    doc = ExtractedDoclingDocument(
        pdf_path=Path("fatura_composta.pdf"),
        arquivo_pdf="fatura_composta.pdf",
        arquivo_hash="fedcba9876543210",
        usou_cache_docling=False,
        qtd_paginas=1,
        markdown="ENEL CE",
        plain_text="ENEL CE",
        tables=[composite],
        json_cache_path=Path("c.json"),
        md_cache_path=Path("c.md"),
    )

    bundle = parse_enel_ce_document(doc)
    f = bundle.fatura
    assert f.uc == "20987654"
    assert f.referencia == "2025-09"
    assert f.data_vencimento == "2025-10-20"
    assert f.valor_total == 98.50
    assert f.desconto_solar_rs == 331.50
    assert f.consumo_kwh == 480.0
    assert f.energia_injetada_kwh == 520.0
    assert f.status_extracao == "ok"
    assert len(bundle.itens_fatura) == 2
    assert len(bundle.leituras) == 2
    assert len(bundle.historico_consumo) == 2


def test_parse_enel_ce_nf3e_geometric_layout_anonymized():
    """Valida o extrator geométrico do layout real NF3-e da Enel Ceará (dados anonimizados)."""
    spans = [
        TextSpan(1, 155.1, 531.0, 234.0, 525.0, "DESCRIÇÃO DO FATURAMENTO"),
        TextSpan(1, 44.9, 521.0, 73.4, 516.0, "Itens de Fatura"),
        TextSpan(1, 352.6, 532.0, 391.0, 527.0, "TRIBUTOS BASE"),
        TextSpan(1, 480.2, 531.0, 521.0, 525.0, "CONSUMO / kWh"),
        # Itens de fatura (soma = 39.90 + 18.75 + 65.32 - 64.60 - 118.40 + 149.61 + 42.96 = 133.54)
        TextSpan(1, 44.9, 507.0, 106.3, 503.0, "CIP ILUM PUB PREF MUNICIPAL"),
        TextSpan(1, 213.2, 507.0, 223.2, 503.0, "39,90"),
        TextSpan(1, 44.9, 502.0, 103.4, 498.0, "Energia Consumida Faturada TE"),
        TextSpan(1, 131.9, 502.0, 139.9, 498.0, "kWh"),
        TextSpan(1, 150.6, 502.0, 155.1, 498.0, "68"),
        TextSpan(1, 185.6, 502.0, 200.0, 498.0, "0,27574"),
        TextSpan(1, 213.2, 502.0, 223.2, 498.0, "18,75"),
        TextSpan(1, 242.4, 502.0, 250.1, 498.0, "0,39"),
        TextSpan(1, 264.1, 502.0, 308.5, 498.0, "18,75 20,00% 3,75"),
        TextSpan(1, 321.5, 502.0, 336.0, 498.0, "0,21326"),
        TextSpan(1, 44.9, 497.0, 93.9, 493.0, "Energia Ativa Fornecida TE"),
        TextSpan(1, 131.9, 497.0, 139.9, 493.0, "kWh"),
        TextSpan(1, 150.6, 497.0, 157.3, 493.0, "238"),
        TextSpan(1, 213.2, 497.0, 223.2, 493.0, "65,32"),
        TextSpan(1, 44.9, 491.0, 120.8, 487.0, "Energia Atv Inj TE oUC 11/2026 mPT GD1"),
        TextSpan(1, 131.9, 491.0, 139.9, 487.0, "kWh"),
        TextSpan(1, 150.6, 491.0, 157.3, 487.0, "235"),
        TextSpan(1, 211.9, 491.0, 223.2, 487.0, "64,60-"),
        TextSpan(1, 44.9, 485.0, 139.9, 481.0, "Energia Atv Inj TUSD oUC 11/2026 mPT GD1 kWh"),
        TextSpan(1, 150.6, 485.0, 157.3, 481.0, "235"),
        TextSpan(1, 209.7, 485.0, 223.2, 481.0, "118,40-"),
        TextSpan(1, 44.9, 479.0, 99.6, 475.0, "Energia Ativa Fornecida TUSD"),
        TextSpan(1, 131.9, 479.0, 139.9, 475.0, "kWh"),
        TextSpan(1, 150.6, 479.0, 157.3, 475.0, "238"),
        TextSpan(1, 211.0, 479.0, 223.2, 475.0, "149,61"),
        TextSpan(1, 44.9, 473.0, 109.2, 469.0, "Energia Consumida Faturada TUSD"),
        TextSpan(1, 131.9, 473.0, 139.9, 469.0, "kWh"),
        TextSpan(1, 150.6, 473.0, 155.1, 469.0, "68"),
        TextSpan(1, 213.2, 473.0, 223.2, 469.0, "42,96"),
        TextSpan(1, 44.9, 462.0, 86.3, 458.0, "Subtotal Faturamento"),
        # Tributos
        TextSpan(1, 351.8, 516.0, 372.7, 512.0, "PIS/PASEP"),
        TextSpan(1, 387.8, 516.0, 413.0, 512.0, "49,43 0,48"),
        TextSpan(1, 435.7, 516.0, 443.5, 512.0, "0,25"),
        TextSpan(1, 351.8, 507.0, 362.9, 503.0, "I CMS"),
        TextSpan(1, 385.6, 507.0, 414.1, 503.0, "211,36 20,00"),
        TextSpan(1, 433.5, 507.0, 443.5, 503.0, "42,27"),
        # Histórico
        TextSpan(1, 451.6, 509.0, 461.4, 505.0, "NOV26"),
        TextSpan(1, 497.2, 509.0, 506.4, 505.0, "307.00"),
        TextSpan(1, 516.6, 509.0, 519.9, 505.0, "29"),
        TextSpan(1, 451.6, 504.0, 461.2, 500.0, "OUT26"),
        TextSpan(1, 497.2, 504.0, 506.4, 500.0, "267.00"),
        TextSpan(1, 516.6, 504.0, 519.9, 500.0, "30"),
        # Dados de medição
        TextSpan(1, 118.5, 291.0, 169.9, 286.0, "DADOS DE MEDIÇÃO"),
        TextSpan(1, 44.7, 269.0, 138.5, 265.0, "9990001-ELE-001 ENERGIA ATIVA - KWH HFP"),
        TextSpan(1, 155.2, 269.0, 194.5, 265.0, "17129.00 17436.00"),
        TextSpan(1, 212.4, 269.0, 238.5, 265.0, "1.00 307.00"),
    ]

    md = (
        "UC\n\n99887766 / 11223344\n"
        "INSTALAÇÃO / MÊS/ANO\nUNIDADE CONSUMIDORA\n11/2026\n"
        "VENCIMENTO\n10/12/2026\n"
        "TOTAL A PAGAR\nR$ 133,54\n"
        "PAGADOR: CLIENTE TESTE SOLAR\n"
        "Band. Tarif.: Verde : 16/10 - 13/11 "
        "Energia Injetada HFP no mês: 0 kWh. Saldo utilizado no mês: 238.49 kWh. "
        "Saldo atualizado: 0 kWh. Créditos a Expirar no próximo mês: 0 kWh.\n"
        "NOTA FISCAL Në 241360375 - SÉRIE ÚNICA / DATA DE EMISSÃO: 14/11/2026\n"
    )
    doc = ExtractedDoclingDocument(
        pdf_path=Path("fatura_nf3e.pdf"),
        arquivo_pdf="fatura_nf3e.pdf",
        arquivo_hash="1122334455667788",
        usou_cache_docling=True,
        qtd_paginas=2,
        markdown=md,
        plain_text=md,
        tables=[_make_table(0, ["14/11/2026", "11/2026", "10/12/2026"], [])],
        json_cache_path=Path("c.json"),
        md_cache_path=Path("c.md"),
        text_spans=spans,
    )

    bundle = parse_enel_ce_document(doc)
    f = bundle.fatura
    assert f.fatura_id == "99887766_2026-11"
    assert f.uc == "99887766"
    assert f.referencia == "2026-11"
    assert f.valor_total == 133.54
    assert f.desconto_solar_rs == 183.00
    assert f.consumo_kwh == 307.0
    assert f.energia_compensada_kwh == 238.49
    assert f.saldo_creditos_kwh == 0.0
    assert f.bandeira_tarifaria == "Verde"
    assert f.status_extracao == "ok"
    assert len(bundle.itens_fatura) == 7
    assert round(sum(it.valor_total or 0 for it in bundle.itens_fatura), 2) == 133.54
    assert len(bundle.tributos) == 2
    assert all(tr.fatura_id == "99887766_2026-11" for tr in bundle.tributos)
    assert len(bundle.historico_consumo) == 2
    assert len(bundle.leituras) == 1


