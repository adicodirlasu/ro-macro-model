"""Teste pentru reîmprospătarea trimestrială, orizontul rolling și splicing-ul HICP I25/I15."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd
import yaml

from src.etl.build_master_db import _splice_hicp_monthly
from src.models.fpp_engine import load_fpp_inputs, simulate_fpp_scenario
from src.models.horizon import (
    detect_last_complete_year,
    lookup_year_param,
    resolve_forecast_horizon,
    resolve_qpm_quarters,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "outputs"
WORKFLOW_PATH = PROJECT_ROOT / ".github" / "workflows" / "quarterly_refresh.yml"


class TestQuarterlyRefreshAndRollingHorizon(unittest.TestCase):
    """Validează detectarea dinamică a orizontului, splicing-ul HICP, vintage-ul și workflow-ul CI."""

    def test_horizon_helpers_and_year_lookup(self) -> None:
        _, _, a_df = load_fpp_inputs()
        anchor = detect_last_complete_year(a_df)
        horizon = resolve_forecast_horizon(a_df, n_years=6)
        quarters = resolve_qpm_quarters(anchor, n_years=6)

        self.assertGreaterEqual(anchor, 2025)
        self.assertEqual(horizon, [anchor + i for i in range(1, 7)])
        self.assertEqual(len(quarters), 24)
        self.assertEqual(quarters[0], f"{anchor + 1}Q1")
        self.assertEqual(quarters[-1], f"{anchor + 6}Q4")

        mapping = {2026: 1.5, 2031: 2.5}
        self.assertEqual(lookup_year_param(mapping, 2026), 1.5)
        self.assertEqual(lookup_year_param(mapping, 2035), 2.5)
        self.assertEqual(lookup_year_param(mapping, 2024), 1.5)

    def test_synthetic_rolling_horizon_shift_converges_and_passes_zero_checks(self) -> None:
        config, params, a_df = load_fpp_inputs()
        anchor = detect_last_complete_year(a_df)
        next_yr = anchor + 1

        a_roll = a_df.copy()
        synth_row = a_roll.loc[anchor].copy()
        synth_row["gdp_nom_nsa_mln_ron"] = float(synth_row["gdp_nom_nsa_mln_ron"]) * 1.07
        synth_row["gdp_real_yoy_pct"] = 1.6
        synth_row["hicp_ro_all_yoy_pct"] = 6.0
        synth_row["gov_rev_mln_ron"] = float(synth_row["gov_rev_mln_ron"]) * 1.09
        synth_row["gov_exp_mln_ron"] = float(synth_row["gov_exp_mln_ron"]) * 1.06
        synth_row["gov_bal_mln_ron"] = synth_row["gov_rev_mln_ron"] - synth_row["gov_exp_mln_ron"]
        synth_row["gov_debt_mln_ron"] = float(synth_row["gov_debt_mln_ron"]) - synth_row["gov_bal_mln_ron"]
        a_roll.loc[next_yr] = synth_row

        self.assertEqual(detect_last_complete_year(a_roll), next_yr)
        for sc in ("baseline", "edp_adjustment", "adverse_fx_rates"):
            proj_df, zc_df, meta = simulate_fpp_scenario(sc, config, params, a_roll)
            self.assertTrue(meta["all_converged"], f"Scenariul rolling {sc} nu a convers")
            self.assertEqual(list(proj_df.index), [next_yr + i for i in range(1, 7)])
            self.assertTrue((zc_df["status"] == "PASS").all())
            self.assertLess(zc_df["abs_error"].max(), 1e-5)

        edp_df, _, _ = simulate_fpp_scenario("edp_adjustment", config, params, a_roll)
        self.assertGreater(edp_df.iloc[-2]["gov_bal_pct_gdp"], -3.0)

    def test_hicp_i25_i15_splicing(self) -> None:
        df = pd.DataFrame([
            {"geo": "RO", "coicop": "CP00", "unit": "I15", "time": "2024-12", "value": 150.0},
            {"geo": "RO", "coicop": "CP00", "unit": "I15", "time": "2025-12", "value": 160.0},
            {"geo": "RO", "coicop": "CP00", "unit": "I25", "time": "2025-12", "value": 104.0},
            {"geo": "RO", "coicop": "CP00", "unit": "I25", "time": "2026-06", "value": 109.2},
        ])
        s = _splice_hicp_monthly(df, "RO", "CP00")
        self.assertEqual(list(s.index), ["2024-12", "2025-12", "2026-06"])
        self.assertAlmostEqual(float(s.loc["2025-12"]), 104.0, places=6)
        self.assertAlmostEqual(float(s.loc["2026-06"]), 109.2, places=6)
        self.assertAlmostEqual(float(s.loc["2025-12"] / s.loc["2024-12"]), 160.0 / 150.0, places=6)

    def test_vintage_artifacts_requirements_and_workflow_exist(self) -> None:
        self.assertTrue((PROJECT_ROOT / "requirements.txt").exists())
        self.assertTrue((OUTPUT_DIR / "data_vintage.json").exists())
        self.assertTrue((OUTPUT_DIR / "quarterly_refresh_summary.md").exists())
        self.assertTrue(WORKFLOW_PATH.exists())

        vintage = json.loads((OUTPUT_DIR / "data_vintage.json").read_text(encoding="utf-8"))
        self.assertEqual(vintage["zero_checks_passed"], vintage["zero_checks_total"])
        self.assertGreaterEqual(vintage["zero_checks_total"], 126)

        wf_text = WORKFLOW_PATH.read_text(encoding="utf-8")
        wf = yaml.safe_load(wf_text)
        triggers = wf.get("on") or wf.get(True)
        self.assertIn("schedule", triggers)
        self.assertIn("workflow_dispatch", triggers)
        self.assertEqual(triggers["schedule"][0]["cron"], "0 6 25 1,4,7,10 *")
        self.assertIn("deploy-pages", wf_text)
        self.assertIn("python -m src.refresh_quarterly", wf_text)


if __name__ == "__main__":
    unittest.main()
