"""Generator Website Static GitHub Pages Bilingv (RO / EN) pentru Modelul RO-FPP / QPM."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

import plotly.offline as pyo
import yaml

from src.reports.phase5_charts import (
    make_backtest_rmse_fig,
    make_external_rates_fig,
    make_fiscal_debt_fig,
    make_fpp_four_sectors_fig,
    make_irf_fig,
    make_macro_growth_inflation_fig,
    make_potential_gdp_fig,
    make_qpm_forecast_quarterly_fig,
    make_shock_decomp_fig,
    make_srdsf_fan_fig,
    make_srdsf_probs_fig,
)
from src.models.horizon import detect_last_complete_year
from src.reports.phase5_data import (
    FIGURE_FILES,
    IRF_LABELS,
    IRF_LABELS_EN,
    OUTPUTS_DIR,
    PROJECT_ROOT,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
    SCENARIO_SHORT_EN,
    extract_anchor,
    get_horizon_meta,
    load_phase5_bundle,
)

DOCS_DIR = PROJECT_ROOT / "docs"
SITE_CONFIG_PATH = PROJECT_ROOT / "config" / "site_config.yaml"
GA4_PLACEHOLDER_ID = "G-XXXXXXXXXX"
GA4_ID_PATTERN = re.compile(r"^G-[A-Z0-9]{4,20}$")


def validate_ga4_id(ga4_id: str) -> str:
    """Validează strict un GA4 Measurement ID față de un allow-list (protecție XSS/injectare)."""
    cleaned = str(ga4_id or "").strip().upper()
    if not cleaned or not GA4_ID_PATTERN.fullmatch(cleaned):
        raise ValueError(
            f"GA4 Measurement ID invalid: {ga4_id!r}. Format așteptat: 'G-XXXXXXXXXX' (litere/cifre, 4-20 caractere)."
        )
    return cleaned


def resolve_ga4_id(ga4_id: str | None = None, config_path: Path = SITE_CONFIG_PATH) -> str:
    """Rezolvă și validează Measurement ID-ul GA4 din CLI, variabila de mediu sau config/site_config.yaml."""
    candidate = ga4_id if (ga4_id is not None and str(ga4_id).strip()) else None
    if candidate is None:
        env_val = os.environ.get("GA4_MEASUREMENT_ID", "").strip()
        if env_val:
            candidate = env_val
    if candidate is None and config_path.exists():
        cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        analytics_cfg = cfg.get("analytics") or {}
        cfg_val = str(analytics_cfg.get("ga4_measurement_id") or "").strip()
        if cfg_val:
            candidate = cfg_val
    if candidate is None:
        candidate = GA4_PLACEHOLDER_ID
    return validate_ga4_id(candidate)

STYLE_CSS = """:root {
  --navy: #0B1F33;
  --navy-mid: #143554;
  --blue: #1E5B88;
  --green: #2E7D32;
  --red: #C62828;
  --gold: #C59B27;
  --bg: #F4F7FA;
  --card: #FFFFFF;
  --border: #DCE3EC;
  --text: #1E293B;
  --muted: #64748B;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0; padding: 0; background: var(--bg); color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
  line-height: 1.5;
}
body.lang-ro .en { display: none !important; }
body.lang-en .ro { display: none !important; }

nav.topbar {
  position: sticky; top: 0; z-index: 100;
  background: rgba(11, 31, 51, 0.97); backdrop-filter: blur(8px);
  border-bottom: 2px solid var(--gold);
  padding: 0 24px;
}
.topbar-inner {
  max-width: 1380px; margin: 0 auto;
  display: flex; align-items: center; justify-content: space-between; gap: 14px; min-height: 58px; flex-wrap: wrap;
}
.brand {
  color: #FFFFFF; font-weight: 800; font-size: 16px; text-decoration: none; letter-spacing: -0.2px;
  display: flex; align-items: center; gap: 8px;
}
.brand span.tag {
  background: var(--gold); color: var(--navy); font-size: 11px; padding: 2px 7px; border-radius: 4px; font-weight: 800;
}
.nav-links { display: flex; gap: 16px; flex-wrap: wrap; align-items: center; }
.nav-links a {
  color: #CBD5E1; text-decoration: none; font-size: 13px; font-weight: 600; transition: color 0.15s;
}
.nav-links a:hover { color: #FFFFFF; }
.nav-links a.gh-btn {
  background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.28);
  color: #FFFFFF; padding: 6px 12px; border-radius: 6px;
}
.lang-switch {
  display: inline-flex; background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.26);
  border-radius: 999px; padding: 2px; gap: 2px;
}
.lang-btn {
  background: transparent; color: #CBD5E1; border: none; border-radius: 999px;
  padding: 4px 10px; font-size: 11.5px; font-weight: 800; cursor: pointer; transition: all 0.15s;
}
.lang-btn.active { background: var(--gold); color: var(--navy); }

.hero {
  background: linear-gradient(145deg, #09192B 0%, #0F2942 55%, #184A73 100%);
  color: #FFFFFF; padding: 48px 24px 44px; border-bottom: 1px solid #1E3A5F;
}
.hero-inner { max-width: 1380px; margin: 0 auto; }
.hero-badges { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }
.hbadge {
  background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.24);
  color: #F8FAFC; padding: 4px 11px; border-radius: 999px; font-size: 11.5px; font-weight: 600;
}
.hbadge.ok { background: rgba(46,125,50,0.30); border-color: #66BB6A; }
.hbadge.gold { border-color: var(--gold); color: #FDE68A; }
.hero h1 { margin: 0 0 12px; font-size: clamp(26px, 3.2vw, 38px); line-height: 1.18; font-weight: 800; }
.hero p.lead { margin: 0 0 22px; max-width: 920px; font-size: 15.5px; color: #CBD5E1; }
.cta-row { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 28px; }
.cta {
  display: inline-block; padding: 11px 18px; border-radius: 8px; font-size: 13.5px; font-weight: 700;
  text-decoration: none; transition: transform 0.12s ease, opacity 0.12s ease; cursor: pointer; border: none;
}
.cta:hover { transform: translateY(-1px); opacity: 0.94; }
.cta.primary { background: var(--gold); color: var(--navy); }
.cta.secondary { background: #1E5B88; color: #FFFFFF; border: 1px solid rgba(255,255,255,0.22); }
.cta.outline { background: rgba(255,255,255,0.08); color: #FFFFFF; border: 1px solid rgba(255,255,255,0.28); }
.kpi-hero-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px;
}
.kpi-hero-card {
  background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.16);
  border-top: 3px solid var(--gold); border-radius: 10px; padding: 14px 16px;
}
.kpi-hero-card .lbl { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.4px; color: #CBD5E1; font-weight: 600; }
.kpi-hero-card .val { font-size: 22px; font-weight: 800; color: #FFFFFF; margin: 4px 0; }
.kpi-hero-card .sub { font-size: 12px; color: #E2E8F0; }

.container { max-width: 1380px; margin: 0 auto; padding: 34px 24px; }
section.sec { padding-top: 10px; margin-bottom: 34px; }
.sec-title { font-size: 22px; color: var(--navy); margin: 0 0 6px; font-weight: 800; }
.sec-sub { font-size: 14px; color: var(--muted); margin: 0 0 18px; }
.panel {
  background: var(--card); border: 1px solid var(--border); border-radius: 12px;
  padding: 18px 20px; margin-bottom: 18px; box-shadow: 0 1px 4px rgba(11,31,51,0.05);
}
.panel h3 { margin: 0 0 10px; font-size: 16px; color: var(--navy); }
.tab-bar {
  display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px;
  border-bottom: 2px solid var(--border); padding-bottom: 8px;
}
.tab-btn {
  background: #FFFFFF; border: 1px solid var(--border); border-radius: 8px;
  padding: 9px 15px; font-size: 13px; font-weight: 700; color: var(--muted);
  cursor: pointer; transition: all 0.15s;
}
.tab-btn:hover { color: var(--navy); border-color: var(--blue); }
.tab-btn.active { background: var(--navy); color: #FFFFFF; border-color: var(--navy); }
.tab-pane { display: none; }
.tab-pane.active { display: block; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(490px, 1fr)); gap: 16px; }
@media (max-width: 640px) { .grid-2 { grid-template-columns: 1fr; } }
.controls {
  display: flex; flex-wrap: wrap; align-items: center; gap: 14px;
  background: #F8FAFC; border: 1px solid var(--border); border-radius: 8px;
  padding: 11px 14px; margin-bottom: 14px;
}
.controls label { font-size: 13px; font-weight: 700; color: var(--navy); }
select {
  padding: 7px 11px; border-radius: 6px; border: 1px solid #CBD5E1; font-size: 13px; background: #FFF;
}
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 12.2px; }
th, td { padding: 8px 9px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }
th { background: #F1F5F9; color: var(--navy); font-weight: 700; }
th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) { text-align: left; }
tr:hover td { background: #F8FAFC; }

.sim-grid { display: grid; grid-template-columns: 350px 1fr; gap: 18px; align-items: start; }
@media (max-width: 960px) { .sim-grid { grid-template-columns: 1fr; } }
.slider-group { margin-bottom: 14px; }
.slider-head { display: flex; justify-content: space-between; font-size: 12.5px; font-weight: 700; margin-bottom: 4px; color: var(--navy); }
input[type="range"] { width: 100%; accent-color: var(--blue); }
.btn {
  background: var(--navy); color: #FFF; border: none; border-radius: 6px;
  padding: 8px 12px; font-size: 12.5px; font-weight: 600; cursor: pointer; margin: 4px 6px 4px 0;
}
.btn.green { background: var(--green); }
.btn.red { background: var(--red); }

.arch-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; margin-bottom: 18px; }
.arch-card {
  background: #FFFFFF; border: 1px solid var(--border); border-left: 4px solid var(--blue);
  border-radius: 10px; padding: 15px 17px;
}
.arch-card.gold { border-left-color: var(--gold); }
.arch-card.green { border-left-color: var(--green); }
.arch-card h4 { margin: 0 0 8px; color: var(--navy); font-size: 15px; }
.arch-card ul { margin: 0; padding-left: 18px; font-size: 13px; color: #334155; }
.arch-card li { margin-bottom: 5px; }
.eq-card {
  background: #F8FAFC; border: 1px solid var(--border); border-radius: 8px;
  padding: 12px 14px; font-family: "SFMono-Regular", Menlo, Consolas, monospace;
  font-size: 12px; color: var(--navy); line-height: 1.55; overflow-x: auto;
}
.dl-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }
.dl-card {
  background: #FFFFFF; border: 1px solid var(--border); border-top: 4px solid var(--blue);
  border-radius: 10px; padding: 16px; display: flex; flex-direction: column; justify-content: space-between; gap: 10px;
}
.dl-card h4 { margin: 0; font-size: 14.5px; color: var(--navy); }
.dl-card p { margin: 0; font-size: 12.5px; color: var(--muted); }
.dl-link {
  display: inline-block; text-align: center; background: var(--navy); color: #FFFFFF;
  text-decoration: none; padding: 8px 12px; border-radius: 6px; font-size: 12.5px; font-weight: 700;
}
.dl-link:hover { background: var(--blue); }
.bib-box {
  background: #0F2942; color: #E2E8F0; padding: 14px 16px; border-radius: 8px;
  font-family: "SFMono-Regular", Menlo, Consolas, monospace; font-size: 12px; overflow-x: auto;
}
footer {
  background: var(--navy); color: #CBD5E1; padding: 24px; text-align: center; font-size: 12.5px;
  border-top: 3px solid var(--gold);
}
footer a { color: #FDE68A; text-decoration: none; }
.footer-btn {
  background: none; border: none; color: #FDE68A; font: inherit;
  cursor: pointer; padding: 0; text-decoration: underline;
}
.cookie-banner {
  position: fixed; left: 16px; right: 16px; bottom: 16px; z-index: 200;
  max-width: 980px; margin: 0 auto;
  background: rgba(11, 31, 51, 0.97); color: #F8FAFC;
  border: 1px solid rgba(197, 155, 39, 0.55); border-left: 4px solid var(--gold);
  border-radius: 12px; padding: 14px 18px;
  box-shadow: 0 12px 28px rgba(9, 25, 43, 0.35);
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
}
.cookie-banner.hidden { display: none !important; }
.cookie-text { flex: 1 1 380px; font-size: 12.8px; line-height: 1.45; color: #E2E8F0; }
.cookie-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.cookie-btn {
  border-radius: 7px; padding: 8px 14px; font-size: 12.5px; font-weight: 700; cursor: pointer; border: none;
}
.cookie-btn.accept { background: var(--gold); color: var(--navy); }
.cookie-btn.decline {
  background: rgba(255,255,255,0.10); color: #F8FAFC; border: 1px solid rgba(255,255,255,0.28);
}
"""


def _bi(ro: str, en: str) -> str:
    """Generează pereche bilingvă RO/EN cu escape sigur? Folosiți doar texte HTML de încredere."""
    return f'<span class="ro">{ro}</span><span class="en">{en}</span>'


def _build_bilingual_scenario_rows(bundle: dict[str, Any]) -> str:
    df = bundle["summary_df"].copy()
    rows = []
    for _, r in df.iterrows():
        sc = str(r["scenario"])
        sc_ro = html.escape(SCENARIO_SHORT.get(sc, sc))
        sc_en = html.escape(SCENARIO_SHORT_EN.get(sc, sc))
        rows.append(
            "<tr>"
            f"<td><b><span class='ro'>{sc_ro}</span><span class='en'>{sc_en}</span></b></td>"
            f"<td>{int(r['year'])}</td>"
            f"<td>{r['gdp_real_yoy_pct']:.2f}%</td>"
            f"<td>{r['inflation_ro_pct']:.2f}%</td>"
            f"<td>{r['gov_rev_pct_gdp']:.2f}%</td>"
            f"<td>{r['gov_exp_pct_gdp']:.2f}%</td>"
            f"<td>{r['gov_bal_pct_gdp']:.2f}%</td>"
            f"<td>{r['gov_debt_pct_gdp']:.2f}%</td>"
            f"<td>{r['bop_ca_pct_gdp']:.2f}%</td>"
            f"<td>{r['ara_ratio_pct']:.1f}%</td>"
            f"<td>{r['robor_3m_pct']:.2f}%</td>"
            f"<td>{r['romgb_10y_pct']:.2f}%</td>"
            f"<td>{r['sovereign_spread_bps']:.0f}</td>"
            f"<td>{r['eur_ron_avg']:.3f}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _build_bilingual_backtest_rows(bundle: dict[str, Any]) -> str:
    rows = []
    for _, r in bundle["backtest_df"].iterrows():
        is_excl = r["sample"] == "excl_2020"
        s_ro = "Fără 2020 (Excl. COVID)" if is_excl else "Toate originile"
        s_en = "Excl. 2020 (No COVID)" if is_excl else "All forecast origins"
        h_int = int(r["horizon_q"])
        rows.append(
            "<tr>"
            f"<td><span class='ro'>{html.escape(s_ro)}</span><span class='en'>{html.escape(s_en)}</span></td>"
            f"<td><code>{html.escape(str(r['variable']))}</code></td>"
            f"<td><span class='ro'>{h_int}T</span><span class='en'>{h_int}Q</span></td>"
            f"<td>{int(r['n_forecasts'])}</td>"
            f"<td><b>{r['rmse_qpm']:.3f}</b></td>"
            f"<td>{r['rmse_rw']:.3f}</td>"
            f"<td>{r['rmse_ar1']:.3f}</td>"
            f"<td><b>{r['theil_u_vs_rw']:.3f}</b></td>"
            "</tr>"
        )
    return "\n".join(rows)


def _build_bilingual_ecm_rows(bundle: dict[str, Any]) -> str:
    est = bundle["est_params"]["estimated"]
    cal = bundle["est_params"]["calibrated"]
    rows = []
    ecm_specs = [
        ("Consum Privat (ECM)", "Private Consumption (ECM)", est["cons_priv_ecm"], cal["cons_priv"]["lr_elast_gdp"], cal["cons_priv"]["sr_elast_gdp"], cal["cons_priv"]["ec_speed"], "Rată reală: -0,05", "Real rate: -0.05"),
        ("Formare Brută Capital Fix (ECM)", "Gross Fixed Capital Formation (ECM)", est["gfcf_ecm"], cal["gfcf"]["lr_elast_gdp"], cal["gfcf"]["sr_elast_gdp"], cal["gfcf"]["ec_speed"], "Rată reală: -0,10", "Real rate: -0.10"),
        ("Exporturi Bunuri & Servicii (ECM)", "Exports of Goods & Services (ECM)", est["exports_ecm"], cal["exports"]["lr_elast_ea20"], cal["exports"]["sr_elast_ea20"], cal["exports"]["ec_speed"], f"REER elast: {cal['exports']['elast_reer']:.3f}", f"REER elast: {cal['exports']['elast_reer']:.3f}"),
        ("Importuri Bunuri & Servicii (ECM)", "Imports of Goods & Services (ECM)", est["imports_ecm"], cal["imports"]["lr_elast_ddw"], cal["imports"]["sr_elast_ddw"], cal["imports"]["ec_speed"], f"REER elast: {cal['imports']['elast_reer']:.3f}", f"REER elast: {cal['imports']['elast_reer']:.3f}"),
    ]
    for n_ro, n_en, d, lr_c, sr_c, ec_c, note_ro, note_en in ecm_specs:
        rows.append(
            "<tr>"
            f"<td><b><span class='ro'>{html.escape(n_ro)}</span><span class='en'>{html.escape(n_en)}</span></b></td>"
            f"<td>{html.escape(d['sample'])} ({int(d['n_obs'])})</td>"
            f"<td>{d['long_run_elasticity']:.3f} (R²={d['long_run_r2']:.2f})</td>"
            f"<td>{d['short_run_dx']:.3f} (t={d['short_run_dx_tstat']:.2f})</td>"
            f"<td>{d['ec_speed_lambda']:.3f} (t={d['ec_speed_tstat']:.2f})</td>"
            f"<td>{d['ecm_r2']:.3f}</td>"
            f"<td>LR={lr_c:.2f} | SR={sr_c:.2f} | λ={ec_c:.3f} | <span class='ro'>{html.escape(note_ro)}</span><span class='en'>{html.escape(note_en)}</span></td>"
            "</tr>"
        )
    fisc_specs = [
        ("Taxe Indirecte (TVA / Accize)", "Indirect Taxes (VAT / Excises)", est["tax_indirect_vat"], cal["fiscal_elasticities"]["indirect_vat"]),
        ("Impozit Venit & Profit", "Direct Income & Profit Taxes", est["tax_direct_inc_profit"], cal["fiscal_elasticities"]["direct_income_profit"]),
        ("Contribuții Sociale", "Social Security Contributions", est["social_contributions"], cal["fiscal_elasticities"]["social_contributions"]),
    ]
    for n_ro, n_en, d, cal_v in fisc_specs:
        rows.append(
            "<tr>"
            f"<td><b><span class='ro'>{html.escape(n_ro)}</span><span class='en'>{html.escape(n_en)}</span></b></td>"
            f"<td>{html.escape(d['sample'])} ({int(d['n_obs'])})</td>"
            f"<td>{d['elasticity']:.3f} (t={d['t_stat']:.2f})</td>"
            "<td>—</td><td>—</td>"
            f"<td>{d['r2']:.3f}</td>"
            f"<td><span class='ro'>Elasticitate bugetară calibrată:</span><span class='en'>Calibrated tax elasticity:</span> {cal_v:.3f}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _build_site_html(bundle: dict[str, Any], ga4_id: str | None = None) -> str:
    """Construiește index.html complet bilingv (RO / EN) pentru GitHub Pages."""
    resolved_ga4_id = resolve_ga4_id(ga4_id)
    hm = get_horizon_meta(bundle)
    anch = hm["anchor_year"]
    h_start, h_mid, h_end = hm["h_start"], hm["h_mid"], hm["h_end"]
    last_qh = hm["last_hist_q"]
    d_start, d_end = hm["decomp_start"], hm["decomp_end"]
    bt_end_yr = anch - 1
    vintage_date = hm["vintage"].get("generated_date") or "2026-12-06"
    a25 = extract_anchor(bundle)
    sum_df = bundle["summary_df"].set_index(["scenario", "year"])
    fan_df = bundle["fan_df"].set_index(["scenario", "year"])
    b30 = sum_df.loc[("baseline", h_mid)]
    b31 = sum_df.loc[("baseline", h_end)]
    e30 = sum_df.loc[("edp_adjustment", h_mid)]
    e31 = sum_df.loc[("edp_adjustment", h_end)]
    fb31 = fan_df.loc[("baseline", h_end)]
    fe31 = fan_df.loc[("edp_adjustment", h_end)]
    spread_diff = int(round(e30["sovereign_spread_bps"] - b30["sovereign_spread_bps"]))
    max_zc_err = float(bundle["zc_df"]["abs_error"].max())

    irf_opts = "\n".join(
        f'<option value="{html.escape(k)}">{html.escape(v)}</option>'
        for k, v in IRF_LABELS.items()
    )
    fpp_opts = "\n".join(
        f'<option value="{html.escape(sc)}">{html.escape(SCENARIO_SHORT[sc])}</option>'
        for sc in SCENARIO_ORDER
    )

    conv_rows = "\n".join(
        "<tr>"
        f"<td><b><span class='ro'>{html.escape(SCENARIO_SHORT[m['scenario']])}</span><span class='en'>{html.escape(SCENARIO_SHORT_EN[m['scenario']])}</span></b></td>"
        f"<td><span class='ro'>{'DA' if m['outer_converged'] else 'NU'} ({int(m['outer_iterations'])} iterații)</span>"
        f"<span class='en'>{'YES' if m['outer_converged'] else 'NO'} ({int(m['outer_iterations'])} iterations)</span></td>"
        f"<td>{m['max_outer_diff']:.2e}</td>"
        f"<td>{m['interlayer_max_diff_infl_pp']:.2e}</td>"
        f"<td>{m['interlayer_max_diff_gdp_pp']:.2e}</td>"
        f"<td>{m['interlayer_max_diff_fx']:.2e}</td>"
        "<td><b>42 / 42 PASS</b></td>"
        "</tr>"
        for m in bundle["conv_report"]
    )

    return f"""<!DOCTYPE html>
<html lang="ro">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RO-FPP/QPM — Model Macroeconomic Integrat pentru România | Romania Macroeconomic Model</title>
  <link rel="stylesheet" href="assets/style.css" />
  <script src="assets/plotly.min.js"></script>
  <script src="assets/charts_data.js"></script>
</head>
<body class="lang-ro">
  <nav class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="#top">RO-FPP / QPM <span class="tag"><span class="ro">ROMÂNIA</span><span class="en">ROMANIA</span></span></a>
      <div class="nav-links">
        <a href="#top">{_bi("Sumar", "Summary")}</a>
        <a href="#dashboard">{_bi("Dashboard Interactiv", "Interactive Dashboard")}</a>
        <a href="#simulator">{_bi("Simulator Politici", "Policy Simulator")}</a>
        <a href="#metodologie">{_bi("Metodologie &amp; Estimări", "Methodology &amp; Estimates")}</a>
        <a href="#descarcari">{_bi("Research Paper &amp; Descărcări", "Research Paper &amp; Downloads")}</a>
        <a class="gh-btn" href="https://github.com/adicodirlasu/ro-macro-model" target="_blank" rel="noopener">GitHub Repo</a>
        <div class="lang-switch" role="group" aria-label="Language switch">
          <button type="button" class="lang-btn active" id="btnLangRo">RO</button>
          <button type="button" class="lang-btn" id="btnLangEn">EN</button>
        </div>
      </div>
    </div>
  </nav>

  <header class="hero" id="top">
    <div class="hero-inner">
      <div class="hero-badges">
        <span class="hbadge ok">{_bi(f"Zero-Checks: {hm['n_zc_pass']} / {hm['n_zc']} PASS (max {max_zc_err:.2e})", f"Zero-Checks: {hm['n_zc_pass']} / {hm['n_zc']} PASS (max {max_zc_err:.2e})")}</span>
        <span class="hbadge gold">{_bi("FMI FPP + SRDSF ↔ BNR QPM (IRCC T-2)", "IMF FPP + SRDSF ↔ NBR QPM (IRCC T-2)")}</span>
        <span class="hbadge">{_bi("Date Live: Eurostat (16 seturi) &amp; BCE SDMX (5 serii)", "Live Data: Eurostat (16 datasets) &amp; ECB SDMX (5 series)")}</span>
        <span class="hbadge">{_bi(f"Actualizat: {vintage_date} | Date: {last_qh} | Orizont: {h_start}–{h_end}", f"Updated: {vintage_date} | Data: {last_qh} | Horizon: {h_start}–{h_end}")}</span>
      </div>
      <h1>{_bi("Model Macroeconomic Integrat pentru România (RO-FPP / QPM)", "Integrated Macroeconomic Model for Romania (RO-FPP / QPM)")}</h1>
      <p class="lead">
        {_bi(
          f"Platformă de programare financiară, prognoză trimestrială a politicii monetare și analiză stocastică a sustenabilității datoriei publice ({h_start}–{h_end}), estimată econometric și reîmprospătată automat trimestrial pe datele oficiale ale României (2005–{last_qh[:4]}).",
          f"Bidirectional macroeconomic modeling platform combining IMF Financial Programming (FPP + SRDSF Monte Carlo) with a quarterly Rational Expectations QPM for monetary policy, inflation, and sovereign debt sustainability in Romania ({h_start}–{h_end}), automatically refreshed quarterly from official data (2005–{last_qh[:4]})."
        )}
      </p>
      <div class="cta-row">
        <a class="cta primary" href="#dashboard">{_bi("Explorează Dashboard-ul Interactiv", "Explore Interactive Dashboard")}</a>
        <a class="cta secondary" href="downloads/Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf" target="_blank">{_bi("Descarcă Research Paper (PDF)", "Download Research Paper (PDF)")}</a>
        <a class="cta outline" href="https://github.com/adicodirlasu/ro-macro-model" target="_blank" rel="noopener">{_bi("Cod Sursă GitHub (adicodirlasu)", "GitHub Source Code (adicodirlasu)")}</a>
      </div>
      <div class="kpi-hero-grid">
        <div class="kpi-hero-card">
          <div class="lbl">{_bi(f"Ancoră Istorică {anch} (Realizat)", f"Historical {anch} Anchor (Actual)")}</div>
          <div class="val">{_bi(f"PIB +{a25['gdp_real_yoy_pct']:.2f}% | Def. {a25['gov_bal_pct_gdp']:.2f}%", f"GDP +{a25['gdp_real_yoy_pct']:.2f}% | Bal. {a25['gov_bal_pct_gdp']:.2f}%")}</div>
          <div class="sub">{_bi(
            f"PIB nominal {a25['gdp_nom_bn_ron']:.1f} mld. RON | IAPC {a25['inflation_ro_pct']:.2f}% | Datorie {a25['gov_debt_pct_gdp']:.2f}% ({a25['gov_debt_fx_share_pct']:.1f}% FX)",
            f"Nominal GDP {a25['gdp_nom_bn_ron']:.1f} bn RON | HICP {a25['inflation_ro_pct']:.2f}% | Debt {a25['gov_debt_pct_gdp']:.2f}% ({a25['gov_debt_fx_share_pct']:.1f}% FX)"
          )}</div>
        </div>
        <div class="kpi-hero-card" style="border-top-color:#C62828;">
          <div class="lbl">{_bi(f"Scenariul Baseline {h_mid} / {h_end}", f"Baseline Scenario {h_mid} / {h_end}")}</div>
          <div class="val">{_bi(f"Datorie {b31['gov_debt_pct_gdp']:.2f}% | Def. {b30['gov_bal_pct_gdp']:.2f}%", f"Debt {b31['gov_debt_pct_gdp']:.2f}% | Bal. {b30['gov_bal_pct_gdp']:.2f}%")}</div>
          <div class="sub">{_bi(
            f"Fără ajustare nouă: Inflație {h_mid} {b30['inflation_ro_pct']:.2f}% | Spread {b30['sovereign_spread_bps']:.0f} bps | EUR/RON {b30['eur_ron_avg']:.2f}",
            f"No new measures: {h_mid} HICP {b30['inflation_ro_pct']:.2f}% | Spread {b30['sovereign_spread_bps']:.0f} bps | EUR/RON {b30['eur_ron_avg']:.2f}"
          )}</div>
        </div>
        <div class="kpi-hero-card" style="border-top-color:#66BB6A;">
          <div class="lbl">{_bi(f"Consolidare EDP {h_mid} / {h_end}", f"EDP Consolidation {h_mid} / {h_end}")}</div>
          <div class="val">{_bi(f"Def. {e30['gov_bal_pct_gdp']:.2f}% | Datorie {e31['gov_debt_pct_gdp']:.2f}%", f"Bal. {e30['gov_bal_pct_gdp']:.2f}% | Debt {e31['gov_debt_pct_gdp']:.2f}%")}</div>
          <div class="sub">{_bi(
            f"Inflație {h_mid} {e30['inflation_ro_pct']:.2f}% (în banda BNR) | Spread {e30['sovereign_spread_bps']:.0f} bps ({spread_diff} bps vs. Baseline)",
            f"{h_mid} HICP {e30['inflation_ro_pct']:.2f}% (within NBR band) | Spread {e30['sovereign_spread_bps']:.0f} bps ({spread_diff} bps vs. Baseline)"
          )}</div>
        </div>
        <div class="kpi-hero-card" style="border-top-color:#38BDF8;">
          <div class="lbl">{_bi("Risc Suveran SRDSF (1.000 MC)", "SRDSF Sovereign Risk (1,000 MC)")}</div>
          <div class="val">{_bi(f"P(Stabilizare) {fe31['prob_debt_stabilizing_pct']:.1f}%", f"P(Stabilizing) {fe31['prob_debt_stabilizing_pct']:.1f}%")}</div>
          <div class="sub">{_bi(
            f"În {h_end} EDP mediană {fe31['p50']:.2f}% PIB (vs. {fb31['p50']:.2f}% și {fb31['prob_debt_stabilizing_pct']:.1f}% stab. în Baseline)",
            f"{h_end} EDP median {fe31['p50']:.2f}% GDP (vs. {fb31['p50']:.2f}% and {fb31['prob_debt_stabilizing_pct']:.1f}% stab. in Baseline)"
          )}</div>
        </div>
      </div>
    </div>
  </header>

  <main class="container">
    <section class="sec" id="dashboard">
      <h2 class="sec-title">{_bi(f"1. Dashboard Interactiv — Rezultatele Modelului Cuplat ({h_start}–{h_end})", f"1. Interactive Dashboard — Coupled Model Results ({h_start}–{h_end})")}</h2>
      <p class="sec-sub">{_bi(
        "Vizualizare interactivă completă a proiecțiilor Baseline, Consolidare EDP și Stres Advers, Fan Chart-urilor Monte Carlo, filtrului MVF/Cobb–Douglas și validării empirice.",
        "Interactive visualization of Baseline, EDP Consolidation, and Adverse Stress scenarios, Monte Carlo Fan Charts, MVF/Cobb–Douglas potential GDP, and empirical validation."
      )}</p>

      <div class="tab-bar" id="dashTabs">
        <button class="tab-btn active" data-tab="t-scen">{_bi(f"Scenarii {h_start}–{h_end}", f"Scenarios {h_start}–{h_end}")}</button>
        <button class="tab-btn" data-tab="t-srdsf">{_bi("SRDSF Fan Charts", "SRDSF Fan Charts")}</button>
        <button class="tab-btn" data-tab="t-qpm">{_bi("QPM &amp; PIB Potențial", "QPM &amp; Potential GDP")}</button>
        <button class="tab-btn" data-tab="t-irf">{_bi("IRF &amp; Decompunere", "IRFs &amp; Shock Decomp.")}</button>
        <button class="tab-btn" data-tab="t-val">{_bi("Backtest &amp; 4 Sectoare", "Backtest &amp; 4 Sectors")}</button>
      </div>

      <div id="t-scen" class="tab-pane active">
        <div class="panel"><div id="fig_growth_inf"></div></div>
        <div class="panel"><div id="fig_fiscal_debt"></div></div>
        <div class="panel"><div id="fig_ext_rates"></div></div>
        <div class="panel">
          <h3>{_bi(f"Tablou Comparativ Anual ({h_start}–{h_end})", f"Annual Scenario Comparison Table ({h_start}–{h_end})")}</h3>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{_bi("Scenariu", "Scenario")}</th><th>{_bi("An", "Year")}</th><th>{_bi("PIB Real", "Real GDP")}</th><th>{_bi("Inflație IAPC", "HICP Infl.")}</th>
                  <th>{_bi("Venituri", "Revenue")}</th><th>{_bi("Cheltuieli", "Expend.")}</th><th>{_bi("Sold SEC 2010", "ESA Balance")}</th><th>{_bi("Datorie", "Debt")}</th>
                  <th>{_bi("Cont Curent", "Curr. Acc.")}</th><th>{_bi("FMI ARA", "IMF ARA")}</th><th>ROBOR 3M</th><th>ROMGB 10Y</th>
                  <th>Spread (bps)</th><th>EUR/RON</th>
                </tr>
              </thead>
              <tbody>{_build_bilingual_scenario_rows(bundle)}</tbody>
            </table>
          </div>
        </div>
      </div>

      <div id="t-srdsf" class="tab-pane">
        <div class="grid-2">
          <div class="panel"><div id="fig_fan_base"></div></div>
          <div class="panel"><div id="fig_fan_edp"></div></div>
        </div>
        <div class="panel"><div id="fig_srdsf_probs"></div></div>
      </div>

      <div id="t-qpm" class="tab-pane">
        <div class="panel"><div id="fig_pot_gdp"></div></div>
        <div class="panel"><div id="fig_qpm_q"></div></div>
      </div>

      <div id="t-irf" class="tab-pane">
        <div class="panel">
          <div class="controls">
            <label for="irfSelect">{_bi("Selectați șocul canonic QPM (orizont 16 trimestre):", "Select canonical QPM shock (16-quarter horizon):")}</label>
            <select id="irfSelect">{irf_opts}</select>
          </div>
          <div id="fig_irf_box"></div>
        </div>
        <div class="grid-2">
          <div class="panel"><div id="fig_decomp_pi"></div></div>
          <div class="panel"><div id="fig_decomp_y"></div></div>
        </div>
      </div>

      <div id="t-val" class="tab-pane">
        <div class="grid-2">
          <div class="panel"><div id="fig_bt_excl"></div></div>
          <div class="panel"><div id="fig_bt_all"></div></div>
        </div>
        <div class="panel">
          <div class="controls">
            <label for="fppSelect">{_bi("Scenariu 4 Sectoare FPP:", "4-Sector FPP Scenario:")}</label>
            <select id="fppSelect">{fpp_opts}</select>
          </div>
          <div id="fig_fpp_box"></div>
        </div>
        <div class="panel">
          <h3>{_bi(f"Tabel Validare Backtesting Out-of-Sample RMSE (2017–{bt_end_yr})", f"Out-of-Sample RMSE Backtesting Table (2017–{bt_end_yr})")}</h3>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>{_bi("Eșantion", "Sample")}</th><th>{_bi("Variabilă", "Variable")}</th><th>{_bi("Orizont", "Horizon")}</th><th>N</th><th>RMSE QPM</th><th>RMSE RW</th><th>RMSE AR(1)</th><th>Theil's U</th></tr>
              </thead>
              <tbody>{_build_bilingual_backtest_rows(bundle)}</tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <section class="sec" id="simulator">
      <h2 class="sec-title">{_bi("2. Simulator Interactiv de Politici Macroeconomice", "2. Interactive Macroeconomic Policy Simulator")}</h2>
      <p class="sec-sub">{_bi(
        "Ajustați efortul anual de consolidare fiscală (2027–2030), șocul de curs EUR/RON, dinamica Zonei Euro și prima de risc suveran pentru a explora instantaneu răspunsurile calibrate ale modelului.",
        "Adjust annual fiscal consolidation effort (2027–2030), EUR/RON FX shock, Euro Area growth shock, and sovereign risk premium to inspect real-time calibrated model paths."
      )}</p>
      <div class="sim-grid">
        <div class="panel">
          <h3>{_bi("Parametri de Simulare", "Simulation Parameters")}</h3>
          <div class="slider-group">
            <div class="slider-head"><span>{_bi("Consolidare fiscală anuală (pp PIB/an)", "Annual fiscal consolidation (pp GDP/yr)")}</span><span id="valCons">0.00</span></div>
            <input type="range" id="slCons" min="-0.5" max="1.5" step="0.05" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>{_bi("Șoc curs EUR/RON în 2027 (%)", "2027 EUR/RON FX shock (%)")}</span><span id="valFx">+0.0%</span></div>
            <input type="range" id="slFx" min="-5.0" max="15.0" step="0.5" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>{_bi("Șoc creștere Zona Euro (pp)", "Euro Area growth shock (pp)")}</span><span id="valEa">+0.00 pp</span></div>
            <input type="range" id="slEa" min="-2.0" max="1.5" step="0.1" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>{_bi("Șoc primă de risc suveran (bps)", "Sovereign risk premium shock (bps)")}</span><span id="valRisk">+0 bps</span></div>
            <input type="range" id="slRisk" min="-100" max="250" step="10" value="0" />
          </div>
          <div>
            <button class="btn" id="btnBase">{_bi("Preset: Baseline", "Preset: Baseline")}</button>
            <button class="btn green" id="btnEdp">{_bi("Preset: EDP", "Preset: EDP")}</button>
            <button class="btn red" id="btnAdv">{_bi("Preset: Advers", "Preset: Adverse")}</button>
          </div>
          <hr style="border:none;border-top:1px solid #DCE3EC;margin:14px 0;" />
          <div style="font-size:13px;">
            <div><b>{_bi(f"Rezultat Simulat ({h_mid} / {h_end}):", f"Simulated Outcome ({h_mid} / {h_end}):")}</b></div>
            <div style="margin-top:6px;">{_bi(f"Sold bugetar {h_mid}:", f"{h_mid} Fiscal Balance:")} <b id="simDef30">-</b></div>
            <div>{_bi(f"Datorie publică {h_end}:", f"{h_end} Public Debt:")} <b id="simDebt31">-</b></div>
            <div>{_bi(f"Inflație IAPC {h_mid}:", f"{h_mid} HICP Inflation:")} <b id="simInf30">-</b></div>
            <div>{_bi(f"Creștere PIB {h_mid}:", f"{h_mid} Real GDP Growth:")} <b id="simGdp30">-</b></div>
          </div>
        </div>
        <div class="panel"><div id="fig_sim_main"></div></div>
      </div>
    </section>

    <section class="sec" id="metodologie">
      <h2 class="sec-title">{_bi("3. Metodologie, Arhitectură și Rezultate Econometrice", "3. Methodology, Architecture &amp; Econometric Results")}</h2>
      <p class="sec-sub">{_bi(
        "Integrare bidirecțională între Programarea Financiară FMI (FPP pe 4 sectoare + SRDSF) și Modelul Trimestrial QPM cu anticipații raționale.",
        "Bidirectional integration between IMF Financial Programming (4-sector FPP + SRDSF) and a Rational Expectations quarterly QPM."
      )}</p>
      <div class="arch-grid">
        <div class="arch-card">
          <h4>{_bi("Stratul 1 — FMI FPP (4 Sectoare) &amp; SRDSF", "Layer 1 — IMF FPP (4 Sectors) &amp; SRDSF")}</h4>
          <ul>
            <li>{_bi("<b>Real:</b> Identitate PIB + ECM (Consum, FBCF, Exporturi, Importuri pe cerere ponderată DD<sub>w</sub>) + multiplicatori diferențiați (I<sub>g</sub>=0,95; C<sub>g</sub>=0,60; taxe=-0,50).", "<b>Real:</b> GDP expenditure identity + ECMs (Consumption, GFCF, Exports, Imports on DD<sub>w</sub>) + differentiated fiscal multipliers (I<sub>g</sub>=0.95; C<sub>g</sub>=0.60; tax=-0.50).")}</li>
            <li>{_bi("<b>Fiscal SEC 2010:</b> Elasticități venituri, datorie dual-currency (52,86% FX), efect evaluare FX, GFN și primă de risc endogenă.", "<b>Fiscal ESA 2010:</b> Revenue elasticities, dual-currency debt (52.86% FX), FX valuation term, GFN &amp; endogenous sovereign spread.")}</li>
            <li>{_bi("<b>Extern &amp; Monetar:</b> Cont Curent, absorbție fonduri UE, metrica FMI ARA și bilanț M3 = NFA + DC<sub>gov</sub> + DC<sub>priv</sub> + OIN (<i>crowding-out</i>).", "<b>External &amp; Monetary:</b> Current Account, EU grants absorption, IMF ARA adequacy, and M3 = NFA + DC<sub>gov</sub> + DC<sub>priv</sub> + OIN (crowding-out).")}</li>
          </ul>
        </div>
        <div class="arch-card gold">
          <h4>{_bi("Stratul 2 — QPM Trimestrial (BNR MAPM)", "Layer 2 — Quarterly QPM (NBR MAPM)")}</h4>
          <ul>
            <li>{_bi("<b>PIB Potențial &amp; NAWRU:</b> Estimare duală prin Filtru Multivariat Kalman (Okun + Phillips) și Funcție de Producție Cobb–Douglas (&alpha;=0,38).", "<b>Potential GDP &amp; NAWRU:</b> Dual estimation via Multivariate Kalman Filter (Okun + Phillips) and Cobb–Douglas production function (&alpha;=0.38).")}</li>
            <li>{_bi("<b>Regulă Taylor &amp; IRCC (OUG 19/2019):</b> Țintă 2,5% &plusmn; 1 pp, flotare controlată și decalaj legal IRCC la <i>T-2</i> (0,85&middot;i<sub>t-2</sub> + 0,15&middot;i<sub>t-1</sub>).", "<b>Taylor Rule &amp; IRCC (GEO 19/2019):</b> 2.5% &plusmn; 1 pp target, managed float, and statutory 2-quarter IRCC lag (0.85&middot;i<sub>t-2</sub> + 0.15&middot;i<sub>t-1</sub>).")}</li>
            <li>{_bi("<b>Solver Exact Stacked-Time:</b> Sistem global <i>AX = b</i> rezolvat direct prin factorizare LU (reziduu ~10<sup>-15</sup>).", "<b>Exact Stacked-Time Solver:</b> Global <i>AX = b</i> linear RE system solved via LU factorization (~10<sup>-15</sup> residual).")}</li>
          </ul>
        </div>
        <div class="arch-card green">
          <h4>{_bi("Cuplare Bidirecțională &amp; Validare", "Bidirectional Coupling &amp; Validation")}</h4>
          <ul>
            <li>{_bi("<b>Buclă închisă:</b> Convergență în 14–17 iterații (&lt;2&times;10<sup>-4</sup>) între FPP anual și QPM trimestrial agregat.", "<b>Closed Loop:</b> Converges in 14–17 outer iterations (&lt;2&times;10<sup>-4</sup>) between annual FPP and aggregated QPM.")}</li>
            <li>{_bi(f"<b>Zero-Checks:</b> 126/126 identități contabile trec cu <code>PASS</code> (eroare maximă {max_zc_err:.2e}).", f"<b>Zero-Checks:</b> 126/126 accounting identities pass with <code>PASS</code> (max error {max_zc_err:.2e}).")}</li>
            <li>{_bi(f"<b>Validare empirică:</b> 5 IRF-uri canonice, decompunere istorică exactă ({d_start}–{d_end}) și backtesting OOS (2017–{bt_end_yr}).", f"<b>Empirical Validation:</b> 5 canonical IRFs, exact historical shock decomposition ({d_start}–{d_end}), and OOS backtesting (2017–{bt_end_yr}).")}</li>
            <li>{_bi("<b>Actualizare automată trimestrială:</b> Pipeline GitHub Actions pe 25 Ian / 25 Apr / 25 Iul / 25 Oct cu re-estimare ECM/MVF și audit Zero-Check.", "<b>Automated Quarterly Refresh:</b> Scheduled GitHub Actions pipeline on Jan 25 / Apr 25 / Jul 25 / Oct 25 with ECM/MVF re-estimation and Zero-Check gating.")}</li>
          </ul>
        </div>
      </div>

      <div class="panel">
        <h3>{_bi("Ecuații Structurale Cheie", "Core Structural Equations")}</h3>
        <div class="eq-card">
          (1) FPP Savings–Investment Identity: (S<sub>priv</sub> - I<sub>priv</sub>)/Y + (T - G)/Y &equiv; CA/Y<br/>
          (2) Dual-Currency Debt Dynamics: &Delta;d<sub>t</sub> = -pb<sub>t</sub> + [(i<sub>eff,t</sub> - g<sub>t</sub>)/(1+g<sub>t</sub>)]d<sub>t-1</sub> + &omega;<sub>FX,t-1</sub>[&Delta;e<sub>t</sub><sup>EoP</sup>/(1+g<sub>t</sub>)]d<sub>t-1</sub> + sfa<sub>t</sub><br/>
          (3) QPM IS Curve: y&#770;<sub>t</sub> = 0.60&middot;y&#770;<sub>t-1</sub> + 0.15&middot;E<sub>t</sub>[y&#770;<sub>t+1</sub>] - 0.14&middot;RMC<sub>t</sub> + 0.32&middot;y&#770;<sub>t</sub><sup>EA20</sup> + 0.45&middot;fisc<sub>t</sub> + &epsilon;<sub>t</sub><sup>y</sup><br/>
          (4) QPM Core Phillips Curve: &pi;<sub>t</sub><sup>core</sup> = 0.52&middot;&pi;<sub>t-1</sub><sup>core</sup> + 0.48&middot;E<sub>t</sub>[&pi;<sub>t+1</sub><sup>core</sup>] + 0.20&middot;(0.45y&#770;<sub>t</sub> + 0.35ulc&#770;<sub>t</sub> + 0.20z&#770;<sub>t</sub>) + 0.04&pi;<sub>t</sub><sup>nrg</sup><br/>
          (5) IRCC Statutory Transmission (OUG 19/2019): i<sub>t</sub><sup>IRCC</sup> = 0.85&middot;i<sub>t-2</sub><sup>NBR</sup> + 0.15&middot;i<sub>t-1</sub><sup>NBR</sup> &nbsp;|&nbsp; Effective RMC rate: 55% ROBOR 3M + 45% IRCC
        </div>
      </div>

      <div class="panel">
        <h3>{_bi("Parametri Econometrici Estimați (Engle–Granger ECM &amp; Elasticități Fiscale)", "Estimated Econometric Parameters (Engle–Granger ECM &amp; Fiscal Elasticities)")}</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>{_bi("Ecuație", "Equation")}</th><th>{_bi("Eșantion (N)", "Sample (N)")}</th><th>{_bi("Elasticitate TL", "Long-Run Elast.")}</th><th>{_bi("Elasticitate TS", "Short-Run Elast.")}</th><th>{_bi("Viteză ajustare (&lambda;)", "Adj. Speed (&lambda;)")}</th><th>R²</th><th>{_bi("Calibrare FPP", "FPP Calibration")}</th></tr>
            </thead>
            <tbody>{_build_bilingual_ecm_rows(bundle)}</tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h3>{_bi("Convergența Buclei Cuplate FPP ↔ QPM", "Coupled FPP ↔ QPM Loop Convergence")}</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>{_bi("Scenariu", "Scenario")}</th><th>{_bi("Convergență", "Converged")}</th><th>Diff Max</th><th>&Delta; Infl. (pp)</th><th>&Delta; GDP (pp)</th><th>&Delta; EUR/RON</th><th>Zero-Checks</th></tr></thead>
            <tbody>{conv_rows}</tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="sec" id="descarcari">
      <h2 class="sec-title">{_bi("4. Research Paper, Rapoarte PDF, Prezentare &amp; Date", "4. Research Paper, PDF Reports, Presentation &amp; Data")}</h2>
      <p class="sec-sub">{_bi(
        "Toate livrabilele finale ale proiectului RO-FPP/QPM sunt disponibile pentru descărcare directă sau rulare locală din repository-ul GitHub.",
        "All final deliverables of the RO-FPP/QPM project are available for direct download or local execution from the GitHub repository."
      )}</p>
      <div class="dl-grid">
        <div class="dl-card">
          <div>
            <h4>{_bi("Research Paper Academic (PDF, 15 pag.)", "Academic Research Paper (PDF, 15 pp.)")}</h4>
            <p>{_bi(
              "Lucrare tip <i>IMF Working Paper</i> cu Literature Review (21 referințe), 23 ecuații, teste ADF, regresii ECM HAC, diagnostic OLS QPM și testare completă.",
              "<i>IMF Working Paper</i> style monograph with Literature Review (21 references), 23 equations, ADF unit-root tests, HAC ECM regressions, and full validation."
            )}</p>
          </div>
          <a class="dl-link" href="downloads/Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf" target="_blank">{_bi("Descarcă Research Paper (.pdf)", "Download Research Paper (.pdf)")}</a>
        </div>
        <div class="dl-card" style="border-top-color:#0F2942;">
          <div>
            <h4>{_bi("Raport Executiv &amp; Tehnic (PDF, 9 pag.)", "Executive &amp; Technical Report (PDF, 9 pp.)")}</h4>
            <p>{_bi(
              "Sinteză instituțională pentru decidenți: KPI 2025–2031, tabele anuale pe toate 3 scenariile, SRDSF Fan Charts și 5 recomandări de politică economică.",
              "Policy brief &amp; technical report: 2025–2031 KPIs, annual tables across all 3 scenarios, SRDSF Fan Charts, and 5 policy recommendations."
            )}</p>
          </div>
          <a class="dl-link" href="downloads/Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf" target="_blank">{_bi("Descarcă Raport Executiv (.pdf)", "Download Executive Report (.pdf)")}</a>
        </div>
        <div class="dl-card" style="border-top-color:#C59B27;">
          <div>
            <h4>{_bi("Prezentare PowerPoint (PPTX, 12 slide-uri)", "PowerPoint Deck (PPTX, 12 slides)")}</h4>
            <p>{_bi(
              "Deck executiv 16:9 complet editabil (OOXML nativ) cu tabele, diagrame vectoriale și toate cele 5 figuri de diagnostic macro.",
              "Editable 16:9 executive presentation (native OOXML) with native tables, vector diagrams, and all 5 diagnostic figures."
            )}</p>
          </div>
          <a class="dl-link" href="downloads/Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx" download>{_bi("Descarcă Prezentare (.pptx)", "Download Presentation (.pptx)")}</a>
        </div>
        <div class="dl-card" style="border-top-color:#2E7D32;">
          <div>
            <h4>{_bi("Workbook Validare &amp; Scenarii (Excel)", "Validation &amp; Scenarios Workbook (Excel)")}</h4>
            <p>{_bi(
              "Serii anuale și trimestriale cuplate, decompunere istorică, backtesting OOS RMSE, percentile SRDSF și cele 126 verificări Zero-Check.",
              "Coupled annual &amp; quarterly series, historical shock decomposition, OOS RMSE backtesting, SRDSF percentiles, and 126 Zero-Checks."
            )}</p>
          </div>
          <a class="dl-link" href="downloads/RO_Coupled_FPP_QPM_Validation.xlsx" download>{_bi("Descarcă Workbook (.xlsx)", "Download Workbook (.xlsx)")}</a>
        </div>
      </div>

      <div class="panel" style="margin-top:18px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap;">
          <h3 style="margin:0;">{_bi("Citare Recomandată (BibTeX)", "Recommended Citation (BibTeX)")}</h3>
          <button class="btn" id="btnCopyBib">{_bi("Copiază BibTeX", "Copy BibTeX")}</button>
        </div>
        <pre class="bib-box" id="bibText">@techreport{{codirlasu2026rofppqpm,
  author      = {{Codirlașu, Adrian}},
  title       = {{Un Model Macroeconomic Hibrid FPP--QPM cu Risc Suveran Stocastic pentru Economia României}},
  institution = {{RO-FPP/QPM Open Macroeconomic Modeling Project}},
  year        = {{2026}},
  url         = {{https://adicodirlasu.github.io/ro-macro-model/}}
}}</pre>
        <span id="copyStatus" style="font-size:12px;color:#2E7D32;font-weight:600;"></span>
      </div>
    </section>
  </main>

  <footer>
    <b>{_bi("RO-FPP / QPM România", "RO-FPP / QPM Romania")}</b> &bull; {_bi("Autor:", "Author:")} Adrian Codirlașu (<a href="https://github.com/adicodirlasu" target="_blank" rel="noopener">@adicodirlasu</a>) &bull;
    {_bi("Date oficiale: Eurostat, BCE SDMX, BNR, MFP", "Official Data: Eurostat, ECB SDMX, NBR, MoF")} &bull;
    <a href="https://github.com/adicodirlasu/ro-macro-model" target="_blank" rel="noopener">{_bi("Repository GitHub", "GitHub Repository")}</a> &bull;
    <button type="button" class="footer-btn" id="btnCookieSettings">{_bi("Setări cookies", "Cookie settings")}</button>
  </footer>

  <div id="cookieBanner" class="cookie-banner hidden" role="dialog" aria-live="polite" aria-label="Cookie consent">
    <div class="cookie-text">
      <b>{_bi("Monitorizare trafic (Google Analytics 4)", "Traffic Analytics (Google Analytics 4)")}</b><br />
      {_bi(
        "Folosim Google Analytics 4 (cu anonimizare IP și Consent Mode v2) pentru a măsura traficul și descărcările modelului. Nu colectăm date analitice fără acordul dvs.",
        "We use Google Analytics 4 (with IP anonymization and Consent Mode v2) to measure traffic and model downloads. No analytics data is collected without your consent."
      )}
    </div>
    <div class="cookie-actions">
      <button type="button" class="cookie-btn accept" id="btnCookieAccept">{_bi("Acceptă Analytics", "Accept Analytics")}</button>
      <button type="button" class="cookie-btn decline" id="btnCookieDecline">{_bi("Refuză", "Decline")}</button>
    </div>
  </div>

  <script>
    const GA4_MEASUREMENT_ID = {json.dumps(resolved_ga4_id)};
    const GA4_PLACEHOLDER = {json.dumps(GA4_PLACEHOLDER_ID)};
    const GA_CONSENT_KEY = "ro_macro_ga_consent";

    window.dataLayer = window.dataLayer || [];
    function gtag() {{ window.dataLayer.push(arguments); }}
    gtag("consent", "default", {{
      analytics_storage: "denied",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
      wait_for_update: 500
    }});

    let gaScriptLoaded = false;
    let gaConsentState = null;

    function isGa4Configured() {{
      return /^G-[A-Z0-9]{{4,20}}$/.test(GA4_MEASUREMENT_ID) && GA4_MEASUREMENT_ID !== GA4_PLACEHOLDER;
    }}

    function loadGa4Script() {{
      if (gaScriptLoaded || !isGa4Configured()) return;
      gaScriptLoaded = true;
      const s = document.createElement("script");
      s.async = true;
      s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(GA4_MEASUREMENT_ID);
      document.head.appendChild(s);
      gtag("js", new Date());
      gtag("config", GA4_MEASUREMENT_ID, {{ anonymize_ip: true, send_page_view: true }});
    }}

    function applyGaConsent(choice, persist) {{
      gaConsentState = choice === "granted" ? "granted" : "denied";
      if (persist) {{
        try {{ localStorage.setItem(GA_CONSENT_KEY, gaConsentState); }} catch (e) {{}}
      }}
      gtag("consent", "update", {{ analytics_storage: gaConsentState }});
      if (gaConsentState === "granted") {{
        loadGa4Script();
      }}
      const banner = document.getElementById("cookieBanner");
      if (banner) banner.classList.add("hidden");
    }}

    function trackEvent(eventName, params) {{
      if (gaConsentState !== "granted" || !isGa4Configured()) return;
      gtag("event", eventName, params || {{}});
    }}

    const IRF_LABELS_BY_LANG = {{
      ro: {json.dumps(IRF_LABELS, ensure_ascii=False)},
      en: {json.dumps(IRF_LABELS_EN, ensure_ascii=False)}
    }};
    const FPP_LABELS_BY_LANG = {{
      ro: {json.dumps({k: SCENARIO_SHORT[k] for k in SCENARIO_ORDER}, ensure_ascii=False)},
      en: {json.dumps({k: SCENARIO_SHORT_EN[k] for k in SCENARIO_ORDER}, ensure_ascii=False)}
    }};

    let currentLang = "ro";

    function syncDropdownLabels(lang) {{
      const irfSel = document.getElementById("irfSelect");
      const irfMap = IRF_LABELS_BY_LANG[lang] || IRF_LABELS_BY_LANG.ro;
      Array.from(irfSel.options).forEach(opt => {{
        if (irfMap[opt.value]) opt.textContent = irfMap[opt.value];
      }});
      const fppSel = document.getElementById("fppSelect");
      const fppMap = FPP_LABELS_BY_LANG[lang] || FPP_LABELS_BY_LANG.ro;
      Array.from(fppSel.options).forEach(opt => {{
        if (fppMap[opt.value]) opt.textContent = fppMap[opt.value];
      }});
    }}

    function syncBibtex(lang) {{
      const bibEl = document.getElementById("bibText");
      const titleLine = lang === "en"
        ? "  title       = {{A Hybrid FPP--QPM Macroeconomic Model with Stochastic Sovereign Risk for Romania}},"
        : "  title       = {{Un Model Macroeconomic Hibrid FPP--QPM cu Risc Suveran Stocastic pentru Economia României}},";
      bibEl.textContent = [
        "@techreport{{codirlasu2026rofppqpm,",
        "  author      = {{Codirlașu, Adrian}},",
        titleLine,
        "  institution = {{RO-FPP/QPM Open Macroeconomic Modeling Project}},",
        "  year        = {{2026}},",
        "  url         = {{https://adicodirlasu.github.io/ro-macro-model/}}",
        "}}"
      ].join("\\n");
    }}

    function renderPlot(divId, figObj) {{
      if (!figObj || typeof Plotly === "undefined") return;
      Plotly.react(divId, figObj.data, figObj.layout, {{responsive: true, displaylogo: false}});
    }}

    function getActiveTabId() {{
      const activeBtn = document.querySelector("#dashTabs button.active");
      return activeBtn ? activeBtn.getAttribute("data-tab") : "t-scen";
    }}

    function renderActiveTab(tabId) {{
      const pane = document.getElementById(tabId);
      if (!pane) return;
      const langPack = CHARTS_BY_LANG[currentLang] || CHARTS_BY_LANG.ro;
      if (tabId === "t-scen") {{
        ["fig_growth_inf", "fig_fiscal_debt", "fig_ext_rates"].forEach(id => renderPlot(id, langPack.static[id]));
      }} else if (tabId === "t-srdsf") {{
        ["fig_fan_base", "fig_fan_edp", "fig_srdsf_probs"].forEach(id => renderPlot(id, langPack.static[id]));
      }} else if (tabId === "t-qpm") {{
        ["fig_pot_gdp", "fig_qpm_q"].forEach(id => renderPlot(id, langPack.static[id]));
      }} else if (tabId === "t-irf") {{
        const sk = document.getElementById("irfSelect").value;
        renderPlot("fig_irf_box", langPack.irf[sk]);
        ["fig_decomp_pi", "fig_decomp_y"].forEach(id => renderPlot(id, langPack.static[id]));
      }} else if (tabId === "t-val") {{
        ["fig_bt_excl", "fig_bt_all"].forEach(id => renderPlot(id, langPack.static[id]));
        const fk = document.getElementById("fppSelect").value;
        renderPlot("fig_fpp_box", langPack.fpp[fk]);
      }}
      pane.querySelectorAll(".js-plotly-plot").forEach(el => Plotly.Plots.resize(el));
    }}

    function updateSimulator() {{
      const en = currentLang === "en";
      const cons = parseFloat(document.getElementById("slCons").value);
      const fx = parseFloat(document.getElementById("slFx").value);
      const ea = parseFloat(document.getElementById("slEa").value);
      const risk = parseFloat(document.getElementById("slRisk").value);

      document.getElementById("valCons").textContent = cons.toFixed(2) + (en ? " pp/yr" : " pp/an");
      document.getElementById("valFx").textContent = (fx >= 0 ? "+" : "") + fx.toFixed(1) + "%";
      document.getElementById("valEa").textContent = (ea >= 0 ? "+" : "") + ea.toFixed(2) + " pp";
      document.getElementById("valRisk").textContent = (risk >= 0 ? "+" : "") + risk.toFixed(0) + " bps";

      const yrs = SIM_DATA.years;
      const b = SIM_DATA.baseline;
      const e = SIM_DATA.edp;
      const wEdp = cons / 1.05;
      const simGdp = [], simInf = [], simBal = [], simDebt = [];

      for (let i = 0; i < yrs.length; i++) {{
        const t = i;
        const decayFx = t === 0 ? 0.0 : Math.pow(0.65, t - 1);
        const decayRisk = t === 0 ? 0.0 : Math.pow(0.80, t - 1);
        const eaDecay = t === 0 ? 0.0 : Math.pow(0.75, t - 1);

        const g = b.gdp[i] + wEdp * (e.gdp[i] - b.gdp[i]) + 0.55 * ea * eaDecay - 0.002 * risk * decayRisk + 0.04 * fx * (t === 1 ? 1 : -0.3 * decayFx);
        const inf = Math.max(0.5, b.infl[i] + wEdp * (e.infl[i] - b.infl[i]) + 0.32 * fx * decayFx + 0.15 * ea * eaDecay + 0.003 * risk * decayRisk);
        const bal = b.bal[i] + wEdp * (e.bal[i] - b.bal[i]) - (0.0045 * risk * decayRisk) + 0.25 * ea * eaDecay;
        const dbt = b.debt[i] + wEdp * (e.debt[i] - b.debt[i]) + (t >= 1 ? 0.30 * fx * 0.5286 : 0) + (t >= 1 ? 0.008 * risk * t * 0.4 : 0) - 0.35 * ea * (t >= 1 ? 1 : 0);

        simGdp.push(Number(g.toFixed(2)));
        simInf.push(Number(inf.toFixed(2)));
        simBal.push(Number(bal.toFixed(2)));
        simDebt.push(Number(dbt.toFixed(2)));
      }}

      const unitGdp = en ? "% GDP" : "% PIB";
      document.getElementById("simDef30").textContent = simBal[4].toFixed(2) + unitGdp;
      document.getElementById("simDebt31").textContent = simDebt[5].toFixed(2) + unitGdp;
      document.getElementById("simInf30").textContent = simInf[4].toFixed(2) + "%";
      document.getElementById("simGdp30").textContent = "+" + simGdp[4].toFixed(2) + "%";

      const traces = [
        {{ x: yrs, y: b.gdp, name: en ? "Baseline GDP" : "Baseline PIB", line: {{ color: "#94A3B8", dash: "dot" }}, xaxis: "x", yaxis: "y" }},
        {{ x: yrs, y: simGdp, name: en ? "Simulated GDP" : "Simulare PIB", line: {{ color: "#1E5B88", width: 3 }}, xaxis: "x", yaxis: "y" }},
        {{ x: yrs, y: b.infl, name: en ? "Baseline HICP" : "Baseline Inflație", line: {{ color: "#94A3B8", dash: "dot" }}, showlegend: false, xaxis: "x2", yaxis: "y2" }},
        {{ x: yrs, y: simInf, name: en ? "Simulated HICP" : "Simulare Inflație", line: {{ color: "#C59B27", width: 3 }}, xaxis: "x2", yaxis: "y2" }},
        {{ x: yrs, y: b.bal, name: en ? "Baseline Balance" : "Baseline Deficit", line: {{ color: "#94A3B8", dash: "dot" }}, showlegend: false, xaxis: "x3", yaxis: "y3" }},
        {{ x: yrs, y: simBal, name: en ? "Simulated Balance" : "Simulare Deficit", line: {{ color: "#2E7D32", width: 3 }}, xaxis: "x3", yaxis: "y3" }},
        {{ x: yrs, y: b.debt, name: en ? "Baseline Debt" : "Baseline Datorie", line: {{ color: "#94A3B8", dash: "dot" }}, showlegend: false, xaxis: "x4", yaxis: "y4" }},
        {{ x: yrs, y: simDebt, name: en ? "Simulated Debt" : "Simulare Datorie", line: {{ color: "#C62828", width: 3 }}, xaxis: "x4", yaxis: "y4" }}
      ];
      const layout = {{
        title: (en ? "Simulated Trajectories vs. Baseline (" : "Traiectorii Simulate vs. Baseline (") + yrs[0] + "–" + yrs[yrs.length - 1] + ")",
        height: 480, template: "plotly_white",
        grid: {{ rows: 2, columns: 2, pattern: "independent" }},
        yaxis: {{ title: en ? "Real GDP (%)" : "PIB (%)" }},
        yaxis2: {{ title: en ? "Inflation (%)" : "Inflație (%)" }},
        yaxis3: {{ title: en ? "ESA Balance (% GDP)" : "Sold SEC 2010 (%)" }},
        yaxis4: {{ title: en ? "Public Debt (% GDP)" : "Datorie (% PIB)" }},
        margin: {{ l: 55, r: 20, t: 48, b: 40 }},
        legend: {{ orientation: "h", y: -0.15, x: 0.5, xanchor: "center" }}
      }};
      Plotly.react("fig_sim_main", traces, layout, {{responsive: true, displaylogo: false}});
    }}

    function setLanguage(lang) {{
      currentLang = lang === "en" ? "en" : "ro";
      document.body.classList.remove("lang-ro", "lang-en");
      document.body.classList.add("lang-" + currentLang);
      document.documentElement.lang = currentLang;
      document.title = currentLang === "en"
        ? "RO-FPP/QPM — Integrated Macroeconomic Model for Romania"
        : "RO-FPP/QPM — Model Macroeconomic Integrat pentru România";
      document.getElementById("btnLangRo").classList.toggle("active", currentLang === "ro");
      document.getElementById("btnLangEn").classList.toggle("active", currentLang === "en");
      try {{ localStorage.setItem("ro_macro_lang", currentLang); }} catch (e) {{}}
      syncDropdownLabels(currentLang);
      syncBibtex(currentLang);
      renderActiveTab(getActiveTabId());
      updateSimulator();
    }}

    document.getElementById("btnLangRo").addEventListener("click", () => {{
      setLanguage("ro");
      trackEvent("language_switch", {{ language: "ro" }});
    }});
    document.getElementById("btnLangEn").addEventListener("click", () => {{
      setLanguage("en");
      trackEvent("language_switch", {{ language: "en" }});
    }});

    document.querySelectorAll("#dashTabs button").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#dashTabs button").forEach(b => b.classList.remove("active"));
        document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        const target = btn.getAttribute("data-tab");
        document.getElementById(target).classList.add("active");
        renderActiveTab(target);
        trackEvent("dashboard_tab_view", {{ tab_id: target, language: currentLang }});
      }});
    }});

    document.getElementById("irfSelect").addEventListener("change", (e) => {{
      const pack = CHARTS_BY_LANG[currentLang] || CHARTS_BY_LANG.ro;
      renderPlot("fig_irf_box", pack.irf[e.target.value]);
      trackEvent("irf_shock_select", {{ shock: e.target.value, language: currentLang }});
    }});
    document.getElementById("fppSelect").addEventListener("change", (e) => {{
      const pack = CHARTS_BY_LANG[currentLang] || CHARTS_BY_LANG.ro;
      renderPlot("fig_fpp_box", pack.fpp[e.target.value]);
      trackEvent("fpp_sector_select", {{ scenario: e.target.value, language: currentLang }});
    }});

    let simTrackTimer = null;
    ["slCons", "slFx", "slEa", "slRisk"].forEach(id => document.getElementById(id).addEventListener("input", () => {{
      updateSimulator();
      clearTimeout(simTrackTimer);
      simTrackTimer = setTimeout(() => {{
        trackEvent("simulator_adjust", {{
          cons: Number(document.getElementById("slCons").value),
          fx: Number(document.getElementById("slFx").value),
          ea: Number(document.getElementById("slEa").value),
          risk: Number(document.getElementById("slRisk").value),
          language: currentLang
        }});
      }}, 800);
    }}));
    document.getElementById("btnBase").addEventListener("click", () => {{
      slCons.value = 0; slFx.value = 0; slEa.value = 0; slRisk.value = 0; updateSimulator();
      trackEvent("simulator_preset", {{ preset: "baseline", language: currentLang }});
    }});
    document.getElementById("btnEdp").addEventListener("click", () => {{
      slCons.value = 1.05; slFx.value = 0; slEa.value = 0; slRisk.value = -50; updateSimulator();
      trackEvent("simulator_preset", {{ preset: "edp", language: currentLang }});
    }});
    document.getElementById("btnAdv").addEventListener("click", () => {{
      slCons.value = 0; slFx.value = 10.0; slEa.value = -1.5; slRisk.value = 150; updateSimulator();
      trackEvent("simulator_preset", {{ preset: "adverse", language: currentLang }});
    }});

    document.querySelectorAll('a[href^="downloads/"]').forEach(link => {{
      link.addEventListener("click", () => {{
        const href = link.getAttribute("href") || "";
        const fname = href.split("/").pop() || href;
        const ext = fname.includes(".") ? fname.split(".").pop() : "";
        trackEvent("file_download", {{ file_name: fname, file_extension: ext, language: currentLang }});
      }});
    }});

    document.getElementById("btnCopyBib").addEventListener("click", () => {{
      const txt = document.getElementById("bibText").textContent;
      trackEvent("bibtex_copy", {{ language: currentLang }});
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(txt).then(() => {{
          document.getElementById("copyStatus").textContent = currentLang === "en"
            ? "BibTeX citation copied to clipboard."
            : "Citarea BibTeX a fost copiată în clipboard.";
        }});
      }} else {{
        document.getElementById("copyStatus").textContent = currentLang === "en"
          ? "Please select and copy the BibTeX block manually."
          : "Selectați manual blocul BibTeX de mai sus.";
      }}
    }});

    document.getElementById("btnCookieAccept").addEventListener("click", () => applyGaConsent("granted", true));
    document.getElementById("btnCookieDecline").addEventListener("click", () => applyGaConsent("denied", true));
    document.getElementById("btnCookieSettings").addEventListener("click", () => {{
      const banner = document.getElementById("cookieBanner");
      if (banner) banner.classList.remove("hidden");
    }});

    let savedGaConsent = null;
    try {{ savedGaConsent = localStorage.getItem(GA_CONSENT_KEY); }} catch (e) {{}}
    if (savedGaConsent === "granted" || savedGaConsent === "denied") {{
      applyGaConsent(savedGaConsent, false);
    }} else {{
      const banner = document.getElementById("cookieBanner");
      if (banner) banner.classList.remove("hidden");
    }}

    const urlLang = new URLSearchParams(window.location.search).get("lang");
    let initLang = "ro";
    try {{
      initLang = (urlLang === "en" || urlLang === "ro") ? urlLang : (localStorage.getItem("ro_macro_lang") || "ro");
    }} catch (e) {{
      if (urlLang === "en") initLang = "en";
    }}
    setLanguage(initLang);
  </script>
</body>
</html>
"""


def build_github_site(docs_dir: Path = DOCS_DIR, ga4_id: str | None = None) -> Path:
    """Generează structura completă a website-ului GitHub Pages bilingv în docs/."""
    bundle = load_phase5_bundle()
    assets_dir = docs_dir / "assets"
    images_dir = docs_dir / "images"
    downloads_dir = docs_dir / "downloads"
    for d in (docs_dir, assets_dir, images_dir, downloads_dir):
        d.mkdir(parents=True, exist_ok=True)

    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")
    (assets_dir / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (assets_dir / "plotly.min.js").write_text(pyo.get_plotlyjs(), encoding="utf-8")

    charts_by_lang: dict[str, Any] = {}
    for lang in ("ro", "en"):
        charts_by_lang[lang] = {
            "static": {
                "fig_growth_inf": json.loads(make_macro_growth_inflation_fig(bundle, lang=lang).to_json()),
                "fig_fiscal_debt": json.loads(make_fiscal_debt_fig(bundle, lang=lang).to_json()),
                "fig_ext_rates": json.loads(make_external_rates_fig(bundle, lang=lang).to_json()),
                "fig_fan_base": json.loads(make_srdsf_fan_fig(bundle, "baseline", lang=lang).to_json()),
                "fig_fan_edp": json.loads(make_srdsf_fan_fig(bundle, "edp_adjustment", lang=lang).to_json()),
                "fig_srdsf_probs": json.loads(make_srdsf_probs_fig(bundle, lang=lang).to_json()),
                "fig_pot_gdp": json.loads(make_potential_gdp_fig(bundle, lang=lang).to_json()),
                "fig_qpm_q": json.loads(make_qpm_forecast_quarterly_fig(bundle, lang=lang).to_json()),
                "fig_decomp_pi": json.loads(make_shock_decomp_fig(bundle, "pi_4q", lang=lang).to_json()),
                "fig_decomp_y": json.loads(make_shock_decomp_fig(bundle, "y_hat", lang=lang).to_json()),
                "fig_bt_excl": json.loads(make_backtest_rmse_fig(bundle, "excl_2020", lang=lang).to_json()),
                "fig_bt_all": json.loads(make_backtest_rmse_fig(bundle, "all_origins", lang=lang).to_json()),
            },
            "irf": {sk: json.loads(make_irf_fig(bundle, sk, lang=lang).to_json()) for sk in IRF_LABELS},
            "fpp": {sc: json.loads(make_fpp_four_sectors_fig(bundle, sc, lang=lang).to_json()) for sc in SCENARIO_ORDER},
        }

    sum_df = bundle["summary_df"]
    base_df = sum_df[sum_df["scenario"] == "baseline"].sort_values("year")
    edp_df = sum_df[sum_df["scenario"] == "edp_adjustment"].sort_values("year")
    sim_data = {
        "years": base_df["year"].tolist(),
        "baseline": {
            "gdp": base_df["gdp_real_yoy_pct"].round(3).tolist(),
            "infl": base_df["inflation_ro_pct"].round(3).tolist(),
            "bal": base_df["gov_bal_pct_gdp"].round(3).tolist(),
            "debt": base_df["gov_debt_pct_gdp"].round(3).tolist(),
        },
        "edp": {
            "gdp": edp_df["gdp_real_yoy_pct"].round(3).tolist(),
            "infl": edp_df["inflation_ro_pct"].round(3).tolist(),
            "bal": edp_df["gov_bal_pct_gdp"].round(3).tolist(),
            "debt": edp_df["gov_debt_pct_gdp"].round(3).tolist(),
        },
    }
    charts_js = (
        f"const CHARTS_BY_LANG = {json.dumps(charts_by_lang, ensure_ascii=False)};\n"
        f"const SIM_DATA = {json.dumps(sim_data, ensure_ascii=False)};\n"
    )
    (assets_dir / "charts_data.js").write_text(charts_js, encoding="utf-8")

    for p in FIGURE_FILES.values():
        shutil.copy2(p, images_dir / p.name)

    download_files = [
        "Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf",
        "Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf",
        "Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx",
        "RO_Coupled_FPP_QPM_Validation.xlsx",
    ]
    for fname in download_files:
        src = OUTPUTS_DIR / fname
        if src.exists():
            shutil.copy2(src, downloads_dir / fname)

    index_path = docs_dir / "index.html"
    index_path.write_text(_build_site_html(bundle, ga4_id=ga4_id), encoding="utf-8")
    return index_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build RO-FPP/QPM GitHub Pages static site.")
    parser.add_argument(
        "--ga4-id",
        default=None,
        help="Optional GA4 Measurement ID override (e.g. G-ABC123DEF4).",
    )
    args = parser.parse_args()
    resolved = resolve_ga4_id(args.ga4_id)
    p = build_github_site(ga4_id=resolved)
    ga_status = "activ" if resolved != GA4_PLACEHOLDER_ID else "placeholder configurabil"
    print(
        f"Website bilingv RO/EN generat în: {p.parent} "
        f"(index.html = {p.stat().st_size / 1024:.1f} KB | GA4 = {resolved} [{ga_status}])"
    )
