"""Exportă baza de date master RO-FPP/QPM într-un workbook Excel multi-tab de tip FMI."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_PATH = PROJECT_ROOT / "outputs" / "RO_FPP_Master_Database.xlsx"

HEADER_FILL = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="EAF2F8", end_color="EAF2F8", fill_type="solid")
PASS_FILL = PatternFill(start_color="ECFDF3", end_color="ECFDF3", fill_type="solid")
FAIL_FILL = PatternFill(start_color="FEF3F2", end_color="FEF3F2", fill_type="solid")

HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=13, bold=True, color="0F2942")
BODY_FONT = Font(name="Calibri", size=10, color="1D2939")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F2942")
THIN_BORDER = Border(
    left=Side(style="thin", color="D5DFE8"),
    right=Side(style="thin", color="D5DFE8"),
    top=Side(style="thin", color="D5DFE8"),
    bottom=Side(style="thin", color="D5DFE8"),
)


def _write_df_sheet(
    wb: Workbook,
    title: str,
    subtitle: str,
    df: pd.DataFrame,
    index_label: str = "Perioadă",
    float_fmt: str = "#,##0.00",
) -> None:
    """Scrie un DataFrame pe o foaie Excel cu formatare instituțională."""
    ws = wb.create_sheet(title=title)
    ws["A1"] = subtitle
    ws["A1"].font = TITLE_FONT
    ws.row_dimensions[1].height = 22

    df_reset = df.reset_index()
    if df_reset.columns[0] in ("quarter", "year", "index"):
        df_reset = df_reset.rename(columns={df_reset.columns[0]: index_label})

    headers = list(df_reset.columns)
    header_row = 3
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[header_row].height = 26

    for r_offset, row_vals in enumerate(df_reset.itertuples(index=False), start=header_row + 1):
        for c_idx, val in enumerate(row_vals, start=1):
            clean_val = None if pd.isna(val) else val
            cell = ws.cell(row=r_offset, column=c_idx, value=clean_val)
            cell.font = BOLD_FONT if c_idx == 1 else BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == 1:
                cell.alignment = Alignment(horizontal="center")
            elif isinstance(clean_val, (int, float)):
                cell.number_format = float_fmt
                cell.alignment = Alignment(horizontal="right")

    ws.freeze_panes = "B4"
    ws.views.sheetView[0].showGridLines = True

    # Ajustare automată lățimi coloane
    for col_idx, h in enumerate(headers, start=1):
        col_letter = get_column_letter(col_idx)
        max_len = max([len(str(h))] + [len(str(v)) for v in df_reset.iloc[:, col_idx - 1].dropna().head(20)])
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 13), 34)


def export_workbook() -> Path:
    """Generează outputs/RO_FPP_Master_Database.xlsx din fișierele procesate."""
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    q_df = pd.read_csv(PROCESSED_DIR / "ro_macro_quarterly.csv", index_col=0)
    a_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)
    zc_df = pd.read_csv(PROCESSED_DIR / "zero_checks_historical.csv")

    wb = Workbook()
    wb.remove(wb.active)

    # 1. Tablou FPP Sintetic Anual (2010–prezent)
    summary_cols = [
        "gdp_nom_nsa_mln_ron",
        "gdp_nom_mln_eur",
        "gdp_real_yoy_pct",
        "gdp_non_agri_yoy_pct",
        "gdp_ea20_yoy_pct",
        "gdp_deflator_yoy_pct",
        "hicp_ro_all_yoy_pct",
        "hicp_ro_core_yoy_pct",
        "unemp_ilo_sa_pct",
        "gov_rev_pct_gdp",
        "gov_exp_pct_gdp",
        "gov_bal_pct_gdp",
        "gov_primary_bal_pct_gdp",
        "gov_interest_pct_gdp",
        "gov_debt_pct_gdp",
        "debt_change_pp",
        "snowball_rg_pp",
        "bop_ca_pct_gdp",
        "bop_ka_pct_gdp",
        "robor_3m_pct",
        "romgb_10y_pct",
        "sovereign_spread_bps",
        "eur_ron_avg",
        "eur_ron_eop",
    ]
    a_summary = a_df.loc[a_df.index >= 2010, [c for c in summary_cols if c in a_df.columns]]
    _write_df_sheet(
        wb,
        title="FPP_Summary_Annual",
        subtitle="România — Tablou Macroeconomic Sintetic FMI FPP (Date Istorice Oficiale Eurostat & BCE)",
        df=a_summary,
        index_label="An",
    )

    # 2. Sector Real Trimestrial
    real_cols = [
        c for c in q_df.columns
        if any(c.startswith(p) for p in ("gdp_", "cons_", "gfcf", "exports_", "imports_", "gva_", "ulc_", "unemp_"))
    ]
    _write_df_sheet(
        wb,
        title="Real_Sector_Q",
        subtitle="Sector Real Trimestrial: PIB Utilizări, VAB Non-Agricol, ULC, Șomaj BIM (2005Q1–prezent)",
        df=q_df[real_cols],
        index_label="Trimestru",
    )

    # 3. Prețuri și Inflație Trimestrial
    price_cols = [c for c in q_df.columns if c.startswith(("hicp_", "ippi_"))]
    _write_df_sheet(
        wb,
        title="Prices_Inflation_Q",
        subtitle="Bloc Prețuri: IAPC/HICP România vs Zona Euro (Total, Core, Alimente, Energie, Servicii) & IPPI",
        df=q_df[price_cols],
        index_label="Trimestru",
    )

    # 4. Sector Fiscal SEC 2010 Trimestrial
    fiscal_cols = [c for c in q_df.columns if c.startswith("gov_")]
    _write_df_sheet(
        wb,
        title="Fiscal_SEC10_Q",
        subtitle="Sector Fiscal Trimestrial (S.13 SEC 2010): Venituri, Cheltuieli, B9, Dobânzi, Datorie Maastricht",
        df=q_df[fiscal_cols],
        index_label="Trimestru",
    )

    # 5. Sector Extern BPM6 Trimestrial
    ext_cols = [c for c in q_df.columns if c.startswith("bop_")]
    _write_df_sheet(
        wb,
        title="External_BPM6_Q",
        subtitle="Sector Extern Trimestrial (BPM6): Cont Curent, Bunuri, Servicii, Venituri, Cont Capital",
        df=q_df[ext_cols],
        index_label="Trimestru",
    )

    # 6. Sector Monetar & Curs Trimestrial
    mon_cols = [
        c for c in q_df.columns
        if any(c.startswith(p) for p in ("robor_", "euribor_", "ecb_", "romgb_", "bund_", "sovereign_", "eur_ron", "usd_ron", "eur_usd", "neer_", "reer_"))
    ]
    _write_df_sheet(
        wb,
        title="Monetary_FX_Q",
        subtitle="Piețe Financiare & Curs de Schimb: ROBOR 3M, EURIBOR 3M, ROMGB 10Y, Bund 10Y, EUR/RON, REER",
        df=q_df[mon_cols],
        index_label="Trimestru",
    )

    # 7. Zero-Checks
    ws_zc = wb.create_sheet(title="Zero_Checks")
    ws_zc["A1"] = "Matricea Verificărilor de Consistență Contabilă (Historical Zero-Checks)"
    ws_zc["A1"].font = TITLE_FONT
    for col_idx, h in enumerate(zc_df.columns, start=1):
        cell = ws_zc.cell(row=3, column=col_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.border = THIN_BORDER
    for r_idx, row_vals in enumerate(zc_df.itertuples(index=False), start=4):
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws_zc.cell(row=r_idx, column=c_idx, value=val)
            cell.font = BOLD_FONT if c_idx in (1, len(row_vals)) else BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == len(row_vals):
                cell.fill = PASS_FILL if val == "PASS" else FAIL_FILL
    for col_idx in range(1, len(zc_df.columns) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max([len(str(zc_df.columns[col_idx - 1]))] + [len(str(v)) for v in zc_df.iloc[:, col_idx - 1]])
        ws_zc.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 68)

    wb.save(OUTPUT_PATH)
    print(f"Workbook FPP salvat cu succes: {OUTPUT_PATH}")
    return OUTPUT_PATH


if __name__ == "__main__":
    export_workbook()
