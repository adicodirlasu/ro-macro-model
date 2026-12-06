"""Cuplarea bidirecțională iterativă FPP (4 Sectoare + SRDSF) ↔ QPM (Trimestrial) pentru 2026–2031."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.models.fpp_engine import load_fpp_inputs, simulate_fpp_scenario
from src.models.horizon import (
    detect_last_complete_year,
    lookup_horizon_param,
    lookup_year_param,
    resolve_qpm_quarters,
)
from src.models.qpm_engine import load_qpm_params, solve_qpm_path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


def _build_qpm_inputs_from_fpp(
    scenario_name: str,
    fpp_df: pd.DataFrame,
    fpp_config: dict[str, Any],
    qpm_params: dict[str, Any],
    hist_q_df: pd.DataFrame,
) -> tuple[dict[str, float], pd.DataFrame, pd.DataFrame, list[str]]:
    """Construiește exogenele și șocurile trimestriale QPM din starea FPP curentă."""
    ss = qpm_params["steady_state"]
    ext = fpp_config["common_external"]
    scen = fpp_config["scenarios"][scenario_name]

    n_years = len(fpp_df)
    anchor_year = int(fpp_df.index.min()) - 1
    h_start = anchor_year + 1
    quarters = resolve_qpm_quarters(anchor_year, n_years=n_years)
    T = len(quarters)
    sim_T = T + 20

    r_q4 = hist_q_df.loc[f"{anchor_year}Q4"]
    r_q3 = hist_q_df.loc[f"{anchor_year}Q3"]
    r_q2 = hist_q_df.loc[f"{anchor_year}Q2"]

    if "bnr_policy_rate_pct" in r_q4.index and pd.notna(r_q4["bnr_policy_rate_pct"]):
        i_bnr_init = float(r_q4["bnr_policy_rate_pct"])
    elif anchor_year == 2025:
        i_bnr_init = 6.50
    else:
        i_bnr_init = float(r_q4["robor_3m_pct"])

    init_anchor = {
        "y_hat_m1": float(r_q4["output_gap_mvf_pct"]),
        "ulc_hat_m1": float(r_q4["ulc_gap_pct"]),
        "pi_core_m1": float(r_q4["pi_core_qoq_ann_pct"]),
        "pi_food_m1": float(r_q4["pi_food_qoq_ann_pct"]),
        "pi_nrg_m1": float(r_q4["pi_energy_qoq_ann_pct"]),
        "pi_all_m1": float(r_q4["pi_all_qoq_ann_pct"]),
        "pi_all_m2": float(r_q3["pi_all_qoq_ann_pct"]),
        "pi_all_m3": float(r_q2["pi_all_qoq_ann_pct"]),
        "i_bnr_m1": i_bnr_init,
        "i_robor_m1": float(r_q4["robor_3m_pct"]),
        "i_robor_m2": float(r_q3["robor_3m_pct"]),
        "z_hat_m1": float(r_q4["reer_gap_pct"]),
        "e_log_0": float(np.log(r_q4["eur_ron_avg"])),
    }

    idx = pd.RangeIndex(0, sim_T)
    exog = pd.DataFrame(
        {
            "y_ea_hat": np.zeros(sim_T),
            "fiscal_impulse": np.zeros(sim_T),
            "r_bar": np.full(sim_T, float(ss["r_bar_pct"])),
            "i_star": np.full(sim_T, float(ss["i_star_pct"])),
            "pi_star": np.full(sim_T, float(ss["pi_star_pct"])),
            "prem_hat": np.zeros(sim_T),
        },
        index=idx,
    )
    shocks = pd.DataFrame(
        {k: np.zeros(sim_T) for k in ("sh_y", "sh_ulc", "sh_core", "sh_food", "sh_nrg", "sh_vat", "sh_i", "sh_e")},
        index=idx,
    )

    # Șoc rezidual TVA/energie T1-T2 2026 (dacă 2026 se află în orizont)
    if "2026Q1" in quarters:
        shocks.loc[quarters.index("2026Q1"), "sh_vat"] = 1.60
    if "2026Q2" in quarters:
        shocks.loc[quarters.index("2026Q2"), "sh_vat"] = 0.80

    # Șoc suplimentar de curs (+4.5% exogen în T1 al anului al 2-lea) în scenariul advers
    if scenario_name == "adverse_fx_rates" and T > 4:
        shocks.loc[4, "sh_e"] = 4.50

    for q_i, q_str in enumerate(quarters):
        yr = int(q_str[:4])
        h_idx = yr - h_start
        prem_bps = float(fpp_df.loc[yr, "sovereign_spread_bps"])
        exog.loc[q_i, "prem_hat"] = float(np.clip((prem_bps - 280.0) / 100.0, -1.5, 5.5))
        exog.loc[q_i, "i_star"] = lookup_year_param(ext["euribor_3m_pct"], yr)
        exog.loc[q_i, "pi_star"] = lookup_year_param(ext["ea20_inflation_pct"], yr)
        exog.loc[q_i, "y_ea_hat"] = lookup_horizon_param(scen, "external_growth_shock_pp", yr, h_idx, anchor_year, default=0.0)

        # Impuls fiscal din pachetul de politici al scenariului (relativ la începutul orizontului)
        if h_idx == 0:
            exog.loc[q_i, "fiscal_impulse"] = -0.80
        elif scenario_name == "edp_adjustment" and 1 <= h_idx <= 4:
            exog.loc[q_i, "fiscal_impulse"] = -0.75
        elif scenario_name == "adverse_fx_rates" and h_idx in (1, 2):
            exog.loc[q_i, "fiscal_impulse"] = -0.35
        elif scenario_name == "baseline" and h_idx >= 1:
            exog.loc[q_i, "fiscal_impulse"] = 0.15

    return init_anchor, exog, shocks, list(quarters)


def _aggregate_qpm_to_annual(
    qpm_df: pd.DataFrame,
    scen_cfg: dict[str, Any],
    hist_q_df: pd.DataFrame,
    a_df: pd.DataFrame,
) -> dict[int, dict[str, float]]:
    """Agregă rezultatele trimestriale QPM la valori anuale pentru FPP."""
    anchor_year = detect_last_complete_year(a_df)
    y_pot_anch_q4 = float(hist_q_df.loc[f"{anchor_year}Q4", "y_pot_mvf_clv"])
    y_real_anch_avg = float(hist_q_df.loc[f"{anchor_year}Q1":f"{anchor_year}Q4", "gdp_non_agri_real_sca_clv"].mean())

    y_pot_q = np.zeros(len(qpm_df))
    y_level_q = np.zeros(len(qpm_df))
    curr_pot = y_pot_anch_q4
    for i, q_str in enumerate(qpm_df.index):
        yr = int(q_str[:4])
        h_idx = yr - (anchor_year + 1)
        g_pot_yr = lookup_horizon_param(scen_cfg, "potential_growth_pct", yr, h_idx, anchor_year, default=2.5)
        curr_pot = curr_pot * ((1.0 + g_pot_yr / 100.0) ** 0.25)
        y_pot_q[i] = curr_pot
        y_level_q[i] = curr_pot * np.exp(float(qpm_df["y_hat"].iloc[i]) / 100.0)

    df_tmp = qpm_df.copy()
    df_tmp["year"] = [int(q[:4]) for q in df_tmp.index]
    df_tmp["y_level_q"] = y_level_q

    ann_real_avg = df_tmp.groupby("year")["y_level_q"].mean()
    out: dict[int, dict[str, float]] = {}
    prev_y_avg = y_real_anch_avg

    for yr in sorted(df_tmp["year"].unique()):
        sub = df_tmp[df_tmp["year"] == yr]
        g_real_yr = (float(ann_real_avg.loc[yr]) / prev_y_avg - 1.0) * 100.0
        prev_y_avg = float(ann_real_avg.loc[yr])

        pi_yr = float(np.clip(sub["pi_4q"].mean(), 0.5, 15.0))
        e_avg_yr = float(sub["eur_ron"].mean())
        e_eop_yr = float(sub["eur_ron"].iloc[-1])
        rob_yr = float(sub["i_robor"].mean())

        out[yr] = {
            "gdp_real_yoy_pct": g_real_yr,
            "inflation_ro_pct": pi_yr,
            "eur_ron_avg": e_avg_yr,
            "eur_ron_eop": e_eop_yr,
            "robor_3m_pct": rob_yr,
        }
    return out


def run_coupled_scenario(
    scenario_name: str,
    fpp_config: dict[str, Any],
    fpp_params: dict[str, Any],
    qpm_params: dict[str, Any],
    a_df: pd.DataFrame,
    hist_q_df: pd.DataFrame,
    damp: float = 0.45,
    max_outer_iter: int = 50,
    tol: float = 2e-4,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Execută bucla bidirecțională FPP ↔ QPM până la convergența ambelor straturi."""
    # Pas 0: Inițializare FPP (Faza 2)
    fpp_df, zc_df, _ = simulate_fpp_scenario(scenario_name, fpp_config, fpp_params, a_df)
    scen_cfg = fpp_config["scenarios"][scenario_name]
    override_prev: dict[int, dict[str, float]] | None = None

    outer_conv = False
    outer_it = 0
    max_outer_diff = np.inf
    qpm_24 = pd.DataFrame()

    for k in range(1, max_outer_iter + 1):
        outer_it = k
        old_fpp_vec = fpp_df[
            ["gdp_real_yoy_pct", "inflation_ro_pct", "gov_bal_pct_gdp", "gov_debt_pct_gdp", "eur_ron_avg", "sovereign_spread_bps"]
        ].values.copy()

        init_25, exog, shocks, quarters = _build_qpm_inputs_from_fpp(
            scenario_name, fpp_df, fpp_config, qpm_params, hist_q_df
        )
        sim_qpm, _ = solve_qpm_path(init_25, exog, shocks, qpm_params)
        qpm_24 = sim_qpm.iloc[: len(quarters)].copy()
        qpm_24.index = quarters
        qpm_24.index.name = "quarter"
        qpm_24["scenario"] = scenario_name

        raw_override = _aggregate_qpm_to_annual(qpm_24, scen_cfg, hist_q_df, a_df)
        if override_prev is None:
            qpm_override = raw_override
        else:
            qpm_override = {
                yr: {
                    key: damp * raw_override[yr][key] + (1.0 - damp) * override_prev[yr][key]
                    for key in raw_override[yr]
                }
                for yr in raw_override
            }
        override_prev = qpm_override

        fpp_df, zc_df, fpp_meta = simulate_fpp_scenario(
            scenario_name, fpp_config, fpp_params, a_df, qpm_override=qpm_override
        )
        new_fpp_vec = fpp_df[
            ["gdp_real_yoy_pct", "inflation_ro_pct", "gov_bal_pct_gdp", "gov_debt_pct_gdp", "eur_ron_avg", "sovereign_spread_bps"]
        ].values

        diff_mat = np.abs(new_fpp_vec - old_fpp_vec)
        diff_mat[:, 5] /= 100.0  # spread în pp pentru comparabilitate
        max_outer_diff = float(np.max(diff_mat))

        if k > 1 and max_outer_diff < tol:
            outer_conv = True
            break

    # Verificare consistență exactă inter-straturi (FPP vs QPM agregat)
    raw_final = _aggregate_qpm_to_annual(qpm_24, scen_cfg, hist_q_df, a_df)
    infl_gap = max(abs(float(fpp_df.loc[yr, "inflation_ro_pct"]) - raw_final[yr]["inflation_ro_pct"]) for yr in fpp_df.index)
    fx_gap = max(abs(float(fpp_df.loc[yr, "eur_ron_avg"]) - raw_final[yr]["eur_ron_avg"]) for yr in fpp_df.index)
    gdp_gap = max(abs(float(fpp_df.loc[yr, "gdp_real_yoy_pct"]) - raw_final[yr]["gdp_real_yoy_pct"]) for yr in fpp_df.index)

    meta = {
        "scenario": scenario_name,
        "outer_converged": outer_conv,
        "outer_iterations": outer_it,
        "max_outer_diff": max_outer_diff,
        "interlayer_max_diff_infl_pp": infl_gap,
        "interlayer_max_diff_fx": fx_gap,
        "interlayer_max_diff_gdp_pp": gdp_gap,
        "all_zero_checks_pass": bool((zc_df["status"] == "PASS").all()),
    }
    return fpp_df, qpm_24, zc_df, meta


def run_all_coupled() -> dict[str, Any]:
    """Rulează cuplarea FPP ↔ QPM pe toate cele 3 scenarii configurate."""
    fpp_config, fpp_params, a_df = load_fpp_inputs()
    qpm_params = load_qpm_params()
    hist_q_df = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)

    out_fpp: dict[str, pd.DataFrame] = {}
    out_qpm: dict[str, pd.DataFrame] = {}
    zc_all: list[pd.DataFrame] = []
    metas: list[dict[str, Any]] = []

    for sc_name in fpp_config["scenarios"].keys():
        fpp_df, qpm_df, zc_df, meta = run_coupled_scenario(
            sc_name, fpp_config, fpp_params, qpm_params, a_df, hist_q_df
        )
        out_fpp[sc_name] = fpp_df
        out_qpm[sc_name] = qpm_df
        zc_all.append(zc_df)
        metas.append(meta)
        h_mid = fpp_df.index[-2]
        print(
            f"[Cuplat] '{sc_name}': conv={meta['outer_converged']} (it={meta['outer_iterations']}, diff={meta['max_outer_diff']:.2e}) | "
            f"{h_mid} def={fpp_df.loc[h_mid,'gov_bal_pct_gdp']:.2f}% | debt={fpp_df.loc[h_mid,'gov_debt_pct_gdp']:.2f}% | "
            f"infl={fpp_df.loc[h_mid,'inflation_ro_pct']:.2f}% | EUR/RON={fpp_df.loc[h_mid,'eur_ron_avg']:.3f}"
        )

    return {
        "fpp": out_fpp,
        "qpm": out_qpm,
        "zero_checks": pd.concat(zc_all, ignore_index=True),
        "meta": metas,
    }


if __name__ == "__main__":
    run_all_coupled()
