"""Validare empirică QPM: Descompunere istorică exactă a șocurilor (2015–2025) & Backtesting Out-of-Sample."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from src.models.horizon import detect_last_complete_qpm_quarter
from src.models.qpm_engine import IDX, N_VARS, VARS, build_qpm_linear_system, load_qpm_params, solve_qpm_path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _extract_init_from_history(hist_df: pd.DataFrame, q_idx: int) -> dict[str, float]:
    """Extrage condiția inițială QPM din trimestrul q_idx (folosit ca t=-1)."""
    r0 = hist_df.iloc[q_idx]
    r_m1 = hist_df.iloc[max(0, q_idx - 1)]
    r_m2 = hist_df.iloc[max(0, q_idx - 2)]
    return {
        "y_hat_m1": float(r0["output_gap_mvf_pct"]),
        "ulc_hat_m1": float(r0["ulc_gap_pct"]),
        "pi_core_m1": float(r0["pi_core_qoq_ann_pct"]),
        "pi_food_m1": float(r0["pi_food_qoq_ann_pct"]),
        "pi_nrg_m1": float(r0["pi_energy_qoq_ann_pct"]),
        "pi_all_m1": float(r0["pi_all_qoq_ann_pct"]),
        "pi_all_m2": float(r_m1["pi_all_qoq_ann_pct"]),
        "pi_all_m3": float(r_m2["pi_all_qoq_ann_pct"]),
        "i_bnr_m1": float(r0["robor_3m_pct"]),
        "i_robor_m1": float(r0["robor_3m_pct"]),
        "i_robor_m2": float(r_m1["robor_3m_pct"]),
        "z_hat_m1": float(r0["reer_gap_pct"]),
        "e_log_0": float(np.log(r0["eur_ron_avg"])),
    }


def compute_historical_shock_decomposition(
    hist_df: pd.DataFrame,
    params: dict[str, Any],
    start_q: str = "2015Q1",
    end_q: str | None = None,
) -> pd.DataFrame:
    """
    Calculează descompunerea istorică exactă a șocurilor structurale pe start_q..end_q:
      shocks = A @ x_obs - b_base
    și rezolvă contribuția fiecărui grup de șocuri prin liniaritate A^{-1} rhs_k.
    """
    ss = params["steady_state"]
    if end_q is None:
        end_q = detect_last_complete_qpm_quarter(hist_df)
    sub = hist_df.loc[start_q:end_q].copy()
    T = len(sub)
    start_pos = hist_df.index.get_loc(start_q)
    init_state = _extract_init_from_history(hist_df, start_pos - 1)

    # Calculăm de_ann istoric (variația anualizată a cursului EUR/RON)
    de_ann_hist = 400.0 * np.log(hist_df["eur_ron_avg"] / hist_df["eur_ron_avg"].shift(1))
    sub["de_ann"] = de_ann_hist.loc[start_q:end_q]

    # Construim vectorul observat x_obs (T x N_VARS)
    obs_mat = np.zeros((T, N_VARS), dtype=float)
    obs_mat[:, IDX["y_hat"]] = sub["output_gap_mvf_pct"].values
    obs_mat[:, IDX["ulc_hat"]] = sub["ulc_gap_pct"].values
    obs_mat[:, IDX["z_hat"]] = sub["reer_gap_pct"].values
    obs_mat[:, IDX["de_ann"]] = sub["de_ann"].values
    obs_mat[:, IDX["pi_core"]] = sub["pi_core_qoq_ann_pct"].values
    obs_mat[:, IDX["pi_food"]] = sub["pi_food_qoq_ann_pct"].values
    obs_mat[:, IDX["pi_nrg"]] = sub["pi_energy_qoq_ann_pct"].values
    obs_mat[:, IDX["pi_all"]] = sub["pi_all_qoq_ann_pct"].values
    obs_mat[:, IDX["pi_4q"]] = sub["pi_all_4q_pct"].values
    obs_mat[:, IDX["i_bnr"]] = sub["robor_3m_pct"].values
    obs_mat[:, IDX["i_robor"]] = sub["robor_3m_pct"].values
    obs_mat[:, IDX["i_ircc"]] = sub["ircc_proxy_pct"].values
    x_obs = obs_mat.reshape(-1)

    # Condiții exogene reale pe 2015Q1–2025Q4
    exog = pd.DataFrame(
        {
            "y_ea_hat": sub["output_gap_ea20_pct"].fillna(0.0).values,
            "fiscal_impulse": np.zeros(T),
            "r_bar": np.full(T, float(ss["r_bar_pct"])),
            "i_star": sub["euribor_3m_pct"].fillna(0.0).values,
            "pi_star": np.full(T, float(ss["pi_star_pct"])),
            "prem_hat": (sub["sovereign_spread_pct"].fillna(2.8).values - float(ss["prem_bar_pct"])),
        },
        index=sub.index,
    )
    shocks_zero = pd.DataFrame(
        {k: np.zeros(T) for k in ("sh_y", "sh_ulc", "sh_core", "sh_food", "sh_nrg", "sh_vat", "sh_i", "sh_e")},
        index=sub.index,
    )

    A, b_base = build_qpm_linear_system(init_state, exog, shocks_zero, params)
    # Nota: pentru ultimele 4 trimestre ale eșantionului istoric, lead-urile sunt ancorate terminal la SS
    # A @ x_obs - b_base dă vectorul exact al șocurilor structurale
    shocks_vec = A @ x_obs - b_base

    groups: dict[str, list[str]] = {
        "demand_shocks": ["y_hat", "ulc_hat"],
        "core_inflation_shocks": ["pi_core"],
        "supply_food_energy_shocks": ["pi_food", "pi_nrg", "pi_all", "pi_4q"],
        "monetary_policy_shocks": ["i_bnr", "i_robor", "i_ircc"],
        "fx_risk_shocks": ["z_hat", "de_ann"],
    }

    contribs: dict[str, np.ndarray] = {}
    contribs["initial_and_exog"] = np.linalg.solve(A, b_base).reshape(T, N_VARS)

    for g_name, var_list in groups.items():
        rhs = np.zeros_like(shocks_vec)
        for t in range(T):
            for v in var_list:
                idx_pos = t * N_VARS + IDX[v]
                rhs[idx_pos] = shocks_vec[idx_pos]
        contribs[g_name] = np.linalg.solve(A, rhs).reshape(T, N_VARS)

    # Asamblare DataFrame rezultate pentru Output Gap (y_hat) și Inflație 4Q (pi_4q)
    out = pd.DataFrame(index=sub.index)
    out.index.name = "quarter"
    out["y_hat_obs"] = obs_mat[:, IDX["y_hat"]]
    out["pi_4q_obs"] = obs_mat[:, IDX["pi_4q"]]

    y_sum = np.zeros(T)
    pi_sum = np.zeros(T)
    for g_name, mat in contribs.items():
        out[f"y_hat_{g_name}"] = mat[:, IDX["y_hat"]]
        out[f"pi_4q_{g_name}"] = mat[:, IDX["pi_4q"]]
        y_sum += mat[:, IDX["y_hat"]]
        pi_sum += mat[:, IDX["pi_4q"]]

    out["y_hat_recon_err"] = out["y_hat_obs"] - y_sum
    out["pi_4q_recon_err"] = out["pi_4q_obs"] - pi_sum
    return out


def run_out_of_sample_backtest(
    hist_df: pd.DataFrame,
    params: dict[str, Any],
    first_origin: str = "2016Q1",
    last_origin: str | None = None,
    horizons: tuple[int, ...] = (1, 4, 8),
) -> pd.DataFrame:
    """
    Backtesting pseudo-real-time out-of-sample (origini 2016Q1..last_origin) pentru
    Output Gap (y_hat), Inflație 4Q (pi_4q) și ROBOR 3M (i_robor), comparativ cu Random Walk și AR(1).
    """
    ss = params["steady_state"]
    all_q = list(hist_df.index)
    start_i = all_q.index(first_origin)
    max_h = max(horizons)
    if last_origin is None:
        last_q = detect_last_complete_qpm_quarter(hist_df)
        end_i = all_q.index(last_q) - max_h
    else:
        end_i = all_q.index(last_origin)
    sim_T = 24

    records: list[dict[str, Any]] = []

    for orig_idx in range(start_i, end_i + 1):
        if orig_idx + max_h >= len(all_q):
            continue
        orig_q = all_q[orig_idx]
        init_state = _extract_init_from_history(hist_df, orig_idx)

        # Prem_hat la t0 cu persistență AR(1) 0.75 (fără informații viitoare!)
        prem0 = float(hist_df.iloc[orig_idx]["sovereign_spread_pct"] - float(ss["prem_bar_pct"]))
        prem_path = np.array([prem0 * (0.75 ** h) for h in range(sim_T)])
        i_star0 = float(hist_df.iloc[orig_idx]["euribor_3m_pct"])

        idx = pd.RangeIndex(0, sim_T)
        exog = pd.DataFrame(
            {
                "y_ea_hat": np.zeros(sim_T),
                "fiscal_impulse": np.zeros(sim_T),
                "r_bar": np.full(sim_T, float(ss["r_bar_pct"])),
                "i_star": np.full(sim_T, i_star0),
                "pi_star": np.full(sim_T, float(ss["pi_star_pct"])),
                "prem_hat": prem_path,
            },
            index=idx,
        )
        shocks_zero = pd.DataFrame(
            {k: np.zeros(sim_T) for k in ("sh_y", "sh_ulc", "sh_core", "sh_food", "sh_nrg", "sh_vat", "sh_i", "sh_e")},
            index=idx,
        )

        qpm_fc, _ = solve_qpm_path(init_state, exog, shocks_zero, params)

        # Estimare AR(1) recursivă pe datele disponibile până la orig_idx
        var_map = {
            "y_hat": "output_gap_mvf_pct",
            "pi_4q": "pi_all_4q_pct",
            "i_robor": "robor_3m_pct",
        }
        ar_coefs: dict[str, tuple[float, float]] = {}
        for qpm_v, hist_col in var_map.items():
            s = hist_df.iloc[: orig_idx + 1][hist_col].dropna()
            df_ar = pd.DataFrame({"y": s, "y_lag": s.shift(1)}).dropna()
            res = sm.OLS(df_ar["y"], sm.add_constant(df_ar["y_lag"])).fit()
            ar_coefs[qpm_v] = (float(res.params.iloc[0]), float(res.params.iloc[1]))

        for h in horizons:
            tgt_idx = orig_idx + h
            tgt_q = all_q[tgt_idx]
            is_covid_2020 = tgt_q.startswith("2020")

            for qpm_v, hist_col in var_map.items():
                actual = float(hist_df.iloc[tgt_idx][hist_col])
                if not np.isfinite(actual):
                    continue
                fc_qpm = float(qpm_fc.iloc[h - 1][qpm_v])
                fc_rw = float(hist_df.iloc[orig_idx][hist_col])

                c0, c1 = ar_coefs[qpm_v]
                fc_ar = fc_rw
                for _ in range(h):
                    fc_ar = c0 + c1 * fc_ar

                records.append({
                    "origin": orig_q,
                    "target": tgt_q,
                    "horizon": h,
                    "variable": qpm_v,
                    "is_2020": is_covid_2020,
                    "actual": actual,
                    "err_qpm": actual - fc_qpm,
                    "err_rw": actual - fc_rw,
                    "err_ar1": actual - fc_ar,
                })

    rec_df = pd.DataFrame(records)
    summary_rows: list[dict[str, Any]] = []
    for sample_tag, mask in [("all_origins", pd.Series(True, index=rec_df.index)), ("excl_2020", ~rec_df["is_2020"])]:
        sub_s = rec_df[mask]
        for var in ("y_hat", "pi_4q", "i_robor"):
            for h in horizons:
                cell = sub_s[(sub_s["variable"] == var) & (sub_s["horizon"] == h)]
                rmse_qpm = float(np.sqrt(np.mean(cell["err_qpm"] ** 2)))
                rmse_rw = float(np.sqrt(np.mean(cell["err_rw"] ** 2)))
                rmse_ar1 = float(np.sqrt(np.mean(cell["err_ar1"] ** 2)))
                summary_rows.append({
                    "sample": sample_tag,
                    "variable": var,
                    "horizon_q": h,
                    "n_forecasts": int(len(cell)),
                    "rmse_qpm": rmse_qpm,
                    "rmse_rw": rmse_rw,
                    "rmse_ar1": rmse_ar1,
                    "theil_u_vs_rw": rmse_qpm / rmse_rw if rmse_rw > 0 else np.nan,
                })

    return pd.DataFrame(summary_rows)
