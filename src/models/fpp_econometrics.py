"""Estimarea econometrică a ecuațiilor comportamentale FPP (ECM Real, Extern & Elasticități Fiscale)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from src.models.horizon import detect_last_complete_year

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _clip(val: float, low: float, high: float) -> float:
    return float(np.clip(val, low, high))


def _estimate_ecm(
    y_level: pd.Series,
    x_level: pd.Series,
    extra_d_vars: dict[str, pd.Series] | None = None,
    covid_q: str = "2020Q2",
    start_q: str = "2006Q1",
    end_q: str | None = None,
) -> dict[str, Any]:
    """
    Estimează un model ECM în doi pași (Engle-Granger):
      Pas 1: ln(Y_t) = c0 + theta * ln(X_t) + EC_t
      Pas 2: dln(Y_t) = a0 + a1*dln(X_t) + sum(b_k * extra_k) + dum_covid + lambda * EC_{t-1} + u_t
    """
    df = pd.DataFrame({"y": y_level, "x": x_level})
    if extra_d_vars:
        for k, s in extra_d_vars.items():
            df[k] = s
    mask = df.index >= start_q
    if end_q is not None:
        mask = mask & (df.index <= end_q)
    df = df.loc[mask].dropna()

    # Pas 1: relație pe termen lung în log-nivel
    ly = np.log(df["y"])
    lx = np.log(df["x"])
    X_lr = sm.add_constant(lx)
    lr_res = sm.OLS(ly, X_lr).fit()
    ec = lr_res.resid

    # Pas 2: dinamică pe termen scurt ECM
    reg_df = pd.DataFrame(
        {
            "dy": ly.diff(),
            "dx": lx.diff(),
            "ec_lag": ec.shift(1),
            "dum_covid": (df.index == covid_q).astype(float),
        },
        index=df.index,
    )
    if extra_d_vars:
        for k in extra_d_vars:
            reg_df[k] = df[k]

    reg_df = reg_df.dropna()
    exog_cols = ["dx", "ec_lag", "dum_covid"] + (list(extra_d_vars.keys()) if extra_d_vars else [])
    X_sr = sm.add_constant(reg_df[exog_cols])
    sr_res = sm.OLS(reg_df["dy"], X_sr).fit(cov_type="HAC", cov_kwds={"maxlags": 4})

    return {
        "sample": f"{reg_df.index.min()}..{reg_df.index.max()}",
        "n_obs": int(sr_res.nobs),
        "long_run_elasticity": float(lr_res.params.iloc[1]),
        "long_run_r2": float(lr_res.rsquared),
        "short_run_dx": float(sr_res.params["dx"]),
        "short_run_dx_tstat": float(sr_res.tvalues["dx"]),
        "ec_speed_lambda": float(sr_res.params["ec_lag"]),
        "ec_speed_tstat": float(sr_res.tvalues["ec_lag"]),
        "extra_params": {k: float(sr_res.params[k]) for k in (extra_d_vars or {})},
        "extra_tstats": {k: float(sr_res.tvalues[k]) for k in (extra_d_vars or {})},
        "ecm_r2": float(sr_res.rsquared),
    }


def _estimate_annual_tax_elasticity(
    rev_series: pd.Series,
    base_series: pd.Series,
    start_year: int = 2006,
    end_year: int | None = None,
) -> dict[str, Any]:
    """Estimează elasticitatea fiscală anuală Δln(Venit) = α + η * Δln(Bază)."""
    df = pd.DataFrame({"r": rev_series, "b": base_series})
    mask = df.index >= start_year
    if end_year is not None:
        mask = mask & (df.index <= end_year)
    df = df.loc[mask].dropna()
    dln_r = np.log(df["r"]).diff()
    dln_b = np.log(df["b"]).diff()
    reg = pd.DataFrame({"dr": dln_r, "db": dln_b, "dum_2020": (df.index == 2020).astype(float)}).dropna()
    res = sm.OLS(reg["dr"], sm.add_constant(reg[["db", "dum_2020"]])).fit()
    return {
        "sample": f"{int(reg.index.min())}..{int(reg.index.max())}",
        "n_obs": int(res.nobs),
        "elasticity": float(res.params["db"]),
        "t_stat": float(res.tvalues["db"]),
        "r2": float(res.rsquared),
    }


def estimate_all_fpp_parameters(save: bool = True) -> dict[str, Any]:
    """Rulează estimarea completă ECM (Real, Extern) + Elasticități Fiscale și aplică guardrails FMI."""
    q_df = pd.read_csv(PROCESSED_DIR / "ro_macro_quarterly.csv", index_col=0)
    a_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)

    # 1. Sector Real: Consum Privat & FBCF
    anchor_year = detect_last_complete_year(a_df)
    end_q_ecm = f"{anchor_year}Q4"
    d_r_lag = (q_df["robor_real_expost_pct"].diff() / 100.0).shift(1)
    cons_est = _estimate_ecm(
        y_level=q_df["cons_priv_real_sca_clv"],
        x_level=q_df["gdp_real_sca_clv"],
        extra_d_vars={"d_real_rate_lag": d_r_lag},
        end_q=end_q_ecm,
    )
    gfcf_est = _estimate_ecm(
        y_level=q_df["gfcf_real_sca_clv"],
        x_level=q_df["gdp_non_agri_real_sca_clv"],
        extra_d_vars={"d_real_rate_lag": d_r_lag},
        end_q=end_q_ecm,
    )

    # 2. Sector Extern: Exporturi și Importuri pe cerere ponderată (DD_w)
    dln_reer = np.log(q_df["reer_ea20_cpi_idx"]).diff()
    exp_est = _estimate_ecm(
        y_level=q_df["exports_real_sca_clv"],
        x_level=q_df["gdp_ea20_real_sca_clv"],
        extra_d_vars={"dln_reer": dln_reer},
        end_q=end_q_ecm,
    )

    # Cerere ponderată pe conținut de import: DD_w = 0.30*C_p + 0.35*I + 0.35*X
    dd_w = (
        0.30 * q_df["cons_priv_real_sca_clv"]
        + 0.35 * q_df["gfcf_real_sca_clv"]
        + 0.35 * q_df["exports_real_sca_clv"]
    )
    imp_est = _estimate_ecm(
        y_level=q_df["imports_real_sca_clv"],
        x_level=dd_w,
        extra_d_vars={"dln_reer": dln_reer},
        end_q=end_q_ecm,
    )

    # 3. Sector Fiscal: Elasticități anuale pe baze macroeconomice
    vat_base = a_df["cons_priv_nom_nsa_mln_ron"] + a_df["gov_inv_mln_ron"]
    tax_indir_est = _estimate_annual_tax_elasticity(a_df["gov_tax_prod_vat_mln_ron"], vat_base, end_year=anchor_year)
    tax_dir_est = _estimate_annual_tax_elasticity(a_df["gov_tax_inc_wealth_mln_ron"], a_df["gdp_nom_nsa_mln_ron"], end_year=anchor_year)
    soc_contrib_est = _estimate_annual_tax_elasticity(a_df["gov_soc_contrib_mln_ron"], a_df["gdp_nom_nsa_mln_ron"], end_year=anchor_year)

    # 4. Calibrare cu guardrails economice (din Cap. 5 al documentului metodologic)
    calibrated = {
        "cons_priv": {
            "lr_elast_gdp": _clip(cons_est["long_run_elasticity"], 0.85, 1.15),
            "sr_elast_gdp": _clip(cons_est["short_run_dx"], 0.50, 1.10),
            "semi_elast_real_rate": _clip(cons_est["extra_params"]["d_real_rate_lag"], -0.60, -0.05),
            "ec_speed": _clip(cons_est["ec_speed_lambda"], -0.55, -0.08),
        },
        "gfcf": {
            "lr_elast_gdp": _clip(gfcf_est["long_run_elasticity"], 0.90, 1.45),
            "sr_elast_gdp": _clip(gfcf_est["short_run_dx"], 0.70, 1.80),
            "semi_elast_real_rate": _clip(gfcf_est["extra_params"]["d_real_rate_lag"], -1.20, -0.10),
            "ec_speed": _clip(gfcf_est["ec_speed_lambda"], -0.50, -0.08),
        },
        "exports": {
            "lr_elast_ea20": _clip(exp_est["long_run_elasticity"], 1.10, 2.50),
            "sr_elast_ea20": _clip(exp_est["short_run_dx"], 0.90, 2.40),
            "elast_reer": _clip(exp_est["extra_params"]["dln_reer"], -0.60, -0.10),
            "ec_speed": _clip(exp_est["ec_speed_lambda"], -0.45, -0.08),
        },
        "imports": {
            "lr_elast_ddw": _clip(imp_est["long_run_elasticity"], 0.90, 1.35),
            "sr_elast_ddw": _clip(imp_est["short_run_dx"], 0.75, 1.30),
            "elast_reer": _clip(imp_est["extra_params"]["dln_reer"], 0.05, 0.50),
            "ec_speed": _clip(imp_est["ec_speed_lambda"], -0.45, -0.08),
        },
        "fiscal_elasticities": {
            "indirect_vat": _clip(tax_indir_est["elasticity"], 0.95, 1.15),
            "direct_income_profit": _clip(tax_dir_est["elasticity"], 1.00, 1.30),
            "social_contributions": _clip(soc_contrib_est["elasticity"], 0.95, 1.10),
            "other_rev": 0.95,
        },
    }

    payload = {
        "estimated": {
            "cons_priv_ecm": cons_est,
            "gfcf_ecm": gfcf_est,
            "exports_ecm": exp_est,
            "imports_ecm": imp_est,
            "tax_indirect_vat": tax_indir_est,
            "tax_direct_inc_profit": tax_dir_est,
            "social_contributions": soc_contrib_est,
        },
        "calibrated": calibrated,
    }

    if save:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUTPUT_DIR / "fpp_estimated_parameters.json"
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Parametri estimați și calibrați salvați în: {out_path}")

    return payload


if __name__ == "__main__":
    res = estimate_all_fpp_parameters(save=True)
    print("\n=== Rezumat Parametri Calibrați ===")
    print(json.dumps(res["calibrated"], indent=2, ensure_ascii=False))
