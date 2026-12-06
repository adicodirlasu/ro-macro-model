"""Orchestrator Faza 3: MVF + Cobb-Douglas, 5 IRF-uri canonice, prognoze QPM și grafice PNG."""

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

from src.models.potential_gdp_mvf import build_qpm_historical_states
from src.models.qpm_engine import compute_canonical_irfs, load_qpm_params, run_qpm_scenarios

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _plot_potential_gdp(hist_df: pd.DataFrame) -> Path:
    """Generează graficul diagnostic pentru PIB potențial, Output Gap și NAWRU."""
    sub = hist_df.loc["2008Q1":].copy()
    x = np.arange(len(sub))
    tick_pos = [i for i, q in enumerate(sub.index) if q.endswith("Q1") and int(q[:4]) % 2 == 0]
    tick_lbl = [sub.index[i][:4] for i in tick_pos]

    fig, axes = plt.subplots(3, 1, figsize=(11, 9.5), sharex=True)
    fig.suptitle("România — PIB Potențial (MVF vs. Cobb-Douglas), Output Gap și NAWRU", fontsize=12.5, fontweight="bold", color="#0F2942")

    # Panel 1: PIB non-agricol vs Potențial
    ax = axes[0]
    ax.plot(x, sub["gdp_non_agri_real_sca_clv"] / 1000.0, color="#0F2942", lw=2.0, label="PIB Non-Agricol Real (mld. RON CLV20)")
    ax.plot(x, sub["y_pot_mvf_clv"] / 1000.0, color="#C59B27", lw=1.8, ls="--", label="PIB Potențial MVF (Kalman)")
    ax.plot(x, sub["y_pot_cd_clv"] / 1000.0, color="#1E5B88", lw=1.5, ls=":", label="PIB Potențial Cobb-Douglas")
    ax.set_ylabel("mld. RON")
    ax.legend(loc="upper left", fontsize=8.5, frameon=True)
    ax.grid(alpha=0.25)

    # Panel 2: Output Gap
    ax = axes[1]
    ax.axhline(0.0, color="#475467", lw=0.9)
    ax.plot(x, sub["output_gap_mvf_pct"], color="#0F2942", lw=2.0, label="Output Gap MVF (%)")
    ax.plot(x, sub["output_gap_cd_pct"], color="#1E5B88", lw=1.4, ls="--", label="Output Gap Cobb-Douglas (%)")
    ax.fill_between(x, 0, sub["output_gap_mvf_pct"], where=sub["output_gap_mvf_pct"] >= 0, alpha=0.12, color="#1E5B88")
    ax.fill_between(x, 0, sub["output_gap_mvf_pct"], where=sub["output_gap_mvf_pct"] < 0, alpha=0.12, color="#B42318")
    ax.set_ylabel("% din PIB pot.")
    ax.legend(loc="upper right", fontsize=8.5, frameon=True)
    ax.grid(alpha=0.25)

    # Panel 3: Șomaj BIM vs NAWRU
    ax = axes[2]
    ax.plot(x, sub["unemp_ilo_sa_pct"], color="#0F2942", lw=1.8, label="Rata Șomajului BIM (%)")
    ax.plot(x, sub["nawru_pct"], color="#B42318", lw=1.8, ls="--", label="NAWRU estimat MVF (%)")
    ax.set_ylabel("%")
    ax.set_xticks(tick_pos)
    ax.set_xticklabels(tick_lbl)
    ax.legend(loc="upper right", fontsize=8.5, frameon=True)
    ax.grid(alpha=0.25)

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    out_png = OUTPUT_DIR / "qpm_potential_gdp_and_gap.png"
    plt.savefig(out_png, dpi=160)
    plt.close(fig)
    return out_png


def _plot_canonical_irfs(irf_df: pd.DataFrame) -> Path:
    """Generează graficul 3x3 pentru șocurile canonice Monetar, Fiscal și Curs FX."""
    shocks_show = [
        ("monetary_plus_100bps", "Șoc Politică Monetară (+100 bps)"),
        ("fiscal_consolidation_minus_1pp", "Consolidare Fiscală (−1 pp PIB, 4T)"),
        ("fx_depreciation_plus_5pct", "Șoc Depreciere EUR/RON (+5%)"),
    ]

    fig, axes = plt.subplots(3, 3, figsize=(12.5, 9.2), sharex=True)
    fig.suptitle("Funcții de Răspuns la Impuls (IRF) QPM România — Orizont 16 Trimestre", fontsize=12.5, fontweight="bold", color="#0F2942")

    for col_idx, (sh_key, sh_title) in enumerate(shocks_show):
        sub = irf_df[irf_df["shock"] == sh_key]
        h = sub["h"].values

        # Row 0: Output Gap
        ax0 = axes[0, col_idx]
        ax0.axhline(0, color="#667085", lw=0.8)
        ax0.plot(h, sub["y_hat"], color="#0F2942", lw=2.0, marker="o", ms=3)
        ax0.set_title(sh_title, fontsize=9.5, fontweight="bold", color="#0F2942")
        if col_idx == 0:
            ax0.set_ylabel("Output Gap (pp)")
        ax0.grid(alpha=0.25)

        # Row 1: Inflație 4Q și Core
        ax1 = axes[1, col_idx]
        ax1.axhline(0, color="#667085", lw=0.8)
        ax1.plot(h, sub["pi_4q"], color="#B42318", lw=2.0, label="Inflație IPC 4Q (pp)")
        ax1.plot(h, sub["pi_core"], color="#C59B27", lw=1.4, ls="--", label="Core q/q ann. (pp)")
        if col_idx == 0:
            ax1.set_ylabel("Inflație (pp)")
            ax1.legend(loc="best", fontsize=7.5)
        ax1.grid(alpha=0.25)

        # Row 2: Dobânzi BNR / IRCC & Curs EUR/RON (%)
        ax2 = axes[2, col_idx]
        ax2.axhline(0, color="#667085", lw=0.8)
        ax2.plot(h, sub["i_bnr"], color="#1E5B88", lw=1.8, label="Dobândă BNR (pp)")
        ax2.plot(h, sub["i_ircc"], color="#067647", lw=1.6, ls="--", label="IRCC lag 2T (pp)")
        ax2.plot(h, sub["e_pct"], color="#7A5AF8", lw=1.4, ls=":", label="Curs EUR/RON (%)")
        ax2.set_xlabel("Trimestre după șoc")
        if col_idx == 0:
            ax2.set_ylabel("Dobândă (pp) / Curs (%)")
            ax2.legend(loc="best", fontsize=7.5)
        ax2.grid(alpha=0.25)

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    out_png = OUTPUT_DIR / "qpm_canonical_irfs.png"
    plt.savefig(out_png, dpi=160)
    plt.close(fig)
    return out_png


def run_all_qpm() -> None:
    """Execută întreaga Fază 3 QPM și salvează toate artefactele."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    params = load_qpm_params()

    # 1. PIB Potențial & stări istorice
    hist_df = build_qpm_historical_states(save=True)

    # 2. Cele 5 IRF-uri canonice
    irf_df, irf_conv = compute_canonical_irfs(params)
    irf_path = OUTPUT_DIR / "qpm_irf_results.csv"
    irf_df.to_csv(irf_path, index=False)
    print(f"IRF-uri canonice salvate în: {irf_path} ({len(irf_df)} rânduri)")

    # 3. Prognoze trimestriale rolling (Baseline & Consolidare EDP)
    forecasts, fc_conv = run_qpm_scenarios(hist_df, params)
    for sc_name, df in forecasts.items():
        fname = "qpm_forecast_baseline.csv" if sc_name == "baseline" else "qpm_forecast_edp.csv"
        fpath = PROCESSED_DIR / fname
        df.to_csv(fpath)
        q_y1 = df.index[min(3, len(df) - 1)]
        q_end = df.index[-1]
        print(
            f"Prognoză QPM '{sc_name}' salvată: {fpath} | {q_y1} pi_4q={df.loc[q_y1,'pi_4q']:.2f}% | "
            f"{q_end} pi_4q={df.loc[q_end,'pi_4q']:.2f}% | i_bnr={df.loc[q_end,'i_bnr']:.2f}%"
        )

    # 4. Raport convergență
    conv_report = irf_conv + fc_conv
    (OUTPUT_DIR / "qpm_convergence_report.json").write_text(
        json.dumps(conv_report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # 5. Grafice PNG
    p1 = _plot_potential_gdp(hist_df)
    p2 = _plot_canonical_irfs(irf_df)
    print(f"Grafice generate: {p1.name}, {p2.name}")


if __name__ == "__main__":
    run_all_qpm()
