"""Teste unitare pentru Faza 4: Cuplare bidirecțională FPP↔QPM, Descompunere, Backtest & Monte Carlo."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


class TestPhase4CoupledAndValidation(unittest.TestCase):
    """Validează integrarea bidirecțională, consistența inter-straturi, validarea istorică și Fan Charts."""

    def test_phase4_artifacts_exist(self) -> None:
        required_outputs = [
            "coupled_scenarios_summary.csv",
            "coupled_convergence_report.json",
            "coupled_zero_checks.csv",
            "historical_shock_decomposition.csv",
            "backtest_rmse_summary.csv",
            "srdsf_fan_charts_percentiles.csv",
            "phase4_coupled_scenarios.png",
            "phase4_historical_decomposition.png",
            "phase4_srdsf_fan_charts.png",
            "RO_Coupled_FPP_QPM_Validation.xlsx",
        ]
        for fname in required_outputs:
            self.assertTrue((OUTPUT_DIR / fname).exists(), f"Lipsește livrabilul {fname}")

        for sc in ("baseline", "edp_adjustment", "adverse_fx_rates"):
            self.assertTrue((PROCESSED_DIR / f"coupled_fpp_{sc}.csv").exists())
            self.assertTrue((PROCESSED_DIR / f"coupled_qpm_{sc}.csv").exists())

    def test_coupled_convergence_interlayer_consistency_and_zero_checks(self) -> None:
        conv = json.loads((OUTPUT_DIR / "coupled_convergence_report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(conv), 3)
        for item in conv:
            self.assertTrue(item["outer_converged"], f"Bucla externă nu a convers: {item}")
            self.assertTrue(item["all_zero_checks_pass"], f"Zero-Checks eșuate: {item}")
            self.assertLess(item["interlayer_max_diff_infl_pp"], 0.05)
            self.assertLess(item["interlayer_max_diff_fx"], 0.01)
            self.assertLess(item["interlayer_max_diff_gdp_pp"], 0.05)

        zc = pd.read_csv(OUTPUT_DIR / "coupled_zero_checks.csv")
        self.assertEqual(len(zc), 126)
        self.assertTrue((zc["status"] == "PASS").all())
        self.assertLess(zc["abs_error"].max(), 1e-5)

    def test_coupled_edp_vs_baseline(self) -> None:
        s = pd.read_csv(OUTPUT_DIR / "coupled_scenarios_summary.csv")
        years = sorted(int(y) for y in s["year"].unique())
        h_mid = years[-2]
        base_mid = s[(s["scenario"] == "baseline") & (s["year"] == h_mid)].iloc[0]
        edp_mid = s[(s["scenario"] == "edp_adjustment") & (s["year"] == h_mid)].iloc[0]

        self.assertGreater(edp_mid["gov_bal_pct_gdp"], -3.0)
        self.assertLess(edp_mid["gov_debt_pct_gdp"], base_mid["gov_debt_pct_gdp"])
        self.assertLess(edp_mid["inflation_ro_pct"], base_mid["inflation_ro_pct"])
        self.assertLess(edp_mid["sovereign_spread_bps"], base_mid["sovereign_spread_bps"])

    def test_historical_decomposition_additivity_and_backtest(self) -> None:
        decomp = pd.read_csv(OUTPUT_DIR / "historical_shock_decomposition.csv", index_col=0)
        self.assertGreaterEqual(len(decomp), 44)  # >= 2015Q1–2025Q4
        self.assertLess(decomp["y_hat_recon_err"].abs().max(), 1e-6)
        self.assertLess(decomp["pi_4q_recon_err"].abs().max(), 1e-6)

        bt = pd.read_csv(OUTPUT_DIR / "backtest_rmse_summary.csv")
        self.assertEqual(len(bt), 18)  # 2 samples x 3 vars x 3 horizons
        self.assertTrue((bt["rmse_qpm"] > 0).all() and bt["rmse_qpm"].notna().all())

    def test_srdsf_fan_charts_monotonicity_and_risk(self) -> None:
        fan = pd.read_csv(OUTPUT_DIR / "srdsf_fan_charts_percentiles.csv")
        for _, row in fan.iterrows():
            self.assertLess(row["p10"], row["p25"])
            self.assertLess(row["p25"], row["p50"])
            self.assertLess(row["p50"], row["p75"])
            self.assertLess(row["p75"], row["p90"])

        h_end = int(fan["year"].max())
        b_end = fan[(fan["scenario"] == "baseline") & (fan["year"] == h_end)].iloc[0]
        e_end = fan[(fan["scenario"] == "edp_adjustment") & (fan["year"] == h_end)].iloc[0]
        self.assertLess(e_end["p50"], b_end["p50"])
        self.assertGreater(e_end["prob_debt_stabilizing_pct"], b_end["prob_debt_stabilizing_pct"])


if __name__ == "__main__":
    unittest.main()
