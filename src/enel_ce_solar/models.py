from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class FaturaRecord:
    fatura_id: str
    arquivo_pdf: str
    arquivo_hash: str
    processado_em: str
    uc: str | None = None
    cliente_nome: str | None = None
    cpf_cnpj: str | None = None
    endereco: str | None = None
    classe: str | None = None
    subclasse: str | None = None
    tipo_fornecimento: str | None = None
    modalidade_tarifaria: str | None = None
    referencia: str | None = None
    referencia_original: str | None = None
    data_emissao: str | None = None
    data_vencimento: str | None = None
    data_leitura_anterior: str | None = None
    data_leitura_atual: str | None = None
    data_proxima_leitura: str | None = None
    dias_faturamento: int | None = None
    valor_total: float | None = None
    desconto_solar_rs: float | None = None
    valor_sem_solar_estimado_rs: float | None = None
    consumo_kwh: float | None = None
    energia_injetada_kwh: float | None = None
    energia_compensada_kwh: float | None = None
    saldo_creditos_kwh: float | None = None
    creditos_a_expirar_kwh: float | None = None
    bandeira_tarifaria: str | None = None
    nota_fiscal_numero: str | None = None
    nota_fiscal_serie: str | None = None
    chave_acesso_nf3e: str | None = None
    codigo_barras: str | None = None
    status_extracao: str = "parcial"
    campos_faltantes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ItemFaturaRecord:
    fatura_id: str
    uc: str | None
    referencia: str | None
    arquivo_pdf: str
    ordem: int
    descricao: str
    categoria: str
    unidade: str | None = None
    quantidade: float | None = None
    tarifa_unitaria: float | None = None
    tarifa_sem_tributos: float | None = None
    valor_total: float | None = None
    base_icms: float | None = None
    aliquota_icms: float | None = None
    valor_icms: float | None = None
    pis_cofins: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LeituraRecord:
    fatura_id: str
    uc: str | None
    referencia: str | None
    arquivo_pdf: str
    medidor: str | None = None
    grandeza: str | None = None
    posto_horario: str | None = None
    leitura_anterior: float | None = None
    leitura_atual: float | None = None
    constante_multiplicacao: float | None = None
    medido_kwh: float | None = None
    faturado_kwh: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class CreditoGDRecord:
    fatura_id: str
    uc: str | None
    referencia: str | None
    arquivo_pdf: str
    uc_origem_destino: str | None = None
    papel_uc: str | None = None
    energia_injetada_kwh: float | None = None
    energia_ativa_kwh: float | None = None
    energia_compensada_kwh: float | None = None
    saldo_anterior_kwh: float | None = None
    saldo_atual_kwh: float | None = None
    creditos_expirados_kwh: float | None = None
    creditos_a_expirar_30d_kwh: float | None = None
    percentual_rateio: float | None = None
    texto_bruto: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class HistoricoConsumoRecord:
    fatura_id: str
    uc: str | None
    referencia_fatura: str | None
    arquivo_pdf: str
    mes_referencia: str | None = None
    mes_original: str | None = None
    consumo_kwh: float | None = None
    dias: int | None = None
    media_diaria_kwh: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TributoRecord:
    fatura_id: str
    uc: str | None
    referencia: str | None
    arquivo_pdf: str
    tributo: str
    base_calculo: float | None = None
    aliquota_pct: float | None = None
    valor: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TabelaBrutaCellRecord:
    fatura_id: str
    arquivo_pdf: str
    tabela_indice: int
    pagina: int | None
    linha_indice: int
    coluna_indice: int
    cabecalho: str
    valor: str
    tipo_tabela_detectada: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LogProcessamentoRecord:
    arquivo_pdf: str
    arquivo_hash: str
    fatura_id: str | None
    status: str
    usou_cache_docling: bool
    qtd_paginas: int | None = None
    qtd_tabelas_docling: int = 0
    qtd_itens_fatura: int = 0
    qtd_leituras: int = 0
    qtd_creditos_gd: int = 0
    qtd_historico: int = 0
    qtd_tributos: int = 0
    tempo_segundos: float = 0.0
    mensagem_erro: str | None = None
    processado_em: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ParsedInvoiceBundle:
    fatura: FaturaRecord
    itens_fatura: list[ItemFaturaRecord] = field(default_factory=list)
    leituras: list[LeituraRecord] = field(default_factory=list)
    creditos_gd: list[CreditoGDRecord] = field(default_factory=list)
    historico_consumo: list[HistoricoConsumoRecord] = field(default_factory=list)
    tributos: list[TributoRecord] = field(default_factory=list)
    tabelas_brutas: list[TabelaBrutaCellRecord] = field(default_factory=list)


TABLE_SCHEMAS: dict[str, list[tuple[str, str]]] = {
    "faturas": [
        ("fatura_id", "string"),
        ("arquivo_pdf", "string"),
        ("arquivo_hash", "string"),
        ("processado_em", "string"),
        ("uc", "string"),
        ("cliente_nome", "string"),
        ("cpf_cnpj", "string"),
        ("endereco", "string"),
        ("classe", "string"),
        ("subclasse", "string"),
        ("tipo_fornecimento", "string"),
        ("modalidade_tarifaria", "string"),
        ("referencia", "string"),
        ("referencia_original", "string"),
        ("data_emissao", "string"),
        ("data_vencimento", "string"),
        ("data_leitura_anterior", "string"),
        ("data_leitura_atual", "string"),
        ("data_proxima_leitura", "string"),
        ("dias_faturamento", "Int64"),
        ("valor_total", "float64"),
        ("desconto_solar_rs", "float64"),
        ("valor_sem_solar_estimado_rs", "float64"),
        ("consumo_kwh", "float64"),
        ("energia_injetada_kwh", "float64"),
        ("energia_compensada_kwh", "float64"),
        ("saldo_creditos_kwh", "float64"),
        ("creditos_a_expirar_kwh", "float64"),
        ("bandeira_tarifaria", "string"),
        ("nota_fiscal_numero", "string"),
        ("nota_fiscal_serie", "string"),
        ("chave_acesso_nf3e", "string"),
        ("codigo_barras", "string"),
        ("status_extracao", "string"),
        ("campos_faltantes", "string"),
    ],
    "itens_fatura": [
        ("fatura_id", "string"),
        ("uc", "string"),
        ("referencia", "string"),
        ("arquivo_pdf", "string"),
        ("ordem", "Int64"),
        ("descricao", "string"),
        ("categoria", "string"),
        ("unidade", "string"),
        ("quantidade", "float64"),
        ("tarifa_unitaria", "float64"),
        ("tarifa_sem_tributos", "float64"),
        ("valor_total", "float64"),
        ("base_icms", "float64"),
        ("aliquota_icms", "float64"),
        ("valor_icms", "float64"),
        ("pis_cofins", "float64"),
    ],
    "leituras": [
        ("fatura_id", "string"),
        ("uc", "string"),
        ("referencia", "string"),
        ("arquivo_pdf", "string"),
        ("medidor", "string"),
        ("grandeza", "string"),
        ("posto_horario", "string"),
        ("leitura_anterior", "float64"),
        ("leitura_atual", "float64"),
        ("constante_multiplicacao", "float64"),
        ("medido_kwh", "float64"),
        ("faturado_kwh", "float64"),
    ],
    "creditos_gd": [
        ("fatura_id", "string"),
        ("uc", "string"),
        ("referencia", "string"),
        ("arquivo_pdf", "string"),
        ("uc_origem_destino", "string"),
        ("papel_uc", "string"),
        ("energia_injetada_kwh", "float64"),
        ("energia_ativa_kwh", "float64"),
        ("energia_compensada_kwh", "float64"),
        ("saldo_anterior_kwh", "float64"),
        ("saldo_atual_kwh", "float64"),
        ("creditos_expirados_kwh", "float64"),
        ("creditos_a_expirar_30d_kwh", "float64"),
        ("percentual_rateio", "float64"),
        ("texto_bruto", "string"),
    ],
    "historico_consumo": [
        ("fatura_id", "string"),
        ("uc", "string"),
        ("referencia_fatura", "string"),
        ("arquivo_pdf", "string"),
        ("mes_referencia", "string"),
        ("mes_original", "string"),
        ("consumo_kwh", "float64"),
        ("dias", "Int64"),
        ("media_diaria_kwh", "float64"),
    ],
    "tributos": [
        ("fatura_id", "string"),
        ("uc", "string"),
        ("referencia", "string"),
        ("arquivo_pdf", "string"),
        ("tributo", "string"),
        ("base_calculo", "float64"),
        ("aliquota_pct", "float64"),
        ("valor", "float64"),
    ],
    "tabelas_brutas": [
        ("fatura_id", "string"),
        ("arquivo_pdf", "string"),
        ("tabela_indice", "Int64"),
        ("pagina", "Int64"),
        ("linha_indice", "Int64"),
        ("coluna_indice", "Int64"),
        ("cabecalho", "string"),
        ("valor", "string"),
        ("tipo_tabela_detectada", "string"),
    ],
    "log_processamento": [
        ("arquivo_pdf", "string"),
        ("arquivo_hash", "string"),
        ("fatura_id", "string"),
        ("status", "string"),
        ("usou_cache_docling", "boolean"),
        ("qtd_paginas", "Int64"),
        ("qtd_tabelas_docling", "Int64"),
        ("qtd_itens_fatura", "Int64"),
        ("qtd_leituras", "Int64"),
        ("qtd_creditos_gd", "Int64"),
        ("qtd_historico", "Int64"),
        ("qtd_tributos", "Int64"),
        ("tempo_segundos", "float64"),
        ("mensagem_erro", "string"),
        ("processado_em", "string"),
    ],
}
