"""Teste automate pentru Research Paper-ul academic RO-FPP/QPM și diagnosticele econometrice."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = PROJECT_ROOT / "outputs"


class TestResearchPaper(unittest.TestCase):
    """Verifică integritatea diagnosticelor econometrice și a PDF-ului academic."""

    def test_econometric_diagnostics_json_complete(self) -> None:
        diag_path = OUTPUTS_DIR / "paper_econometric_diagnostics.json"
        self.assertTrue(diag_path.exists(), "Lipsește paper_econometric_diagnostics.json")
        d = json.loads(diag_path.read_text(encoding="utf-8"))

        self.assertEqual(len(d["adf_tests"]), 11)
        i1_count = sum(1 for r in d["adf_tests"] if r["order"] == "I(1)")
        self.assertGreaterEqual(i1_count, 9)
        self.assertTrue(all(r["order"] in ("I(0)", "I(1)") for r in d["adf_tests"]))

        for eq_k in ("cons_priv", "gfcf", "exports", "imports"):
            eq = d["ecm_details"][eq_k]
            self.assertIn("step1_long_run", eq)
            self.assertIn("step2_ecm_hac", eq)
            self.assertGreater(eq["step2_ecm_hac"]["diagnostics"]["n_obs"], 70)

        for fk in ("tax_indirect_vat", "tax_direct_inc_profit", "social_contributions"):
            self.assertGreaterEqual(d["fiscal_details"][fk]["diagnostics"]["n_obs"], 19)

        for qk in ("is_curve", "phillips_core", "ulc_block", "taylor_rule", "sovereign_spread"):
            self.assertIn(qk, d["qpm_and_spread_aux"])

        self.assertEqual(len(d["mvf_and_cd"]["subperiods"]), 4)
        self.assertEqual(len(d["debt_decomposition"]["baseline"]), 6)
        self.assertEqual(len(d["debt_decomposition"]["edp_adjustment"]), 6)

    def test_research_paper_pdf_valid(self) -> None:
        pdf_path = OUTPUTS_DIR / "Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf"
        self.assertTrue(pdf_path.exists(), "Lipsește Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf")
        self.assertGreater(pdf_path.stat().st_size, 1_500_000)

        raw = pdf_path.read_bytes()
        self.assertTrue(raw.startswith(b"%PDF-"))
        pages = re.findall(rb"/Type\s*/Page(?![sA-Za-z])", raw)
        self.assertGreaterEqual(len(pages), 12, f"Prea puține pagini în Research Paper: {len(pages)}")


if __name__ == "__main__":
    unittest.main()
