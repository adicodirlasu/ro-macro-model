"""Exportă analiza QPM (PIB potențial, 5 IRF-uri și prognozele 2026Q1–2031Q4) în Excel multi-tab."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUT_XLSX = OUTPUT_DIR / "RO_QPM_Analysis_and_Forecast.xlsx"

HEADER_FILL = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
ALT_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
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


def _write_sheet(wb: Workbook, title: str, subtitle: str, df: pd.DataFrame) -> None:
    ws = wb.create_sheet(title=title)
    ws["A1"] = subtitle
    ws["A1"].font = TITLE_FONT
    ws.row_dimensions[1].height = 22

    df_r = df.reset_index() if df.index.name else df.copy()
    headers = list(df_r.columns)
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=c_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[3].height = 26

    for r_off, row_vals in enumerate(df_r.itertuples(index=False), start=4):
        for c_idx, val in enumerate(row_vals, start=1):
            clean = None if pd.isna(val) else val
            cell = ws.cell(row=r_off, column=c_idx, value=clean)
            cell.font = BOLD_FONT if c_idx == 1 else BODY_FONT
            if r_off % 2 == 0:
                cell.fill = ALT_FILL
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
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 13), 30)


def export_qpm_workbook() -> Path:
    """Generează outputs/RO_QPM_Analysis_and_Forecast.xlsx cu 6 foi formatate."""
    hist = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)
    fc_base = pd.read_csv(PROCESSED_DIR / "qpm_forecast_baseline.csv", index_col=0)
    fc_edp = pd.read_csv(PROCESSED_DIR / "qpm_forecast_edp.csv", index_col=0)
    irf = pd.read_csv(OUTPUT_DIR / "qpm_irf_results.csv")
    conv = pd.read_json(OUTPUT_DIR / "qpm_convergence_report.json")

    wb = Workbook()
    wb.remove(wb.active)

    # 1. Comparație Prognoze QPM Baseline vs EDP
    comp = pd.DataFrame(index=fc_base.index)
    comp.index.name = "Trimestru"
    for col, lbl in [
        ("y_hat", "OutputGap(%)"),
        ("pi_4q", "Infl_4Q(%)"),
        ("pi_core", "Infl_Core(%)"),
        ("i_bnr", "Dob_BNR(%)"),
        ("i_robor", "ROBOR3M(%)"),
        ("i_ircc", "IRCC(%)"),
        ("eur_ron", "EUR_RON"),
    ]:
        comp[f"Base_{lbl}"] = fc_base[col]
        comp[f"EDP_{lbl}"] = fc_edp[col]
    q_start, q_end = str(fc_base.index[0]), str(fc_base.index[-1])
    _write_sheet(wb, "QPM_Compare", f"Comparație Prognoze Trimestriale QPM ({q_start}–{q_end}): Baseline vs. Consolidare EDP", comp)

    # 2. Forecast Baseline
    _write_sheet(wb, "QPM_Forecast_Baseline", f"Prognoză QPM Trimestrială — Scenariu Baseline ({q_start}–{q_end})", fc_base)

    # 3. Forecast EDP
    _write_sheet(wb, "QPM_Forecast_EDP", f"Prognoză QPM Trimestrială — Scenariu Consolidare EDP ({q_start}–{q_end})", fc_edp)

    # 4. PIB Potențial & Stări Istorice
    _write_sheet(wb, "Potential_GDP_MVF_CD", "Estimări Istorice PIB Potențial (MVF Kalman & Cobb-Douglas), Output Gap și NAWRU", hist)

    # 5. IRF-uri Canonice
    irf_cols = ["shock", "h", "y_hat", "pi_4q", "pi_core", "i_bnr", "i_robor", "i_ircc", "e_pct", "z_hat", "ulc_hat"]
    _write_sheet(wb, "Canonical_IRFs", "Funcții de Răspuns la Impuls (5 Șocuri Canonice, Orizont 16 Trimestre)", irf[irf_cols])

    # 6. Convergență Fair-Taylor
    _write_sheet(wb, "Convergence_Report", "Raport Convergență Fair-Taylor pe IRF-uri și Prognoze QPM", conv)

    wb.save(OUT_XLSX)
    print(f"Workbook QPM salvat cu succes: {OUT_XLSX}")
    return OUT_XLSX


if __name__ == "__main__":
    export_qpm_workbook()
