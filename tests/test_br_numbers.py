from enel_ce_solar.parsers.br_numbers import (
    normalize_key,
    parse_br_date,
    parse_br_float,
    parse_br_int,
    parse_referencia,
)


def test_parse_br_float_formats():
    assert parse_br_float("1.234,56") == 1234.56
    assert parse_br_float("-245,80") == -245.80
    assert parse_br_float("245,80-") == -245.80
    assert parse_br_float("(98,15)") == -98.15
    assert parse_br_float("R$ 154,32") == 154.32
    assert parse_br_float("0,842310") == 0.84231
    assert parse_br_float("1.250 kWh") == 1250.0
    assert parse_br_float("1.315.00 kWh") == 1315.0
    assert parse_br_float("1.117.78") == 1117.78
    assert parse_br_float("3.124.36") == 3124.36
    assert parse_br_float("-") is None
    assert parse_br_float("") is None


def test_parse_br_int():
    assert parse_br_int("30") == 30
    assert parse_br_int("1.200") == 1200
    assert parse_br_int(None) is None


def test_parse_br_date():
    assert parse_br_date("15/08/2025") == "2025-08-15"
    assert parse_br_date("05/09/25") == "2025-09-05"
    assert parse_br_date("2025-08-15") == "2025-08-15"
    assert parse_br_date("31/02/2025") is None


def test_parse_referencia():
    assert parse_referencia("08/2025") == "2025-08"
    assert parse_referencia("AGO/2025") == "2025-08"
    assert parse_referencia("MAR/25") == "2025-03"
    assert parse_referencia("Março/2025") == "2025-03"
    assert parse_referencia("2025-11") == "2025-11"
    assert parse_referencia("invalido") is None


def test_normalize_key():
    assert normalize_key("Descrição do Faturamento (R$)") == "descricao do faturamento r"
    assert normalize_key("Nº do Cliente") == "no do cliente"
