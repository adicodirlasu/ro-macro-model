"""Orchestrator unic pentru reîmprospătarea trimestrială completă a modelului RO-FPP/QPM."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")

from src.etl.build_master_db import run_build
from src.etl.fetch_all import run_fetch_all
from src.models.fpp_econometrics import estimate_all_fpp_parameters
from src.models.horizon import detect_last_complete_qpm_quarter, detect_last_complete_year
from src.models.run_fpp_scenarios import run_all_scenarios as run_all_fpp_scenarios
from src.models.run_phase4 import run_all_phase4
from src.models.run_qpm import run_all_qpm
from src.reports.build_final_pdf_report import PDF_OUT_PATH, build_report_html
from src.reports.build_github_site import build_github_site, resolve_ga4_id
from src.reports.build_html_dashboard import build_html_dashboard
from src.reports.build_pptx_presentation import build_pptx_presentation
from src.reports.build_research_paper import PAPER_PDF_OUT, build_research_paper_html
from src.reports.export_fpp_projections import export_projections_workbook
from src.reports.export_fpp_workbook import export_workbook as export_master_workbook
from src.reports.export_phase4_workbook import export_phase4_workbook
from src.reports.export_qpm_workbook import export_qpm_workbook
from src.reports.paper_econometrics import run_all_paper_diagnostics
from src.reports.pdf_renderer import render_html_to_pdf

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _snapshot_previous_summary() -> pd.DataFrame | None:
    path = OUTPUT_DIR / "coupled_scenarios_summary.csv"
    if not path.exists():
        return None
    try:
        return pd.read_csv(path)
    except Exception:
        return None


def _extract_key_metrics(sum_df: pd.DataFrame, fan_df: pd.DataFrame, anchor_year: int) -> dict[str, Any]:
    s = sum_df.set_index(["scenario", "year"])
    f = fan_df.set_index(["scenario", "year"])
    years = sorted(int(y) for y in sum_df["year"].unique())
    h_start, h_mid, h_end = years[0], years[-2], years[-1]
    return {
        "anchor_year": anchor_year,
        "h_start": h_start,
        "h_mid": h_mid,
        "h_end": h_end,
        "edp_h_mid_gdp_pct": round(float(s.loc[("edp_adjustment", h_mid), "gdp_real_yoy_pct"]), 3),
        "edp_h_mid_infl_pct": round(float(s.loc[("edp_adjustment", h_mid), "inflation_ro_pct"]), 3),
        "edp_h_mid_bal_pct": round(float(s.loc[("edp_adjustment", h_mid), "gov_bal_pct_gdp"]), 3),
        "edp_h_end_debt_pct": round(float(s.loc[("edp_adjustment", h_end), "gov_debt_pct_gdp"]), 3),
        "baseline_h_mid_gdp_pct": round(float(s.loc[("baseline", h_mid), "gdp_real_yoy_pct"]), 3),
        "baseline_h_mid_infl_pct": round(float(s.loc[("baseline", h_mid), "inflation_ro_pct"]), 3),
        "baseline_h_mid_bal_pct": round(float(s.loc[("baseline", h_mid), "gov_bal_pct_gdp"]), 3),
        "baseline_h_end_debt_pct": round(float(s.loc[("baseline", h_end), "gov_debt_pct_gdp"]), 3),
        "edp_h_end_p50_debt_pct": round(float(f.loc[("edp_adjustment", h_end), "p50"]), 3),
        "baseline_h_end_p50_debt_pct": round(float(f.loc[("baseline", h_end), "p50"]), 3),
    }


def _compute_deltas(prev_df: pd.DataFrame | None, curr_df: pd.DataFrame) -> dict[str, float]:
    if prev_df is None or prev_df.empty:
        return {}
    merged = curr_df.merge(prev_df, on=["scenario", "year"], suffixes=("_new", "_old"))
    if merged.empty:
        return {}
    years = sorted(int(y) for y in merged["year"].unique())
    h_mid, h_end = years[-2], years[-1]
    deltas: dict[str, float] = {}
    for sc in ("baseline", "edp_adjustment"):
        row_mid = merged[(merged["scenario"] == sc) & (merged["year"] == h_mid)]
        row_end = merged[(merged["scenario"] == sc) & (merged["year"] == h_end)]
        if not row_mid.empty:
            r = row_mid.iloc[0]
            deltas[f"{sc}_{h_mid}_gdp_pp"] = round(float(r["gdp_real_yoy_pct_new"] - r["gdp_real_yoy_pct_old"]), 3)
            deltas[f"{sc}_{h_mid}_infl_pp"] = round(float(r["inflation_ro_pct_new"] - r["inflation_ro_pct_old"]), 3)
            deltas[f"{sc}_{h_mid}_bal_pp"] = round(float(r["gov_bal_pct_gdp_new"] - r["gov_bal_pct_gdp_old"]), 3)
        if not row_end.empty:
            r = row_end.iloc[0]
            deltas[f"{sc}_{h_end}_debt_pp"] = round(float(r["gov_debt_pct_gdp_new"] - r["gov_debt_pct_gdp_old"]), 3)
    return deltas


def _write_vintage_and_summary(
    prev_sum_df: pd.DataFrame | None,
    fetch_manifest: dict[str, Any] | None,
) -> dict[str, Any]:
    a_df = pd.read_csv(PROCESSED_DIR / "ro_macro_annual.csv", index_col=0)
    q_df = pd.read_csv(PROCESSED_DIR / "ro_macro_quarterly.csv", index_col=0)
    qh_df = pd.read_csv(PROCESSED_DIR / "ro_qpm_historical_states.csv", index_col=0)
    sum_df = pd.read_csv(OUTPUT_DIR / "coupled_scenarios_summary.csv")
    fan_df = pd.read_csv(OUTPUT_DIR / "srdsf_fan_charts_percentiles.csv")
    zc_df = pd.read_csv(OUTPUT_DIR / "coupled_zero_checks.csv")

    anchor_year = detect_last_complete_year(a_df)
    last_qpm_q = detect_last_complete_qpm_quarter(qh_df)
    years = sorted(int(y) for y in sum_df["year"].unique())
    qpm_base = pd.read_csv(PROCESSED_DIR / "coupled_qpm_baseline.csv", index_col=0)

    now_utc = datetime.now(timezone.utc)
    q_num = (now_utc.month - 1) // 3 + 1
    latest_raw: dict[str, str | None] = {}
    if fetch_manifest:
        for grp in ("eurostat", "ecb"):
            for k, info in (fetch_manifest.get(grp) or {}).items():
                latest_raw[k] = info.get("max_time")

    metrics = _extract_key_metrics(sum_df, fan_df, anchor_year)
    deltas = _compute_deltas(prev_sum_df, sum_df)

    vintage: dict[str, Any] = {
        "generated_at_utc": now_utc.isoformat(),
        "generated_date": now_utc.strftime("%Y-%m-%d"),
        "refresh_quarter": f"{now_utc.year}Q{q_num}",
        "last_complete_year": anchor_year,
        "last_complete_qpm_quarter": last_qpm_q,
        "latest_quarterly_index": str(q_df.index.max()),
        "forecast_horizon": years,
        "qpm_horizon": [str(qpm_base.index[0]), str(qpm_base.index[-1])],
        "zero_checks_total": int(len(zc_df)),
        "zero_checks_passed": int((zc_df["status"] == "PASS").sum()),
        "max_zero_check_error": float(zc_df["abs_error"].max()),
        "latest_raw_periods": latest_raw,
        "key_metrics": metrics,
        "deltas_vs_previous": deltas,
    }

    (OUTPUT_DIR / "data_vintage.json").write_text(
        json.dumps(vintage, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    hist_path = OUTPUT_DIR / "refresh_history.json"
    history: list[dict[str, Any]] = []
    if hist_path.exists():
        try:
            history = json.loads(hist_path.read_text(encoding="utf-8"))
        except Exception:
            history = []
    history.append({
        "generated_at_utc": vintage["generated_at_utc"],
        "refresh_quarter": vintage["refresh_quarter"],
        "last_complete_year": anchor_year,
        "last_complete_qpm_quarter": last_qpm_q,
        "zero_checks": f"{vintage['zero_checks_passed']}/{vintage['zero_checks_total']}",
        "key_metrics": metrics,
    })
    history = history[-24:]
    hist_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")

    h_start, h_mid, h_end = years[0], years[-2], years[-1]
    lines = [
        f"## RO-FPP/QPM Quarterly Refresh Summary ({vintage['generated_date']} | {vintage['refresh_quarter']})",
        "",
        f"- **Anchor Year (complete ESA + BOP + Macro):** `{anchor_year}`",
        f"- **Latest Complete QPM Quarter:** `{last_qpm_q}` (Quarterly panel max: `{vintage['latest_quarterly_index']}`)",
        f"- **Forecast Horizon:** `{h_start}–{h_end}` (`{vintage['qpm_horizon'][0]}–{vintage['qpm_horizon'][1]}`)",
        f"- **Zero-Checks:** `{vintage['zero_checks_passed']} / {vintage['zero_checks_total']} PASS` (max abs error: `{vintage['max_zero_check_error']:.2e}`)",
        "",
        "| Metric | Baseline | EDP Consolidation |",
        "|---|---:|---:|",
        f"| Real GDP {h_mid} (%) | {metrics['baseline_h_mid_gdp_pct']:+.2f}% | {metrics['edp_h_mid_gdp_pct']:+.2f}% |",
        f"| HICP Inflation {h_mid} (%) | {metrics['baseline_h_mid_infl_pct']:.2f}% | {metrics['edp_h_mid_infl_pct']:.2f}% |",
        f"| ESA 2010 Fiscal Balance {h_mid} (% GDP) | {metrics['baseline_h_mid_bal_pct']:.2f}% | {metrics['edp_h_mid_bal_pct']:.2f}% |",
        f"| Public Debt {h_end} (% GDP) | {metrics['baseline_h_end_debt_pct']:.2f}% | {metrics['edp_h_end_debt_pct']:.2f}% |",
        f"| SRDSF MC Median {h_end} (% GDP) | {metrics['baseline_h_end_p50_debt_pct']:.2f}% | {metrics['edp_h_end_p50_debt_pct']:.2f}% |",
        "",
    ]
    if deltas:
        lines.append("### Revisions vs. Previous Run")
        for k, v in deltas.items():
            lines.append(f"- `{k}`: `{v:+.3f}`")
        lines.append("")
    if latest_raw:
        lines.append("### Latest Raw Periods (Eurostat & ECB)")
        for k in ("namq_10_gdp", "prc_hicp_midx", "prc_hicp_minr", "gov_10q_ggnfa", "gov_10q_ggdebt", "bop_c6_q", "eur_ron_avg_m"):
            if k in latest_raw:
                lines.append(f"- `{k}`: `{latest_raw[k]}`")
        lines.append("")

    (OUTPUT_DIR / "quarterly_refresh_summary.md").write_text("\n".join(lines), encoding="utf-8")
    return vintage


def run_quarterly_refresh(
    skip_fetch: bool = False,
    skip_pdf: bool = False,
    sync_onedrive: bool = False,
    run_tests: bool = True,
) -> dict[str, Any]:
    """Execută cap-coadă reîmprospătarea trimestrială a modelului RO-FPP/QPM."""
    prev_sum_df = _snapshot_previous_summary()

    print("=== [1/6] ETL Date Oficiale Eurostat & BCE ===")
    fetch_manifest: dict[str, Any] | None = None
    if not skip_fetch:
        fetch_manifest = run_fetch_all(fail_on_error=True)
    elif (RAW_DIR / "_fetch_manifest.json").exists():
        fetch_manifest = json.loads((RAW_DIR / "_fetch_manifest.json").read_text(encoding="utf-8"))

    run_build()
    export_master_workbook()

    print("\n=== [2/6] Estimare Econometrică & Stratul 1 FPP + SRDSF ===")
    run_all_fpp_scenarios()
    export_projections_workbook()

    print("\n=== [3/6] Stratul 2 QPM Trimestrial & PIB Potențial ===")
    run_all_qpm()
    export_qpm_workbook()

    print("\n=== [4/6] Cuplare Bidirecțională FPP↔QPM, Validare & Monte Carlo ===")
    run_all_phase4()
    export_phase4_workbook()

    vintage = _write_vintage_and_summary(prev_sum_df, fetch_manifest)

    print("\n=== [5/6] Diagnostic Research Paper, Rapoarte, PPTX, PDF & Website ===")
    run_all_paper_diagnostics(save=True)
    build_html_dashboard()
    exec_html = build_report_html()
    paper_html = build_research_paper_html()
    build_pptx_presentation()

    if not skip_pdf:
        render_html_to_pdf(exec_html, PDF_OUT_PATH)
        render_html_to_pdf(paper_html, PAPER_PDF_OUT)

    ga4_id = resolve_ga4_id()
    build_github_site(ga4_id=ga4_id)

    if sync_onedrive and PROJECT_ROOT.parent.exists() and PAPER_PDF_OUT.exists():
        dest = PROJECT_ROOT.parent / PAPER_PDF_OUT.name
        shutil.copy2(PAPER_PDF_OUT, dest)
        print(f"Research Paper PDF sincronizat în OneDrive: {dest}")

    if run_tests:
        print("\n=== [6/6] Suită Automată de Teste & Gating ===")
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=str(PROJECT_ROOT),
        )
        if proc.returncode != 0:
            raise SystemExit(proc.returncode)

    print(
        f"\nReîmprospătare trimestrială finalizată cu succes: "
        f"ancoră={vintage['last_complete_year']} | QPM={vintage['last_complete_qpm_quarter']} | "
        f"orizont={vintage['forecast_horizon'][0]}–{vintage['forecast_horizon'][-1]} | "
        f"Zero-Checks={vintage['zero_checks_passed']}/{vintage['zero_checks_total']}"
    )
    return vintage


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reîmprospătare trimestrială completă RO-FPP/QPM.")
    parser.add_argument("--skip-fetch", action="store_true", help="Sare descărcarea HTTP Eurostat/BCE.")
    parser.add_argument("--skip-pdf", action="store_true", help="Sare compilarea PDF prin Chrome Headless.")
    parser.add_argument("--sync-onedrive", action="store_true", help="Copiază Research Paper PDF în folderul părinte.")
    parser.add_argument("--no-tests", action="store_true", help="Nu rulează suita de teste unittest la final.")
    args = parser.parse_args()
    run_quarterly_refresh(
        skip_fetch=args.skip_fetch,
        skip_pdf=args.skip_pdf,
        sync_onedrive=args.sync_onedrive,
        run_tests=not args.no_tests,
    )
