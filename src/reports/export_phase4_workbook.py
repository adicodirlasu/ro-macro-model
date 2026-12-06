"""Exportă rezultatele integrate și de validare ale Fazei 4 în Excel multi-tab (7 foi)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUT_XLSX = OUTPUT_DIR / "RO_Coupled_FPP_QPM_Validation.xlsx"

HEADER_FILL = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
ALT_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
PASS_FILL = PatternFill(start_color="ECFDF3", end_color="ECFDF3", fill_type="solid")
FAIL_FILL = PatternFill(start_color="FEF3F2", end_color="FEF3F2", fill_type="solid")

HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=13, bold=True, color="0F2942")
BODY_FONT = Font(name="Calibri", size=10, color="1D2939")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F2939")
THIN_BORDER = Border(
    left=Side(style="thin", color="D5DFE8"),
    right=Side(style="thin", color="D5DFE8"),
    top=Side(style="thin", color="D5DFE8"),
    bottom=Side(style="thin", color="D5DFE8"),
)


def _write_sheet(wb: Workbook, title: str, subtitle: str, df: pd.DataFrame, sci_col: str | None = None) -> None:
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
                cell.number_format = "0.00E+00" if (sci_col and headers[c_idx - 1] == sci_col) else "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
            if headers[c_idx - 1] in ("status", "all_zero_checks_pass", "outer_converged"):
                cell.fill = PASS_FILL if clean in ("PASS", True) else FAIL_FILL

    ws.freeze_panes = "B4"
    for c_idx, h in enumerate(headers, start=1):
        col_letter = get_column_letter(c_idx)
        max_len = max([len(str(h))] + [len(str(v)) for v in df_r.iloc[:, c_idx - 1].dropna().head(20)])
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 13), 30)


def export_phase4_workbook() -> Path:
    """Generează outputs/RO_Coupled_FPP_QPM_Validation.xlsx cu 7 foi formatate."""
    coupled_sum = pd.read_csv(OUTPUT_DIR / "coupled_scenarios_summary.csv")
    coupled_qpm_base = pd.read_csv(PROCESSED_DIR / "coupled_qpm_baseline.csv", index_col=0)
    coupled_qpm_edp = pd.read_csv(PROCESSED_DIR / "coupled_qpm_edp_adjustment.csv", index_col=0)
    decomp = pd.read_csv(OUTPUT_DIR / "historical_shock_decomposition.csv", index_col=0)
    bt = pd.read_csv(OUTPUT_DIR / "backtest_rmse_summary.csv")
    fan = pd.read_csv(OUTPUT_DIR / "srdsf_fan_charts_percentiles.csv")
    zc = pd.read_csv(OUTPUT_DIR / "coupled_zero_checks.csv")
    conv = pd.read_json(OUTPUT_DIR / "coupled_convergence_report.json")

    wb = Workbook()
    wb.remove(wb.active)

    h_start, h_end = int(coupled_sum["year"].min()), int(coupled_sum["year"].max())
    q_start, q_end = str(coupled_qpm_base.index[0]), str(coupled_qpm_base.index[-1])
    d_start, d_end = str(decomp.index[0]), str(decomp.index[-1])

    _write_sheet(wb, "Coupled_Summary", f"Scenarii Cuplate FPP ↔ QPM ({h_start}–{h_end}): Baseline, Consolidare EDP & Stres Advers", coupled_sum)
    _write_sheet(wb, "Coupled_QPM_EDP", f"Traiectorie Trimestrială QPM Cuplată — Scenariu Consolidare EDP ({q_start}–{q_end})", coupled_qpm_edp)
    _write_sheet(wb, "Coupled_QPM_Baseline", f"Traiectorie Trimestrială QPM Cuplată — Scenariu Baseline ({q_start}–{q_end})", coupled_qpm_base)
    _write_sheet(wb, "Historical_Shock_Decomp", f"Descompunerea Istorică Exactă a Șocurilor QPM ({d_start}–{d_end})", decomp)
    _write_sheet(wb, "Backtest_RMSE", "Backtesting Out-of-Sample (RMSE la 1T, 4T, 8T): QPM vs. Random Walk & AR(1)", bt)
    _write_sheet(wb, "SRDSF_Fan_Charts", "Simulări Monte Carlo SRDSF (1.000 Rulări Corelate): Percentile Datorie & Probabilități", fan)
    _write_sheet(wb, "Coupled_Zero_Checks", "Verificări Contabile Zero-Check pe Soluția Cuplată & Convergență", zc, sci_col="abs_error")

    # Adăugăm sumarul convergenței la finalul foii Coupled_Zero_Checks
    ws_zc = wb["Coupled_Zero_Checks"]
    start_row = len(zc) + 6
    ws_zc.cell(row=start_row, column=1, value="Raport Convergență Bidirecțională").font = TITLE_FONT
    for c_idx, h in enumerate(conv.columns, start=1):
        cell = ws_zc.cell(row=start_row + 1, column=c_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for r_off, row_vals in enumerate(conv.itertuples(index=False), start=start_row + 2):
        for c_idx, val in enumerate(row_vals, start=1):
            ws_zc.cell(row=r_off, column=c_idx, value=val).border = THIN_BORDER

    wb.save(OUT_XLSX)
    print(f"Workbook Faza 4 salvat: {OUT_XLSX}")
    return OUT_XLSX


if __name__ == "__main__":
    export_phase4_workbook()
