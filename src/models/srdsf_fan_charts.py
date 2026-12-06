"""Simulări Monte Carlo SRDSF (Fan Charts Datorie Publică — 1.000 traiectorii corelate)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.models.horizon import detect_last_complete_year

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


def estimate_historical_shock_cov(a_df: pd.DataFrame, anchor_year: int | None = None) -> np.ndarray:
    """
    Estimează matricea de covarianță empirică a inovațiilor anuale (2007–anchor_year) pe vectorul:
      [dg_real_pp, dinfl_pp, dspread_bps, de_fx_pct, dpb_pp]
    cu winsorizare blândă la ±2.5 SD pentru atenuarea outlierului 2020.
    """
    end_yr = anchor_year if anchor_year is not None else detect_last_complete_year(a_df)
    sub = a_df.loc[2006:end_yr].copy()
    innov = pd.DataFrame({
        "dg_real": sub["gdp_real_yoy_pct"].diff(),
        "dinfl": sub["hicp_ro_all_yoy_pct"].diff(),
        "dspread": sub["sovereign_spread_bps"].diff(),
        "de_fx": sub["eur_ron_eop"].pct_change(fill_method=None) * 100.0,
        "dpb": sub["gov_primary_bal_pct_gdp"].diff(),
    }).dropna()

    # Winsorizare ±2.5 SD per coloană
    for col in innov.columns:
        mu = innov[col].mean()
        sd = innov[col].std()
        innov[col] = innov[col].clip(mu - 2.5 * sd, mu + 2.5 * sd)

    # Reducere ușoară de scală (0.75) pentru a reflecta orizontul condiționat de regim stabil post-UE
    cov = np.cov(innov.values, rowvar=False) * 0.75
    return cov


def run_srdsf_monte_carlo(
    coupled_fpp_dict: dict[str, pd.DataFrame],
    a_df: pd.DataFrame,
    scenarios: tuple[str, ...] = ("baseline", "edp_adjustment"),
    n_sims: int = 1000,
    seed: int = 42,
) -> pd.DataFrame:
    """Rulează n_sims simulări Monte Carlo corelate în jurul traiectoriilor cuplate FPP↔QPM."""
    anchor_year = detect_last_complete_year(a_df)
    cov = estimate_historical_shock_cov(a_df, anchor_year=anchor_year)
    rng = np.random.default_rng(seed)

    r_anch = a_df.loc[anchor_year]
    d_anch_pct = float(r_anch["gov_debt_pct_gdp"])
    y_anch_nom = float(r_anch["gdp_nom_nsa_mln_ron"])
    d_anch_tot = float(r_anch["gov_debt_mln_ron"])
    alpha_fx_anch = float(r_anch.get("gov_debt_fx_share_pct", 52.86)) / 100.0
    e_anch_eop = float(r_anch["eur_ron_eop"])
    d_prev_yr_tot = float(a_df.loc[anchor_year - 1, "gov_debt_mln_ron"])
    i_eff_anch = float(r_anch["gov_interest_mln_ron"]) / d_prev_yr_tot

    rows: list[dict[str, Any]] = []

    for sc_name in scenarios:
        fpp_df = coupled_fpp_dict[sc_name]
        years = sorted(fpp_df.index.tolist())
        H = len(years)
        debt_paths = np.zeros((n_sims, H), dtype=float)

        # Șocuri corelate 5D: (n_sims, H, 5)
        eps = rng.multivariate_normal(mean=np.zeros(5), cov=cov, size=(n_sims, H))

        for s in range(n_sims):
            d_prev_pct = d_anch_pct
            d_prev_tot = d_anch_tot
            y_prev_nom = y_anch_nom
            alpha_fx = alpha_fx_anch
            i_eff_prev = i_eff_anch
            e_eop_prev = e_anch_eop

            for h_idx, yr in enumerate(years):
                base_row = fpp_df.loc[yr]
                dg, dpi, dspr, de_pct, dpb = eps[s, h_idx]

                g_real = max(-4.5, float(base_row["gdp_real_yoy_pct"]) + dg)
                infl = max(0.0, float(base_row["inflation_ro_pct"]) + dpi)
                g_nom = (1.0 + g_real / 100.0) * (1.0 + infl / 100.0) - 1.0
                y_nom = y_prev_nom * (1.0 + g_nom)

                # Curs EoP cu șoc corelat față de variația baseline
                e_base_prev = e_anch_eop if h_idx == 0 else float(fpp_df.loc[years[h_idx - 1], "eur_ron_eop"])
                base_de_pct = (float(base_row["eur_ron_eop"]) / e_base_prev - 1.0) * 100.0
                e_eop = e_eop_prev * (1.0 + (base_de_pct + de_pct) / 100.0)
                eps_fx = e_eop / e_eop_prev - 1.0

                # Dobândă efectivă actualizată cu 18% rollover la randamentul cu șoc de spread
                marg_rate = (float(base_row["romgb_10y_pct"]) + dspr / 100.0) / 100.0
                i_eff = 0.82 * i_eff_prev + 0.18 * max(0.02, marg_rate)

                # Sold primar cu stabilizator automat + șoc fiscal
                pb_pct = float(base_row["gov_primary_bal_pct_gdp"]) + dpb + 0.35 * (dg / 100.0) * 100.0
                sfa_pct = float(base_row["sfa_pct_gdp"])

                snowball = ((i_eff - g_nom) / (1.0 + g_nom)) * d_prev_pct
                fx_reval = (alpha_fx * eps_fx / (1.0 + g_nom)) * d_prev_pct
                d_pct = max(10.0, d_prev_pct + snowball + fx_reval - pb_pct + sfa_pct)

                debt_paths[s, h_idx] = d_pct

                d_prev_pct = d_pct
                y_prev_nom = y_nom
                d_prev_tot = (d_pct / 100.0) * y_nom
                i_eff_prev = i_eff
                e_eop_prev = e_eop
                alpha_fx = float(base_row["gov_debt_fx_share_pct"]) / 100.0

        for h_idx, yr in enumerate(years):
            vals = debt_paths[:, h_idx]
            p10, p25, p50, p75, p90 = np.percentile(vals, [10, 25, 50, 75, 90])
            prob_stab = (
                float(np.mean(debt_paths[:, h_idx] <= debt_paths[:, h_idx - 1]) * 100.0)
                if h_idx > 0
                else float(np.mean(vals <= d_anch_pct) * 100.0)
            )
            rows.append({
                "scenario": sc_name,
                "year": yr,
                "deterministic_debt_pct": float(fpp_df.loc[yr, "gov_debt_pct_gdp"]),
                "p10": float(p10),
                "p25": float(p25),
                "p50": float(p50),
                "p75": float(p75),
                "p90": float(p90),
                "prob_above_60_pct": float(np.mean(vals > 60.0) * 100.0),
                "prob_above_75_pct": float(np.mean(vals > 75.0) * 100.0),
                "prob_debt_stabilizing_pct": prob_stab,
            })

    return pd.DataFrame(rows)
