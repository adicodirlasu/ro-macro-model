"""Motorul dinamic trimestrial QPM (Stacked-Time Rational Expectations Solver) pentru România."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src.models.horizon import resolve_qpm_quarters

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

VARS = [
    "y_hat",     # 0
    "ulc_hat",   # 1
    "z_hat",     # 2
    "de_ann",    # 3
    "pi_core",   # 4
    "pi_food",   # 5
    "pi_nrg",    # 6
    "pi_all",    # 7
    "pi_4q",     # 8
    "i_bnr",     # 9
    "i_robor",   # 10
    "i_ircc",    # 11
]
N_VARS = len(VARS)
IDX = {name: i for i, name in enumerate(VARS)}


def load_qpm_params() -> dict[str, Any]:
    """Încarcă parametrii structurali QPM din config/qpm_parameters.yaml."""
    return yaml.safe_load((CONFIG_DIR / "qpm_parameters.yaml").read_text(encoding="utf-8"))


def build_qpm_linear_system(
    init_state: dict[str, float],
    exog_df: pd.DataFrame,
    shocks_df: pd.DataFrame,
    params: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray]:
    """Construiește sistemul liniar stacked-time (A, b) al modelului QPM pe orizontul dat."""
    T = len(exog_df)
    n = N_VARS * T
    A = np.zeros((n, n), dtype=float)
    b = np.zeros(n, dtype=float)

    ss = params["steady_state"]
    isc = params["is_curve"]
    inf = params["inflation_block"]
    ulc_p = params["ulc_block"]
    mp = params["monetary_policy"]
    uip = params["uip_exchange_rate"]
    pc = inf["phillips_core"]

    pi_t = float(ss["pi_target_pct"])
    r_bar_ss = float(ss["r_bar_pct"])
    dz_bs_ann = float(ss["dz_bs_ann_pct"])
    i_star_ss = float(ss["i_star_pct"])
    pi_ez_ss = float(ss["pi_star_pct"])
    r_star_ss = i_star_ss - pi_ez_ss
    i_neutral_ss = r_bar_ss + pi_t

    y_ea_hat = exog_df["y_ea_hat"].values.astype(float)
    fi = exog_df["fiscal_impulse"].values.astype(float)
    r_bar = exog_df["r_bar"].values.astype(float)
    i_star = exog_df["i_star"].values.astype(float)
    pi_star = exog_df["pi_star"].values.astype(float)
    prem_hat = exog_df["prem_hat"].values.astype(float)

    sh_y = shocks_df["sh_y"].values.astype(float)
    sh_ulc = shocks_df["sh_ulc"].values.astype(float)
    sh_core = shocks_df["sh_core"].values.astype(float)
    sh_food = shocks_df["sh_food"].values.astype(float)
    sh_nrg = shocks_df["sh_nrg"].values.astype(float)
    sh_vat = shocks_df["sh_vat"].values.astype(float)
    sh_i = shocks_df["sh_i"].values.astype(float)
    sh_e = shocks_df["sh_e"].values.astype(float)

    # Condiții inițiale istorice (t < 0)
    hist_vals = {
        ("y_hat", -1): float(init_state["y_hat_m1"]),
        ("ulc_hat", -1): float(init_state["ulc_hat_m1"]),
        ("z_hat", -1): float(init_state["z_hat_m1"]),
        ("pi_core", -1): float(init_state["pi_core_m1"]),
        ("pi_food", -1): float(init_state["pi_food_m1"]),
        ("pi_nrg", -1): float(init_state["pi_nrg_m1"]),
        ("pi_all", -1): float(init_state["pi_all_m1"]),
        ("pi_all", -2): float(init_state["pi_all_m2"]),
        ("pi_all", -3): float(init_state["pi_all_m3"]),
        ("i_bnr", -1): float(init_state["i_bnr_m1"]),
        ("i_robor", -1): float(init_state["i_robor_m1"]),
        ("i_robor", -2): float(init_state["i_robor_m2"]),
    }

    # Condiții terminale la stare staționară (t >= T)
    term_ss = {
        "y_hat": 0.0,
        "ulc_hat": 0.0,
        "z_hat": 0.0,
        "pi_core": pi_t,
        "pi_food": pi_t,
        "pi_nrg": pi_t,
        "pi_all": pi_t,
        "pi_4q": pi_t,
        "i_bnr": i_neutral_ss,
        "i_robor": i_neutral_ss,
    }

    def col(v_name: str, t_idx: int) -> int:
        return t_idx * N_VARS + IDX[v_name]

    def add_term(row: int, v_name: str, t_idx: int, coeff: float) -> None:
        """Adaugă coeff * var[t_idx] în partea stângă (A); dacă t_idx e în afara [0, T-1], mută în b."""
        if 0 <= t_idx < T:
            A[row, col(v_name, t_idx)] += coeff
        elif t_idx < 0:
            b[row] -= coeff * hist_vals[(v_name, t_idx)]
        else:
            b[row] -= coeff * term_ss[v_name]

    a1, a2, a3, a31, om_r, a4, a5 = (
        isc["a1"], isc["a2"], isc["a3"], isc["a31"], isc["omega_r"], isc["a4"], isc["a5"]
    )
    w_core = inf["weights"]["core"]
    w_food = inf["weights"]["food"]
    w_nrg = inf["weights"]["energy"]

    for t in range(T):
        de_bar_t = pi_t - pi_star[t] + dz_bs_ann

        # 0. Curba IS:
        # y[t] - a1*y[t-1] - a2*y[t+1] + a3*a31*(om_r*i_rob[t] + (1-om_r)*i_ircc[t] - pi_all[t+1]) - a3*(1-a31)*z[t]
        # = a3*a31*r_bar[t] + a4*y_ea_hat[t] + a5*fi[t] + sh_y[t]
        r = col("y_hat", t)
        add_term(r, "y_hat", t, 1.0)
        add_term(r, "y_hat", t - 1, -a1)
        add_term(r, "y_hat", t + 1, -a2)
        add_term(r, "i_robor", t, a3 * a31 * om_r)
        add_term(r, "i_ircc", t, a3 * a31 * (1.0 - om_r))
        add_term(r, "pi_all", t + 1, -a3 * a31)
        add_term(r, "z_hat", t, -a3 * (1.0 - a31))
        b[r] += a3 * a31 * r_bar[t] + a4 * y_ea_hat[t] + a5 * fi[t] + sh_y[t]

        # 1. ULC gap: ulc[t] - rho_ulc*ulc[t-1] - lambda_ulc*y[t] = sh_ulc[t]
        r = col("ulc_hat", t)
        add_term(r, "ulc_hat", t, 1.0)
        add_term(r, "ulc_hat", t - 1, -ulc_p["rho_ulc"])
        add_term(r, "y_hat", t, -ulc_p["lambda_ulc"])
        b[r] += sh_ulc[t]

        # 2. UIP reală:
        # z[t] - phi_e*z[t+1] - (1-phi_e)*z[t-1] + 0.25*(i_robor[t] - pi_all[t+1])
        # = 0.25*(r_bar[t] + (i_star[t] - pi_star[t] - r_star_ss) + prem_hat[t]) + sh_e[t]
        r = col("z_hat", t)
        add_term(r, "z_hat", t, 1.0)
        add_term(r, "z_hat", t + 1, -uip["phi_e"])
        add_term(r, "z_hat", t - 1, -(1.0 - uip["phi_e"]))
        add_term(r, "i_robor", t, 0.25)
        add_term(r, "pi_all", t + 1, -0.25)
        b[r] += 0.25 * (r_bar[t] + (i_star[t] - pi_star[t] - r_star_ss) + prem_hat[t]) + sh_e[t]

        # 3. Variația cursului nominal anualizată: de_ann[t] - 4*z[t] + 4*z[t-1] - pi_all[t] = -pi_star[t] + dz_bs_ann
        r = col("de_ann", t)
        add_term(r, "de_ann", t, 1.0)
        add_term(r, "z_hat", t, -4.0)
        add_term(r, "z_hat", t - 1, 4.0)
        add_term(r, "pi_all", t, -1.0)
        b[r] += -pi_star[t] + dz_bs_ann

        # 4. Curba Phillips Core:
        # pi_core[t] - b1*pi_core[t-1] - (1-b1)*pi_core[t+1]
        # - b2*(b21*y[t] + b22*ulc[t] + b23*z[t] + 0.25*b23*de_ann[t]) - b3*pi_nrg[t-1]
        # = -0.25*b2*b23*de_bar_t - b3*pi_t + sh_core[t]
        r = col("pi_core", t)
        add_term(r, "pi_core", t, 1.0)
        add_term(r, "pi_core", t - 1, -pc["b1"])
        add_term(r, "pi_core", t + 1, -(1.0 - pc["b1"]))
        add_term(r, "y_hat", t, -pc["b2"] * pc["b21"])
        add_term(r, "ulc_hat", t, -pc["b2"] * pc["b22"])
        add_term(r, "z_hat", t, -pc["b2"] * pc["b23"])
        add_term(r, "de_ann", t, -pc["b2"] * pc["b23"] * 0.25)
        add_term(r, "pi_nrg", t - 1, -pc["b3"])
        b[r] += -0.25 * pc["b2"] * pc["b23"] * de_bar_t - pc["b3"] * pi_t + sh_core[t]

        # 5. Food: pi_food[t] - rho_food*pi_food[t-1] = (1-rho_food)*pi_t + sh_food[t]
        r = col("pi_food", t)
        rho_f = inf["food"]["rho_food"]
        add_term(r, "pi_food", t, 1.0)
        add_term(r, "pi_food", t - 1, -rho_f)
        b[r] += (1.0 - rho_f) * pi_t + sh_food[t]

        # 6. Energy: pi_nrg[t] - rho_nrg*pi_nrg[t-1] - pass_fx*de_ann[t] = (1-rho_nrg)*pi_t - pass_fx*de_bar_t + sh_nrg[t]
        r = col("pi_nrg", t)
        rho_n = inf["energy"]["rho_nrg"]
        pfx = inf["energy"]["pass_fx_nrg"]
        add_term(r, "pi_nrg", t, 1.0)
        add_term(r, "pi_nrg", t - 1, -rho_n)
        add_term(r, "de_ann", t, -pfx)
        b[r] += (1.0 - rho_n) * pi_t - pfx * de_bar_t + sh_nrg[t]

        # 7. Headline IPC: pi_all[t] - w_core*pi_core[t] - w_food*pi_food[t] - w_nrg*pi_nrg[t] = sh_vat[t]
        r = col("pi_all", t)
        add_term(r, "pi_all", t, 1.0)
        add_term(r, "pi_core", t, -w_core)
        add_term(r, "pi_food", t, -w_food)
        add_term(r, "pi_nrg", t, -w_nrg)
        b[r] += sh_vat[t]

        # 8. Inflația anuală 4Q: pi_4q[t] - 0.25*(pi_all[t] + pi_all[t-1] + pi_all[t-2] + pi_all[t-3]) = 0
        r = col("pi_4q", t)
        add_term(r, "pi_4q", t, 1.0)
        for lag in range(4):
            add_term(r, "pi_all", t - lag, -0.25)

        # 9. Regula Taylor BNR:
        # i_bnr[t] - rho_i*i_bnr[t-1] - (1-rho_i)*(gamma_pi*pi_4q[t+4] + gamma_y*y[t] + gamma_e*0.25*de_ann[t])
        # = (1-rho_i)*(r_bar[t] + pi_t - gamma_pi*pi_t - gamma_e*0.25*de_bar_t) + sh_i[t]
        r = col("i_bnr", t)
        rho_i = mp["rho_i"]
        om = 1.0 - rho_i
        # gamma_e se aplică pe variația trimestrială (de_ann / 4) pentru stabilitate Blanchard-Kahn
        add_term(r, "i_bnr", t, 1.0)
        add_term(r, "i_bnr", t - 1, -rho_i)
        add_term(r, "pi_4q", t + 4, -om * mp["gamma_pi"])
        add_term(r, "y_hat", t, -om * mp["gamma_y"])
        add_term(r, "de_ann", t, -om * mp["gamma_e"] * 0.25)
        b[r] += om * (r_bar[t] + pi_t - mp["gamma_pi"] * pi_t - mp["gamma_e"] * 0.25 * de_bar_t) + sh_i[t]

        # 10. ROBOR 3M: i_robor[t] - (1 - lead)*i_bnr[t] - lead*i_bnr[t+1] = 0
        r = col("i_robor", t)
        lead = mp["robor_spread_lead"]
        add_term(r, "i_robor", t, 1.0)
        add_term(r, "i_bnr", t, -(1.0 - lead))
        add_term(r, "i_bnr", t + 1, -lead)

        # 11. IRCC (OUG 19/2019): i_ircc[t] - w2*i_robor[t-2] - w1*i_robor[t-1] = 0
        r = col("i_ircc", t)
        add_term(r, "i_ircc", t, 1.0)
        add_term(r, "i_robor", t - 2, -mp["ircc_w_lag2"])
        add_term(r, "i_robor", t - 1, -mp["ircc_w_lag1"])

    return A, b


def solve_qpm_path(
    init_state: dict[str, float],
    exog_df: pd.DataFrame,
    shocks_df: pd.DataFrame,
    params: dict[str, Any],
    tol: float = 1e-9,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    Rezolvă exact sistemul QPM liniar cu anticipații forward-looking pe orizontul T
    ca sistem stacked-time A @ x = b (precizie de mașină ~1e-13).
    """
    T = len(exog_df)
    A, b = build_qpm_linear_system(init_state, exog_df, shocks_df, params)
    x = np.linalg.solve(A, b)
    max_res = float(np.max(np.abs(A @ x - b)))
    mat = x.reshape(T, N_VARS)

    out_df = pd.DataFrame(mat, columns=VARS, index=exog_df.index)
    # Reconstituire curs nominal EUR/RON
    e_log = np.zeros(T)
    e_prev = float(init_state["e_log_0"])
    for t in range(T):
        e_log[t] = e_prev + out_df["de_ann"].iloc[t] / 400.0
        e_prev = e_log[t]
    out_df["eur_ron"] = np.exp(e_log)

    return out_df, {"converged": max_res < tol, "iterations": 1, "max_diff": max_res}


def _steady_state_inputs(params: dict[str, Any], horizon_q: int) -> tuple[dict[str, float], pd.DataFrame, pd.DataFrame]:
    """Construiește starea inițială și exogenele de stare staționară pentru IRF-uri."""
    ss = params["steady_state"]
    pi_t = float(ss["pi_target_pct"])
    i_ss = float(ss["r_bar_pct"]) + pi_t
    init_ss = {
        "y_hat_m1": 0.0,
        "ulc_hat_m1": 0.0,
        "pi_core_m1": pi_t,
        "pi_food_m1": pi_t,
        "pi_nrg_m1": pi_t,
        "pi_all_m1": pi_t,
        "pi_all_m2": pi_t,
        "pi_all_m3": pi_t,
        "i_bnr_m1": i_ss,
        "i_robor_m1": i_ss,
        "i_robor_m2": i_ss,
        "z_hat_m1": 0.0,
        "e_log_0": float(np.log(5.00)),
    }
    idx = pd.RangeIndex(0, horizon_q, name="h")
    exog = pd.DataFrame(
        {
            "y_ea_hat": np.zeros(horizon_q),
            "fiscal_impulse": np.zeros(horizon_q),
            "r_bar": np.full(horizon_q, float(ss["r_bar_pct"])),
            "i_star": np.full(horizon_q, float(ss["i_star_pct"])),
            "pi_star": np.full(horizon_q, float(ss["pi_star_pct"])),
            "prem_hat": np.zeros(horizon_q),
        },
        index=idx,
    )
    shocks = pd.DataFrame(
        {k: np.zeros(horizon_q) for k in ("sh_y", "sh_ulc", "sh_core", "sh_food", "sh_nrg", "sh_vat", "sh_i", "sh_e")},
        index=idx,
    )
    return init_ss, exog, shocks


def compute_canonical_irfs(params: dict[str, Any], sim_horizon: int = 40, report_horizon: int = 16) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Calculează răspunsurile la impuls (deviații față de steady-state) pentru 5 șocuri canonice."""
    init_ss, exog_base, shocks_base = _steady_state_inputs(params, sim_horizon)
    base_df, _ = solve_qpm_path(init_ss, exog_base, shocks_base, params)

    irf_specs = [
        ("monetary_plus_100bps", {"sh_i": (0, 1, 1.0)}),
        ("fiscal_consolidation_minus_1pp", {"exog_fi": (0, 4, -1.0)}),
        ("fx_depreciation_plus_5pct", {"sh_e": (0, 1, 5.0)}),
        ("ea20_recession_minus_1pp", {"exog_yea": (0, 4, -1.0)}),
        ("energy_vat_supply_shock", {"sh_nrg": (0, 1, 12.0), "sh_vat": (0, 1, 1.5)}),
    ]

    frames: list[pd.DataFrame] = []
    conv_list: list[dict[str, Any]] = []

    for irf_name, spec in irf_specs:
        exog = exog_base.copy()
        shocks = shocks_base.copy()
        for key, (start_i, end_i, val) in spec.items():
            if key == "exog_fi":
                exog.loc[start_i : end_i - 1, "fiscal_impulse"] = val
            elif key == "exog_yea":
                exog.loc[start_i : end_i - 1, "y_ea_hat"] = val
            else:
                shocks.loc[start_i : end_i - 1, key] = val

        sim_df, meta = solve_qpm_path(init_ss, exog, shocks, params)
        meta["name"] = f"irf_{irf_name}"
        conv_list.append(meta)

        diff = (sim_df - base_df).iloc[:report_horizon].copy()
        diff["e_pct"] = ((sim_df["eur_ron"] / base_df["eur_ron"]) - 1.0).iloc[:report_horizon] * 100.0
        diff["shock"] = irf_name
        diff["h"] = np.arange(report_horizon)
        frames.append(diff.reset_index(drop=True))

    return pd.concat(frames, ignore_index=True), conv_list


def run_qpm_scenarios(
    hist_df: pd.DataFrame,
    params: dict[str, Any],
) -> tuple[dict[str, pd.DataFrame], list[dict[str, Any]]]:
    """Rulează prognoza trimestrială QPM pe orizontul rolling pentru Baseline și Consolidare EDP."""
    ss = params["steady_state"]
    fpp_base = pd.read_csv(PROCESSED_DIR / "fpp_proj_baseline.csv", index_col=0)
    fpp_edp = pd.read_csv(PROCESSED_DIR / "fpp_proj_edp_adjustment.csv", index_col=0)

    n_years = len(fpp_base)
    anchor_year = int(fpp_base.index.min()) - 1
    quarters = resolve_qpm_quarters(anchor_year, n_years=n_years)
    T = len(quarters)
    sim_T = T + 20  # Buffer de 20 trimestre pentru condiție terminală curată

    q4_str, q3_str, q2_str = f"{anchor_year}Q4", f"{anchor_year}Q3", f"{anchor_year}Q2"
    r_q4 = hist_df.loc[q4_str]
    r_q3 = hist_df.loc[q3_str]
    r_q2 = hist_df.loc[q2_str]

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

    results: dict[str, pd.DataFrame] = {}
    conv_list: list[dict[str, Any]] = []
    h_start = anchor_year + 1

    for sc_name, fpp_df in [("baseline", fpp_base), ("edp_adjustment", fpp_edp)]:
        idx = pd.RangeIndex(0, sim_T)
        exog = pd.DataFrame(
            {
                "y_ea_hat": np.zeros(sim_T),
                "fiscal_impulse": np.zeros(sim_T),
                "r_bar": np.full(sim_T, float(ss["r_bar_pct"])),
                "i_star": np.full(sim_T, 2.35),
                "pi_star": np.full(sim_T, float(ss["pi_star_pct"])),
                "prem_hat": np.zeros(sim_T),
            },
            index=idx,
        )
        shocks = pd.DataFrame(
            {k: np.zeros(sim_T) for k in ("sh_y", "sh_ulc", "sh_core", "sh_food", "sh_nrg", "sh_vat", "sh_i", "sh_e")},
            index=idx,
        )

        # Efect rezidual TVA + liberalizare energie în prima jumătate a lui 2026 (dacă este în orizont)
        if "2026Q1" in quarters:
            shocks.loc[quarters.index("2026Q1"), "sh_vat"] = 1.60
        if "2026Q2" in quarters:
            shocks.loc[quarters.index("2026Q2"), "sh_vat"] = 0.80

        for q_i, q_str in enumerate(quarters):
            yr = int(q_str[:4])
            h_idx = yr - h_start
            prem_bps = float(fpp_df.loc[yr, "sovereign_spread_bps"])
            exog.loc[q_i, "prem_hat"] = (prem_bps - 280.0) / 100.0
            exog.loc[q_i, "i_star"] = 2.25 if yr <= 2027 else 2.50

            if h_idx == 0:
                exog.loc[q_i, "fiscal_impulse"] = -0.80
            elif sc_name == "edp_adjustment" and 1 <= h_idx <= 4:
                exog.loc[q_i, "fiscal_impulse"] = -0.75
            elif sc_name == "baseline" and h_idx >= 1:
                exog.loc[q_i, "fiscal_impulse"] = 0.15

        sim_df, meta = solve_qpm_path(init_anchor, exog, shocks, params)
        meta["name"] = f"forecast_{sc_name}"
        conv_list.append(meta)

        proj_h = sim_df.iloc[:T].copy()
        proj_h.index = quarters
        proj_h.index.name = "quarter"
        proj_h["scenario"] = sc_name
        proj_h["pot_growth_pct"] = [2.25 if int(q[:4]) == h_start else 2.50 for q in quarters]
        results[sc_name] = proj_h

    return results, conv_list
