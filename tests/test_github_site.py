"""Teste de integritate pentru website-ul GitHub Pages (docs/) și workflow-ul de deploy."""

from __future__ import annotations

import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = PROJECT_ROOT / "docs"


class TestGithubSite(unittest.TestCase):
    """Verifică structura completă a site-ului static GitHub Pages."""

    def test_docs_structure_and_assets_exist(self) -> None:
        required_files = [
            DOCS_DIR / ".nojekyll",
            DOCS_DIR / "index.html",
            DOCS_DIR / "assets" / "style.css",
            DOCS_DIR / "assets" / "plotly.min.js",
            DOCS_DIR / "assets" / "charts_data.js",
            DOCS_DIR / "downloads" / "Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf",
            DOCS_DIR / "downloads" / "Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf",
            DOCS_DIR / "downloads" / "Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx",
            DOCS_DIR / "downloads" / "RO_Coupled_FPP_QPM_Validation.xlsx",
            DOCS_DIR / "images" / "qpm_potential_gdp_and_gap.png",
            DOCS_DIR / "images" / "qpm_canonical_irfs.png",
            DOCS_DIR / "images" / "phase4_historical_decomposition.png",
            DOCS_DIR / "images" / "phase4_coupled_scenarios.png",
            DOCS_DIR / "images" / "phase4_srdsf_fan_charts.png",
            PROJECT_ROOT / ".github" / "workflows" / "pages.yml",
            PROJECT_ROOT / ".gitignore",
        ]
        for p in required_files:
            self.assertTrue(p.exists(), f"Lipsește fișierul necesar pentru GitHub Pages: {p}")

        self.assertGreater((DOCS_DIR / "assets" / "plotly.min.js").stat().st_size, 1_000_000)
        self.assertGreater((DOCS_DIR / "assets" / "charts_data.js").stat().st_size, 100_000)

    def test_index_html_offline_and_romanian(self) -> None:
        html_text = (DOCS_DIR / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('<script src="http', html_text)
        self.assertIn('src="assets/plotly.min.js"', html_text)
        self.assertIn('src="assets/charts_data.js"', html_text)
        self.assertIn('href="assets/style.css"', html_text)
        for token in ("adicodirlasu/ro-macro-model", "România", "Consolidare EDP", "126 / 126 PASS"):
            self.assertIn(token, html_text)

    def test_workflow_targets_docs(self) -> None:
        wf = (PROJECT_ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn('path: "./docs"', wf)
        self.assertIn("deploy-pages", wf)


if __name__ == "__main__":
    unittest.main()
