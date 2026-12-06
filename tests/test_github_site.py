"""Teste de integritate pentru website-ul bilingv (RO/EN) GitHub Pages și workflow-ul de deploy."""

from __future__ import annotations

import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = PROJECT_ROOT / "docs"


class TestGithubSite(unittest.TestCase):
    """Verifică structura completă a site-ului static bilingv GitHub Pages."""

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
            PROJECT_ROOT / "config" / "site_config.yaml",
        ]
        for p in required_files:
            self.assertTrue(p.exists(), f"Lipsește fișierul necesar pentru GitHub Pages: {p}")

        self.assertGreater((DOCS_DIR / "assets" / "plotly.min.js").stat().st_size, 1_000_000)
        self.assertGreater((DOCS_DIR / "assets" / "charts_data.js").stat().st_size, 200_000)

    def test_index_html_bilingual_offline_and_author_name(self) -> None:
        html_text = (DOCS_DIR / "index.html").read_text(encoding="utf-8")
        builder_text = (PROJECT_ROOT / "src" / "reports" / "build_github_site.py").read_text(encoding="utf-8")
        charts_js = (DOCS_DIR / "assets" / "charts_data.js").read_text(encoding="utf-8")

        self.assertNotIn('<script src="http', html_text)
        self.assertIn('src="assets/plotly.min.js"', html_text)
        self.assertIn('src="assets/charts_data.js"', html_text)
        self.assertIn('href="assets/style.css"', html_text)

        self.assertIn("Codirlașu", html_text)
        self.assertNotIn("Codîrlașu", html_text)
        self.assertNotIn("Codîrlașu", builder_text)

        for token in (
            "btnLangRo",
            "btnLangEn",
            "adicodirlasu/ro-macro-model",
            "Dashboard Interactiv",
            "Interactive Dashboard",
            "Consolidare EDP",
            "EDP Consolidation",
            "126 / 126 PASS",
            "Actualizat:",
            "Updated:",
        ):
            self.assertIn(token, html_text)

        self.assertIn("CHARTS_BY_LANG", charts_js)
        self.assertIn('"ro":', charts_js)
        self.assertIn('"en":', charts_js)

    def test_workflow_targets_docs(self) -> None:
        wf = (PROJECT_ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn('path: "./docs"', wf)
        self.assertIn("deploy-pages", wf)

    def test_ga4_consent_mode_and_events(self) -> None:
        from src.reports.build_github_site import resolve_ga4_id, validate_ga4_id

        resolved_id = resolve_ga4_id()
        self.assertRegex(resolved_id, r"^G-[A-Z0-9]{4,20}$")
        self.assertEqual(validate_ga4_id(" g-abc123def4 "), "G-ABC123DEF4")

        for bad_id in ("", "UA-12345-1", "G-12", "G-123<script>", "G-ABC DEF"):
            with self.assertRaises(ValueError):
                validate_ga4_id(bad_id)

        html_text = (DOCS_DIR / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('<script src="http', html_text)
        self.assertNotIn("innerHTML", html_text)
        self.assertNotIn("outerHTML", html_text)
        self.assertNotIn("document.write", html_text)
        self.assertNotIn("insertAdjacentHTML", html_text)

        for token in (
            "GA4_MEASUREMENT_ID",
            "analytics_storage",
            "googletagmanager.com/gtag/js",
            "cookieBanner",
            "btnCookieAccept",
            "btnCookieDecline",
            "btnCookieSettings",
            "file_download",
            "language_switch",
            "dashboard_tab_view",
            "irf_shock_select",
            "fpp_sector_select",
            "simulator_preset",
            "simulator_adjust",
            "bibtex_copy",
        ):
            self.assertIn(token, html_text)


if __name__ == "__main__":
    unittest.main()
