"""Generatoare de figuri interactive Plotly partajate (bilingv RO / EN) între Dashboard, Streamlit și GitHub Pages."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.reports.phase5_data import (
    IRF_LABELS,
    IRF_LABELS_EN,
    PALETTE,
    SCENARIO_COLORS,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
    SCENARIO_SHORT_EN,
    get_horizon_meta,
)


def _sc_lbl(sc: str, lang: str) -> str:
    return SCENARIO_SHORT_EN.get(sc, sc) if lang == "en" else SCENARIO_SHORT.get(sc, sc)


def _base_layout(fig: go.Figure, title: str, height: int = 410) -> go.Figure:
    """Aplică tema vizuală instituțională FMI/BNR unei figuri Plotly."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=PALETTE["navy"])),
        height=height,
        template="plotly_white",
        hovermode="x unified",
        margin=dict(l=48, r=24, t=58, b=42),
        legend=dict(orientation="h", yanchor="bottom", y=-0.24, xanchor="center", x=0.5, font=dict(size=11)),
        font=dict(family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", size=12, color="#1E293B"),
    )
    return fig


def make_macro_growth_inflation_fig(bundle: dict[str, Any], lang: str = "ro") -> go.Figure:
    """PIB real și Inflație IAPC: istoric + scenarii cuplate pe orizontul rolling."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    anchor = hm["anchor_year"]
    hist_start = max(int(bundle["annual_hist_df"]["year"].min()), anchor - 3)
    hist = bundle["annual_hist_df"]
    hist = hist[(hist["year"] >= hist_start) & (hist["year"] <= anchor)]
    summary = bundle["summary_df"]

    sub_titles = (
        ("Real GDP Growth (% YoY)", "HICP Annual Average Inflation (%)")
        if en
        else ("Creștere PIB real (% anual)", "Inflație IAPC medie anuală (%)")
    )
    fig = make_subplots(rows=1, cols=2, subplot_titles=sub_titles, horizontal_spacing=0.09)
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["gdp_real_yoy_pct"],
            name=f"Historical ({hist_start}–{anchor})" if en else f"Istoric ({hist_start}–{anchor})",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5), marker=dict(size=7),
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["hicp_ro_all_yoy_pct"],
            name="Historical HICP" if en else "Istoric IAPC",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5), marker=dict(size=7),
            showlegend=False,
        ),
        row=1, col=2,
    )
    for sc in SCENARIO_ORDER:
        df_s = summary[summary["scenario"] == sc].sort_values("year")
        x_vals = [anchor] + df_s["year"].tolist()
        y_gdp = [float(hist.iloc[-1]["gdp_real_yoy_pct"])] + df_s["gdp_real_yoy_pct"].tolist()
        y_inf = [float(hist.iloc[-1]["hicp_ro_all_yoy_pct"])] + df_s["inflation_ro_pct"].tolist()
        col = SCENARIO_COLORS[sc]
        lbl = _sc_lbl(sc, lang)
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_gdp, name=lbl, mode="lines+markers",
                line=dict(color=col, width=2.5), marker=dict(size=6), legendgroup=sc,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_inf, name=lbl, mode="lines+markers",
                line=dict(color=col, width=2.5), marker=dict(size=6), legendgroup=sc, showlegend=False,
            ),
            row=1, col=2,
        )
    fig.add_hrect(
        y0=1.5, y1=3.5, row=1, col=2, fillcolor="rgba(46,125,50,0.08)", line_width=0,
        annotation_text="NBR Band (2.5% ± 1 pp)" if en else "Bandă BNR (2,5% ± 1 pp)",
        annotation_position="top right",
    )
    fig.add_hline(y=2.5, line_dash="dot", line_color="#2E7D32", row=1, col=2)
    fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", row=1, col=1)
    title = (
        f"Economic Growth & Disinflation: Historical vs. Coupled Projections ({hist_start}–{hm['h_end']})"
        if en
        else f"Creștere Economică și Dezinflație: Istoric & Proiecții Cuplate ({hist_start}–{hm['h_end']})"
    )
    return _base_layout(fig, title, height=410)


def make_fiscal_debt_fig(bundle: dict[str, Any], lang: str = "ro") -> go.Figure:
    """Deficit fiscal SEC 2010 și Datorie Publică (% PIB) comparativ între scenarii."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    anchor = hm["anchor_year"]
    hist_start = max(int(bundle["annual_hist_df"]["year"].min()), anchor - 3)
    hist = bundle["annual_hist_df"]
    hist = hist[(hist["year"] >= hist_start) & (hist["year"] <= anchor)]
    summary = bundle["summary_df"]

    sub_titles = (
        ("ESA 2010 Fiscal Balance (% GDP)", "Gross Public Debt (% GDP)")
        if en
        else ("Sold Bugetar SEC 2010 (% PIB)", "Datorie Publică Brută (% PIB)")
    )
    fig = make_subplots(rows=1, cols=2, subplot_titles=sub_titles, horizontal_spacing=0.09)
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["gov_bal_pct_gdp"],
            name=f"Historical ({hist_start}–{anchor})" if en else f"Istoric ({hist_start}–{anchor})",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5),
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["gov_debt_pct_gdp"],
            name="Historical Debt" if en else "Istoric Datorie",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5), showlegend=False,
        ),
        row=1, col=2,
    )
    for sc in SCENARIO_ORDER:
        df_s = summary[summary["scenario"] == sc].sort_values("year")
        x_vals = [anchor] + df_s["year"].tolist()
        y_bal = [float(hist.iloc[-1]["gov_bal_pct_gdp"])] + df_s["gov_bal_pct_gdp"].tolist()
        y_dbt = [float(hist.iloc[-1]["gov_debt_pct_gdp"])] + df_s["gov_debt_pct_gdp"].tolist()
        col = SCENARIO_COLORS[sc]
        lbl = _sc_lbl(sc, lang)
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_bal, name=lbl, mode="lines+markers",
                line=dict(color=col, width=2.5), legendgroup=sc,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_dbt, name=lbl, mode="lines+markers",
                line=dict(color=col, width=2.5), legendgroup=sc, showlegend=False,
            ),
            row=1, col=2,
        )
    fig.add_hline(y=-3.0, line_dash="dash", line_color="#D97706", row=1, col=1, annotation_text="EDP Threshold -3%" if en else "Prag EDP -3%")
    fig.add_hline(y=60.0, line_dash="dash", line_color="#D97706", row=1, col=2, annotation_text="Maastricht 60%")
    title = (
        f"Fiscal Trajectory & Public Debt Sustainability ({hist_start}–{hm['h_end']})"
        if en
        else f"Traiectoria Fiscală și Sustenabilitatea Datoriei Publice ({hist_start}–{hm['h_end']})"
    )
    return _base_layout(fig, title, height=410)


def make_external_rates_fig(bundle: dict[str, Any], lang: str = "ro") -> go.Figure:
    """Cont Curent, Curs EUR/RON și Randament Suveran ROMGB 10Y."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    summary = bundle["summary_df"]
    sub_titles = (
        ("Current Account (% GDP)", "Average EUR/RON Rate", "10Y ROMGB Yield (%)")
        if en
        else ("Cont Curent (% PIB)", "Curs mediu EUR/RON", "Randament ROMGB 10Y (%)")
    )
    fig = make_subplots(rows=1, cols=3, subplot_titles=sub_titles, horizontal_spacing=0.07)
    for sc in SCENARIO_ORDER:
        df_s = summary[summary["scenario"] == sc].sort_values("year")
        col = SCENARIO_COLORS[sc]
        lbl = _sc_lbl(sc, lang)
        fig.add_trace(
            go.Scatter(x=df_s["year"], y=df_s["bop_ca_pct_gdp"], name=lbl, mode="lines+markers", line=dict(color=col, width=2.4), legendgroup=sc),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(x=df_s["year"], y=df_s["eur_ron_avg"], name=lbl, mode="lines+markers", line=dict(color=col, width=2.4), legendgroup=sc, showlegend=False),
            row=1, col=2,
        )
        fig.add_trace(
            go.Scatter(x=df_s["year"], y=df_s["romgb_10y_pct"], name=lbl, mode="lines+markers", line=dict(color=col, width=2.4), legendgroup=sc, showlegend=False),
            row=1, col=3,
        )
    title = (
        f"External Balance, Exchange Rate & Sovereign Financing Cost ({hm['h_start']}–{hm['h_end']})"
        if en
        else f"Echilibru Extern, Curs de Schimb și Costul Finanțării Suverane ({hm['h_start']}–{hm['h_end']})"
    )
    return _base_layout(fig, title, height=390)


def make_srdsf_fan_fig(bundle: dict[str, Any], scenario: str, lang: str = "ro") -> go.Figure:
    """Fan Chart Monte Carlo SRDSF (1.000 extrageri) pentru un scenariu."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    anchor = hm["anchor_year"]
    fan = bundle["fan_df"]
    df_s = fan[fan["scenario"] == scenario].sort_values("year")
    hist = bundle["annual_hist_df"]
    d_anch = float(hist.set_index("year").loc[anchor, "gov_debt_pct_gdp"])

    years = [anchor] + df_s["year"].tolist()
    p10 = [d_anch] + df_s["p10"].tolist()
    p25 = [d_anch] + df_s["p25"].tolist()
    p50 = [d_anch] + df_s["p50"].tolist()
    p75 = [d_anch] + df_s["p75"].tolist()
    p90 = [d_anch] + df_s["p90"].tolist()
    det = [d_anch] + df_s["deterministic_debt_pct"].tolist()

    rgb_fill_outer = "rgba(30,91,136,0.16)" if scenario == "baseline" else "rgba(46,125,50,0.16)"
    rgb_fill_inner = "rgba(30,91,136,0.30)" if scenario == "baseline" else "rgba(46,125,50,0.30)"
    line_col = SCENARIO_COLORS[scenario]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=years, y=p90, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(
        go.Scatter(
            x=years, y=p10, mode="lines", line=dict(width=0), fill="tonexty",
            fillcolor=rgb_fill_outer, name="P10–P90 Band" if en else "Bandă P10–P90",
        )
    )
    fig.add_trace(go.Scatter(x=years, y=p75, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(
        go.Scatter(
            x=years, y=p25, mode="lines", line=dict(width=0), fill="tonexty",
            fillcolor=rgb_fill_inner, name="P25–P75 Band" if en else "Bandă P25–P75",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years, y=p50, mode="lines+markers", name="MC Median (P50)" if en else "Mediană MC (P50)",
            line=dict(color=line_col, width=3), marker=dict(size=7),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years, y=det, mode="lines+markers", name="Deterministic Path" if en else "Traiectorie Deterministică",
            line=dict(color=PALETTE["navy"], width=2, dash="dash"), marker=dict(size=5),
        )
    )
    fig.add_hline(y=60.0, line_dash="dash", line_color="#D97706", annotation_text="60% GDP Threshold" if en else "Prag 60% PIB")
    fig.add_hline(y=75.0, line_dash="dot", line_color="#C62828", annotation_text="75% GDP Stress" if en else "Prag stres 75% PIB")
    sc_lbl = _sc_lbl(scenario, lang)
    title = f"SRDSF Fan Chart — {sc_lbl} (1,000 MC draws, % GDP)" if en else f"SRDSF Fan Chart — {sc_lbl} (1.000 simulări MC, % PIB)"
    return _base_layout(fig, title, height=400)


def make_srdsf_probs_fig(bundle: dict[str, Any], lang: str = "ro") -> go.Figure:
    """Probabilități de depășire prag datorie și stabilizare din simularea SRDSF."""
    en = lang == "en"
    fan = bundle["fan_df"]
    sub_titles = (
        ("Probability Debt > 60% GDP (%)", "Probability of Debt Stabilization (%)")
        if en
        else ("Probabilitatea Datoriei > 60% PIB (%)", "Probabilitatea de Stabilizare a Datoriei (%)")
    )
    fig = make_subplots(rows=1, cols=2, subplot_titles=sub_titles, horizontal_spacing=0.10)
    for sc in ("baseline", "edp_adjustment"):
        df_s = fan[fan["scenario"] == sc].sort_values("year")
        lbl = _sc_lbl(sc, lang)
        fig.add_trace(go.Bar(x=df_s["year"], y=df_s["prob_above_60_pct"], name=lbl, marker_color=SCENARIO_COLORS[sc], legendgroup=sc), row=1, col=1)
        fig.add_trace(go.Bar(x=df_s["year"], y=df_s["prob_debt_stabilizing_pct"], name=lbl, marker_color=SCENARIO_COLORS[sc], legendgroup=sc, showlegend=False), row=1, col=2)
    hm = get_horizon_meta(bundle)
    fig.update_layout(barmode="group")
    title = (
        f"Probabilistic Debt Sustainability Metrics ({hm['h_start']}–{hm['h_end']})"
        if en
        else f"Metrici Probabilistice de Sustenabilitate Fiscală ({hm['h_start']}–{hm['h_end']})"
    )
    return _base_layout(fig, title, height=380)


def make_potential_gdp_fig(bundle: dict[str, Any], lang: str = "ro") -> go.Figure:
    """Output Gap (MVF vs. Cobb-Douglas) și Șomaj ILO vs. NAWRU."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    qh = bundle["qpm_hist_df"].copy()
    sub_titles = (
        ("Output Gap: Kalman MVF vs. Cobb–Douglas (%)", "ILO Unemployment vs. NAWRU (%)")
        if en
        else ("Output Gap: Filtru MVF vs. Cobb-Douglas (%)", "Șomaj ILO vs. NAWRU (%)")
    )
    fig = make_subplots(rows=1, cols=2, subplot_titles=sub_titles, horizontal_spacing=0.09)
    fig.add_trace(go.Scatter(x=qh["quarter"], y=qh["output_gap_mvf_pct"], name="Output Gap MVF", line=dict(color=PALETTE["blue"], width=2.4)), row=1, col=1)
    fig.add_trace(go.Scatter(x=qh["quarter"], y=qh["output_gap_cd_pct"], name="Output Gap Cobb-Douglas", line=dict(color=PALETTE["gold"], width=2, dash="dash")), row=1, col=1)
    fig.add_hline(y=0.0, line_dash="dot", line_color="#64748B", row=1, col=1)
    fig.add_trace(go.Scatter(x=qh["quarter"], y=qh["unemp_ilo_sa_pct"], name="ILO Unemployment (%)" if en else "Șomaj ILO (%)", line=dict(color=PALETTE["red"], width=2)), row=1, col=2)
    fig.add_trace(go.Scatter(x=qh["quarter"], y=qh["nawru_pct"], name="NAWRU (%)", line=dict(color=PALETTE["navy"], width=2.4, dash="dash")), row=1, col=2)
    fig.update_xaxes(nticks=10)
    title = (
        f"Potential GDP, Output Gap & NAWRU Estimation (2005Q1–{hm['last_hist_q']})"
        if en
        else f"Estimarea PIB Potențial, Output Gap și NAWRU (2005Q1–{hm['last_hist_q']})"
    )
    return _base_layout(fig, title, height=410)


def make_qpm_forecast_quarterly_fig(bundle: dict[str, Any], lang: str = "ro") -> go.Figure:
    """Prognoza trimestrială QPM cuplat pe orizontul rolling."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    sub_titles = (
        ("Output Gap y_hat (%)", "4Q Inflation pi_4q (%)", "NBR Policy Rate (%)", "EUR/RON Exchange Rate")
        if en
        else ("Output Gap y_hat (%)", "Inflație 4Q pi_4q (%)", "Dobândă Politică BNR (%)", "Curs EUR/RON")
    )
    fig = make_subplots(rows=2, cols=2, subplot_titles=sub_titles, vertical_spacing=0.16, horizontal_spacing=0.08)
    for sc in SCENARIO_ORDER:
        df_q = bundle["coupled_qpm"][sc]
        col = SCENARIO_COLORS[sc]
        lbl = _sc_lbl(sc, lang)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["y_hat"], name=lbl, line=dict(color=col, width=2.2), legendgroup=sc), row=1, col=1)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["pi_4q"], name=lbl, line=dict(color=col, width=2.2), legendgroup=sc, showlegend=False), row=1, col=2)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["i_bnr"], name=lbl, line=dict(color=col, width=2.2), legendgroup=sc, showlegend=False), row=2, col=1)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["eur_ron"], name=lbl, line=dict(color=col, width=2.2), legendgroup=sc, showlegend=False), row=2, col=2)
    fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", row=1, col=1)
    fig.add_hline(y=2.5, line_dash="dot", line_color="#2E7D32", row=1, col=2)
    fig.update_xaxes(nticks=8)
    title = (
        f"Coupled Quarterly QPM Dynamics ({hm['q_start']}–{hm['q_end']})"
        if en
        else f"Dinamica Trimestrială QPM Cuplată pe Orizontul {hm['q_start']}–{hm['q_end']}"
    )
    return _base_layout(fig, title, height=540)


def make_irf_fig(bundle: dict[str, Any], shock_name: str, lang: str = "ro") -> go.Figure:
    """Funcții de răspuns la impuls (16 trimestre) pentru un șoc canonic selectat."""
    en = lang == "en"
    df = bundle["irf_df"]
    g = df[df["shock"] == shock_name].sort_values("h")
    sub_titles = (
        ("Output Gap Deviation (pp)", "4Q Inflation Deviation (pp)", "Interest Rates: NBR, ROBOR 3M, IRCC (pp)", "EUR/RON Deviation (%)")
        if en
        else ("Deviație Output Gap (pp)", "Deviație Inflație 4Q (pp)", "Rate Dobândă: BNR, ROBOR 3M, IRCC (pp)", "Deviație Curs EUR/RON (%)")
    )
    fig = make_subplots(rows=2, cols=2, subplot_titles=sub_titles, vertical_spacing=0.17, horizontal_spacing=0.09)
    fig.add_trace(go.Scatter(x=g["h"], y=g["y_hat"], name="Output Gap", mode="lines+markers", line=dict(color=PALETTE["blue"], width=2.4)), row=1, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["pi_4q"], name="4Q Inflation" if en else "Inflație 4Q", mode="lines+markers", line=dict(color=PALETTE["red"], width=2.4)), row=1, col=2)
    fig.add_trace(go.Scatter(x=g["h"], y=g["i_bnr"], name="NBR Policy Rate" if en else "Rată BNR", mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.4)), row=2, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["i_robor"], name="ROBOR 3M", mode="lines", line=dict(color=PALETTE["blue"], width=2, dash="dash")), row=2, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["i_ircc"], name="IRCC (T-2)", mode="lines", line=dict(color=PALETTE["gold"], width=2.4, dash="dot")), row=2, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["e_pct"], name="EUR/RON (%)" if en else "Curs EUR/RON (%)", mode="lines+markers", line=dict(color=PALETTE["green"], width=2.4)), row=2, col=2)
    for r in (1, 2):
        for c in (1, 2):
            fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", row=r, col=c)
    label = IRF_LABELS_EN.get(shock_name, shock_name) if en else IRF_LABELS.get(shock_name, shock_name)
    prefix = "Impulse Response Functions (16 Quarters)" if en else "Funcții de Răspuns la Impuls (IRF 16 Trimestre)"
    return _base_layout(fig, f"{prefix}: {label}", height=490)


def make_shock_decomp_fig(bundle: dict[str, Any], variable: str = "pi_4q", lang: str = "ro") -> go.Figure:
    """Decompunerea istorică a șocurilor structurale."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    d = bundle["decomp_df"]
    prefix = "pi_4q" if variable == "pi_4q" else "y_hat"
    obs_col = f"{prefix}_obs"
    components = [
        (f"{prefix}_initial_and_exog", "Initial Cond. & Exogenous" if en else "Condiții inițiale & Exogene", "#94A3B8"),
        (f"{prefix}_demand_shocks", "Demand & Fiscal Shocks" if en else "Șocuri Cerere & Fiscal", "#1E5B88"),
        (f"{prefix}_core_inflation_shocks", "Cost / Core Shocks" if en else "Șocuri Cost / Core", "#F59E0B"),
        (f"{prefix}_supply_food_energy_shocks", "Energy & Food Supply Shocks" if en else "Șocuri Energie & Alimente", "#C62828"),
        (f"{prefix}_monetary_policy_shocks", "Monetary Policy Shocks" if en else "Politică Monetară BNR", "#2E7D32"),
        (f"{prefix}_fx_risk_shocks", "FX & Sovereign Risk Shocks" if en else "Curs Valutar & Primă Risc", "#7C3AED"),
    ]
    fig = go.Figure()
    for col_name, lbl, color in components:
        fig.add_trace(go.Bar(x=d["quarter"], y=d[col_name], name=lbl, marker_color=color))
    obs_name = (
        ("Observed (de-meaned)" if prefix == "pi_4q" else "Observed Output Gap")
        if en
        else ("Serie Observată (de-meaned)" if prefix == "pi_4q" else "Output Gap Observat")
    )
    fig.add_trace(
        go.Scatter(x=d["quarter"], y=d[obs_col], name=obs_name, mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.4), marker=dict(size=4))
    )
    fig.update_layout(barmode="relative")
    fig.update_xaxes(nticks=11)
    span = f"{hm['decomp_start']}–{hm['decomp_end']}"
    if en:
        title_lbl = f"Historical Shock Decomposition: 4Q Inflation (pp vs. 2.5%, {span})" if prefix == "pi_4q" else f"Historical Shock Decomposition: Output Gap (%, {span})"
    else:
        title_lbl = f"Decompunerea Istorică a Inflației 4Q (pp vs. ținta 2,5%, {span})" if prefix == "pi_4q" else f"Decompunerea Istorică a Output Gap (%, {span})"
    return _base_layout(fig, title_lbl, height=420)


def make_backtest_rmse_fig(bundle: dict[str, Any], sample: str = "excl_2020", lang: str = "ro") -> go.Figure:
    """Comparativ RMSE Backtesting Out-of-Sample (QPM vs. RW vs. AR1)."""
    en = lang == "en"
    bt = bundle["backtest_df"]
    df_s = bt[bt["sample"] == sample].copy()
    sub_titles = (
        ("Output Gap (y_hat)", "4Q Inflation (pi_4q)", "ROBOR 3M (i_robor)")
        if en
        else ("Output Gap (y_hat)", "Inflație 4Q (pi_4q)", "ROBOR 3M (i_robor)")
    )
    fig = make_subplots(rows=1, cols=3, subplot_titles=sub_titles, horizontal_spacing=0.08)
    for col_idx, var in enumerate(("y_hat", "pi_4q", "i_robor"), start=1):
        sub = df_s[df_s["variable"] == var].sort_values("horizon_q")
        hx = [f"{h}Q" if en else f"{h}T" for h in sub["horizon_q"]]
        show = col_idx == 1
        fig.add_trace(go.Bar(x=hx, y=sub["rmse_qpm"], name="QPM", marker_color=PALETTE["blue"], showlegend=show, legendgroup="qpm"), row=1, col=col_idx)
        fig.add_trace(go.Bar(x=hx, y=sub["rmse_rw"], name="Random Walk", marker_color="#94A3B8", showlegend=show, legendgroup="rw"), row=1, col=col_idx)
        fig.add_trace(go.Bar(x=hx, y=sub["rmse_ar1"], name="AR(1)", marker_color=PALETTE["gold"], showlegend=show, legendgroup="ar1"), row=1, col=col_idx)
    fig.update_layout(barmode="group")
    hm = get_horizon_meta(bundle)
    bt_end_yr = hm["anchor_year"] - 1
    if en:
        lbl_s = "Excluding 2020 COVID Shock" if sample == "excl_2020" else f"All Forecast Origins (2017–{bt_end_yr})"
        title = f"Out-of-Sample RMSE Backtest ({lbl_s})"
    else:
        lbl_s = "Excluzând șocul COVID 2020" if sample == "excl_2020" else f"Toate originile (2017–{bt_end_yr})"
        title = f"Validare Out-of-Sample RMSE ({lbl_s})"
    return _base_layout(fig, title, height=370)


def make_fpp_four_sectors_fig(bundle: dict[str, Any], scenario: str = "baseline", lang: str = "ro") -> go.Figure:
    """Vizualizarea integrată a celor 4 sectoare FPP pentru scenariul selectat."""
    en = lang == "en"
    hm = get_horizon_meta(bundle)
    df = bundle["coupled_fpp"][scenario].sort_values("year")
    sub_titles = (
        (
            "Real Sector: Nominal GDP & Absorption (bn RON)",
            "Fiscal Sector: Revenue, Expenditure & Interest (% GDP)",
            "External Sector: Current Account & EU Capital Grants (% GDP)",
            "Monetary Sector: M3, Gov. Credit & Private Credit (bn RON)",
        )
        if en
        else (
            "Sector Real: PIB Nominal & Absorbție (mld. RON)",
            "Sector Fiscal: Venituri, Cheltuieli & Dobânzi (% PIB)",
            "Sector Extern: Cont Curent, Fonduri UE & Rezerve",
            "Sector Monetar: M3, Credit Guvernamental & Credit Privat (mld. RON)",
        )
    )
    fig = make_subplots(rows=2, cols=2, subplot_titles=sub_titles, vertical_spacing=0.18, horizontal_spacing=0.09)
    fig.add_trace(go.Bar(x=df["year"], y=df["cons_priv_mln_ron"] / 1000, name="Private Consumption" if en else "Consum Privat", marker_color="#1E5B88"), row=1, col=1)
    fig.add_trace(go.Bar(x=df["year"], y=(df["priv_inv_mln_ron"] + df["gov_inv_mln_ron"]) / 1000, name="Total Investment (GFCF)" if en else "Investiții Totale (FBCF)", marker_color="#C59B27"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["year"], y=df["gdp_nom_nsa_mln_ron"] / 1000, name="Nominal GDP" if en else "PIB Nominal", line=dict(color=PALETTE["navy"], width=2.6)), row=1, col=1)

    fig.add_trace(go.Scatter(x=df["year"], y=df["gov_rev_pct_gdp"], name="Revenue (% GDP)" if en else "Venituri (% PIB)", line=dict(color=PALETTE["green"], width=2.4)), row=1, col=2)
    fig.add_trace(go.Scatter(x=df["year"], y=df["gov_exp_pct_gdp"], name="Expenditure (% GDP)" if en else "Cheltuieli (% PIB)", line=dict(color=PALETTE["red"], width=2.4)), row=1, col=2)
    fig.add_trace(go.Bar(x=df["year"], y=df["gov_interest_pct_gdp"], name="Interest (% GDP)" if en else "Dobânzi (% PIB)", marker_color="rgba(197,155,39,0.55)"), row=1, col=2)

    fig.add_trace(go.Bar(x=df["year"], y=df["bop_ca_pct_gdp"], name="Current Account (% GDP)" if en else "Cont Curent (% PIB)", marker_color=PALETTE["red"]), row=2, col=1)
    fig.add_trace(go.Bar(x=df["year"], y=df["bop_ka_pct_gdp"], name="Capital Account / EU (% GDP)" if en else "Cont Capital / UE (% PIB)", marker_color=PALETTE["green"]), row=2, col=1)

    fig.add_trace(go.Bar(x=df["year"], y=df["dc_priv_mln_ron"] / 1000, name="Private Credit" if en else "Credit Privat", marker_color=PALETTE["blue"]), row=2, col=2)
    fig.add_trace(go.Bar(x=df["year"], y=df["dc_gov_mln_ron"] / 1000, name="Net Gov. Credit" if en else "Credit Net Guvern", marker_color="#DC2626"), row=2, col=2)
    fig.add_trace(go.Scatter(x=df["year"], y=df["m3_mln_ron"] / 1000, name="Broad Money M3" if en else "Masa Monetară M3", line=dict(color=PALETTE["navy"], width=2.4)), row=2, col=2)

    sc_lbl = _sc_lbl(scenario, lang)
    title = (
        f"4-Sector FPP Accounting Consistency — {sc_lbl} ({hm['h_start']}–{hm['h_end']})"
        if en
        else f"Consistența Contabilă pe 4 Sectoare FPP — {sc_lbl} ({hm['h_start']}–{hm['h_end']})"
    )
    return _base_layout(fig, title, height=560)
