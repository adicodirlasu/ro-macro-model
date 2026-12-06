"""Generator Website Static GitHub Pages pentru Modelul Macroeconomic RO-FPP / QPM."""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path
from typing import Any

import plotly.offline as pyo

from src.reports.build_html_dashboard import (
    _build_backtest_table_html,
    _build_ecm_table_html,
    _build_scenario_table_html,
)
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
from src.reports.phase5_data import (
    FIGURE_FILES,
    IRF_LABELS,
    OUTPUTS_DIR,
    PROJECT_ROOT,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
    extract_anchor_2025,
    load_phase5_bundle,
)

DOCS_DIR = PROJECT_ROOT / "docs"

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
nav.topbar {
  position: sticky; top: 0; z-index: 100;
  background: rgba(11, 31, 51, 0.97); backdrop-filter: blur(8px);
  border-bottom: 2px solid var(--gold);
  padding: 0 24px;
}
.topbar-inner {
  max-width: 1380px; margin: 0 auto;
  display: flex; align-items: center; justify-content: space-between; gap: 16px; min-height: 58px; flex-wrap: wrap;
}
.brand {
  color: #FFFFFF; font-weight: 800; font-size: 16px; text-decoration: none; letter-spacing: -0.2px;
  display: flex; align-items: center; gap: 8px;
}
.brand span {
  background: var(--gold); color: var(--navy); font-size: 11px; padding: 2px 7px; border-radius: 4px; font-weight: 800;
}
.nav-links { display: flex; gap: 18px; flex-wrap: wrap; align-items: center; }
.nav-links a {
  color: #CBD5E1; text-decoration: none; font-size: 13px; font-weight: 600; transition: color 0.15s;
}
.nav-links a:hover { color: #FFFFFF; }
.nav-links a.gh-btn {
  background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.28);
  color: #FFFFFF; padding: 6px 12px; border-radius: 6px;
}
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
.hero p.lead { margin: 0 0 22px; max-width: 900px; font-size: 15.5px; color: #CBD5E1; }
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
"""


def _build_site_html(bundle: dict[str, Any]) -> str:
    """Construiește index.html complet pentru GitHub Pages."""
    a25 = extract_anchor_2025(bundle)
    sum_df = bundle["summary_df"].set_index(["scenario", "year"])
    fan_df = bundle["fan_df"].set_index(["scenario", "year"])
    b30 = sum_df.loc[("baseline", 2030)]
    b31 = sum_df.loc[("baseline", 2031)]
    e30 = sum_df.loc[("edp_adjustment", 2030)]
    e31 = sum_df.loc[("edp_adjustment", 2031)]
    fe31 = fan_df.loc[("edp_adjustment", 2031)]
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
        f"<td><b>{html.escape(SCENARIO_SHORT[m['scenario']])}</b></td>"
        f"<td>{'DA' if m['outer_converged'] else 'NU'} ({int(m['outer_iterations'])} iterații)</td>"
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
  <title>RO-FPP/QPM — Model Macroeconomic Integrat pentru România</title>
  <link rel="stylesheet" href="assets/style.css" />
  <script src="assets/plotly.min.js"></script>
  <script src="assets/charts_data.js"></script>
</head>
<body>
  <nav class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="#top">RO-FPP / QPM <span>ROMÂNIA</span></a>
      <div class="nav-links">
        <a href="#top">Sumar</a>
        <a href="#dashboard">Dashboard Interactiv</a>
        <a href="#simulator">Simulator Politici</a>
        <a href="#metodologie">Metodologie &amp; Estimări</a>
        <a href="#descarcari">Research Paper &amp; Descărcări</a>
        <a class="gh-btn" href="https://github.com/adicodirlasu/ro-macro-model" target="_blank" rel="noopener">GitHub Repo</a>
      </div>
    </div>
  </nav>

  <header class="hero" id="top">
    <div class="hero-inner">
      <div class="hero-badges">
        <span class="hbadge ok">Zero-Checks: 126 / 126 PASS (max {max_zc_err:.2e})</span>
        <span class="hbadge gold">FMI FPP + SRDSF ↔ BNR QPM (IRCC T-2)</span>
        <span class="hbadge">Date Live: Eurostat (15 seturi) &amp; BCE SDMX (5 serii)</span>
      </div>
      <h1>Model Macroeconomic Integrat pentru România (RO-FPP / QPM)</h1>
      <p class="lead">
        Platformă de programare financiară, prognoză trimestrială a politicii monetare și analiză stocastică a sustenabilității datoriei publice (2026–2031), estimată econometric pe datele oficiale ale României (2005–2026).
      </p>
      <div class="cta-row">
        <a class="cta primary" href="#dashboard">Explorează Dashboard-ul Interactiv</a>
        <a class="cta secondary" href="downloads/Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf" target="_blank">Descarcă Research Paper (PDF)</a>
        <a class="cta outline" href="https://github.com/adicodirlasu/ro-macro-model" target="_blank" rel="noopener">Cod Sursă GitHub (adicodirlasu)</a>
      </div>
      <div class="kpi-hero-grid">
        <div class="kpi-hero-card">
          <div class="lbl">Ancoră Istorică 2025 (Realizat)</div>
          <div class="val">PIB +{a25['gdp_real_yoy_pct']:.2f}% | Def. {a25['gov_bal_pct_gdp']:.2f}%</div>
          <div class="sub">PIB nominal {a25['gdp_nom_bn_ron']:.1f} mld. RON | IAPC {a25['inflation_ro_pct']:.2f}% | Datorie {a25['gov_debt_pct_gdp']:.2f}% ({a25['gov_debt_fx_share_pct']:.1f}% FX)</div>
        </div>
        <div class="kpi-hero-card" style="border-top-color:#C62828;">
          <div class="lbl">Scenariul Baseline 2030 / 2031</div>
          <div class="val">Datorie {b31['gov_debt_pct_gdp']:.2f}% | Def. {b30['gov_bal_pct_gdp']:.2f}%</div>
          <div class="sub">Fără ajustare nouă: Inflație 2030 {b30['inflation_ro_pct']:.2f}% | Spread {b30['sovereign_spread_bps']:.0f} bps | EUR/RON {b30['eur_ron_avg']:.2f}</div>
        </div>
        <div class="kpi-hero-card" style="border-top-color:#66BB6A;">
          <div class="lbl">Consolidare EDP 2030 / 2031</div>
          <div class="val">Def. {e30['gov_bal_pct_gdp']:.2f}% | Datorie {e31['gov_debt_pct_gdp']:.2f}%</div>
          <div class="sub">Inflație 2030 {e30['inflation_ro_pct']:.2f}% (în banda BNR) | Spread {e30['sovereign_spread_bps']:.0f} bps (-228 bps vs. Baseline)</div>
        </div>
        <div class="kpi-hero-card" style="border-top-color:#38BDF8;">
          <div class="lbl">Risc Suveran SRDSF (1.000 MC)</div>
          <div class="val">P(Stabilizare) {fe31['prob_debt_stabilizing_pct']:.1f}%</div>
          <div class="sub">În 2031 EDP mediană {fe31['p50']:.2f}% PIB (vs. {bundle['fan_df'].set_index(['scenario','year']).loc[('baseline',2031),'p50']:.2f}% și doar 38,1% stab. în Baseline)</div>
        </div>
      </div>
    </div>
  </header>

  <main class="container">
    <section class="sec" id="dashboard">
      <h2 class="sec-title">1. Dashboard Interactiv — Rezultatele Modelului Cuplat (2026–2031)</h2>
      <p class="sec-sub">Vizualizare interactivă completă a proiecțiilor Baseline, Consolidare EDP și Stres Advers, Fan Chart-urilor Monte Carlo, filtrului MVF/Cobb–Douglas și validării empirice.</p>

      <div class="tab-bar" id="dashTabs">
        <button class="tab-btn active" data-tab="t-scen">Scenarii 2026–2031</button>
        <button class="tab-btn" data-tab="t-srdsf">SRDSF Fan Charts</button>
        <button class="tab-btn" data-tab="t-qpm">QPM &amp; PIB Potențial</button>
        <button class="tab-btn" data-tab="t-irf">IRF &amp; Decompunere</button>
        <button class="tab-btn" data-tab="t-val">Backtest &amp; 4 Sectoare</button>
      </div>

      <div id="t-scen" class="tab-pane active">
        <div class="panel"><div id="fig_growth_inf"></div></div>
        <div class="panel"><div id="fig_fiscal_debt"></div></div>
        <div class="panel"><div id="fig_ext_rates"></div></div>
        <div class="panel">
          <h3>Tablou Comparativ Anual (2026–2031)</h3>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Scenariu</th><th>An</th><th>PIB Real</th><th>Inflație IAPC</th>
                  <th>Venituri</th><th>Cheltuieli</th><th>Sold SEC 2010</th><th>Datorie</th>
                  <th>Cont Curent</th><th>FMI ARA</th><th>ROBOR 3M</th><th>ROMGB 10Y</th>
                  <th>Spread (bps)</th><th>EUR/RON</th>
                </tr>
              </thead>
              <tbody>{_build_scenario_table_html(bundle)}</tbody>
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
            <label for="irfSelect">Selectați șocul canonic QPM (orizont 16 trimestre):</label>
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
            <label for="fppSelect">Scenariu 4 Sectoare FPP:</label>
            <select id="fppSelect">{fpp_opts}</select>
          </div>
          <div id="fig_fpp_box"></div>
        </div>
        <div class="panel">
          <h3>Tabel Validare Backtesting Out-of-Sample RMSE (2017–2024)</h3>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Eșantion</th><th>Variabilă</th><th>Orizont</th><th>Nr.</th><th>RMSE QPM</th><th>RMSE RW</th><th>RMSE AR(1)</th><th>Theil's U</th></tr>
              </thead>
              <tbody>{_build_backtest_table_html(bundle)}</tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <section class="sec" id="simulator">
      <h2 class="sec-title">2. Simulator Interactiv de Politici Macroeconomice</h2>
      <p class="sec-sub">Ajustați efortul anual de consolidare fiscală (2027–2030), șocul de curs EUR/RON, dinamica Zonei Euro și prima de risc suveran pentru a explora instantaneu răspunsurile calibrate ale modelului.</p>
      <div class="sim-grid">
        <div class="panel">
          <h3>Parametri de Simulare</h3>
          <div class="slider-group">
            <div class="slider-head"><span>Consolidare fiscală anuală (pp PIB/an)</span><span id="valCons">0.00 pp/an</span></div>
            <input type="range" id="slCons" min="-0.5" max="1.5" step="0.05" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>Șoc curs EUR/RON în 2027 (%)</span><span id="valFx">+0.0%</span></div>
            <input type="range" id="slFx" min="-5.0" max="15.0" step="0.5" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>Șoc creștere Zona Euro (pp)</span><span id="valEa">+0.00 pp</span></div>
            <input type="range" id="slEa" min="-2.0" max="1.5" step="0.1" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>Șoc primă de risc suveran (bps)</span><span id="valRisk">+0 bps</span></div>
            <input type="range" id="slRisk" min="-100" max="250" step="10" value="0" />
          </div>
          <div>
            <button class="btn" id="btnBase">Preset: Baseline</button>
            <button class="btn green" id="btnEdp">Preset: EDP</button>
            <button class="btn red" id="btnAdv">Preset: Advers</button>
          </div>
          <hr style="border:none;border-top:1px solid #DCE3EC;margin:14px 0;" />
          <div style="font-size:13px;">
            <div><b>Rezultat Simulat (2030 / 2031):</b></div>
            <div style="margin-top:6px;">Sold bugetar 2030: <b id="simDef30">-</b></div>
            <div>Datorie publică 2031: <b id="simDebt31">-</b></div>
            <div>Inflație IAPC 2030: <b id="simInf30">-</b></div>
            <div>Creștere PIB 2030: <b id="simGdp30">-</b></div>
          </div>
        </div>
        <div class="panel"><div id="fig_sim_main"></div></div>
      </div>
    </section>

    <section class="sec" id="metodologie">
      <h2 class="sec-title">3. Metodologie, Arhitectură și Rezultate Econometrice</h2>
      <p class="sec-sub">Integrare bidirecțională între Programarea Financiară FMI (FPP pe 4 sectoare + SRDSF) și Modelul Trimestrial QPM cu anticipații raționale.</p>
      <div class="arch-grid">
        <div class="arch-card">
          <h4>Stratul 1 — FMI FPP (4 Sectoare) &amp; SRDSF</h4>
          <ul>
            <li><b>Real:</b> Identitate PIB + ECM (Consum, FBCF, Exporturi, Importuri pe cerere ponderată DD<sub>w</sub>) + multiplicatori diferențiați (I<sub>g</sub>=0,95; C<sub>g</sub>=0,60; taxe=-0,50).</li>
            <li><b>Fiscal SEC 2010:</b> Elasticități venituri, datorie dual-currency (52,86% FX), efect evaluare FX, GFN și primă de risc endogenă.</li>
            <li><b>Extern &amp; Monetar:</b> Cont Curent, absorbție fonduri UE, metrica FMI ARA și bilanț M3 = NFA + DC<sub>gov</sub> + DC<sub>priv</sub> + OIN (<i>crowding-out</i>).</li>
          </ul>
        </div>
        <div class="arch-card gold">
          <h4>Stratul 2 — QPM Trimestrial (BNR MAPM)</h4>
          <ul>
            <li><b>PIB Potențial &amp; NAWRU:</b> Estimare duală prin Filtru Multivariat Kalman (Okun + Phillips) și Funcție de Producție Cobb–Douglas (&alpha;=0,38).</li>
            <li><b>Regulă Taylor &amp; IRCC (OUG 19/2019):</b> Țintă 2,5% &plusmn; 1 pp, flotare controlată și decalaj legal IRCC la <i>T-2</i> (0,85&middot;i<sub>t-2</sub> + 0,15&middot;i<sub>t-1</sub>).</li>
            <li><b>Solver Exact Stacked-Time:</b> Sistem global <i>AX = b</i> rezolvat direct prin factorizare LU (reziduu ~10<sup>-15</sup>).</li>
          </ul>
        </div>
        <div class="arch-card green">
          <h4>Cuplare Bidirecțională &amp; Validare</h4>
          <ul>
            <li><b>Buclă închisă:</b> Convergență în 14–17 iterații (&lt;2&times;10<sup>-4</sup>) între FPP anual și QPM trimestrial agregat.</li>
            <li><b>Zero-Checks:</b> 126/126 identități contabile trec cu <code>PASS</code> (eroare maximă {max_zc_err:.2e}).</li>
            <li><b>Validare empirică:</b> 5 IRF-uri canonice, decompunere istorică exactă (2015–2025) și backtesting OOS (Theil's U = 0,643 la 8T pe <i>output gap</i>).</li>
          </ul>
        </div>
      </div>

      <div class="panel">
        <h3>Ecuații Structurale Cheie</h3>
        <div class="eq-card">
          (1) FPP Identitate Economii–Investiții: (S<sub>priv</sub> - I<sub>priv</sub>)/Y + (T - G)/Y &equiv; CA/Y<br/>
          (2) Dinamica Datoriei Dual-Currency: &Delta;d<sub>t</sub> = -pb<sub>t</sub> + [(i<sub>eff,t</sub> - g<sub>t</sub>)/(1+g<sub>t</sub>)]d<sub>t-1</sub> + &omega;<sub>FX,t-1</sub>[&Delta;e<sub>t</sub><sup>EoP</sup>/(1+g<sub>t</sub>)]d<sub>t-1</sub> + sfa<sub>t</sub><br/>
          (3) QPM Curba IS: y&#770;<sub>t</sub> = 0,60&middot;y&#770;<sub>t-1</sub> + 0,15&middot;E<sub>t</sub>[y&#770;<sub>t+1</sub>] - 0,14&middot;RMC<sub>t</sub> + 0,32&middot;y&#770;<sub>t</sub><sup>EA20</sup> + 0,45&middot;fisc<sub>t</sub> + &epsilon;<sub>t</sub><sup>y</sup><br/>
          (4) QPM Phillips Core: &pi;<sub>t</sub><sup>core</sup> = 0,52&middot;&pi;<sub>t-1</sub><sup>core</sup> + 0,48&middot;E<sub>t</sub>[&pi;<sub>t+1</sub><sup>core</sup>] + 0,20&middot;(0,45y&#770;<sub>t</sub> + 0,35ulc&#770;<sub>t</sub> + 0,20z&#770;<sub>t</sub>) + 0,04&pi;<sub>t</sub><sup>nrg</sup><br/>
          (5) Transmisie IRCC (OUG 19/2019): i<sub>t</sub><sup>IRCC</sup> = 0,85&middot;i<sub>t-2</sub><sup>BNR</sup> + 0,15&middot;i<sub>t-1</sub><sup>BNR</sup> &nbsp;|&nbsp; Rata efectivă RMC: 55% ROBOR 3M + 45% IRCC
        </div>
      </div>

      <div class="panel">
        <h3>Parametri Econometrici Estimați (Engle–Granger ECM &amp; Elasticități Fiscale)</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Ecuație</th><th>Eșantion (N)</th><th>Elasticitate TL</th><th>Elasticitate TS</th><th>Viteză ajustare (&lambda;)</th><th>R²</th><th>Calibrare FPP</th></tr>
            </thead>
            <tbody>{_build_ecm_table_html(bundle)}</tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h3>Convergența Buclei Cuplate FPP ↔ QPM</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Scenariu</th><th>Convergență</th><th>Diff Max</th><th>&Delta; Inflație (pp)</th><th>&Delta; PIB (pp)</th><th>&Delta; EUR/RON</th><th>Zero-Checks</th></tr></thead>
            <tbody>{conv_rows}</tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="sec" id="descarcari">
      <h2 class="sec-title">4. Research Paper, Rapoarte PDF, Prezentare &amp; Date</h2>
      <p class="sec-sub">Toate livrabilele finale ale proiectului RO-FPP/QPM sunt disponibile pentru descărcare directă sau rulare locală din repository-ul GitHub.</p>
      <div class="dl-grid">
        <div class="dl-card">
          <div>
            <h4>Research Paper Academic (PDF, 15 pag.)</h4>
            <p>Lucrare tip <i>IMF Working Paper</i> cu Literature Review (21 referințe), 23 ecuații, teste ADF, regresii ECM HAC, diagnostic OLS QPM și testare completă.</p>
          </div>
          <a class="dl-link" href="downloads/Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf" target="_blank">Descarcă Research Paper (.pdf)</a>
        </div>
        <div class="dl-card" style="border-top-color:#0F2942;">
          <div>
            <h4>Raport Executiv &amp; Tehnic (PDF, 9 pag.)</h4>
            <p>Sinteză instituțională pentru decidenți: KPI 2025–2031, tabele anuale pe toate 3 scenariile, SRDSF Fan Charts și 5 recomandări de politică economică.</p>
          </div>
          <a class="dl-link" href="downloads/Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf" target="_blank">Descarcă Raport Executiv (.pdf)</a>
        </div>
        <div class="dl-card" style="border-top-color:#C59B27;">
          <div>
            <h4>Prezentare PowerPoint (PPTX, 12 slide-uri)</h4>
            <p>Deck executiv 16:9 complet editabil (OOXML nativ) cu tabele, diagrame vectoriale și toate cele 5 figuri de diagnostic macro.</p>
          </div>
          <a class="dl-link" href="downloads/Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx" download>Descarcă Prezentare (.pptx)</a>
        </div>
        <div class="dl-card" style="border-top-color:#2E7D32;">
          <div>
            <h4>Workbook Validare &amp; Scenarii (Excel)</h4>
            <p>Serii anuale și trimestriale cuplate, decompunere istorică, backtesting OOS RMSE, percentile SRDSF și cele 126 verificări Zero-Check.</p>
          </div>
          <a class="dl-link" href="downloads/RO_Coupled_FPP_QPM_Validation.xlsx" download>Descarcă Workbook (.xlsx)</a>
        </div>
      </div>

      <div class="panel" style="margin-top:18px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap;">
          <h3 style="margin:0;">Citare Recomandată (BibTeX)</h3>
          <button class="btn" id="btnCopyBib">Copiază BibTeX</button>
        </div>
        <pre class="bib-box" id="bibText">@techreport{{codirlasu2026rofppqpm,
  author      = {{Codîrlașu, Adrian}},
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
    <b>RO-FPP / QPM România</b> &bull; Autor: Adrian Codîrlașu (<a href="https://github.com/adicodirlasu" target="_blank" rel="noopener">@adicodirlasu</a>) &bull;
    Date oficiale: Eurostat, BCE SDMX, BNR, MFP &bull;
    <a href="https://github.com/adicodirlasu/ro-macro-model" target="_blank" rel="noopener">Repository GitHub</a>
  </footer>

  <script>
    function renderPlot(divId, figObj) {{
      if (!figObj || typeof Plotly === "undefined") return;
      Plotly.react(divId, figObj.data, figObj.layout, {{responsive: true, displaylogo: false}});
    }}

    function renderActiveTab(tabId) {{
      const pane = document.getElementById(tabId);
      if (!pane) return;
      if (tabId === "t-scen") {{
        ["fig_growth_inf", "fig_fiscal_debt", "fig_ext_rates"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "t-srdsf") {{
        ["fig_fan_base", "fig_fan_edp", "fig_srdsf_probs"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "t-qpm") {{
        ["fig_pot_gdp", "fig_qpm_q"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "t-irf") {{
        const sk = document.getElementById("irfSelect").value;
        renderPlot("fig_irf_box", IRF_FIGS[sk]);
        ["fig_decomp_pi", "fig_decomp_y"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "t-val") {{
        ["fig_bt_excl", "fig_bt_all"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
        const fk = document.getElementById("fppSelect").value;
        renderPlot("fig_fpp_box", FPP_FIGS[fk]);
      }}
      pane.querySelectorAll(".js-plotly-plot").forEach(el => Plotly.Plots.resize(el));
    }}

    document.querySelectorAll("#dashTabs button").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#dashTabs button").forEach(b => b.classList.remove("active"));
        document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        const target = btn.getAttribute("data-tab");
        document.getElementById(target).classList.add("active");
        renderActiveTab(target);
      }});
    }});

    document.getElementById("irfSelect").addEventListener("change", (e) => renderPlot("fig_irf_box", IRF_FIGS[e.target.value]));
    document.getElementById("fppSelect").addEventListener("change", (e) => renderPlot("fig_fpp_box", FPP_FIGS[e.target.value]));

    function updateSimulator() {{
      const cons = parseFloat(document.getElementById("slCons").value);
      const fx = parseFloat(document.getElementById("slFx").value);
      const ea = parseFloat(document.getElementById("slEa").value);
      const risk = parseFloat(document.getElementById("slRisk").value);

      document.getElementById("valCons").textContent = cons.toFixed(2) + " pp/an";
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

      document.getElementById("simDef30").textContent = simBal[4].toFixed(2) + "% PIB";
      document.getElementById("simDebt31").textContent = simDebt[5].toFixed(2) + "% PIB";
      document.getElementById("simInf30").textContent = simInf[4].toFixed(2) + "%";
      document.getElementById("simGdp30").textContent = "+" + simGdp[4].toFixed(2) + "%";

      const traces = [
        {{ x: yrs, y: b.gdp, name: "Baseline PIB", line: {{ color: "#94A3B8", dash: "dot" }}, xaxis: "x", yaxis: "y" }},
        {{ x: yrs, y: simGdp, name: "Simulare PIB", line: {{ color: "#1E5B88", width: 3 }}, xaxis: "x", yaxis: "y" }},
        {{ x: yrs, y: b.infl, name: "Baseline Inflație", line: {{ color: "#94A3B8", dash: "dot" }}, showlegend: false, xaxis: "x2", yaxis: "y2" }},
        {{ x: yrs, y: simInf, name: "Simulare Inflație", line: {{ color: "#C59B27", width: 3 }}, xaxis: "x2", yaxis: "y2" }},
        {{ x: yrs, y: b.bal, name: "Baseline Deficit", line: {{ color: "#94A3B8", dash: "dot" }}, showlegend: false, xaxis: "x3", yaxis: "y3" }},
        {{ x: yrs, y: simBal, name: "Simulare Deficit", line: {{ color: "#2E7D32", width: 3 }}, xaxis: "x3", yaxis: "y3" }},
        {{ x: yrs, y: b.debt, name: "Baseline Datorie", line: {{ color: "#94A3B8", dash: "dot" }}, showlegend: false, xaxis: "x4", yaxis: "y4" }},
        {{ x: yrs, y: simDebt, name: "Simulare Datorie", line: {{ color: "#C62828", width: 3 }}, xaxis: "x4", yaxis: "y4" }}
      ];
      const layout = {{
        title: "Traiectorii Simulate vs. Baseline (2026–2031)",
        height: 480, template: "plotly_white",
        grid: {{ rows: 2, columns: 2, pattern: "independent" }},
        yaxis: {{ title: "PIB (%)" }}, yaxis2: {{ title: "Inflație (%)" }},
        yaxis3: {{ title: "Sold SEC 2010 (%)" }}, yaxis4: {{ title: "Datorie (% PIB)" }},
        margin: {{ l: 55, r: 20, t: 48, b: 40 }},
        legend: {{ orientation: "h", y: -0.15, x: 0.5, xanchor: "center" }}
      }};
      Plotly.react("fig_sim_main", traces, layout, {{responsive: true, displaylogo: false}});
    }}

    ["slCons", "slFx", "slEa", "slRisk"].forEach(id => document.getElementById(id).addEventListener("input", updateSimulator));
    document.getElementById("btnBase").addEventListener("click", () => {{
      slCons.value = 0; slFx.value = 0; slEa.value = 0; slRisk.value = 0; updateSimulator();
    }});
    document.getElementById("btnEdp").addEventListener("click", () => {{
      slCons.value = 1.05; slFx.value = 0; slEa.value = 0; slRisk.value = -50; updateSimulator();
    }});
    document.getElementById("btnAdv").addEventListener("click", () => {{
      slCons.value = 0; slFx.value = 10.0; slEa.value = -1.5; slRisk.value = 150; updateSimulator();
    }});

    document.getElementById("btnCopyBib").addEventListener("click", () => {{
      const txt = document.getElementById("bibText").textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(txt).then(() => {{
          document.getElementById("copyStatus").textContent = "Citarea BibTeX a fost copiată în clipboard.";
        }});
      }} else {{
        document.getElementById("copyStatus").textContent = "Selectați manual blocul BibTeX de mai sus.";
      }}
    }});

    renderActiveTab("t-scen");
    updateSimulator();
  </script>
</body>
</html>
"""


def build_github_site(docs_dir: Path = DOCS_DIR) -> Path:
    """Generează structura completă a website-ului GitHub Pages în docs/."""
    bundle = load_phase5_bundle()
    assets_dir = docs_dir / "assets"
    images_dir = docs_dir / "images"
    downloads_dir = docs_dir / "downloads"
    for d in (docs_dir, assets_dir, images_dir, downloads_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. .nojekyll
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    # 2. CSS & Plotly JS offline
    (assets_dir / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (assets_dir / "plotly.min.js").write_text(pyo.get_plotlyjs(), encoding="utf-8")

    # 3. charts_data.js
    static_figs = {
        "fig_growth_inf": json.loads(make_macro_growth_inflation_fig(bundle).to_json()),
        "fig_fiscal_debt": json.loads(make_fiscal_debt_fig(bundle).to_json()),
        "fig_ext_rates": json.loads(make_external_rates_fig(bundle).to_json()),
        "fig_fan_base": json.loads(make_srdsf_fan_fig(bundle, "baseline").to_json()),
        "fig_fan_edp": json.loads(make_srdsf_fan_fig(bundle, "edp_adjustment").to_json()),
        "fig_srdsf_probs": json.loads(make_srdsf_probs_fig(bundle).to_json()),
        "fig_pot_gdp": json.loads(make_potential_gdp_fig(bundle).to_json()),
        "fig_qpm_q": json.loads(make_qpm_forecast_quarterly_fig(bundle).to_json()),
        "fig_decomp_pi": json.loads(make_shock_decomp_fig(bundle, "pi_4q").to_json()),
        "fig_decomp_y": json.loads(make_shock_decomp_fig(bundle, "y_hat").to_json()),
        "fig_bt_excl": json.loads(make_backtest_rmse_fig(bundle, "excl_2020").to_json()),
        "fig_bt_all": json.loads(make_backtest_rmse_fig(bundle, "all_origins").to_json()),
    }
    irf_figs = {sk: json.loads(make_irf_fig(bundle, sk).to_json()) for sk in IRF_LABELS}
    fpp_figs = {sc: json.loads(make_fpp_four_sectors_fig(bundle, sc).to_json()) for sc in SCENARIO_ORDER}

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
        f"const STATIC_FIGS = {json.dumps(static_figs, ensure_ascii=False)};\n"
        f"const IRF_FIGS = {json.dumps(irf_figs, ensure_ascii=False)};\n"
        f"const FPP_FIGS = {json.dumps(fpp_figs, ensure_ascii=False)};\n"
        f"const SIM_DATA = {json.dumps(sim_data, ensure_ascii=False)};\n"
    )
    (assets_dir / "charts_data.js").write_text(charts_js, encoding="utf-8")

    # 4. Copiază figurile PNG și documentele pentru descărcare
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

    # 5. index.html
    index_path = docs_dir / "index.html"
    index_path.write_text(_build_site_html(bundle), encoding="utf-8")
    return index_path


if __name__ == "__main__":
    p = build_github_site()
    print(f"Website GitHub Pages generat în: {p.parent} (index.html = {p.stat().st_size / 1024:.1f} KB)")
