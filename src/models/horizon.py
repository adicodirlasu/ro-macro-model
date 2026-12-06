"""Utilitare pentru detectarea automată a ultimului an/trimestru complet și rezolvarea orizontului rolling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUTS_DIR = PROJECT_ROOT / "outputs"

CORE_ANNUAL_ANCHOR_COLS: tuple[str, ...] = (
    "gdp_nom_nsa_mln_ron",
    "gdp_real_yoy_pct",
    "hicp_ro_all_yoy_pct",
    "gov_rev_mln_ron",
    "gov_exp_mln_ron",
    "gov_bal_mln_ron",
    "gov_debt_mln_ron",
    "bop_ca_mln_eur",
    "eur_ron_avg",
    "eur_ron_eop",
    "robor_3m_pct",
    "romgb_10y_pct",
)

CORE_QPM_HIST_COLS: tuple[str, ...] = (
    "output_gap_mvf_pct",
    "ulc_gap_pct",
    "reer_gap_pct",
    "pi_all_qoq_ann_pct",
    "pi_core_qoq_ann_pct",
    "pi_food_qoq_ann_pct",
    "pi_energy_qoq_ann_pct",
    "pi_all_4q_pct",
    "robor_3m_pct",
    "eur_ron_avg",
    "ircc_proxy_pct",
)


def _is_finite_row(row: pd.Series, cols: tuple[str, ...]) -> bool:
    for col in cols:
        if col not in row.index:
            return False
        val = row[col]
        if pd.isna(val) or not np.isfinite(float(val)):
            return False
    return True


def detect_last_complete_year(a_df: pd.DataFrame) -> int:
    """Identifică ultimul an istoric complet cu toate seriile de ancorare FPP/SRDSF valide."""
    df = a_df.copy()
    df.index = df.index.astype(int)
    years_desc = sorted(df.index.tolist(), reverse=True)
    for yr in years_desc:
        if (yr - 1) not in df.index:
            continue
        prev_debt = df.loc[yr - 1, "gov_debt_mln_ron"] if "gov_debt_mln_ron" in df.columns else np.nan
        if pd.isna(prev_debt) or not np.isfinite(float(prev_debt)):
            continue
        if _is_finite_row(df.loc[yr], CORE_ANNUAL_ANCHOR_COLS):
            return int(yr)
    raise ValueError("Nu s-a putut identifica niciun an istoric complet cu toate seriile CORE_ANNUAL_ANCHOR_COLS.")


def detect_last_complete_qpm_quarter(hist_q_df: pd.DataFrame) -> str:
    """Identifică ultimul trimestru complet cu toate stările QPM necesare valide."""
    quarters_desc = sorted([str(q) for q in hist_q_df.index], reverse=True)
    for q in quarters_desc:
        if _is_finite_row(hist_q_df.loc[q], CORE_QPM_HIST_COLS):
            return q
    raise ValueError("Nu s-a putut identifica niciun trimestru complet pentru QPM.")


def resolve_forecast_horizon(a_df: pd.DataFrame, n_years: int = 6) -> list[int]:
    """Returnează orizontul rolling de prognoză [anchor+1 .. anchor+n_years]."""
    anchor = detect_last_complete_year(a_df)
    return [anchor + i for i in range(1, n_years + 1)]


def resolve_qpm_quarters(anchor_year: int, n_years: int = 6) -> list[str]:
    """Returnează lista trimestrelor de prognoză QPM pentru orizontul rolling."""
    return pd.period_range(f"{anchor_year + 1}Q1", f"{anchor_year + n_years}Q4", freq="Q").astype(str).tolist()


def lookup_year_param(mapping: dict[Any, float], year: int, default: float = 0.0) -> float:
    """Caută parametrul anual într-un dicționar YAML, cu clamp pe capete la extinderea orizontului."""
    if not mapping:
        return float(default)
    norm = {int(k): float(v) for k, v in mapping.items()}
    if year in norm:
        return norm[year]
    min_k, max_k = min(norm), max(norm)
    return norm[max_k] if year > max_k else norm[min_k]


def lookup_horizon_param(
    scen_cfg: dict[str, Any],
    key: str,
    year: int,
    h_idx: int,
    anchor_year: int,
    default: float = 0.0,
) -> float:
    """Rezolvă parametrul de scenariu păstrând calibrarea 2025 verbatim și suportând rularea rolling >2025."""
    if anchor_year > 2025:
        rolling = scen_cfg.get("rolling_offsets") or {}
        if key in rolling and isinstance(rolling[key], list) and rolling[key]:
            seq = rolling[key]
            idx = min(max(h_idx, 0), len(seq) - 1)
            return float(seq[idx])
    return lookup_year_param(scen_cfg.get(key) or {}, year, default=default)


def load_data_vintage(outputs_dir: Path | None = None) -> dict[str, Any]:
    """Încarcă în siguranță outputs/data_vintage.json dacă există."""
    target_dir = outputs_dir or DEFAULT_OUTPUTS_DIR
    vpath = target_dir / "data_vintage.json"
    if not vpath.exists():
        return {}
    try:
        return json.loads(vpath.read_text(encoding="utf-8"))
    except Exception:
        return {}
