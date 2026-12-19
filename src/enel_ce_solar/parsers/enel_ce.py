from __future__ import annotations

import re
from datetime import datetime, timezone

from enel_ce_solar.docling_reader import ExtractedDoclingDocument, ExtractedTable, TextSpan
from enel_ce_solar.models import (
    CreditoGDRecord,
    FaturaRecord,
    HistoricoConsumoRecord,
    ItemFaturaRecord,
    LeituraRecord,
    ParsedInvoiceBundle,
    TabelaBrutaCellRecord,
    TributoRecord,
)
from enel_ce_solar.parsers.br_numbers import (
    clean_cell,
    looks_like_number,
    normalize_key,
    parse_br_date,
    parse_br_float,
    parse_br_int,
    parse_referencia,
    strip_accents,
)

CORE_REQUIRED_FIELDS = (
    "uc",
    "referencia",
    "data_vencimento",
    "valor_total",
    "consumo_kwh",
)


def _search_first(text: str, patterns: list[str], flags: int = re.IGNORECASE) -> str | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags)
        if match:
            value = clean_cell(match.group(1))
            if value:
                return value
    return None


def _categorize_item(descricao: str, valor_total: float | None = None) -> str:
    norm = normalize_key(descricao)
    if any(
        tok in norm
        for tok in (
            "injetad",
            "atv inj",
            "inj te",
            "inj tusd",
            "compensad",
            "scee",
            "geracao distribuida",
            "autoconsumo",
            "energia ativa inj",
            "credito gd",
            "energia gd",
            " ouc ",
            "mpt gd",
            "gd1",
            "gd2",
            "gd3",
        )
    ):
        if "fio b" in norm or "nao compensad" in norm:
            return "fio_b"
        return "energia_injetada_gd"
    if any(tok in norm for tok in ("fio b", "parcela b", "tusd gd")):
        return "fio_b"
    if "bandeira" in norm:
        return "bandeira"
    if any(tok in norm for tok in ("iluminacao", "cosip", "cip", "contrib ilum", "ilumina", "ilum pub")):
        return "iluminacao_publica"
    if any(tok in norm for tok in ("multa", "juros", "mora", "atualizacao monetaria")):
        return "multas_juros"
    if any(tok in norm for tok in ("icms", "pis", "cofins", "tributo", "encargo")):
        return "tributos_encargos"
    if any(
        tok in norm
        for tok in (
            "consumo",
            "energia eletrica",
            "energia ativa",
            "energia consumida",
            "tusd",
            "disponibilidade",
            "custo de disp",
            "fornecimento",
        )
    ):
        return "consumo"
    if any(tok in norm for tok in ("desconto", "ressarcimento", "bonificacao", "credito", "devolucao")):
        return "descontos_outros"
    if valor_total is not None and valor_total < 0:
        return "descontos_outros"
    return "outros"


def _find_col_index(
    norm_headers: list[str],
    candidates: tuple[str, ...],
    exclude: tuple[str, ...] = (),
) -> int | None:
    for idx, header in enumerate(norm_headers):
        if any(ex in header for ex in exclude):
            continue
        if any(cand in header for cand in candidates):
            return idx
    return None


def _table_preview_text(table: ExtractedTable) -> str:
    parts = list(table.headers)
    for row in table.rows[:6]:
        parts.extend(row)
    return normalize_key(" ".join(parts))


def _classify_header_row(cells: list[str], preview_override: str | None = None) -> str:
    norm_headers = [normalize_key(h) for h in cells]
    header_joined = " ".join(norm_headers)
    preview = preview_override if preview_override is not None else header_joined

    # 1. Itens de fatura
    has_item_desc = any(
        k in header_joined
        for k in ("itens de fatura", "item de fatura", "descricao", "discriminacao", "produto", "faturamento")
    )
    has_item_money = any(
        k in header_joined
        for k in ("valor", "tarifa", "preco", "quant", "icms", "pis")
    )
    if has_item_desc and has_item_money:
        return "itens_fatura"

    # 2. Leituras do medidor (ignora tabela apenas de datas de leitura do cabeçalho Enel CE)
    has_medidor_cols = any(
        k in header_joined
        for k in ("medidor", "registrador", "const mult", "constante", "grandeza")
    )
    has_dates_only_header = "datas de" in header_joined or "proxima leitura" in header_joined
    if has_medidor_cols or (
        not has_dates_only_header
        and any(k in header_joined for k in ("leitura anterior", "leitura atual"))
    ):
        return "leituras"

    # 3. Tributos
    if any(k in header_joined for k in ("tributo", "imposto")) or (
        ("base" in header_joined and "aliquota" in header_joined)
        and any(tax in preview for tax in ("icms", "pis", "cofins"))
    ):
        return "tributos"

    # 4. Créditos / Geração Distribuída (SCEE)
    if any(
        k in header_joined
        for k in (
            "saldo",
            "geracao distribuida",
            "scee",
            "credito",
            "injetada",
            "compensada",
            "rateio",
            "expirar",
        )
    ) or (
        any(k in preview for k in ("geracao distribuida", "scee", "saldo acumulado", "creditos a expirar"))
        and not has_item_money
    ):
        return "creditos_gd"

    # 5. Histórico de consumo
    if any(k in header_joined for k in ("historico", "mes ano", "mes/ano", "competencia")) and any(
        k in header_joined for k in ("consumo", "kwh", "media", "dias")
    ):
        return "historico_consumo"

    # 6. Resumo / Cabeçalho / Datas de leitura
    if any(
        k in header_joined
        for k in (
            "vencimento",
            "total a pagar",
            "n do cliente",
            "no do cliente",
            "numero do cliente",
            "referencia",
            "datas de",
            "proxima leitura",
            "classificacao da unidade",
        )
    ):
        return "resumo_cabecalho"

    return "outra"


def classify_table(table: ExtractedTable) -> str:
    preview = _table_preview_text(table)
    kind = _classify_header_row(table.headers, preview_override=preview)
    if kind != "outra":
        return kind

    if len(table.rows) >= 3:
        ref_hits = sum(1 for row in table.rows if row and parse_referencia(row[0]) is not None)
        if ref_hits >= 3 and len(table.headers) <= 5:
            return "historico_consumo"

    return "outra"


def _split_composite_tables(tables: list[ExtractedTable]) -> list[ExtractedTable]:
    """Divide tabelas compostas quando o Docling funde blocos verticais adjacentes em uma só tabela."""
    result: list[ExtractedTable] = []
    for table in tables:
        split_points: list[tuple[int, str]] = []
        for idx, row in enumerate(table.rows):
            if any(looks_like_number(cell) for cell in row):
                continue
            row_kind = _classify_header_row(row, preview_override=normalize_key(" ".join(row)))
            if row_kind in {"itens_fatura", "leituras", "creditos_gd", "historico_consumo", "tributos"}:
                split_points.append((idx, row_kind))

        if not split_points:
            result.append(table)
            continue

        first_split = split_points[0][0]
        if first_split > 0 or any(clean_cell(h) for h in table.headers):
            result.append(
                ExtractedTable(
                    index=table.index,
                    page=table.page,
                    headers=table.headers,
                    rows=table.rows[:first_split],
                    dataframe=table.dataframe,
                )
            )

        for pos, (start_idx, _) in enumerate(split_points):
            end_idx = split_points[pos + 1][0] if pos + 1 < len(split_points) else len(table.rows)
            sub_headers = table.rows[start_idx]
            sub_rows = table.rows[start_idx + 1 : end_idx]
            result.append(
                ExtractedTable(
                    index=table.index,
                    page=table.page,
                    headers=sub_headers,
                    rows=sub_rows,
                    dataframe=table.dataframe,
                )
            )

    return result


def _extract_kv_from_summary_tables(tables: list[tuple[ExtractedTable, str]]) -> dict[str, str]:
    kv: dict[str, str] = {}
    for table, kind in tables:
        if kind != "resumo_cabecalho":
            continue
        # Formato embutido "Rótulo - Valor" ou "LEITURA ANTERIOR 15/09/2026" nos cabeçalhos
        for h in table.headers:
            cleaned_h = clean_cell(h)
            if " - " in cleaned_h:
                left, right = cleaned_h.split(" - ", 1)
                nk = normalize_key(left)
                val = clean_cell(right)
                if nk and val and nk not in kv:
                    kv[nk] = val
                continue
            m_inline = re.match(
                r"^(LEITURA\s+ANTERIOR|LEITURA\s+ATUAL|PR[OÓ]XIMA\s+LEITURA|N[\u00ba\u00b0eëo\.]*\s*DE\s*DIAS)\s+(.+)$",
                cleaned_h,
                re.IGNORECASE,
            )
            if m_inline:
                nk = normalize_key(m_inline.group(1))
                val = clean_cell(m_inline.group(2))
                if nk and val and nk not in kv:
                    kv[nk] = val

        if table.headers and table.rows:
            first_row = table.rows[0]
            for h, v in zip(table.headers, first_row):
                nk = normalize_key(h)
                val = clean_cell(v)
                if nk and val and nk not in kv:
                    kv[nk] = val
        if len(table.headers) == 2:
            for row in table.rows:
                if len(row) >= 2:
                    nk = normalize_key(row[0])
                    val = clean_cell(row[1])
                    if nk and val and nk not in kv:
                        kv[nk] = val
    return kv


def _kv_lookup(kv: dict[str, str], keys: tuple[str, ...], exclude: tuple[str, ...] = ()) -> str | None:
    for k, v in kv.items():
        if any(ex in k for ex in exclude):
            continue
        if any(candidate in k for candidate in keys):
            return v
    return None


def _extract_ref_from_three_date_table(tables: list[ExtractedTable]) -> tuple[str | None, str | None, str | None]:
    """Extrai (emissao, referencia, vencimento) de tabelas de 3 células da Enel CE:
    - | 14/11/2026 | 11/2026 | 10/12/2026 | (emissão, referência, vencimento)
    - | 11/2023    | 05/12/2023 | R$ 148,15 | (referência, vencimento, total a pagar)
    """
    for table in tables:
        candidate_rows = [table.headers] + table.rows[:2]
        for cells in candidate_rows:
            if len(cells) != 3:
                continue
            d0 = parse_br_date(cells[0])
            ref1 = parse_referencia(cells[1])
            d2 = parse_br_date(cells[2])
            if d0 and ref1 and d2:
                return d0, cells[1], d2
            ref0 = parse_referencia(cells[0])
            d1 = parse_br_date(cells[1])
            v2 = parse_br_float(cells[2])
            if ref0 and d1 and v2 is not None:
                return None, cells[0], d1
    return None, None, None


def _extract_header_fields(
    doc: ExtractedDoclingDocument,
    classified_tables: list[tuple[ExtractedTable, str]],
) -> FaturaRecord:
    text = f"{doc.plain_text}\n{doc.markdown}"
    ascii_text = strip_accents(text)
    kv = _extract_kv_from_summary_tables(classified_tables)
    t_emissao, t_ref_raw, t_venc = _extract_ref_from_three_date_table([t for t, _ in classified_tables])

    # UC / Instalação
    uc = _kv_lookup(
        kv,
        (
            "n do cliente",
            "no do cliente",
            "do cliente",
            "numero do cliente",
            "codigo do cliente",
            "unidade consumidora",
            "instalacao",
            "uc",
        ),
        exclude=("classificacao",),
    )
    if uc:
        m_uc = re.search(r"(\d[\d\.\-/]{4,18}\d)", uc)
        uc = re.sub(r"[^\d\-]", "", m_uc.group(1)) if m_uc else clean_cell(uc)
    if not uc:
        # Formato Enel CE NF3-e: "UC\n\n10424178 / 57157582" (pega a primeira = UC/Instalação)
        uc = _search_first(
            ascii_text,
            [
                r"\bUC\s*\n+\s*(\d{5,14})(?:\s*/\s*\d{5,14})?",
                r"(?:n[oº°e]?\s*do\s*cliente|numero\s*do\s*cliente|codigo\s*do\s*cliente|unidade\s*consumidora|instalacao)\s*[:#\-]?\s*(\d{5,14}(?:-\d)?)",
            ],
        )

    # Referência (MM/YYYY)
    ref_raw = _kv_lookup(kv, ("referencia", "mes ano", "conta mes", "competencia"))
    if not ref_raw:
        ref_raw = _search_first(
            ascii_text,
            [
                r"(?:mes\s*/\s*ano|referencia|conta\s*mes|competencia|ref\.?)\s*[:\-]?\s*([A-Za-z]{3,9}[/\-\s]\d{2,4}|\d{2}/\d{4})",
                r"INSTALACAO\s*/\s*MES/ANO[\s\S]{0,60}?\b((?:0[1-9]|1[0-2])/20\d{2})\b",
            ],
        )
    referencia = parse_referencia(ref_raw)
    if not referencia and t_ref_raw:
        ref_raw = t_ref_raw
        referencia = parse_referencia(ref_raw)

    # Vencimento
    venc_raw = _kv_lookup(kv, ("vencimento",))
    if not venc_raw:
        venc_raw = _search_first(
            ascii_text,
            [
                r"(?:data\s*(?:de\s*)?)?vencimento\s*[:\-]?\s*(\d{2}/\d{2}/\d{2,4})",
                r"VENCIMENTO[\s\S]{0,50}?\b(\d{2}/\d{2}/20\d{2})\b",
            ],
        )
    data_vencimento = parse_br_date(venc_raw) or t_venc

    # Emissão
    emissao_raw = _kv_lookup(kv, ("emissao",))
    if not emissao_raw:
        emissao_raw = _search_first(
            ascii_text,
            [r"(?:data\s*de\s*)?emissao\s*[:\-]?\s*(\d{2}/\d{2}/\d{2,4})"],
        )
    data_emissao = parse_br_date(emissao_raw) or t_emissao

    # Datas de leitura e dias
    leitura_ant_raw = _kv_lookup(kv, ("leitura anterior",)) or _search_first(
        ascii_text,
        [r"leitura\s*anterior\s*[:\-]?\s*(\d{2}/\d{2}/\d{2,4})"],
    )
    leitura_atu_raw = _kv_lookup(kv, ("leitura atual",)) or _search_first(
        ascii_text,
        [r"leitura\s*atual\s*[:\-]?\s*(\d{2}/\d{2}/\d{2,4})"],
    )
    prox_leitura_raw = _kv_lookup(kv, ("proxima leitura",)) or _search_first(
        ascii_text,
        [r"proxima\s*leitura\s*[:\-]?\s*(\d{2}/\d{2}/\d{2,4})"],
    )

    dias_raw = _kv_lookup(kv, ("n dias", "ne de dias", "no de dias", "de dias", "dias fatur", "dias de consumo")) or _search_first(
        ascii_text,
        [
            r"(?:n[oº°e]?\s*de\s*dias|dias\s*faturados|dias\s*de\s*consumo)\s*[:\-]?\s*(\d{1,2})\b",
        ],
    )
    dias_faturamento = parse_br_int(dias_raw)

    # Valor total
    valor_raw = _kv_lookup(kv, ("total a pagar", "valor a pagar", "valor total", "total da fatura"))
    if not valor_raw:
        valor_raw = _search_first(
            ascii_text,
            [
                r"(?:total\s*a\s*pagar|valor\s*a\s*pagar|total\s*da\s*fatura|valor\s*do\s*documento|valor\s*total)\s*[:\-]?\s*(?:R\$\s*)?([\d\.]+,\d{2})",
                r"TOTAL\s+A\s+PAGAR[\s\S]{0,40}?R\$\s*([\d\.]+,\d{2})",
            ],
        )
    valor_total = parse_br_float(valor_raw)

    # Cliente / CPF-CNPJ / Endereço
    cliente_nome = _kv_lookup(
        kv,
        ("titular", "pagador", "nome", "cliente"),
        exclude=("n do", "no do", "do cliente", "numero", "codigo", "uc"),
    ) or _search_first(
        text,
        [
            r"(?:PAGADOR|Titular|Cliente|Nome)\s*[:\-]\s*([^\n\|]{3,80})",
        ],
    )
    cpf_cnpj = _search_first(
        ascii_text,
        [
            r"CPF\s*/\s*CNPJ\s*[:\-]?\s*([\d\.\-\/\*\s]{11,24}?)(?=\s+(?:CEP|INSC)|\n|$)",
            r"(?:CPF\s*/?\s*CNPJ|CNPJ\s*/?\s*CPF|CPF)\s*[:\-]?\s*([\d\.\-\/\*]{11,18})",
        ],
    )
    endereco = _search_first(
        text,
        [
            r"(?:Endere[cç]o|Local\s*de\s*Consumo)\s*[:\-]\s*([^\n\|]{5,120})",
        ],
    )
    if not endereco and cliente_nome:
        # Formato Enel CE NF3-e: prefere o endereço completo do bloco do titular (com CEP + CPF/CNPJ)
        # em vez do endereço abreviado do boleto (PAGADOR: ...)
        escaped_name = re.escape(cliente_nome.strip())
        candidates: list[str] = []
        for m in re.finditer(
            rf"(?<!PAGADOR:\s){escaped_name}\s+([^\n]{{8,160}}?)\s+(?:CEP:\s*\d{{5}}-\d{{3}}|CPF/CNPJ)",
            text,
            re.IGNORECASE,
        ):
            cand = clean_cell(m.group(1))
            if cand:
                candidates.append(cand)
        if candidates:
            # Escolhe o endereço completo (mais detalhado) entre as ocorrências da fatura
            endereco = max(candidates, key=len)
        else:
            endereco = _search_first(
                text,
                [rf"{escaped_name}\s+([^\n]{{8,140}}?)\s+(?:CPF/CNPJ|CEP:)"],
            )

    # Classe / Fornecimento / Modalidade
    classe_val = _kv_lookup(kv, ("classificacao da unidade", "classe"))
    if classe_val:
        m_cls = re.search(r"\b(RESIDENCIAL|COMERCIAL|RURAL|INDUSTRIAL|PODER\s+PUBLICO)\b", strip_accents(classe_val), re.I)
        classe = m_cls.group(1) if m_cls else classe_val.split()[0]
    else:
        classe = _search_first(
            ascii_text,
            [
                r"(?:Classe\s*/?\s*Subclasse|Classe)\s*[:\-]?\s*([A-Za-z\s]{3,30}?)(?:\s*[/\|\n]|$)",
                r"\b(RESIDENCIAL|COMERCIAL|RURAL|INDUSTRIAL|PODER PUBLICO)\b",
            ],
        )

    subclasse = _search_first(
        ascii_text,
        [
            r"\b(B[123]\s+[A-Z\-]+)\b",
            r"Subclasse\s*[:\-]?\s*([A-Za-z0-9\s\-]{3,40}?)(?:\s*[\|\n]|$)",
        ],
    )
    tipo_fornecimento = _kv_lookup(kv, ("tipo de fornecimento",)) or _search_first(
        ascii_text,
        [r"\b(MONOFASICO|BIFASICO|TRIFASICO)\b"],
    )
    if tipo_fornecimento:
        tipo_fornecimento = strip_accents(tipo_fornecimento).upper()

    modalidade_tarifaria = _search_first(
        ascii_text,
        [
            r"(?:Modalidade\s*Tarifaria|Modalidade)\s*[:\-]?\s*([A-Za-z\s]{3,30}?)(?:\s*[\|\n]|$)",
            r"\b(CONVENCIONAL|TARIFA BRANCA|BRANCA|HOROSSAZONAL AZUL|HOROSSAZONAL VERDE)\b",
        ],
    )
    if not modalidade_tarifaria and re.search(r"RESIDENCIAL-CONV\.", ascii_text, re.I):
        modalidade_tarifaria = "CONVENCIONAL"

    # Bandeira tarifária (suporta formato Enel CE "Band. Tarif.: Amarela : 16/09 - 30/09 Verde : 01/10 - 15/10")
    bandeira = _search_first(
        ascii_text,
        [
            r"Band\.\s*Tarif\.?\s*:\s*([^\n]{3,70}?)(?=\s+Encontra-se|\s+Informacoes|\s+Energia|\n|$)",
            r"Bandeira\s*(?:Tarifaria)?\s*[:\-]?\s*(Verde|Amarela|Vermelha(?:\s*Patamar\s*[12]|\s*P[12])?|Escassez\s*Hidrica)",
        ],
    )
    if bandeira:
        # Normaliza nomes de bandeiras detectadas na string
        found_flags = re.findall(
            r"\b(Verde|Amarela|Vermelha(?:\s*Patamar\s*[12]|\s*P[12])?|Escassez\s*Hidrica)\b",
            bandeira,
            re.IGNORECASE,
        )
        if found_flags:
            dedup_flags: list[str] = []
            for fl in found_flags:
                cap = fl.title()
                if cap not in dedup_flags:
                    dedup_flags.append(cap)
            bandeira = " / ".join(dedup_flags)

    # Nota fiscal / Chave de acesso NF3-e / Código de barras ou boleto
    nf_num = _search_first(
        ascii_text,
        [
            r"NOTA\s+FISCAL\s+N[oº°e\.]*\s*[:\-]?\s*(\d{4,12})",
            r"(?:Nota\s*Fiscal|NF3-?e)\s*(?:n[oº°e]?\.?)?\s*[:\-]?\s*(\d{4,12})",
        ],
    )
    nf_serie = _search_first(
        ascii_text,
        [r"Serie\s*[:\-]?\s*([A-Za-z0-9]{1,8})\b"],
    )
    chave_nf3e_raw = _search_first(
        ascii_text,
        [r"Chave\s*de\s*Acesso(?:\s*NF3-?e)?\s*[:\-]?\s*\n*\s*([\d\s]{44,65})"],
    )
    chave_acesso_nf3e = re.sub(r"\s+", "", chave_nf3e_raw) if chave_nf3e_raw else None
    if chave_acesso_nf3e and len(chave_acesso_nf3e) != 44:
        m44 = re.search(r"\d{44}", chave_acesso_nf3e)
        chave_acesso_nf3e = m44.group(0) if m44 else None

    codigo_barras_raw = _search_first(
        ascii_text,
        [
            r"\b(83\d{9}[\s\-]?\d[\s\-]+\d{11}[\s\-]?\d[\s\-]+\d{11}[\s\-]?\d[\s\-]+\d{11}[\s\-]?\d)\b",
            r"\b(\d{5}\.\d{5}\s+\d{5}\.\d{6}\s+\d{5}\.\d{6}\s+\d\s+\d{14})\b",
        ],
    )
    codigo_barras = clean_cell(codigo_barras_raw) if codigo_barras_raw else None

    # Métricas solares no texto corrido (inclui MENSAGENS IMPORTANTES da Enel CE)
    consumo_kwh = parse_br_float(
        _search_first(
            ascii_text,
            [r"Consumo\s*(?:Ativo|Total|Faturado)?\s*[:\-]?\s*([\d\.,]+)\s*kWh"],
        )
    )
    energia_injetada_kwh = parse_br_float(
        _search_first(
            ascii_text,
            [
                r"Energia\s*(?:Ativa\s*)?Injetada(?:\s*(?:HFP|HP|SCEE|GD|mPT|oUC))?(?:\s*no\s*mes)?\s*[:\-]?\s*([\d\.,]+)\s*kWh",
            ],
        )
    )
    energia_compensada_kwh = parse_br_float(
        _search_first(
            ascii_text,
            [
                r"Saldo\s*utilizado\s*no\s*mes\s*[:\-]?\s*([\d\.,]+)\s*kWh",
                r"Energia\s*(?:Ativa\s*)?Compensada(?:\s*(?:SCEE|GD))?\s*[:\-]?\s*([\d\.,]+)\s*kWh",
            ],
        )
    )
    saldo_creditos_kwh = parse_br_float(
        _search_first(
            ascii_text,
            [
                r"Saldo\s*(?:Atualizado|Atual|Acumulado|de\s*Creditos|KWh|em\s*Energia)(?:\s*(?:GD|SCEE|Ativo))?\s*[:\-]?\s*([\d\.,]+)\s*kWh",
                r"Creditos\s*Acumulados\s*[:\-]?\s*([\d\.,]+)\s*kWh",
            ],
        )
    )
    creditos_a_expirar_kwh = parse_br_float(
        _search_first(
            ascii_text,
            [
                r"Creditos?\s*a\s*Expirar(?:\s*(?:no\s*proximo\s*mes|em\s*30\s*dias))?\s*[:\-]?\s*([\d\.,]+)\s*kWh",
            ],
        )
    )

    fatura_id = f"{uc}_{referencia}" if uc and referencia else f"pdf_{doc.arquivo_hash[:12]}"
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    return FaturaRecord(
        fatura_id=fatura_id,
        arquivo_pdf=doc.arquivo_pdf,
        arquivo_hash=doc.arquivo_hash,
        processado_em=now_iso,
        uc=uc,
        cliente_nome=cliente_nome,
        cpf_cnpj=cpf_cnpj,
        endereco=endereco,
        classe=classe.upper() if classe else None,
        subclasse=subclasse,
        tipo_fornecimento=tipo_fornecimento,
        modalidade_tarifaria=modalidade_tarifaria.upper() if modalidade_tarifaria else None,
        referencia=referencia,
        referencia_original=ref_raw,
        data_emissao=data_emissao,
        data_vencimento=data_vencimento,
        data_leitura_anterior=parse_br_date(leitura_ant_raw),
        data_leitura_atual=parse_br_date(leitura_atu_raw),
        data_proxima_leitura=parse_br_date(prox_leitura_raw),
        dias_faturamento=dias_faturamento,
        valor_total=valor_total,
        consumo_kwh=consumo_kwh,
        energia_injetada_kwh=energia_injetada_kwh,
        energia_compensada_kwh=energia_compensada_kwh,
        saldo_creditos_kwh=saldo_creditos_kwh,
        creditos_a_expirar_kwh=creditos_a_expirar_kwh,
        bandeira_tarifaria=bandeira,
        nota_fiscal_numero=nf_num,
        nota_fiscal_serie=nf_serie,
        chave_acesso_nf3e=chave_acesso_nf3e,
        codigo_barras=codigo_barras,
    )


def _cluster_spans_by_row(spans: list[TextSpan], y_tol: float = 2.2) -> list[list[TextSpan]]:
    """Agrupa spans de texto em linhas visuais ordenadas de cima para baixo e da esquerda para a direita."""
    if not spans:
        return []
    ordered = sorted(spans, key=lambda s: (-s.y_center, s.l))
    rows: list[list[TextSpan]] = []
    current_row: list[TextSpan] = [ordered[0]]
    current_y = ordered[0].y_center

    for span in ordered[1:]:
        if abs(span.y_center - current_y) <= y_tol:
            current_row.append(span)
        else:
            rows.append(sorted(current_row, key=lambda s: s.l))
            current_row = [span]
            current_y = span.y_center
    rows.append(sorted(current_row, key=lambda s: s.l))
    return rows


def _extract_enel_nf3e_from_spans(
    spans: list[TextSpan],
    fatura: FaturaRecord,
) -> tuple[
    list[ItemFaturaRecord],
    list[LeituraRecord],
    list[HistoricoConsumoRecord],
    list[TributoRecord],
]:
    """Extrator geométrico para o quadro NF3-e da Enel Ceará quando o Docling classifica a região central como imagem."""
    p1 = [s for s in spans if s.page == 1]
    if not p1:
        return [], [], [], []

    def _find_anchor(keyword: str, x_min: float = 0.0, x_max: float = 9999.0) -> TextSpan | None:
        norm_kw = normalize_key(keyword)
        for s in p1:
            if x_min <= s.l <= x_max and norm_kw in normalize_key(s.text):
                return s
        return None

    desc_anchor = _find_anchor("DESCRICAO DO FATURAMENTO")
    itens_hdr = _find_anchor("Itens de Fatura", x_max=120.0)
    trib_anchor = _find_anchor("TRIBUTOS BASE", x_min=330.0)
    hist_anchor = _find_anchor("CONSUMO / kWh", x_min=440.0)
    equip_anchor = _find_anchor("EQUIPAMENTOS DE MEDICAO", x_max=200.0)
    med_anchor = _find_anchor("DADOS DE MEDICAO", x_max=250.0)

    if not any((desc_anchor, itens_hdr, trib_anchor, hist_anchor, equip_anchor, med_anchor)):
        return [], [], [], []

    itens: list[ItemFaturaRecord] = []
    tributos: list[TributoRecord] = []
    historico: list[HistoricoConsumoRecord] = []
    leituras: list[LeituraRecord] = []

    # --- 1. DESCRIÇÃO DO FATURAMENTO (Itens de Fatura) ---
    if itens_hdr or desc_anchor:
        y_top = (itens_hdr.y_center if itens_hdr else desc_anchor.y_center) - 5.5
        stop_spans = [
            s
            for s in p1
            if s.l < 140.0
            and s.y_center < y_top
            and any(
                k in normalize_key(s.text)
                for k in ("subtotal faturamento", "subtotal outros", "equipamentos de medicao")
            )
        ]
        y_bottom = max((s.y_center for s in stop_spans), default=y_top - 120.0) + 1.5
        item_spans = [s for s in p1 if s.l < 345.0 and y_bottom <= s.y_center <= y_top]

        ordem = 0
        for row in _cluster_spans_by_row(item_spans, y_tol=2.2):
            desc_parts: list[str] = []
            unidade: str | None = None
            quantidade: float | None = None
            tarifa_unit: float | None = None
            valor_total: float | None = None
            pis_cofins: float | None = None
            icms_tokens: list[str] = []
            tarifa_st: float | None = None

            for sp in row:
                txt = clean_cell(sp.text)
                if not txt:
                    continue
                if sp.l < 130.0:
                    # Quando descrição longa funde com "kWh" no fim
                    m_kwh = re.match(r"^(.+?)\s+(kWh|KW|UN)\b$", txt, re.IGNORECASE)
                    if m_kwh and sp.r >= 132.0:
                        desc_parts.append(m_kwh.group(1).strip())
                        unidade = m_kwh.group(2)
                    else:
                        desc_parts.append(txt)
                elif sp.l < 146.0:
                    unidade = txt
                elif sp.l < 178.0:
                    quantidade = parse_br_float(txt)
                elif sp.l < 204.0:
                    tarifa_unit = parse_br_float(txt)
                elif sp.l < 234.0:
                    valor_total = parse_br_float(txt)
                elif sp.l < 256.0:
                    pis_cofins = parse_br_float(txt)
                elif sp.l < 316.0:
                    icms_tokens.extend(txt.split())
                else:
                    tarifa_st = parse_br_float(txt)

            descricao = " ".join(desc_parts).strip()
            norm_desc = normalize_key(descricao)
            if not descricao or norm_desc in {
                "total",
                "subtotal faturamento",
                "subtotal outros",
                "itens de fatura",
                "com tributos",
                "icms",
                "icms r",
                "unit r",
            }:
                continue
            if valor_total is None and quantidade is None:
                continue

            base_icms = parse_br_float(icms_tokens[0]) if len(icms_tokens) >= 1 else None
            aliq_icms = parse_br_float(icms_tokens[1]) if len(icms_tokens) >= 2 else None
            val_icms = parse_br_float(icms_tokens[2]) if len(icms_tokens) >= 3 else None

            ordem += 1
            itens.append(
                ItemFaturaRecord(
                    fatura_id=fatura.fatura_id,
                    uc=fatura.uc,
                    referencia=fatura.referencia,
                    arquivo_pdf=fatura.arquivo_pdf,
                    ordem=ordem,
                    descricao=descricao,
                    categoria=_categorize_item(descricao, valor_total),
                    unidade=unidade,
                    quantidade=quantidade,
                    tarifa_unitaria=tarifa_unit,
                    tarifa_sem_tributos=tarifa_st,
                    valor_total=valor_total,
                    base_icms=base_icms,
                    aliquota_icms=aliq_icms,
                    valor_icms=val_icms,
                    pis_cofins=pis_cofins,
                )
            )

    # --- 2. TRIBUTOS (bloco central x=345..448) ---
    if trib_anchor:
        y_top = trib_anchor.y_center - 8.0
        y_bottom = y_top - 45.0
        trib_spans = [s for s in p1 if 345.0 <= s.l < 448.0 and y_bottom <= s.y_center <= y_top]
        for row in _cluster_spans_by_row(trib_spans, y_tol=2.0):
            name_parts: list[str] = []
            nums: list[float] = []
            for sp in row:
                if sp.l < 378.0:
                    name_parts.append(clean_cell(sp.text))
                else:
                    for tok in sp.text.split():
                        val = parse_br_float(tok)
                        if val is not None:
                            nums.append(val)
            raw_name = re.sub(r"\s+", "", " ".join(name_parts)).upper()
            if not any(t in raw_name for t in ("ICMS", "PIS", "COFINS")):
                continue
            if "PIS" in raw_name and "PASEP" in raw_name:
                trib_name = "PIS/PASEP"
            elif "COFINS" in raw_name:
                trib_name = "COFINS"
            elif "ICMS" in raw_name:
                trib_name = "ICMS"
            else:
                trib_name = raw_name

            tributos.append(
                TributoRecord(
                    fatura_id=fatura.fatura_id,
                    uc=fatura.uc,
                    referencia=fatura.referencia,
                    arquivo_pdf=fatura.arquivo_pdf,
                    tributo=trib_name,
                    base_calculo=nums[0] if len(nums) >= 1 else None,
                    aliquota_pct=nums[1] if len(nums) >= 2 else None,
                    valor=nums[2] if len(nums) >= 3 else None,
                )
            )

    # --- 3. HISTÓRICO DE CONSUMO (bloco direito x >= 448) ---
    if hist_anchor:
        y_top = hist_anchor.y_center - 16.0
        y_bottom = y_top - 105.0
        hist_spans = [s for s in p1 if s.l >= 448.0 and y_bottom <= s.y_center <= y_top]
        for row in _cluster_spans_by_row(hist_spans, y_tol=2.2):
            mes_orig: str | None = None
            consumo: float | None = None
            dias: int | None = None
            for sp in row:
                txt = clean_cell(sp.text)
                if sp.l < 480.0:
                    if parse_referencia(txt):
                        mes_orig = txt
                elif sp.l < 514.0:
                    consumo = parse_br_float(txt)
                elif sp.l < 530.0:
                    dias = parse_br_int(txt)
            if mes_orig and consumo is not None:
                mes_ref = parse_referencia(mes_orig)
                media = round(consumo / dias, 2) if dias and dias > 0 else None
                historico.append(
                    HistoricoConsumoRecord(
                        fatura_id=fatura.fatura_id,
                        uc=fatura.uc,
                        referencia_fatura=fatura.referencia,
                        arquivo_pdf=fatura.arquivo_pdf,
                        mes_referencia=mes_ref,
                        mes_original=mes_orig,
                        consumo_kwh=consumo,
                        dias=dias,
                        media_diaria_kwh=media,
                    )
                )

    # --- 4. LEITURAS DO MEDIDOR (DADOS DE MEDIÇÃO / EQUIPAMENTOS DE MEDIÇÃO) ---
    if med_anchor:
        y_top = med_anchor.y_center - 15.0
        y_bottom = y_top - 45.0
        med_spans = [s for s in p1 if s.l < 260.0 and y_bottom <= s.y_center <= y_top]
        for row in _cluster_spans_by_row(med_spans, y_tol=2.2):
            joined = " ".join(clean_cell(s.text) for s in row)
            if any(h in normalize_key(joined) for h in ("grandezas", "tarifarios", "anterior atual")):
                continue
            m_row = re.match(
                r"^(\S+)\s+(.+?)\s+(HFP|HP|HR|UNICO|PONTA|FORA\s+PONTA)\s+([\d\.,]+)\s+([\d\.,]+)\s+([\d\.,]+)\s+([\d\.,]+)",
                joined,
                re.IGNORECASE,
            )
            if m_row:
                leituras.append(
                    LeituraRecord(
                        fatura_id=fatura.fatura_id,
                        uc=fatura.uc,
                        referencia=fatura.referencia,
                        arquivo_pdf=fatura.arquivo_pdf,
                        medidor=m_row.group(1),
                        grandeza=m_row.group(2).strip(),
                        posto_horario=m_row.group(3).upper(),
                        leitura_anterior=parse_br_float(m_row.group(4)),
                        leitura_atual=parse_br_float(m_row.group(5)),
                        constante_multiplicacao=parse_br_float(m_row.group(6)),
                        medido_kwh=parse_br_float(m_row.group(7)),
                        faturado_kwh=parse_br_float(m_row.group(7)),
                    )
                )

    if not leituras and equip_anchor:
        y_top = equip_anchor.y_center - 10.0
        y_bottom = y_top - 30.0
        eq_spans = [s for s in p1 if s.l < 350.0 and y_bottom <= s.y_center <= y_top]
        for row in _cluster_spans_by_row(eq_spans, y_tol=2.2):
            joined = " ".join(clean_cell(s.text) for s in row)
            m_eq = re.match(
                r"^(\S+)\s+(HFP|HP|HR|UNICO)\s+\d{2}/\d{2}/\d{4}\s+([\d\.,]+)\s+\d{2}/\d{2}/\d{4}\s+([\d\.,]+)\s+([\d\.,]+)\s+([\d\.,]+)",
                joined,
                re.IGNORECASE,
            )
            if m_eq:
                leituras.append(
                    LeituraRecord(
                        fatura_id=fatura.fatura_id,
                        uc=fatura.uc,
                        referencia=fatura.referencia,
                        arquivo_pdf=fatura.arquivo_pdf,
                        medidor=m_eq.group(1),
                        grandeza="ENERGIA ATIVA - KWH",
                        posto_horario=m_eq.group(2).upper(),
                        leitura_anterior=parse_br_float(m_eq.group(3)),
                        leitura_atual=parse_br_float(m_eq.group(4)),
                        constante_multiplicacao=parse_br_float(m_eq.group(5)),
                        medido_kwh=parse_br_float(m_eq.group(6)),
                        faturado_kwh=parse_br_float(m_eq.group(6)),
                    )
                )

    return itens, leituras, historico, tributos


def _parse_itens_fatura(
    table: ExtractedTable,
    fatura: FaturaRecord,
    start_order: int,
) -> list[ItemFaturaRecord]:
    norm_headers = [normalize_key(h) for h in table.headers]
    idx_desc = _find_col_index(norm_headers, ("itens", "item", "descricao", "discriminacao", "produto", "faturamento"))
    if idx_desc is None:
        idx_desc = 0
    idx_unid = _find_col_index(norm_headers, ("unid", "un", "medida"))
    idx_qtd = _find_col_index(norm_headers, ("quant", "qtd", "qtde", "consumo kwh"))
    idx_tarifa = _find_col_index(norm_headers, ("tarifa", "preco unit", "vlr unit", "valor unit"), exclude=("sem trib", "s trib"))
    idx_tarifa_st = _find_col_index(norm_headers, ("tarifa sem", "tarifa s trib", "sem trib"))
    idx_valor = _find_col_index(norm_headers, ("valor r", "valor total", "valor", "total"), exclude=("unit", "icms", "pis", "cofins"))
    idx_base_icms = _find_col_index(norm_headers, ("base icms", "bc icms", "base calc"))
    idx_aliq_icms = _find_col_index(norm_headers, ("aliq", "% icms", "icms %"))
    idx_val_icms = _find_col_index(norm_headers, ("valor icms", "vlr icms", "icms r", "icms"), exclude=("base", "bc", "aliq", "%"))
    idx_pis_cofins = _find_col_index(norm_headers, ("pis", "cofins"))

    records: list[ItemFaturaRecord] = []
    ordem = start_order
    for row in table.rows:
        if idx_desc >= len(row):
            continue
        descricao = clean_cell(row[idx_desc])
        if not descricao:
            continue
        desc_norm = normalize_key(descricao)
        if desc_norm in {"total", "subtotal", "total a pagar", "valor total", "itens de fatura", "descricao"}:
            continue

        def _get(idx: int | None) -> str:
            if idx is None or idx >= len(row):
                return ""
            return clean_cell(row[idx])

        valor_total = parse_br_float(_get(idx_valor))
        quantidade = parse_br_float(_get(idx_qtd))
        if valor_total is None and quantidade is None:
            continue

        ordem += 1
        records.append(
            ItemFaturaRecord(
                fatura_id=fatura.fatura_id,
                uc=fatura.uc,
                referencia=fatura.referencia,
                arquivo_pdf=fatura.arquivo_pdf,
                ordem=ordem,
                descricao=descricao,
                categoria=_categorize_item(descricao, valor_total),
                unidade=_get(idx_unid) or None,
                quantidade=quantidade,
                tarifa_unitaria=parse_br_float(_get(idx_tarifa)),
                tarifa_sem_tributos=parse_br_float(_get(idx_tarifa_st)),
                valor_total=valor_total,
                base_icms=parse_br_float(_get(idx_base_icms)),
                aliquota_icms=parse_br_float(_get(idx_aliq_icms)),
                valor_icms=parse_br_float(_get(idx_val_icms)),
                pis_cofins=parse_br_float(_get(idx_pis_cofins)),
            )
        )
    return records


def _parse_leituras(table: ExtractedTable, fatura: FaturaRecord) -> list[LeituraRecord]:
    norm_headers = [normalize_key(h) for h in table.headers]
    idx_medidor = _find_col_index(norm_headers, ("medidor", "equipamento", "n medidor"))
    idx_grandeza = _find_col_index(norm_headers, ("grandeza", "registrador", "descricao", "energia", "tipo"))
    idx_posto = _find_col_index(norm_headers, ("posto", "horario"))
    idx_ant = _find_col_index(norm_headers, ("leitura anterior", "anterior"))
    idx_atu = _find_col_index(norm_headers, ("leitura atual", "atual"))
    idx_const = _find_col_index(norm_headers, ("const", "fator", "mult"))
    idx_medido = _find_col_index(
        norm_headers,
        ("medido", "diferenca", "consumo", "kwh"),
        exclude=("faturad", "medidor"),
    )
    idx_faturado = _find_col_index(norm_headers, ("faturad",))

    records: list[LeituraRecord] = []
    for row in table.rows:
        def _get(idx: int | None) -> str:
            if idx is None or idx >= len(row):
                return ""
            return clean_cell(row[idx])

        # Ignora linhas que contêm datas no lugar de leituras numéricas (ex.: tabela DATAS DE LEITURA)
        ant_str = _get(idx_ant)
        atu_str = _get(idx_atu)
        if parse_br_date(ant_str) or parse_br_date(atu_str):
            continue

        leitura_ant = parse_br_float(ant_str)
        leitura_atu = parse_br_float(atu_str)
        medido = parse_br_float(_get(idx_medido))
        faturado = parse_br_float(_get(idx_faturado))
        if leitura_ant is None and leitura_atu is None and medido is None and faturado is None:
            continue

        const_val = parse_br_float(_get(idx_const))
        if medido is None and leitura_ant is not None and leitura_atu is not None and leitura_atu >= leitura_ant:
            mult = const_val if const_val and const_val > 0 else 1.0
            medido = round((leitura_atu - leitura_ant) * mult, 3)

        records.append(
            LeituraRecord(
                fatura_id=fatura.fatura_id,
                uc=fatura.uc,
                referencia=fatura.referencia,
                arquivo_pdf=fatura.arquivo_pdf,
                medidor=_get(idx_medidor) or None,
                grandeza=_get(idx_grandeza) or None,
                posto_horario=_get(idx_posto) or "UNICO",
                leitura_anterior=leitura_ant,
                leitura_atual=leitura_atu,
                constante_multiplicacao=const_val if const_val is not None else 1.0,
                medido_kwh=medido,
                faturado_kwh=faturado,
            )
        )
    return records


def _parse_creditos_gd_table(table: ExtractedTable, fatura: FaturaRecord) -> list[CreditoGDRecord]:
    norm_headers = [normalize_key(h) for h in table.headers]
    idx_uc = _find_col_index(norm_headers, ("uc", "instalacao", "unidade", "cliente"))
    idx_papel = _find_col_index(norm_headers, ("papel", "tipo", "modalidade", "funcao"))
    idx_inj = _find_col_index(norm_headers, ("injetad", "gerad"))
    idx_ativa = _find_col_index(norm_headers, ("ativa", "consumo"))
    idx_comp = _find_col_index(norm_headers, ("compensad", "utilizad"))
    idx_saldo_ant = _find_col_index(norm_headers, ("saldo anterior",))
    idx_saldo_atu = _find_col_index(norm_headers, ("saldo atual", "saldo acumulado", "saldo"), exclude=("anterior",))
    idx_expirados = _find_col_index(norm_headers, ("expirado",), exclude=("a expirar",))
    idx_a_expirar = _find_col_index(norm_headers, ("a expirar", "expirar", "30 dias"))
    idx_rateio = _find_col_index(norm_headers, ("rateio", "participacao", "%"))

    records: list[CreditoGDRecord] = []
    for row in table.rows:
        def _get(idx: int | None) -> str:
            if idx is None or idx >= len(row):
                return ""
            return clean_cell(row[idx])

        inj = parse_br_float(_get(idx_inj))
        ativa = parse_br_float(_get(idx_ativa))
        comp = parse_br_float(_get(idx_comp))
        saldo_ant = parse_br_float(_get(idx_saldo_ant))
        saldo_atu = parse_br_float(_get(idx_saldo_atu))
        exp = parse_br_float(_get(idx_expirados))
        a_exp = parse_br_float(_get(idx_a_expirar))
        rateio = parse_br_float(_get(idx_rateio))

        if all(v is None for v in (inj, ativa, comp, saldo_ant, saldo_atu, exp, a_exp)):
            continue

        papel_raw = normalize_key(_get(idx_papel))
        if "gerad" in papel_raw:
            papel = "geradora"
        elif "benef" in papel_raw or "receb" in papel_raw:
            papel = "beneficiaria"
        else:
            papel = papel_raw or "desconhecido"

        records.append(
            CreditoGDRecord(
                fatura_id=fatura.fatura_id,
                uc=fatura.uc,
                referencia=fatura.referencia,
                arquivo_pdf=fatura.arquivo_pdf,
                uc_origem_destino=_get(idx_uc) or fatura.uc,
                papel_uc=papel,
                energia_injetada_kwh=inj,
                energia_ativa_kwh=ativa,
                energia_compensada_kwh=comp,
                saldo_anterior_kwh=saldo_ant,
                saldo_atual_kwh=saldo_atu,
                creditos_expirados_kwh=exp,
                creditos_a_expirar_30d_kwh=a_exp,
                percentual_rateio=rateio,
                texto_bruto=" | ".join(clean_cell(c) for c in row if clean_cell(c)),
            )
        )
    return records


def _parse_historico(table: ExtractedTable, fatura: FaturaRecord) -> list[HistoricoConsumoRecord]:
    norm_headers = [normalize_key(h) for h in table.headers]
    idx_mes = _find_col_index(norm_headers, ("mes", "referencia", "competencia", "periodo"))
    if idx_mes is None:
        idx_mes = 0
    idx_consumo = _find_col_index(norm_headers, ("consumo", "kwh", "energia"), exclude=("media",))
    idx_dias = _find_col_index(norm_headers, ("dias",))
    idx_media = _find_col_index(norm_headers, ("media",))

    if idx_consumo is None and len(table.headers) >= 2:
        idx_consumo = 1

    records: list[HistoricoConsumoRecord] = []
    for row in table.rows:
        if idx_mes >= len(row):
            continue
        mes_orig = clean_cell(row[idx_mes])
        mes_ref = parse_referencia(mes_orig)
        if not mes_ref:
            continue

        def _get(idx: int | None) -> str:
            if idx is None or idx >= len(row):
                return ""
            return clean_cell(row[idx])

        consumo = parse_br_float(_get(idx_consumo))
        dias = parse_br_int(_get(idx_dias))
        media = parse_br_float(_get(idx_media))
        if media is None and consumo is not None and dias and dias > 0:
            media = round(consumo / dias, 2)

        records.append(
            HistoricoConsumoRecord(
                fatura_id=fatura.fatura_id,
                uc=fatura.uc,
                referencia_fatura=fatura.referencia,
                arquivo_pdf=fatura.arquivo_pdf,
                mes_referencia=mes_ref,
                mes_original=mes_orig,
                consumo_kwh=consumo,
                dias=dias,
                media_diaria_kwh=media,
            )
        )
    return records


def _parse_tributos(table: ExtractedTable, fatura: FaturaRecord) -> list[TributoRecord]:
    norm_headers = [normalize_key(h) for h in table.headers]
    idx_trib = _find_col_index(norm_headers, ("tributo", "imposto", "descricao"))
    if idx_trib is None:
        idx_trib = 0
    idx_base = _find_col_index(norm_headers, ("base", "bc"))
    idx_aliq = _find_col_index(norm_headers, ("aliq", "%"))
    idx_val = _find_col_index(norm_headers, ("valor", "vlr", "total"))

    records: list[TributoRecord] = []
    for row in table.rows:
        if idx_trib >= len(row):
            continue
        nome = clean_cell(row[idx_trib])
        if not nome:
            continue
        norm_nome = normalize_key(nome)
        if not any(t in norm_nome for t in ("icms", "pis", "cofins", "iss", "cip")):
            continue

        def _get(idx: int | None) -> str:
            if idx is None or idx >= len(row):
                return ""
            return clean_cell(row[idx])

        records.append(
            TributoRecord(
                fatura_id=fatura.fatura_id,
                uc=fatura.uc,
                referencia=fatura.referencia,
                arquivo_pdf=fatura.arquivo_pdf,
                tributo=nome.upper(),
                base_calculo=parse_br_float(_get(idx_base)),
                aliquota_pct=parse_br_float(_get(idx_aliq)),
                valor=parse_br_float(_get(idx_val)),
            )
        )
    return records


def _build_raw_table_cells(
    classified_tables: list[tuple[ExtractedTable, str]],
    fatura: FaturaRecord,
) -> list[TabelaBrutaCellRecord]:
    cells: list[TabelaBrutaCellRecord] = []
    for table, kind in classified_tables:
        for row_idx, row in enumerate(table.rows):
            for col_idx, val in enumerate(row):
                header = table.headers[col_idx] if col_idx < len(table.headers) else f"col_{col_idx}"
                cells.append(
                    TabelaBrutaCellRecord(
                        fatura_id=fatura.fatura_id,
                        arquivo_pdf=fatura.arquivo_pdf,
                        tabela_indice=table.index,
                        pagina=table.page,
                        linha_indice=row_idx,
                        coluna_indice=col_idx,
                        cabecalho=header,
                        valor=val,
                        tipo_tabela_detectada=kind,
                    )
                )
    return cells


def _reconcile_kpis(
    fatura: FaturaRecord,
    itens: list[ItemFaturaRecord],
    leituras: list[LeituraRecord],
    creditos_gd: list[CreditoGDRecord],
    historico: list[HistoricoConsumoRecord],
    tributos: list[TributoRecord],
) -> None:
    # 0. Referência fallback pelo 1º mês do histórico de consumo
    if fatura.referencia is None and historico and historico[0].mes_referencia:
        fatura.referencia = historico[0].mes_referencia
        fatura.referencia_original = historico[0].mes_original
        if fatura.uc:
            fatura.fatura_id = f"{fatura.uc}_{fatura.referencia}"
            for it in itens:
                it.fatura_id = fatura.fatura_id
                it.referencia = fatura.referencia
            for lt in leituras:
                lt.fatura_id = fatura.fatura_id
                lt.referencia = fatura.referencia
            for gd in creditos_gd:
                gd.fatura_id = fatura.fatura_id
                gd.referencia = fatura.referencia
            for h in historico:
                h.fatura_id = fatura.fatura_id
                h.referencia_fatura = fatura.referencia
            for tr in tributos:
                tr.fatura_id = fatura.fatura_id
                tr.referencia = fatura.referencia

    # 1. Consumo kWh: prioriza leitura do medidor (Energia Ativa) para evitar dupla contagem TE + TUSD
    if fatura.consumo_kwh is None:
        leituras_consumo = [
            lt.medido_kwh
            for lt in leituras
            if lt.medido_kwh is not None
            and lt.grandeza
            and any(k in normalize_key(lt.grandeza) for k in ("ativa", "consumo"))
            and "injet" not in normalize_key(lt.grandeza)
        ]
        if leituras_consumo:
            fatura.consumo_kwh = round(sum(leituras_consumo), 3)
        else:
            consumo_itens = [
                it
                for it in itens
                if it.categoria == "consumo"
                and it.quantidade is not None
                and it.quantidade > 0
                and (it.unidade is None or "kwh" in normalize_key(it.unidade))
            ]
            if consumo_itens:
                # Se houver pares TE + TUSD, soma apenas a componente TE (ou TUSD) para não dobrar o consumo
                te_vals = [it.quantidade for it in consumo_itens if " te" in f" {normalize_key(it.descricao)} "]
                tusd_vals = [it.quantidade for it in consumo_itens if "tusd" in normalize_key(it.descricao)]
                if te_vals and tusd_vals:
                    fatura.consumo_kwh = round(sum(te_vals), 3)
                else:
                    vals = [it.quantidade for it in consumo_itens if it.quantidade is not None]
                    unique_vals = {round(v, 3) for v in vals}
                    fatura.consumo_kwh = max(unique_vals) if len(unique_vals) == 1 else round(sum(vals), 3)

    # 2. Energia injetada kWh
    if fatura.energia_injetada_kwh is None:
        gd_inj = [c.energia_injetada_kwh for c in creditos_gd if c.energia_injetada_kwh is not None]
        if gd_inj:
            fatura.energia_injetada_kwh = round(sum(gd_inj), 3)
        else:
            leituras_inj = [
                lt.medido_kwh
                for lt in leituras
                if lt.medido_kwh is not None
                and lt.grandeza
                and any(k in normalize_key(lt.grandeza) for k in ("injet", "gerac"))
            ]
            if leituras_inj:
                fatura.energia_injetada_kwh = round(sum(leituras_inj), 3)

    # 3. Energia compensada kWh (distingue compensação própria da UC vs saldo total utilizado/transferido pela Geradora)
    comp_itens = [
        it
        for it in itens
        if it.categoria == "energia_injetada_gd"
        and it.quantidade is not None
        and (it.unidade is None or "kwh" in normalize_key(it.unidade))
    ]
    comp_from_items: float | None = None
    if comp_itens:
        te_vals = [abs(it.quantidade) for it in comp_itens if " te" in f" {normalize_key(it.descricao)} "]
        tusd_vals = [abs(it.quantidade) for it in comp_itens if "tusd" in normalize_key(it.descricao)]
        if te_vals and tusd_vals:
            comp_from_items = round(sum(te_vals), 3)
        else:
            vals = [abs(it.quantidade) for it in comp_itens if it.quantidade is not None]
            unique_vals = {round(v, 3) for v in vals}
            comp_from_items = max(unique_vals) if len(unique_vals) == 1 else round(sum(vals), 3)

    saldo_utilizado_pool_kwh: float | None = None
    if (
        (fatura.energia_injetada_kwh or 0.0) > 0
        and fatura.energia_compensada_kwh is not None
        and fatura.consumo_kwh is not None
        and fatura.energia_compensada_kwh > fatura.consumo_kwh + 1.0
        and comp_from_items is not None
        and comp_from_items > 0
    ):
        # Na UC geradora da Enel CE, "Saldo utilizado no mês" soma a compensação própria + créditos transferidos às beneficiárias.
        saldo_utilizado_pool_kwh = fatura.energia_compensada_kwh
        fatura.energia_compensada_kwh = comp_from_items

    if fatura.energia_compensada_kwh is None:
        gd_comp = [c.energia_compensada_kwh for c in creditos_gd if c.energia_compensada_kwh is not None]
        if gd_comp:
            fatura.energia_compensada_kwh = round(sum(gd_comp), 3)
        elif comp_from_items is not None:
            fatura.energia_compensada_kwh = comp_from_items

    # 4. Saldo de créditos GD e créditos a expirar
    if fatura.saldo_creditos_kwh is None:
        saldos = [c.saldo_atual_kwh for c in creditos_gd if c.saldo_atual_kwh is not None]
        if saldos:
            fatura.saldo_creditos_kwh = round(sum(saldos), 3)

    if fatura.creditos_a_expirar_kwh is None:
        expirar = [c.creditos_a_expirar_30d_kwh for c in creditos_gd if c.creditos_a_expirar_30d_kwh is not None]
        if expirar:
            fatura.creditos_a_expirar_kwh = round(sum(expirar), 3)

    # Se não houve tabela específica de GD mas há métricas solares extraídas do texto/itens, registra resumo em creditos_gd
    if not creditos_gd and any(
        v is not None
        for v in (
            fatura.energia_injetada_kwh,
            fatura.energia_compensada_kwh,
            fatura.saldo_creditos_kwh,
        )
    ):
        saldo_anterior_est: float | None = None
        if (
            saldo_utilizado_pool_kwh is not None
            and fatura.saldo_creditos_kwh is not None
            and fatura.energia_injetada_kwh is not None
        ):
            saldo_anterior_est = round(
                max(0.0, fatura.saldo_creditos_kwh - (fatura.energia_injetada_kwh - saldo_utilizado_pool_kwh)),
                2,
            )
        extra_note = (
            f" | Pool utilizado/transferido: {saldo_utilizado_pool_kwh:.2f} kWh"
            if saldo_utilizado_pool_kwh is not None
            else ""
        )
        creditos_gd.append(
            CreditoGDRecord(
                fatura_id=fatura.fatura_id,
                uc=fatura.uc,
                referencia=fatura.referencia,
                arquivo_pdf=fatura.arquivo_pdf,
                uc_origem_destino=fatura.uc,
                papel_uc="geradora" if (fatura.energia_injetada_kwh or 0) > 0 else "beneficiaria",
                energia_injetada_kwh=fatura.energia_injetada_kwh,
                energia_ativa_kwh=fatura.consumo_kwh,
                energia_compensada_kwh=fatura.energia_compensada_kwh,
                saldo_anterior_kwh=saldo_anterior_est,
                saldo_atual_kwh=fatura.saldo_creditos_kwh,
                creditos_a_expirar_30d_kwh=fatura.creditos_a_expirar_kwh,
                texto_bruto=f"Extraído de Mensagens Importantes / itens GD da fatura{extra_note}",
            )
        )

    # 5. Desconto solar em R$ e valor estimado sem solar
    descontos_gd = [
        abs(it.valor_total)
        for it in itens
        if it.categoria == "energia_injetada_gd" and it.valor_total is not None and it.valor_total < 0
    ]
    if descontos_gd:
        fatura.desconto_solar_rs = round(sum(descontos_gd), 2)
        if fatura.valor_total is not None:
            fatura.valor_sem_solar_estimado_rs = round(fatura.valor_total + fatura.desconto_solar_rs, 2)

    # 6. Valor total fallback pela soma dos itens
    if fatura.valor_total is None and itens:
        vals = [it.valor_total for it in itens if it.valor_total is not None]
        if vals:
            fatura.valor_total = round(sum(vals), 2)

    # 7. Status de cobertura da extração
    missing = [field for field in CORE_REQUIRED_FIELDS if getattr(fatura, field) is None]
    fatura.campos_faltantes = ",".join(missing)
    if not missing:
        fatura.status_extracao = "ok"
    elif len(missing) <= 3:
        fatura.status_extracao = "parcial"
    else:
        fatura.status_extracao = "revisar"


def _normalize_address_text(addr: str | None) -> str | None:
    if not addr:
        return None
    cleaned = clean_cell(addr)
    # Remove rótulos de cabeçalho que possam vazar do layout PDF (ex.: "UNIDADE CONSUMIDORA")
    cleaned = re.sub(
        r"\b(?:UNIDADE\s+CONSUMIDORA|INSTALA[CÇ][AÃ]O|CLASSIFICA[CÇ][AÃ]O)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Remove CEP em qualquer posição (ex.: "CEP: 60841-670")
    cleaned = re.sub(r"\bCEP\s*:?\s*\d{5}-?\d{3}\b", " ", cleaned, flags=re.IGNORECASE)
    # Remove números de logradouro duplicados típicos da Enel (ex.: "02450 02450" -> "02450")
    cleaned = re.sub(r"\b(\d{3,6})\s+\1\b", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;-")
    return cleaned.upper() if cleaned else None


def _apply_nf3e_header_spans(fatura: FaturaRecord, spans: list[TextSpan]) -> None:
    """Completa cabeçalho nos layouts Enel CE NF3-e (2023-2026) a partir das coordenadas dos spans da página 1."""
    p1 = [s for s in spans if s.page == 1]
    if not p1:
        return

    # 1. UC / Instalação
    # 1a. Layout 2026-01+: "174419 / 57157544" no bloco do cabeçalho (x ~ 40..290, y ~ 650..734)
    if not fatura.uc:
        pair_spans = [
            s
            for s in p1
            if 40.0 <= s.l <= 290.0
            and 650.0 <= s.t <= 734.0
            and re.fullmatch(r"\d{5,12}\s*/\s*\d{5,12}", clean_cell(s.text))
        ]
        if pair_spans:
            pair_spans.sort(key=lambda s: -s.t)
            fatura.uc = clean_cell(pair_spans[0].text).split("/", 1)[0].strip()

    # 1b. Layout 2023-2024: número isolado em x ~ 195..290, y ~ 710..734
    if not fatura.uc:
        uc_spans = [
            s
            for s in p1
            if 190.0 <= s.l <= 290.0 and 710.0 <= s.t <= 734.0 and re.fullmatch(r"\d{5,12}", clean_cell(s.text))
        ]
        if uc_spans:
            uc_spans.sort(key=lambda s: -s.t)
            fatura.uc = clean_cell(uc_spans[0].text)

    # 2. Linha Referência | Vencimento | Total a Pagar (y ~ 654..730, x <= 290)
    summary_spans = sorted(
        [s for s in p1 if s.l <= 290.0 and 654.0 <= s.t <= 730.0],
        key=lambda s: s.l,
    )
    for sp in summary_spans:
        txt = clean_cell(sp.text)
        if not fatura.referencia and re.fullmatch(r"(?:0[1-9]|1[0-2])/20\d{2}", txt):
            fatura.referencia = parse_referencia(txt)
            fatura.referencia_original = txt
        elif not fatura.data_vencimento and parse_br_date(txt):
            fatura.data_vencimento = parse_br_date(txt)
        elif (fatura.valor_total is None or fatura.valor_total == 0.0) and ("R$" in txt or re.fullmatch(r"[\d\.]+,\d{2}", txt)):
            val = parse_br_float(txt)
            if val is not None:
                fatura.valor_total = val

    # 3. Linha Datas de Leitura & Dias (y ~ 748..766, x >= 310)
    date_spans = sorted(
        [s for s in p1 if s.l >= 310.0 and 748.0 <= s.t <= 766.0],
        key=lambda s: s.l,
    )
    dates_found = [parse_br_date(s.text) for s in date_spans if parse_br_date(s.text)]
    if len(dates_found) >= 2:
        if not fatura.data_leitura_anterior:
            fatura.data_leitura_anterior = dates_found[0]
        if not fatura.data_leitura_atual:
            fatura.data_leitura_atual = dates_found[1]
        if len(dates_found) >= 3 and not fatura.data_proxima_leitura:
            fatura.data_proxima_leitura = dates_found[2]
    if fatura.dias_faturamento is None:
        for sp in date_spans:
            if re.fullmatch(r"\d{1,2}", clean_cell(sp.text)):
                fatura.dias_faturamento = int(clean_cell(sp.text))
                break

    # 4. Endereço completo da instalação (x ~ 40..150, y ~ 721..736 — duas linhas abaixo do nome; exclui coluna x>=180 de rótulos)
    client_norm = normalize_key(fatura.cliente_nome) if fatura.cliente_nome else ""
    addr_spans = sorted(
        [
            s
            for s in p1
            if 40.0 <= s.l <= 150.0
            and 721.0 <= s.t <= 736.5
            and not re.match(
                r"^(CEP|CPF|CNPJ|INSC|UNIDADE\s+CONSUMIDORA|INSTALA[CÇ][AÃ]O|M[EÊ]S/ANO|VENCIMENTO|TOTAL)",
                clean_cell(s.text),
                re.I,
            )
            and (not client_norm or normalize_key(s.text) != client_norm)
        ],
        key=lambda s: (-s.t, s.l),
    )
    if addr_spans:
        candidate = _normalize_address_text(" ".join(clean_cell(s.text) for s in addr_spans))
        if candidate and len(candidate) >= 10:
            # Prefere o endereço do bloco da instalação ao endereço curto de boleto (que termina em CEP sem UF)
            curr = fatura.endereco or ""
            is_curr_boleto = bool(re.search(r"\b\d{5}-\d{3}$", curr)) and " CE" not in curr.upper()
            if not curr or is_curr_boleto or len(candidate) > len(curr):
                fatura.endereco = candidate

    # Atualiza fatura_id se UC e referência foram resolvidos
    if fatura.uc and fatura.referencia:
        fatura.fatura_id = f"{fatura.uc}_{fatura.referencia}"


def parse_enel_ce_document(doc: ExtractedDoclingDocument) -> ParsedInvoiceBundle:
    """Transforma um documento extraído pelo Docling nas tabelas normalizadas da Enel CE."""
    logical_tables = _split_composite_tables(doc.tables)
    classified_tables = [(tbl, classify_table(tbl)) for tbl in logical_tables]
    fatura = _extract_header_fields(doc, classified_tables)

    if doc.text_spans:
        _apply_nf3e_header_spans(fatura, doc.text_spans)
    fatura.endereco = _normalize_address_text(fatura.endereco)

    itens: list[ItemFaturaRecord] = []
    leituras: list[LeituraRecord] = []
    creditos_gd: list[CreditoGDRecord] = []
    historico: list[HistoricoConsumoRecord] = []
    tributos: list[TributoRecord] = []

    for table, kind in classified_tables:
        if kind == "itens_fatura":
            itens.extend(_parse_itens_fatura(table, fatura, start_order=len(itens)))
        elif kind == "leituras":
            leituras.extend(_parse_leituras(table, fatura))
        elif kind == "creditos_gd":
            creditos_gd.extend(_parse_creditos_gd_table(table, fatura))
        elif kind == "historico_consumo":
            historico.extend(_parse_historico(table, fatura))
        elif kind == "tributos":
            tributos.extend(_parse_tributos(table, fatura))

    # Complementa com o extrator geométrico NF3-e da Enel CE (quando a região central foi marcada como Picture pelo Docling)
    if doc.text_spans:
        geo_itens, geo_leituras, geo_hist, geo_trib = _extract_enel_nf3e_from_spans(doc.text_spans, fatura)
        if not itens and geo_itens:
            itens = geo_itens
        if not leituras and geo_leituras:
            leituras = geo_leituras
        if not historico and geo_hist:
            historico = geo_hist
        if not tributos and geo_trib:
            tributos = geo_trib

    _reconcile_kpis(fatura, itens, leituras, creditos_gd, historico, tributos)
    tabelas_brutas = _build_raw_table_cells(classified_tables, fatura)

    return ParsedInvoiceBundle(
        fatura=fatura,
        itens_fatura=itens,
        leituras=leituras,
        creditos_gd=creditos_gd,
        historico_consumo=historico,
        tributos=tributos,
        tabelas_brutas=tabelas_brutas,
    )
