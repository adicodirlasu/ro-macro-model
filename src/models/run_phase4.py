"""Orchestrator Faza 4: Cuplare bidirecțională FPP↔QPM, Descompunere istorică, Backtesting & Fan Charts."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.models.coupled_fpp_qpm import run_all_coupled
from src.models.fpp_engine import load_fpp_inputs
from src.models.horizon import detect_last_complete_year
from src.models.qpm_engine import load_qpm_params
from src.models.srdsf_fan_charts import run_srdsf_monte_carlo
from src.models.validation_suite import compute_historical_shock_decomposition, run_out_of_sample_backtest

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _plot_coupled_scenarios(fpp_dict: dict[str, pd.DataFrame], a_hist: pd.DataFrame) -> Path:
    """Generează panelul 2×2 pentru scenariile cuplate FPP↔QPM (Istoric + Prognoză rolling)."""
    anchor_year = detect_last_complete_year(a_hist)
    hist_start = max(int(a_hist.index.min()), anchor_year - 3)
    hist = a_hist.loc[hist_start:anchor_year].copy()
    hist["inflation_ro_pct"] = hist["hicp_ro_all_yoy_pct"]
    yrs_h = hist.index.values
    yrs_p = fpp_dict["baseline"].index.values
    h_end = int(yrs_p.max())

    styles = {
        "baseline": ("Baseline (Politici legiferate)", "#0F2942", "-", 2.1),
        "edp_adjustment": ("Consolidare EDP (<3% PIB)", "#067647", "--", 2.2),
        "adverse_fx_rates": ("Stres Advers (FX + Spread)", "#B42318", ":", 2.1),
    }

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.2), sharex=True)
    fig.suptitle(f"Model Cuplat RO-FPP/QPM — Traiectorii Scenarii ({hist_start}–{h_end})", fontsize=12.5, fontweight="bold", color="#0F2942")

    panels = [
        (axes[0, 0], "gdp_real_yoy_pct", "Creștere PIB Real (%)", True),
        (axes[0, 1], "inflation_ro_pct", "Inflație Medie Anuală (%)", False),
        (axes[1, 0], "gov_bal_pct_gdp", "Sold Bugetar SEC 2010 (% PIB)", False),
        (axes[1, 1], "eur_ron_avg", "Curs de Schimb EUR/RON (medie)", False),
    ]

    for ax, col, title, show_leg in panels:
        ax.plot(yrs_h, hist[col], color="#475467", lw=2.2, marker="o", ms=4, label="Istoric (Eurostat/BCE)")
        ax.axvline(anchor_year + 0.5, color="#98A2B3", lw=1.0, ls="--")
        for sc_name, (lbl, color, ls, lw) in styles.items():
            df = fpp_dict[sc_name]
            # Conectăm vizual ultimul punct istoric la primul an de prognoză
            x_full = np.concatenate([[anchor_year], yrs_p])
            y_full = np.concatenate([[hist.loc[anchor_year, col]], df[col].values])
            ax.plot(x_full, y_full, color=color, ls=ls, lw=lw, marker="o", ms=3.5, label=lbl)
        if col == "gov_bal_pct_gdp":
            ax.axhline(-3.0, color="#C59B27", lw=1.2, ls="-.", label="Prag EDP (−3% PIB)")
        if col == "inflation_ro_pct":
            ax.axhspan(1.5, 3.5, color="#ECFDF3", alpha=0.6, label="Bandă Țintă BNR (2,5% ± 1 pp)")
        ax.set_title(title, fontsize=10, fontweight="bold", color="#0F2942")
        ax.grid(alpha=0.25)
        if show_leg:
            ax.legend(loc="lower right", fontsize=7.8, frameon=True)
        elif col in ("gov_bal_pct_gdp", "inflation_ro_pct"):
            ax.legend(loc="best", fontsize=7.5, frameon=True)

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    out_png = OUTPUT_DIR / "phase4_coupled_scenarios.png"
    plt.savefig(out_png, dpi=160)
    plt.close(fig)
    return out_png


def _plot_historical_decomposition(decomp_df: pd.DataFrame) -> Path:
    """Generează graficul stacked-bar al descompunerii istorice 2015Q1–2025Q4 (separând semne +/-)."""
    x = np.arange(len(decomp_df))
    tick_pos = [i for i, q in enumerate(decomp_df.index) if q.endswith("Q1") and int(q[:4]) % 2 == 1]
    tick_lbl = [decomp_df.index[i][:4] for i in tick_pos]

    groups = [
        ("initial_and_exog", "Condiții inițiale & Mediu extern", "#98A2B3"),
        ("demand_shocks", "Șocuri de cerere (IS / ULC)", "#1E5B88"),
        ("core_inflation_shocks", "Șocuri inflație de bază (Core)", "#C59B27"),
        ("supply_food_energy_shocks", "Șocuri ofertă (Alimente / Energie)", "#D97706"),
        ("monetary_policy_shocks", "Șocuri politică monetară", "#067647"),
        ("fx_risk_shocks", "Șocuri curs & primă de risc", "#B42318"),
    ]

    fig, axes = plt.subplots(2, 1, figsize=(12.5, 8.8), sharex=True)
    fig.suptitle(
        f"Descompunerea Istorică a Șocurilor QPM România ({decomp_df.index.min()}–{decomp_df.index.max()})",
        fontsize=12.5, fontweight="bold", color="#0F2942",
    )

    for ax, target_var, ylabel in [
        (axes[0], "y_hat", "Output Gap (%)"),
        (axes[1], "pi_4q", "Inflație IPC 4Q (%)"),
    ]:
        pos_bot = np.zeros(len(decomp_df))
        neg_bot = np.zeros(len(decomp_df))

        for g_key, g_lbl, color in groups:
            vals = decomp_df[f"{target_var}_{g_key}"].values
            pos_vals = np.where(vals >= 0, vals, 0.0)
            neg_vals = np.where(vals < 0, vals, 0.0)
            ax.bar(x, pos_vals, bottom=pos_bot, color=color, width=0.78, label=g_lbl)
            ax.bar(x, neg_vals, bottom=neg_bot, color=color, width=0.78)
            pos_bot += pos_vals
            neg_bot += neg_vals

        ax.plot(x, decomp_df[f"{target_var}_obs"].values, color="#0F2942", lw=2.0, marker="o", ms=2.5, label="Observat")
        ax.axhline(0.0, color="#344054", lw=0.8)
        ax.set_ylabel(ylabel, fontsize=9.5, fontweight="bold")
        ax.grid(alpha=0.25, axis="y")

    axes[0].legend(loc="upper left", ncol=3, fontsize=7.6, frameon=True)
    axes[1].set_xticks(tick_pos)
    axes[1].set_xticklabels(tick_lbl)

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    out_png = OUTPUT_DIR / "phase4_historical_decomposition.png"
    plt.savefig(out_png, dpi=160)
    plt.close(fig)
    return out_png


def _plot_srdsf_fan_charts(fan_df: pd.DataFrame, a_hist: pd.DataFrame) -> Path:
    """Generează Fan Charts Monte Carlo side-by-side pentru Datoria Publică (Baseline vs EDP)."""
    anchor_year = detect_last_complete_year(a_hist)
    hist_start = max(int(a_hist.index.min()), anchor_year - 4)
    hist = a_hist.loc[hist_start:anchor_year, "gov_debt_pct_gdp"]
    h_end = int(fan_df["year"].max())

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.2), sharey=True)
    fig.suptitle("SRDSF Fan Charts — Datoria Publică Brută (% PIB, 1.000 Simulări Monte Carlo)", fontsize=12, fontweight="bold", color="#0F2942")

    specs = [
        (axes[0], "baseline", "Baseline (Politici legiferate)", "#0F2942", "#93C5FD", "#3B82F6"),
        (axes[1], "edp_adjustment", "Program Consolidare EDP (<3% PIB)", "#067647", "#A7F3D0", "#10B981"),
    ]

    for ax, sc_name, title, line_col, band_outer, band_inner in specs:
        sub = fan_df[fan_df["scenario"] == sc_name].sort_values("year")
        yrs_p = sub["year"].values
        x_full = np.concatenate([hist.index.values, yrs_p])

        # Istoric
        ax.plot(hist.index.values, hist.values, color="#1D2939", lw=2.3, marker="o", ms=4, label=f"Istoric ({hist_start}–{anchor_year})")

        # Benzi ancorate din ultimul an complet
        d_anch = float(hist.loc[anchor_year])
        yrs_band = np.concatenate([[anchor_year], yrs_p])
        p10 = np.concatenate([[d_anch], sub["p10"].values])
        p25 = np.concatenate([[d_anch], sub["p25"].values])
        p50 = np.concatenate([[d_anch], sub["p50"].values])
        p75 = np.concatenate([[d_anch], sub["p75"].values])
        p90 = np.concatenate([[d_anch], sub["p90"].values])

        ax.fill_between(yrs_band, p10, p90, color=band_outer, alpha=0.45, label="Interval P10–P90")
        ax.fill_between(yrs_band, p25, p75, color=band_inner, alpha=0.45, label="Interval P25–P75")
        ax.plot(yrs_band, p50, color=line_col, lw=2.2, ls="--", marker="o", ms=3.5, label="Mediană (P50)")

        ax.axhline(60.0, color="#B42318", lw=1.3, ls="-.", label="Prag Maastricht (60% PIB)")
        ax.set_title(title, fontsize=10, fontweight="bold", color="#0F2942")
        ax.set_xticks(x_full)
        ax.tick_params(axis="x", rotation=35)
        ax.grid(alpha=0.25)

        r_end = sub[sub["year"] == h_end].iloc[0]
        box_txt = (
            f"{h_end} Mediană (P50): {r_end['p50']:.1f}% PIB\n"
            f"{h_end} Interval P10–P90: {r_end['p10']:.1f}%–{r_end['p90']:.1f}%\n"
            f"P(Datorie > 75% în {h_end}): {r_end['prob_above_75_pct']:.1f}%\n"
            f"P(Stabilizare Δd ≤ 0): {r_end['prob_debt_stabilizing_pct']:.1f}%"
        )
        ax.text(
            0.04, 0.95, box_txt, transform=ax.transAxes, va="top", ha="left",
            fontsize=8, bbox=dict(boxstyle="round,pad=0.4", facecolor="#FFFFFF", edgecolor="#CBD5E1", alpha=0.92),
        )
        ax.legend(loc="lower right", fontsize=7.6, frameon=True)

    axes[0].set_ylabel("Datorie Publică (% PIB)", fontsize=9.5, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    out_png = OUTPUT_DIR / "phase4_srdsf_fan_charts.png"
    plt.savefig(out_png, dpi=160)
    plt.close(fig)
    return out_png


def run_all_phase4() -> None:
    """Execută întreaga Fază 4 și salvează toate rezultatele CSV, JSON și PNG."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _, _, a_hist = load_fpp_inputs()
    qpm_params = load_qpm_params()
    hist_q_df = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)

    # 1. Cuplare bidirecțională FPP ↔ QPM
    coupled = run_all_coupled()
    summary_parts = []
    sum_cols = [
        "gdp_real_yoy_pct", "inflation_ro_pct", "gov_rev_pct_gdp", "gov_exp_pct_gdp",
        "gov_bal_pct_gdp", "gov_debt_pct_gdp", "gfn_pct_gdp", "bop_ca_pct_gdp",
        "reserves_mln_eur", "ara_ratio_pct", "robor_3m_pct", "romgb_10y_pct",
        "sovereign_spread_bps", "eur_ron_avg", "eur_ron_eop", "dc_priv_yoy_pct",
    ]
    for sc_name, fpp_df in coupled["fpp"].items():
        fpp_df.to_csv(PROCESSED_DIR / f"coupled_fpp_{sc_name}.csv")
        coupled["qpm"][sc_name].to_csv(PROCESSED_DIR / f"coupled_qpm_{sc_name}.csv")
        sub = fpp_df[sum_cols].copy()
        sub["scenario"] = sc_name
        summary_parts.append(sub.reset_index())

    pd.concat(summary_parts, ignore_index=True)[["scenario", "year"] + sum_cols].to_csv(
        OUTPUT_DIR / "coupled_scenarios_summary.csv", index=False
    )
    coupled["zero_checks"].to_csv(OUTPUT_DIR / "coupled_zero_checks.csv", index=False)
    (OUTPUT_DIR / "coupled_convergence_report.json").write_text(
        json.dumps(coupled["meta"], indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # 2. Descompunere istorică a șocurilor (2015Q1–2025Q4)
    decomp_df = compute_historical_shock_decomposition(hist_q_df, qpm_params)
    decomp_df.to_csv(OUTPUT_DIR / "historical_shock_decomposition.csv")
    print(
        f"Descompunere istorică salvată ({len(decomp_df)}T) | "
        f"max recon_err y_hat={decomp_df['y_hat_recon_err'].abs().max():.2e} | "
        f"pi_4q={decomp_df['pi_4q_recon_err'].abs().max():.2e}"
    )

    # 3. Backtesting out-of-sample (1T, 4T, 8T)
    bt_df = run_out_of_sample_backtest(hist_q_df, qpm_params)
    bt_df.to_csv(OUTPUT_DIR / "backtest_rmse_summary.csv", index=False)
    print("\n=== Backtest Out-of-Sample (excl_2020) ===")
    print(bt_df[bt_df["sample"] == "excl_2020"].round(3).to_string(index=False))

    # 4. Simulări Monte Carlo SRDSF (1.000 rulări)
    fan_df = run_srdsf_monte_carlo(coupled["fpp"], a_hist, scenarios=("baseline", "edp_adjustment"), n_sims=1000, seed=42)
    fan_df.to_csv(OUTPUT_DIR / "srdsf_fan_charts_percentiles.csv", index=False)
    h_end = int(fan_df["year"].max())
    print(f"\n=== Fan Charts SRDSF {h_end} ===")
    print(fan_df[fan_df["year"] == h_end].round(2).to_string(index=False))

    # 5. Grafice PNG
    p1 = _plot_coupled_scenarios(coupled["fpp"], a_hist)
    p2 = _plot_historical_decomposition(decomp_df)
    p3 = _plot_srdsf_fan_charts(fan_df, a_hist)
    print(f"\nGrafice Faza 4 generate: {p1.name}, {p2.name}, {p3.name}")


if __name__ == "__main__":
    run_all_phase4()
