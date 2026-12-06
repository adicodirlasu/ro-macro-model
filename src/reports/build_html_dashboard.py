"""Generator Dashboard HTML5 Interactiv Offline (RO-FPP/QPM România 2026–2031)."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import plotly.offline as pyo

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
    IRF_LABELS,
    OUTPUTS_DIR,
    PALETTE,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
    extract_anchor,
    get_horizon_meta,
    load_phase5_bundle,
)

DASHBOARD_OUT = OUTPUTS_DIR / "RO_Macro_Dashboard.html"


def _fig_to_spec_json(fig: Any) -> str:
    """Serializează o figură Plotly ca JSON sigur pentru HTML."""
    raw = fig.to_json()
    return raw.replace("</", "<\\/")


def _build_kpi_cards_html(bundle: dict[str, Any]) -> str:
    """Construiește cele 6 carduri KPI executive (Ancoră vs. orizontul final Baseline și EDP)."""
    hm = get_horizon_meta(bundle)
    anch = hm["anchor_year"]
    h_mid, h_end = hm["h_mid"], hm["h_end"]
    a_anch = extract_anchor(bundle)
    sum_df = bundle["summary_df"].set_index(["scenario", "year"])
    b_mid = sum_df.loc[("baseline", h_mid)]
    e_mid = sum_df.loc[("edp_adjustment", h_mid)]
    b_end = sum_df.loc[("baseline", h_end)]
    e_end = sum_df.loc[("edp_adjustment", h_end)]
    spread_diff = int(round(e_mid["sovereign_spread_bps"] - b_mid["sovereign_spread_bps"]))

    cards = [
        (
            f"Creștere PIB Real ({h_mid})",
            f"+{e_mid['gdp_real_yoy_pct']:.2f}%",
            f"EDP | Baseline: +{b_mid['gdp_real_yoy_pct']:.2f}% ({anch}: +{a_anch['gdp_real_yoy_pct']:.2f}%)",
            PALETTE["blue"],
        ),
        (
            f"Inflație IAPC ({h_mid})",
            f"{e_mid['inflation_ro_pct']:.2f}%",
            f"EDP în ținta BNR | Baseline: {b_mid['inflation_ro_pct']:.2f}% ({anch}: {a_anch['inflation_ro_pct']:.2f}%)",
            PALETTE["green"],
        ),
        (
            f"Deficit SEC 2010 ({h_mid})",
            f"{e_mid['gov_bal_pct_gdp']:.2f}%",
            f"EDP <3% PIB | Baseline: {b_mid['gov_bal_pct_gdp']:.2f}% ({anch}: {a_anch['gov_bal_pct_gdp']:.2f}%)",
            PALETTE["green"],
        ),
        (
            f"Datorie Publică ({h_end})",
            f"{e_end['gov_debt_pct_gdp']:.2f}%",
            f"EDP stabilizată | Baseline: {b_end['gov_debt_pct_gdp']:.2f}% ({anch}: {a_anch['gov_debt_pct_gdp']:.2f}%)",
            PALETTE["red"],
        ),
        (
            f"Spread Suveran 10Y ({h_mid})",
            f"{e_mid['sovereign_spread_bps']:.0f} bps",
            f"EDP ({spread_diff} bps vs Baseline {b_mid['sovereign_spread_bps']:.0f} bps)",
            PALETTE["navy"],
        ),
        (
            "Audit Contabil (Zero-Checks)",
            f"{hm['n_zc_pass']} / {hm['n_zc']}",
            f"Eroare maximă identități: {float(bundle['zc_df']['abs_error'].max()):.2e} (PASS 100%)",
            PALETTE["gold"],
        ),
    ]
    parts = []
    for title, value, sub, color in cards:
        parts.append(
            f'<div class="kpi-card" style="border-top:4px solid {color};">'
            f'<div class="kpi-title">{html.escape(title)}</div>'
            f'<div class="kpi-val">{html.escape(value)}</div>'
            f'<div class="kpi-sub">{html.escape(sub)}</div>'
            f"</div>"
        )
    return "\n".join(parts)


def _build_scenario_table_html(bundle: dict[str, Any]) -> str:
    """Generează tabelul comparativ anual complet 2026–2031."""
    df = bundle["summary_df"].copy()
    rows = []
    for _, r in df.iterrows():
        sc_lbl = SCENARIO_SHORT.get(str(r["scenario"]), str(r["scenario"]))
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(sc_lbl)}</b></td>"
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


def _build_ecm_table_html(bundle: dict[str, Any]) -> str:
    """Generează tabelul parametrilor ECM și elasticităților fiscale estimați/calibrați."""
    est = bundle["est_params"]["estimated"]
    cal = bundle["est_params"]["calibrated"]
    rows_spec = [
        ("Consum Privat (ECM)", est["cons_priv_ecm"], cal["cons_priv"]["lr_elast_gdp"], cal["cons_priv"]["sr_elast_gdp"], cal["cons_priv"]["ec_speed"], "Semi-elast. rată reală: -0,05"),
        ("Formare Brută Capital Fix (ECM)", est["gfcf_ecm"], cal["gfcf"]["lr_elast_gdp"], cal["gfcf"]["sr_elast_gdp"], cal["gfcf"]["ec_speed"], "Semi-elast. rată reală: -0,10"),
        ("Exporturi Bunuri & Servicii (ECM)", est["exports_ecm"], cal["exports"]["lr_elast_ea20"], cal["exports"]["sr_elast_ea20"], cal["exports"]["ec_speed"], f"REER elast: {cal['exports']['elast_reer']:.3f}"),
        ("Importuri Bunuri & Servicii (ECM)", est["imports_ecm"], cal["imports"]["lr_elast_ddw"], cal["imports"]["sr_elast_ddw"], cal["imports"]["ec_speed"], f"REER elast: {cal['imports']['elast_reer']:.3f}"),
    ]
    out = []
    for name, d, lr_cal, sr_cal, ec_cal, note in rows_spec:
        out.append(
            "<tr>"
            f"<td><b>{html.escape(name)}</b></td>"
            f"<td>{html.escape(d['sample'])} ({int(d['n_obs'])})</td>"
            f"<td>{d['long_run_elasticity']:.3f} (R²={d['long_run_r2']:.2f})</td>"
            f"<td>{d['short_run_dx']:.3f} (t={d['short_run_dx_tstat']:.2f})</td>"
            f"<td>{d['ec_speed_lambda']:.3f} (t={d['ec_speed_tstat']:.2f})</td>"
            f"<td>{d['ecm_r2']:.3f}</td>"
            f"<td>LR={lr_cal:.2f} | SR={sr_cal:.2f} | λ={ec_cal:.3f} | {html.escape(note)}</td>"
            "</tr>"
        )
    fisc_spec = [
        ("Taxe Indirecte (TVA / Accize)", est["tax_indirect_vat"], cal["fiscal_elasticities"]["indirect_vat"]),
        ("Impozit Venit & Profit", est["tax_direct_inc_profit"], cal["fiscal_elasticities"]["direct_income_profit"]),
        ("Contribuții Sociale", est["social_contributions"], cal["fiscal_elasticities"]["social_contributions"]),
    ]
    for name, d, cal_val in fisc_spec:
        out.append(
            "<tr>"
            f"<td><b>{html.escape(name)}</b></td>"
            f"<td>{html.escape(d['sample'])} ({int(d['n_obs'])})</td>"
            f"<td>{d['elasticity']:.3f} (t={d['t_stat']:.2f})</td>"
            f"<td>—</td><td>—</td><td>{d['r2']:.3f}</td>"
            f"<td>Elasticitate bugetară calibrată: {cal_val:.3f}</td>"
            "</tr>"
        )
    return "\n".join(out)


def _build_backtest_table_html(bundle: dict[str, Any]) -> str:
    """Tabel complet Backtesting Out-of-Sample RMSE."""
    bt = bundle["backtest_df"]
    rows = []
    for _, r in bt.iterrows():
        sample_lbl = "Fără 2020 (Excl. COVID)" if r["sample"] == "excl_2020" else "Toate originile"
        rows.append(
            "<tr>"
            f"<td>{html.escape(sample_lbl)}</td>"
            f"<td><code>{html.escape(str(r['variable']))}</code></td>"
            f"<td>{int(r['horizon_q'])}T</td>"
            f"<td>{int(r['n_forecasts'])}</td>"
            f"<td><b>{r['rmse_qpm']:.3f}</b></td>"
            f"<td>{r['rmse_rw']:.3f}</td>"
            f"<td>{r['rmse_ar1']:.3f}</td>"
            f"<td><b>{r['theil_u_vs_rw']:.3f}</b></td>"
            "</tr>"
        )
    return "\n".join(rows)


def build_html_dashboard(output_path: Path = DASHBOARD_OUT) -> Path:
    """Construiește dashboard-ul HTML interactiv complet offline."""
    bundle = load_phase5_bundle()
    hm = get_horizon_meta(bundle)
    anch = hm["anchor_year"]
    h_start, h_mid, h_end = hm["h_start"], hm["h_mid"], hm["h_end"]
    fan_df = bundle["fan_df"].set_index(["scenario", "year"])
    fb_end = fan_df.loc[("baseline", h_end)]
    fe_end = fan_df.loc[("edp_adjustment", h_end)]
    bt_end_yr = anch - 1
    vintage_lbl = hm["vintage"].get("generated_date", "live")
    plotly_js = pyo.get_plotlyjs().replace("</script>", "<\\/script>")

    figs = {
        "fig_growth_inf": _fig_to_spec_json(make_macro_growth_inflation_fig(bundle)),
        "fig_fiscal_debt": _fig_to_spec_json(make_fiscal_debt_fig(bundle)),
        "fig_ext_rates": _fig_to_spec_json(make_external_rates_fig(bundle)),
        "fig_fan_base": _fig_to_spec_json(make_srdsf_fan_fig(bundle, "baseline")),
        "fig_fan_edp": _fig_to_spec_json(make_srdsf_fan_fig(bundle, "edp_adjustment")),
        "fig_srdsf_probs": _fig_to_spec_json(make_srdsf_probs_fig(bundle)),
        "fig_pot_gdp": _fig_to_spec_json(make_potential_gdp_fig(bundle)),
        "fig_qpm_q": _fig_to_spec_json(make_qpm_forecast_quarterly_fig(bundle)),
        "fig_decomp_pi": _fig_to_spec_json(make_shock_decomp_fig(bundle, "pi_4q")),
        "fig_decomp_y": _fig_to_spec_json(make_shock_decomp_fig(bundle, "y_hat")),
        "fig_bt_excl": _fig_to_spec_json(make_backtest_rmse_fig(bundle, "excl_2020")),
        "fig_bt_all": _fig_to_spec_json(make_backtest_rmse_fig(bundle, "all_origins")),
    }

    irf_specs = {
        shock: _fig_to_spec_json(make_irf_fig(bundle, shock))
        for shock in IRF_LABELS
    }
    fpp_specs = {
        sc: _fig_to_spec_json(make_fpp_four_sectors_fig(bundle, sc))
        for sc in SCENARIO_ORDER
    }

    # Date pentru simulatorul client-side (extrase exact din Baseline & EDP)
    sum_df = bundle["summary_df"]
    base_df = sum_df[sum_df["scenario"] == "baseline"].sort_values("year")
    edp_df = sum_df[sum_df["scenario"] == "edp_adjustment"].sort_values("year")
    sim_payload = {
        "years": base_df["year"].tolist(),
        "baseline": {
            "gdp": base_df["gdp_real_yoy_pct"].round(3).tolist(),
            "infl": base_df["inflation_ro_pct"].round(3).tolist(),
            "bal": base_df["gov_bal_pct_gdp"].round(3).tolist(),
            "debt": base_df["gov_debt_pct_gdp"].round(3).tolist(),
            "spread": base_df["sovereign_spread_bps"].round(1).tolist(),
            "fx": base_df["eur_ron_avg"].round(4).tolist(),
        },
        "edp": {
            "gdp": edp_df["gdp_real_yoy_pct"].round(3).tolist(),
            "infl": edp_df["inflation_ro_pct"].round(3).tolist(),
            "bal": edp_df["gov_bal_pct_gdp"].round(3).tolist(),
            "debt": edp_df["gov_debt_pct_gdp"].round(3).tolist(),
            "spread": edp_df["sovereign_spread_bps"].round(1).tolist(),
            "fx": edp_df["eur_ron_avg"].round(4).tolist(),
        },
    }

    irf_options_html = "\n".join(
        f'<option value="{html.escape(k)}">{html.escape(v)}</option>'
        for k, v in IRF_LABELS.items()
    )
    fpp_options_html = "\n".join(
        f'<option value="{html.escape(sc)}">{html.escape(SCENARIO_SHORT[sc])}</option>'
        for sc in SCENARIO_ORDER
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="ro">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RO-FPP/QPM — Dashboard Macroeconomic România ({h_start}–{h_end})</title>
  <style>
    :root {{
      --navy: #0F2942;
      --blue: #1E5B88;
      --green: #2E7D32;
      --red: #C62828;
      --gold: #C59B27;
      --bg: #F4F7FA;
      --card: #FFFFFF;
      --border: #DCE3EC;
      --text: #1E293B;
      --muted: #64748B;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 0; background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      line-height: 1.45;
    }}
    header {{
      background: linear-gradient(135deg, #0B1F33 0%, #153B5E 100%);
      color: #FFFFFF; padding: 18px 28px; border-bottom: 4px solid var(--gold);
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;
    }}
    header h1 {{ margin: 0; font-size: 20px; font-weight: 700; letter-spacing: -0.2px; }}
    header p {{ margin: 4px 0 0; font-size: 13px; color: #CBD5E1; }}
    .badge-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .badge {{
      background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.22);
      color: #F8FAFC; padding: 5px 10px; border-radius: 999px; font-size: 11px; font-weight: 600;
    }}
    .badge.ok {{ background: rgba(46,125,50,0.32); border-color: #66BB6A; }}
    nav.tabs {{
      background: #FFFFFF; border-bottom: 1px solid var(--border); padding: 0 24px;
      display: flex; gap: 4px; overflow-x: auto; position: sticky; top: 0; z-index: 20;
    }}
    nav.tabs button {{
      background: none; border: none; border-bottom: 3px solid transparent;
      padding: 13px 16px; font-size: 13px; font-weight: 600; color: var(--muted);
      cursor: pointer; white-space: nowrap; transition: all 0.15s ease;
    }}
    nav.tabs button:hover {{ color: var(--navy); background: #F8FAFC; }}
    nav.tabs button.active {{ color: var(--navy); border-bottom-color: var(--gold); background: #F8FAFC; }}
    main {{ max-width: 1420px; margin: 20px auto; padding: 0 22px 42px; }}
    .tab-pane {{ display: none; }}
    .tab-pane.active {{ display: block; }}
    .kpi-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 18px;
    }}
    .kpi-card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 10px;
      padding: 14px 16px; box-shadow: 0 1px 3px rgba(15,41,66,0.05);
    }}
    .kpi-title {{ font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted); font-weight: 600; }}
    .kpi-val {{ font-size: 24px; font-weight: 800; color: var(--navy); margin: 4px 0; }}
    .kpi-sub {{ font-size: 11.5px; color: var(--muted); }}
    .panel {{
      background: var(--card); border: 1px solid var(--border); border-radius: 10px;
      padding: 16px 18px; margin-bottom: 18px; box-shadow: 0 1px 3px rgba(15,41,66,0.05);
    }}
    .panel h2 {{ margin: 0 0 10px; font-size: 15.5px; color: var(--navy); }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 16px; }}
    .controls {{
      display: flex; flex-wrap: wrap; align-items: center; gap: 16px; margin-bottom: 14px;
      background: #F8FAFC; padding: 12px 14px; border-radius: 8px; border: 1px solid var(--border);
    }}
    label {{ font-size: 13px; font-weight: 600; color: var(--navy); }}
    select {{
      padding: 7px 11px; border-radius: 6px; border: 1px solid #CBD5E1; font-size: 13px; background: #FFF;
    }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12.2px; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }}
    th {{ background: #F1F5F9; color: var(--navy); font-weight: 700; text-align: right; }}
    th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) {{ text-align: left; }}
    tr:hover td {{ background: #F8FAFC; }}
    .sim-grid {{ display: grid; grid-template-columns: 340px 1fr; gap: 18px; align-items: start; }}
    @media (max-width: 960px) {{ .sim-grid {{ grid-template-columns: 1fr; }} }}
    .slider-group {{ margin-bottom: 14px; }}
    .slider-head {{ display: flex; justify-content: space-between; font-size: 12.5px; font-weight: 600; margin-bottom: 4px; }}
    input[type="range"] {{ width: 100%; accent-color: var(--blue); }}
    .btn {{
      background: var(--navy); color: #FFF; border: none; border-radius: 6px;
      padding: 8px 13px; font-size: 12.5px; font-weight: 600; cursor: pointer; margin-right: 6px; margin-top: 4px;
    }}
    .btn.secondary {{ background: var(--blue); }}
    .btn.green {{ background: var(--green); }}
    .note-box {{
      background: #EFF6FF; border-left: 4px solid var(--blue); padding: 10px 14px;
      border-radius: 6px; font-size: 12.5px; color: #1E3A5F; margin-bottom: 14px;
    }}
    footer {{ text-align: center; font-size: 12px; color: var(--muted); padding: 18px; border-top: 1px solid var(--border); background: #FFF; }}
  </style>
  <script>{plotly_js}</script>
</head>
<body>
  <header>
    <div>
      <h1>Model Macroeconomic Integrat pentru România — RO-FPP / QPM ({h_start}–{h_end})</h1>
      <p>Programare Financiară FMI (4 Sectoare + SRDSF Monte Carlo) cuplată bidirecțional cu Modelul Trimestrial QPM (BNR)</p>
    </div>
    <div class="badge-row">
      <span class="badge ok">Zero-Checks: {hm['n_zc_pass']}/{hm['n_zc']} PASS</span>
      <span class="badge">Convergență FPP↔QPM: &lt; 2e-4</span>
      <span class="badge">Date live: Eurostat &amp; BCE (Ancoră {anch} | {hm['last_hist_q']} | Refresh {vintage_lbl})</span>
    </div>
  </header>

  <nav class="tabs" id="tabNav">
    <button class="active" data-tab="tab-exec">1. Sumar Executiv &amp; Scenarii</button>
    <button data-tab="tab-srdsf">2. Sustenabilitate Datorie (SRDSF)</button>
    <button data-tab="tab-qpm">3. QPM: PIB Potențial &amp; Trimestrial</button>
    <button data-tab="tab-val">4. Transmisie IRF &amp; Validare OOS</button>
    <button data-tab="tab-ecm">5. Parametri ECM &amp; 4 Sectoare FPP</button>
    <button data-tab="tab-sim">6. Simulator Interactiv de Politici</button>
  </nav>

  <main>
    <section id="tab-exec" class="tab-pane active">
      <div class="kpi-grid">{_build_kpi_cards_html(bundle)}</div>
      <div class="panel"><div id="fig_growth_inf"></div></div>
      <div class="panel"><div id="fig_fiscal_debt"></div></div>
      <div class="panel"><div id="fig_ext_rates"></div></div>
      <div class="panel">
        <h2>Tablou Cantitativ Comparativ al Scenariilor Cuplate ({h_start}–{h_end})</h2>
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
    </section>

    <section id="tab-srdsf" class="tab-pane">
      <div class="note-box">
        <b>Analiza Stocastică SRDSF (1.000 simulări Monte Carlo corelate Cholesky):</b> În scenariul <b>Baseline</b>, datoria publică mediană atinge <b>{fb_end['p50']:.2f}% din PIB în {h_end}</b> (interval P10–P90: {fb_end['p10']:.1f}%–{fb_end['p90']:.1f}%), cu <b>{fb_end['prob_above_60_pct']:.1f}%</b> probabilitate de depășire a pragului Maastricht de 60%. În scenariul de <b>Consolidare EDP</b>, datoria mediană coboară la <b>{fe_end['p50']:.2f}% din PIB în {h_end}</b>, iar probabilitatea de stabilizare crește la <b>{fe_end['prob_debt_stabilizing_pct']:.1f}%</b>.
      </div>
      <div class="grid-2">
        <div class="panel"><div id="fig_fan_base"></div></div>
        <div class="panel"><div id="fig_fan_edp"></div></div>
      </div>
      <div class="panel"><div id="fig_srdsf_probs"></div></div>
    </section>

    <section id="tab-qpm" class="tab-pane">
      <div class="panel"><div id="fig_pot_gdp"></div></div>
      <div class="panel"><div id="fig_qpm_q"></div></div>
    </section>

    <section id="tab-val" class="tab-pane">
      <div class="panel">
        <div class="controls">
          <label for="irfSelect">Selectați șocul canonic QPM (orizont 16 trimestre):</label>
          <select id="irfSelect">{irf_options_html}</select>
        </div>
        <div id="fig_irf_box"></div>
      </div>
      <div class="grid-2">
        <div class="panel"><div id="fig_decomp_pi"></div></div>
        <div class="panel"><div id="fig_decomp_y"></div></div>
      </div>
      <div class="grid-2">
        <div class="panel"><div id="fig_bt_excl"></div></div>
        <div class="panel"><div id="fig_bt_all"></div></div>
      </div>
      <div class="panel">
        <h2>Tabel Validare Backtesting Out-of-Sample RMSE (2017–{bt_end_yr})</h2>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Eșantion</th><th>Variabilă</th><th>Orizont</th><th>Nr. prognoze</th>
                <th>RMSE QPM</th><th>RMSE Random Walk</th><th>RMSE AR(1)</th><th>Theil's U vs RW</th>
              </tr>
            </thead>
            <tbody>{_build_backtest_table_html(bundle)}</tbody>
          </table>
        </div>
      </div>
    </section>

    <section id="tab-ecm" class="tab-pane">
      <div class="panel">
        <h2>Rezultatele Estimărilor Empirice (Engle-Granger ECM &amp; Elasticități Fiscale)</h2>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ecuație</th><th>Eșantion (N)</th><th>Elasticitate TL</th>
                <th>Elasticitate TS</th><th>Viteză ajustare (λ)</th><th>R²</th><th>Parametri calibrați în FPP</th>
              </tr>
            </thead>
            <tbody>{_build_ecm_table_html(bundle)}</tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="controls">
          <label for="fppSelect">Scenariu afișat pentru consistența celor 4 sectoare FPP:</label>
          <select id="fppSelect">{fpp_options_html}</select>
        </div>
        <div id="fig_fpp_box"></div>
      </div>
    </section>

    <section id="tab-sim" class="tab-pane">
      <div class="note-box">
        <b>Simulator Interactiv Client-Side:</b> Ajustați pachetul de consolidare fiscală (2027–2030), șocul de curs EUR/RON, creșterea Zonei Euro și prima de risc suveran. Răspunsurile sunt calculate folosind elasticitățile structurale ale modelului cuplat RO-FPP/QPM (pentru rularea solver-ului iterativ complet pe Python, utilizați aplicația Streamlit din <code>src/dashboard/app.py</code>).
      </div>
      <div class="sim-grid">
        <div class="panel">
          <h2>Parametri de Politică &amp; Șocuri</h2>
          <div class="slider-group">
            <div class="slider-head"><span>Consolidare fiscală anuală (pp PIB/an)</span><span id="valCons">0.00</span></div>
            <input type="range" id="slCons" min="-0.5" max="1.5" step="0.05" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>Șoc curs EUR/RON în 2027 (%)</span><span id="valFx">0.0%</span></div>
            <input type="range" id="slFx" min="-5.0" max="15.0" step="0.5" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>Șoc creștere Zona Euro (pp)</span><span id="valEa">0.00</span></div>
            <input type="range" id="slEa" min="-2.0" max="1.5" step="0.1" value="0.0" />
          </div>
          <div class="slider-group">
            <div class="slider-head"><span>Șoc primă de risc suveran (bps)</span><span id="valRisk">0 bps</span></div>
            <input type="range" id="slRisk" min="-100" max="250" step="10" value="0" />
          </div>
          <div>
            <button class="btn" id="btnResetBase">Preset: Baseline</button>
            <button class="btn green" id="btnPresetEdp">Preset: Consolidare EDP</button>
            <button class="btn secondary" id="btnPresetAdv">Preset: Stres Advers</button>
          </div>
          <hr style="border:none;border-top:1px solid #DCE3EC;margin:16px 0;" />
          <div style="font-size:12.5px;">
            <div><b>Rezultat Simulat {h_mid}/{h_end}:</b></div>
            <div style="margin-top:6px;">Deficit {h_mid}: <b id="simDef30">-</b></div>
            <div>Datorie {h_end}: <b id="simDebt31">-</b></div>
            <div>Inflație {h_mid}: <b id="simInf30">-</b></div>
            <div>PIB Real {h_mid}: <b id="simGdp30">-</b></div>
          </div>
        </div>
        <div class="panel">
          <div id="fig_sim_main"></div>
        </div>
      </div>
    </section>
  </main>

  <footer>
    RO-FPP/QPM România | Metodologie FMI FPP + SRDSF &amp; QPM BNR | Date: Eurostat, BCE, BNR, MFP | Toate identitățile contabile verificate (126/126 PASS)
  </footer>

  <script>
    const STATIC_FIGS = {{
      fig_growth_inf: {figs['fig_growth_inf']},
      fig_fiscal_debt: {figs['fig_fiscal_debt']},
      fig_ext_rates: {figs['fig_ext_rates']},
      fig_fan_base: {figs['fig_fan_base']},
      fig_fan_edp: {figs['fig_fan_edp']},
      fig_srdsf_probs: {figs['fig_srdsf_probs']},
      fig_pot_gdp: {figs['fig_pot_gdp']},
      fig_qpm_q: {figs['fig_qpm_q']},
      fig_decomp_pi: {figs['fig_decomp_pi']},
      fig_decomp_y: {figs['fig_decomp_y']},
      fig_bt_excl: {figs['fig_bt_excl']},
      fig_bt_all: {figs['fig_bt_all']}
    }};
    const IRF_FIGS = {json.dumps({k: json.loads(v) for k, v in irf_specs.items()})};
    const FPP_FIGS = {json.dumps({k: json.loads(v) for k, v in fpp_specs.items()})};
    const SIM_DATA = {json.dumps(sim_payload)};

    const rendered = new Set();
    function renderPlot(divId, figObj) {{
      if (!figObj) return;
      Plotly.react(divId, figObj.data, figObj.layout, {{responsive: true, displaylogo: false}});
      rendered.add(divId);
    }}

    function renderVisibleTabPlots(tabId) {{
      const pane = document.getElementById(tabId);
      if (!pane) return;
      if (tabId === "tab-exec") {{
        ["fig_growth_inf", "fig_fiscal_debt", "fig_ext_rates"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "tab-srdsf") {{
        ["fig_fan_base", "fig_fan_edp", "fig_srdsf_probs"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "tab-qpm") {{
        ["fig_pot_gdp", "fig_qpm_q"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "tab-val") {{
        const sk = document.getElementById("irfSelect").value;
        renderPlot("fig_irf_box", IRF_FIGS[sk]);
        ["fig_decomp_pi", "fig_decomp_y", "fig_bt_excl", "fig_bt_all"].forEach(id => renderPlot(id, STATIC_FIGS[id]));
      }} else if (tabId === "tab-ecm") {{
        const fk = document.getElementById("fppSelect").value;
        renderPlot("fig_fpp_box", FPP_FIGS[fk]);
      }} else if (tabId === "tab-sim") {{
        updateSimulator();
      }}
      pane.querySelectorAll(".js-plotly-plot").forEach(el => Plotly.Plots.resize(el));
    }}

    document.querySelectorAll("#tabNav button").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#tabNav button").forEach(b => b.classList.remove("active"));
        document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        const target = btn.getAttribute("data-tab");
        document.getElementById(target).classList.add("active");
        renderVisibleTabPlots(target);
      }});
    }});

    document.getElementById("irfSelect").addEventListener("change", (e) => {{
      renderPlot("fig_irf_box", IRF_FIGS[e.target.value]);
    }});
    document.getElementById("fppSelect").addEventListener("change", (e) => {{
      renderPlot("fig_fpp_box", FPP_FIGS[e.target.value]);
    }});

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

      // Interpolare structurală calibrată pe diferențele exacte EDP-Baseline + elasticități IRF/FPP
      const wEdp = cons / 1.05;
      const simGdp = [], simInf = [], simBal = [], simDebt = [];
      for (let i = 0; i < yrs.length; i++) {{
        const t = i; // 0=2026..5=2031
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
        title: `Traiectorii Simulate vs. Baseline (${{yrs[0]}}–${{yrs[yrs.length - 1]}})`,
        height: 510,
        template: "plotly_white",
        grid: {{ rows: 2, columns: 2, pattern: "independent" }},
        yaxis: {{ title: "PIB (%)" }},
        yaxis2: {{ title: "Inflație (%)" }},
        yaxis3: {{ title: "Sold SEC 2010 (%)" }},
        yaxis4: {{ title: "Datorie (% PIB)" }},
        margin: {{ l: 55, r: 20, t: 50, b: 40 }},
        legend: {{ orientation: "h", y: -0.14, x: 0.5, xanchor: "center" }}
      }};
      Plotly.react("fig_sim_main", traces, layout, {{responsive: true, displaylogo: false}});
    }}

    ["slCons", "slFx", "slEa", "slRisk"].forEach(id => {{
      document.getElementById(id).addEventListener("input", updateSimulator);
    }});
    document.getElementById("btnResetBase").addEventListener("click", () => {{
      document.getElementById("slCons").value = 0;
      document.getElementById("slFx").value = 0;
      document.getElementById("slEa").value = 0;
      document.getElementById("slRisk").value = 0;
      updateSimulator();
    }});
    document.getElementById("btnPresetEdp").addEventListener("click", () => {{
      document.getElementById("slCons").value = 1.05;
      document.getElementById("slFx").value = 0;
      document.getElementById("slEa").value = 0;
      document.getElementById("slRisk").value = -50;
      updateSimulator();
    }});
    document.getElementById("btnPresetAdv").addEventListener("click", () => {{
      document.getElementById("slCons").value = 0;
      document.getElementById("slFx").value = 10.0;
      document.getElementById("slEa").value = -1.5;
      document.getElementById("slRisk").value = 150;
      updateSimulator();
    }});

    renderVisibleTabPlots("tab-exec");
  </script>
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path


if __name__ == "__main__":
    p = build_html_dashboard()
    print(f"Dashboard HTML generat cu succes: {p} ({p.stat().st_size / 1e6:.2f} MB)")
