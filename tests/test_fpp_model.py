"""Teste unitare pentru Faza 2: Estimare FPP, convergență, 7 Zero-Checks și statică comparativă."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


class TestFppPhase2Model(unittest.TestCase):
    """Validează rularea, consistența contabilă și proprietățile economice ale modelului FPP + SRDSF."""

    def test_phase2_artifacts_exist(self) -> None:
        self.assertTrue((OUTPUT_DIR / "fpp_estimated_parameters.json").exists())
        self.assertTrue((OUTPUT_DIR / "fpp_scenarios_summary.csv").exists())
        self.assertTrue((OUTPUT_DIR / "fpp_zero_checks_forecast.csv").exists())
        self.assertTrue((OUTPUT_DIR / "fpp_convergence_report.json").exists())
        base = pd.read_csv(PROCESSED_DIR / "fpp_proj_baseline.csv", index_col=0)
        h_start, h_end = int(base.index.min()), int(base.index.max())
        self.assertTrue((OUTPUT_DIR / f"RO_FPP_Projections_{h_start}_{h_end}.xlsx").exists())
        for sc in ("baseline", "edp_adjustment", "adverse_fx_rates"):
            self.assertTrue((PROCESSED_DIR / f"fpp_proj_{sc}.csv").exists())

    def test_gauss_seidel_convergence_and_zero_checks(self) -> None:
        conv = json.loads((OUTPUT_DIR / "fpp_convergence_report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(conv), 3)
        for item in conv:
            self.assertTrue(item["all_converged"], f"Scenariul {item['scenario']} nu a convers")
            self.assertLess(item["max_iterations"], 50)

        zc = pd.read_csv(OUTPUT_DIR / "fpp_zero_checks_forecast.csv")
        # 7 verificari x 3 scenarii x 6 ani = 126 randuri
        self.assertEqual(len(zc), 126)
        self.assertTrue((zc["status"] == "PASS").all(), f"Zero-Checks eșuate:\n{zc[zc['status'] != 'PASS']}")
        self.assertLess(zc["abs_error"].max(), 1e-5)

    def test_comparative_statics_across_scenarios(self) -> None:
        base = pd.read_csv(PROCESSED_DIR / "fpp_proj_baseline.csv", index_col=0)
        edp = pd.read_csv(PROCESSED_DIR / "fpp_proj_edp_adjustment.csv", index_col=0)
        adv = pd.read_csv(PROCESSED_DIR / "fpp_proj_adverse_fx_rates.csv", index_col=0)

        years = sorted(int(y) for y in base.index)
        h1, h_mid, h_end = years[1], years[-2], years[-1]

        # 1. Programul EDP aduce deficitul sub 3% din PIB până la finalul orizontului
        self.assertGreater(edp.loc[h_mid, "gov_bal_pct_gdp"], -3.0)
        self.assertGreater(edp.loc[h_end, "gov_bal_pct_gdp"], -3.0)

        # 2. EDP îmbunătățește deficitul, datoria, contul curent și spread-ul față de Baseline
        self.assertGreater(edp.loc[h_mid, "gov_bal_pct_gdp"], base.loc[h_mid, "gov_bal_pct_gdp"])
        self.assertLess(edp.loc[h_mid, "gov_debt_pct_gdp"], base.loc[h_mid, "gov_debt_pct_gdp"])
        self.assertGreater(edp.loc[h_mid, "bop_ca_pct_gdp"], base.loc[h_mid, "bop_ca_pct_gdp"])
        self.assertLess(edp.loc[h_mid, "sovereign_spread_bps"], base.loc[h_mid, "sovereign_spread_bps"])

        # 3. Stresul advers crește datoria (prin reevaluare FX în anul 2) și spread-ul față de Baseline
        self.assertGreater(adv.loc[h1, "fx_reval_pp"], base.loc[h1, "fx_reval_pp"] + 2.0)
        self.assertGreater(adv.loc[h1, "gov_debt_pct_gdp"], base.loc[h1, "gov_debt_pct_gdp"])
        self.assertGreater(adv.loc[h_mid, "gov_debt_pct_gdp"], base.loc[h_mid, "gov_debt_pct_gdp"])
        self.assertGreater(adv.loc[h1, "sovereign_spread_bps"], base.loc[h1, "sovereign_spread_bps"])


if __name__ == "__main__":
    unittest.main()
