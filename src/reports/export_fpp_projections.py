"""Exportă proiecțiile FPP + SRDSF (2021–2031) într-un workbook Excel multi-tab de nivel FMI."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.models.horizon import detect_last_complete_year

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUT_XLSX = OUTPUT_DIR / "RO_FPP_Projections_2026_2031.xlsx"

HEADER_FILL = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
HIST_FILL = PatternFill(start_color="F4F7FA", end_color="F4F7FA", fill_type="solid")
PROJ_FILL = PatternFill(start_color="FFFBF0", end_color="FFFBF0", fill_type="solid")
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


def _write_table_sheet(
    wb: Workbook,
    title: str,
    subtitle: str,
    df: pd.DataFrame,
    hist_cutoff_year: int = 2025,
) -> None:
    ws = wb.create_sheet(title=title)
    ws["A1"] = subtitle
    ws["A1"].font = TITLE_FONT
    ws.row_dimensions[1].height = 22

    df_r = df.reset_index()
    headers = list(df_r.columns)
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=c_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[3].height = 26

    for r_off, row_vals in enumerate(df_r.itertuples(index=False), start=4):
        yr_val = row_vals[0]
        is_hist = isinstance(yr_val, (int, float)) and yr_val <= hist_cutoff_year
        row_fill = HIST_FILL if is_hist else PROJ_FILL
        for c_idx, val in enumerate(row_vals, start=1):
            clean = None if pd.isna(val) else val
            cell = ws.cell(row=r_off, column=c_idx, value=clean)
            cell.font = BOLD_FONT if c_idx == 1 else BODY_FONT
            cell.fill = row_fill
            cell.border = THIN_BORDER
            if c_idx == 1:
                cell.alignment = Alignment(horizontal="center")
            elif isinstance(clean, (int, float)):
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")

    ws.freeze_panes = "B4"
    for c_idx, h in enumerate(headers, start=1):
        col_letter = get_column_letter(c_idx)
        max_len = max([len(str(h))] + [len(str(v)) for v in df_r.iloc[:, c_idx - 1].dropna().head(20)])
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 13), 32)


def export_projections_workbook() -> Path:
    """Generează outputs/RO_FPP_Projections_<h_start>_<h_end>.xlsx cu 8 foi formatate."""
    a_full = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)
    anchor_year = detect_last_complete_year(a_full)
    hist_start = max(int(a_full.index.min()), anchor_year - 4)
    a_hist = a_full.loc[hist_start:anchor_year].copy()
    a_hist["inflation_ro_pct"] = a_hist["hicp_ro_all_yoy_pct"]
    a_hist["period_type"] = "Istoric"

    scens = {
        "baseline": pd.read_csv(PROCESSED_DIR / "fpp_proj_baseline.csv", index_col=0),
        "edp_adjustment": pd.read_csv(PROCESSED_DIR / "fpp_proj_edp_adjustment.csv", index_col=0),
        "adverse_fx_rates": pd.read_csv(PROCESSED_DIR / "fpp_proj_adverse_fx_rates.csv", index_col=0),
    }
    for df in scens.values():
        df["period_type"] = "Prognoză FPP"

    proj_years = sorted(int(y) for y in scens["baseline"].index)
    h_start, h_end = proj_years[0], proj_years[-1]
    out_xlsx = OUTPUT_DIR / f"RO_FPP_Projections_{h_start}_{h_end}.xlsx"

    zc_df = pd.read_csv(OUTPUT_DIR / "fpp_zero_checks_forecast.csv")
    summary_df = pd.read_csv(OUTPUT_DIR / "fpp_scenarios_summary.csv")

    wb = Workbook()
    wb.remove(wb.active)

    # 1. Comparație Scenarii (pivot pe indicatori cheie)
    comp_rows = []
    for yr in proj_years:
        row = {"An": yr}
        for sc_key, sc_label in [("baseline", "Base"), ("edp_adjustment", "EDP"), ("adverse_fx_rates", "Advers")]:
            srow = scens[sc_key].loc[yr]
            row[f"PIB_Real_{sc_label}(%)"] = srow["gdp_real_yoy_pct"]
            row[f"Infl_{sc_label}(%)"] = srow["inflation_ro_pct"]
            row[f"Deficit_SEC_{sc_label}(%PIB)"] = srow["gov_bal_pct_gdp"]
            row[f"Datorie_{sc_label}(%PIB)"] = srow["gov_debt_pct_gdp"]
            row[f"ContCurent_{sc_label}(%PIB)"] = srow["bop_ca_pct_gdp"]
            row[f"Spread_{sc_label}(bps)"] = srow["sovereign_spread_bps"]
            row[f"EUR_RON_{sc_label}"] = srow["eur_ron_avg"]
        comp_rows.append(row)
    comp_df = pd.DataFrame(comp_rows).set_index("An")
    _write_table_sheet(
        wb,
        title="Scenarios_Compare",
        subtitle=f"Comparație Scenarii FPP România ({h_start}–{h_end}): Baseline vs. Consolidare EDP (<3% PIB) vs. Stres Advers",
        df=comp_df,
        hist_cutoff_year=anchor_year,
    )

    # 2. Tablou Baseline complet (Istoric 2021-2025 + Prognoză 2026-2031)
    common_cols = [
        "period_type",
        "gdp_nom_nsa_mln_ron",
        "gdp_nom_mln_eur",
        "gdp_real_yoy_pct",
        "inflation_ro_pct",
        "gov_rev_pct_gdp",
        "gov_exp_pct_gdp",
        "gov_bal_pct_gdp",
        "gov_primary_bal_pct_gdp",
        "gov_interest_pct_gdp",
        "gov_inv_pct_gdp",
        "gov_debt_pct_gdp",
        "gov_debt_fx_share_pct",
        "bop_ca_pct_gdp",
        "bop_ka_pct_gdp",
        "reserves_mln_eur",
        "robor_3m_pct",
        "romgb_10y_pct",
        "sovereign_spread_bps",
        "eur_ron_avg",
        "eur_ron_eop",
    ]
    base_full = pd.concat([a_hist[common_cols], scens["baseline"][common_cols]])
    base_full.index.name = "An"
    _write_table_sheet(
        wb,
        title="FPP_Baseline",
        subtitle=f"Scenariu Baseline ({hist_start}–{anchor_year} Istoric | {h_start}–{h_end} Prognoză Politici Legiferate)",
        df=base_full,
        hist_cutoff_year=anchor_year,
    )

    # 3. Tablou Program EDP complet
    edp_full = pd.concat([a_hist[common_cols], scens["edp_adjustment"][common_cols]])
    edp_full.index.name = "An"
    _write_table_sheet(
        wb,
        title="FPP_EDP_Adjustment",
        subtitle=f"Scenariu Program Consolidare EDP (<3% PIB până în {h_end - 1}–{h_end})",
        df=edp_full,
        hist_cutoff_year=anchor_year,
    )

    # 4. Tablou Stres Advers complet
    adv_full = pd.concat([a_hist[common_cols], scens["adverse_fx_rates"][common_cols]])
    adv_full.index.name = "An"
    _write_table_sheet(
        wb,
        title="FPP_Adverse_Stress",
        subtitle="Scenariu Stres Advers SRDSF (Recesiune UE + Depreciere FX +10% + Spread +150 bps)",
        df=adv_full,
        hist_cutoff_year=anchor_year,
    )

    # 5. SRDSF Debt Dynamics & GFN (toate 3 scenariile)
    srdsf_cols = [
        "scenario",
        "gov_debt_pct_gdp",
        "debt_change_pp",
        "snowball_rg_pp",
        "fx_reval_pp",
        "gov_primary_bal_pct_gdp",
        "sfa_pct_gdp",
        "gfn_pct_gdp",
        "gov_debt_fx_share_pct",
        "romgb_10y_pct",
        "sovereign_spread_bps",
    ]
    srdsf_df = pd.concat([df[srdsf_cols] for df in scens.values()])
    srdsf_df.index.name = "An"
    _write_table_sheet(
        wb,
        title="SRDSF_Debt_Dynamics",
        subtitle="Descompunere Dinamică Datorie Publică (FMI SRDSF: Efect r-g, Reevaluare FX, Sold Primar & GFN)",
        df=srdsf_df,
        hist_cutoff_year=anchor_year,
    )

    # 6. Sector Extern & Monetar (ARA, M3, DC_priv, Crowding-out)
    ext_mon_cols = [
        "scenario",
        "bop_ca_mln_eur",
        "bop_ca_pct_gdp",
        "bop_ka_mln_eur",
        "bop_fa_ex_res_mln_eur",
        "d_reserves_mln_eur",
        "reserves_mln_eur",
        "ara_ratio_pct",
        "res_months_imp",
        "m3_mln_ron",
        "nfa_mln_ron",
        "dc_gov_mln_ron",
        "dc_priv_mln_ron",
        "dc_priv_yoy_pct",
        "dc_g_share_m3_pct",
    ]
    ext_mon_df = pd.concat([df[ext_mon_cols] for df in scens.values()])
    ext_mon_df.index.name = "An"
    _write_table_sheet(
        wb,
        title="External_Monetary",
        subtitle="Sector Extern (BPM6, Rezerve, Metrica FMI ARA) & Bilanț Monetar (M3, NFA, DC_g, Credit Privat)",
        df=ext_mon_df,
        hist_cutoff_year=anchor_year,
    )

    # 7. Tabel lung sumar
    _write_table_sheet(
        wb,
        title="Scenarios_Long",
        subtitle="Tabel Sintetic Long Format (Baseline, EDP Adjustment, Adverse Stress)",
        df=summary_df.set_index("year"),
        hist_cutoff_year=anchor_year,
    )

    # 8. Zero-Checks Prognoză
    ws_zc = wb.create_sheet(title="Zero_Checks_Forecast")
    ws_zc["A1"] = f"Verificări Contabile Zero-Check pe Prognoza {h_start}–{h_end} (7 Identități × 3 Scenarii × {len(proj_years)} Ani)"
    ws_zc["A1"].font = TITLE_FONT
    for c_idx, h in enumerate(zc_df.columns, start=1):
        cell = ws_zc.cell(row=3, column=c_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.border = THIN_BORDER
    for r_idx, row_vals in enumerate(zc_df.itertuples(index=False), start=4):
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws_zc.cell(row=r_idx, column=c_idx, value=val)
            cell.font = BOLD_FONT if c_idx in (1, 3, len(row_vals)) else BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == len(row_vals):
                cell.fill = PASS_FILL if val == "PASS" else FAIL_FILL
            elif isinstance(val, float):
                cell.number_format = "0.00E+00"
    for c_idx in range(1, len(zc_df.columns) + 1):
        ws_zc.column_dimensions[get_column_letter(c_idx)].width = 24

    wb.save(out_xlsx)
    print(f"Workbook proiecții FPP salvat: {out_xlsx}")
    return out_xlsx


if __name__ == "__main__":
    export_projections_workbook()
