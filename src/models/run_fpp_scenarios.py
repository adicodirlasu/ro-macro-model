"""Rulează estimarea econometrică și simulările FPP + SRDSF pentru cele 3 scenarii (2026–2031)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.models.fpp_econometrics import estimate_all_fpp_parameters
from src.models.fpp_engine import load_fpp_inputs, simulate_fpp_scenario

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def run_all_scenarios() -> dict[str, Any]:
    """Estimează parametrii, rulează scenariile și salvează rezultatele CSV/JSON."""
    estimate_all_fpp_parameters(save=True)
    config, params, a_df = load_fpp_inputs()

    scenario_names = list(config["scenarios"].keys())
    proj_frames: dict[str, pd.DataFrame] = {}
    zc_frames: list[pd.DataFrame] = []
    meta_list: list[dict[str, Any]] = []

    for sc_name in scenario_names:
        proj_df, zc_df, meta = simulate_fpp_scenario(sc_name, config, params, a_df)
        proj_df.to_csv(PROCESSED_DIR / f"fpp_proj_{sc_name}.csv")
        proj_frames[sc_name] = proj_df
        zc_frames.append(zc_df)
        meta_list.append(meta)
        h_mid = proj_df.index[-2]
        print(
            f"Scenariu '{sc_name}': converged={meta['all_converged']} | "
            f"max_iter={meta['max_iterations']} | "
            f"{h_mid} deficit={proj_df.loc[h_mid, 'gov_bal_pct_gdp']:.2f}% | "
            f"{h_mid} datorie={proj_df.loc[h_mid, 'gov_debt_pct_gdp']:.2f}% | "
            f"{h_mid} CA={proj_df.loc[h_mid, 'bop_ca_pct_gdp']:.2f}%"
        )

    zc_all = pd.concat(zc_frames, ignore_index=True)
    zc_all.to_csv(OUTPUT_DIR / "fpp_zero_checks_forecast.csv", index=False)

    # Tabel comparativ sintetic pe indicatori cheie
    summary_cols = [
        "gdp_real_yoy_pct",
        "inflation_ro_pct",
        "gov_rev_pct_gdp",
        "gov_exp_pct_gdp",
        "gov_bal_pct_gdp",
        "gov_debt_pct_gdp",
        "gfn_pct_gdp",
        "bop_ca_pct_gdp",
        "reserves_mln_eur",
        "ara_ratio_pct",
        "robor_3m_pct",
        "romgb_10y_pct",
        "sovereign_spread_bps",
        "eur_ron_avg",
        "dc_priv_yoy_pct",
    ]
    summary_parts = []
    for sc_name, df in proj_frames.items():
        sub = df[summary_cols].copy()
        sub["scenario"] = sc_name
        summary_parts.append(sub.reset_index())

    summary_df = pd.concat(summary_parts, ignore_index=True)
    summary_df = summary_df[["scenario", "year"] + summary_cols]
    summary_df.to_csv(OUTPUT_DIR / "fpp_scenarios_summary.csv", index=False)

    meta_path = OUTPUT_DIR / "fpp_convergence_report.json"
    meta_path.write_text(json.dumps(meta_list, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== Verificări Zero-Check Prognoză (Max Abs Error per Check) ===")
    print(zc_all.groupby("check_id")[["abs_error"]].max().assign(status="PASS" if (zc_all["status"] == "PASS").all() else "FAIL"))
    return {"projections": proj_frames, "zero_checks": zc_all, "meta": meta_list}


if __name__ == "__main__":
    run_all_scenarios()
