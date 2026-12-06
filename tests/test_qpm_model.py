"""Teste unitare pentru Faza 3: PIB Potențial (MVF + Cobb-Douglas), QPM Fair-Taylor & 5 IRF-uri."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


class TestQpmPhase3Model(unittest.TestCase):
    """Validează estimările de PIB potențial, convergența QPM, semnele IRF și ancorarea prognozei."""

    def test_phase3_artifacts_exist(self) -> None:
        self.assertTrue((PROCESSED_DIR / "ro_qpm_historical_states.csv").exists())
        self.assertTrue((PROCESSED_DIR / "qpm_forecast_baseline.csv").exists())
        self.assertTrue((PROCESSED_DIR / "qpm_forecast_edp.csv").exists())
        self.assertTrue((OUTPUT_DIR / "qpm_irf_results.csv").exists())
        self.assertTrue((OUTPUT_DIR / "qpm_convergence_report.json").exists())
        self.assertTrue((OUTPUT_DIR / "qpm_potential_gdp_and_gap.png").exists())
        self.assertTrue((OUTPUT_DIR / "qpm_canonical_irfs.png").exists())
        self.assertTrue((OUTPUT_DIR / "RO_QPM_Analysis_and_Forecast.xlsx").exists())

    def test_mvf_and_cobb_douglas_historical_plausibility(self) -> None:
        hist = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)
        # Șocul COVID 2020Q2 identificat clar negativ
        self.assertLess(hist.loc["2020Q2", "output_gap_mvf_pct"], -2.0)
        self.assertLess(hist.loc["2020Q2", "output_gap_cd_pct"], -2.0)
        # Boom 2008 identificat pozitiv dar plauzibil
        self.assertGreater(hist.loc["2008Q3", "output_gap_mvf_pct"], 1.5)
        self.assertLess(hist.loc["2008Q3", "output_gap_mvf_pct"], 15.0)
        # NAWRU într-un interval realist pentru România (max ~8.9% în criza 2009-2010, ~5.8-6.2% recent)
        nawru = hist["nawru_pct"].dropna()
        self.assertTrue((nawru >= 4.0).all() and (nawru <= 9.5).all())
        nawru_recent = hist.loc["2018Q1":, "nawru_pct"].dropna()
        self.assertTrue((nawru_recent >= 5.0).all() and (nawru_recent <= 7.0).all())

    def test_qpm_convergence_all_paths(self) -> None:
        conv = json.loads((OUTPUT_DIR / "qpm_convergence_report.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(conv), 7)  # 5 IRF-uri + 2 prognoze
        for item in conv:
            self.assertTrue(item["converged"], f"Nu a convers: {item}")

    def test_canonical_irf_signs_and_ircc_lag(self) -> None:
        irf = pd.read_csv(OUTPUT_DIR / "qpm_irf_results.csv")

        # 1. Șoc monetar +100 bps: y_hat negativ, pi_core negativ, apreciere RON, IRCC cu lag 2T
        mon = irf[irf["shock"] == "monetary_plus_100bps"].set_index("h")
        self.assertLess(mon.loc[2:6, "y_hat"].min(), -0.02)
        self.assertLess(mon.loc[2:8, "pi_core"].min(), -0.01)
        self.assertLess(mon.loc[0, "e_pct"], 0.0)
        self.assertLess(abs(mon.loc[0, "i_ircc"]), abs(mon.loc[0, "i_robor"]) * 0.1)
        self.assertGreater(mon.loc[2, "i_ircc"], mon.loc[0, "i_ircc"])

        # 2. Consolidare fiscală -1 pp: y_hat negativ, pi_4q negativ, i_bnr negativ
        fis = irf[irf["shock"] == "fiscal_consolidation_minus_1pp"].set_index("h")
        self.assertLess(fis.loc[0:4, "y_hat"].min(), -0.20)
        self.assertLess(fis.loc[2:8, "pi_4q"].min(), -0.02)
        self.assertLess(fis.loc[1:8, "i_bnr"].min(), 0.0)

        # 3. Depreciere EUR/RON +5%: inflație pozitivă (ERPT > 0), reacție BNR pozitivă
        fx = irf[irf["shock"] == "fx_depreciation_plus_5pct"].set_index("h")
        self.assertGreater(fx.loc[0:4, "pi_4q"].max(), 0.10)
        self.assertGreater(fx.loc[0:4, "i_bnr"].max(), 0.0)

    def test_qpm_forecast_anchors_to_bnr_target(self) -> None:
        base = pd.read_csv(PROCESSED_DIR / "qpm_forecast_baseline.csv", index_col=0)
        edp = pd.read_csv(PROCESSED_DIR / "qpm_forecast_edp.csv", index_col=0)
        q_end = str(edp.index[-1])
        # Sub scenariul de consolidare EDP, inflația converge exact în banda BNR 2.5% ± 1 pp
        self.assertGreaterEqual(edp.loc[q_end, "pi_4q"], 1.5)
        self.assertLessEqual(edp.loc[q_end, "pi_4q"], 3.5)
        # Consolidarea EDP reduce presiunile inflaționiste și dobânda necesară față de Baseline (prima de risc mai mică)
        self.assertLess(edp.loc[q_end, "pi_4q"], base.loc[q_end, "pi_4q"])
        self.assertLess(edp.loc[q_end, "i_bnr"], base.loc[q_end, "i_bnr"])


if __name__ == "__main__":
    unittest.main()
