"""Generatoare de figuri interactive Plotly partajate între Dashboard-ul HTML și aplicația Streamlit."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.reports.phase5_data import (
    IRF_LABELS,
    PALETTE,
    SCENARIO_COLORS,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
)


def _base_layout(fig: go.Figure, title: str, height: int = 410) -> go.Figure:
    """Aplică tema vizuală instituțională FMI/BNR unei figuri Plotly."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=PALETTE["navy"])),
        height=height,
        template="plotly_white",
        hovermode="x unified",
        margin=dict(l=48, r=24, t=54, b=42),
        legend=dict(orientation="h", yanchor="bottom", y=-0.24, xanchor="center", x=0.5, font=dict(size=11)),
        font=dict(family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", size=12, color="#1E293B"),
    )
    return fig


def make_macro_growth_inflation_fig(bundle: dict[str, Any]) -> go.Figure:
    """PIB real și Inflație IAPC: istoric 2022–2025 + scenarii cuplate 2026–2031."""
    hist = bundle["annual_hist_df"]
    hist = hist[(hist["year"] >= 2022) & (hist["year"] <= 2025)]
    summary = bundle["summary_df"]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Creștere PIB real (% anual)", "Inflație IAPC medie anuală (%)"),
        horizontal_spacing=0.09,
    )
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["gdp_real_yoy_pct"], name="Istoric (2022–2025)",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5), marker=dict(size=7),
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["hicp_ro_all_yoy_pct"], name="Istoric IAPC",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5), marker=dict(size=7),
            showlegend=False,
        ),
        row=1, col=2,
    )
    for sc in SCENARIO_ORDER:
        df_s = summary[summary["scenario"] == sc].sort_values("year")
        x_vals = [2025] + df_s["year"].tolist()
        y_gdp = [float(hist.iloc[-1]["gdp_real_yoy_pct"])] + df_s["gdp_real_yoy_pct"].tolist()
        y_inf = [float(hist.iloc[-1]["hicp_ro_all_yoy_pct"])] + df_s["inflation_ro_pct"].tolist()
        col = SCENARIO_COLORS[sc]
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_gdp, name=SCENARIO_SHORT[sc], mode="lines+markers",
                line=dict(color=col, width=2.5), marker=dict(size=6), legendgroup=sc,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_inf, name=SCENARIO_SHORT[sc], mode="lines+markers",
                line=dict(color=col, width=2.5), marker=dict(size=6), legendgroup=sc, showlegend=False,
            ),
            row=1, col=2,
        )
    fig.add_hrect(
        y0=1.5, y1=3.5, row=1, col=2, fillcolor="rgba(46,125,50,0.08)", line_width=0,
        annotation_text="Bandă BNR (2,5% ± 1 pp)", annotation_position="top right",
    )
    fig.add_hline(y=2.5, line_dash="dot", line_color="#2E7D32", row=1, col=2)
    fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", row=1, col=1)
    return _base_layout(fig, "Creștere Economică și Dezinflație: Istoric & Proiecții Cuplate (2022–2031)", height=410)


def make_fiscal_debt_fig(bundle: dict[str, Any]) -> go.Figure:
    """Deficit fiscal SEC 2010 și Datorie Publică (% PIB) comparativ între scenarii."""
    hist = bundle["annual_hist_df"]
    hist = hist[(hist["year"] >= 2022) & (hist["year"] <= 2025)]
    summary = bundle["summary_df"]

    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("Sold Bugetar SEC 2010 (% PIB)", "Datorie Publică Brută (% PIB)"),
        horizontal_spacing=0.09,
    )
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["gov_bal_pct_gdp"], name="Istoric (2022–2025)",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5),
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=hist["year"], y=hist["gov_debt_pct_gdp"], name="Istoric Datorie",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.5), showlegend=False,
        ),
        row=1, col=2,
    )
    for sc in SCENARIO_ORDER:
        df_s = summary[summary["scenario"] == sc].sort_values("year")
        x_vals = [2025] + df_s["year"].tolist()
        y_bal = [float(hist.iloc[-1]["gov_bal_pct_gdp"])] + df_s["gov_bal_pct_gdp"].tolist()
        y_dbt = [float(hist.iloc[-1]["gov_debt_pct_gdp"])] + df_s["gov_debt_pct_gdp"].tolist()
        col = SCENARIO_COLORS[sc]
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_bal, name=SCENARIO_SHORT[sc], mode="lines+markers",
                line=dict(color=col, width=2.5), legendgroup=sc,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x_vals, y=y_dbt, name=SCENARIO_SHORT[sc], mode="lines+markers",
                line=dict(color=col, width=2.5), legendgroup=sc, showlegend=False,
            ),
            row=1, col=2,
        )
    fig.add_hline(y=-3.0, line_dash="dash", line_color="#D97706", row=1, col=1, annotation_text="Prag EDP -3%")
    fig.add_hline(y=60.0, line_dash="dash", line_color="#D97706", row=1, col=2, annotation_text="Maastricht 60%")
    return _base_layout(fig, "Traiectoria Fiscală și Sustenabilitatea Datoriei Publice (2022–2031)", height=410)


def make_external_rates_fig(bundle: dict[str, Any]) -> go.Figure:
    """Cont Curent, Curs EUR/RON și Randament Suveran ROMGB 10Y."""
    summary = bundle["summary_df"]
    fig = make_subplots(
        rows=1, cols=3,
        subplot_titles=("Cont Curent (% PIB)", "Curs mediu EUR/RON", "Randament ROMGB 10Y (%)"),
        horizontal_spacing=0.07,
    )
    for sc in SCENARIO_ORDER:
        df_s = summary[summary["scenario"] == sc].sort_values("year")
        col = SCENARIO_COLORS[sc]
        fig.add_trace(
            go.Scatter(
                x=df_s["year"], y=df_s["bop_ca_pct_gdp"], name=SCENARIO_SHORT[sc],
                mode="lines+markers", line=dict(color=col, width=2.4), legendgroup=sc,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=df_s["year"], y=df_s["eur_ron_avg"], name=SCENARIO_SHORT[sc],
                mode="lines+markers", line=dict(color=col, width=2.4), legendgroup=sc, showlegend=False,
            ),
            row=1, col=2,
        )
        fig.add_trace(
            go.Scatter(
                x=df_s["year"], y=df_s["romgb_10y_pct"], name=SCENARIO_SHORT[sc],
                mode="lines+markers", line=dict(color=col, width=2.4), legendgroup=sc, showlegend=False,
            ),
            row=1, col=3,
        )
    return _base_layout(fig, "Echilibru Extern, Curs de Schimb și Costul Finanțării Suverane (2026–2031)", height=390)


def make_srdsf_fan_fig(bundle: dict[str, Any], scenario: str) -> go.Figure:
    """Fan Chart Monte Carlo SRDSF (1.000 extrageri) pentru un scenariu."""
    fan = bundle["fan_df"]
    df_s = fan[fan["scenario"] == scenario].sort_values("year")
    hist = bundle["annual_hist_df"]
    d25 = float(hist.set_index("year").loc[2025, "gov_debt_pct_gdp"])

    years = [2025] + df_s["year"].tolist()
    p10 = [d25] + df_s["p10"].tolist()
    p25 = [d25] + df_s["p25"].tolist()
    p50 = [d25] + df_s["p50"].tolist()
    p75 = [d25] + df_s["p75"].tolist()
    p90 = [d25] + df_s["p90"].tolist()
    det = [d25] + df_s["deterministic_debt_pct"].tolist()

    rgb_fill_outer = "rgba(30,91,136,0.16)" if scenario == "baseline" else "rgba(46,125,50,0.16)"
    rgb_fill_inner = "rgba(30,91,136,0.30)" if scenario == "baseline" else "rgba(46,125,50,0.30)"
    line_col = SCENARIO_COLORS[scenario]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=years, y=p90, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(
        go.Scatter(
            x=years, y=p10, mode="lines", line=dict(width=0), fill="tonexty",
            fillcolor=rgb_fill_outer, name="Bandă P10–P90",
        )
    )
    fig.add_trace(go.Scatter(x=years, y=p75, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(
        go.Scatter(
            x=years, y=p25, mode="lines", line=dict(width=0), fill="tonexty",
            fillcolor=rgb_fill_inner, name="Bandă P25–P75",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years, y=p50, mode="lines+markers", name="Mediană MC (P50)",
            line=dict(color=line_col, width=3), marker=dict(size=7),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years, y=det, mode="lines+markers", name="Traiectorie Deterministică",
            line=dict(color=PALETTE["navy"], width=2, dash="dash"), marker=dict(size=5),
        )
    )
    fig.add_hline(y=60.0, line_dash="dash", line_color="#D97706", annotation_text="Prag 60% PIB")
    fig.add_hline(y=75.0, line_dash="dot", line_color="#C62828", annotation_text="Prag stres 75% PIB")
    return _base_layout(fig, f"SRDSF Fan Chart — {SCENARIO_SHORT[scenario]} (1.000 simulări MC, % PIB)", height=400)


def make_srdsf_probs_fig(bundle: dict[str, Any]) -> go.Figure:
    """Probabilități de depășire prag datorie și stabilizare din simularea SRDSF."""
    fan = bundle["fan_df"]
    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("Probabilitatea Datoriei > 60% PIB (%)", "Probabilitatea de Stabilizare a Datoriei (%)"),
        horizontal_spacing=0.10,
    )
    for sc in ("baseline", "edp_adjustment"):
        df_s = fan[fan["scenario"] == sc].sort_values("year")
        fig.add_trace(
            go.Bar(
                x=df_s["year"], y=df_s["prob_above_60_pct"], name=SCENARIO_SHORT[sc],
                marker_color=SCENARIO_COLORS[sc], legendgroup=sc,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Bar(
                x=df_s["year"], y=df_s["prob_debt_stabilizing_pct"], name=SCENARIO_SHORT[sc],
                marker_color=SCENARIO_COLORS[sc], legendgroup=sc, showlegend=False,
            ),
            row=1, col=2,
        )
    fig.update_layout(barmode="group")
    return _base_layout(fig, "Metrici Probabilistice de Sustenabilitate Fiscală (2026–2031)", height=380)


def make_potential_gdp_fig(bundle: dict[str, Any]) -> go.Figure:
    """Output Gap (MVF vs. Cobb-Douglas), Șomaj ILO vs. NAWRU și contribuții PIB potențial."""
    qh = bundle["qpm_hist_df"].copy()
    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("Output Gap: Filtru MVF vs. Cobb-Douglas (%)", "Șomaj ILO vs. NAWRU (%) & Contribuții Potențial (pp)"),
        horizontal_spacing=0.09,
    )
    fig.add_trace(
        go.Scatter(x=qh["quarter"], y=qh["output_gap_mvf_pct"], name="Output Gap MVF", line=dict(color=PALETTE["blue"], width=2.4)),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(x=qh["quarter"], y=qh["output_gap_cd_pct"], name="Output Gap Cobb-Douglas", line=dict(color=PALETTE["gold"], width=2, dash="dash")),
        row=1, col=1,
    )
    fig.add_hline(y=0.0, line_dash="dot", line_color="#64748B", row=1, col=1)

    fig.add_trace(
        go.Scatter(x=qh["quarter"], y=qh["unemp_ilo_sa_pct"], name="Șomaj ILO (%)", line=dict(color=PALETTE["red"], width=2)),
        row=1, col=2,
    )
    fig.add_trace(
        go.Scatter(x=qh["quarter"], y=qh["nawru_pct"], name="NAWRU (%)", line=dict(color=PALETTE["navy"], width=2.4, dash="dash")),
        row=1, col=2,
    )
    fig.update_xaxes(nticks=10)
    return _base_layout(fig, "Estimarea PIB Potențial, Output Gap și NAWRU (2005Q1–2026Q2)", height=410)


def make_qpm_forecast_quarterly_fig(bundle: dict[str, Any]) -> go.Figure:
    """Prognoza trimestrială QPM cuplat (2026Q1–2031Q4)."""
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Output Gap y_hat (%)", "Inflație 4Q pi_4q (%)", "Dobândă Politică BNR & ROBOR 3M (%)", "Curs EUR/RON"),
        vertical_spacing=0.16, horizontal_spacing=0.08,
    )
    for sc in SCENARIO_ORDER:
        df_q = bundle["coupled_qpm"][sc]
        col = SCENARIO_COLORS[sc]
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["y_hat"], name=SCENARIO_SHORT[sc], line=dict(color=col, width=2.2), legendgroup=sc), row=1, col=1)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["pi_4q"], name=SCENARIO_SHORT[sc], line=dict(color=col, width=2.2), legendgroup=sc, showlegend=False), row=1, col=2)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["i_bnr"], name=SCENARIO_SHORT[sc], line=dict(color=col, width=2.2), legendgroup=sc, showlegend=False), row=2, col=1)
        fig.add_trace(go.Scatter(x=df_q["quarter"], y=df_q["eur_ron"], name=SCENARIO_SHORT[sc], line=dict(color=col, width=2.2), legendgroup=sc, showlegend=False), row=2, col=2)
    fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", row=1, col=1)
    fig.add_hline(y=2.5, line_dash="dot", line_color="#2E7D32", row=1, col=2)
    fig.update_xaxes(nticks=8)
    return _base_layout(fig, "Dinamica Trimestrială QPM Cuplată pe Orizontul 2026Q1–2031Q4", height=540)


def make_irf_fig(bundle: dict[str, Any], shock_name: str) -> go.Figure:
    """Funcții de răspuns la impuls (16 trimestre) pentru un șoc canonic selectat."""
    df = bundle["irf_df"]
    g = df[df["shock"] == shock_name].sort_values("h")
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Deviație Output Gap (pp)", "Deviație Inflație 4Q (pp)", "Rate Dobândă: BNR, ROBOR 3M, IRCC (pp)", "Deviație Curs EUR/RON (%)"),
        vertical_spacing=0.17, horizontal_spacing=0.09,
    )
    fig.add_trace(go.Scatter(x=g["h"], y=g["y_hat"], name="Output Gap", mode="lines+markers", line=dict(color=PALETTE["blue"], width=2.4)), row=1, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["pi_4q"], name="Inflație 4Q", mode="lines+markers", line=dict(color=PALETTE["red"], width=2.4)), row=1, col=2)
    fig.add_trace(go.Scatter(x=g["h"], y=g["i_bnr"], name="Rată BNR", mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.4)), row=2, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["i_robor"], name="ROBOR 3M", mode="lines", line=dict(color=PALETTE["blue"], width=2, dash="dash")), row=2, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["i_ircc"], name="IRCC (T-2)", mode="lines", line=dict(color=PALETTE["gold"], width=2.4, dash="dot")), row=2, col=1)
    fig.add_trace(go.Scatter(x=g["h"], y=g["e_pct"], name="Curs EUR/RON (%)", mode="lines+markers", line=dict(color=PALETTE["green"], width=2.4)), row=2, col=2)
    for r in (1, 2):
        for c in (1, 2):
            fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", row=r, col=c)
    label = IRF_LABELS.get(shock_name, shock_name)
    return _base_layout(fig, f"Funcții de Răspuns la Impuls (IRF 16 Trimestre): {label}", height=490)


def make_shock_decomp_fig(bundle: dict[str, Any], variable: str = "pi_4q") -> go.Figure:
    """Decompunerea istorică a șocurilor structurale (2015Q1–2025Q4)."""
    d = bundle["decomp_df"]
    prefix = "pi_4q" if variable == "pi_4q" else "y_hat"
    obs_col = f"{prefix}_obs"
    components = [
        (f"{prefix}_initial_and_exog", "Condiții inițiale & Exogene", "#94A3B8"),
        (f"{prefix}_demand_shocks", "Șocuri Cerere & Fiscal", "#1E5B88"),
        (f"{prefix}_core_inflation_shocks", "Șocuri Cost / Core", "#F59E0B"),
        (f"{prefix}_supply_food_energy_shocks", "Șocuri Energie & Alimente", "#C62828"),
        (f"{prefix}_monetary_policy_shocks", "Politică Monetară BNR", "#2E7D32"),
        (f"{prefix}_fx_risk_shocks", "Curs Valutar & Primă Risc", "#7C3AED"),
    ]
    fig = go.Figure()
    for col_name, lbl, color in components:
        fig.add_trace(go.Bar(x=d["quarter"], y=d[col_name], name=lbl, marker_color=color))
    fig.add_trace(
        go.Scatter(
            x=d["quarter"], y=d[obs_col], name="Serie Observată (de-meaned)" if prefix == "pi_4q" else "Output Gap Observat",
            mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.4), marker=dict(size=4),
        )
    )
    fig.update_layout(barmode="relative")
    fig.update_xaxes(nticks=11)
    title_lbl = "Decompunerea Istorică a Inflației 4Q (pp vs. ținta 2,5%, 2015Q1–2025Q4)" if prefix == "pi_4q" else "Decompunerea Istorică a Output Gap (%, 2015Q1–2025Q4)"
    return _base_layout(fig, title_lbl, height=420)


def make_backtest_rmse_fig(bundle: dict[str, Any], sample: str = "excl_2020") -> go.Figure:
    """Comparativ RMSE Backtesting Out-of-Sample (QPM vs. RW vs. AR1)."""
    bt = bundle["backtest_df"]
    df_s = bt[bt["sample"] == sample].copy()
    fig = make_subplots(
        rows=1, cols=3,
        subplot_titles=("Output Gap (y_hat)", "Inflație 4Q (pi_4q)", "ROBOR 3M (i_robor)"),
        horizontal_spacing=0.08,
    )
    for col_idx, var in enumerate(("y_hat", "pi_4q", "i_robor"), start=1):
        sub = df_s[df_s["variable"] == var].sort_values("horizon_q")
        hx = [f"{h}T" for h in sub["horizon_q"]]
        show = col_idx == 1
        fig.add_trace(go.Bar(x=hx, y=sub["rmse_qpm"], name="QPM", marker_color=PALETTE["blue"], showlegend=show, legendgroup="qpm"), row=1, col=col_idx)
        fig.add_trace(go.Bar(x=hx, y=sub["rmse_rw"], name="Random Walk", marker_color="#94A3B8", showlegend=show, legendgroup="rw"), row=1, col=col_idx)
        fig.add_trace(go.Bar(x=hx, y=sub["rmse_ar1"], name="AR(1)", marker_color=PALETTE["gold"], showlegend=show, legendgroup="ar1"), row=1, col=col_idx)
    fig.update_layout(barmode="group")
    lbl_s = "Excluzând șocul COVID 2020" if sample == "excl_2020" else "Toate originile (2017–2024)"
    return _base_layout(fig, f"Validare Out-of-Sample RMSE ({lbl_s})", height=370)


def make_fpp_four_sectors_fig(bundle: dict[str, Any], scenario: str = "baseline") -> go.Figure:
    """Vizualizarea integrată a celor 4 sectoare FPP pentru scenariul selectat."""
    df = bundle["coupled_fpp"][scenario].sort_values("year")
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=(
            "Sector Real: PIB Nominal & Absorbtie (mld. RON)",
            "Sector Fiscal: Venituri, Cheltuieli & Dobânzi (% PIB)",
            "Sector Extern: Cont Curent, Fonduri UE & Rezerve",
            "Sector Monetar: M3, Credit Guvernamental & Credit Privat (mld. RON)",
        ),
        vertical_spacing=0.18, horizontal_spacing=0.09,
    )
    fig.add_trace(go.Bar(x=df["year"], y=df["cons_priv_mln_ron"] / 1000, name="Consum Privat", marker_color="#1E5B88"), row=1, col=1)
    fig.add_trace(go.Bar(x=df["year"], y=(df["priv_inv_mln_ron"] + df["gov_inv_mln_ron"]) / 1000, name="Investiții Totale (FBCF)", marker_color="#C59B27"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["year"], y=df["gdp_nom_nsa_mln_ron"] / 1000, name="PIB Nominal", line=dict(color=PALETTE["navy"], width=2.6)), row=1, col=1)

    fig.add_trace(go.Scatter(x=df["year"], y=df["gov_rev_pct_gdp"], name="Venituri (% PIB)", line=dict(color=PALETTE["green"], width=2.4)), row=1, col=2)
    fig.add_trace(go.Scatter(x=df["year"], y=df["gov_exp_pct_gdp"], name="Cheltuieli (% PIB)", line=dict(color=PALETTE["red"], width=2.4)), row=1, col=2)
    fig.add_trace(go.Bar(x=df["year"], y=df["gov_interest_pct_gdp"], name="Dobânzi (% PIB)", marker_color="rgba(197,155,39,0.55)"), row=1, col=2)

    fig.add_trace(go.Bar(x=df["year"], y=df["bop_ca_pct_gdp"], name="Cont Curent (% PIB)", marker_color=PALETTE["red"]), row=2, col=1)
    fig.add_trace(go.Bar(x=df["year"], y=df["bop_ka_pct_gdp"], name="Cont Capital / UE (% PIB)", marker_color=PALETTE["green"]), row=2, col=1)

    fig.add_trace(go.Bar(x=df["year"], y=df["dc_priv_mln_ron"] / 1000, name="Credit Privat", marker_color=PALETTE["blue"]), row=2, col=2)
    fig.add_trace(go.Bar(x=df["year"], y=df["dc_gov_mln_ron"] / 1000, name="Credit Net Guvern", marker_color="#DC2626"), row=2, col=2)
    fig.add_trace(go.Scatter(x=df["year"], y=df["m3_mln_ron"] / 1000, name="Masa Monetară M3", line=dict(color=PALETTE["navy"], width=2.4)), row=2, col=2)

    return _base_layout(fig, f"Consistența Contabilă pe 4 Sectoare FPP — {SCENARIO_SHORT[scenario]} (2026–2031)", height=560)
