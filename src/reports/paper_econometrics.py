"""Diagnostic econometric complet pentru Research Paper-ul RO-FPP/QPM (doar citire, fără modificarea modelelor)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
import yaml
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, het_breuschpagan
from statsmodels.stats.stattools import durbin_watson, jarque_bera
from statsmodels.tsa.stattools import adfuller

from src.models.horizon import detect_last_complete_year
from src.models.potential_gdp_mvf import RomaniaMVF

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
CONFIG_DIR = PROJECT_ROOT / "config"


def _adf_summary(series: pd.Series, name: str, label: str, regression: str = "ct") -> dict[str, Any]:
    """Calculează testul ADF pe nivel și primă diferență cu selecție automată AIC."""
    s = series.dropna().astype(float)
    res_lvl = adfuller(s.values, autolag="AIC", regression=regression)
    ds = s.diff().dropna()
    res_diff = adfuller(ds.values, autolag="AIC", regression="c")

    p_lvl = float(res_lvl[1])
    p_dif = float(res_diff[1])
    if p_lvl < 0.05:
        order = "I(0)"
    elif p_dif < 0.05:
        order = "I(1)"
    else:
        order = "I(2)/incert"

    return {
        "name": name,
        "label": label,
        "n_obs": int(len(s)),
        "level_stat": float(res_lvl[0]),
        "level_pval": p_lvl,
        "level_lags": int(res_lvl[2]),
        "diff_stat": float(res_diff[0]),
        "diff_pval": p_dif,
        "diff_lags": int(res_diff[2]),
        "order": order,
    }


def _pack_coefs(res: Any, names: list[str]) -> list[dict[str, Any]]:
    """Extrage coeficient, eroare standard, t-stat și p-value pentru fiecare regresor."""
    out = []
    for k in names:
        out.append(
            {
                "param": k,
                "coef": float(res.params[k]),
                "se": float(res.bse[k]),
                "t_stat": float(res.tvalues[k]),
                "p_val": float(res.pvalues[k]),
            }
        )
    return out


def _ols_diagnostics(res: Any, nlags_bg: int = 4) -> dict[str, Any]:
    """Calculează indicatorii de diagnostic rezidual DW, BG LM, Jarque-Bera și Breusch-Pagan."""
    resid = np.asarray(res.resid, dtype=float)
    dw = float(durbin_watson(resid))
    try:
        bg_stat, bg_pval, _, _ = acorr_breusch_godfrey(res, nlags=min(nlags_bg, max(1, len(resid) // 4)))
    except Exception:
        bg_stat, bg_pval = float("nan"), float("nan")
    try:
        jb_stat, jb_pval, _, _ = jarque_bera(resid)
    except Exception:
        jb_stat, jb_pval = float("nan"), float("nan")
    try:
        bp_stat, bp_pval, _, _ = het_breuschpagan(resid, res.model.exog)
    except Exception:
        bp_stat, bp_pval = float("nan"), float("nan")

    return {
        "n_obs": int(res.nobs),
        "r2": float(res.rsquared),
        "r2_adj": float(res.rsquared_adj),
        "f_stat": float(res.fvalue) if res.fvalue is not None else float("nan"),
        "f_pval": float(res.f_pvalue) if res.f_pvalue is not None else float("nan"),
        "aic": float(res.aic),
        "bic": float(res.bic),
        "sigma_reg": float(np.sqrt(res.mse_resid)),
        "durbin_watson": dw,
        "bg_lm_stat": float(bg_stat),
        "bg_lm_pval": float(bg_pval),
        "jb_stat": float(jb_stat),
        "jb_pval": float(jb_pval),
        "bp_stat": float(bp_stat),
        "bp_pval": float(bp_pval),
    }


def _detailed_ecm(
    key: str,
    label: str,
    y_level: pd.Series,
    x_level: pd.Series,
    extra_d_vars: dict[str, pd.Series],
    covid_q: str = "2020Q2",
    start_q: str = "2006Q1",
    end_q: str = "2025Q4",
) -> dict[str, Any]:
    """Estimează detaliat ECM în 2 pași (Engle-Granger + HAC Newey-West maxlags=4) cu diagnostice complete."""
    df = pd.DataFrame({"y": y_level, "x": x_level})
    for k, s in extra_d_vars.items():
        df[k] = s
    df = df.loc[(df.index >= start_q) & (df.index <= end_q)].dropna()

    ly = np.log(df["y"])
    lx = np.log(df["x"])
    X_lr = sm.add_constant(lx.rename("x_ln"))
    lr_res = sm.OLS(ly, X_lr).fit()
    ec = lr_res.resid
    ec_adf = adfuller(ec.values, autolag="AIC", regression="n")

    reg_df = pd.DataFrame(
        {
            "dy": ly.diff(),
            "dx": lx.diff(),
            "ec_lag": ec.shift(1),
            "dum_covid": (df.index == covid_q).astype(float),
        },
        index=df.index,
    )
    for k in extra_d_vars:
        reg_df[k] = df[k]
    reg_df = reg_df.dropna()

    exog_cols = ["const", "dx", "ec_lag", "dum_covid"] + list(extra_d_vars.keys())
    X_sr = sm.add_constant(reg_df[exog_cols[1:]])
    sr_res_ols = sm.OLS(reg_df["dy"], X_sr).fit()
    sr_res_hac = sm.OLS(reg_df["dy"], X_sr).fit(cov_type="HAC", cov_kwds={"maxlags": 4})

    return {
        "key": key,
        "label": label,
        "sample_lr": f"{df.index.min()}..{df.index.max()}",
        "sample_sr": f"{reg_df.index.min()}..{reg_df.index.max()}",
        "step1_long_run": {
            "coefs": _pack_coefs(lr_res, ["const", "x_ln"]),
            "r2": float(lr_res.rsquared),
            "r2_adj": float(lr_res.rsquared_adj),
            "n_obs": int(lr_res.nobs),
            "ec_adf_stat": float(ec_adf[0]),
            "ec_adf_pval": float(ec_adf[1]),
            "ec_adf_lags": int(ec_adf[2]),
        },
        "step2_ecm_hac": {
            "coefs": _pack_coefs(sr_res_hac, exog_cols),
            "diagnostics": _ols_diagnostics(sr_res_ols, nlags_bg=4),
            "hac_f_stat": float(sr_res_hac.fvalue) if sr_res_hac.fvalue is not None else float("nan"),
            "hac_f_pval": float(sr_res_hac.f_pvalue) if sr_res_hac.f_pvalue is not None else float("nan"),
        },
    }


def _detailed_fiscal(
    key: str,
    label: str,
    rev_series: pd.Series,
    base_series: pd.Series,
    start_year: int = 2006,
    end_year: int = 2025,
) -> dict[str, Any]:
    """Estimează detaliat elasticitatea fiscală anuală cu diagnostice complete."""
    df = pd.DataFrame({"r": rev_series, "b": base_series})
    df = df.loc[(df.index >= start_year) & (df.index <= end_year)].dropna()
    reg = pd.DataFrame(
        {
            "dr": np.log(df["r"]).diff(),
            "db": np.log(df["b"]).diff(),
            "dum_2020": (df.index == 2020).astype(float),
        },
        index=df.index,
    ).dropna()
    X = sm.add_constant(reg[["db", "dum_2020"]])
    res = sm.OLS(reg["dr"], X).fit()
    return {
        "key": key,
        "label": label,
        "sample": f"{int(reg.index.min())}..{int(reg.index.max())}",
        "coefs": _pack_coefs(res, ["const", "db", "dum_2020"]),
        "diagnostics": _ols_diagnostics(res, nlags_bg=2),
    }


def _run_aux_ols(name: str, label: str, y: pd.Series, X_df: pd.DataFrame, maxlags: int = 4) -> dict[str, Any]:
    """Rulează o regresie auxiliară OLS-HAC pentru verificarea empirică a blocurilor structurale."""
    comb = pd.concat([y.rename("y"), X_df], axis=1).dropna()
    X = sm.add_constant(comb[list(X_df.columns)])
    res_ols = sm.OLS(comb["y"], X).fit()
    res_hac = sm.OLS(comb["y"], X).fit(cov_type="HAC", cov_kwds={"maxlags": maxlags})
    return {
        "name": name,
        "label": label,
        "sample": f"{comb.index.min()}..{comb.index.max()}",
        "coefs": _pack_coefs(res_hac, ["const"] + list(X_df.columns)),
        "diagnostics": _ols_diagnostics(res_ols, nlags_bg=min(maxlags, 4)),
    }


def run_all_paper_diagnostics(save: bool = True) -> dict[str, Any]:
    """Execută întreaga baterie econometrică și salvează JSON-ul pentru Research Paper."""
    q_df = pd.read_csv(PROCESSED_DIR / "ro_macro_quarterly.csv", index_col=0)
    a_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)
    qh_df = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)
    qpm_params = yaml.safe_load((CONFIG_DIR / "qpm_parameters.yaml").read_text(encoding="utf-8"))

    anchor_year = detect_last_complete_year(a_df)
    end_q_hist = f"{anchor_year}Q4"
    last_qh = str(qh_df.index.max())

    # 1. Teste ADF (2006Q1..end_q_hist)
    q_sub = q_df.loc[(q_df.index >= "2006Q1") & (q_df.index <= end_q_hist)]
    dd_w = (
        0.30 * q_sub["cons_priv_real_sca_clv"]
        + 0.35 * q_sub["gfcf_real_sca_clv"]
        + 0.35 * q_sub["exports_real_sca_clv"]
    )
    adf_tests = [
        _adf_summary(np.log(q_sub["gdp_real_sca_clv"]), "ln_gdp", "ln(PIB real România)", "ct"),
        _adf_summary(np.log(q_sub["gdp_non_agri_real_sca_clv"]), "ln_gdp_na", "ln(PIB non-agricol real)", "ct"),
        _adf_summary(np.log(q_sub["cons_priv_real_sca_clv"]), "ln_cons", "ln(Consum privat real)", "ct"),
        _adf_summary(np.log(q_sub["gfcf_real_sca_clv"]), "ln_gfcf", "ln(FBCF reală)", "ct"),
        _adf_summary(np.log(q_sub["exports_real_sca_clv"]), "ln_exp", "ln(Exporturi reale)", "ct"),
        _adf_summary(np.log(q_sub["imports_real_sca_clv"]), "ln_imp", "ln(Importuri reale)", "ct"),
        _adf_summary(np.log(q_sub["gdp_ea20_real_sca_clv"]), "ln_ea20", "ln(PIB real Zona Euro EA20)", "ct"),
        _adf_summary(np.log(dd_w), "ln_ddw", "ln(Cerere ponderată DD_w)", "ct"),
        _adf_summary(np.log(q_sub["reer_ea20_cpi_idx"]), "ln_reer", "ln(REER România vs. EA20)", "c"),
        _adf_summary(q_sub["robor_real_expost_pct"], "r_real", "Rată reală ex-post ROBOR 3M (%)", "c"),
        _adf_summary(q_sub["hicp_ro_all_yoy_pct"], "hicp_yoy", "Inflație IAPC România (% anual)", "c"),
    ]

    # 2. Ecuațiile ECM FPP (identic cu fpp_econometrics.py)
    d_r_lag = (q_df["robor_real_expost_pct"].diff() / 100.0).shift(1)
    dln_reer = np.log(q_df["reer_ea20_cpi_idx"]).diff()
    dd_w_full = (
        0.30 * q_df["cons_priv_real_sca_clv"]
        + 0.35 * q_df["gfcf_real_sca_clv"]
        + 0.35 * q_df["exports_real_sca_clv"]
    )
    ecm_details = {
        "cons_priv": _detailed_ecm(
            "cons_priv", "Consum Privat Real", q_df["cons_priv_real_sca_clv"], q_df["gdp_real_sca_clv"],
            {"d_real_rate_lag": d_r_lag}, end_q=end_q_hist,
        ),
        "gfcf": _detailed_ecm(
            "gfcf", "Formare Brută de Capital Fix (FBCF)", q_df["gfcf_real_sca_clv"], q_df["gdp_non_agri_real_sca_clv"],
            {"d_real_rate_lag": d_r_lag}, end_q=end_q_hist,
        ),
        "exports": _detailed_ecm(
            "exports", "Exporturi de Bunuri și Servicii", q_df["exports_real_sca_clv"], q_df["gdp_ea20_real_sca_clv"],
            {"dln_reer": dln_reer}, end_q=end_q_hist,
        ),
        "imports": _detailed_ecm(
            "imports", "Importuri de Bunuri și Servicii", q_df["imports_real_sca_clv"], dd_w_full,
            {"dln_reer": dln_reer}, end_q=end_q_hist,
        ),
    }

    # 3. Ecuațiile fiscale anuale
    vat_base = a_df["cons_priv_nom_nsa_mln_ron"] + a_df["gov_inv_mln_ron"]
    fiscal_details = {
        "tax_indirect_vat": _detailed_fiscal("tax_indirect_vat", "Taxe Indirecte (TVA / Accize)", a_df["gov_tax_prod_vat_mln_ron"], vat_base, end_year=anchor_year),
        "tax_direct_inc_profit": _detailed_fiscal("tax_direct_inc_profit", "Impozite pe Venit și Profit", a_df["gov_tax_inc_wealth_mln_ron"], a_df["gdp_nom_nsa_mln_ron"], end_year=anchor_year),
        "social_contributions": _detailed_fiscal("social_contributions", "Contribuții Sociale", a_df["gov_soc_contrib_mln_ron"], a_df["gdp_nom_nsa_mln_ron"], end_year=anchor_year),
    }

    # 4. Verificare empirică auxiliară (OLS-HAC) a blocurilor QPM (2009Q1..end_q_hist) & Primă Risc Suveran (2007..anchor_year)
    qh_sub = qh_df.loc[(qh_df.index >= "2009Q1") & (qh_df.index <= end_q_hist)].copy()
    real_rate_gap = (0.55 * qh_sub["robor_3m_pct"] + 0.45 * qh_sub["ircc_proxy_pct"]) - qh_sub["pi_all_4q_pct"] - 1.75
    is_aux = _run_aux_ols(
        "is_curve_ols",
        "Curba IS (formă redusă pe Output Gap MVF)",
        qh_sub["output_gap_mvf_pct"],
        pd.DataFrame(
            {
                "y_hat_lag1": qh_sub["output_gap_mvf_pct"].shift(1),
                "y_ea20_hat": qh_sub["output_gap_ea20_pct"],
                "real_rate_gap_lag1": real_rate_gap.shift(1),
                "reer_gap_lag1": qh_sub["reer_gap_pct"].shift(1),
            },
            index=qh_sub.index,
        ),
    )

    pi_core_clean = qh_sub["pi_core_qoq_ann_pct"].where(qh_sub["pi_core_qoq_ann_pct"].abs() < 25.0)
    phillips_aux = _run_aux_ols(
        "phillips_core_ols",
        "Curba Phillips Core (formă redusă backward-looking)",
        pi_core_clean,
        pd.DataFrame(
            {
                "pi_core_lag1": pi_core_clean.shift(1),
                "y_hat_lag1": qh_sub["output_gap_mvf_pct"].shift(1),
                "ulc_hat_lag1": qh_sub["ulc_gap_pct"].shift(1),
                "reer_gap_lag1": qh_sub["reer_gap_pct"].shift(1),
                "pi_nrg": qh_sub["pi_energy_qoq_ann_pct"],
            },
            index=qh_sub.index,
        ),
    )

    ulc_aux = _run_aux_ols(
        "ulc_ols",
        "Dinamica Costului Unitar cu Munca (ULC Gap)",
        qh_sub["ulc_gap_pct"],
        pd.DataFrame(
            {
                "ulc_hat_lag1": qh_sub["ulc_gap_pct"].shift(1),
                "y_hat": qh_sub["output_gap_mvf_pct"],
            },
            index=qh_sub.index,
        ),
    )

    taylor_aux = _run_aux_ols(
        "taylor_rule_ols",
        "Regula Taylor empirică (ROBOR 3M ca proxy al ratei BNR)",
        qh_sub["robor_3m_pct"],
        pd.DataFrame(
            {
                "robor_lag1": qh_sub["robor_3m_pct"].shift(1),
                "infl_dev_25": qh_sub["pi_all_4q_pct"] - 2.5,
                "y_hat": qh_sub["output_gap_mvf_pct"],
            },
            index=qh_sub.index,
        ),
    )

    a_sub = a_df.loc[(a_df.index >= 2007) & (a_df.index <= anchor_year)].copy()
    spread_aux = _run_aux_ols(
        "sovereign_spread_ols",
        f"Prima de Risc Suveran ROMGB 10Y - Bund 10Y (bps, 2007–{anchor_year})",
        a_sub["sovereign_spread_bps"],
        pd.DataFrame(
            {
                "debt_above_60": np.maximum(0.0, a_sub["gov_debt_pct_gdp"] - 40.0),
                "deficit_pct": -a_sub["gov_bal_pct_gdp"],
                "ca_abs_pct": -a_sub["bop_ca_pct_gdp"],
            },
            index=a_sub.index,
        ),
        maxlags=2,
    )

    # 5. MVF Kalman state-space statistics + Cobb-Douglas subperiod contributions
    valid_q = q_df[q_df["gdp_non_agri_real_sca_clv"].notna()].copy()
    y_log100 = 100.0 * np.log(valid_q["gdp_non_agri_real_sca_clv"])
    u_obs = valid_q["unemp_ilo_sa_pct"]
    pi_core_qoq = ((valid_q["hicp_ro_core_idx"] / valid_q["hicp_ro_core_idx"].shift(1)) ** 4 - 1.0) * 100.0
    d_pi_core = pi_core_qoq.diff()
    d_pi_core_clean = d_pi_core.where(d_pi_core.abs() < 6.0, np.nan)
    endog = np.column_stack([y_log100.values, u_obs.values, d_pi_core_clean.values])

    pg = qpm_params["potential_gdp"]
    ss = qpm_params["steady_state"]
    mvf = RomaniaMVF(
        endog=endog,
        g_ss=ss["pot_growth_pct"],
        rho_g=pg["mvf_rho_g"],
        phi1=pg["mvf_phi1"],
        phi2=pg["mvf_phi2"],
        beta_okun=pg["beta_okun"],
        kappa_pi=pg["kappa_phillips"],
    )
    mvf_cal_res = mvf.smooth(mvf.start_params)
    try:
        mvf_mle_res = mvf.fit(disp=False, maxiter=150)
        mle_params = [float(v) for v in mvf_mle_res.params]
        mle_llf = float(mvf_mle_res.llf)
    except Exception:
        mle_params = [float(v) for v in mvf.start_params]
        mle_llf = float(mvf_cal_res.llf)

    # Subperiod averages for MVF & Cobb-Douglas
    subperiods = [
        ("2009–2014 (Post-criză)", "2009Q1", "2014Q4"),
        ("2015–2019 (Expansiune)", "2015Q1", "2019Q4"),
        ("2020–2022 (COVID & Energie)", "2020Q1", "2022Q4"),
        (f"2023–{anchor_year} (Ajustare & Încetinire)", "2023Q1", last_qh),
    ]
    pot_subperiods = []
    for sp_lbl, q0, q1 in subperiods:
        sl = qh_df.loc[q0:q1]
        pot_subperiods.append(
            {
                "period": sp_lbl,
                "pot_mvf_pct": float(sl["pot_growth_mvf_pct"].mean()),
                "gap_mvf_pct": float(sl["output_gap_mvf_pct"].mean()),
                "pot_cd_pct": float(sl["pot_growth_yoy_cd_pct"].mean()),
                "gap_cd_pct": float(sl["output_gap_cd_pct"].mean()),
                "k_contrib_pp": float(sl["k_contrib_pp"].mean()),
                "l_contrib_pp": float(sl["l_contrib_pp"].mean()),
                "tfp_contrib_pp": float(sl["tfp_contrib_pp"].mean()),
                "nawru_pct": float(sl["nawru_pct"].mean()),
            }
        )

    # 6. Debt dynamics decomposition (2026-2031) for Baseline & EDP
    debt_decomp = {}
    for sc in ("baseline", "edp_adjustment", "adverse_fx_rates"):
        fdf = pd.read_csv(PROCESSED_DIR / f"coupled_fpp_{sc}.csv")
        debt_decomp[sc] = fdf[
            [
                "year",
                "gov_debt_pct_gdp",
                "debt_change_pp",
                "gov_primary_bal_pct_gdp",
                "snowball_rg_pp",
                "fx_reval_pp",
                "sfa_pct_gdp",
                "gov_interest_pct_gdp",
            ]
        ].round(3).to_dict(orient="records")

    payload = {
        "adf_tests": adf_tests,
        "ecm_details": ecm_details,
        "fiscal_details": fiscal_details,
        "qpm_and_spread_aux": {
            "is_curve": is_aux,
            "phillips_core": phillips_aux,
            "ulc_block": ulc_aux,
            "taylor_rule": taylor_aux,
            "sovereign_spread": spread_aux,
        },
        "mvf_and_cd": {
            "cal_start_params": [float(v) for v in mvf.start_params],
            "cal_llf": float(mvf_cal_res.llf),
            "cal_aic": float(mvf_cal_res.aic),
            "cal_bic": float(mvf_cal_res.bic),
            "mle_params": mle_params,
            "mle_llf": mle_llf,
            "param_names": ["sigma_ybar", "sigma_g", "sigma_yhat", "sigma_nawru", "sigma_u", "sigma_pi"],
            "subperiods": pot_subperiods,
        },
        "debt_decomposition": debt_decomp,
    }

    if save:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUTPUT_DIR / "paper_econometric_diagnostics.json"
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Diagnostice econometrice salvate în: {out_path}")

    return payload


if __name__ == "__main__":
    data = run_all_paper_diagnostics(save=True)
    print(f"ADF tests: {len(data['adf_tests'])} | ECM eqs: {len(data['ecm_details'])} | Fiscal eqs: {len(data['fiscal_details'])} | Aux QPM: {len(data['qpm_and_spread_aux'])}")
