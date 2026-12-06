"""Teste de integritate pentru livrabilele Fazei 5 (Dashboard HTML/Streamlit, PDF, PPTX OOXML)."""

from __future__ import annotations

import posixpath
import py_compile
import re
import unittest
import zipfile
from pathlib import Path

from lxml import etree

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = PROJECT_ROOT / "outputs"


class TestPhase5Deliverables(unittest.TestCase):
    """Verificări automate pentru toate livrabilele finale RO-FPP/QPM."""

    def test_html_dashboard_offline_and_complete(self) -> None:
        import pandas as pd

        dash_path = OUTPUTS_DIR / "RO_Macro_Dashboard.html"
        self.assertTrue(dash_path.exists(), "Lipsește outputs/RO_Macro_Dashboard.html")
        self.assertGreater(dash_path.stat().st_size, 1_000_000, "Dashboard HTML prea mic (lipsește Plotly JS?)")

        sum_df = pd.read_csv(OUTPUTS_DIR / "coupled_scenarios_summary.csv")
        h_end = int(sum_df["year"].max())
        base_end = sum_df[(sum_df["scenario"] == "baseline") & (sum_df["year"] == h_end)].iloc[0]
        edp_end = sum_df[(sum_df["scenario"] == "edp_adjustment") & (sum_df["year"] == h_end)].iloc[0]

        text = dash_path.read_text(encoding="utf-8")
        self.assertNotIn('<script src="http', text, "Dashboard-ul nu este 100% offline")
        for tab_id in ("tab-exec", "tab-srdsf", "tab-qpm", "tab-val", "tab-ecm", "tab-sim"):
            self.assertIn(f'id="{tab_id}"', text)
        for token in (
            "România",
            "Inflație",
            f"{base_end['gov_debt_pct_gdp']:.2f}%",
            f"{edp_end['gov_debt_pct_gdp']:.2f}%",
        ):
            self.assertIn(token, text)

    def test_streamlit_app_syntax_and_live_simulator(self) -> None:
        app_path = PROJECT_ROOT / "src" / "dashboard" / "app.py"
        self.assertTrue(app_path.exists())
        py_compile.compile(str(app_path), doraise=True)

        from src.dashboard.app import run_custom_coupled_simulation

        cfpp, cqpm, czc, meta = run_custom_coupled_simulation(
            tax_hike_pp_yr=0.45,
            exp_cut_pp_yr=0.50,
            gov_inv_pct_gdp=4.30,
            ea_shock_pp=0.0,
            risk_premium_bps=-25.0,
            eu_grants_shock_pp=0.0,
        )
        self.assertTrue(meta["outer_converged"])
        self.assertTrue(meta["all_zero_checks_pass"])
        self.assertEqual(len(cfpp), 6)
        self.assertEqual(len(cqpm), 24)
        self.assertTrue((czc["status"] == "PASS").all())

    def test_pdf_report_valid(self) -> None:
        pdf_path = OUTPUTS_DIR / "Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf"
        self.assertTrue(pdf_path.exists(), "Lipsește outputs/Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf")
        self.assertGreater(pdf_path.stat().st_size, 1_000_000)

        raw = pdf_path.read_bytes()
        self.assertTrue(raw.startswith(b"%PDF-"), "Fișierul nu are antet PDF valid")
        pages = re.findall(rb"/Type\s*/Page(?![sA-Za-z])", raw)
        self.assertGreaterEqual(len(pages), 8, f"Prea puține pagini detectate în PDF: {len(pages)}")

    def test_pptx_ooxml_integrity(self) -> None:
        pptx_path = OUTPUTS_DIR / "Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx"
        self.assertTrue(pptx_path.exists(), "Lipsește Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx")
        self.assertGreater(pptx_path.stat().st_size, 500_000)

        ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
        with zipfile.ZipFile(pptx_path, "r") as zf:
            self.assertIsNone(zf.testzip())
            names = set(zf.namelist())

            for i in range(1, 13):
                self.assertIn(f"ppt/slides/slide{i}.xml", names)
                self.assertIn(f"ppt/slides/_rels/slide{i}.xml.rels", names)
            for i in range(1, 6):
                self.assertIn(f"ppt/media/image{i}.png", names)

            for entry in names:
                if entry.endswith(".xml") or entry.endswith(".rels"):
                    root = etree.fromstring(zf.read(entry))
                    if entry.startswith("ppt/slides/slide") and entry.endswith(".xml"):
                        ids = [el.attrib["id"] for el in root.findall(f".//{{{ns_p}}}cNvPr")]
                        self.assertEqual(len(ids), len(set(ids)), f"ID-uri duplicate în {entry}")

                if entry.endswith(".rels"):
                    rel_root = etree.fromstring(zf.read(entry))
                    base_dir = posixpath.dirname(posixpath.dirname(entry)) if "_rels/" in entry else ""
                    if entry == "_rels/.rels":
                        base_dir = ""
                    for rel in rel_root:
                        target = rel.attrib["Target"]
                        resolved = posixpath.normpath(posixpath.join(base_dir, target))
                        self.assertIn(resolved, names, f"Relație ruptă în {entry}: {target} -> {resolved}")


if __name__ == "__main__":
    unittest.main()
