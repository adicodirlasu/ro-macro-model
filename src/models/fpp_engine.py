"""Motorul integrat FPP (4 Sectoare FMI) + SRDSF (Sustenabilitatea Datoriei) pentru România (2026–2031)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src.models.horizon import (
    detect_last_complete_year,
    lookup_horizon_param,
    lookup_year_param,
    resolve_forecast_horizon,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _load_base_anchor(a_df: pd.DataFrame, anchors: dict[str, Any], anchor_year: int) -> dict[str, float]:
    """Extrage condițiile inițiale (stocuri și fluxuri) din ultimul an istoric complet."""
    r_anch = a_df.loc[anchor_year]
    y_nom = float(r_anch["gdp_nom_nsa_mln_ron"])
    e_avg = float(r_anch["eur_ron_avg"])
    e_eop = float(r_anch["eur_ron_eop"])
    y_eur = y_nom / e_avg

    c_p = float(r_anch["cons_priv_nom_nsa_mln_ron"])
    c_g = float(r_anch["cons_gov_nom_nsa_mln_ron"])
    gfcf_tot = float(r_anch["gfcf_tot_inv_nom_nsa_mln_ron"])
    gfcf = float(r_anch["gfcf_nom_nsa_mln_ron"])
    inv_chg = gfcf_tot - gfcf
    i_g = float(r_anch["gov_inv_mln_ron"])
    i_p = gfcf - i_g
    x_ron = float(r_anch["exports_nom_nsa_mln_ron"])
    m_ron = float(r_anch["imports_nom_nsa_mln_ron"])

    # Fiscal
    gov_rev = float(r_anch["gov_rev_mln_ron"])
    gov_exp = float(r_anch["gov_exp_mln_ron"])
    gov_bal = float(r_anch["gov_bal_mln_ron"])
    tax_indir = float(r_anch["gov_tax_prod_vat_mln_ron"])
    tax_dir = float(r_anch["gov_tax_inc_wealth_mln_ron"])
    soc_contrib = float(r_anch["gov_soc_contrib_mln_ron"])
    rev_other = gov_rev - (tax_indir + tax_dir + soc_contrib)

    comp_emp = float(r_anch["gov_comp_emp_mln_ron"])
    soc_ben = float(r_anch["gov_soc_ben_mln_ron"])
    gov_int = float(r_anch["gov_interest_mln_ron"])
    exp_other = gov_exp - (comp_emp + soc_ben + i_g + gov_int)

    # Datorie
    d_tot = float(r_anch["gov_debt_mln_ron"])
    alpha_fx = float(r_anch.get("gov_debt_fx_share_pct", 52.86)) / 100.0
    d_fx_eur = (d_tot * alpha_fx) / e_eop
    d_ron = d_tot * (1.0 - alpha_fx)

    # Extern
    bop_goods = float(r_anch["bop_goods_mln_eur"])
    bop_serv = float(r_anch["bop_services_mln_eur"])
    bop_gs = bop_goods + bop_serv
    bop_in1 = float(r_anch["bop_prim_inc_mln_eur"])
    bop_in2 = float(r_anch["bop_sec_inc_mln_eur"])
    bop_ca = float(r_anch["bop_ca_mln_eur"])
    bop_ka = float(r_anch["bop_ka_mln_eur"])

    na_net_x_eur = (x_ron - m_ron) / e_avg
    na_bop_gs_bridge_eur = bop_gs - na_net_x_eur

    reserves_eur = float(r_anch.get("reserves_mln_eur", 77232.4))
    portf_liab_eur = float(r_anch.get("iip_portf_liab_mln_eur", 99037.2))
    other_liab_eur = float(r_anch.get("iip_other_liab_mln_eur", 81277.7))

    # Monetar (din manual dacă există, altfel din ancoră explicită scalată cu PIB nominal)
    if anchor_year > 2025 and 2025 in a_df.index and pd.notna(a_df.loc[2025, "gdp_nom_nsa_mln_ron"]):
        m3_scale = y_nom / float(a_df.loc[2025, "gdp_nom_nsa_mln_ron"])
    else:
        m3_scale = 1.0
    m3_fallback = float(anchors["m3_2025_fallback_mln_ron"]) * m3_scale
    m3 = float(r_anch["m3_mln_ron"]) if "m3_mln_ron" in r_anch and pd.notna(r_anch["m3_mln_ron"]) else m3_fallback
    nfa = float(r_anch["nfa_mln_ron"]) if "nfa_mln_ron" in r_anch and pd.notna(r_anch["nfa_mln_ron"]) else m3 * float(anchors["nfa_2025_fallback_share_m3"])
    dc_g = float(r_anch["dc_gov_mln_ron"]) if "dc_gov_mln_ron" in r_anch and pd.notna(r_anch["dc_gov_mln_ron"]) else m3 * float(anchors["dc_gov_2025_fallback_share_m3"])
    oin = float(r_anch["oin_mln_ron"]) if "oin_mln_ron" in r_anch and pd.notna(r_anch["oin_mln_ron"]) else m3 * float(anchors.get("oin_2025_fallback_share_m3", -0.18))
    dc_priv = m3 - nfa - dc_g + oin

    # Rata efectivă a dobânzii implicite pe datorie în anul ancoră
    d_prev = float(a_df.loc[anchor_year - 1, "gov_debt_mln_ron"])
    i_eff_anch = (gov_int / d_prev) * 100.0
    i_fx_eff = float(anchors["initial_i_fx_eff_pct"])
    i_ron_eff = (i_eff_anch - alpha_fx * i_fx_eff) / max(1.0 - alpha_fx, 0.2)

    return {
        "y_nom": y_nom,
        "y_eur": y_eur,
        "e_avg": e_avg,
        "e_eop": e_eop,
        "c_p": c_p,
        "c_g": c_g,
        "i_p": i_p,
        "i_g": i_g,
        "inv_chg": inv_chg,
        "x_ron": x_ron,
        "m_ron": m_ron,
        "x_eur": x_ron / e_avg,
        "m_eur": m_ron / e_avg,
        "gov_rev": gov_rev,
        "gov_exp": gov_exp,
        "gov_bal": gov_bal,
        "tax_indir": tax_indir,
        "tax_dir": tax_dir,
        "soc_contrib": soc_contrib,
        "rev_other": rev_other,
        "comp_emp": comp_emp,
        "soc_ben": soc_ben,
        "gov_int": gov_int,
        "exp_other": exp_other,
        "d_tot": d_tot,
        "d_ron": d_ron,
        "d_fx_eur": d_fx_eur,
        "alpha_fx": alpha_fx,
        "i_ron_eff": i_ron_eff,
        "i_fx_eff": i_fx_eff,
        "romgb_10y": float(r_anch["romgb_10y_pct"]),
        "robor_3m": float(r_anch["robor_3m_pct"]),
        "bop_gs": bop_gs,
        "bop_in1": bop_in1,
        "bop_in2": bop_in2,
        "bop_ca": bop_ca,
        "bop_ka": bop_ka,
        "na_bop_gs_bridge_eur": na_bop_gs_bridge_eur,
        "reserves_eur": reserves_eur,
        "portf_liab_eur": portf_liab_eur,
        "other_liab_eur": other_liab_eur,
        "m3": m3,
        "nfa": nfa,
        "dc_g": dc_g,
        "dc_priv": dc_priv,
        "oin": oin,
    }


def _load_base_2025(a_df: pd.DataFrame, anchors: dict[str, Any]) -> dict[str, float]:
    """Wrapper de compatibilitate pentru încărcarea ancorei 2025."""
    return _load_base_anchor(a_df, anchors, anchor_year=2025)


def simulate_fpp_scenario(
    scenario_name: str,
    config: dict[str, Any],
    params: dict[str, Any],
    a_df: pd.DataFrame,
    max_iter: int = 100,
    tol: float = 1e-7,
    qpm_override: dict[int, dict[str, float]] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Simulează un scenariu complet FPP (4 sectoare) + SRDSF pe orizontul rolling cu buclă Gauss-Seidel."""
    anchor_year = detect_last_complete_year(a_df)
    n_years = int(config.get("horizon_years", len(config.get("horizon", [2026, 2027, 2028, 2029, 2030, 2031]))))
    horizon: list[int] = resolve_forecast_horizon(a_df, n_years=n_years)
    anchors = config["structural_anchors"]
    ext = config["common_external"]
    scen = config["scenarios"][scenario_name]
    cal = params["calibrated"]

    mult = anchors["multipliers"]
    rp = anchors["risk_premium"]
    prev = _load_base_anchor(a_df, anchors, anchor_year=anchor_year)

    rows: list[dict[str, Any]] = []
    zc_rows: list[dict[str, Any]] = []
    conv_stats: list[dict[str, Any]] = []

    for h_idx, yr in enumerate(horizon):
        ov = qpm_override.get(yr, {}) if qpm_override else {}
        # Ipoteze exogene pentru anul yr (sau valori endogene din QPM dacă există override)
        pot_g = lookup_horizon_param(scen, "potential_growth_pct", yr, h_idx, anchor_year, default=2.5)
        pi_ro = float(ov.get("inflation_ro_pct", lookup_horizon_param(scen, "inflation_ro_pct", yr, h_idx, anchor_year, default=2.7)))
        if "eur_ron_avg" in ov:
            e_avg = float(ov["eur_ron_avg"])
        elif anchor_year > 2025:
            e_avg = prev["e_eop"] * (1.006 if h_idx == 0 else 1.012)
            if h_idx == 1 and scen.get("rolling_offsets", {}).get("fx_shock_pct_h1"):
                e_avg *= 1.0 + float(scen["rolling_offsets"]["fx_shock_pct_h1"]) / 100.0
        else:
            e_avg = lookup_year_param(scen["eur_ron_avg"], yr)

        if "eur_ron_eop" in ov:
            e_eop = float(ov["eur_ron_eop"])
        elif anchor_year > 2025:
            e_eop = e_avg * 1.008
        else:
            e_eop = lookup_year_param(scen["eur_ron_eop"], yr)

        ext_g_shock = lookup_horizon_param(scen, "external_growth_shock_pp", yr, h_idx, anchor_year, default=0.0)
        ea_g = lookup_year_param(ext["ea20_real_growth_pct"], yr) + ext_g_shock
        ea_pi = lookup_year_param(ext["ea20_inflation_pct"], yr)
        euribor_3m = lookup_year_param(ext["euribor_3m_pct"], yr)
        bund_10y = lookup_year_param(ext["bund_10y_pct"], yr)
        eu_grants_shock = lookup_horizon_param(scen, "eu_grants_shock_pp", yr, h_idx, anchor_year, default=0.0)
        ka_pct_gdp = max(0.2, lookup_year_param(ext["eu_ka_grants_pct_gdp"], yr) + eu_grants_shock)
        fdi_pct_gdp = lookup_year_param(ext["fdi_net_inflow_pct_gdp"], yr)

        tax_pol_pp = lookup_horizon_param(scen, "tax_policy_pp", yr, h_idx, anchor_year, default=0.0)
        curr_drift_pp = lookup_horizon_param(scen, "curr_exp_drift_pp", yr, h_idx, anchor_year, default=0.0)
        ig_pct_gdp_target = lookup_horizon_param(scen, "gov_inv_pct_gdp", yr, h_idx, anchor_year, default=4.5)
        prem_shock_bps = lookup_horizon_param(scen, "risk_premium_shock_bps", yr, h_idx, anchor_year, default=0.0)

        # Stări inițiale pentru iterația Gauss-Seidel a anului yr
        g_real = pot_g
        gov_bal = prev["gov_bal"]
        d_pct_gdp = (prev["d_tot"] / prev["y_nom"]) * 100.0
        ca_pct_gdp = (prev["bop_ca"] / prev["y_eur"]) * 100.0
        sov_spread_bps = float(rp["base_spread_bps"])
        b_pct_gdp = (prev["gov_bal"] / prev["y_nom"]) * 100.0

        converged = False
        it_used = 0
        state: dict[str, float] = {}

        for it in range(1, max_iter + 1):
            it_used = it
            old_vec = np.array([g_real, gov_bal, d_pct_gdp, sov_spread_bps, ca_pct_gdp])

            # 1. SECTOR REAL (agregat nominal & real)
            g_nom = (1.0 + g_real / 100.0) * (1.0 + pi_ro / 100.0) - 1.0
            y_nom = prev["y_nom"] * (1.0 + g_nom)
            y_eur = y_nom / e_avg

            # 2. PRIMA DE RISC SUVERAN & DOBÂNZI ENDOGENE (Ecuația 23)
            sov_spread_bps = (
                float(rp["base_spread_bps"])
                + float(rp["theta_debt_above_60_bps"]) * max(0.0, d_pct_gdp - 60.0)
                + float(rp["theta_def_above_3_bps"]) * max(0.0, -b_pct_gdp - 3.0)
                + float(rp["theta_ca_above_4_bps"]) * max(0.0, -ca_pct_gdp - 4.0)
                + prem_shock_bps
            )
            romgb_10y = bund_10y + sov_spread_bps / 100.0
            # ROBOR 3M din QPM (dacă există override) sau legat de inflație, EURIBOR și primă de risc
            if "robor_3m_pct" in ov:
                robor_3m = float(ov["robor_3m_pct"])
            else:
                robor_3m = max(pi_ro + 1.2, euribor_3m + (sov_spread_bps / 100.0) * 0.55 + (pi_ro - ea_pi) * 0.65)
            eurobond_10y = bund_10y + (sov_spread_bps / 100.0) * 0.72

            roll = float(anchors["debt_rollover_share"])
            i_ron_eff = (1.0 - roll) * prev["i_ron_eff"] + roll * romgb_10y
            i_fx_eff = (1.0 - roll) * prev["i_fx_eff"] + roll * eurobond_10y
            gov_int = (i_ron_eff / 100.0) * prev["d_ron"] + (i_fx_eff / 100.0) * prev["d_fx_eur"] * e_avg

            # 3. SECTOR FISCAL (Venituri pe elasticități + Cheltuieli pe blocuri)
            i_g = (ig_pct_gdp_target / 100.0) * y_nom

            # Aproximare consum nominal preliminar pentru baza TVA (converge în buclă)
            c_p_est = state.get("c_p", prev["c_p"] * (1.0 + g_nom))
            vat_base_ratio = (c_p_est + i_g) / (prev["c_p"] + prev["i_g"])
            y_ratio = y_nom / prev["y_nom"]

            fe = cal["fiscal_elasticities"]
            tax_indir = prev["tax_indir"] * (vat_base_ratio ** fe["indirect_vat"]) + (tax_pol_pp * 0.65 / 100.0) * y_nom
            tax_dir = prev["tax_dir"] * (y_ratio ** fe["direct_income_profit"]) + (tax_pol_pp * 0.25 / 100.0) * y_nom
            soc_contrib = prev["soc_contrib"] * (y_ratio ** fe["social_contributions"]) + (tax_pol_pp * 0.10 / 100.0) * y_nom
            # Venituri nefiscale & granturi UE curente
            rev_other = prev["rev_other"] * (y_ratio ** fe["other_rev"]) + (ka_pct_gdp - 2.39) * 0.15 / 100.0 * y_nom
            gov_rev = tax_indir + tax_dir + soc_contrib + rev_other

            # Cheltuieli primare curente (cu drift/consolidare discreționară ca pp PIB)
            prev_curr_prim_share = (prev["comp_emp"] + prev["soc_ben"] + prev["exp_other"]) / prev["y_nom"]
            # Stabilizator automat ușor pe prestații sociale când creșterea scade sub potențial
            cyc_stab_pp = -0.18 * (g_real - pot_g) / 100.0
            new_curr_prim_share = max(0.24, prev_curr_prim_share + (curr_drift_pp / 100.0) + cyc_stab_pp)
            curr_prim_tot = new_curr_prim_share * y_nom

            w_emp = prev["comp_emp"] / (prev["comp_emp"] + prev["soc_ben"] + prev["exp_other"])
            w_soc = prev["soc_ben"] / (prev["comp_emp"] + prev["soc_ben"] + prev["exp_other"])
            comp_emp = curr_prim_tot * w_emp
            soc_ben = curr_prim_tot * w_soc
            exp_other = curr_prim_tot - comp_emp - soc_ben

            gov_exp = curr_prim_tot + i_g + gov_int
            gov_bal = gov_rev - gov_exp
            gov_primary_bal = gov_bal + gov_int
            b_pct_gdp = (gov_bal / y_nom) * 100.0
            pb_pct_gdp = (gov_primary_bal / y_nom) * 100.0

            # 4. ACTUALIZARE CREȘTERE REALĂ DIN IMPULS FISCAL + EXTERN + CONDIȚII FINANCIARE
            imp_ig = (i_g / y_nom - prev["i_g"] / prev["y_nom"]) * 100.0
            imp_cg = ((comp_emp + exp_other) / y_nom - (prev["comp_emp"] + prev["exp_other"]) / prev["y_nom"]) * 100.0
            imp_tr = (soc_ben / y_nom - prev["soc_ben"] / prev["y_nom"]) * 100.0
            fiscal_impact_pp = (
                float(mult["gov_inv"]) * imp_ig
                + float(mult["gov_curr"]) * imp_cg
                + float(mult["gov_transfers"]) * imp_tr
                + float(mult["taxes"]) * tax_pol_pp
            )
            ext_impact_pp = 0.35 * ext_g_shock
            rate_drag_pp = -0.15 * max(0.0, (sov_spread_bps - float(rp["base_spread_bps"])) / 100.0)
            if "gdp_real_yoy_pct" in ov:
                g_real = float(ov["gdp_real_yoy_pct"])
            else:
                g_real = max(-4.0, pot_g + fiscal_impact_pp + ext_impact_pp + rate_drag_pp)

            # 5. DATORIE PUBLICĂ & DESCOMPUNERE EXACTĂ SRDSF
            sfa_pct_gdp = float(anchors["sfa_base_pct_gdp"])
            sfa_ron = (sfa_pct_gdp / 100.0) * y_nom
            fx_fin_share = float(anchors["fx_debt_target_share_of_deficit"])

            net_borrow = -gov_bal
            d_ron = prev["d_ron"] + (1.0 - fx_fin_share) * net_borrow + sfa_ron
            d_fx_issuance_eur = (fx_fin_share * net_borrow) / e_avg
            d_fx_eur = prev["d_fx_eur"] + d_fx_issuance_eur
            d_tot = d_ron + d_fx_eur * e_eop
            d_pct_gdp = (d_tot / y_nom) * 100.0

            reeval_fx_ron = prev["d_fx_eur"] * (e_eop - prev["e_eop"]) + d_fx_issuance_eur * (e_eop - e_avg)
            i_eff_d = gov_int / prev["d_tot"]
            d_prev_pct = (prev["d_tot"] / prev["y_nom"]) * 100.0
            snowball_rg_pp = ((i_eff_d - g_nom) / (1.0 + g_nom)) * d_prev_pct
            fx_reval_pp = (reeval_fx_ron / y_nom) * 100.0
            debt_change_pp = d_pct_gdp - d_prev_pct
            gfn_ron = max(0.0, net_borrow + 0.145 * prev["d_tot"])

            # 6. SECTOR EXTERN (BPM6) & COMPOZITIE PIB PE UTILIZĂRI
            # REER proxy: depreciere nominală minus diferențial inflație (creștere REER = apreciere reală)
            dln_e = np.log(e_avg / prev["e_avg"])
            dln_reer = (pi_ro - ea_pi) / 100.0 - dln_e
            dln_x_real = (
                cal["exports"]["sr_elast_ea20"] * (ea_g / 100.0)
                + cal["exports"]["elast_reer"] * dln_reer
            )
            x_eur = prev["x_eur"] * np.exp(dln_x_real + ea_pi / 100.0)
            x_ron = x_eur * e_avg

            # Cerere internă ponderată comportamentală (DD_w) — captează legătura deficite gemene (absorbție -> importuri)
            c_g = (comp_emp + exp_other) * 0.92  # consum guvernamental SEC ~ cheltuieli personal + bunuri/servicii
            i_p_real_g = (g_real / 100.0) * cal["gfcf"]["sr_elast_gdp"] + 0.25 * (imp_ig / 100.0)
            i_p = prev["i_p"] * (1.0 + i_p_real_g + pi_ro / 100.0)
            inv_chg = 0.005 * y_nom

            # Consum comportamental afectat de venitul disponibil (inclusiv șoc taxe și transferuri)
            c_p_behav = prev["c_p"] * (1.0 + g_nom - 0.75 * (tax_pol_pp / 100.0) + 0.55 * (imp_tr / 100.0))

            dd_w_ratio = (
                0.35 * (c_p_behav / prev["c_p"])
                + 0.35 * ((i_p + i_g) / (prev["i_p"] + prev["i_g"]))
                + 0.30 * (x_ron / prev["x_ron"])
            )
            dln_dd_w_real = np.log(max(dd_w_ratio, 0.5)) - pi_ro / 100.0
            dln_m_real = (
                cal["imports"]["sr_elast_ddw"] * dln_dd_w_real
                + cal["imports"]["elast_reer"] * dln_reer
            )
            m_eur = prev["m_eur"] * np.exp(dln_m_real + ea_pi / 100.0)
            m_ron = m_eur * e_avg

            # Consum privat rezidual de absorbție (garantează identitatea PIB exactă)
            c_p = y_nom - (c_g + i_p + i_g + inv_chg + x_ron - m_ron)

            # Cont Curent BPM6 (EUR)
            bop_gs = (x_eur - m_eur) + prev["na_bop_gs_bridge_eur"]
            bop_in1 = prev["bop_in1"] * (y_eur / prev["y_eur"]) - (i_fx_eff / 100.0) * d_fx_issuance_eur * 0.5
            bop_in2 = prev["bop_in2"] * (1.0 + (ea_g + ea_pi) / 100.0)
            bop_ca = bop_gs + bop_in1 + bop_in2
            ca_pct_gdp = (bop_ca / y_eur) * 100.0

            bop_ka = (ka_pct_gdp / 100.0) * y_eur
            # Cont Financiar BPM6 (intrările nete = negative în FA_ex_res!)
            fdi_eur = (fdi_pct_gdp / 100.0) * y_eur
            other_priv_inflow_eur = -0.004 * y_eur - (max(0.0, prem_shock_bps) / 10000.0) * y_eur * 0.6
            total_net_inflow_eur = fdi_eur + d_fx_issuance_eur + other_priv_inflow_eur
            bop_fa_ex_res = -total_net_inflow_eur

            d_res_eur = bop_ca + bop_ka - bop_fa_ex_res
            reserves_eur = max(1000.0, prev["reserves_eur"] + d_res_eur)

            # 7. SECTOR MONETAR (Monetary Survey) & METRICA ARA
            m3 = prev["m3"] * (1.0 + g_nom + 0.008)
            nfa = prev["nfa"] + d_res_eur * e_avg * 0.85 + prev["nfa"] * (e_eop / prev["e_eop"] - 1.0) * 0.65
            bank_share_ron = float(anchors["bank_dom_fin_share_of_ron_def"])
            dc_g = prev["dc_g"] + bank_share_ron * ((1.0 - fx_fin_share) * net_borrow)
            oin = prev["oin"] * (1.0 + g_nom * 0.6)
            dc_priv = m3 - nfa - dc_g + oin

            # Metrica FMI ARA
            portf_liab_eur = prev["portf_liab_eur"] + d_fx_issuance_eur * 0.65
            other_liab_eur = prev["other_liab_eur"] * (1.0 + g_nom * 0.4)
            st_debt_est_eur = 0.30 * other_liab_eur
            ara_metric_eur = (
                0.05 * x_eur
                + 0.05 * (m3 / e_eop)
                + 0.30 * st_debt_est_eur
                + 0.15 * portf_liab_eur
            )
            ara_ratio_pct = (reserves_eur / ara_metric_eur) * 100.0
            res_months_imp = (reserves_eur / m_eur) * 12.0

            # Balanța Economisire - Investiții (Twin Deficits)
            ca_ron = bop_ca * e_avg
            s_minus_i_gov = gov_bal
            s_minus_i_priv = ca_ron - s_minus_i_gov

            state = {
                "c_p": c_p,
                "c_g": c_g,
                "i_p": i_p,
                "i_g": i_g,
                "inv_chg": inv_chg,
                "x_ron": x_ron,
                "m_ron": m_ron,
                "x_eur": x_eur,
                "m_eur": m_eur,
                "y_nom": y_nom,
                "y_eur": y_eur,
                "g_real": g_real,
                "g_nom": g_nom,
                "pi_ro": pi_ro,
                "e_avg": e_avg,
                "e_eop": e_eop,
                "tax_indir": tax_indir,
                "tax_dir": tax_dir,
                "soc_contrib": soc_contrib,
                "rev_other": rev_other,
                "gov_rev": gov_rev,
                "comp_emp": comp_emp,
                "soc_ben": soc_ben,
                "exp_other": exp_other,
                "gov_int": gov_int,
                "gov_exp": gov_exp,
                "gov_bal": gov_bal,
                "gov_primary_bal": gov_primary_bal,
                "b_pct_gdp": b_pct_gdp,
                "pb_pct_gdp": pb_pct_gdp,
                "d_ron": d_ron,
                "d_fx_eur": d_fx_eur,
                "d_tot": d_tot,
                "d_pct_gdp": d_pct_gdp,
                "alpha_fx": (d_fx_eur * e_eop / d_tot) * 100.0,
                "i_ron_eff": i_ron_eff,
                "i_fx_eff": i_fx_eff,
                "romgb_10y": romgb_10y,
                "robor_3m": robor_3m,
                "sov_spread_bps": sov_spread_bps,
                "reeval_fx_ron": reeval_fx_ron,
                "sfa_ron": sfa_ron,
                "snowball_rg_pp": snowball_rg_pp,
                "fx_reval_pp": fx_reval_pp,
                "sfa_pct_gdp": sfa_pct_gdp,
                "debt_change_pp": debt_change_pp,
                "gfn_ron": gfn_ron,
                "gfn_pct_gdp": (gfn_ron / y_nom) * 100.0,
                "bop_gs": bop_gs,
                "bop_in1": bop_in1,
                "bop_in2": bop_in2,
                "bop_ca": bop_ca,
                "ca_pct_gdp": ca_pct_gdp,
                "bop_ka": bop_ka,
                "ka_pct_gdp": (bop_ka / y_eur) * 100.0,
                "bop_fa_ex_res": bop_fa_ex_res,
                "d_res_eur": d_res_eur,
                "reserves_eur": reserves_eur,
                "ara_ratio_pct": ara_ratio_pct,
                "res_months_imp": res_months_imp,
                "portf_liab_eur": portf_liab_eur,
                "other_liab_eur": other_liab_eur,
                "m3": m3,
                "nfa": nfa,
                "dc_g": dc_g,
                "dc_priv": dc_priv,
                "oin": oin,
                "dc_priv_yoy_pct": (dc_priv / prev["dc_priv"] - 1.0) * 100.0,
                "dc_g_share_m3_pct": (dc_g / m3) * 100.0,
                "s_minus_i_gov": s_minus_i_gov,
                "s_minus_i_priv": s_minus_i_priv,
                "ca_ron": ca_ron,
                "na_bop_gs_bridge_eur": prev["na_bop_gs_bridge_eur"],
            }

            new_vec = np.array([g_real, gov_bal, d_pct_gdp, sov_spread_bps, ca_pct_gdp])
            if np.max(np.abs(new_vec - old_vec)) < tol:
                converged = True
                break

        conv_stats.append({"year": yr, "converged": converged, "iterations": it_used})

        # Calculul celor 7 verificări Zero-Check pentru anul yr
        zc_checks = {
            "ZC_GDP_EXP": state["y_nom"] - (state["c_p"] + state["c_g"] + state["i_p"] + state["i_g"] + state["inv_chg"] + state["x_ron"] - state["m_ron"]),
            "ZC_S_I_CA": (state["s_minus_i_priv"] + state["s_minus_i_gov"]) - state["ca_ron"],
            "ZC_FISCAL_B9": state["gov_bal"] - (state["gov_rev"] - state["gov_exp"]),
            "ZC_DEBT_STOCK_FLOW": state["d_tot"] - (prev["d_tot"] - state["gov_bal"] + state["reeval_fx_ron"] + state["sfa_ron"]),
            "ZC_SRDSF_DECOMP": state["debt_change_pp"] - (state["snowball_rg_pp"] + state["fx_reval_pp"] - state["pb_pct_gdp"] + state["sfa_pct_gdp"]),
            "ZC_BOP_BPM6": (state["bop_ca"] + state["bop_ka"] - state["bop_fa_ex_res"]) - state["d_res_eur"],
            "ZC_MONETARY_M3": state["m3"] - (state["nfa"] + state["dc_g"] + state["dc_priv"] - state["oin"]),
        }
        for k, err in zc_checks.items():
            zc_rows.append({
                "scenario": scenario_name,
                "year": yr,
                "check_id": k,
                "abs_error": float(abs(err)),
                "status": "PASS" if abs(err) < 1e-5 else "FAIL",
            })

        rows.append({
            "year": yr,
            "scenario": scenario_name,
            "gdp_nom_nsa_mln_ron": state["y_nom"],
            "gdp_nom_mln_eur": state["y_eur"],
            "gdp_real_yoy_pct": state["g_real"],
            "inflation_ro_pct": state["pi_ro"],
            "cons_priv_mln_ron": state["c_p"],
            "cons_gov_mln_ron": state["c_g"],
            "priv_inv_mln_ron": state["i_p"],
            "gov_inv_mln_ron": state["i_g"],
            "exports_mln_ron": state["x_ron"],
            "imports_mln_ron": state["m_ron"],
            "gov_rev_mln_ron": state["gov_rev"],
            "gov_exp_mln_ron": state["gov_exp"],
            "gov_bal_mln_ron": state["gov_bal"],
            "gov_interest_mln_ron": state["gov_int"],
            "gov_rev_pct_gdp": (state["gov_rev"] / state["y_nom"]) * 100.0,
            "gov_exp_pct_gdp": (state["gov_exp"] / state["y_nom"]) * 100.0,
            "gov_bal_pct_gdp": state["b_pct_gdp"],
            "gov_primary_bal_pct_gdp": state["pb_pct_gdp"],
            "gov_interest_pct_gdp": (state["gov_int"] / state["y_nom"]) * 100.0,
            "gov_inv_pct_gdp": (state["i_g"] / state["y_nom"]) * 100.0,
            "gov_debt_mln_ron": state["d_tot"],
            "gov_debt_pct_gdp": state["d_pct_gdp"],
            "gov_debt_fx_share_pct": state["alpha_fx"],
            "debt_change_pp": state["debt_change_pp"],
            "snowball_rg_pp": state["snowball_rg_pp"],
            "fx_reval_pp": state["fx_reval_pp"],
            "sfa_pct_gdp": state["sfa_pct_gdp"],
            "gfn_mln_ron": state["gfn_ron"],
            "gfn_pct_gdp": state["gfn_pct_gdp"],
            "bop_ca_mln_eur": state["bop_ca"],
            "bop_ca_pct_gdp": state["ca_pct_gdp"],
            "bop_ka_mln_eur": state["bop_ka"],
            "bop_ka_pct_gdp": state["ka_pct_gdp"],
            "bop_fa_ex_res_mln_eur": state["bop_fa_ex_res"],
            "d_reserves_mln_eur": state["d_res_eur"],
            "reserves_mln_eur": state["reserves_eur"],
            "ara_ratio_pct": state["ara_ratio_pct"],
            "res_months_imp": state["res_months_imp"],
            "robor_3m_pct": state["robor_3m"],
            "romgb_10y_pct": state["romgb_10y"],
            "sovereign_spread_bps": state["sov_spread_bps"],
            "eur_ron_avg": state["e_avg"],
            "eur_ron_eop": state["e_eop"],
            "m3_mln_ron": state["m3"],
            "nfa_mln_ron": state["nfa"],
            "dc_gov_mln_ron": state["dc_g"],
            "dc_priv_mln_ron": state["dc_priv"],
            "dc_priv_yoy_pct": state["dc_priv_yoy_pct"],
            "dc_g_share_m3_pct": state["dc_g_share_m3_pct"],
            "s_minus_i_priv_pct_gdp": (state["s_minus_i_priv"] / state["y_nom"]) * 100.0,
            "s_minus_i_gov_pct_gdp": (state["s_minus_i_gov"] / state["y_nom"]) * 100.0,
        })

        # Trecem starea curentă ca prev pentru anul următor
        prev = state

    proj_df = pd.DataFrame(rows).set_index("year")
    zc_df = pd.DataFrame(zc_rows)
    meta = {
        "scenario": scenario_name,
        "label": scen["label"],
        "all_converged": all(c["converged"] for c in conv_stats),
        "max_iterations": max(c["iterations"] for c in conv_stats),
        "convergence_per_year": conv_stats,
    }
    return proj_df, zc_df, meta


def load_fpp_inputs() -> tuple[dict[str, Any], dict[str, Any], pd.DataFrame]:
    """Încarcă configurația scenariilor, parametrii estimați și panoul istoric anual."""
    config = yaml.safe_load((CONFIG_DIR / "fpp_scenarios.yaml").read_text(encoding="utf-8"))
    params = json.loads((OUTPUT_DIR / "fpp_estimated_parameters.json").read_text(encoding="utf-8"))
    a_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)
    return config, params, a_df
