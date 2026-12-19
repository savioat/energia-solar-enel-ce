from __future__ import annotations

import re
import unicodedata
from datetime import datetime

MONTH_PT_TO_NUM: dict[str, int] = {
    "jan": 1,
    "janeiro": 1,
    "fev": 2,
    "fevereiro": 2,
    "mar": 3,
    "marco": 3,
    "abr": 4,
    "abril": 4,
    "mai": 5,
    "maio": 5,
    "jun": 6,
    "junho": 6,
    "jul": 7,
    "julho": 7,
    "ago": 8,
    "agosto": 8,
    "set": 9,
    "setembro": 9,
    "out": 10,
    "outubro": 10,
    "nov": 11,
    "novembro": 11,
    "dez": 12,
    "dezembro": 12,
}

_NUMBER_TOKEN_RE = re.compile(r"^\(?[+-]?\s*(?:R\$\s*)?[\d\.,]+\s*-?\)?%?$")


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_key(text: str) -> str:
    """Normaliza cabeçalhos e rótulos para comparação case/accent-insensitive."""
    cleaned = strip_accents(text or "").lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned).strip()
    return cleaned


def clean_cell(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return re.sub(r"\s+", " ", text)


def parse_br_float(value: object) -> float | None:
    """Converte número no formato brasileiro (1.234,56, -45,67, 45,67-, (45,67), R$ 10,00) em float."""
    raw = clean_cell(value)
    if not raw or raw in {"-", "--", "N/A", "n/a"}:
        return None

    negative = False
    text = raw
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    if text.endswith("-"):
        negative = True
        text = text[:-1].strip()
    if text.startswith("-"):
        negative = True
        text = text[1:].strip()
    elif text.startswith("+"):
        text = text[1:].strip()

    text = re.sub(r"(?i)r\$", "", text)
    text = re.sub(r"(?i)\bkwh\b", "", text)
    text = text.replace("%", "").strip()

    # Mantém apenas dígitos, ponto e vírgula
    match = re.search(r"\d[\d\.,]*", text)
    if not match:
        return None
    token = match.group(0)

    if "," in token and "." in token:
        # Decide pelo último separador
        if token.rfind(",") > token.rfind("."):
            token = token.replace(".", "").replace(",", ".")
        else:
            token = token.replace(",", "")
    elif "," in token:
        # Vírgula como decimal no padrão PT-BR
        if token.count(",") == 1:
            token = token.replace(",", ".")
        else:
            parts = token.split(",")
            token = "".join(parts[:-1]) + "." + parts[-1]
    elif "." in token:
        parts = token.split(".")
        if len(parts) > 2:
            # Ex.: Enel CE imprime "1.315.00" ou "3.124.36" (ponto no milhar E ponto no decimal!)
            if len(parts[-1]) == 2 and all(len(p) == 3 for p in parts[1:-1]):
                token = "".join(parts[:-1]) + "." + parts[-1]
            else:
                # Múltiplos pontos apenas de milhar (ex.: 1.234.567)
                token = "".join(parts)
        elif len(parts[1]) == 3 and len(parts[0]) <= 3:
            # Ex.: 1.250 (milhar em kWh/leituras) — atenção: tarifas raramente usam ponto sem 4+ casas
            token = "".join(parts)

    try:
        result = float(token)
    except ValueError:
        return None
    return -result if negative else result


def parse_br_int(value: object) -> int | None:
    num = parse_br_float(value)
    if num is None:
        return None
    return int(round(num))


def parse_br_date(value: object) -> str | None:
    """Converte DD/MM/YYYY ou DD/MM/YY para YYYY-MM-DD."""
    raw = clean_cell(value)
    if not raw:
        return None

    m4 = re.search(r"\b(\d{2})[/\.-](\d{2})[/\.-](\d{4})\b", raw)
    if m4:
        day, month, year = int(m4.group(1)), int(m4.group(2)), int(m4.group(3))
        try:
            return datetime(year, month, day).strftime("%Y-%m-%d")
        except ValueError:
            return None

    m2 = re.search(r"\b(\d{2})[/\.-](\d{2})[/\.-](\d{2})\b", raw)
    if m2:
        day, month, yy = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        year = 2000 + yy if yy < 70 else 1900 + yy
        try:
            return datetime(year, month, day).strftime("%Y-%m-%d")
        except ValueError:
            return None

    m_iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", raw)
    if m_iso:
        year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return datetime(year, month, day).strftime("%Y-%m-%d")
        except ValueError:
            return None

    return None


def parse_referencia(value: object) -> str | None:
    """Converte MM/YYYY, MMM/YYYY, MMM/YY ou YYYY-MM para YYYY-MM."""
    raw = clean_cell(value)
    if not raw:
        return None

    norm = strip_accents(raw).lower()

    m_iso = re.search(r"\b(20\d{2})[-/](0[1-9]|1[0-2])\b", norm)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}"

    m_num = re.search(r"\b(0?[1-9]|1[0-2])[/\-](20\d{2})\b", norm)
    if m_num:
        return f"{m_num.group(2)}-{int(m_num.group(1)):02d}"

    m_text = re.search(
        r"\b(janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|"
        r"jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[/\-\s\.]*(\d{2,4})\b",
        norm,
    )
    if m_text:
        month = MONTH_PT_TO_NUM[m_text.group(1)]
        year_raw = m_text.group(2)
        year = int(year_raw) if len(year_raw) == 4 else 2000 + int(year_raw)
        if 2000 <= year <= 2099:
            return f"{year:04d}-{month:02d}"

    return None


def looks_like_number(value: object) -> bool:
    raw = clean_cell(value)
    if not raw:
        return False
    return bool(_NUMBER_TOKEN_RE.match(raw))
