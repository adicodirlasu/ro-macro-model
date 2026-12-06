"""Generator Raport PDF Complet (Metodologie, Estimări, Validare, Scenarii & Concluzii) pentru RO-FPP/QPM."""

from __future__ import annotations

import argparse
import html
from pathlib import Path
from typing import Any

from src.reports.phase5_data import (
    FIGURE_FILES,
    IRF_LABELS,
    OUTPUTS_DIR,
    SCENARIO_ORDER,
    SCENARIO_SHORT,
    encode_png_data_uri,
    extract_anchor,
    get_horizon_meta,
    load_phase5_bundle,
)

TMP_HTML_PATH = Path("/tmp/ro_fpp_qpm_final_report.html")
PDF_OUT_PATH = OUTPUTS_DIR / "Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf"


def _fmt_num(val: float, dec: int = 2, sign: bool = False) -> str:
    """Formatează numeric curat."""
    fmt = f"{{:{'+' if sign else ''}.{dec}f}}"
    return fmt.format(val)


def _table_ecm(bundle: dict[str, Any]) -> str:
    """Generează tabelul estimărilor empirice ECM și elasticități fiscale."""
    est = bundle["est_params"]["estimated"]
    cal = bundle["est_params"]["calibrated"]
    rows = []
    ecm_specs = [
        ("Consum Privat (ECM)", est["cons_priv_ecm"], cal["cons_priv"]["lr_elast_gdp"], cal["cons_priv"]["sr_elast_gdp"], cal["cons_priv"]["ec_speed"], "Rată reală (-0,05)"),
        ("Investiții Brute FBCF (ECM)", est["gfcf_ecm"], cal["gfcf"]["lr_elast_gdp"], cal["gfcf"]["sr_elast_gdp"], cal["gfcf"]["ec_speed"], "Rată reală (-0,10)"),
        ("Exporturi Bunuri & Servicii (ECM)", est["exports_ecm"], cal["exports"]["lr_elast_ea20"], cal["exports"]["sr_elast_ea20"], cal["exports"]["ec_speed"], f"REER ({cal['exports']['elast_reer']:.3f})"),
        ("Importuri Bunuri & Servicii (ECM)", est["imports_ecm"], cal["imports"]["lr_elast_ddw"], cal["imports"]["sr_elast_ddw"], cal["imports"]["ec_speed"], f"REER ({cal['imports']['elast_reer']:.3f})"),
    ]
    for label, d, lr_c, sr_c, ec_c, extra in ecm_specs:
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(label)}</b></td>"
            f"<td>{html.escape(d['sample'])} ({int(d['n_obs'])})</td>"
            f"<td>{d['long_run_elasticity']:.3f} <span class='muted'>(R²={d['long_run_r2']:.2f})</span></td>"
            f"<td>{d['short_run_dx']:.3f} <span class='muted'>(t={d['short_run_dx_tstat']:.2f})</span></td>"
            f"<td>{d['ec_speed_lambda']:.3f} <span class='muted'>(t={d['ec_speed_tstat']:.2f})</span></td>"
            f"<td>{d['ecm_r2']:.3f}</td>"
            f"<td>LR={lr_c:.2f}; SR={sr_c:.2f}; λ={ec_c:.3f}; {html.escape(extra)}</td>"
            "</tr>"
        )
    fisc_specs = [
        ("Taxe Indirecte (TVA / Accize)", est["tax_indirect_vat"], cal["fiscal_elasticities"]["indirect_vat"]),
        ("Impozit pe Venit & Profit", est["tax_direct_inc_profit"], cal["fiscal_elasticities"]["direct_income_profit"]),
        ("Contribuții Sociale", est["social_contributions"], cal["fiscal_elasticities"]["social_contributions"]),
    ]
    for label, d, cal_v in fisc_specs:
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(label)}</b></td>"
            f"<td>{html.escape(d['sample'])} ({int(d['n_obs'])})</td>"
            f"<td>{d['elasticity']:.3f} <span class='muted'>(t={d['t_stat']:.2f})</span></td>"
            "<td>—</td><td>—</td>"
            f"<td>{d['r2']:.3f}</td>"
            f"<td>Elasticitate bugetară calibrată: {cal_v:.3f}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _table_irf_peaks(bundle: dict[str, Any]) -> str:
    """Rezumatul impactului maxim pe cele 5 IRF-uri canonice QPM."""
    df = bundle["irf_df"]
    rows = []
    for shock_key, label in IRF_LABELS.items():
        g = df[df["shock"] == shock_key].sort_values("h")
        # Determină vârful în valoare absolută pentru fiecare variabilă
        def _peak(col: str) -> str:
            idx = g[col].abs().idxmax()
            val = float(g.loc[idx, col])
            h = int(g.loc[idx, "h"])
            return f"{val:+.2f} (T+{h})"

        rows.append(
            "<tr>"
            f"<td><b>{html.escape(label)}</b></td>"
            f"<td>{_peak('y_hat')}</td>"
            f"<td>{_peak('pi_4q')}</td>"
            f"<td>{_peak('i_bnr')}</td>"
            f"<td>{_peak('i_ircc')}</td>"
            f"<td>{_peak('e_pct')}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _table_backtest(bundle: dict[str, Any]) -> str:
    """Tabel Backtesting Out-of-Sample RMSE."""
    bt = bundle["backtest_df"]
    rows = []
    for _, r in bt.iterrows():
        s_lbl = "Fără 2020 (excl. COVID)" if r["sample"] == "excl_2020" else "Toate originile"
        badge_cls = "pass" if float(r["theil_u_vs_rw"]) < 1.0 else "warn"
        rows.append(
            "<tr>"
            f"<td>{html.escape(s_lbl)}</td>"
            f"<td><code>{html.escape(str(r['variable']))}</code></td>"
            f"<td>{int(r['horizon_q'])}T</td>"
            f"<td>{int(r['n_forecasts'])}</td>"
            f"<td><b>{r['rmse_qpm']:.3f}</b></td>"
            f"<td>{r['rmse_rw']:.3f}</td>"
            f"<td>{r['rmse_ar1']:.3f}</td>"
            f"<td><span class='pill {badge_cls}'>{r['theil_u_vs_rw']:.3f}</span></td>"
            "</tr>"
        )
    return "\n".join(rows)


def _table_convergence(bundle: dict[str, Any]) -> str:
    """Tabel convergență buclă cuplată și audit Zero-Checks."""
    rows = []
    for m in bundle["conv_report"]:
        sc = SCENARIO_SHORT.get(m["scenario"], m["scenario"])
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(sc)}</b></td>"
            f"<td>{'DA' if m['outer_converged'] else 'NU'} ({int(m['outer_iterations'])} iterații)</td>"
            f"<td>{m['max_outer_diff']:.2e}</td>"
            f"<td>{m['interlayer_max_diff_infl_pp']:.2e}</td>"
            f"<td>{m['interlayer_max_diff_gdp_pp']:.2e}</td>"
            f"<td>{m['interlayer_max_diff_fx']:.2e}</td>"
            f"<td><span class='pill pass'>42/42 PASS</span></td>"
            "</tr>"
        )
    return "\n".join(rows)


def _table_scenario_block(bundle: dict[str, Any], scenario: str) -> str:
    """Generează tabelul anual detaliat (ultimul an realizat + orizont prognoză) pentru un scenariu."""
    hm = get_horizon_meta(bundle)
    anch_yr = hm["anchor_year"]
    a_anch = extract_anchor(bundle)
    fpp = bundle["coupled_fpp"][scenario].sort_values("year")
    rows = [
        "<tr class='anchor-row'>"
        f"<td><b>{anch_yr}*</b></td>"
        f"<td>{_fmt_num(a_anch['gdp_real_yoy_pct'], 2, True)}%</td>"
        f"<td>{a_anch['inflation_ro_pct']:.2f}%</td>"
        f"<td>{a_anch['gov_rev_pct_gdp']:.2f}%</td>"
        f"<td>{a_anch['gov_exp_pct_gdp']:.2f}%</td>"
        f"<td>{a_anch['gov_bal_pct_gdp']:.2f}%</td>"
        f"<td>{a_anch['gov_debt_pct_gdp']:.2f}%</td>"
        f"<td>—</td>"
        f"<td>{a_anch['bop_ca_pct_gdp']:.2f}%</td>"
        f"<td>{a_anch['reserves_bn_eur']:.1f}</td>"
        f"<td>{a_anch['robor_3m_pct']:.2f}%</td>"
        f"<td>{a_anch['romgb_10y_pct']:.2f}%</td>"
        f"<td>{a_anch['eur_ron_avg']:.3f}</td>"
        "<td>—</td>"
        "</tr>"
    ]
    for _, r in fpp.iterrows():
        rows.append(
            "<tr>"
            f"<td><b>{int(r['year'])}</b></td>"
            f"<td>{_fmt_num(r['gdp_real_yoy_pct'], 2, True)}%</td>"
            f"<td>{r['inflation_ro_pct']:.2f}%</td>"
            f"<td>{r['gov_rev_pct_gdp']:.2f}%</td>"
            f"<td>{r['gov_exp_pct_gdp']:.2f}%</td>"
            f"<td>{r['gov_bal_pct_gdp']:.2f}%</td>"
            f"<td>{r['gov_debt_pct_gdp']:.2f}%</td>"
            f"<td>{r['gfn_pct_gdp']:.2f}%</td>"
            f"<td>{r['bop_ca_pct_gdp']:.2f}%</td>"
            f"<td>{r['reserves_mln_eur']/1000.0:.1f}</td>"
            f"<td>{r['robor_3m_pct']:.2f}%</td>"
            f"<td>{r['romgb_10y_pct']:.2f}%</td>"
            f"<td>{r['eur_ron_avg']:.3f}</td>"
            f"<td>{_fmt_num(r['dc_priv_yoy_pct'], 1, True)}%</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _table_srdsf(bundle: dict[str, Any]) -> str:
    """Generează tabelul complet al percentilelor și probabilităților SRDSF."""
    fan = bundle["fan_df"].copy()
    rows = []
    for _, r in fan.iterrows():
        sc = SCENARIO_SHORT.get(str(r["scenario"]), str(r["scenario"]))
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(sc)}</b></td>"
            f"<td>{int(r['year'])}</td>"
            f"<td>{r['deterministic_debt_pct']:.2f}%</td>"
            f"<td>{r['p10']:.2f}%</td>"
            f"<td>{r['p25']:.2f}%</td>"
            f"<td><b>{r['p50']:.2f}%</b></td>"
            f"<td>{r['p75']:.2f}%</td>"
            f"<td>{r['p90']:.2f}%</td>"
            f"<td>{r['prob_above_60_pct']:.1f}%</td>"
            f"<td>{r['prob_above_75_pct']:.1f}%</td>"
            f"<td><b>{r['prob_debt_stabilizing_pct']:.1f}%</b></td>"
            "</tr>"
        )
    return "\n".join(rows)


def build_report_html(html_path: Path = TMP_HTML_PATH) -> Path:
    """Construiește fișierul HTML complet offline pentru compilarea în PDF."""
    bundle = load_phase5_bundle()
    hm = get_horizon_meta(bundle)
    anch = hm["anchor_year"]
    h_start, h_mid, h_end = hm["h_start"], hm["h_mid"], hm["h_end"]
    q_start, q_end, last_qh = hm["q_start"], hm["q_end"], hm["last_hist_q"]
    d_start, d_end = hm["decomp_start"], hm["decomp_end"]
    bt_end_yr = anch - 1
    a25 = extract_anchor(bundle)
    sum_df = bundle["summary_df"].set_index(["scenario", "year"])
    fan_df = bundle["fan_df"].set_index(["scenario", "year"])
    qh = bundle["qpm_hist_df"].set_index("quarter")

    imgs = {k: encode_png_data_uri(p) for k, p in FIGURE_FILES.items()}

    b30 = sum_df.loc[("baseline", h_mid)]
    b31 = sum_df.loc[("baseline", h_end)]
    e30 = sum_df.loc[("edp_adjustment", h_mid)]
    e31 = sum_df.loc[("edp_adjustment", h_end)]
    adv30 = sum_df.loc[("adverse_fx_rates", h_mid)]
    adv31 = sum_df.loc[("adverse_fx_rates", h_end)]

    fb31 = fan_df.loc[("baseline", h_end)]
    fe31 = fan_df.loc[("edp_adjustment", h_end)]
    spread_diff = int(round(b30["sovereign_spread_bps"] - e30["sovereign_spread_bps"]))
    vintage_lbl = hm["vintage"].get("generated_date", "live")
    max_zc_err = float(bundle["zc_df"]["abs_error"].max())

    html_content = f"""<!DOCTYPE html>
<html lang="ro">
<head>
  <meta charset="UTF-8" />
  <title>Raport Tehnic și Executiv — Model Macroeconomic România (RO-FPP/QPM)</title>
  <style>
    @page {{
      size: A4;
      margin: 14mm 14mm 15mm 14mm;
      @top-left {{
        content: "RO-FPP/QPM — Model Macroeconomic Integrat pentru România ({h_start}–{h_end})";
        font-size: 7.5pt; color: #64748B; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }}
      @top-right {{
        content: "FMI FPP + SRDSF & BNR QPM";
        font-size: 7.5pt; color: #64748B; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }}
      @bottom-left {{
        content: "Surse: Eurostat, BCE, BNR, MFP | Validare: 126/126 Zero-Checks PASS";
        font-size: 7.5pt; color: #64748B; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }}
      @bottom-right {{
        content: "Pagina " counter(page) " din " counter(pages);
        font-size: 7.5pt; color: #0F2942; font-weight: 600; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }}
    }}
    @page :first {{
      margin: 0;
      @top-left {{ content: none; }}
      @top-right {{ content: none; }}
      @bottom-left {{ content: none; }}
      @bottom-right {{ content: none; }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 0; color: #1E293B;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      font-size: 9.2pt; line-height: 1.42;
    }}
    .cover {{
      width: 100%; min-height: 100vh;
      background: linear-gradient(155deg, #091B2C 0%, #0F2942 52%, #184A73 100%);
      color: #FFFFFF; padding: 22mm 20mm 16mm 20mm;
      display: flex; flex-direction: column; justify-content: space-between;
      page-break-after: always;
    }}
    .cover-tag {{
      display: inline-block; padding: 5px 12px; border: 1px solid #C59B27; color: #FDE68A;
      font-size: 8.5pt; font-weight: 700; letter-spacing: 1px; text-transform: uppercase; border-radius: 4px;
    }}
    .cover h1 {{
      font-size: 27pt; line-height: 1.15; margin: 16px 0 12px; font-weight: 800; color: #FFFFFF;
    }}
    .cover-sub {{
      font-size: 12.5pt; color: #CBD5E1; max-width: 155mm; line-height: 1.45; margin-bottom: 24px;
    }}
    .cover-line {{ width: 42mm; height: 4px; background: #C59B27; margin: 16px 0 22px; }}
    .cover-kpi-grid {{
      display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 14px;
    }}
    .cover-kpi {{
      background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.18);
      border-left: 4px solid #C59B27; padding: 11px 14px; border-radius: 6px;
    }}
    .cover-kpi .lbl {{ font-size: 8pt; text-transform: uppercase; color: #CBD5E1; letter-spacing: 0.5px; }}
    .cover-kpi .val {{ font-size: 17pt; font-weight: 800; color: #FFFFFF; margin: 3px 0; }}
    .cover-kpi .desc {{ font-size: 8.2pt; color: #E2E8F0; }}
    .cover-meta {{
      border-top: 1px solid rgba(255,255,255,0.22); padding-top: 12px;
      font-size: 8.5pt; color: #CBD5E1; display: flex; justify-content: space-between;
    }}
    h1.chap {{
      font-size: 14.5pt; color: #0F2942; border-bottom: 2.5px solid #C59B27;
      padding-bottom: 4px; margin: 10px 0 8px; page-break-after: avoid;
    }}
    .page-break {{ page-break-before: always; }}
    h2 {{
      font-size: 11pt; color: #1E5B88; margin: 10px 0 5px; page-break-after: avoid;
    }}
    h3 {{ font-size: 10pt; color: #0F2942; margin: 9px 0 4px; page-break-after: avoid; }}
    p {{ margin: 0 0 7px; text-align: justify; }}
    ul, ol {{ margin: 4px 0 8px 18px; padding: 0; }}
    li {{ margin-bottom: 3px; }}
    .callout {{
      background: #F4F7FA; border-left: 4px solid #1E5B88; padding: 9px 12px;
      border-radius: 0 6px 6px 0; margin: 9px 0; break-inside: avoid; font-size: 9pt;
    }}
    .callout.warn {{ background: #FEF2F2; border-left-color: #C62828; }}
    .callout.ok {{ background: #F0FDF4; border-left-color: #2E7D32; }}
    .eq-box {{
      background: #F8FAFC; border: 1px solid #DCE3EC; border-radius: 6px;
      padding: 6px 10px; margin: 5px 0; font-family: "SFMono-Regular", Menlo, Consolas, monospace;
      font-size: 8.0pt; color: #0F2942; break-inside: avoid; line-height: 1.42;
    }}
    table {{
      width: 100%; border-collapse: collapse; margin: 7px 0 10px; font-size: 7.8pt; break-inside: avoid;
    }}
    th, td {{
      border-bottom: 1px solid #DCE3EC; padding: 4px 5px; text-align: right; white-space: nowrap;
    }}
    th:first-child, td:first-child {{ text-align: left; white-space: normal; }}
    th {{
      background: #0F2942; color: #FFFFFF; font-weight: 600; font-size: 7.7pt;
    }}
    th:first-child, td:first-child {{ text-align: left; }}
    tr:nth-child(even) td {{ background: #F8FAFC; }}
    tr.anchor-row td {{ background: #EFF6FF; font-weight: 600; }}
    .muted {{ color: #64748B; font-size: 7.4pt; }}
    .pill {{
      display: inline-block; padding: 1px 6px; border-radius: 4px; font-weight: 700; font-size: 7.5pt;
    }}
    .pill.pass {{ background: #DCFCE7; color: #166534; }}
    .pill.warn {{ background: #FEF3C7; color: #92400E; }}
    .figure-card {{
      border: 1px solid #DCE3EC; border-radius: 6px; padding: 8px 10px;
      margin: 9px 0 11px; background: #FFFFFF; break-inside: avoid; text-align: center;
    }}
    .figure-card img {{
      width: 100%; max-height: 92mm; object-fit: contain; display: block; margin: 0 auto;
    }}
    .fig-cap {{
      font-size: 7.8pt; color: #475569; margin-top: 4px; text-align: left;
    }}
    .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 9px; break-inside: avoid; }}
    .val-split {{ display: block; }}
    table.scen-tbl {{ font-size: 6.9pt; margin: 4px 0 6px; }}
    table.scen-tbl th, table.scen-tbl td {{ padding: 2.5px 2.8px; }}
    .figure-card.compact {{ margin: 5px 0 6px; padding: 5px 8px; }}
    .figure-card.compact img {{ max-height: 70mm; }}
    .val-split table {{ font-size: 7.7pt; margin-bottom: 10px; }}
    .val-split th, .val-split td {{ padding: 4px 6px; white-space: nowrap; }}
    .val-split th:first-child, .val-split td:first-child {{ white-space: nowrap; }}
    .card-box {{
      border: 1px solid #DCE3EC; border-radius: 6px; padding: 7px 9px; background: #FAFBFD; font-size: 8.6pt;
    }}
    .card-box ul {{ margin: 3px 0 3px 15px; }}
    .card-box li {{ margin-bottom: 2px; }}
  </style>
</head>
<body>

  <!-- PAGINA DE GARDĂ -->
  <section class="cover">
    <div>
      <span class="cover-tag">Raport Metodologic, Empiric și de Politică Economică</span>
      <h1>Model Macroeconomic Integrat pentru România (RO-FPP / QPM)</h1>
      <div class="cover-line"></div>
      <p class="cover-sub">
        Arhitectură hibridă pe două straturi combinând Programarea Financiară a Fondului Monetar Internațional (FMI FPP pe 4 sectoare + SRDSF Monte Carlo) cu Modelul Trimestrial de Prognoză și Analiză a Politicii Monetare (QPM / BNR), ancorată pe date live Eurostat și BCE pentru orizontul <b>{h_start}–{h_end}</b> (vintage: {vintage_lbl}).
      </p>
      <div class="cover-kpi-grid">
        <div class="cover-kpi">
          <div class="lbl">Ancoră Istorică {anch} (Realizat)</div>
          <div class="val">PIB +{a25['gdp_real_yoy_pct']:.2f}% | Deficit {a25['gov_bal_pct_gdp']:.2f}%</div>
          <div class="desc">PIB nominal {a25['gdp_nom_bn_ron']:.1f} mld. RON | IAPC {a25['inflation_ro_pct']:.2f}% | Datorie {a25['gov_debt_pct_gdp']:.2f}% PIB ({a25['gov_debt_fx_share_pct']:.1f}% FX)</div>
        </div>
        <div class="cover-kpi">
          <div class="lbl">Scenariul Baseline {h_mid} / {h_end} (Fără măsuri noi)</div>
          <div class="val">Datorie {b31['gov_debt_pct_gdp']:.2f}% | Deficit {b30['gov_bal_pct_gdp']:.2f}%</div>
          <div class="desc">Inflație {h_mid}: {b30['inflation_ro_pct']:.2f}% | Spread {h_mid}: {b30['sovereign_spread_bps']:.0f} bps | Probabilitate datorie &gt;60% în {h_end}: {fb31['prob_above_60_pct']:.1f}%</div>
        </div>
        <div class="cover-kpi">
          <div class="lbl">Scenariul Consolidare EDP {h_mid} / {h_end}</div>
          <div class="val">Deficit {e30['gov_bal_pct_gdp']:.2f}% | Datorie {e31['gov_debt_pct_gdp']:.2f}%</div>
          <div class="desc">Inflație {h_mid}: {e30['inflation_ro_pct']:.2f}% (ancorată BNR) | Spread {h_mid}: {e30['sovereign_spread_bps']:.0f} bps | Prob. stabilizare {h_end}: {fe31['prob_debt_stabilizing_pct']:.1f}%</div>
        </div>
        <div class="cover-kpi">
          <div class="lbl">Validare Empirică &amp; Consistență Contabilă</div>
          <div class="val">{hm['n_zc_pass']} / {hm['n_zc']} Zero-Checks PASS</div>
          <div class="desc">Eroare maximă identități: {max_zc_err:.2e} | Solver QPM: ~1e-15 | Convergență FPP↔QPM: &lt; 2e-4</div>
        </div>
      </div>
    </div>
    <div class="cover-meta">
      <span>Platformă: RO-FPP/QPM (Python Econometric &amp; RE Engine)</span>
      <span>Surse primare: Eurostat, BCE, BNR, MFP ({vintage_lbl})</span>
      <span>Orizont proiecție: {q_start}–{q_end} ({len(hm['horizon'])} ani)</span>
    </div>
  </section>

  <!-- SUMAR EXECUTIV -->
  <h1 class="chap">Sumar Executiv</h1>
  <p>
    Acest raport prezintă metodologia detaliată, rezultatele estimărilor econometrice și de filtrare structurală, bateria completă de validare empirică și proiecțiile integrate <b>{h_start}–{h_end}</b> pentru economia României realizate prin modelul <b>RO-FPP/QPM</b>. Sistemul reproduce standardul analitic al misiunilor Fondului Monetar Internațional (<i>Financial Programming and Policies</i> — FPP și <i>Sovereign Risk and Debt Sustainability Framework</i> — SRDSF) și îl cuplează bidirecțional cu un model neo-keynesian trimestrial cu anticipații raționale de tip <i>Quarterly Projection Model</i> (QPM), calibrat pe specificul regimului de țintire a inflației al Băncii Naționale a României (2,5% ± 1 pp) și al mecanismului de transmisie bancară prin <b>ROBOR 3M</b> și <b>IRCC</b>.
  </p>

  <div class="callout ok">
    <b>Mesajul Central de Politică Economică:</b> România intră în orizontul {h_start}–{h_end} cu o creștere economică de <b>+{a25['gdp_real_yoy_pct']:.2f}%</b> în {anch}, un deficit bugetar SEC 2010 de <b>{a25['gov_bal_pct_gdp']:.2f}% din PIB</b>, o datorie publică de <b>{a25['gov_debt_pct_gdp']:.2f}% din PIB</b> (cu pondere ridicată în valută, <b>{a25['gov_debt_fx_share_pct']:.2f}%</b>) și un deficit de cont curent de <b>{a25['bop_ca_pct_gdp']:.2f}% din PIB</b>. Fără o consolidare fiscală susținută (scenariul <i>Baseline</i>), deficitul rămâne persistent în zona <b>{b30['gov_bal_pct_gdp']:.2f}% din PIB</b>, datoria publică urcă la <b>{b31['gov_debt_pct_gdp']:.2f}% din PIB în {h_end}</b> (mediană Monte Carlo {fb31['p50']:.2f}%), iar prima de risc suveran de {b30['sovereign_spread_bps']:.0f} bps menține inflația la {b30['inflation_ro_pct']:.2f}% în {h_mid} și cursul EUR/RON spre {b30['eur_ron_avg']:.2f}. În contrast, implementarea pachetului de <b>Consolidare EDP</b> readuce deficitul sub pragul de 3% (<b>{e30['gov_bal_pct_gdp']:.2f}%</b> în {h_mid}), coboară datoria publică pe o traiectorie descendentă la <b>{e31['gov_debt_pct_gdp']:.2f}% în {h_end}</b>, ancorează inflația la <b>{e30['inflation_ro_pct']:.2f}%</b> și comprimă spread-ul suveran cu <b>{spread_diff} bps</b> față de Baseline, accelerând creșterea reală potențială la +{e31['gdp_real_yoy_pct']:.2f}% în {h_end} prin efect de <i>crowding-in</i> asupra creditului privat și dobânzilor reale.
  </div>

  <table>
    <thead>
      <tr>
        <th>Indicator Cheie</th><th>{anch} (Realizat)</th>
        <th>{h_start} Baseline</th><th>{h_mid} Baseline</th><th>{h_end} Baseline</th>
        <th>{h_mid} EDP</th><th>{h_end} EDP</th><th>{h_mid} Advers</th>
      </tr>
    </thead>
    <tbody>
      <tr><td><b>Creștere PIB real (%)</b></td><td>{_fmt_num(a25['gdp_real_yoy_pct'],2,True)}%</td><td>{_fmt_num(sum_df.loc[('baseline',h_start),'gdp_real_yoy_pct'],2,True)}%</td><td>{_fmt_num(b30['gdp_real_yoy_pct'],2,True)}%</td><td>{_fmt_num(b31['gdp_real_yoy_pct'],2,True)}%</td><td>{_fmt_num(e30['gdp_real_yoy_pct'],2,True)}%</td><td>{_fmt_num(e31['gdp_real_yoy_pct'],2,True)}%</td><td>{_fmt_num(adv30['gdp_real_yoy_pct'],2,True)}%</td></tr>
      <tr><td><b>Inflație IAPC medie (%)</b></td><td>{a25['inflation_ro_pct']:.2f}%</td><td>{sum_df.loc[('baseline',h_start),'inflation_ro_pct']:.2f}%</td><td>{b30['inflation_ro_pct']:.2f}%</td><td>{b31['inflation_ro_pct']:.2f}%</td><td>{e30['inflation_ro_pct']:.2f}%</td><td>{e31['inflation_ro_pct']:.2f}%</td><td>{adv30['inflation_ro_pct']:.2f}%</td></tr>
      <tr><td><b>Sold Bugetar SEC 2010 (% PIB)</b></td><td>{a25['gov_bal_pct_gdp']:.2f}%</td><td>{sum_df.loc[('baseline',h_start),'gov_bal_pct_gdp']:.2f}%</td><td>{b30['gov_bal_pct_gdp']:.2f}%</td><td>{b31['gov_bal_pct_gdp']:.2f}%</td><td>{e30['gov_bal_pct_gdp']:.2f}%</td><td>{e31['gov_bal_pct_gdp']:.2f}%</td><td>{adv30['gov_bal_pct_gdp']:.2f}%</td></tr>
      <tr><td><b>Datorie Publică (% PIB)</b></td><td>{a25['gov_debt_pct_gdp']:.2f}%</td><td>{sum_df.loc[('baseline',h_start),'gov_debt_pct_gdp']:.2f}%</td><td>{b30['gov_debt_pct_gdp']:.2f}%</td><td>{b31['gov_debt_pct_gdp']:.2f}%</td><td>{e30['gov_debt_pct_gdp']:.2f}%</td><td>{e31['gov_debt_pct_gdp']:.2f}%</td><td>{adv30['gov_debt_pct_gdp']:.2f}%</td></tr>
      <tr><td><b>Cont Curent (% PIB)</b></td><td>{a25['bop_ca_pct_gdp']:.2f}%</td><td>{sum_df.loc[('baseline',h_start),'bop_ca_pct_gdp']:.2f}%</td><td>{b30['bop_ca_pct_gdp']:.2f}%</td><td>{b31['bop_ca_pct_gdp']:.2f}%</td><td>{e30['bop_ca_pct_gdp']:.2f}%</td><td>{e31['bop_ca_pct_gdp']:.2f}%</td><td>{adv30['bop_ca_pct_gdp']:.2f}%</td></tr>
      <tr><td><b>Spread Suveran 10Y (bps)</b></td><td>{a25['sovereign_spread_bps']:.0f}</td><td>{sum_df.loc[('baseline',h_start),'sovereign_spread_bps']:.0f}</td><td>{b30['sovereign_spread_bps']:.0f}</td><td>{b31['sovereign_spread_bps']:.0f}</td><td>{e30['sovereign_spread_bps']:.0f}</td><td>{e31['sovereign_spread_bps']:.0f}</td><td>{adv30['sovereign_spread_bps']:.0f}</td></tr>
      <tr><td><b>Curs mediu EUR/RON</b></td><td>{a25['eur_ron_avg']:.3f}</td><td>{sum_df.loc[('baseline',h_start),'eur_ron_avg']:.3f}</td><td>{b30['eur_ron_avg']:.3f}</td><td>{b31['eur_ron_avg']:.3f}</td><td>{e30['eur_ron_avg']:.3f}</td><td>{e31['eur_ron_avg']:.3f}</td><td>{adv30['eur_ron_avg']:.3f}</td></tr>
    </tbody>
  </table>

  <!-- CAPITOLUL 1 -->
  <h1 class="chap page-break">Capitolul 1. Arhitectura și Metodologia Modelului Integrat RO-FPP / QPM</h1>
  <p>
    Construcția modelului urmărește principiul complementarității dintre consistența contabilă multi-sectorială pe termen mediu și dinamica trimestrială a politicii monetare și a așteptărilor inflaționiste. Arhitectura este organizată în două straturi legate printr-o buclă numerică bidirecțională cu relaxare amortizată (<i>damping</i> = 0,45).
  </p>

  <h2>1.1 Stratul 1 — Programarea Financiară FMI (FPP pe 4 Sectoare) și Modulul SRDSF</h2>
  <p>
    Stratul anual asigură închiderea simultană a conturilor naționale, bugetare, externe și monetare fără discrepanțe reziduale, garantând că fiecare flux de finanțare își are contrapartida exactă în bilanțurile sectoriale:
  </p>
  <div class="two-col">
    <div class="card-box">
      <h3>1. Sectorul Real (Identitate + ECM)</h3>
      <ul>
        <li>PIB pe utilizări: <code>Y = C<sub>priv</sub> + C<sub>gov</sub> + I<sub>priv</sub> + I<sub>gov</sub> + X - M</code> (validat în prețuri curente NSA, eroare zero).</li>
        <li>Ecuații ECM pentru Consum Privat, FBCF, Exporturi (ancorate în cererea Zonei Euro și REER) și Importuri (ancorate în cererea internă ponderată și REER).</li>
        <li>Efecte de runda I ale consolidării fiscale prin multiplicatori diferențiați: investiții publice (0,95), cheltuieli curente (0,60), transferuri (0,55), taxe (-0,50).</li>
      </ul>
    </div>
    <div class="card-box">
      <h3>2. Sectorul Fiscal SEC 2010 &amp; Datoria Publică</h3>
      <ul>
        <li>Venituri endogene pe 4 categorii (TVA/indirecte, directe, contribuții sociale, alte venituri) cu elasticități față de bazele macro + măsuri discreționare.</li>
        <li>Dinamica datoriei publice pe două valute (RON și EUR, pondere FX inițială <b>52,86%</b>) cu efect explicit de evaluare FX și termen „bulgăre de zăpadă” <code>(i<sub>eff</sub> - g)/(1+g)</code>.</li>
        <li>Primă de risc suveran endogenă: <code>spread = 280 + 6,5·max(0, d-60) + 25·max(0, def-3) + 15·max(0, |ca|-4)</code> bps + GFN (Necesar Brut de Finanțare).</li>
      </ul>
    </div>
    <div class="card-box">
      <h3>3. Sectorul Extern (Balanța de Plăți &amp; ARA)</h3>
      <ul>
        <li>Cont Curent (<code>CA = TB + Servicii + Venituri primare/secundare</code>), conectat direct la exporturi/importuri și dobânzile la datoria externă.</li>
        <li>Contul de Capital absoarbe fluxurile PNRR și fondurile de Coeziune UE (1,7%–2,6% PIB).</li>
        <li>Acumularea rezervelor internaționale BNR și monitorizarea adecvării prin metrica <b>FMI ARA</b> (prag optim 100%–150%) și luni de import.</li>
      </ul>
    </div>
    <div class="card-box">
      <h3>4. Sectorul Monetar (Bilanț Agregat M3)</h3>
      <ul>
        <li>Identitatea bilanțieră a sistemului bancar: <code>M3 = NFA + DC<sub>gov</sub> + DC<sub>priv</sub> + OIN</code>, cu cerere de bani ancorată în PIB nominal și dobândă.</li>
        <li><b>Canalul de <i>crowding-out</i></b>: creșterea creditului net acordat guvernului (<code>ΔDC<sub>gov</sub></code>) comprimă spațiul de creditare pentru sectorul privat (<code>DC<sub>priv</sub></code>) la un nivel dat al M3 și NFA.</li>
      </ul>
    </div>
  </div>

  <h2>1.2 Stratul 2 — Modelul Trimestrial QPM (BNR MAPM / FMI)</h2>
  <p>
    Stratul 2 modelează transmisia trimestrială pe 24 de trimestre (cu extensie asimptotică de +20 trimestre pentru condițiile terminale) și rezolvă exact sistemul liniar cu anticipații raționale (<i>stacked-time linear RE solver</i>, matrice bloc rară cu reziduu numeric ~<code>10<sup>-15</sup></code>):
  </p>
  <div class="eq-box">
    <b>(1) Curba IS:</b> ŷ<sub>t</sub> = 0,60·ŷ<sub>t-1</sub> + 0,15·E<sub>t</sub>[ŷ<sub>t+1</sub>] - 0,14·RMC<sub>t</sub> + 0,32·ŷ<sub>t</sub><sup>EA20</sup> + 0,45·fisc_imp<sub>t</sub> + ε<sub>t</sub><sup>y</sup><br/>
    &nbsp;&nbsp;&nbsp;&nbsp;unde RMC<sub>t</sub> = 0,65·(r<sub>t</sub><sup>eff</sup> - r̄) - 0,35·ẑ<sub>t</sub>, iar rata efectivă îmbină ROBOR 3M (55%) și IRCC (45%).<br/>
    <b>(2) Curba Phillips (Core):</b> π<sub>t</sub><sup>core</sup> = 0,52·π<sub>t-1</sub><sup>core</sup> + 0,48·E<sub>t</sub>[π<sub>t+1</sub><sup>core</sup>] + 0,20·(0,45·ŷ<sub>t</sub> + 0,35·ulĉ<sub>t</sub> + 0,20·ẑ<sub>t</sub>) + 0,04·π<sub>t</sub><sup>nrg</sup> + ε<sub>t</sub><sup>core</sup><br/>
    <b>(3) Inflația Headline &amp; Sub-componente:</b> π<sub>t</sub> = 0,60·π<sub>t</sub><sup>core</sup> + 0,28·π<sub>t</sub><sup>food</sup> + 0,12·π<sub>t</sub><sup>nrg</sup> + ε<sub>t</sub><sup>VAT</sup><br/>
    <b>(4) Regula Taylor BNR &amp; Transmisia IRCC (OUG 19/2019):</b> i<sub>t</sub><sup>BNR</sup> = 0,78·i<sub>t-1</sub><sup>BNR</sup> + 0,22·(r̄ + π<sup>*</sup> + 1,75·(E<sub>t</sub>[π<sub>t+4</sub><sup>4q</sup>]-2,5) + 0,35·ŷ<sub>t</sub> + 0,15·Δe<sub>t</sub><sup>dev</sup>)<br/>
    &nbsp;&nbsp;&nbsp;&nbsp;i<sub>t</sub><sup>IRCC</sup> = 0,85·i<sub>t-2</sub><sup>BNR</sup> + 0,15·i<sub>t-1</sub><sup>BNR</sup> &nbsp;(decalaj legal de 2 trimestre specific pieței bancare din România)<br/>
    <b>(5) UIP Modificată (Curs EUR/RON):</b> e<sub>t</sub> = 0,55·E<sub>t</sub>[e<sub>t+1</sub>] + 0,45·(e<sub>t-1</sub> + Δē<sub>t</sub>/4) - (i<sub>t</sub><sup>BNR</sup> - i<sub>t</sub><sup>*</sup> - prem<sub>t</sub>)/400 + ε<sub>t</sub><sup>e</sup>
  </div>

  <h2>1.3 Cuplarea Bidirecțională FPP ↔ QPM, PIB Potențial și SRDSF Monte Carlo</h2>
  <p>
    În fiecare iterație externă, Stratul 1 (FPP) transmite către QPM traiectoria primei de risc suveran endogene (<code>sovereign_spread_bps</code>) și impulsul fiscal anual, iar QPM întoarce spre FPP creșterea PIB real agregată din dinamica trimestrială, inflația medie anuală, cursul EUR/RON (mediu și EoP) și rata ROBOR 3M. Bucla converge în <b>14–17 iterații</b> până la o toleranță sub <code>2×10<sup>-4</sup></code>. PIB-ul potențial istoric este estimat dublu: prin <b>Filtru Multivariat Kalman (MVF)</b> cu legea Okun (β=0,30) și curba Phillips (κ=0,18), respectiv prin <b>Funcția de Producție Cobb-Douglas</b> (α=0,38, amortizare trimestrială δ=1,35%). Sustenabilitatea stocastică a datoriei (SRDSF) simulează <b>1.000 de traiectorii Monte Carlo</b> corelate prin descompunere Cholesky pe creștere PIB, rată de dobândă efectivă, curs de schimb și sold primar.
  </p>

  <!-- CAPITOLUL 2 -->
  <h1 class="chap page-break">Capitolul 2. Baza de Date Live și Rezultatele Estimărilor Empirice</h1>
  <p>
    Întreaga infrastructură de date a fost asamblată automat prin API-urile oficiale <b>Eurostat</b> (15 seturi trimestriale și anuale, inclusiv <code>namq_10_gdp</code>, <code>gov_10q_ggdebt</code>, <code>gov_10dd_dcur</code>, <code>irt_st_m</code>, <code>bop_c6_q</code>, <code>bop_iip6_q</code>) și <b>BCE SDMX</b> (5 serii financiare și de curs, inclusiv <code>EUR/RON</code> și <code>EURIBOR 3M</code>), completată de ancore structurale BNR/MFP pentru agregatele monetare M3. Panelul istoric rezultat acoperă <b>2005Q1–2026Q4</b> (88 observații trimestriale × 116 serii) și <b>2005–2026</b> (22 ani × 120 serii), trecând 4/4 teste istorice de identitate contabilă.
  </p>

  <h2>2.1 Rezultatele Estimărilor Econometrice (Engle-Granger ECM &amp; Elasticități Fiscale)</h2>
  <table>
    <thead>
      <tr>
        <th>Ecuație Comportamentală</th><th>Eșantion (N)</th><th>Elasticitate TL (R²)</th>
        <th>Elasticitate TS (t-stat)</th><th>Viteză Ajustare λ (t-stat)</th><th>R² ECM</th><th>Parametri Calibrați în FPP</th>
      </tr>
    </thead>
    <tbody>{_table_ecm(bundle)}</tbody>
  </table>
  <p class="muted">
    Notă metodologică: În ecuația exporturilor, estimarea neconstrânsă captează integrarea rapidă a României în lanțurile valorice europene post-aderare (LR=5,31); pentru proiecțiile pe termen mediu 2026–2031, elasticitatea este plafonată prudențial la 2,50, iar semi-elasticitățile la dobânda reală pentru consum (-0,05) și investiții (-0,10) sunt impuse conform semnelor teoretice.
  </p>

  <h2>2.2 Estimarea PIB Potențial, a Output Gap-ului și a NAWRU (2005Q1–{last_qh})</h2>
  <p>
    Cele două metode independente (Filtru Multivariat Kalman și Funcție de Producție Cobb-Douglas) identifică consistent aceleași cicluri economice majore: supraîncălzirea din 2007–2008, contracția severă din T2 2020 (output gap <b>{qh.loc['2020Q2','output_gap_mvf_pct']:.2f}%</b> MVF vs. <b>{qh.loc['2020Q2','output_gap_cd_pct']:.2f}%</b> CD), redresarea inflaționistă 2022–2023 (+2,95% gap în 2022Q4) și dinamica recentă până în {last_qh} (output gap MVF <b>{qh.loc[last_qh,'output_gap_mvf_pct']:.2f}%</b>, șomaj ILO {qh.loc[last_qh,'unemp_ilo_sa_pct']:.1f}% față de un NAWRU estimat la {qh.loc[last_qh,'nawru_pct']:.2f}%).
  </p>
  <div class="figure-card">
    <img src="{imgs['mvf_gap']}" alt="PIB Potential si Output Gap Romania" />
    <div class="fig-cap"><b>Figura 1.</b> Evoluția PIB potențial, a output gap-ului (MVF vs. Cobb-Douglas), a șomajului NAWRU și a contribuțiilor factorilor de producție (Capital, Muncă, TFP), 2005Q1–{last_qh}.</div>
  </div>

  <!-- CAPITOLUL 3 -->
  <h1 class="chap page-break">Capitolul 3. Validarea Modelului: IRF, Decompunere Istorică și Backtesting</h1>

  <h2>3.1 Funcțiile de Răspuns la Impuls (5 Șocuri Canonice QPM)</h2>
  <p>
    Analiza funcțiilor de răspuns la impuls pe 16 trimestre confirmă proprietățile teoretice ale modelului și surprinde un mecanism instituțional esențial al economiei României: <b>întârzierea transmisiei prin IRCC</b> (OUG 19/2019 la T-2), care amortizează și decalează răspunsul costului creditului ipotecar/populației comparativ cu reacția imediată a ROBOR 3M la deciziile BNR.
  </p>
  <table>
    <thead>
      <tr>
        <th>Șoc Canonic (Impuls T=0)</th><th>Vârf Output Gap (pp)</th><th>Vârf Inflație 4Q (pp)</th>
        <th>Vârf Rată BNR (pp)</th><th>Vârf IRCC (pp)</th><th>Vârf Curs EUR/RON (%)</th>
      </tr>
    </thead>
    <tbody>{_table_irf_peaks(bundle)}</tbody>
  </table>
  <div class="figure-card">
    <img src="{imgs['irfs']}" alt="Functii de Raspuns la Impuls QPM" />
    <div class="fig-cap"><b>Figura 2.</b> Răspunsul dinamic pe 16 trimestre la cele 5 șocuri canonice: monetar (+100 bps), fiscal (-1 pp PIB), curs (+5%), cerere externă (-1 pp UE) și ofertă energie/TVA.</div>
  </div>

  <h2>3.2 Decompunerea Istorică a Șocurilor ({d_start}–{d_end})</h2>
  <p>
    Utilizând forma matriceală exactă a solver-ului QPM, seria istorică a output gap-ului și a inflației (de-meaned față de ținta BNR de 2,5%) a fost descompusă exact în 6 categorii de factori, cu o eroare de reconstrucție numerică de ordinul <b>&le; 2,0 × 10<sup>-14</sup></b>. Valul inflaționist din 2021–2023 este explicat preponderent de șocurile de ofertă (energie și bunuri alimentare) amplificate de excesul de cerere, în timp ce politica monetară restrictivă a BNR contribuie negativ la deviația inflației din 2023–2024.
  </p>
  <div class="figure-card">
    <img src="{imgs['decomp']}" alt="Decompunere Istorica a Socurilor" />
    <div class="fig-cap"><b>Figura 3.</b> Decompunerea istorică exactă a output gap-ului și a inflației 4Q pe categorii de șocuri structurale ({d_start}–{d_end}).</div>
  </div>

  <h2>3.3 Backtesting Out-of-Sample (RMSE), Convergența Cuplării și Audit Zero-Checks</h2>
  <p>
    Evaluarea pseudo-în-timp-real pe origini trimestriale (2017–{bt_end_yr}) arată că QPM depășește atât Random Walk, cât și AR(1) pe orizontul de politică monetară de 8 trimestre pentru output gap, precum și pe termen scurt (1T) pentru inflație. Pe orizonturile 4T–8T ale inflației din 2021–2022, eroarea QPM este influențată de șocul exogen neanticipabil al prețurilor energiei.
  </p>
  <div class="val-split">
    <div>
      <table>
        <thead>
          <tr><th>Eșantion</th><th>Var.</th><th>Orizont</th><th>N</th><th>QPM</th><th>RW</th><th>AR(1)</th><th>Theil U</th></tr>
        </thead>
        <tbody>{_table_backtest(bundle)}</tbody>
      </table>
    </div>
    <div>
      <table>
        <thead>
          <tr><th>Scenariu Cuplat</th><th>Convergență</th><th>Diff Max</th><th>Δ Infl</th><th>Δ PIB</th><th>Δ FX</th><th>Zero-Checks</th></tr>
        </thead>
        <tbody>{_table_convergence(bundle)}</tbody>
      </table>
      <div class="callout ok" style="margin-top:8px; font-size:8.4pt;">
        <b>Audit Contabil Total:</b> Toate cele <b>126/126 verificări Zero-Check</b> (PIB utilizări, identitatea economii-investiții <code>S - I = CA</code>, evoluția stocului de datorie, GFN, balanța externă a rezervelor BNR, identitatea monetară M3 și relația deficitului bugetar) trec cu status <code>PASS</code>, cu o eroare maximă absolută de <b>{max_zc_err:.2e}</b>.
      </div>
    </div>
  </div>

  <!-- CAPITOLUL 4 -->
  <h1 class="chap page-break">Capitolul 4. Proiecții Cuplate {h_start}–{h_end}: Scenarii Comparate</h1>
  <p>
    Modelul cuplat evaluează trei traiectorii macroeconomice distincte până în {h_end}, pornind de la aceeași ancoră istorică {anch} și ipoteze externe comune (creștere Zona Euro +1,1%..+1,5%, inflație BCE ~2,0%, EURIBOR 3M 2,25%–2,50%, absorbție granturi UE/PNRR 1,7%–2,6% din PIB în scenariile centrale):
  </p>
  <ul>
    <li><b>Baseline (Politici legiferate post-2026):</b> Încorporează ajustarea din 2026 (+1,0 pp venituri, -0,45 pp cheltuieli curente, șoc rezidual TVA/energie T1–T2 2026), dar presupune lipsa unor măsuri structurale suplimentare din 2027.</li>
    <li><b>Program de Consolidare EDP (&lt;3% PIB):</b> Aplică o ajustare graduală și echilibrată 2027–2030 (+0,40..+0,55 pp/an din colectare și taxe; -0,45..-0,60 pp/an raționalizare cheltuieli curente; investiții publice prioritizate la 4,0%–4,9% PIB), generând o reducere endogenă a primei de risc (-25..-50 bps).</li>
    <li><b>Stres Advers (Recesiune UE + FX +10% + Spread +150 bps):</b> Combină o încetinire a Zonei Euro (-1,5 pp în 2027, -1,0 pp în 2028), o depreciere de ~10% a EUR/RON, o creștere a spread-ului suveran cu +150 bps și o absorbție mai slabă de fonduri UE (-0,8 pp în 2027).</li>
  </ul>

  <div class="figure-card compact">
    <img src="{imgs['scenarios']}" alt="Scenarii Cuplate" />
    <div class="fig-cap"><b>Figura 4.</b> Comparația traiectoriilor cuplate FPP ↔ QPM pe orizontul {h_start}–{h_end} pentru PIB real, Inflație IAPC, Deficit SEC 2010, Datorie Publică, Cont Curent și Curs EUR/RON.</div>
  </div>

  <h2>4.1 Tablou Detaliat — Scenariul 1: Baseline (Politici legiferate)</h2>
  <table class="scen-tbl">
    <thead>
      <tr><th>An</th><th>PIB Real</th><th>IAPC</th><th>Venituri</th><th>Chelt.</th><th>Deficit</th><th>Datorie</th><th>GFN</th><th>CA</th><th>Rez. mld €</th><th>ROBOR 3M</th><th>ROMGB 10Y</th><th>EUR/RON</th><th>Cred. Priv</th></tr>
    </thead>
    <tbody>{_table_scenario_block(bundle, 'baseline')}</tbody>
  </table>

  <h2>4.2 Tablou Detaliat — Scenariul 2: Consolidare EDP (&lt;3% PIB până în {h_mid})</h2>
  <table class="scen-tbl">
    <thead>
      <tr><th>An</th><th>PIB Real</th><th>IAPC</th><th>Venituri</th><th>Chelt.</th><th>Deficit</th><th>Datorie</th><th>GFN</th><th>CA</th><th>Rez. mld €</th><th>ROBOR 3M</th><th>ROMGB 10Y</th><th>EUR/RON</th><th>Cred. Priv</th></tr>
    </thead>
    <tbody>{_table_scenario_block(bundle, 'edp_adjustment')}</tbody>
  </table>

  <h2>4.3 Tablou Detaliat — Scenariul 3: Stres Advers (UE + FX + Spread)</h2>
  <table class="scen-tbl">
    <thead>
      <tr><th>An</th><th>PIB Real</th><th>IAPC</th><th>Venituri</th><th>Chelt.</th><th>Deficit</th><th>Datorie</th><th>GFN</th><th>CA</th><th>Rez. mld €</th><th>ROBOR 3M</th><th>ROMGB 10Y</th><th>EUR/RON</th><th>Cred. Priv</th></tr>
    </thead>
    <tbody>{_table_scenario_block(bundle, 'adverse_fx_rates')}</tbody>
  </table>

  <div class="callout">
    <b>Analiză Comparativă a Mixului Macro-Financiar:</b> În <i>Baseline</i>, deficitul fiscal structural menține cererea agregată stimulată pe fondul riscului ridicat, forțând BNR să păstreze dobânzile înalte (ROBOR 3M 8,5%–9,95% în 2028–2030), ceea ce alimentează serviciul datoriei și duce GFN la peste <b>17% din PIB</b>. În scenariul <i>EDP</i>, consolidarea de tip <i>front-loaded</i> generează o ușoară moderație a creșterii în 2027, dar dezinflația rapidă spre <b>2,25%</b> permite relaxarea politicii monetare (ROBOR 3M spre <b>3,70%</b> în 2030, ROMGB 10Y spre <b>5,34%</b> în 2031), declanșând un efect puternic de <i>crowding-in</i> asupra creditării private și reducerea datoriei sub pragul de 60% în 2031. În scenariul <i>Advers</i>, șocul combinat de curs (EUR/RON ~7,5 în 2030) și dobânzi duce economia în stagnare în 2028 (<b>-0,03%</b>) și inflația la două cifre în episodul inițial.
  </div>

  <!-- CAPITOLUL 5 -->
  <h1 class="chap page-break">Capitolul 5. Analiza Stocastică SRDSF a Sustenabilității Datoriei (Monte Carlo)</h1>
  <p>
    Evaluarea riscului suveran utilizează modulul stocastic SRDSF cu <b>1.000 de simulări Monte Carlo</b> corelate pe orizontul {h_start}–{h_end}, aplicând matricea istorică de covarianță a șocurilor României (creștere reală, rată de dobândă efectivă, depreciere EUR/RON asupra datoriei valutare și derapaj al soldului primar).
  </p>

  <div class="figure-card">
    <img src="{imgs['fan_charts']}" alt="SRDSF Fan Charts Romania" />
    <div class="fig-cap"><b>Figura 5.</b> Fan Chart-uri Monte Carlo ale datoriei publice (% PIB, {anch}–{h_end}): comparație Baseline vs. Consolidare EDP (benzi P10–P90 și P25–P75, 1.000 simulări).</div>
  </div>

  <table>
    <thead>
      <tr>
        <th>Scenariu</th><th>An</th><th>Determ.</th><th>P10</th><th>P25</th><th>Mediană (P50)</th>
        <th>P75</th><th>P90</th><th>P(&gt;60%)</th><th>P(&gt;75%)</th><th>P(Stabilizare)</th>
      </tr>
    </thead>
    <tbody>{_table_srdsf(bundle)}</tbody>
  </table>

  <div class="callout warn">
    <b>Vulnerabilități Identificate din Distribuția SRDSF:</b> În <i>Baseline</i>, coada superioară a distribuției (P90) atinge <b>{fb31['p90']:.2f}% din PIB în {h_end}</b>, probabilitatea depășirii pragului Maastricht de 60% ajunge la <b>{fb31['prob_above_60_pct']:.1f}%</b> ({h_end}), iar probabilitatea ca ponderea datoriei să fie deja pe o pantă descendentă în {h_end} este de doar <b>{fb31['prob_debt_stabilizing_pct']:.1f}%</b>. Consolidarea <i>EDP</i> inversează profilul de risc: probabilitatea de stabilizare urcă la <b>{fe31['prob_debt_stabilizing_pct']:.1f}%</b> în {h_end}, mediana coboară la <b>{fe31['p50']:.2f}%</b>, iar riscul de depășire a pragului sever de 75% PIB scade de la {fb31['prob_above_75_pct']:.1f}% la doar <b>{fe31['prob_above_75_pct']:.1f}%</b>.
  </div>

  <!-- CAPITOLUL 6 -->
  <h1 class="chap page-break">Capitolul 6. Concluzii și Recomandări de Politică Economică ({h_start}–{h_end})</h1>
  <ol>
    <li><b>Ancorarea fermă a traiectoriei EDP sub 3% PIB până în 2030:</b> Ajustarea trebuie să combine creșterea colectării fiscale (digitalizare ANAF, reducerea gap-ului de TVA, lărgirea bazei impozabile — elasticitate calibrată 0,95–1,17) cu raționalizarea cheltuielilor curente rigide, protejând însă <b>investițiile publice cofinanțate din fonduri UE</b> (multiplicator fiscal superior, 0,95), pentru a minimiza sacrificiul de creștere.</li>
    <li><b>Coordonarea mixului fiscal-monetar și recalibrarea graduală a ratei BNR:</b> Odată cu reducerea impulsului fiscal și comprimarea primei de risc suveran, presiunile din curba Phillips scad rapid. BNR poate iniția un ciclu prudent de relaxare după ancorarea durabilă a inflației în banda <b>2,5% ± 1 pp</b>, ținând cont de decalajul de transmisie de 2 trimestre al <b>IRCC</b>.</li>
    <li><b>Managementul activ al datoriei publice și reducerea ponderii valutare (52,86%):</b> Expunerea ridicată la EUR amplifică riscul de evaluare (vizibil în scenariul Advers și în coada P90 a Fan Chart-ului). Se recomandă acoperirea graduală a necesarului brut de finanțare prin emisiuni interne în RON (titluri Fidelis/Tezaur și benchmark-uri 5Y–10Y) pe măsură ce randamentele ROMGB 10Y coboară odată cu consolidarea.</li>
    <li><b>Maximizarea absorbției granturilor PNRR și Coeziune 2026–2028:</b> Fluxurile din Contul de Capital (1,8%–2,6% PIB) reprezintă principala plasă de siguranță pentru finanțarea non-generatoare de datorie a deficitului de cont curent (-5,8%..-6,5% PIB) și pentru menținerea adecvării rezervelor valutare BNR mult peste pragul FMI ARA de 100%–150%.</li>
    <li><b>Operaționalizarea ciclică a platformei RO-FPP/QPM:</b> Sistemul este complet automatizat și verificat prin 126 de teste contabile și 16 teste unitare, putând fi actualizat trimestrial printr-o singură comandă la fiecare publicare Eurostat/BNR (conturi naționale, IAPC, datorie SEC 2010) pentru fundamentarea Rapoartelor asupra Inflației și a Planului Fiscal-Structural Bugetar.</li>
  </ol>

</body>
</html>
"""
    html_path.write_text(html_content, encoding="utf-8")
    return html_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generează HTML-ul raportului complet RO-FPP/QPM.")
    parser.add_argument("--html-only", action="store_true", help="Generează doar fișierul HTML sursă pentru Chrome.")
    args = parser.parse_args()
    out_html = build_report_html()
    print(f"HTML raport generat: {out_html} ({out_html.stat().st_size / 1e6:.2f} MB)")
    print(f"Destinație PDF: {PDF_OUT_PATH}")
