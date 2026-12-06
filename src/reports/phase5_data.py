"""Utilitar partajat pentru încărcarea și pregătirea datelor reale ale Fazei 5 (RO-FPP/QPM)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.models.horizon import detect_last_complete_year, load_data_vintage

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


def get_horizon_meta(bundle: dict[str, Any]) -> dict[str, Any]:
    """Extrage metadatele dinamice ale orizontului, ancorei și vintage-ului curent."""
    a_df = bundle["annual_hist_df"].set_index("year")
    anchor_year = detect_last_complete_year(a_df)

    sum_df = bundle["summary_df"]
    horizon = sorted(int(y) for y in sum_df["year"].unique())
    h_start = horizon[0]
    h_mid = horizon[-2] if len(horizon) >= 2 else horizon[-1]
    h_end = horizon[-1]

    base_q = bundle["coupled_fpp"]
    q_df = bundle["coupled_qpm"]["baseline"]
    q_col = "quarter" if "quarter" in q_df.columns else q_df.index.name
    q_vals = q_df[q_col].tolist() if q_col and q_col in q_df.columns else list(q_df.index.astype(str))
    q_start = str(q_vals[0])
    q_end = str(q_vals[-1])

    q_hist = bundle["qpm_hist_df"]
    qh_col = "quarter" if "quarter" in q_hist.columns else q_hist.index.name
    qh_vals = q_hist[qh_col].dropna().astype(str).tolist() if qh_col and qh_col in q_hist.columns else list(q_hist.index.astype(str))
    last_hist_q = qh_vals[-1]

    decomp = bundle["decomp_df"]
    d_col = "quarter" if "quarter" in decomp.columns else decomp.index.name
    d_vals = decomp[d_col].dropna().astype(str).tolist() if d_col and d_col in decomp.columns else list(decomp.index.astype(str))
    decomp_start = d_vals[0]
    decomp_end = d_vals[-1]

    vintage = load_data_vintage(OUTPUTS_DIR)
    return {
        "anchor_year": anchor_year,
        "horizon": horizon,
        "h_start": h_start,
        "h_mid": h_mid,
        "h_end": h_end,
        "q_start": q_start,
        "q_end": q_end,
        "last_hist_q": last_hist_q,
        "decomp_start": decomp_start,
        "decomp_end": decomp_end,
        "n_zc": int(len(bundle["zc_df"])),
        "n_zc_pass": int((bundle["zc_df"]["status"] == "PASS").sum()),
        "vintage": vintage,
    }


def extract_anchor(bundle: dict[str, Any]) -> dict[str, float]:
    """Extrage valorile realizate din ultimul an istoric complet."""
    a_df = bundle["annual_hist_df"].set_index("year")
    anchor_year = detect_last_complete_year(a_df)
    row = a_df.loc[anchor_year]
    return {
        "anchor_year": float(anchor_year),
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


extract_anchor_2025 = extract_anchor
