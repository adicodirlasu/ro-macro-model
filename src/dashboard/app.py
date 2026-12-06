"""Aplicație interactivă Streamlit pentru Modelul Macroeconomic RO-FPP / QPM (2026–2031)."""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.models.coupled_fpp_qpm import run_coupled_scenario  # noqa: E402
from src.models.fpp_engine import load_fpp_inputs  # noqa: E402
from src.models.qpm_engine import load_qpm_params  # noqa: E402
from src.reports.phase5_charts import (  # noqa: E402
    make_backtest_rmse_fig,
    make_external_rates_fig,
    make_fiscal_debt_fig,
    make_fpp_four_sectors_fig,
    make_irf_fig,
    make_macro_growth_inflation_fig,
    make_potential_gdp_fig,
    make_qpm_forecast_quarterly_fig,
    make_shock_decomp_fig,
    make_srdsf_fan_fig,
    make_srdsf_probs_fig,
)
from src.reports.phase5_data import (  # noqa: E402
    IRF_LABELS,
    PALETTE,
    PROCESSED_DIR,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
    extract_anchor,
    get_horizon_meta,
    load_phase5_bundle,
)


def run_custom_coupled_simulation(
    tax_hike_pp_yr: float = 0.45,
    exp_cut_pp_yr: float = 0.50,
    gov_inv_pct_gdp: float = 4.30,
    ea_shock_pp: float = 0.0,
    risk_premium_bps: float = -25.0,
    eu_grants_shock_pp: float = 0.0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Rulează complet bucla cuplată FPP ↔ QPM pe un pachet personalizat de politici."""
    from src.models.horizon import resolve_forecast_horizon

    fpp_config, fpp_params, a_df = load_fpp_inputs()
    qpm_params = load_qpm_params()
    hist_q_df = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)

    cfg = copy.deepcopy(fpp_config)
    horizon = resolve_forecast_horizon(a_df, int(cfg.get("horizon_years", 6)))
    net_effort = float(tax_hike_pp_yr) + float(exp_cut_pp_yr)
    template_key = "edp_adjustment" if net_effort >= 0.45 else "baseline"
    scen = cfg["scenarios"][template_key]

    for idx_h, yr in enumerate(horizon):
        if idx_h == 0:
            continue
        is_last = idx_h == len(horizon) - 1
        mult_end = 0.4 if is_last else 1.0
        scen.setdefault("tax_policy_pp", {})[yr] = float(tax_hike_pp_yr) * mult_end
        scen.setdefault("curr_exp_drift_pp", {})[yr] = -float(exp_cut_pp_yr) * mult_end
        scen.setdefault("gov_inv_pct_gdp", {})[yr] = float(gov_inv_pct_gdp)
        scen.setdefault("external_growth_shock_pp", {})[yr] = float(ea_shock_pp) if idx_h <= 3 else 0.0
        scen.setdefault("risk_premium_shock_bps", {})[yr] = float(risk_premium_bps)
        scen.setdefault("eu_grants_shock_pp", {})[yr] = float(eu_grants_shock_pp) if idx_h <= 3 else 0.0
    scen.pop("rolling_offsets", None)

    return run_coupled_scenario(template_key, cfg, fpp_params, qpm_params, a_df, hist_q_df)


def _make_custom_comparison_fig(bundle: dict[str, Any], custom_fpp: pd.DataFrame) -> go.Figure:
    """Suprapune simularea live personalizată peste Baseline și EDP."""
    summary = bundle["summary_df"]
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Creștere PIB real (%)", "Inflație IAPC (%)", "Sold SEC 2010 (% PIB)", "Datorie Publică (% PIB)"),
        vertical_spacing=0.16, horizontal_spacing=0.09,
    )
    for sc, col, dash in (("baseline", "#1E5B88", "dot"), ("edp_adjustment", "#2E7D32", "dash")):
        sub = summary[summary["scenario"] == sc].sort_values("year")
        lbl = SCENARIO_SHORT[sc]
        fig.add_trace(go.Scatter(x=sub["year"], y=sub["gdp_real_yoy_pct"], name=lbl, line=dict(color=col, dash=dash), legendgroup=sc), row=1, col=1)
        fig.add_trace(go.Scatter(x=sub["year"], y=sub["inflation_ro_pct"], name=lbl, line=dict(color=col, dash=dash), legendgroup=sc, showlegend=False), row=1, col=2)
        fig.add_trace(go.Scatter(x=sub["year"], y=sub["gov_bal_pct_gdp"], name=lbl, line=dict(color=col, dash=dash), legendgroup=sc, showlegend=False), row=2, col=1)
        fig.add_trace(go.Scatter(x=sub["year"], y=sub["gov_debt_pct_gdp"], name=lbl, line=dict(color=col, dash=dash), legendgroup=sc, showlegend=False), row=2, col=2)

    cdf = custom_fpp.sort_index()
    yrs = cdf.index.tolist()
    fig.add_trace(go.Scatter(x=yrs, y=cdf["gdp_real_yoy_pct"], name="Simulare Live Personalizată", line=dict(color=PALETTE["gold"], width=3.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=yrs, y=cdf["inflation_ro_pct"], name="Simulare Live", line=dict(color=PALETTE["gold"], width=3.5), showlegend=False), row=1, col=2)
    fig.add_trace(go.Scatter(x=yrs, y=cdf["gov_bal_pct_gdp"], name="Simulare Live", line=dict(color=PALETTE["gold"], width=3.5), showlegend=False), row=2, col=1)
    fig.add_trace(go.Scatter(x=yrs, y=cdf["gov_debt_pct_gdp"], name="Simulare Live", line=dict(color=PALETTE["gold"], width=3.5), showlegend=False), row=2, col=2)
    fig.add_hline(y=-3.0, line_dash="dash", line_color="#D97706", row=2, col=1)
    fig.add_hline(y=60.0, line_dash="dash", line_color="#D97706", row=2, col=2)
    fig.update_layout(height=540, template="plotly_white", title="Simulare Live FPP ↔ QPM vs. Scenariile de Referință")
    return fig


def main() -> None:
    """Punct de intrare Streamlit."""
    import streamlit as st

    st.set_page_config(
        page_title="RO-FPP/QPM — Model Macroeconomic România",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    @st.cache_data
    def _cached_bundle() -> dict[str, Any]:
        return load_phase5_bundle()

    bundle = _cached_bundle()
    hm = get_horizon_meta(bundle)
    anch_yr = hm["anchor_year"]
    h_start, h_mid, h_end = hm["h_start"], hm["h_mid"], hm["h_end"]
    a_anch = extract_anchor(bundle)
    sum_df = bundle["summary_df"].set_index(["scenario", "year"])

    st.title(f"Model Macroeconomic Integrat pentru România — RO-FPP / QPM ({h_start}–{h_end})")
    st.caption(f"Programare Financiară FMI (4 Sectoare + SRDSF Monte Carlo) cuplată bidirecțional cu QPM Trimestrial (BNR) | Audit: {hm['n_zc_pass']}/{hm['n_zc']} Zero-Checks PASS")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(f"PIB Real {h_mid} (EDP)", f"+{sum_df.loc[('edp_adjustment', h_mid), 'gdp_real_yoy_pct']:.2f}%", f"{anch_yr}: +{a_anch['gdp_real_yoy_pct']:.2f}%")
    c2.metric(f"Inflație {h_mid} (EDP)", f"{sum_df.loc[('edp_adjustment', h_mid), 'inflation_ro_pct']:.2f}%", f"vs Baseline {sum_df.loc[('baseline', h_mid), 'inflation_ro_pct']:.2f}%")
    c3.metric(f"Deficit SEC 2010 ({h_mid} EDP)", f"{sum_df.loc[('edp_adjustment', h_mid), 'gov_bal_pct_gdp']:.2f}%", f"{anch_yr}: {a_anch['gov_bal_pct_gdp']:.2f}%")
    c4.metric(f"Datorie Publică {h_end} (EDP)", f"{sum_df.loc[('edp_adjustment', h_end), 'gov_debt_pct_gdp']:.2f}%", f"vs Baseline {sum_df.loc[('baseline', h_end), 'gov_debt_pct_gdp']:.2f}%")
    c5.metric(f"Spread 10Y {h_mid} (EDP)", f"{sum_df.loc[('edp_adjustment', h_mid), 'sovereign_spread_bps']:.0f} bps", f"vs Baseline {sum_df.loc[('baseline', h_mid), 'sovereign_spread_bps']:.0f} bps")

    tabs = st.tabs([
        f"1. Scenarii Cuplate {h_start}–{h_end}",
        "2. SRDSF Fan Charts",
        "3. QPM & PIB Potențial",
        "4. IRF, Decompunere & Backtesting",
        "5. Parametri ECM & 4 Sectoare",
        "6. Simulator Live FPP ↔ QPM",
    ])

    with tabs[0]:
        st.plotly_chart(make_macro_growth_inflation_fig(bundle), use_container_width=True)
        st.plotly_chart(make_fiscal_debt_fig(bundle), use_container_width=True)
        st.plotly_chart(make_external_rates_fig(bundle), use_container_width=True)
        st.dataframe(bundle["summary_df"], use_container_width=True, hide_index=True)

    with tabs[1]:
        col_a, col_b = st.columns(2)
        with col_a:
            st.plotly_chart(make_srdsf_fan_fig(bundle, "baseline"), use_container_width=True)
        with col_b:
            st.plotly_chart(make_srdsf_fan_fig(bundle, "edp_adjustment"), use_container_width=True)
        st.plotly_chart(make_srdsf_probs_fig(bundle), use_container_width=True)
        st.dataframe(bundle["fan_df"], use_container_width=True, hide_index=True)

    with tabs[2]:
        st.plotly_chart(make_potential_gdp_fig(bundle), use_container_width=True)
        st.plotly_chart(make_qpm_forecast_quarterly_fig(bundle), use_container_width=True)

    with tabs[3]:
        shock = st.selectbox("Selectați șocul canonic QPM:", options=list(IRF_LABELS.keys()), format_func=lambda k: IRF_LABELS[k])
        st.plotly_chart(make_irf_fig(bundle, shock), use_container_width=True)
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            st.plotly_chart(make_shock_decomp_fig(bundle, "pi_4q"), use_container_width=True)
        with col_d2:
            st.plotly_chart(make_shock_decomp_fig(bundle, "y_hat"), use_container_width=True)
        st.plotly_chart(make_backtest_rmse_fig(bundle, "excl_2020"), use_container_width=True)
        st.dataframe(bundle["backtest_df"], use_container_width=True, hide_index=True)

    with tabs[4]:
        sc_fpp = st.selectbox("Scenariu 4 Sectoare FPP:", options=SCENARIO_ORDER, format_func=lambda k: SCENARIO_SHORT[k])
        st.plotly_chart(make_fpp_four_sectors_fig(bundle, sc_fpp), use_container_width=True)
        st.json(bundle["est_params"])

    with tabs[5]:
        st.subheader("Simulator Live cu Motorul Cuplat FPP ↔ QPM")
        with st.sidebar:
            st.header("Parametri Simulare Live")
            tax_pp = st.slider("Creștere venituri / colectare (pp PIB/an, 2027–2030)", -0.20, 1.00, 0.45, 0.05)
            exp_pp = st.slider("Raționalizare cheltuieli curente (pp PIB/an, 2027–2030)", -0.30, 1.00, 0.50, 0.05)
            inv_pct = st.slider("Investiții publice (% PIB)", 3.00, 6.00, 4.30, 0.10)
            ea_sh = st.slider("Șoc creștere Zona Euro (pp, 2027–2029)", -2.00, 1.00, 0.00, 0.10)
            risk_sh = st.slider("Șoc primă de risc suveran (bps)", -80.0, 200.0, -25.0, 5.0)
            grants_sh = st.slider("Șoc absorbție fonduri UE (pp PIB)", -1.50, 1.00, 0.00, 0.10)
            run_btn = st.button("Rulează Simulare Cuplată FPP ↔ QPM", type="primary")

        if run_btn:
            with st.spinner("Se execută bucla iterativă bidirecțională FPP ↔ QPM..."):
                cfpp, cqpm, czc, cmeta = run_custom_coupled_simulation(
                    tax_hike_pp_yr=tax_pp,
                    exp_cut_pp_yr=exp_pp,
                    gov_inv_pct_gdp=inv_pct,
                    ea_shock_pp=ea_sh,
                    risk_premium_bps=risk_sh,
                    eu_grants_shock_pp=grants_sh,
                )
            st.success(
                f"Convergență: {cmeta['outer_converged']} în {cmeta['outer_iterations']} iterații | "
                f"Eroare max: {cmeta['max_outer_diff']:.2e} | Zero-Checks PASS: {cmeta['all_zero_checks_pass']}"
            )
            st.plotly_chart(_make_custom_comparison_fig(bundle, cfpp), use_container_width=True)
            st.dataframe(cfpp.reset_index(), use_container_width=True, hide_index=True)
        else:
            st.info("Ajustați parametrii din panoul lateral și apăsați „Rulează Simulare Cuplată FPP ↔ QPM”.")


if __name__ == "__main__":
    main()
