"""Teste automate pentru baza de date master și identitățile contabile istorice (Zero-Checks)."""

from __future__ import annotations

import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
WORKBOOK_PATH = PROJECT_ROOT / "outputs" / "RO_FPP_Master_Database.xlsx"


class TestMasterDatabaseAndIdentities(unittest.TestCase):
    """Verifică existența livrabilelor, acoperirea temporală și identitățile contabile."""

    def test_processed_files_and_workbook_exist(self) -> None:
        self.assertTrue((PROCESSED_DIR / "ro_macro_quarterly.csv").exists())
        self.assertTrue((PROCESSED_DIR / "ro_macro_quarterly.parquet").exists())
        self.assertTrue((PROCESSED_DIR / "ro_macro_annual.csv").exists())
        self.assertTrue((PROCESSED_DIR / "ro_macro_annual.parquet").exists())
        self.assertTrue((PROCESSED_DIR / "zero_checks_historical.csv").exists())
        self.assertTrue(WORKBOOK_PATH.exists())
        self.assertGreater(WORKBOOK_PATH.stat().st_size, 10_000)

    def test_temporal_coverage_and_key_series(self) -> None:
        from src.models.horizon import detect_last_complete_year

        q_df = pd.read_csv(PROCESSED_DIR / "ro_macro_quarterly.csv", index_col=0)
        a_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)
        anchor_year = detect_last_complete_year(a_df)

        self.assertIn("2010Q1", q_df.index)
        self.assertIn(f"{anchor_year}Q4", q_df.index)
        self.assertIn(2010, a_df.index)
        self.assertGreaterEqual(anchor_year, 2025)

        required_cols = [
            "gdp_nom_nsa_mln_ron",
            "gdp_real_yoy_pct",
            "gdp_non_agri_yoy_pct",
            "hicp_ro_all_yoy_pct",
            "gov_bal_pct_gdp",
            "gov_debt_pct_gdp",
            "bop_ca_pct_gdp",
            "robor_3m_pct",
            "romgb_10y_pct",
            "eur_ron_avg",
        ]
        for col in required_cols:
            self.assertIn(col, a_df.columns)
            # Anii 2010–anchor_year nu trebuie să aibă valori lipsă pe seriile principale
            sub = a_df.loc[2010:anchor_year, col]
            self.assertFalse(sub.isna().any(), f"Valori lipsă detectate în {col} pentru 2010–{anchor_year}")

    def test_all_zero_checks_pass(self) -> None:
        zc = pd.read_csv(PROCESSED_DIR / "zero_checks_historical.csv")
        self.assertEqual(len(zc), 4)
        for _, row in zc.iterrows():
            self.assertEqual(
                row["status"],
                "PASS",
                f"Zero-Check eșuat: {row['check_id']} (max_abs_error={row['max_abs_error']})",
            )


if __name__ == "__main__":
    unittest.main()
