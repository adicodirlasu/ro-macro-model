# Model Macroeconomic Integrat pentru România (`RO-FPP/QPM`)

Acest director conține implementarea operațională a **Fazei 1 (Infrastructură Date & ETL)** pentru modelul macroeconomic integrat al României, construit pe arhitectura hibridă FMI (**FPP pe 4 sectoare + QPM + SRDSF**) descrisă în documentul metodologic `../Model_Macroeconomic_Romania_Metodologie_si_Date_FMI.pdf`.

## Structura Proiectului

```text
Gemini/
├── README.md
├── config/
│   └── series_catalog.yaml           # Catalogul filtrelor API Eurostat & BCE
├── data/
│   ├── raw/                          # Date brute JSON/CSV descărcate + _fetch_manifest.json
│   ├── manual/                       # Template-uri CSV pentru seriile BNR & MFP
│   │   ├── bnr_manual_series.csv
│   │   └── mfp_manual_series.csv
│   └── processed/                    # Panouri curate (Parquet/CSV) și zero_checks_historical.csv
├── src/
│   ├── etl/
│   │   ├── eurostat_client.py        # Client Eurostat Statistics API v1.0 (JSON-stat 2.0)
│   │   ├── ecb_client.py             # Client ECB Data Portal REST API (SDMX-CSV)
│   │   ├── fetch_all.py              # Orchestrator descărcare live
│   │   └── build_master_db.py        # Asamblare panou trimestrial/anual + Zero-Checks
│   └── reports/
│       └── export_fpp_workbook.py    # Export Excel multi-tab stil FMI
├── outputs/
│   └── RO_FPP_Master_Database.xlsx   # Workbook master cu 7 foi formatate
└── tests/
    └── test_accounting_identities.py # Teste automate de consistență și acoperire
```

## Ce date sunt deja descărcate automat (2005–2026)

- **Sector Real (`namq_10_gdp`, `namq_10_a10`, `namq_10_lp_ulc`, `une_rt_q`):** PIB nominal (NSA/SCA) și real în volume înlănțuite (`CLV20_MNAC`) pe utilizări pentru România și Zona Euro (`EA20`), VAB pe ramuri cu izolarea agriculturii (`nace_r2=A`) pentru derivarea **PIB non-agricol**, ULC și șomaj BIM.
- **Prețuri (`prc_hicp_midx`, `sts_inpp_m`):** HICP România & Zona Euro (Headline, Core, Alimente, Energie, Servicii) și IPPI industrie.
- **Sector Fiscal SEC 2010 (`gov_10q_ggnfa`, `gov_10q_ggdebt`):** Venituri totale (`TR`), cheltuieli (`TE`), sold bugetar (`B9`), dobânzi (`D41PAY`), salarii publice (`D1PAY`), prestații sociale (`D62PAY`), investiții publice (`P51G`), impozite/contribuții și datoria publică Maastricht (`GD`).
- **Sector Extern BPM6 (`bop_c6_q`):** Cont Curent (`CA`), Bunuri (`G`), Servicii (`S`), Venituri Primare (`IN1`), Venituri Secundare (`IN2`) și Cont de Capital (`KA`).
- **Monetar & Piețe Financiare (`irt_st_m`, `irt_lt_mcby_m`, `ert_eff_ic_q` + BCE `EXR`/`FM`):** `ROBOR 3M` și `ROBOR ON`, `EURIBOR 3M`, rata facilității de depozit BCE, randamente `ROMGB 10Y` și `Bund 10Y` (spread suveran), `NEER`/`REER`, curs `EUR/RON` (medie și EoP) și `USD/RON`.

## Cum se actualizează și se rulează pipeline-ul

```bash
# 1. Descărcare live din API-urile Eurostat și BCE
python3 src/etl/fetch_all.py

# 2. Construire bază de date master (trimestrial + anual) și verificări Zero-Check
python3 src/etl/build_master_db.py

# 3. Export workbook Excel multi-tab stil FMI
python3 src/reports/export_fpp_workbook.py

# 4. Rulare teste de consistență contabilă
python3 -m unittest discover -s tests -v
```

## Completarea seriilor naționale (opțional — suprascriere BNR/MFP)

Pentru suprascrierea ancorei monetare (M3/NFA/DC_g din BNR) sau a execuției cash MFP, completați cele două fișiere CSV din `data/manual/` cu serii lunare/trimestriale (`YYYY-MM` sau `YYYY-Q#`):
- `bnr_manual_series.csv`: rata de politică monetară BNR, coridorul facilităților, **IRCC**, inflația **CORE2 ajustat** (BNR), bilanțul monetar (**M3, NFA, DC_g, DC_priv, OIN**) și rezervele internaționale BNR.
- `mfp_manual_series.csv`: execuția lunară cash a BGC (venituri, cheltuieli, sold), ponderea datoriei în valută (`debt_fx_share_pct`) și fluxurile PNRR/Coeziune.

---

## Faza 2 — Stratul 1 FPP (4 Sectoare + SRDSF) și Proiecții 2026–2031

Faza 2 extinde baza istorică cu ponderea exactă a datoriei în valută (`gov_10dd_dcur`, ~52,86% în 2025) și Poziția Investițională Internațională (`bop_iip6_q`, rezerve ~77,2 mld. EUR la final de 2025), estimează econometric ecuațiile comportamentale ECM și elasticitățile fiscale (`2006–2025`) și rulează motorul integrat FPP + SRDSF pe 3 scenarii comparative:

1. **`baseline`**: Politici legiferate post-2026 (consolidarea 2025–2026 inclusă; fără măsuri noi din 2027).
2. **`edp_adjustment`**: Program de consolidare structurală graduală (`2027–2030`) care aduce deficitul SEC 2010 sub pragul EDP de `<3%` din PIB, stabilizează datoria publică și reduce deficitul de cont curent.
3. **`adverse_fx_rates`**: Stres combinat SRDSF (încetinire Zona Euro, depreciere `EUR/RON +10%` în 2027, spread suveran `+150 bps`, absorbție UE redusă).

### Rulare Faza 2

```bash
# 1. Estimare econometrică ECM & elasticități fiscale + simulare cele 3 scenarii (Gauss-Seidel + 7 Zero-Checks)
python3 src/models/run_fpp_scenarios.py

# 2. Export workbook Excel multi-tab de proiecții (8 foi)
python3 src/reports/export_fpp_projections.py

# 3. Rulare suită completă de teste (Faza 1 + Faza 2)
python3 -m unittest discover -s tests -v
```

### Livrabile Faza 2 (`outputs/`)
- `outputs/fpp_estimated_parameters.json` — Parametri ECM estimați & calibrați (cu t-stat și R²).
- `outputs/fpp_scenarios_summary.csv` și `outputs/fpp_zero_checks_forecast.csv` — Sumar comparativ și cele 126 verificări contabile pe prognoză.
- `outputs/RO_FPP_Projections_2026_2031.xlsx` — Workbook Excel instituțional cu 8 foi (`Scenarios_Compare`, `FPP_Baseline`, `FPP_EDP_Adjustment`, `FPP_Adverse_Stress`, `SRDSF_Debt_Dynamics`, `External_Monetary`, `Scenarios_Long`, `Zero_Checks_Forecast`).

---

## Faza 3 — Stratul 2 Trimestrial QPM, PIB Potențial (MVF + Cobb–Douglas) & Validare IRF

Faza 3 implementează blocul trimestrial semi-structural neo-keynesian (**QPM**), aliniat la cadrul FMI QPM și BNR MAPM:
- **`src/models/potential_gdp_mvf.py`**: Estimează PIB-ul potențial non-agricol, *output gap*-ul și `NAWRU` prin **Filtru Kalman Multivariat (MVF)** (PIB + Legea lui Okun + Curba Phillips) și **Funcție de Producție Cobb–Douglas** (stoc de capital prin inventar permanent + muncă + TFP), plus proxy-ul istoric `IRCC` conform OUG 19/2019.
- **`src/models/qpm_engine.py`**: Rezolvă sistemul dinamic cu anticipații *forward-looking* prin metoda **Fair–Taylor** (Curba IS cu condiții monetare reale ROBOR/IRCC și curs real, Curba Phillips dezagregată Core/Alimente/Energie, Regula Taylor a BNR cu ținta `2,5% ± 1 pp`, UIP modificată pe cursul real).
- **`src/models/run_qpm.py`**: Generează cele **5 Funcții de Răspuns la Impuls (IRF) canonice** (politică monetară `+100 bps`, consolidare fiscală `-1 pp`, depreciere `EUR/RON +5%`, recesiune Zona Euro `-1 pp`, șoc ofertă energie/TVA), prognozele `2026Q1–2031Q4` (`baseline` și `edp_adjustment`) și 2 grafice diagnostic PNG.

### Rulare Faza 3

```bash
# 1. Estimare PIB potențial MVF/CD, IRF-uri canonice, prognoze QPM & grafice PNG
python3 src/models/run_qpm.py

# 2. Export workbook Excel QPM (6 foi)
python3 src/reports/export_qpm_workbook.py

# 3. Rulare suită completă de teste (Faza 1 + Faza 2 + Faza 3)
python3 -m unittest discover -s tests -v
```

---

## Faza 4 — Cuplare Bidirecțională FPP ↔ QPM, Validare Empirică & Simulări Monte Carlo SRDSF

Faza 4 realizează integrarea completă în buclă închisă între Stratul 1 (**FPP + SRDSF**) și Stratul 2 (**QPM**), împreună cu protocolul complet de validare din Capitolul 5 al documentului metodologic:
- **`src/models/coupled_fpp_qpm.py`**: Buclă iterativă bidirecțională (QPM → creștere PIB real, inflație, curs `EUR/RON` și `ROBOR 3M` spre FPP; FPP/SRDSF → primă de risc suveran și impuls fiscal spre QPM), cu 126 verificări *Zero-Check* (`PASS`).
- **`src/models/validation_suite.py`**: Descompunere istorică exactă a șocurilor (`2015Q1–2025Q4`) și backtesting *out-of-sample* (`RMSE` la `1T, 4T, 8T` comparat cu *Random Walk* și `AR(1)`).
- **`src/models/srdsf_fan_charts.py`**: 1.000 de simulări Monte Carlo corelate pentru distribuția datoriei publice (`P10–P90` și probabilități de stabilizare / depășire praguri).

### Rulare Faza 4

```bash
# 1. Cuplare FPP↔QPM, descompunere istorică, backtesting, Monte Carlo SRDSF & 3 grafice PNG
python3 src/models/run_phase4.py

# 2. Export workbook Excel consolidat (7 foi)
python3 src/reports/export_phase4_workbook.py

# 3. Rulare suită completă de teste (Faza 1 + Faza 2 + Faza 3 + Faza 4)
python3 -m unittest discover -s tests -v
```

---

## Faza 5 — Livrabile Finale (Dashboard Interactiv, Raport PDF, Prezentare PowerPoint)

Faza 5 livrează interfața interactivă de decizie și raportare executivă/tehnică bazată pe toate estimările și proiecțiile cuplate din Fazele 1–4:

- **`src/reports/build_html_dashboard.py` → `outputs/RO_Macro_Dashboard.html`**: Dashboard interactiv 100% offline (Plotly JS încorporat, 6 tab-uri: Sumar Executiv & Scenarii, SRDSF Fan Charts, QPM & PIB Potențial, IRF & Backtesting OOS, Parametri ECM & 4 Sectoare FPP, Simulator Interactiv client-side).
- **`src/dashboard/app.py`**: Aplicație interactivă **Streamlit + Plotly** cu simulator live conectat direct la motorul cuplat `run_coupled_scenario` (verificare automată 100% Zero-Checks).
- **`src/reports/build_final_pdf_report.py` → `outputs/Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf`**: Raport complet de 9 pagini A4 (Metodologie FPP/QPM/SRDSF, estimări ECM, grafice încorporate, backtesting OOS, scenarii 2026–2031, analiză stocastică SRDSF și recomandări de politică economică).
- **`src/reports/paper_econometrics.py` + `src/reports/build_research_paper.py` → `outputs/Research_Paper_Model_Macroeconomic_Romania_RO_FPP_QPM.pdf`**: Lucrare științifică tip *IMF Working Paper* (15 pagini A4) cu *Literature Review* (21 referințe), specificația matematică completă (23 ecuații), teste ADF (`11` serii $I(1)$), estimarea detaliată a fiecărei ecuații (Engle–Granger + HAC Newey–West + DW/BG/JB/BP + OLS-HAC auxiliar pe QPM/Spread + MVF MLE *pile-up* vs. Cobb–Douglas), testarea modelului (126 Zero-Checks, 5 IRF, Decompunere istorică, Backtesting RMSE), simulări cuplate și SRDSF Monte Carlo.
- **`src/reports/build_pptx_presentation.py` → `outputs/Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx`**: Prezentare executivă 16:9 OOXML nativă cu 12 slide-uri editabile (tabele native PowerPoint, diagrame vectoriale și figuri încorporate).

### Rulare Faza 5

```bash
# 1. Deschidere directă Dashboard HTML offline (macOS)
open outputs/RO_Macro_Dashboard.html

# 2. Lansare aplicație interactivă Streamlit (cu simulator live FPP↔QPM)
streamlit run src/dashboard/app.py

# 3. Regenerare artefacte Faza 5 (HTML dashboard, sursă HTML raport, PPTX)
python3 -m src.reports.run_phase5

# 4. Rulare suită completă de teste (Fazele 1–5)
python3 -m unittest discover -s tests -v
```

---

## Website GitHub Pages (`docs/` → `adicodirlasu/ro-macro-model`)

Portalul web static bilingv (`RO | EN`) al modelului este generat în `docs/` prin `src/reports/build_github_site.py` și publicat automat la:
- **URL GitHub Pages:** `https://adicodirlasu.github.io/ro-macro-model/`
- **Conținut (`docs/index.html`):** Sumar Executiv KPI, Dashboard Interactiv Plotly offline pe 5 tab-uri, Simulator Interactiv de Politici cu slidere, Metodologie & Rezultate ECM, descărcare directă pentru Research Paper PDF, Raport Executiv PDF, Prezentare PPTX și Workbook Excel (`docs/downloads/`), plus casetă de citare BibTeX.
- **Monitorizare Trafic (Google Analytics 4 + Consent Mode v2):** Configurat în [`config/site_config.yaml`](config/site_config.yaml) cu banner GDPR bilingv (`RO | EN`), `analytics_storage: "denied"` implicit până la acordul vizitatorului, anonimizare IP și 8 evenimente dedicate (`file_download`, `language_switch`, `dashboard_tab_view`, `irf_shock_select`, `fpp_sector_select`, `simulator_preset`, `simulator_adjust`, `bibtex_copy`).

```bash
# Regenerare website static GitHub Pages în docs/ (citind config/site_config.yaml)
python3 -m src.reports.build_github_site

# Sau activare directă cu Measurement ID-ul dvs. GA4 real:
python3 -m src.reports.build_github_site --ga4-id G-XXXXXXXXXX
```

---

## Reîmprospătare Trimestrială Automată (`refresh_quarterly`)

Modelul dispune de un pipeline complet automatizat cu **orizont mobil dinamic** (ancoră istorică detectată automat din datele Eurostat și BCE SDMX, plus 6 ani de prognoză anuală FPP și 24 trimestre QPM), racordare automată a seriilor IAPC/HICP rebazate (`prc_hicp_midx` `I15` + `prc_hicp_minr` `I25` 2025=100) și gate de calitate strict (`Zero-Checks` + suită completă de teste unitare):

- **Orchestrator local / CI:** `python3 -m src.refresh_quarterly` (opțional `--sync-onedrive` pentru copierea Research Paper PDF în folderul părinte OneDrive și `--skip-fetch` pentru rulare offline). Produce `outputs/data_vintage.json` și `outputs/quarterly_refresh_summary.md`.
- **GitHub Actions (Cloud):** [`.github/workflows/quarterly_refresh.yml`](.github/workflows/quarterly_refresh.yml) rulează trimestrial pe **25 Ianuarie, 25 Aprilie, 25 Iulie și 25 Octombrie** la `06:00 UTC` (sau manual via `workflow_dispatch`), re-estimează modelul, regenerează toate livrabilele și publică automat pe `main` și GitHub Pages **doar dacă 100% din verificări și teste trec**.
- **Automatizare locală Antigravity (`RO-FPP/QPM Quarterly Macro Refresh`):** programată trimestrial la `10:00 Europe/Bucharest` (25 Ian/Apr/Iul/Oct) pentru sincronizarea completă în OneDrive și sumarul executiv local.


