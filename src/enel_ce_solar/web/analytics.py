from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pandas as pd

from enel_ce_solar.config import PipelineConfig
from enel_ce_solar.exporter import sanitize_address_text

_VALID_REF_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _is_valid_ref(ref: str | None) -> bool:
    return bool(ref and _VALID_REF_RE.match(str(ref).strip()))


def _ref_to_ym(ref: str) -> tuple[int, int]:
    m = _VALID_REF_RE.match(ref.strip())
    if not m:
        raise ValueError(f"Referência inválida: {ref}")
    return int(m.group(1)), int(m.group(2))


def _ym_to_ref(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _generate_month_range(start_ref: str, end_ref: str) -> list[str]:
    """Gera todos os períodos YYYY-MM em ordem cronológica contínua, inclusive meses sem dados."""
    if not (_is_valid_ref(start_ref) and _is_valid_ref(end_ref)):
        return []
    sy, sm = _ref_to_ym(start_ref)
    ey, em = _ref_to_ym(end_ref)
    if (sy, sm) > (ey, em):
        return []
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(_ym_to_ref(y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _next_month(ref: str) -> str:
    y, m = _ref_to_ym(ref)
    m += 1
    if m > 12:
        m = 1
        y += 1
    return _ym_to_ref(y, m)


def _prev_year_month(ref: str) -> str:
    y, m = _ref_to_ym(ref)
    return _ym_to_ref(y - 1, m)


def _month_index(ref: str) -> int:
    y, m = _ref_to_ym(ref)
    return y * 12 + (m - 1)


def _canonicalize_df_addresses(df_faturas: pd.DataFrame) -> pd.DataFrame:
    """Garante exatamente um endereço canônico por UC, mesmo ao ler arquivos Parquet antigos."""
    if df_faturas.empty or "uc" not in df_faturas.columns or "endereco" not in df_faturas.columns:
        return df_faturas

    out = df_faturas.copy()
    out["endereco"] = out["endereco"].map(lambda v: sanitize_address_text(_str_or_none(v)))
    by_uc: dict[str, list[str]] = {}
    for _, row in out.iterrows():
        uc_val = _str_or_none(row.get("uc"))
        addr_val = _str_or_none(row.get("endereco"))
        if uc_val and addr_val:
            by_uc.setdefault(uc_val, []).append(addr_val)

    canonical_by_uc: dict[str, str] = {}
    for uc_val, candidates in by_uc.items():
        counts = Counter(candidates)
        non_boleto = [
            addr
            for addr in counts
            if not (bool(re.search(r"\b\d{5}-\d{3}$", addr)) and " CE" not in addr.upper())
        ]
        pool = non_boleto or list(counts.keys())
        canonical_by_uc[uc_val] = max(
            pool,
            key=lambda a: (
                " CE" in a.upper(),
                counts[a],
                len(a),
            ),
        )

    if canonical_by_uc:
        uc_series = out["uc"].map(lambda v: _str_or_none(v) or "")
        mapped = uc_series.map(canonical_by_uc)
        out["endereco"] = mapped.where(mapped.notna(), out["endereco"])
    return out


def _load_table(config: PipelineConfig, name: str) -> pd.DataFrame:
    parquet_path = config.parquet_dir / f"{name}.parquet"
    csv_path = config.csv_dir / f"{name}.csv"
    if parquet_path.exists():
        return pd.read_parquet(parquet_path)
    if csv_path.exists():
        return pd.read_csv(csv_path)
    return pd.DataFrame()


def _uc_roles_path(config: PipelineConfig) -> Path:
    return config.output_dir / "uc_roles.json"


def load_uc_roles(config: PipelineConfig) -> dict[str, dict[str, Any]]:
    path = _uc_roles_path(config)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_uc_role(
    config: PipelineConfig,
    uc: str,
    *,
    papel: str = "auto",
    apelido: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Persiste papel manual ('geradora', 'beneficiaria', 'auto') e apelido opcional de uma UC."""
    if papel not in {"geradora", "beneficiaria", "auto"}:
        raise ValueError("Papel inválido. Use 'geradora', 'beneficiaria' ou 'auto'.")

    config.output_dir.mkdir(parents=True, exist_ok=True)
    roles = load_uc_roles(config)
    key = str(uc).strip()
    existing = dict(roles.get(key) or {})

    if papel == "auto":
        existing.pop("papel", None)
    else:
        existing["papel"] = papel

    if apelido is not None:
        cleaned_nick = apelido.strip()
        if cleaned_nick:
            existing["apelido"] = cleaned_nick
        else:
            existing.pop("apelido", None)

    if existing:
        roles[key] = existing
    else:
        roles.pop(key, None)

    path = _uc_roles_path(config)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(roles, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return roles


def _num(value: Any, default: float | None = None) -> float | None:
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
        f = float(value)
        return default if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return default


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def _pct_change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or abs(previous) < 1e-9:
        return None
    return round(((current - previous) / abs(previous)) * 100.0, 2)


def _round_opt(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None


def _resolve_uc_roles(
    df_faturas: pd.DataFrame,
    manual_roles: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Determina o papel efetivo (geradora/beneficiaria) de cada UC combinando override manual e detecção automática."""
    resolved: dict[str, dict[str, Any]] = {}
    if df_faturas.empty or "uc" not in df_faturas.columns:
        return resolved

    for uc_val, grp in df_faturas.groupby(df_faturas["uc"].fillna("").astype(str)):
        uc_key = uc_val.strip()
        if not uc_key:
            continue
        inj_sum = sum(_num(v, 0.0) or 0.0 for v in grp.get("energia_injetada_kwh", []))
        comp_sum = sum(_num(v, 0.0) or 0.0 for v in grp.get("energia_compensada_kwh", []))
        auto_papel = "geradora" if inj_sum > 0 else ("beneficiaria" if comp_sum > 0 else "consumidora")

        manual = manual_roles.get(uc_key) or {}
        manual_papel = manual.get("papel")
        papel_efetivo = manual_papel if manual_papel in {"geradora", "beneficiaria"} else auto_papel

        enderecos = [str(e).strip() for e in grp.get("endereco", pd.Series(dtype="string")).dropna().unique() if str(e).strip()]
        resolved[uc_key] = {
            "uc": uc_key,
            "papel": papel_efetivo,
            "papel_origem": "manual" if manual_papel in {"geradora", "beneficiaria"} else "auto",
            "apelido": manual.get("apelido") or "",
            "endereco": enderecos[0] if enderecos else None,
        }
    return resolved


def _build_gd_allocation(
    df_period: pd.DataFrame,
    uc_roles: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compara os créditos disponibilizados pela UC Geradora com o consumo (% e kWh) de cada UC."""
    if df_period.empty or "uc" not in df_period.columns:
        return {
            "geradoras": [],
            "disponibilizado_geradora_kwh": 0.0,
            "total_gasto_ucs_kwh": 0.0,
            "taxa_aproveitamento_pct": None,
            "saldo_liquido_periodo_kwh": 0.0,
            "ucs": [],
            "monthly_balance": [],
        }

    geradoras = sorted(
        uc for uc, meta in uc_roles.items() if meta.get("papel") == "geradora"
    )
    geradoras_set = set(geradoras)

    # Totais por UC no período
    uc_rows: list[dict[str, Any]] = []
    disponibilizado_total = 0.0
    total_gasto_ucs = 0.0

    for uc_val, grp in df_period.groupby(df_period["uc"].fillna("").astype(str)):
        uc_key = uc_val.strip()
        if not uc_key:
            continue
        meta = uc_roles.get(uc_key) or {"papel": "beneficiaria", "papel_origem": "auto", "apelido": "", "endereco": None}
        is_gen = uc_key in geradoras_set

        grp_sorted = grp.sort_values("referencia", na_position="last")
        inj = round(sum(_num(v, 0.0) or 0.0 for v in grp_sorted.get("energia_injetada_kwh", [])), 2)
        comp = round(sum(_num(v, 0.0) or 0.0 for v in grp_sorted.get("energia_compensada_kwh", [])), 2)
        cons = round(sum(_num(v, 0.0) or 0.0 for v in grp_sorted.get("consumo_kwh", [])), 2)
        econ = round(sum(_num(v, 0.0) or 0.0 for v in grp_sorted.get("desconto_solar_rs", [])), 2)
        pago = round(sum(_num(v, 0.0) or 0.0 for v in grp_sorted.get("valor_total", [])), 2)
        ultimo_saldo = None
        if "saldo_creditos_kwh" in grp_sorted.columns:
            non_null_saldos = grp_sorted["saldo_creditos_kwh"].dropna()
            if not non_null_saldos.empty:
                ultimo_saldo = _num(non_null_saldos.iloc[-1])

        if is_gen:
            disponibilizado_total = round(disponibilizado_total + inj, 2)
        total_gasto_ucs = round(total_gasto_ucs + comp, 2)

        uc_rows.append(
            {
                "uc": uc_key,
                "apelido": meta.get("apelido") or "",
                "endereco": meta.get("endereco"),
                "papel": meta.get("papel") or "beneficiaria",
                "papel_origem": meta.get("papel_origem") or "auto",
                "is_geradora": is_gen,
                "qtd_faturas": int(len(grp_sorted)),
                "consumo_kwh": cons,
                "energia_injetada_kwh": inj,
                "creditos_gastos_kwh": comp,
                "cobertura_solar_pct": round((comp / cons) * 100.0, 2) if cons > 0 else 0.0,
                "economia_solar_rs": econ,
                "valor_pago_rs": pago,
                "saldo_creditos_atual_kwh": _round_opt(ultimo_saldo, 2),
                "pct_sobre_geradora": None,
                "pct_sobre_total_gasto": None,
            }
        )

    # Calcula percentuais de cada UC em relação à geradora e ao total compensado
    for row in uc_rows:
        if disponibilizado_total > 0:
            row["pct_sobre_geradora"] = round((row["creditos_gastos_kwh"] / disponibilizado_total) * 100.0, 2)
        if total_gasto_ucs > 0:
            row["pct_sobre_total_gasto"] = round((row["creditos_gastos_kwh"] / total_gasto_ucs) * 100.0, 2)

    # Ordena: UC Geradora primeiro, depois maior gasto de créditos
    uc_rows.sort(key=lambda r: (not r["is_geradora"], -r["creditos_gastos_kwh"], r["uc"]))

    # Balanço mês a mês
    monthly_balance: list[dict[str, Any]] = []
    for ref_val, grp in df_period.groupby(df_period["referencia"].fillna("").astype(str)):
        ref_key = ref_val.strip()
        if not ref_key:
            continue
        disp_mes = 0.0
        gasto_mes = 0.0
        per_uc: list[dict[str, Any]] = []

        for _, row in grp.iterrows():
            uc_key = _str_or_none(row.get("uc")) or ""
            if not uc_key:
                continue
            meta = uc_roles.get(uc_key) or {}
            is_gen = uc_key in geradoras_set
            inj = _num(row.get("energia_injetada_kwh"), 0.0) or 0.0
            comp = _num(row.get("energia_compensada_kwh"), 0.0) or 0.0
            if is_gen:
                disp_mes = round(disp_mes + inj, 2)
            gasto_mes = round(gasto_mes + comp, 2)
            per_uc.append(
                {
                    "uc": uc_key,
                    "apelido": meta.get("apelido") or "",
                    "is_geradora": is_gen,
                    "energia_injetada_kwh": round(inj, 2),
                    "creditos_gastos_kwh": round(comp, 2),
                    "pct_sobre_geradora": None,
                    "pct_sobre_total_gasto": None,
                }
            )

        for item in per_uc:
            if disp_mes > 0:
                item["pct_sobre_geradora"] = round((item["creditos_gastos_kwh"] / disp_mes) * 100.0, 2)
            if gasto_mes > 0:
                item["pct_sobre_total_gasto"] = round((item["creditos_gastos_kwh"] / gasto_mes) * 100.0, 2)

        per_uc.sort(key=lambda x: (not x["is_geradora"], -x["creditos_gastos_kwh"], x["uc"]))
        monthly_balance.append(
            {
                "referencia": ref_key,
                "disponibilizado_geradora_kwh": disp_mes,
                "total_gasto_ucs_kwh": gasto_mes,
                "taxa_aproveitamento_pct": round((gasto_mes / disp_mes) * 100.0, 2) if disp_mes > 0 else None,
                "saldo_liquido_kwh": round(disp_mes - gasto_mes, 2),
                "ucs": per_uc,
            }
        )

    monthly_balance.sort(key=lambda m: m["referencia"])

    taxa_aproveitamento = (
        round((total_gasto_ucs / disponibilizado_total) * 100.0, 2)
        if disponibilizado_total > 0
        else None
    )

    return {
        "geradoras": geradoras,
        "disponibilizado_geradora_kwh": disponibilizado_total,
        "total_gasto_ucs_kwh": total_gasto_ucs,
        "taxa_aproveitamento_pct": taxa_aproveitamento,
        "saldo_liquido_periodo_kwh": round(disponibilizado_total - total_gasto_ucs, 2),
        "ucs": uc_rows,
        "monthly_balance": monthly_balance,
    }


def _build_chart_monthly_series(
    fdf: pd.DataFrame,
    timeline_refs: list[str],
) -> list[dict[str, Any]]:
    """Agrega as faturas filtradas por YYYY-MM em ordem cronológica contínua (incluindo meses sem dados)."""
    if not timeline_refs:
        return []

    by_ref: dict[str, dict[str, Any]] = {}
    if not fdf.empty and "referencia" in fdf.columns:
        for ref_val, grp in fdf.groupby(fdf["referencia"].fillna("").astype(str)):
            ref_key = ref_val.strip()
            if not _is_valid_ref(ref_key):
                continue
            pago = round(sum(_num(v, 0.0) or 0.0 for v in grp.get("valor_total", [])), 2)
            desc = round(sum(_num(v, 0.0) or 0.0 for v in grp.get("desconto_solar_rs", [])), 2)
            sem_solar_vals = []
            by_uc_month: dict[str, dict[str, Any]] = {}
            for _, r in grp.iterrows():
                vp = _num(r.get("valor_total"), 0.0) or 0.0
                ds = _num(r.get("desconto_solar_rs"), 0.0) or 0.0
                vs = _num(r.get("valor_sem_solar_estimado_rs"))
                vs_val = vs if vs is not None else round(vp + ds, 2)
                sem_solar_vals.append(vs_val)

                u_key = _str_or_none(r.get("uc"))
                if u_key:
                    c_u = _num(r.get("consumo_kwh"))
                    cp_u = _num(r.get("energia_compensada_kwh"))
                    ij_u = _num(r.get("energia_injetada_kwh"))
                    sd_u = _num(r.get("saldo_creditos_kwh"))
                    cur = by_uc_month.setdefault(
                        u_key,
                        {
                            "valor_total": 0.0,
                            "desconto_solar_rs": 0.0,
                            "valor_sem_solar_estimado_rs": 0.0,
                            "consumo_kwh": 0.0,
                            "energia_compensada_kwh": 0.0,
                            "energia_injetada_kwh": 0.0,
                            "saldo_creditos_kwh": None,
                        },
                    )
                    cur["valor_total"] = round(cur["valor_total"] + vp, 2)
                    cur["desconto_solar_rs"] = round(cur["desconto_solar_rs"] + ds, 2)
                    cur["valor_sem_solar_estimado_rs"] = round(cur["valor_sem_solar_estimado_rs"] + vs_val, 2)
                    if c_u is not None:
                        cur["consumo_kwh"] = round(cur["consumo_kwh"] + c_u, 2)
                    if cp_u is not None:
                        cur["energia_compensada_kwh"] = round(cur["energia_compensada_kwh"] + cp_u, 2)
                    if ij_u is not None:
                        cur["energia_injetada_kwh"] = round(cur["energia_injetada_kwh"] + ij_u, 2)
                    if sd_u is not None:
                        cur["saldo_creditos_kwh"] = round(sd_u, 2)
            sem_solar = round(sum(sem_solar_vals), 2)

            cons_vals = [_num(v) for v in grp.get("consumo_kwh", [])]
            cons_valid = [v for v in cons_vals if v is not None]
            comp_vals = [_num(v) for v in grp.get("energia_compensada_kwh", [])]
            comp_valid = [v for v in comp_vals if v is not None]
            inj_vals = [_num(v) for v in grp.get("energia_injetada_kwh", [])]
            inj_valid = [v for v in inj_vals if v is not None]

            consumo = round(sum(cons_valid), 2) if cons_valid else None
            compensada = round(sum(comp_valid), 2) if comp_valid else None
            injetada = round(sum(inj_valid), 2) if inj_valid else None
            ucs_no_mes = sorted({str(u).strip() for u in grp.get("uc", pd.Series(dtype="string")).dropna() if str(u).strip()})

            by_ref[ref_key] = {
                "qtd_faturas": int(len(grp)),
                "qtd_ucs": len(ucs_no_mes),
                "ucs": ucs_no_mes,
                "by_uc": by_uc_month,
                "valor_total": pago,
                "desconto_solar_rs": desc,
                "valor_sem_solar_estimado_rs": sem_solar,
                "economia_pct": round((desc / sem_solar) * 100.0, 2) if sem_solar > 0 else 0.0,
                "consumo_kwh": consumo,
                "energia_compensada_kwh": compensada,
                "energia_injetada_kwh": injetada,
                "taxa_compensacao_pct": (
                    round((compensada / consumo) * 100.0, 2)
                    if consumo and consumo > 0 and compensada is not None
                    else None
                ),
                "custo_kwh_real": round(pago / consumo, 4) if consumo and consumo > 0 else None,
            }

    series: list[dict[str, Any]] = []
    economia_acumulada = 0.0
    prev_with_data: dict[str, Any] | None = None

    for ref in timeline_refs:
        agg = by_ref.get(ref)
        if agg is None:
            series.append(
                {
                    "referencia": ref,
                    "has_data": False,
                    "qtd_faturas": 0,
                    "qtd_ucs": 0,
                    "ucs": [],
                    "by_uc": {},
                    "valor_total": None,
                    "desconto_solar_rs": None,
                    "valor_sem_solar_estimado_rs": None,
                    "economia_pct": None,
                    "economia_acumulada_rs": economia_acumulada,
                    "consumo_kwh": None,
                    "energia_compensada_kwh": None,
                    "energia_injetada_kwh": None,
                    "taxa_compensacao_pct": None,
                    "custo_kwh_real": None,
                    "delta_valor_rs": None,
                    "delta_valor_pct": None,
                    "delta_consumo_kwh": None,
                    "delta_consumo_pct": None,
                }
            )
            continue

        economia_acumulada = round(economia_acumulada + agg["desconto_solar_rs"], 2)
        entry = {
            "referencia": ref,
            "has_data": True,
            **agg,
            "economia_acumulada_rs": economia_acumulada,
            "delta_valor_rs": (
                round(agg["valor_total"] - prev_with_data["valor_total"], 2)
                if prev_with_data is not None
                else None
            ),
            "delta_valor_pct": (
                _pct_change(agg["valor_total"], prev_with_data["valor_total"])
                if prev_with_data is not None
                else None
            ),
            "delta_consumo_kwh": (
                round(agg["consumo_kwh"] - prev_with_data["consumo_kwh"], 2)
                if prev_with_data is not None
                and agg["consumo_kwh"] is not None
                and prev_with_data["consumo_kwh"] is not None
                else None
            ),
            "delta_consumo_pct": (
                _pct_change(agg["consumo_kwh"], prev_with_data["consumo_kwh"])
                if prev_with_data is not None
                else None
            ),
        }
        series.append(entry)
        prev_with_data = entry

    return series


def _linear_slope_kwh_per_month(points: list[tuple[int, float]]) -> float | None:
    """Regressão linear simples (kWh/mês) usando índice inteiro de mês para respeitar lacunas."""
    if len(points) < 2:
        return None
    n = len(points)
    mean_x = sum(x for x, _ in points) / n
    mean_y = sum(y for _, y in points) / n
    denom = sum((x - mean_x) ** 2 for x, _ in points)
    if denom < 1e-9:
        return 0.0
    num = sum((x - mean_x) * (y - mean_y) for x, y in points)
    return round(num / denom, 2)


def _classify_trend(pct_change: float | None, threshold_pct: float = 5.0) -> str:
    if pct_change is None:
        return "estavel"
    if pct_change >= threshold_pct:
        return "alta"
    if pct_change <= -threshold_pct:
        return "queda"
    return "estavel"


def _build_consumption_analysis(
    df_faturas_scope: pd.DataFrame,
    df_hist_scope: pd.DataFrame,
    *,
    start_ref: str | None = None,
    end_ref: str | None = None,
) -> dict[str, Any]:
    """Constrói o tabelão de evolução do consumo (matriz Ano×Mês + série contínua), tendências, YoY e projeção."""
    empty_result: dict[str, Any] = {
        "min_ref": None,
        "max_ref": None,
        "total_meses_periodo": 0,
        "meses_com_dados": 0,
        "meses_sem_dados": 0,
        "year_month_matrix": [],
        "timeline_rows": [],
        "trend_summary": {
            "tendencia_geral": "insuficiente",
            "media_ultimos_3m_kwh": None,
            "media_3m_anteriores_kwh": None,
            "variacao_3m_pct": None,
            "inclinacao_kwh_mes": None,
            "yoy_ano_atual": None,
            "maior_mes_consumo": None,
            "menor_mes_consumo": None,
        },
        "next_month_projection": None,
    }

    # 1. Consolida consumo por (uc, YYYY-MM): fatura real tem precedência sobre historico_consumo
    uc_month_consumption: dict[tuple[str, str], float] = {}
    month_financials: dict[str, dict[str, float]] = {}

    if not df_hist_scope.empty and "mes_referencia" in df_hist_scope.columns:
        hdf = df_hist_scope.dropna(subset=["mes_referencia", "consumo_kwh"]).copy()
        if not hdf.empty:
            hdf = hdf.sort_values(by=["mes_referencia", "referencia_fatura"], na_position="last")
            for _, row in hdf.iterrows():
                ref = _str_or_none(row.get("mes_referencia"))
                uc_val = _str_or_none(row.get("uc")) or "_default"
                cons = _num(row.get("consumo_kwh"))
                if ref and _is_valid_ref(ref) and cons is not None:
                    uc_month_consumption[(uc_val, ref)] = cons

    if not df_faturas_scope.empty and "referencia" in df_faturas_scope.columns:
        for _, row in df_faturas_scope.iterrows():
            ref = _str_or_none(row.get("referencia"))
            if not ref or not _is_valid_ref(ref):
                continue
            uc_val = _str_or_none(row.get("uc")) or "_default"
            cons = _num(row.get("consumo_kwh"))
            if cons is not None:
                uc_month_consumption[(uc_val, ref)] = cons

            fin = month_financials.setdefault(
                ref,
                {
                    "valor_pago_rs": 0.0,
                    "desconto_solar_rs": 0.0,
                    "energia_compensada_kwh": 0.0,
                    "consumo_faturas_kwh": 0.0,
                    "qtd_faturas": 0,
                },
            )
            fin["valor_pago_rs"] = round(fin["valor_pago_rs"] + (_num(row.get("valor_total"), 0.0) or 0.0), 2)
            fin["desconto_solar_rs"] = round(
                fin["desconto_solar_rs"] + (_num(row.get("desconto_solar_rs"), 0.0) or 0.0), 2
            )
            fin["energia_compensada_kwh"] = round(
                fin["energia_compensada_kwh"] + (_num(row.get("energia_compensada_kwh"), 0.0) or 0.0), 2
            )
            if cons is not None:
                fin["consumo_faturas_kwh"] = round(fin["consumo_faturas_kwh"] + cons, 2)
            fin["qtd_faturas"] += 1

    # Agrega por YYYY-MM em todo o escopo (necessário para YoY mesmo com filtro de período)
    all_month_cons: dict[str, float] = {}
    all_month_ucs: dict[str, int] = {}
    all_month_by_uc: dict[str, dict[str, float]] = {}
    for (uc_val, ref), cons in uc_month_consumption.items():
        all_month_cons[ref] = round(all_month_cons.get(ref, 0.0) + cons, 2)
        all_month_ucs[ref] = all_month_ucs.get(ref, 0) + 1
        if uc_val != "_default":
            all_month_by_uc.setdefault(ref, {})[uc_val] = round(cons, 2)

    # Inclui meses que possam ter fatura mas sem consumo_kwh numérico
    all_known_refs = sorted(set(all_month_cons.keys()) | set(month_financials.keys()))
    if not all_known_refs:
        return empty_result

    # Determina intervalo visível (respeita start_ref / end_ref quando informados)
    visible_refs_seed = [
        r
        for r in all_known_refs
        if (not start_ref or r >= start_ref) and (not end_ref or r <= end_ref)
    ]
    if not visible_refs_seed:
        return empty_result

    range_start = start_ref if (start_ref and _is_valid_ref(start_ref)) else visible_refs_seed[0]
    range_end = end_ref if (end_ref and _is_valid_ref(end_ref)) else visible_refs_seed[-1]
    if range_start > range_end:
        range_start, range_end = visible_refs_seed[0], visible_refs_seed[-1]

    continuous_refs = _generate_month_range(range_start, range_end)
    if not continuous_refs:
        return empty_result

    # Detecta se há múltiplas UCs ativas recentemente para sinalizar meses parciais (ex.: mês corrente com apenas parte das UCs faturadas)
    recent_uc_counts = [
        all_month_ucs.get(ref, 0)
        for ref in continuous_refs
        if all_month_ucs.get(ref, 0) > 0
    ][-6:]
    if len(recent_uc_counts) >= 2:
        sorted_counts = sorted(recent_uc_counts)
        typical_active_ucs = sorted_counts[len(sorted_counts) // 2]
    elif recent_uc_counts:
        typical_active_ucs = recent_uc_counts[0]
    else:
        typical_active_ucs = 1

    # 2. Série cronológica contínua (todos os YYYY-MM, inclusive sem dados)
    timeline_rows: list[dict[str, Any]] = []
    recent_non_null_cons: list[float] = []
    prev_cons: float | None = None

    for ref in continuous_refs:
        y, m = _ref_to_ym(ref)
        cons = all_month_cons.get(ref)
        fin = month_financials.get(ref)
        has_data = cons is not None or fin is not None
        prev_year_ref = _prev_year_month(ref)
        prev_year_cons = all_month_cons.get(prev_year_ref)

        if cons is not None:
            recent_non_null_cons.append(cons)
            mm3 = round(sum(recent_non_null_cons[-3:]) / len(recent_non_null_cons[-3:]), 2)
            mm6 = round(sum(recent_non_null_cons[-6:]) / len(recent_non_null_cons[-6:]), 2)
            mom_kwh = round(cons - prev_cons, 2) if prev_cons is not None else None
            mom_pct = _pct_change(cons, prev_cons) if prev_cons is not None else None
            yoy_kwh = round(cons - prev_year_cons, 2) if prev_year_cons is not None else None
            yoy_pct = _pct_change(cons, prev_year_cons) if prev_year_cons is not None else None
            # Tendência do mês: prioriza desvio contra média móvel 3M quando já há histórico; fallback MoM
            if len(recent_non_null_cons) >= 3:
                base_ref = sum(recent_non_null_cons[-4:-1]) / len(recent_non_null_cons[-4:-1])
                tendencia = _classify_trend(_pct_change(cons, base_ref), threshold_pct=5.0)
            else:
                tendencia = _classify_trend(mom_pct, threshold_pct=5.0)
            prev_cons = cons
        else:
            mm3 = None
            mm6 = None
            mom_kwh = None
            mom_pct = None
            yoy_kwh = None
            yoy_pct = None
            tendencia = "sem_dados"

        qtd_ucs_ref = all_month_ucs.get(ref, 0)
        is_parcial = bool(typical_active_ucs >= 2 and 0 < qtd_ucs_ref < typical_active_ucs)
        timeline_rows.append(
            {
                "referencia": ref,
                "ano": y,
                "mes": m,
                "has_data": has_data,
                "qtd_ucs": qtd_ucs_ref,
                "is_parcial": is_parcial,
                "consumo_kwh": cons,
                "consumo_por_uc": all_month_by_uc.get(ref, {}),
                "media_movel_3m_kwh": mm3,
                "media_movel_6m_kwh": mm6,
                "variacao_mom_kwh": mom_kwh,
                "variacao_mom_pct": mom_pct,
                "mesmo_mes_ano_anterior_kwh": prev_year_cons,
                "variacao_yoy_kwh": yoy_kwh,
                "variacao_yoy_pct": yoy_pct,
                "tendencia": tendencia,
                "valor_pago_rs": fin["valor_pago_rs"] if fin else None,
                "desconto_solar_rs": fin["desconto_solar_rs"] if fin else None,
                "energia_compensada_kwh": fin["energia_compensada_kwh"] if fin else None,
            }
        )

    # 3. Tabelão Matriz Ano × Mês (cobre todos os anos no intervalo contínuo)
    years = sorted({row["ano"] for row in timeline_rows})
    year_month_map: dict[int, dict[str, float | None]] = {
        y: {f"{mm:02d}": None for mm in range(1, 13)} for y in years
    }
    year_month_ucs: dict[int, dict[str, int]] = {
        y: {f"{mm:02d}": 0 for mm in range(1, 13)} for y in years
    }
    for row in timeline_rows:
        mm_key = f"{row['mes']:02d}"
        year_month_map[row["ano"]][mm_key] = row["consumo_kwh"]
        year_month_ucs[row["ano"]][mm_key] = row["qtd_ucs"]

    # Para o primeiro ano visível, também permite comparar com o ano anterior no escopo completo se existir
    all_years_lookup: dict[int, dict[str, float]] = {}
    for ref, cons in all_month_cons.items():
        yy, mm = _ref_to_ym(ref)
        all_years_lookup.setdefault(yy, {})[f"{mm:02d}"] = cons

    year_month_matrix: list[dict[str, Any]] = []
    for y in years:
        meses_dict = year_month_map[y]
        non_null_vals = [v for v in meses_dict.values() if v is not None]
        total_y = round(sum(non_null_vals), 2) if non_null_vals else 0.0
        media_y = round(total_y / len(non_null_vals), 2) if non_null_vals else None

        prev_y_map = all_years_lookup.get(y - 1, {})
        common_months = [
            mm for mm, val in meses_dict.items() if val is not None and mm in prev_y_map
        ]
        if common_months:
            sum_curr = sum(meses_dict[mm] for mm in common_months if meses_dict[mm] is not None)
            sum_prev = sum(prev_y_map[mm] for mm in common_months)
            delta_yoy_kwh = round(sum_curr - sum_prev, 2)
            delta_yoy_pct = _pct_change(sum_curr, sum_prev)
        else:
            delta_yoy_kwh = None
            delta_yoy_pct = None

        year_month_matrix.append(
            {
                "ano": y,
                "meses": meses_dict,
                "qtd_ucs_por_mes": year_month_ucs[y],
                "total_kwh": total_y,
                "media_mensal_kwh": media_y,
                "meses_com_dados": len(non_null_vals),
                "delta_ano_anterior_kwh": delta_yoy_kwh,
                "delta_ano_anterior_pct": delta_yoy_pct,
                "meses_comparados_yoy": len(common_months),
            }
        )

    # 4. Resumo de Tendências (evita distorção por último mês ainda parcial quando há várias UCs)
    valid_points = [r for r in timeline_rows if r["consumo_kwh"] is not None]
    model_points = list(valid_points)
    trailing_partial_row: dict[str, Any] | None = None
    if len(model_points) >= 4 and model_points[-1].get("is_parcial"):
        trailing_partial_row = model_points.pop()

    meses_com_dados = sum(1 for r in timeline_rows if r["has_data"])
    meses_sem_dados = len(timeline_rows) - meses_com_dados

    if len(model_points) >= 6:
        last_3 = [r["consumo_kwh"] for r in model_points[-3:] if r["consumo_kwh"] is not None]
        prev_3 = [r["consumo_kwh"] for r in model_points[-6:-3] if r["consumo_kwh"] is not None]
        media_ult_3 = round(sum(last_3) / len(last_3), 2)
        media_ant_3 = round(sum(prev_3) / len(prev_3), 2)
        var_3m_pct = _pct_change(media_ult_3, media_ant_3)
        tendencia_geral = _classify_trend(var_3m_pct, threshold_pct=5.0)
    elif len(model_points) >= 2:
        half = max(1, len(model_points) // 2)
        last_vals = [r["consumo_kwh"] for r in model_points[-half:] if r["consumo_kwh"] is not None]
        prev_vals = [r["consumo_kwh"] for r in model_points[:-half] if r["consumo_kwh"] is not None]
        media_ult_3 = round(sum(last_vals) / len(last_vals), 2)
        media_ant_3 = round(sum(prev_vals) / len(prev_vals), 2) if prev_vals else None
        var_3m_pct = _pct_change(media_ult_3, media_ant_3)
        tendencia_geral = _classify_trend(var_3m_pct, threshold_pct=5.0)
    else:
        media_ult_3 = model_points[-1]["consumo_kwh"] if model_points else None
        media_ant_3 = None
        var_3m_pct = None
        tendencia_geral = "insuficiente"

    slope_window = model_points[-12:]
    slope_points = [
        (_month_index(r["referencia"]), float(r["consumo_kwh"]))
        for r in slope_window
        if r["consumo_kwh"] is not None
    ]
    slope_kwh_mes = _linear_slope_kwh_per_month(slope_points)

    maior_pt = max(valid_points, key=lambda r: float(r["consumo_kwh"] or 0.0)) if valid_points else None
    menor_pt = min(model_points, key=lambda r: float(r["consumo_kwh"] or 0.0)) if model_points else None

    # YoY consolidado do ano mais recente com comparação disponível
    yoy_ano_atual = None
    for ym_row in reversed(year_month_matrix):
        if ym_row["meses_comparados_yoy"] > 0:
            prev_y_map = all_years_lookup.get(ym_row["ano"] - 1, {})
            common = [
                mm
                for mm, val in ym_row["meses"].items()
                if val is not None and mm in prev_y_map
            ]
            curr_sum = round(sum(ym_row["meses"][mm] for mm in common if ym_row["meses"][mm] is not None), 2)
            prev_sum = round(sum(prev_y_map[mm] for mm in common), 2)
            yoy_ano_atual = {
                "ano": ym_row["ano"],
                "ano_anterior": ym_row["ano"] - 1,
                "meses_comparados": len(common),
                "consumo_atual_kwh": curr_sum,
                "consumo_anterior_kwh": prev_sum,
                "delta_kwh": ym_row["delta_ano_anterior_kwh"],
                "delta_pct": ym_row["delta_ano_anterior_pct"],
            }
            break

    # 5. Projeção do esperado para o próximo mês
    next_month_projection: dict[str, Any] | None = None
    if model_points:
        latest_complete_ref = model_points[-1]["referencia"]
        next_ref = trailing_partial_row["referencia"] if trailing_partial_row else _next_month(latest_complete_ref)
        _, next_m = _ref_to_ym(next_ref)
        next_mm_str = f"{next_m:02d}"

        recent_3_vals = [float(r["consumo_kwh"]) for r in model_points[-3:] if r["consumo_kwh"] is not None]
        recent_3_avg = sum(recent_3_vals) / len(recent_3_vals)

        # Histórico sazonal: mesmo mês em anos anteriores (exclui o próprio next_ref se estiver parcial)
        same_month_hist = [
            (yy, val)
            for yy, mdict in sorted(all_years_lookup.items())
            for mm, val in mdict.items()
            if mm == next_mm_str and _ym_to_ref(yy, int(mm)) < next_ref
        ]
        prev_year_same_month = all_month_cons.get(_prev_year_month(next_ref))

        # Fator recente YoY (últimos até 6 meses completos com par no ano anterior)
        yoy_ratios: list[float] = []
        for r in model_points[-6:]:
            c_curr = r["consumo_kwh"]
            c_prev = r["mesmo_mes_ano_anterior_kwh"]
            if c_curr is not None and c_prev is not None and c_prev > 0:
                yoy_ratios.append(c_curr / c_prev)
        raw_yoy_ratio = (sum(yoy_ratios) / len(yoy_ratios)) if yoy_ratios else 1.0
        clamped_yoy_ratio = max(0.75, min(1.35, raw_yoy_ratio))

        # Tendência linear amortecida (máximo ±15% da média recente)
        raw_step = (slope_kwh_mes or 0.0) * 0.5
        max_step = recent_3_avg * 0.15
        dampened_step = max(-max_step, min(max_step, raw_step))
        trend_component = max(0.0, recent_3_avg + dampened_step)

        if same_month_hist:
            seasonal_avg = sum(v for _, v in same_month_hist) / len(same_month_hist)
            seasonal_adjusted = seasonal_avg * clamped_yoy_ratio
            expected_kwh = round(max(0.0, 0.60 * seasonal_adjusted + 0.40 * trend_component), 2)
            metodo = "sazonal_tendencia"
            explicacao = (
                f"Combina a média histórica do mês {next_mm_str} ({round(seasonal_avg, 1)} kWh em "
                f"{len(same_month_hist)} ano(s)) ajustada pela variação anual recente ({round((clamped_yoy_ratio - 1) * 100, 1):+.1f}%) "
                f"com a tendência dos últimos 3 meses completos ({round(recent_3_avg, 1)} kWh)."
            )
        elif len(model_points) >= 3:
            expected_kwh = round(trend_component, 2)
            metodo = "media_movel_tendencia"
            explicacao = (
                f"Baseada na média móvel dos últimos 3 meses ({round(recent_3_avg, 1)} kWh) "
                f"ajustada pela inclinação recente ({(slope_kwh_mes or 0.0):+.1f} kWh/mês)."
            )
        else:
            expected_kwh = round(recent_3_avg, 2)
            metodo = "media_simples"
            explicacao = f"Baseada na média do histórico disponível ({round(recent_3_avg, 1)} kWh)."

        if trailing_partial_row:
            explicacao += (
                f" Mês {next_ref} ainda parcial ({trailing_partial_row['consumo_kwh']} kWh em "
                f"{trailing_partial_row['qtd_ucs']} de {typical_active_ucs} UCs ativas)."
            )

        # Faixa esperada (±1 desvio padrão recente ou mínimo ±8%)
        recent_6_vals = [float(r["consumo_kwh"]) for r in model_points[-6:] if r["consumo_kwh"] is not None]
        if len(recent_6_vals) >= 2:
            m6 = sum(recent_6_vals) / len(recent_6_vals)
            std6 = math.sqrt(sum((v - m6) ** 2 for v in recent_6_vals) / len(recent_6_vals))
        else:
            std6 = expected_kwh * 0.10
        margin = max(std6 * 0.8, expected_kwh * 0.08)
        faixa_min = round(max(0.0, expected_kwh - margin), 2)
        faixa_max = round(expected_kwh + margin, 2)

        # Estimativa financeira a partir da tarifa efetiva e economia solar dos últimos 6 meses com fatura
        fin_refs = [r["referencia"] for r in model_points[-6:] if r["referencia"] in month_financials]
        sum_fin_cons = sum(month_financials[rf]["consumo_faturas_kwh"] for rf in fin_refs)
        sum_fin_pago = sum(month_financials[rf]["valor_pago_rs"] for rf in fin_refs)
        sum_fin_econ = sum(month_financials[rf]["desconto_solar_rs"] for rf in fin_refs)

        if sum_fin_cons > 0:
            custo_kwh_recente = sum_fin_pago / sum_fin_cons
            econ_kwh_recente = sum_fin_econ / sum_fin_cons
            valor_pago_est = round(expected_kwh * custo_kwh_recente, 2)
            economia_est = round(expected_kwh * econ_kwh_recente, 2)
            valor_sem_solar_est = round(valor_pago_est + economia_est, 2)
        else:
            valor_pago_est = None
            economia_est = None
            valor_sem_solar_est = None

        next_month_projection = {
            "proximo_mes": next_ref,
            "is_fechamento_mes_parcial": trailing_partial_row is not None,
            "ja_faturado_kwh": trailing_partial_row["consumo_kwh"] if trailing_partial_row else None,
            "consumo_esperado_kwh": expected_kwh,
            "faixa_min_kwh": faixa_min,
            "faixa_max_kwh": faixa_max,
            "base_ano_anterior_kwh": prev_year_same_month,
            "delta_vs_ano_anterior_pct": _pct_change(expected_kwh, prev_year_same_month),
            "base_media_3m_kwh": round(recent_3_avg, 2),
            "delta_vs_media_3m_pct": _pct_change(expected_kwh, recent_3_avg),
            "valor_pago_estimado_rs": valor_pago_est,
            "economia_solar_estimada_rs": economia_est,
            "valor_sem_solar_estimado_rs": valor_sem_solar_est,
            "metodo": metodo,
            "explicacao": explicacao,
        }

    return {
        "min_ref": continuous_refs[0],
        "max_ref": continuous_refs[-1],
        "total_meses_periodo": len(continuous_refs),
        "meses_com_dados": meses_com_dados,
        "meses_sem_dados": meses_sem_dados,
        "year_month_matrix": year_month_matrix,
        "timeline_rows": timeline_rows,
        "trend_summary": {
            "tendencia_geral": tendencia_geral,
            "media_ultimos_3m_kwh": media_ult_3,
            "media_3m_anteriores_kwh": media_ant_3,
            "variacao_3m_pct": var_3m_pct,
            "inclinacao_kwh_mes": slope_kwh_mes,
            "yoy_ano_atual": yoy_ano_atual,
            "maior_mes_consumo": (
                {"referencia": maior_pt["referencia"], "consumo_kwh": maior_pt["consumo_kwh"]}
                if maior_pt
                else None
            ),
            "menor_mes_consumo": (
                {"referencia": menor_pt["referencia"], "consumo_kwh": menor_pt["consumo_kwh"]}
                if menor_pt
                else None
            ),
        },
        "next_month_projection": next_month_projection,
    }


def _build_credits_analysis(
    fdf: pd.DataFrame,
    df_all_scope: pd.DataFrame,
    uc_roles: dict[str, dict[str, Any]],
    *,
    start_ref: str | None = None,
    end_ref: str | None = None,
) -> dict[str, Any]:
    """Análise exclusiva de créditos solares e saldos disponíveis por unidade e ao longo do tempo."""
    empty: dict[str, Any] = {
        "summary": {
            "saldo_total_disponivel_kwh": 0.0,
            "valor_estimado_saldo_rs": 0.0,
            "tarifa_credito_media_rs_kwh": None,
            "creditos_a_expirar_total_kwh": 0.0,
            "tem_alerta_expiracao": False,
            "autonomia_media_meses": None,
            "consumo_medio_mensal_parque_kwh": None,
            "ucs_totais": 0,
            "ucs_com_saldo_positivo": 0,
            "ucs_zeradas": 0,
            "variacao_saldo_periodo_kwh": None,
            "taxa_acumulo_mensal_kwh": None,
            "ultima_referencia_saldo": None,
        },
        "per_uc": [],
        "balance_timeline": [],
        "insights": [],
    }
    if fdf.empty or "uc" not in fdf.columns:
        return empty

    # Estima valor médio em R$/kWh do crédito solar com base nas faturas recentes com compensação
    valid_rate_rows = fdf[
        fdf["energia_compensada_kwh"].notna()
        & (fdf["energia_compensada_kwh"] > 0)
        & fdf["desconto_solar_rs"].notna()
        & (fdf["desconto_solar_rs"] > 0)
    ]
    if not valid_rate_rows.empty:
        recent_rate_rows = valid_rate_rows.sort_values("referencia").tail(18)
        sum_desc = sum(_num(v, 0.0) or 0.0 for v in recent_rate_rows["desconto_solar_rs"])
        sum_comp = sum(_num(v, 0.0) or 0.0 for v in recent_rate_rows["energia_compensada_kwh"])
        tarifa_credito = round(sum_desc / sum_comp, 4) if sum_comp > 0 else None
    else:
        tarifa_credito = None

    # 1. Consolidação por UC (saldo disponível atual, autonomia, variação, pico e expiração)
    per_uc: list[dict[str, Any]] = []
    uc_saldo_series_map: dict[str, dict[str, float]] = {}
    uc_expirar_map: dict[str, dict[str, float]] = {}
    latest_ref_overall: str | None = None

    for uc_val, grp in fdf.groupby(fdf["uc"].fillna("").astype(str)):
        uc_key = uc_val.strip()
        if not uc_key:
            continue
        meta = uc_roles.get(uc_key) or {
            "papel": "beneficiaria",
            "papel_origem": "auto",
            "apelido": "",
            "endereco": None,
        }
        is_gen = meta.get("papel") == "geradora"
        grp_sorted = grp.sort_values("referencia", na_position="last")

        # Série de saldos reportados desta UC no período
        saldo_points: list[tuple[str, float]] = []
        exp_points: list[tuple[str, float]] = []
        for _, r in grp_sorted.iterrows():
            ref = _str_or_none(r.get("referencia"))
            if not ref or not _is_valid_ref(ref):
                continue
            s_val = _num(r.get("saldo_creditos_kwh"))
            e_val = _num(r.get("creditos_a_expirar_kwh"))
            if s_val is not None:
                saldo_points.append((ref, round(s_val, 2)))
                uc_saldo_series_map.setdefault(uc_key, {})[ref] = round(s_val, 2)
            if e_val is not None:
                exp_points.append((ref, round(e_val, 2)))
                uc_expirar_map.setdefault(uc_key, {})[ref] = round(e_val, 2)

        # Fallback: se a UC não teve leitura de saldo no subperíodo filtrado, consulta histórico completo até end_ref
        if not saldo_points and not df_all_scope.empty:
            hist_uc = df_all_scope[df_all_scope["uc"].astype(str) == uc_key].sort_values("referencia")
            if end_ref:
                hist_uc = hist_uc[hist_uc["referencia"].astype(str) <= str(end_ref)]
            for _, r in hist_uc.iterrows():
                ref = _str_or_none(r.get("referencia"))
                s_val = _num(r.get("saldo_creditos_kwh"))
                if ref and _is_valid_ref(ref) and s_val is not None:
                    saldo_points.append((ref, round(s_val, 2)))

        ultimo_saldo = saldo_points[-1][1] if saldo_points else 0.0
        ultima_ref = saldo_points[-1][0] if saldo_points else _str_or_none(grp_sorted["referencia"].iloc[-1])
        primeiro_saldo = saldo_points[0][1] if saldo_points else None
        penultimo_saldo = saldo_points[-2][1] if len(saldo_points) >= 2 else None

        if ultima_ref and (latest_ref_overall is None or ultima_ref > latest_ref_overall):
            latest_ref_overall = ultima_ref

        pico_ref, pico_val = (
            max(saldo_points, key=lambda pair: pair[1]) if saldo_points else (None, 0.0)
        )
        ultimo_expirar = exp_points[-1][1] if exp_points else 0.0

        cons_list = [_num(v) for v in grp_sorted["consumo_kwh"] if _num(v) is not None]
        comp_list = [_num(v) for v in grp_sorted["energia_compensada_kwh"] if _num(v) is not None]
        recent_cons = [v for v in cons_list[-6:] if v is not None and v > 0]
        recent_comp = [v for v in comp_list[-6:] if v is not None]

        consumo_medio = round(sum(recent_cons) / len(recent_cons), 2) if recent_cons else None
        comp_media = round(sum(recent_comp) / len(recent_comp), 2) if recent_comp else None
        autonomia_meses = (
            round(ultimo_saldo / consumo_medio, 2)
            if consumo_medio and consumo_medio > 0
            else None
        )

        # Variação média mensal do saldo nos últimos 6 registros desta UC
        recent_s = saldo_points[-6:]
        if len(recent_s) >= 2:
            span_m = max(1, _month_index(recent_s[-1][0]) - _month_index(recent_s[0][0]))
            taxa_acumulo_uc = round((recent_s[-1][1] - recent_s[0][1]) / span_m, 2)
        else:
            taxa_acumulo_uc = None

        valor_est_rs = (
            round(ultimo_saldo * tarifa_credito, 2)
            if tarifa_credito is not None
            else None
        )

        if ultimo_expirar > 0:
            status_reserva = "alerta_expiracao"
        elif ultimo_saldo <= 0:
            status_reserva = "sem_reserva"
        elif autonomia_meses is not None and autonomia_meses >= 6.0:
            status_reserva = "reserva_alta"
        elif autonomia_meses is not None and autonomia_meses >= 1.0:
            status_reserva = "reserva_moderada"
        else:
            status_reserva = "reserva_baixa"

        per_uc.append(
            {
                "uc": uc_key,
                "apelido": meta.get("apelido") or "",
                "endereco": meta.get("endereco"),
                "papel": meta.get("papel") or "beneficiaria",
                "is_geradora": is_gen,
                "qtd_faturas": int(len(grp_sorted)),
                "saldo_disponivel_kwh": round(ultimo_saldo, 2),
                "referencia_ultimo_saldo": ultima_ref,
                "valor_estimado_saldo_rs": valor_est_rs,
                "pct_do_saldo_total": 0.0,
                "creditos_a_expirar_kwh": round(ultimo_expirar, 2),
                "consumo_medio_mensal_kwh": consumo_medio,
                "compensacao_media_mensal_kwh": comp_media,
                "autonomia_meses": autonomia_meses,
                "saldo_inicial_periodo_kwh": primeiro_saldo,
                "variacao_saldo_periodo_kwh": (
                    round(ultimo_saldo - primeiro_saldo, 2) if primeiro_saldo is not None else None
                ),
                "variacao_ultimo_mes_kwh": (
                    round(ultimo_saldo - penultimo_saldo, 2) if penultimo_saldo is not None else None
                ),
                "taxa_acumulo_mensal_kwh": taxa_acumulo_uc,
                "pico_saldo_kwh": round(pico_val, 2),
                "referencia_pico": pico_ref,
                "total_injetado_kwh": round(
                    sum(_num(v, 0.0) or 0.0 for v in grp_sorted["energia_injetada_kwh"]), 2
                ),
                "total_compensado_kwh": round(
                    sum(_num(v, 0.0) or 0.0 for v in grp_sorted["energia_compensada_kwh"]), 2
                ),
                "economia_solar_rs": round(
                    sum(_num(v, 0.0) or 0.0 for v in grp_sorted["desconto_solar_rs"]), 2
                ),
                "status_reserva": status_reserva,
            }
        )

    saldo_total = round(sum(u["saldo_disponivel_kwh"] for u in per_uc), 2)
    expirar_total = round(sum(u["creditos_a_expirar_kwh"] for u in per_uc), 2)
    for u in per_uc:
        u["pct_do_saldo_total"] = (
            round((u["saldo_disponivel_kwh"] / saldo_total) * 100.0, 2) if saldo_total > 0 else 0.0
        )

    # Ordena: UC Geradora primeiro, depois maior saldo disponível
    per_uc.sort(key=lambda u: (not u["is_geradora"], -u["saldo_disponivel_kwh"], u["uc"]))

    # 2. Série cronológica contínua de evolução dos saldos e fluxo mensal (YYYY-MM sem lacunas)
    valid_refs = sorted(
        {str(r).strip() for r in fdf["referencia"].dropna().unique() if _is_valid_ref(str(r).strip())}
    )
    balance_timeline: list[dict[str, Any]] = []
    if valid_refs:
        t_start = start_ref if (start_ref and _is_valid_ref(start_ref)) else valid_refs[0]
        t_end = end_ref if (end_ref and _is_valid_ref(end_ref)) else valid_refs[-1]
        if t_start > t_end:
            t_start, t_end = valid_refs[0], valid_refs[-1]
        continuous_refs = _generate_month_range(t_start, t_end)

        # Pré-agrega injeção e compensação por mês
        flow_by_ref: dict[str, dict[str, float]] = {}
        for ref_val, grp in fdf.groupby(fdf["referencia"].fillna("").astype(str)):
            rk = ref_val.strip()
            if not _is_valid_ref(rk):
                continue
            flow_by_ref[rk] = {
                "injetado": round(sum(_num(v, 0.0) or 0.0 for v in grp["energia_injetada_kwh"]), 2),
                "compensado": round(sum(_num(v, 0.0) or 0.0 for v in grp["energia_compensada_kwh"]), 2),
                "a_expirar": round(sum(_num(v, 0.0) or 0.0 for v in grp["creditos_a_expirar_kwh"]), 2),
            }

        # Seed de saldos anteriores ao início do recorte (caso filtrado por start_ref)
        carry_saldo: dict[str, float] = {}
        if not df_all_scope.empty:
            prior = df_all_scope[df_all_scope["referencia"].astype(str) < t_start].sort_values("referencia")
            for _, r in prior.iterrows():
                u_k = _str_or_none(r.get("uc"))
                sv = _num(r.get("saldo_creditos_kwh"))
                if u_k and sv is not None:
                    carry_saldo[u_k] = round(sv, 2)

        uc_keys_ordered = [u["uc"] for u in per_uc]
        prev_total_saldo: float | None = None

        for ref in continuous_refs:
            reported_count = 0
            for u_k in uc_keys_ordered:
                if ref in uc_saldo_series_map.get(u_k, {}):
                    carry_saldo[u_k] = uc_saldo_series_map[u_k][ref]
                    reported_count += 1

            saldos_snapshot = {u_k: carry_saldo.get(u_k) for u_k in uc_keys_ordered}
            total_s = round(sum(v for v in saldos_snapshot.values() if v is not None), 2)
            flow = flow_by_ref.get(ref)
            has_data = flow is not None or reported_count > 0

            inj_m = flow["injetado"] if flow else None
            comp_m = flow["compensado"] if flow else None
            liq_m = round(inj_m - comp_m, 2) if (inj_m is not None and comp_m is not None) else None
            delta_s = round(total_s - prev_total_saldo, 2) if prev_total_saldo is not None else None

            balance_timeline.append(
                {
                    "referencia": ref,
                    "has_data": has_data,
                    "ucs_reportadas": reported_count,
                    "saldo_total_kwh": total_s,
                    "saldos_por_uc": saldos_snapshot,
                    "injetado_mes_kwh": inj_m,
                    "compensado_mes_kwh": comp_m,
                    "saldo_liquido_mes_kwh": liq_m,
                    "delta_saldo_total_kwh": delta_s,
                    "a_expirar_mes_kwh": flow["a_expirar"] if flow else 0.0,
                }
            )
            prev_total_saldo = total_s

    # 3. Indicadores globais do parque de créditos
    consumo_medio_parque = round(
        sum(u["consumo_medio_mensal_kwh"] or 0.0 for u in per_uc), 2
    )
    autonomia_parque = (
        round(saldo_total / consumo_medio_parque, 2) if consumo_medio_parque > 0 else None
    )
    valor_total_rs = round(saldo_total * tarifa_credito, 2) if tarifa_credito is not None else 0.0

    variacao_periodo = (
        round(balance_timeline[-1]["saldo_total_kwh"] - balance_timeline[0]["saldo_total_kwh"], 2)
        if len(balance_timeline) >= 2
        else None
    )
    recent_bt = [b for b in balance_timeline if b["has_data"]][-6:]
    if len(recent_bt) >= 2:
        m_span = max(1, _month_index(recent_bt[-1]["referencia"]) - _month_index(recent_bt[0]["referencia"]))
        taxa_acumulo_parque = round(
            (recent_bt[-1]["saldo_total_kwh"] - recent_bt[0]["saldo_total_kwh"]) / m_span, 2
        )
    else:
        taxa_acumulo_parque = None

    ucs_com_saldo = [u for u in per_uc if u["saldo_disponivel_kwh"] > 0]
    ucs_zeradas = [u for u in per_uc if u["saldo_disponivel_kwh"] <= 0]

    # 4. Insights automáticos acionáveis sobre créditos e saldos
    insights: list[dict[str, str]] = []
    if expirar_total > 0:
        exp_ucs = ", ".join(
            f"UC {u['uc']} ({u['creditos_a_expirar_kwh']:.0f} kWh)"
            for u in per_uc
            if u["creditos_a_expirar_kwh"] > 0
        )
        insights.append(
            {
                "nivel": "alerta",
                "titulo": "Créditos próximos do vencimento",
                "texto": f"Há {expirar_total:.2f} kWh a expirar em 30 dias: {exp_ucs}.",
            }
        )
    else:
        insights.append(
            {
                "nivel": "ok",
                "titulo": "Sem risco imediato de expiração",
                "texto": "Nenhuma unidade possui créditos programados para expirar nos próximos 30 dias.",
            }
        )

    if saldo_total > 0 and per_uc:
        top_uc = max(per_uc, key=lambda u: u["saldo_disponivel_kwh"])
        role_txt = " (Geradora)" if top_uc["is_geradora"] else ""
        if top_uc["pct_do_saldo_total"] >= 60.0 and len(per_uc) > 1:
            insights.append(
                {
                    "nivel": "info",
                    "titulo": "Concentração de reserva de créditos",
                    "texto": (
                        f"A UC {top_uc['uc']}{role_txt} concentra {top_uc['pct_do_saldo_total']:.1f}% "
                        f"do saldo total ({top_uc['saldo_disponivel_kwh']:.2f} kWh)."
                    ),
                }
            )

    if len(ucs_zeradas) > 0 and len(ucs_com_saldo) > 0:
        zeradas_txt = ", ".join(f"UC {u['uc']}" for u in ucs_zeradas)
        benef_com_sobra = [u for u in ucs_com_saldo if not u["is_geradora"] and (u["autonomia_meses"] or 0) >= 3.0]
        extra_rateio = (
            f" Enquanto isso, UC {benef_com_sobra[0]['uc']} acumula {benef_com_sobra[0]['saldo_disponivel_kwh']:.0f} kWh "
            f"(~{benef_com_sobra[0]['autonomia_meses']:.1f} meses de autonomia) — avalie revisar os percentuais de rateio na Enel CE."
            if benef_com_sobra
            else " Essas unidades dependem 100% da geração do mês corrente para obter desconto."
        )
        insights.append(
            {
                "nivel": "aviso",
                "titulo": f"{len(ucs_zeradas)} unidade(s) sem reserva de créditos",
                "texto": f"{zeradas_txt} estão com saldo zerado (0 kWh).{extra_rateio}",
            }
        )

    # Sinaliza UCs cujo último saldo lido é mais antigo que a referência mais recente do conjunto
    if latest_ref_overall and len(per_uc) > 1:
        latest_idx = _month_index(latest_ref_overall)
        stale_ucs = [
            u
            for u in per_uc
            if u["referencia_ultimo_saldo"]
            and _is_valid_ref(u["referencia_ultimo_saldo"])
            and latest_idx - _month_index(u["referencia_ultimo_saldo"]) >= 2
        ]
        if stale_ucs:
            stale_desc = ", ".join(f"UC {u['uc']} ({u['referencia_ultimo_saldo']})" for u in stale_ucs)
            insights.append(
                {
                    "nivel": "info",
                    "titulo": "Saldos com data de referência anterior",
                    "texto": f"Última fatura disponível mais antiga em: {stale_desc}. Envie as faturas recentes para atualizar o saldo real.",
                }
            )

    return {
        "summary": {
            "saldo_total_disponivel_kwh": saldo_total,
            "valor_estimado_saldo_rs": valor_total_rs,
            "tarifa_credito_media_rs_kwh": tarifa_credito,
            "creditos_a_expirar_total_kwh": expirar_total,
            "tem_alerta_expiracao": expirar_total > 0,
            "autonomia_media_meses": autonomia_parque,
            "consumo_medio_mensal_parque_kwh": consumo_medio_parque if consumo_medio_parque > 0 else None,
            "ucs_totais": len(per_uc),
            "ucs_com_saldo_positivo": len(ucs_com_saldo),
            "ucs_zeradas": len(ucs_zeradas),
            "variacao_saldo_periodo_kwh": variacao_periodo,
            "taxa_acumulo_mensal_kwh": taxa_acumulo_parque,
            "ultima_referencia_saldo": latest_ref_overall,
        },
        "per_uc": per_uc,
        "balance_timeline": balance_timeline,
        "insights": insights,
    }


def resolve_invoice_pdf_path(config: PipelineConfig, fatura_id: str) -> tuple[Path, str] | None:
    """Resolve com segurança o caminho físico do PDF de uma fatura a partir do fatura_id."""
    fid = str(fatura_id or "").strip()
    if not fid:
        return None
    df_faturas = _load_table(config, "faturas")
    if df_faturas.empty or "fatura_id" not in df_faturas.columns or "arquivo_pdf" not in df_faturas.columns:
        return None
    matches = df_faturas[df_faturas["fatura_id"].astype(str) == fid]
    if matches.empty:
        return None

    rel_pdf = _str_or_none(matches.iloc[0].get("arquivo_pdf"))
    if not rel_pdf or "\\" in rel_pdf or ".." in Path(rel_pdf).parts:
        return None

    roots: list[Path] = []
    if config.archive_processed:
        roots.append(config.processed_dir.resolve())
    roots.append(config.input_dir.resolve())

    for root in roots:
        candidate = (root / rel_pdf).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            return candidate, candidate.name
    return None


def _build_missing_invoices(
    df_faturas_all: pd.DataFrame,
    df_scope: pd.DataFrame,
    uc_roles: dict[str, dict[str, Any]],
    *,
    start_ref: str | None = None,
    end_ref: str | None = None,
) -> list[dict[str, Any]]:
    """Lista somente os períodos YYYY-MM ausentes por UC (com endereço canônico), em ordem cronológica."""
    if df_faturas_all.empty or df_scope.empty or "uc" not in df_scope.columns:
        return []

    all_valid_refs = sorted(
        {str(r).strip() for r in df_faturas_all["referencia"].dropna().unique() if _is_valid_ref(str(r).strip())}
    )
    if not all_valid_refs:
        return []

    range_start = start_ref if (start_ref and _is_valid_ref(start_ref)) else all_valid_refs[0]
    range_end = end_ref if (end_ref and _is_valid_ref(end_ref)) else all_valid_refs[-1]
    if range_start > range_end:
        range_start, range_end = all_valid_refs[0], all_valid_refs[-1]

    expected_refs = _generate_month_range(range_start, range_end)
    if not expected_refs:
        return []

    scope_ucs = sorted(
        {str(u).strip() for u in df_scope["uc"].dropna().unique() if str(u).strip()},
        key=lambda u: ((uc_roles.get(u) or {}).get("papel") != "geradora", u),
    )

    present_by_uc: dict[str, set[str]] = {}
    for _, row in df_scope.iterrows():
        u = _str_or_none(row.get("uc"))
        r = _str_or_none(row.get("referencia"))
        if u and r and _is_valid_ref(r):
            present_by_uc.setdefault(u, set()).add(r)

    missing: list[dict[str, Any]] = []
    for u in scope_ucs:
        meta = uc_roles.get(u) or {}
        present = present_by_uc.get(u, set())
        for ref in expected_refs:
            if ref not in present:
                y, m = _ref_to_ym(ref)
                missing.append(
                    {
                        "uc": u,
                        "apelido": meta.get("apelido") or "",
                        "is_geradora": meta.get("papel") == "geradora",
                        "endereco": meta.get("endereco"),
                        "referencia": ref,
                        "referencia_br": f"{m:02d}/{y:04d}",
                    }
                )
    return missing


def _build_invoices_by_ref(
    df_scope: pd.DataFrame,
    uc_roles: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Agrupa as faturas (e links para abrir o PDF) por YYYY-MM dentro do escopo filtrado de UC/endereço."""
    if df_scope.empty or "referencia" not in df_scope.columns:
        return {}

    grouped: dict[str, list[dict[str, Any]]] = {}
    for _, row in df_scope.iterrows():
        ref = _str_or_none(row.get("referencia"))
        fid = _str_or_none(row.get("fatura_id"))
        if not ref or not fid:
            continue
        uc_str = _str_or_none(row.get("uc")) or ""
        role_meta = uc_roles.get(uc_str) or {}
        grouped.setdefault(ref, []).append(
            {
                "fatura_id": fid,
                "uc": uc_str or None,
                "uc_apelido": role_meta.get("apelido") or "",
                "is_geradora": role_meta.get("papel") == "geradora",
                "endereco": _str_or_none(row.get("endereco")),
                "referencia": ref,
                "data_vencimento": _str_or_none(row.get("data_vencimento")),
                "valor_total": _round_opt(_num(row.get("valor_total")), 2),
                "consumo_kwh": _round_opt(_num(row.get("consumo_kwh")), 2),
                "desconto_solar_rs": _round_opt(_num(row.get("desconto_solar_rs")), 2),
                "saldo_creditos_kwh": _round_opt(_num(row.get("saldo_creditos_kwh")), 2),
                "arquivo_pdf": _str_or_none(row.get("arquivo_pdf")),
                "pdf_url": f"/api/invoices/{quote(fid, safe='')}/pdf",
            }
        )

    for items in grouped.values():
        items.sort(key=lambda item: (not item["is_geradora"], item["uc"] or "", item["fatura_id"]))
    return dict(sorted(grouped.items()))


def build_dashboard_payload(
    config: PipelineConfig,
    *,
    uc: str | None = None,
    endereco: str | None = None,
    start_ref: str | None = None,
    end_ref: str | None = None,
) -> dict[str, Any]:
    """Constrói o payload completo do dashboard a partir das tabelas Parquet/CSV geradas."""
    df_faturas = _canonicalize_df_addresses(_load_table(config, "faturas"))
    df_itens = _load_table(config, "itens_fatura")
    df_hist = _load_table(config, "historico_consumo")
    df_trib = _load_table(config, "tributos")
    manual_roles = load_uc_roles(config)

    if df_faturas.empty:
        return {
            "has_data": False,
            "filters": {
                "ucs": [],
                "uc_profiles": [],
                "enderecos": [],
                "referencias": [],
                "selected": {
                    "uc": uc or "all",
                    "endereco": endereco or "all",
                    "start_ref": start_ref or "",
                    "end_ref": end_ref or "",
                },
            },
            "summary": {},
            "monthly_series": [],
            "chart_monthly_series": [],
            "historical_consumption": [],
            "yoy_comparisons": [],
            "consumption_analysis": _build_consumption_analysis(pd.DataFrame(), pd.DataFrame()),
            "credits_analysis": _build_credits_analysis(pd.DataFrame(), pd.DataFrame(), {}),
            "invoices_by_ref": {},
            "missing_invoices": [],
            "category_totals": [],
            "billing_items": [],
            "gd_allocation": {
                "geradoras": [],
                "disponibilizado_geradora_kwh": 0.0,
                "total_gasto_ucs_kwh": 0.0,
                "taxa_aproveitamento_pct": None,
                "saldo_liquido_periodo_kwh": 0.0,
                "ucs": [],
                "monthly_balance": [],
            },
        }

    uc_roles = _resolve_uc_roles(df_faturas, manual_roles)
    all_ucs = sorted(uc_roles.keys())
    uc_profiles = sorted(uc_roles.values(), key=lambda x: (x["papel"] != "geradora", x["uc"]))
    all_enderecos = (
        sorted({str(e).strip() for e in df_faturas["endereco"].dropna().unique() if str(e).strip()})
        if "endereco" in df_faturas.columns
        else []
    )
    raw_valid_refs = sorted(
        {str(r).strip() for r in df_faturas["referencia"].dropna().unique() if _is_valid_ref(str(r).strip())}
    )
    all_refs = (
        _generate_month_range(raw_valid_refs[0], raw_valid_refs[-1])
        if raw_valid_refs
        else sorted({str(r) for r in df_faturas["referencia"].dropna().unique() if str(r).strip()})
    )

    # DataFrame filtrado apenas por período (usado no rateio global Geradora x todas as UCs!)
    df_period = df_faturas.copy()
    if start_ref:
        df_period = df_period[df_period["referencia"].astype(str) >= str(start_ref)]
    if end_ref:
        df_period = df_period[df_period["referencia"].astype(str) <= str(end_ref)]

    # DataFrame filtrado por período + UC + endereço (usado nos KPIs, gráficos e tabelas detalhadas)
    fdf = df_period.copy()
    if uc and uc != "all":
        fdf = fdf[fdf["uc"].astype(str) == str(uc)]
    if endereco and endereco != "all" and "endereco" in fdf.columns:
        fdf = fdf[fdf["endereco"].fillna("").astype(str).str.strip() == str(endereco).strip()]

    fdf = fdf.sort_values(by=["referencia", "uc"], na_position="last").reset_index(drop=True)
    matched_ucs = {str(u) for u in fdf["uc"].dropna().unique() if str(u).strip()}

    # Indexa itens por fatura_id e categoria + monta lista completa de Descrição do Faturamento
    itens_by_fatura: dict[str, dict[str, float]] = {}
    category_totals_map: dict[str, float] = {}
    billing_items: list[dict[str, Any]] = []
    selected_ids = set(fdf["fatura_id"].astype(str).tolist())

    if not df_itens.empty and "fatura_id" in df_itens.columns:
        idf = df_itens[df_itens["fatura_id"].astype(str).isin(selected_ids)].copy()
        idf = idf.sort_values(by=["referencia", "uc", "ordem"], na_position="last")
        for _, row in idf.iterrows():
            fid = str(row["fatura_id"])
            uc_str = _str_or_none(row.get("uc")) or ""
            role_meta = uc_roles.get(uc_str) or {}
            cat = str(row.get("categoria") or "outros")
            val = _num(row.get("valor_total"), 0.0) or 0.0
            bucket = itens_by_fatura.setdefault(fid, {})
            bucket[cat] = round(bucket.get(cat, 0.0) + val, 2)
            category_totals_map[cat] = round(category_totals_map.get(cat, 0.0) + val, 2)

            billing_items.append(
                {
                    "fatura_id": fid,
                    "pdf_url": f"/api/invoices/{quote(fid, safe='')}/pdf",
                    "uc": uc_str or None,
                    "uc_apelido": role_meta.get("apelido") or "",
                    "is_geradora": role_meta.get("papel") == "geradora",
                    "referencia": _str_or_none(row.get("referencia")),
                    "ordem": int(_num(row.get("ordem"), 0) or 0),
                    "descricao": _str_or_none(row.get("descricao")) or "",
                    "categoria": cat,
                    "unidade": _str_or_none(row.get("unidade")),
                    "quantidade": _round_opt(_num(row.get("quantidade")), 3),
                    "tarifa_unitaria": _round_opt(_num(row.get("tarifa_unitaria")), 5),
                    "tarifa_sem_tributos": _round_opt(_num(row.get("tarifa_sem_tributos")), 5),
                    "valor_total": _round_opt(_num(row.get("valor_total")), 2),
                    "pis_cofins": _round_opt(_num(row.get("pis_cofins")), 2),
                    "base_icms": _round_opt(_num(row.get("base_icms")), 2),
                    "aliquota_icms": _round_opt(_num(row.get("aliquota_icms")), 2),
                    "valor_icms": _round_opt(_num(row.get("valor_icms")), 2),
                }
            )

    # Indexa tributos por fatura_id
    trib_by_fatura: dict[str, dict[str, float]] = {}
    if not df_trib.empty and "fatura_id" in df_trib.columns:
        tdf = df_trib[df_trib["fatura_id"].astype(str).isin(selected_ids)]
        for _, row in tdf.iterrows():
            fid = str(row["fatura_id"])
            tname = str(row.get("tributo") or "").upper()
            val = _num(row.get("valor"), 0.0) or 0.0
            bucket = trib_by_fatura.setdefault(fid, {"icms": 0.0, "pis_cofins": 0.0})
            if "ICMS" in tname:
                bucket["icms"] = round(bucket["icms"] + val, 2)
            elif "PIS" in tname or "COFINS" in tname:
                bucket["pis_cofins"] = round(bucket["pis_cofins"] + val, 2)

    monthly_series: list[dict[str, Any]] = []
    economia_acumulada = 0.0
    prev_entry: dict[str, Any] | None = None

    for _, row in fdf.iterrows():
        fid = str(row["fatura_id"])
        uc_str = _str_or_none(row.get("uc"))
        role_meta = uc_roles.get(uc_str or "") or {}
        ref = _str_or_none(row.get("referencia")) or fid
        valor_pago = _num(row.get("valor_total"), 0.0) or 0.0
        desconto_solar = _num(row.get("desconto_solar_rs"), 0.0) or 0.0
        valor_sem_solar = _num(row.get("valor_sem_solar_estimado_rs"))
        if valor_sem_solar is None:
            valor_sem_solar = round(valor_pago + desconto_solar, 2)

        economia_acumulada = round(economia_acumulada + desconto_solar, 2)
        economia_pct = (
            round((desconto_solar / valor_sem_solar) * 100.0, 2)
            if valor_sem_solar > 0
            else 0.0
        )

        consumo = _num(row.get("consumo_kwh"))
        compensada = _num(row.get("energia_compensada_kwh"))
        injetada = _num(row.get("energia_injetada_kwh"))
        saldo_gd = _num(row.get("saldo_creditos_kwh"))
        a_expirar = _num(row.get("creditos_a_expirar_kwh"))
        dias = _num(row.get("dias_faturamento"))

        taxa_comp = (
            round((compensada / consumo) * 100.0, 2)
            if consumo and consumo > 0 and compensada is not None
            else None
        )
        custo_kwh_real = (
            round(valor_pago / consumo, 4) if consumo and consumo > 0 else None
        )
        custo_kwh_sem_solar = (
            round(valor_sem_solar / consumo, 4) if consumo and consumo > 0 else None
        )
        media_diaria = (
            round(consumo / dias, 2) if consumo is not None and dias and dias > 0 else None
        )

        cats = itens_by_fatura.get(fid, {})
        tribs = trib_by_fatura.get(fid, {"icms": 0.0, "pis_cofins": 0.0})

        entry: dict[str, Any] = {
            "fatura_id": fid,
            "arquivo_pdf": _str_or_none(row.get("arquivo_pdf")),
            "pdf_url": f"/api/invoices/{quote(fid, safe='')}/pdf",
            "uc": uc_str,
            "uc_apelido": role_meta.get("apelido") or "",
            "papel_uc": role_meta.get("papel") or "beneficiaria",
            "is_geradora": role_meta.get("papel") == "geradora",
            "endereco": _str_or_none(row.get("endereco")),
            "referencia": ref,
            "data_vencimento": _str_or_none(row.get("data_vencimento")),
            "dias_faturamento": int(round(dias)) if dias is not None else None,
            "bandeira_tarifaria": _str_or_none(row.get("bandeira_tarifaria")),
            "status_extracao": _str_or_none(row.get("status_extracao")),
            "valor_total": round(valor_pago, 2),
            "desconto_solar_rs": round(desconto_solar, 2),
            "valor_sem_solar_estimado_rs": round(valor_sem_solar, 2),
            "economia_pct": economia_pct,
            "economia_acumulada_rs": economia_acumulada,
            "consumo_kwh": _round_opt(consumo, 2),
            "consumo_medio_diario_kwh": media_diaria,
            "energia_compensada_kwh": _round_opt(compensada, 2),
            "energia_injetada_kwh": _round_opt(injetada, 2),
            "saldo_creditos_kwh": _round_opt(saldo_gd, 2),
            "creditos_a_expirar_kwh": _round_opt(a_expirar, 2),
            "taxa_compensacao_pct": taxa_comp,
            "custo_kwh_real": custo_kwh_real,
            "custo_kwh_sem_solar": custo_kwh_sem_solar,
            "consumo_bruto_rs": round(cats.get("consumo", 0.0), 2),
            "iluminacao_publica_rs": round(cats.get("iluminacao_publica", 0.0), 2),
            "fio_b_rs": round(cats.get("fio_b", 0.0), 2),
            "bandeira_rs": round(cats.get("bandeira", 0.0), 2),
            "outros_rs": round(
                cats.get("outros", 0.0)
                + cats.get("multas_juros", 0.0)
                + cats.get("tributos_encargos", 0.0)
                + cats.get("descontos_outros", 0.0),
                2,
            ),
            "tributos_icms_rs": round(tribs.get("icms", 0.0), 2),
            "tributos_pis_cofins_rs": round(tribs.get("pis_cofins", 0.0), 2),
            "delta_valor_rs": round(valor_pago - prev_entry["valor_total"], 2) if prev_entry else None,
            "delta_valor_pct": _pct_change(valor_pago, prev_entry["valor_total"]) if prev_entry else None,
            "delta_consumo_kwh": (
                round(consumo - prev_entry["consumo_kwh"], 2)
                if prev_entry and consumo is not None and prev_entry["consumo_kwh"] is not None
                else None
            ),
            "delta_consumo_pct": (
                _pct_change(consumo, prev_entry["consumo_kwh"]) if prev_entry else None
            ),
            "delta_economia_rs": (
                round(desconto_solar - prev_entry["desconto_solar_rs"], 2) if prev_entry else None
            ),
            "delta_economia_pct": (
                _pct_change(desconto_solar, prev_entry["desconto_solar_rs"]) if prev_entry else None
            ),
        }
        monthly_series.append(entry)
        prev_entry = entry

    # KPIs agregados
    qtd = len(monthly_series)
    total_pago = round(sum(m["valor_total"] for m in monthly_series), 2)
    total_economizado = round(sum(m["desconto_solar_rs"] for m in monthly_series), 2)
    total_sem_solar = round(sum(m["valor_sem_solar_estimado_rs"] for m in monthly_series), 2)
    pct_economia = round((total_economizado / total_sem_solar) * 100.0, 2) if total_sem_solar > 0 else 0.0

    consumos = [m["consumo_kwh"] for m in monthly_series if m["consumo_kwh"] is not None]
    compensadas = [m["energia_compensada_kwh"] for m in monthly_series if m["energia_compensada_kwh"] is not None]
    injetadas = [m["energia_injetada_kwh"] for m in monthly_series if m["energia_injetada_kwh"] is not None]

    consumo_total = round(sum(consumos), 2) if consumos else 0.0
    compensada_total = round(sum(compensadas), 2) if compensadas else 0.0
    injetada_total = round(sum(injetadas), 2) if injetadas else 0.0
    taxa_comp_total = round((compensada_total / consumo_total) * 100.0, 2) if consumo_total > 0 else 0.0

    custo_medio_kwh_real = round(total_pago / consumo_total, 4) if consumo_total > 0 else None
    custo_medio_kwh_sem_solar = round(total_sem_solar / consumo_total, 4) if consumo_total > 0 else None
    economia_por_kwh = (
        round(custo_medio_kwh_sem_solar - custo_medio_kwh_real, 4)
        if custo_medio_kwh_real is not None and custo_medio_kwh_sem_solar is not None
        else None
    )

    media_mensal_paga = round(total_pago / qtd, 2) if qtd > 0 else 0.0
    media_mensal_economizada = round(total_economizado / qtd, 2) if qtd > 0 else 0.0
    projecao_economia_anual = round(media_mensal_economizada * 12.0, 2)

    melhor_econ = max(monthly_series, key=lambda m: m["desconto_solar_rs"]) if monthly_series else None
    maior_cons = (
        max((m for m in monthly_series if m["consumo_kwh"] is not None), key=lambda m: m["consumo_kwh"], default=None)
    )
    ultima = monthly_series[-1] if monthly_series else None

    summary = {
        "qtd_faturas": qtd,
        "periodo_inicio": monthly_series[0]["referencia"] if monthly_series else None,
        "periodo_fim": monthly_series[-1]["referencia"] if monthly_series else None,
        "total_pago_rs": total_pago,
        "total_economizado_solar_rs": total_economizado,
        "total_sem_solar_estimado_rs": total_sem_solar,
        "percentual_economia_pct": pct_economia,
        "media_mensal_paga_rs": media_mensal_paga,
        "media_mensal_economizada_rs": media_mensal_economizada,
        "projecao_economia_anual_rs": projecao_economia_anual,
        "consumo_total_kwh": consumo_total,
        "energia_compensada_total_kwh": compensada_total,
        "energia_injetada_total_kwh": injetada_total,
        "taxa_compensacao_pct": taxa_comp_total,
        "custo_medio_kwh_real": custo_medio_kwh_real,
        "custo_medio_kwh_sem_solar": custo_medio_kwh_sem_solar,
        "economia_por_kwh_rs": economia_por_kwh,
        "saldo_creditos_atual_kwh": ultima["saldo_creditos_kwh"] if ultima else None,
        "ultimo_mes": {
            "referencia": ultima["referencia"],
            "valor_total": ultima["valor_total"],
            "desconto_solar_rs": ultima["desconto_solar_rs"],
            "delta_valor_rs": ultima["delta_valor_rs"],
            "delta_valor_pct": ultima["delta_valor_pct"],
            "delta_consumo_kwh": ultima["delta_consumo_kwh"],
            "delta_consumo_pct": ultima["delta_consumo_pct"],
        }
        if ultima
        else None,
        "melhor_mes_economia": {
            "referencia": melhor_econ["referencia"],
            "desconto_solar_rs": melhor_econ["desconto_solar_rs"],
            "economia_pct": melhor_econ["economia_pct"],
        }
        if melhor_econ
        else None,
        "maior_consumo_mes": {
            "referencia": maior_cons["referencia"],
            "consumo_kwh": maior_cons["consumo_kwh"],
            "valor_total": maior_cons["valor_total"],
        }
        if maior_cons
        else None,
    }

    # Histórico de consumo consolidado
    historical_consumption: list[dict[str, Any]] = []
    if not df_hist.empty and "mes_referencia" in df_hist.columns and not fdf.empty:
        hdf = df_hist.copy()
        if matched_ucs and "uc" in hdf.columns:
            hdf = hdf[hdf["uc"].astype(str).isin(matched_ucs)]
        elif uc and uc != "all" and "uc" in hdf.columns:
            hdf = hdf[hdf["uc"].astype(str) == str(uc)]
        hdf = hdf.dropna(subset=["mes_referencia", "consumo_kwh"])
        if not hdf.empty:
            hdf = hdf.sort_values(by=["mes_referencia", "referencia_fatura"], na_position="last")
            hdf_dedup = hdf.drop_duplicates(subset=["uc", "mes_referencia"], keep="last")
            grouped = (
                hdf_dedup.groupby("mes_referencia", as_index=False)
                .agg(
                    consumo_kwh=("consumo_kwh", "sum"),
                    dias=("dias", "mean"),
                )
                .sort_values("mes_referencia")
            )
            for _, hrow in grouped.iterrows():
                c_val = _num(hrow["consumo_kwh"], 0.0) or 0.0
                d_val = _num(hrow["dias"])
                historical_consumption.append(
                    {
                        "mes_referencia": str(hrow["mes_referencia"]),
                        "consumo_kwh": round(c_val, 2),
                        "dias": int(round(d_val)) if d_val is not None else None,
                        "media_diaria_kwh": round(c_val / d_val, 2) if d_val and d_val > 0 else None,
                    }
                )

    # Comparações Ano contra Ano (YoY)
    hist_map = {h["mes_referencia"]: h for h in historical_consumption}
    yoy_comparisons: list[dict[str, Any]] = []
    for h in historical_consumption:
        ref = h["mes_referencia"]
        parts = ref.split("-")
        if len(parts) == 2 and parts[0].isdigit():
            prev_year_ref = f"{int(parts[0]) - 1:04d}-{parts[1]}"
            if prev_year_ref in hist_map:
                prev_h = hist_map[prev_year_ref]
                delta_kwh = round(h["consumo_kwh"] - prev_h["consumo_kwh"], 2)
                yoy_comparisons.append(
                    {
                        "mes_atual": ref,
                        "mes_anterior": prev_year_ref,
                        "consumo_atual_kwh": h["consumo_kwh"],
                        "consumo_anterior_kwh": prev_h["consumo_kwh"],
                        "delta_kwh": delta_kwh,
                        "delta_pct": _pct_change(h["consumo_kwh"], prev_h["consumo_kwh"]),
                    }
                )

    category_labels = {
        "consumo": "Consumo (TE + TUSD)",
        "energia_injetada_gd": "Desconto Energia Solar (GD)",
        "iluminacao_publica": "Iluminação Pública (CIP)",
        "fio_b": "Fio B GD",
        "bandeira": "Adicional Bandeira",
        "tributos_encargos": "Tributos / Encargos",
        "multas_juros": "Multas e Juros",
        "descontos_outros": "Outros Descontos",
        "outros": "Outros Itens",
    }
    category_totals = [
        {
            "categoria": cat,
            "label": category_labels.get(cat, cat),
            "valor_rs": round(val, 2),
        }
        for cat, val in sorted(category_totals_map.items(), key=lambda kv: abs(kv[1]), reverse=True)
    ]

    # Série agregada contínua por YYYY-MM para os gráficos (evita barras sobrepostas e garante meses sem dados em ordem)
    fdf_valid_refs = sorted(
        {str(r).strip() for r in fdf["referencia"].dropna().unique() if _is_valid_ref(str(r).strip())}
    )
    if fdf_valid_refs:
        chart_start = start_ref if (start_ref and _is_valid_ref(start_ref)) else fdf_valid_refs[0]
        chart_end = end_ref if (end_ref and _is_valid_ref(end_ref)) else fdf_valid_refs[-1]
        if chart_start > chart_end:
            chart_start, chart_end = fdf_valid_refs[0], fdf_valid_refs[-1]
        chart_timeline = _generate_month_range(chart_start, chart_end)
    else:
        chart_timeline = []
    chart_monthly_series = _build_chart_monthly_series(fdf, chart_timeline)

    # Análise de consumo: tabelão Ano × Mês + série cronológica contínua + tendências + projeção
    df_faturas_scope = df_faturas.copy()
    if uc and uc != "all":
        df_faturas_scope = df_faturas_scope[df_faturas_scope["uc"].astype(str) == str(uc)]
    if endereco and endereco != "all" and "endereco" in df_faturas_scope.columns:
        df_faturas_scope = df_faturas_scope[
            df_faturas_scope["endereco"].fillna("").astype(str).str.strip() == str(endereco).strip()
        ]
    scope_ucs = {str(u) for u in df_faturas_scope["uc"].dropna().unique() if str(u).strip()}
    df_hist_scope = df_hist.copy() if not df_hist.empty else pd.DataFrame()
    if not df_hist_scope.empty and "uc" in df_hist_scope.columns:
        if scope_ucs:
            df_hist_scope = df_hist_scope[df_hist_scope["uc"].astype(str).isin(scope_ucs)]
        elif uc and uc != "all":
            df_hist_scope = df_hist_scope[df_hist_scope["uc"].astype(str) == str(uc)]

    consumption_analysis = _build_consumption_analysis(
        df_faturas_scope,
        df_hist_scope,
        start_ref=start_ref if (start_ref and _is_valid_ref(start_ref)) else None,
        end_ref=end_ref if (end_ref and _is_valid_ref(end_ref)) else None,
    )

    gd_allocation = _build_gd_allocation(df_period, uc_roles)
    credits_analysis = _build_credits_analysis(
        fdf,
        df_faturas_scope,
        uc_roles,
        start_ref=start_ref if (start_ref and _is_valid_ref(start_ref)) else None,
        end_ref=end_ref if (end_ref and _is_valid_ref(end_ref)) else None,
    )
    # Atualiza o saldo atual no resumo principal com a soma real do último saldo disponível de cada UC no recorte
    if credits_analysis["per_uc"]:
        summary["saldo_creditos_atual_kwh"] = credits_analysis["summary"]["saldo_total_disponivel_kwh"]

    invoices_by_ref = _build_invoices_by_ref(df_faturas_scope, uc_roles)
    missing_invoices = _build_missing_invoices(
        df_faturas,
        df_faturas_scope,
        uc_roles,
        start_ref=start_ref if (start_ref and _is_valid_ref(start_ref)) else None,
        end_ref=end_ref if (end_ref and _is_valid_ref(end_ref)) else None,
    )

    return {
        "has_data": qtd > 0,
        "filters": {
            "ucs": all_ucs,
            "uc_profiles": uc_profiles,
            "enderecos": all_enderecos,
            "referencias": all_refs,
            "selected": {
                "uc": uc or "all",
                "endereco": endereco or "all",
                "start_ref": start_ref or "",
                "end_ref": end_ref or "",
            },
        },
        "summary": summary,
        "monthly_series": monthly_series,
        "chart_monthly_series": chart_monthly_series,
        "historical_consumption": historical_consumption,
        "yoy_comparisons": yoy_comparisons,
        "consumption_analysis": consumption_analysis,
        "credits_analysis": credits_analysis,
        "invoices_by_ref": invoices_by_ref,
        "missing_invoices": missing_invoices,
        "category_totals": category_totals,
        "billing_items": billing_items,
        "gd_allocation": gd_allocation,
    }
