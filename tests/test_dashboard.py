from pathlib import Path

from fastapi.testclient import TestClient

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.exporter import bundles_to_dataframes, export_tables
from enel_ce_solar.models import (
    FaturaRecord,
    HistoricoConsumoRecord,
    ItemFaturaRecord,
    ParsedInvoiceBundle,
    TributoRecord,
)
from enel_ce_solar.web.app import create_app


def _seed_sample_tables(cfg: PipelineConfig) -> None:
    b1 = ParsedInvoiceBundle(
        fatura=FaturaRecord(
            fatura_id="1001_2026-10",
            arquivo_pdf="f1.pdf",
            arquivo_hash="h1",
            processado_em="2026-12-18T12:00:00+00:00",
            uc="1001",
            endereco="RUA ALPHA, 100 - FORTALEZA CE",
            referencia="2026-10",
            data_vencimento="2026-11-10",
            dias_faturamento=30,
            valor_total=100.00,
            desconto_solar_rs=200.00,
            valor_sem_solar_estimado_rs=300.00,
            consumo_kwh=300.0,
            energia_compensada_kwh=240.0,
            energia_injetada_kwh=0.0,
            saldo_creditos_kwh=10.0,
            bandeira_tarifaria="Amarela",
            status_extracao="ok",
        ),
        itens_fatura=[
            ItemFaturaRecord("1001_2026-10", "1001", "2026-10", "f1.pdf", 1, "Consumo", "consumo", "kWh", 300.0, 0.9, None, 260.0),
            ItemFaturaRecord("1001_2026-10", "1001", "2026-10", "f1.pdf", 2, "GD", "energia_injetada_gd", "kWh", 240.0, -0.83, None, -200.0),
            ItemFaturaRecord("1001_2026-10", "1001", "2026-10", "f1.pdf", 3, "CIP", "iluminacao_publica", "UN", 1.0, 40.0, None, 40.0),
        ],
        historico_consumo=[
            HistoricoConsumoRecord("1001_2026-10", "1001", "2026-10", "f1.pdf", "2026-10", "OUT26", 300.0, 30, 10.0),
            HistoricoConsumoRecord("1001_2026-10", "1001", "2026-10", "f1.pdf", "2025-10", "OUT25", 250.0, 30, 8.33),
        ],
        tributos=[
            TributoRecord("1001_2026-10", "1001", "2026-10", "f1.pdf", "ICMS", 200.0, 20.0, 40.0),
        ],
    )
    b2 = ParsedInvoiceBundle(
        fatura=FaturaRecord(
            fatura_id="1001_2026-11",
            arquivo_pdf="f2.pdf",
            arquivo_hash="h2",
            processado_em="2026-12-18T12:00:00+00:00",
            uc="1001",
            endereco="RUA BETA, 200 - FORTALEZA CE",
            referencia="2026-11",
            data_vencimento="2026-12-10",
            dias_faturamento=30,
            valor_total=150.00,
            desconto_solar_rs=150.00,
            valor_sem_solar_estimado_rs=300.00,
            consumo_kwh=350.0,
            energia_compensada_kwh=210.0,
            energia_injetada_kwh=0.0,
            saldo_creditos_kwh=0.0,
            bandeira_tarifaria="Verde",
            status_extracao="ok",
        ),
        itens_fatura=[
            ItemFaturaRecord("1001_2026-11", "1001", "2026-11", "f2.pdf", 1, "Consumo", "consumo", "kWh", 350.0, 0.74, None, 260.0),
            ItemFaturaRecord("1001_2026-11", "1001", "2026-11", "f2.pdf", 2, "GD", "energia_injetada_gd", "kWh", 210.0, -0.71, None, -150.0),
            ItemFaturaRecord("1001_2026-11", "1001", "2026-11", "f2.pdf", 3, "CIP", "iluminacao_publica", "UN", 1.0, 40.0, None, 40.0),
        ],
        historico_consumo=[
            HistoricoConsumoRecord("1001_2026-11", "1001", "2026-11", "f2.pdf", "2026-11", "NOV26", 350.0, 30, 11.67),
            HistoricoConsumoRecord("1001_2026-11", "1001", "2026-11", "f2.pdf", "2026-10", "OUT26", 300.0, 30, 10.0),
        ],
        tributos=[
            TributoRecord("1001_2026-11", "1001", "2026-11", "f2.pdf", "ICMS", 220.0, 20.0, 44.0),
        ],
    )
    dfs = bundles_to_dataframes([b1, b2], [])
    export_tables(dfs, cfg)


def test_dashboard_metrics_savings_mom_and_yoy(tmp_path: Path):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
    )
    _seed_sample_tables(cfg)

    app = create_app(cfg)
    client = TestClient(app)

    res_html = client.get("/dashboard")
    assert res_html.status_code == 200
    assert 'id="filter-endereco"' in res_html.text
    assert 'id="btn-print-pdf"' in res_html.text
    assert client.get("/static/dashboard.js").status_code == 200

    res = client.get("/api/dashboard")
    assert res.status_code == 200
    data = res.json()
    assert data["has_data"] is True

    s = data["summary"]
    assert s["qtd_faturas"] == 2
    assert s["total_pago_rs"] == 250.00
    assert s["total_economizado_solar_rs"] == 350.00
    assert s["total_sem_solar_estimado_rs"] == 600.00
    assert abs(s["percentual_economia_pct"] - 58.33) < 0.05
    assert s["media_mensal_economizada_rs"] == 175.00
    assert s["projecao_economia_anual_rs"] == 2100.00
    assert s["saldo_creditos_atual_kwh"] == 0.0

    series = data["monthly_series"]
    assert len(series) == 2
    assert series[0]["economia_acumulada_rs"] == 200.00
    assert series[1]["economia_acumulada_rs"] == 350.00
    assert series[1]["delta_valor_rs"] == 50.00
    assert series[1]["delta_valor_pct"] == 50.00
    assert series[1]["delta_economia_rs"] == -50.00

    # YoY detectado no histórico (2026-10 vs 2025-10)
    assert len(data["yoy_comparisons"]) == 1
    assert data["yoy_comparisons"][0]["delta_kwh"] == 50.0
    assert data["yoy_comparisons"][0]["delta_pct"] == 20.0

    # Filtro por período
    res_filtered = client.get("/api/dashboard?start_ref=2026-11&end_ref=2026-11")
    assert res_filtered.status_code == 200
    assert res_filtered.json()["summary"]["qtd_faturas"] == 1
    assert res_filtered.json()["summary"]["total_economizado_solar_rs"] == 150.00

    # Canonicalização de endereço: 1 único endereço canônico por UC (mesmo com duas variações na mesma UC 1001)
    assert len(data["filters"]["enderecos"]) == 1
    canonical_addr = data["filters"]["enderecos"][0]
    res_addr = client.get("/api/dashboard", params={"endereco": canonical_addr})
    assert res_addr.status_code == 200
    assert res_addr.json()["summary"]["qtd_faturas"] == 2
    assert len(data["billing_items"]) == 6


def test_dashboard_generator_uc_highlight_and_credit_share_percentages(tmp_path: Path):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
    )

    # UC 9001 = Geradora (injeta 1000 kWh, compensa 200 kWh = 20%)
    # UC 1001 = Beneficiária A (compensa 500 kWh = 50%)
    # UC 1002 = Beneficiária B (compensa 150 kWh = 15%)
    bundles = [
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="9001_2026-11",
                arquivo_pdf="9001_2026-12-10.pdf",
                arquivo_hash="g1",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="9001",
                endereco="SITIO SOLAR - CAUCAIA CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=60.0,
                desconto_solar_rs=170.0,
                valor_sem_solar_estimado_rs=230.0,
                consumo_kwh=220.0,
                energia_injetada_kwh=1000.0,
                energia_compensada_kwh=200.0,
                saldo_creditos_kwh=150.0,
                status_extracao="ok",
            ),
            itens_fatura=[
                ItemFaturaRecord("9001_2026-11", "9001", "2026-11", "9001_2026-12-10.pdf", 1, "Energia Ativa TE", "consumo", "kWh", 220.0, 0.85, None, 230.0),
                ItemFaturaRecord("9001_2026-11", "9001", "2026-11", "9001_2026-12-10.pdf", 2, "Energia Atv Inj GD1", "energia_injetada_gd", "kWh", 200.0, -0.85, None, -170.0),
            ],
        ),
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="1001_2026-11",
                arquivo_pdf="1001_2026-12-10.pdf",
                arquivo_hash="b1",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="1001",
                endereco="APTO A - FORTALEZA CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=110.0,
                desconto_solar_rs=420.0,
                valor_sem_solar_estimado_rs=530.0,
                consumo_kwh=550.0,
                energia_injetada_kwh=0.0,
                energia_compensada_kwh=500.0,
                saldo_creditos_kwh=0.0,
                status_extracao="ok",
            ),
            itens_fatura=[
                ItemFaturaRecord("1001_2026-11", "1001", "2026-11", "1001_2026-12-10.pdf", 1, "Energia Ativa TE", "consumo", "kWh", 550.0, 0.96, None, 530.0),
                ItemFaturaRecord("1001_2026-11", "1001", "2026-11", "1001_2026-12-10.pdf", 2, "Energia Atv Inj oUC", "energia_injetada_gd", "kWh", 500.0, -0.84, None, -420.0),
            ],
        ),
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="1002_2026-11",
                arquivo_pdf="1002_2026-12-10.pdf",
                arquivo_hash="b2",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="1002",
                endereco="APTO B - FORTALEZA CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=55.0,
                desconto_solar_rs=125.0,
                valor_sem_solar_estimado_rs=180.0,
                consumo_kwh=180.0,
                energia_injetada_kwh=0.0,
                energia_compensada_kwh=150.0,
                saldo_creditos_kwh=0.0,
                status_extracao="ok",
            ),
            itens_fatura=[
                ItemFaturaRecord("1002_2026-11", "1002", "2026-11", "1002_2026-12-10.pdf", 1, "Energia Ativa TE", "consumo", "kWh", 180.0, 1.0, None, 180.0),
                ItemFaturaRecord("1002_2026-11", "1002", "2026-11", "1002_2026-12-10.pdf", 2, "Energia Atv Inj oUC", "energia_injetada_gd", "kWh", 150.0, -0.83, None, -125.0),
            ],
        ),
    ]
    export_tables(bundles_to_dataframes(bundles, []), cfg)

    app = create_app(cfg)
    client = TestClient(app)

    html = client.get("/dashboard").text
    assert 'id="gd-allocation-section"' in html
    assert 'id="billing-items-section"' in html

    data = client.get("/api/dashboard").json()
    gd = data["gd_allocation"]
    assert gd["geradoras"] == ["9001"]
    assert gd["disponibilizado_geradora_kwh"] == 1000.0
    assert gd["total_gasto_ucs_kwh"] == 850.0
    assert gd["taxa_aproveitamento_pct"] == 85.0
    assert gd["saldo_liquido_periodo_kwh"] == 150.0

    by_uc = {u["uc"]: u for u in gd["ucs"]}
    assert by_uc["9001"]["is_geradora"] is True
    assert by_uc["9001"]["pct_sobre_geradora"] == 20.0
    assert by_uc["1001"]["is_geradora"] is False
    assert by_uc["1001"]["pct_sobre_geradora"] == 50.0
    assert by_uc["1002"]["pct_sobre_geradora"] == 15.0

    # Testa destaque manual / apelido persistido via API
    res_role = client.put("/api/ucs/9001/role", json={"papel": "geradora", "apelido": "Usina Caucaia"})
    assert res_role.status_code == 200
    data2 = client.get("/api/dashboard").json()
    by_uc2 = {u["uc"]: u for u in data2["gd_allocation"]["ucs"]}
    assert by_uc2["9001"]["apelido"] == "Usina Caucaia"
    assert by_uc2["9001"]["papel_origem"] == "manual"
    assert len(data2["billing_items"]) == 6


def test_dashboard_canonical_address_continuous_timeline_tabelao_and_projection(tmp_path: Path):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
    )

    # UC 5001 com lacunas propositais (falta 2025-02 e 2026-02) e endereço de boleto misturado
    def _mk(ref: str, consumo: float, pago: float, desc: float, addr: str) -> ParsedInvoiceBundle:
        return ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id=f"5001_{ref}",
                arquivo_pdf=f"5001_{ref}.pdf",
                arquivo_hash=f"h_{ref}",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="5001",
                endereco=addr,
                referencia=ref,
                data_vencimento=f"{ref}-20",
                valor_total=pago,
                desconto_solar_rs=desc,
                valor_sem_solar_estimado_rs=round(pago + desc, 2),
                consumo_kwh=consumo,
                energia_compensada_kwh=round(consumo * 0.7, 2),
                energia_injetada_kwh=0.0,
                status_extracao="ok",
            )
        )

    full_addr = "RUA SOLAR 00100 ALDEOTA FORTALEZA CE"
    short_boleto = "AV BOLETO 00001 60110-000"
    bundles = [
        _mk("2025-01", 300.0, 120.0, 180.0, full_addr),
        # 2025-02 ausente propositalmente!
        _mk("2025-03", 320.0, 130.0, 190.0, short_boleto),
        _mk("2025-04", 340.0, 140.0, 200.0, full_addr),
        _mk("2025-12", 360.0, 150.0, 210.0, full_addr),
        _mk("2026-01", 400.0, 160.0, 240.0, full_addr),
        _mk("2026-02", 420.0, 170.0, 250.0, full_addr),
        _mk("2026-03", 450.0, 180.0, 270.0, full_addr),
    ]
    export_tables(bundles_to_dataframes(bundles, []), cfg)

    app = create_app(cfg)
    client = TestClient(app)

    html = client.get("/dashboard").text
    assert 'id="consumption-analysis-section"' in html
    assert 'data-preset="12m"' in html

    data = client.get("/api/dashboard").json()

    # 1. Exatamente 1 endereço canônico para a UC 5001 (ignorando o endereço curto de boleto)
    assert data["filters"]["enderecos"] == [full_addr]

    # 2. Todos os períodos YYYY-MM contínuos (2025-01 até 2026-03 = 15 meses) em ordem cronológica exata
    refs = data["filters"]["referencias"]
    assert len(refs) == 15
    assert refs[0] == "2025-01"
    assert refs[1] == "2025-02"
    assert refs[-1] == "2026-03"
    assert refs == sorted(refs)

    chart_series = data["chart_monthly_series"]
    assert [m["referencia"] for m in chart_series] == refs
    feb_2025 = next(m for m in chart_series if m["referencia"] == "2025-02")
    assert feb_2025["has_data"] is False
    assert feb_2025["consumo_kwh"] is None

    # 3. Tabelão (matriz Ano × Mês + série contínua)
    ca = data["consumption_analysis"]
    assert ca["total_meses_periodo"] == 15
    assert ca["meses_com_dados"] == 7
    assert ca["meses_sem_dados"] == 8
    assert [r["referencia"] for r in ca["timeline_rows"]] == refs

    matrix = {row["ano"]: row for row in ca["year_month_matrix"]}
    assert sorted(matrix.keys()) == [2025, 2026]
    assert matrix[2025]["meses"]["01"] == 300.0
    assert matrix[2025]["meses"]["02"] is None
    assert matrix[2026]["meses"]["03"] == 450.0
    # YoY 2026 vs 2025 compara os 2 meses em comum (01 e 03): (400+450)=850 vs (300+320)=620
    assert matrix[2026]["meses_comparados_yoy"] == 2
    assert matrix[2026]["delta_ano_anterior_kwh"] == 230.0

    # 4. Tendência em alta (consumo subindo de ~320-360 para 400-450)
    assert ca["trend_summary"]["tendencia_geral"] == "alta"
    assert ca["trend_summary"]["inclinacao_kwh_mes"] > 0

    # 5. Projeção do próximo mês (2026-04) usando histórico sazonal de 2025-04 + tendência recente
    proj = ca["next_month_projection"]
    assert proj is not None
    assert proj["proximo_mes"] == "2026-04"
    assert proj["metodo"] == "sazonal_tendencia"
    assert proj["base_ano_anterior_kwh"] == 340.0
    assert proj["consumo_esperado_kwh"] > 380.0
    assert proj["faixa_min_kwh"] < proj["consumo_esperado_kwh"] < proj["faixa_max_kwh"]
    assert proj["valor_pago_estimado_rs"] > 0
    assert proj["economia_solar_estimada_rs"] > 0


def test_dashboard_exclusive_credits_and_balances_analysis(tmp_path: Path):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
    )

    bundles = [
        # UC Geradora 9001 com saldo crescente (1000 -> 1500 kWh)
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="9001_2026-09",
                arquivo_pdf="9001_2026-09.pdf",
                arquivo_hash="cg1",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="9001",
                endereco="USINA SOLAR 100 AQUIRAZ CE",
                referencia="2026-09",
                data_vencimento="2026-10-10",
                valor_total=60.0,
                desconto_solar_rs=200.0,
                valor_sem_solar_estimado_rs=260.0,
                consumo_kwh=250.0,
                energia_injetada_kwh=1200.0,
                energia_compensada_kwh=200.0,
                saldo_creditos_kwh=1000.0,
                creditos_a_expirar_kwh=0.0,
                status_extracao="ok",
            )
        ),
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="9001_2026-11",
                arquivo_pdf="9001_2026-11.pdf",
                arquivo_hash="cg2",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="9001",
                endereco="USINA SOLAR 100 AQUIRAZ CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=60.0,
                desconto_solar_rs=200.0,
                valor_sem_solar_estimado_rs=260.0,
                consumo_kwh=250.0,
                energia_injetada_kwh=1400.0,
                energia_compensada_kwh=200.0,
                saldo_creditos_kwh=1500.0,
                creditos_a_expirar_kwh=0.0,
                status_extracao="ok",
            )
        ),
        # UC Beneficiária 2001 com reserva de 500 kWh e 50 kWh a expirar
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="2001_2026-11",
                arquivo_pdf="2001_2026-11.pdf",
                arquivo_hash="cb1",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="2001",
                endereco="APTO 200 FORTALEZA CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=80.0,
                desconto_solar_rs=300.0,
                valor_sem_solar_estimado_rs=380.0,
                consumo_kwh=350.0,
                energia_injetada_kwh=0.0,
                energia_compensada_kwh=300.0,
                saldo_creditos_kwh=500.0,
                creditos_a_expirar_kwh=50.0,
                status_extracao="ok",
            )
        ),
        # UC Beneficiária 2002 zerada (0 kWh)
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="2002_2026-11",
                arquivo_pdf="2002_2026-11.pdf",
                arquivo_hash="cb2",
                processado_em="2026-12-18T12:00:00+00:00",
                uc="2002",
                endereco="CASA 300 FORTALEZA CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=120.0,
                desconto_solar_rs=250.0,
                valor_sem_solar_estimado_rs=370.0,
                consumo_kwh=400.0,
                energia_injetada_kwh=0.0,
                energia_compensada_kwh=250.0,
                saldo_creditos_kwh=0.0,
                creditos_a_expirar_kwh=0.0,
                status_extracao="ok",
            )
        ),
    ]
    export_tables(bundles_to_dataframes(bundles, []), cfg)

    app = create_app(cfg)
    client = TestClient(app)

    html = client.get("/dashboard").text
    assert 'id="credits-analysis-section"' in html
    assert 'id="credits-uc-cards"' in html

    data = client.get("/api/dashboard").json()
    # Soma real do último saldo de cada UC: 1500 + 500 + 0 = 2000 kWh
    assert data["summary"]["saldo_creditos_atual_kwh"] == 2000.0

    ca = data["credits_analysis"]
    cs = ca["summary"]
    assert cs["saldo_total_disponivel_kwh"] == 2000.0
    assert cs["creditos_a_expirar_total_kwh"] == 50.0
    assert cs["tem_alerta_expiracao"] is True
    assert cs["ucs_totais"] == 3
    assert cs["ucs_com_saldo_positivo"] == 2
    assert cs["ucs_zeradas"] == 1
    assert cs["valor_estimado_saldo_rs"] == 2000.0  # tarifa média exata R$ 1,00/kWh
    assert cs["autonomia_media_meses"] == 2.0       # 2000 / (250+350+400) = 2.0 meses

    by_uc = {u["uc"]: u for u in ca["per_uc"]}
    assert by_uc["9001"]["pct_do_saldo_total"] == 75.0
    assert by_uc["9001"]["autonomia_meses"] == 6.0
    assert by_uc["9001"]["status_reserva"] == "reserva_alta"
    assert by_uc["2001"]["pct_do_saldo_total"] == 25.0
    assert by_uc["2001"]["status_reserva"] == "alerta_expiracao"
    assert by_uc["2002"]["status_reserva"] == "sem_reserva"

    # Série cronológica contínua (2026-09, 2026-10 sem fatura mantendo saldo 1000, 2026-11 = 2000)
    tl = ca["balance_timeline"]
    assert [m["referencia"] for m in tl] == ["2026-09", "2026-10", "2026-11"]
    assert tl[0]["saldo_total_kwh"] == 1000.0
    assert tl[1]["has_data"] is False
    assert tl[1]["saldo_total_kwh"] == 1000.0
    assert tl[2]["saldo_total_kwh"] == 2000.0
    assert any(ins["nivel"] == "alerta" for ins in ca["insights"])


def test_dashboard_open_pdf_by_year_month_endpoint_and_security(tmp_path: Path):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        processed_dir=tmp_path / "processed",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
    )
    cfg.ensure_dirs()

    rel_pdf = "1654796/2026/11/enel_1654796_202611.pdf"
    pdf_file = cfg.processed_dir / rel_pdf
    pdf_file.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes = b"%PDF-1.4\n%fake-invoice\n%%EOF\n"
    pdf_file.write_bytes(pdf_bytes)

    bundles = [
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="1654796_2026-11",
                arquivo_pdf=rel_pdf,
                arquivo_hash="pdf1",
                processado_em="2026-12-19T12:00:00+00:00",
                uc="1654796",
                endereco="AV DOS OCEANOS 02828 AQUIRAZ CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=65.58,
                desconto_solar_rs=168.31,
                valor_sem_solar_estimado_rs=233.89,
                consumo_kwh=247.0,
                energia_injetada_kwh=1385.0,
                energia_compensada_kwh=217.0,
                saldo_creditos_kwh=5428.68,
                status_extracao="ok",
            )
        ),
        # Fatura com caminho malicioso de traversal não pode ser servida
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="9999_2026-11",
                arquivo_pdf="../../etc/passwd",
                arquivo_hash="bad1",
                processado_em="2026-12-19T12:00:00+00:00",
                uc="9999",
                endereco="ENDERECO TESTE CE",
                referencia="2026-11",
                data_vencimento="2026-12-10",
                valor_total=50.0,
                consumo_kwh=100.0,
                status_extracao="ok",
            )
        ),
    ]
    export_tables(bundles_to_dataframes(bundles, []), cfg)

    app = create_app(cfg)
    client = TestClient(app)

    html = client.get("/dashboard").text
    assert 'id="pdf-picker-dialog"' in html

    data = client.get("/api/dashboard").json()
    by_ref = data["invoices_by_ref"]
    assert "2026-11" in by_ref
    assert len(by_ref["2026-11"]) == 2
    gen_entry = by_ref["2026-11"][0]
    assert gen_entry["fatura_id"] == "1654796_2026-11"
    assert gen_entry["pdf_url"] == "/api/invoices/1654796_2026-11/pdf"

    # Abre o PDF inline com Content-Type application/pdf
    res_pdf = client.get(gen_entry["pdf_url"])
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"] == "application/pdf"
    assert "inline" in res_pdf.headers.get("content-disposition", "")
    assert res_pdf.content == pdf_bytes

    # Rejeita path traversal e fatura inexistente com 404
    assert client.get("/api/invoices/9999_2026-11/pdf").status_code == 404
    assert client.get("/api/invoices/inexistente/pdf").status_code == 404


def test_dashboard_multi_uc_series_line_chart_and_missing_invoices_table(tmp_path: Path):
    cfg = PipelineConfig(
        input_dir=tmp_path / "input",
        intermediate_dir=tmp_path / "intermediate",
        output_dir=tmp_path / "output",
    )

    # UC 9001 tem 2026-01 e 2026-03 (falta 2026-02)
    # UC 2001 tem 2026-01 e 2026-02 (falta 2026-03) e endereço com ruído "UNIDADE CONSUMIDORA"
    bundles = [
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="9001_2026-01",
                arquivo_pdf="9001_2026-01.pdf",
                arquivo_hash="m1",
                processado_em="2026-12-19T12:00:00+00:00",
                uc="9001",
                endereco="AV DOS OCEANOS 02828 AQUIRAZ CE",
                referencia="2026-01",
                data_vencimento="2026-02-10",
                valor_total=70.0,
                desconto_solar_rs=180.0,
                consumo_kwh=250.0,
                energia_injetada_kwh=1200.0,
                energia_compensada_kwh=220.0,
                saldo_creditos_kwh=1000.0,
                status_extracao="ok",
            )
        ),
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="9001_2026-03",
                arquivo_pdf="9001_2026-03.pdf",
                arquivo_hash="m2",
                processado_em="2026-12-19T12:00:00+00:00",
                uc="9001",
                endereco="AVENIDA DOS OCEANOS 02828 UNIDADE CONSUMIDORA AQUIRAZ CE CEP: 61700-000",
                referencia="2026-03",
                data_vencimento="2026-04-10",
                valor_total=80.0,
                desconto_solar_rs=190.0,
                consumo_kwh=270.0,
                energia_injetada_kwh=1300.0,
                energia_compensada_kwh=240.0,
                saldo_creditos_kwh=1200.0,
                status_extracao="ok",
            )
        ),
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="2001_2026-01",
                arquivo_pdf="2001_2026-01.pdf",
                arquivo_hash="m3",
                processado_em="2026-12-19T12:00:00+00:00",
                uc="2001",
                endereco="RU TESTE 00100 FORTALEZA CE",
                referencia="2026-01",
                data_vencimento="2026-02-10",
                valor_total=120.0,
                desconto_solar_rs=210.0,
                consumo_kwh=350.0,
                energia_injetada_kwh=0.0,
                energia_compensada_kwh=250.0,
                saldo_creditos_kwh=0.0,
                status_extracao="ok",
            )
        ),
        ParsedInvoiceBundle(
            fatura=FaturaRecord(
                fatura_id="2001_2026-02",
                arquivo_pdf="2001_2026-02.pdf",
                arquivo_hash="m4",
                processado_em="2026-12-19T12:00:00+00:00",
                uc="2001",
                endereco="RUA TESTE 00100 00100 FORTALEZA CE",
                referencia="2026-02",
                data_vencimento="2026-03-10",
                valor_total=140.0,
                desconto_solar_rs=200.0,
                consumo_kwh=380.0,
                energia_injetada_kwh=0.0,
                energia_compensada_kwh=240.0,
                saldo_creditos_kwh=0.0,
                status_extracao="ok",
            )
        ),
    ]
    export_tables(bundles_to_dataframes(bundles, []), cfg)

    app = create_app(cfg)
    client = TestClient(app)

    html = client.get("/dashboard").text
    assert 'id="chart-uc-lines-section"' in html
    assert 'id="missing-invoices-section"' in html

    data = client.get("/api/dashboard").json()
    # Endereços padronizados e exatamente 1 por UC (RU -> RUA, AV -> AVENIDA, sem UNIDADE CONSUMIDORA/CEP)
    assert sorted(data["filters"]["enderecos"]) == [
        "AVENIDA DOS OCEANOS 02828 AQUIRAZ CE",
        "RUA TESTE 00100 FORTALEZA CE",
    ]

    # Breakdown por UC nas barras mensais e no histórico
    jan = data["chart_monthly_series"][0]
    assert jan["referencia"] == "2026-01"
    assert set(jan["by_uc"].keys()) == {"9001", "2001"}
    assert jan["by_uc"]["9001"]["valor_total"] == 70.0
    assert jan["by_uc"]["2001"]["valor_total"] == 120.0

    tl_jan = data["consumption_analysis"]["timeline_rows"][0]
    assert tl_jan["consumo_por_uc"] == {"9001": 250.0, "2001": 350.0}

    # Tabela de faturas ausentes: somente os 2 meses que faltam (9001 em 2026-02 e 2001 em 2026-03)
    missing = data["missing_invoices"]
    assert len(missing) == 2
    assert (missing[0]["uc"], missing[0]["referencia"], missing[0]["referencia_br"]) == ("9001", "2026-02", "02/2026")
    assert missing[0]["endereco"] == "AVENIDA DOS OCEANOS 02828 AQUIRAZ CE"
    assert (missing[1]["uc"], missing[1]["referencia"], missing[1]["referencia_br"]) == ("2001", "2026-03", "03/2026")
    assert missing[1]["endereco"] == "RUA TESTE 00100 FORTALEZA CE"

