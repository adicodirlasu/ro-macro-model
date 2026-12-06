"""Estimarea PIB potențial, a deviației PIB (Output Gap) și a NAWRU prin Filtru Kalman Multivariat (MVF) și Cobb-Douglas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
import yaml
from statsmodels.tsa.statespace.mlemodel import MLEModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


class RomaniaMVF(MLEModel):
    """
    Filtru Kalman Multivariat (stil FMI Blagrave et al. 2015) cu 5 stări:
      0: y_bar_t     (100 * ln PIB potențial non-agricol)
      1: g_t         (creștere potențială anualizată, %)
      2: y_hat_t     (output gap, %)
      3: y_hat_{t-1} (lag output gap)
      4: nawru_t     (rata structurală a șomajului, %)

    Observații (3 serii, cu suport nativ pentru NaN pe 2005–2008):
      0: y_obs       = y_bar_t + y_hat_t
      1: u_obs       = nawru_t - beta_okun * y_hat_t + eps_u
      2: dpi_obs     = kappa_pi * y_hat_t + eps_pi
    """

    def __init__(
        self,
        endog: np.ndarray,
        g_ss: float = 2.6,
        rho_g: float = 0.80,
        phi1: float = 1.10,
        phi2: float = -0.35,
        beta_okun: float = 0.30,
        kappa_pi: float = 0.18,
    ) -> None:
        y0 = float(endog[0, 0]) if np.isfinite(endog[0, 0]) else 1200.0
        init_mean = np.array([y0, g_ss, 0.0, 0.0, 6.8])
        init_cov = np.diag([4.0, 1.0, 4.0, 4.0, 2.0])
        super().__init__(
            endog,
            k_states=5,
            k_posdef=4,
            initialization="known",
            constant=init_mean,
            initial_state_cov=init_cov,
        )
        self.g_ss = g_ss
        self.rho_g = rho_g
        self.phi1 = phi1
        self.phi2 = phi2
        self.beta_okun = beta_okun
        self.kappa_pi = kappa_pi

        # Matricea de observație Z (3 x 5)
        Z = np.array([
            [1.0, 0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, -beta_okun, 0.0, 1.0],
            [0.0, 0.0, kappa_pi, 0.0, 0.0],
        ])
        self["design"] = Z

        # Matricea de tranziție T (5 x 5) + intercept c (5,)
        T = np.array([
            [1.0, 0.25, 0.0, 0.0, 0.0],
            [0.0, rho_g, 0.0, 0.0, 0.0],
            [0.0, 0.0, phi1, phi2, 0.0],
            [0.0, 0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 1.0],
        ])
        self["transition"] = T
        self["state_intercept"] = np.array([0.0, (1.0 - rho_g) * g_ss, 0.0, 0.0, 0.0])

        # Matricea de selecție R (5 x 4): șocuri pe [y_bar, g, y_hat, nawru]
        R = np.array([
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ])
        self["selection"] = R

    @property
    def start_params(self) -> np.ndarray:
        # [sigma_ybar, sigma_g, sigma_yhat, sigma_nawru, sigma_u, sigma_pi]
        return np.array([0.25, 0.20, 0.85, 0.12, 0.25, 1.80])

    def update(self, params: np.ndarray, **kwargs: Any) -> None:
        params = super().update(params, **kwargs)
        s_ybar, s_g, s_yhat, s_nawru, s_u, s_pi = params
        self["state_cov"] = np.diag([s_ybar**2, s_g**2, s_yhat**2, s_nawru**2])
        self["obs_cov"] = np.diag([1e-6, s_u**2, s_pi**2])


def compute_cobb_douglas_potential(
    y_non_agri: pd.Series,
    gfcf_real: pd.Series,
    unemp_pct: pd.Series,
    nawru_pct: pd.Series,
    alpha: float = 0.38,
    delta_q: float = 0.0135,
) -> pd.DataFrame:
    """Estimează PIB potențial structural prin funcție de producție Cobb-Douglas și Inventar Permanent."""
    df = pd.DataFrame({
        "y": y_non_agri,
        "inv": gfcf_real,
        "u": unemp_pct,
        "nawru": nawru_pct,
    }).dropna(subset=["y", "inv"]).copy()

    # Backfill șomaj pe 2005–2008 cu prima observație disponibilă (pentru inventarul muncii)
    df["u_fill"] = df["u"].bfill()
    df["nawru_fill"] = df["nawru"].bfill()

    # Stoc de capital K_t = (1 - delta_q) * K_{t-1} + I_t
    k = np.zeros(len(df))
    i0 = float(df["inv"].iloc[0])
    k[0] = i0 / (0.008 + delta_q)
    inv_vals = df["inv"].values
    for idx in range(1, len(df)):
        k[idx] = (1.0 - delta_q) * k[idx - 1] + inv_vals[idx]
    df["k_stock"] = k

    # Input de muncă normalizat (1 - u/100) și potențial (1 - NAWRU/100)
    l_eff = 100.0 * (1.0 - df["u_fill"] / 100.0)
    l_pot = 100.0 * (1.0 - df["nawru_fill"] / 100.0)

    ln_tfp = np.log(df["y"]) - alpha * np.log(df["k_stock"]) - (1.0 - alpha) * np.log(l_eff)
    _, ln_tfp_star = sm.tsa.filters.hpfilter(ln_tfp, lamb=1600)

    ln_y_pot_cd = ln_tfp_star + alpha * np.log(df["k_stock"]) + (1.0 - alpha) * np.log(l_pot)
    y_pot_cd = np.exp(ln_y_pot_cd)
    output_gap_cd_pct = 100.0 * (np.log(df["y"]) - ln_y_pot_cd)
    pot_growth_yoy_cd_pct = y_pot_cd.pct_change(4) * 100.0

    # Contribuții la creșterea potențială anuală (pp)
    k_contrib = alpha * (np.log(df["k_stock"]).diff(4) * 100.0)
    l_contrib = (1.0 - alpha) * (np.log(l_pot).diff(4) * 100.0)
    tfp_contrib = ln_tfp_star.diff(4) * 100.0

    return pd.DataFrame({
        "y_pot_cd_clv": y_pot_cd,
        "output_gap_cd_pct": output_gap_cd_pct,
        "pot_growth_yoy_cd_pct": pot_growth_yoy_cd_pct,
        "k_contrib_pp": k_contrib,
        "l_contrib_pp": l_contrib,
        "tfp_contrib_pp": tfp_contrib,
    }, index=df.index)


def build_qpm_historical_states(save: bool = True) -> pd.DataFrame:
    """Construiește seriile istorice necesare QPM (2005Q1–2025Q4 / 2026Q2)."""
    params = yaml.safe_load((CONFIG_DIR / "qpm_parameters.yaml").read_text(encoding="utf-8"))
    pg = params["potential_gdp"]
    mp = params["monetary_policy"]
    ss = params["steady_state"]

    q_df = pd.read_csv(PROCESSED_DIR / "ro_macro_quarterly.csv", index_col=0)
    # Limităm eșantionul principal MVF până unde avem VAB non-agricol (2026Q2)
    valid_q = q_df[q_df["gdp_non_agri_real_sca_clv"].notna()].copy()

    y_log100 = 100.0 * np.log(valid_q["gdp_non_agri_real_sca_clv"])
    u_obs = valid_q["unemp_ilo_sa_pct"]

    # Inflația q/q anualizată pe HICP (până în 2025Q4)
    pi_all_qoq = ((valid_q["hicp_ro_all_idx"] / valid_q["hicp_ro_all_idx"].shift(1)) ** 4 - 1.0) * 100.0
    pi_core_qoq = ((valid_q["hicp_ro_core_idx"] / valid_q["hicp_ro_core_idx"].shift(1)) ** 4 - 1.0) * 100.0
    pi_food_qoq = ((valid_q["hicp_ro_food_idx"] / valid_q["hicp_ro_food_idx"].shift(1)) ** 4 - 1.0) * 100.0
    pi_nrg_qoq = ((valid_q["hicp_ro_energy_idx"] / valid_q["hicp_ro_energy_idx"].shift(1)) ** 4 - 1.0) * 100.0

    # Variația inflației core (cu cenzurare outlier extrem > 6 pp în 2022 pentru a nu distorsiona MVF)
    d_pi_core = pi_core_qoq.diff()
    d_pi_core_clean = d_pi_core.where(d_pi_core.abs() < 6.0, np.nan)

    endog = np.column_stack([y_log100.values, u_obs.values, d_pi_core_clean.values])
    mvf = RomaniaMVF(
        endog=endog,
        g_ss=ss["pot_growth_pct"],
        rho_g=pg["mvf_rho_g"],
        phi1=pg["mvf_phi1"],
        phi2=pg["mvf_phi2"],
        beta_okun=pg["beta_okun"],
        kappa_pi=pg["kappa_phillips"],
    )
    mvf_res = mvf.smooth(mvf.start_params)
    states = mvf_res.smoothed_state  # shape (5, T)

    out = pd.DataFrame(index=valid_q.index)
    out.index.name = "quarter"
    out["gdp_non_agri_real_sca_clv"] = valid_q["gdp_non_agri_real_sca_clv"]
    out["y_pot_mvf_clv"] = np.exp(states[0] / 100.0)
    out["pot_growth_mvf_pct"] = states[1]
    out["output_gap_mvf_pct"] = states[2]
    out["unemp_ilo_sa_pct"] = u_obs
    out["nawru_pct"] = states[4]
    out["unemp_gap_pct"] = u_obs - out["nawru_pct"]

    # Cobb-Douglas
    cd_df = compute_cobb_douglas_potential(
        y_non_agri=valid_q["gdp_non_agri_real_sca_clv"],
        gfcf_real=valid_q["gfcf_real_sca_clv"],
        unemp_pct=u_obs,
        nawru_pct=out["nawru_pct"],
        alpha=pg["alpha_capital"],
        delta_q=pg["delta_quarterly"],
    )
    out = out.join(cd_df)

    # Gap-uri suplimentare QPM (Zona Euro, ULC, REER)
    ea_log100 = 100.0 * np.log(valid_q["gdp_ea20_real_sca_clv"])
    ea_cycle, _ = sm.tsa.filters.hpfilter(ea_log100.dropna(), lamb=1600)
    out["output_gap_ea20_pct"] = ea_cycle

    ulc_log100 = 100.0 * np.log(valid_q["ulc_ro_idx"])
    ulc_cycle, _ = sm.tsa.filters.hpfilter(ulc_log100.dropna(), lamb=1600)
    out["ulc_gap_pct"] = ulc_cycle

    reer_log100 = 100.0 * np.log(valid_q["reer_ea20_cpi_idx"])
    reer_cycle, _ = sm.tsa.filters.hpfilter(reer_log100.dropna(), lamb=1600)
    # Convenție QPM: z_hat > 0 înseamnă leu subevaluat (competitivitate mai bună)
    out["reer_gap_pct"] = -reer_cycle

    # Inflații q/q anualizate & 4Q
    out["pi_all_qoq_ann_pct"] = pi_all_qoq
    out["pi_core_qoq_ann_pct"] = pi_core_qoq
    out["pi_food_qoq_ann_pct"] = pi_food_qoq
    out["pi_energy_qoq_ann_pct"] = pi_nrg_qoq
    out["pi_all_4q_pct"] = valid_q["hicp_ro_all_yoy_pct"]
    out["pi_core_4q_pct"] = valid_q["hicp_ro_core_yoy_pct"]

    # Rate dobânzi & IRCC proxy (OUG 19/2019: 85% T-2 + 15% T-1 pe ROBOR ON)
    out["robor_3m_pct"] = valid_q["robor_3m_pct"]
    out["robor_on_pct"] = valid_q["robor_on_pct"]
    out["ircc_proxy_pct"] = mp["ircc_w_lag2"] * valid_q["robor_on_pct"].shift(2) + mp["ircc_w_lag1"] * valid_q["robor_on_pct"].shift(1)
    out["euribor_3m_pct"] = valid_q["euribor_3m_pct"]
    out["eur_ron_avg"] = valid_q["eur_ron_avg"]
    out["sovereign_spread_pct"] = valid_q["sovereign_spread_bps"] / 100.0

    if save:
        out_path = PROCESSED_DIR / "ro_qpm_historical_states.csv"
        out.to_csv(out_path)
        print(f"Stări istorice QPM salvate în: {out_path} ({out.shape})")

    return out


if __name__ == "__main__":
    df_states = build_qpm_historical_states(save=True)
    print(df_states.loc["2019Q1":"2026Q2", ["output_gap_mvf_pct", "output_gap_cd_pct", "nawru_pct", "pot_growth_mvf_pct", "robor_3m_pct", "ircc_proxy_pct"]].round(2).to_string())
