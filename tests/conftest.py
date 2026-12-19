from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_synthetic_enel_ce_pdf(pdf_path: Path, user_password: str | None = None) -> Path:
    encrypt = StandardEncryption(user_password, canPrint=1, canCopy=1) if user_password else None
    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, encrypt=encrypt)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("ENEL DISTRIBUICAO CEARA - CONTA DE ENERGIA ELETRICA (NF3-e)", styles["Heading2"]))
    story.append(Paragraph("Titular: JOAO CARLOS SOLAR | CPF/CNPJ: 111.222.333-44", styles["Normal"]))
    story.append(Paragraph("Endereco: AV BEIRA MAR, 500 - FORTALEZA/CE", styles["Normal"]))
    story.append(
        Paragraph(
            "Classe: RESIDENCIAL | TRIFASICO | CONVENCIONAL | Bandeira Tarifaria: Verde | "
            "Data de Emissao: 04/10/2025 | Leitura Anterior: 02/09/2025 | Leitura Atual: 02/10/2025 | "
            "Dias Faturados: 30 | Nota Fiscal: 000781234 Serie: 1",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))

    grid_style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
        ]
    )

    resumo = Table(
        [
            ["N do Cliente", "Referencia", "Vencimento", "Total a Pagar"],
            ["20987654", "09/2025", "20/10/2025", "R$ 98,50"],
        ]
    )
    resumo.setStyle(grid_style)
    story.extend([Paragraph("RESUMO DA FATURA", styles["Heading4"]), resumo, Spacer(1, 14)])

    itens = Table(
        [
            ["Itens de Fatura", "Unid.", "Quant.", "Tarifa (R$)", "Valor (R$)", "ICMS (R$)"],
            ["Consumo Ativo", "kWh", "480", "0,85000", "408,00", "81,60"],
            ["Energia Ativa Injetada SCEE", "kWh", "390", "0,85000", "-331,50", "0,00"],
            ["Parcela Fio B GD", "kWh", "390", "0,02000", "7,80", "1,56"],
            ["CIP Iluminacao Publica", "UN", "1", "14,20", "14,20", "0,00"],
        ]
    )
    itens.setStyle(grid_style)
    story.extend([Paragraph("DESCRICAO DO FATURAMENTO", styles["Heading4"]), itens, Spacer(1, 14)])

    leituras = Table(
        [
            ["Medidor", "Grandeza", "Leitura Anterior", "Leitura Atual", "Const.", "Medido kWh"],
            ["MED-5541", "Energia Ativa", "10.000", "10.480", "1", "480"],
            ["MED-5541", "Energia Injetada", "5.000", "5.520", "1", "520"],
        ]
    )
    leituras.setStyle(grid_style)
    story.extend([Paragraph("LEITURAS DO MEDIDOR", styles["Heading4"]), leituras, Spacer(1, 14)])

    gd = Table(
        [
            ["UC", "Papel", "Energia Injetada", "Energia Compensada", "Saldo Anterior", "Saldo Atual", "A Expirar"],
            ["20987654", "Geradora", "520", "390", "200", "330", "0"],
        ]
    )
    gd.setStyle(grid_style)
    story.extend([Paragraph("INFORMACOES DE GERACAO DISTRIBUIDA (SCEE)", styles["Heading4"]), gd, Spacer(1, 14)])

    historico = Table(
        [
            ["Mes/Ano", "Consumo kWh", "Dias", "Media"],
            ["SET/2025", "480", "30", "16,00"],
            ["AGO/2025", "510", "31", "16,45"],
            ["JUL/2025", "470", "30", "15,67"],
        ]
    )
    historico.setStyle(grid_style)
    story.extend([Paragraph("HISTORICO DE CONSUMO", styles["Heading4"]), historico, Spacer(1, 14)])

    tributos = Table(
        [
            ["Tributo", "Base", "Aliquota (%)", "Valor (R$)"],
            ["ICMS", "415,80", "20,00", "83,16"],
            ["PIS", "98,50", "0,95", "0,94"],
            ["COFINS", "98,50", "4,40", "4,33"],
        ]
    )
    tributos.setStyle(grid_style)
    story.extend([Paragraph("DETALHAMENTO DE TRIBUTOS", styles["Heading4"]), tributos])

    doc.build(story)
    return pdf_path


@pytest.fixture
def synthetic_enel_pdf():
    return build_synthetic_enel_ce_pdf
