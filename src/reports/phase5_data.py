"""Utilitar partajat pentru încărcarea și pregătirea datelor reale ale Fazei 5 (RO-FPP/QPM)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
CONFIG_DIR = PROJECT_ROOT / "config"

PALETTE = {
    "navy": "#0F2942",
    "blue": "#1E5B88",
    "green": "#2E7D32",
    "red": "#C62828",
    "gold": "#C59B27",
    "slate": "#475569",
    "light_bg": "#F4F7FA",
    "border": "#DCE3EC",
}

SCENARIO_ORDER = ["baseline", "edp_adjustment", "adverse_fx_rates"]

SCENARIO_LABELS = {
    "baseline": "Baseline (Politici legiferate post-2026)",
    "edp_adjustment": "Consolidare EDP (<3% PIB)",
    "adverse_fx_rates": "Stres Advers (Recesiune UE + FX +10% + Spread +150 bps)",
}

SCENARIO_SHORT = {
    "baseline": "Baseline",
    "edp_adjustment": "Consolidare EDP",
    "adverse_fx_rates": "Stres Advers",
}

SCENARIO_SHORT_EN = {
    "baseline": "Baseline",
    "edp_adjustment": "EDP Consolidation",
    "adverse_fx_rates": "Adverse Stress",
}

SCENARIO_COLORS = {
    "baseline": "#1E5B88",
    "edp_adjustment": "#2E7D32",
    "adverse_fx_rates": "#C62828",
}

IRF_LABELS = {
    "monetary_plus_100bps": "Șoc Politică Monetară (+100 bps BNR)",
    "fiscal_consolidation_minus_1pp": "Consolidare Fiscală (-1 pp PIB impuls)",
    "fx_depreciation_plus_5pct": "Șoc Depreciere EUR/RON (+5% UIP)",
    "ea20_recession_minus_1pp": "Recesiune Zona Euro (-1 pp Output Gap UE)",
    "energy_vat_supply_shock": "Șoc Ofertă Energie / TVA (+2 pp inflație)",
}

IRF_LABELS_EN = {
    "monetary_plus_100bps": "Monetary Policy Shock (+100 bps NBR)",
    "fiscal_consolidation_minus_1pp": "Fiscal Consolidation (-1 pp GDP impulse)",
    "fx_depreciation_plus_5pct": "EUR/RON Depreciation Shock (+5% UIP)",
    "ea20_recession_minus_1pp": "Euro Area Recession (-1 pp EA20 Output Gap)",
    "energy_vat_supply_shock": "Energy / VAT Supply Shock (+2 pp inflation)",
}

FIGURE_FILES = {
    "mvf_gap": OUTPUTS_DIR / "qpm_potential_gdp_and_gap.png",
    "irfs": OUTPUTS_DIR / "qpm_canonical_irfs.png",
    "decomp": OUTPUTS_DIR / "phase4_historical_decomposition.png",
    "scenarios": OUTPUTS_DIR / "phase4_coupled_scenarios.png",
    "fan_charts": OUTPUTS_DIR / "phase4_srdsf_fan_charts.png",
}


def encode_png_data_uri(path: Path) -> str:
    """Codifică un fișier PNG în format data URI base64 pentru încorporare offline."""
    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def load_phase5_bundle() -> dict[str, Any]:
    """Încarcă toate tabelele, parametrii și rapoartele de validare generate în Fazele 1–4."""
    summary_df = pd.read_csv(OUTPUTS_DIR / "coupled_scenarios_summary.csv")
    fan_df = pd.read_csv(OUTPUTS_DIR / "srdsf_fan_charts_percentiles.csv")
    backtest_df = pd.read_csv(OUTPUTS_DIR / "backtest_rmse_summary.csv")
    decomp_df = pd.read_csv(OUTPUTS_DIR / "historical_shock_decomposition.csv")
    irf_df = pd.read_csv(OUTPUTS_DIR / "qpm_irf_results.csv")
    zc_df = pd.read_csv(OUTPUTS_DIR / "coupled_zero_checks.csv")
    annual_hist_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv")
    qpm_hist_df = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv")

    with (OUTPUTS_DIR / "fpp_estimated_parameters.json").open("r", encoding="utf-8") as fh:
        est_params = json.load(fh)
    with (OUTPUTS_DIR / "coupled_convergence_report.json").open("r", encoding="utf-8") as fh:
        conv_report = json.load(fh)

    coupled_fpp = {
        sc: pd.read_csv(PROCESSED_DIR / f"coupled_fpp_{sc}.csv")
        for sc in SCENARIO_ORDER
    }
    coupled_qpm = {
        sc: pd.read_csv(PROCESSED_DIR / f"coupled_qpm_{sc}.csv")
        for sc in SCENARIO_ORDER
    }

    return {
        "summary_df": summary_df,
        "fan_df": fan_df,
        "backtest_df": backtest_df,
        "decomp_df": decomp_df,
        "irf_df": irf_df,
        "zc_df": zc_df,
        "annual_hist_df": annual_hist_df,
        "qpm_hist_df": qpm_hist_df,
        "est_params": est_params,
        "conv_report": conv_report,
        "coupled_fpp": coupled_fpp,
        "coupled_qpm": coupled_qpm,
    }


def extract_anchor_2025(bundle: dict[str, Any]) -> dict[str, float]:
    """Extrage valorile realizate/ancoră 2025 din panoul anual istoric."""
    row = bundle["annual_hist_df"].set_index("year").loc[2025]
    return {
        "gdp_nom_bn_ron": float(row["gdp_nom_nsa_mln_ron"]) / 1000.0,
        "gdp_real_yoy_pct": float(row["gdp_real_yoy_pct"]),
        "inflation_ro_pct": float(row["hicp_ro_all_yoy_pct"]),
        "gov_rev_pct_gdp": float(row["gov_rev_pct_gdp"]),
        "gov_exp_pct_gdp": float(row["gov_exp_pct_gdp"]),
        "gov_bal_pct_gdp": float(row["gov_bal_pct_gdp"]),
        "gov_debt_pct_gdp": float(row["gov_debt_pct_gdp"]),
        "gov_debt_fx_share_pct": float(row["gov_debt_fx_share_pct"]),
        "bop_ca_pct_gdp": float(row["bop_ca_pct_gdp"]),
        "reserves_bn_eur": float(row["reserves_mln_eur"]) / 1000.0,
        "robor_3m_pct": float(row["robor_3m_pct"]),
        "romgb_10y_pct": float(row["romgb_10y_pct"]),
        "sovereign_spread_bps": float(row["sovereign_spread_bps"]),
        "eur_ron_avg": float(row["eur_ron_avg"]),
        "eur_ron_eop": float(row["eur_ron_eop"]),
    }
