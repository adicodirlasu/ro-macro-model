"""Construiește baza de date master trimestrială și anuală (2005–prezent) pentru RO-FPP/QPM."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
START_Q = "2005-Q1"


def _to_q_period(series_time: pd.Series) -> pd.PeriodIndex:
    """Convertește stringuri YYYY-Q# sau YYYY-MM sau YYYY-MM-DD în PeriodIndex trimestrial."""
    s = series_time.astype(str).str.strip()
    # Format YYYY-Q1 -> YYYYQ1
    s_norm = s.str.replace("-", "", regex=False)
    # Dacă e format lunar YYYYMM (6 cifre) sau zilnic YYYYMMDD (8 cifre)
    is_monthly = s.str.match(r"^\d{4}-\d{2}$")
    is_daily = s.str.match(r"^\d{4}-\d{2}-\d{2}$")
    if is_monthly.any() or is_daily.any():
        dt = pd.to_datetime(s, errors="coerce")
        return dt.dt.to_period("Q")
    return pd.PeriodIndex(s_norm, freq="Q")


def _extract_eurostat_series(
    df: pd.DataFrame,
    filters: dict[str, str],
    col_name: str,
) -> pd.Series:
    """Extrage o singură serie trimestrială dintr-un DataFrame tidy Eurostat."""
    sub = df.copy()
    for k, v in filters.items():
        if k in sub.columns:
            sub = sub[sub[k] == v]
    if sub.empty:
        return pd.Series(dtype=float, name=col_name)
    idx = _to_q_period(sub["time"])
    s = pd.Series(pd.to_numeric(sub["value"], errors="coerce").values, index=idx, name=col_name)
    s = s.groupby(level=0).mean().sort_index()
    return s


def _load_ecb_monthly_to_quarterly(filename: str, col_name: str, agg: str = "mean") -> pd.Series:
    """Încarcă o serie lunară/zilnică BCE și o agregă la frecvență trimestrială."""
    path = RAW_DIR / filename
    if not path.exists():
        return pd.Series(dtype=float, name=col_name)
    df = pd.read_csv(path)
    df["dt"] = pd.to_datetime(df["time"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["dt", "value"]).sort_values("dt")
    df["q"] = df["dt"].dt.to_period("Q")
    if agg == "last":
        s = df.groupby("q")["value"].last()
    else:
        s = df.groupby("q")["value"].mean()
    s.name = col_name
    return s


def _pick_first_available_unit(df: pd.DataFrame, candidates: Iterable[str], check_col: str = "unit") -> str:
    """Selectează prima unitate disponibilă dintr-o listă ordonată de preferințe."""
    available = set(df[check_col].dropna().unique())
    for u in candidates:
        if u in available:
            return u
    return next(iter(available))


def _splice_hicp_monthly(hicp_raw: pd.DataFrame, geo: str, coicop: str) -> pd.Series:
    """Îmbină continuu seriile lunare HICP I25 (baza 2025=100) și I15 (baza 2015=100)."""
    base_mask = (hicp_raw["geo"] == geo) & (hicp_raw["coicop"] == coicop)

    def _monthly_series(unit_code: str) -> pd.Series:
        sub = hicp_raw[base_mask & (hicp_raw["unit"] == unit_code)].copy()
        if sub.empty:
            return pd.Series(dtype=float)
        sub["time_str"] = sub["time"].astype(str).str.strip()
        sub["val"] = pd.to_numeric(sub["value"], errors="coerce")
        sub = sub.dropna(subset=["val"])
        if sub.empty:
            return pd.Series(dtype=float)
        return sub.groupby("time_str")["val"].mean().sort_index()

    s_i25 = _monthly_series("I25")
    s_i15 = _monthly_series("I15")

    if not s_i25.empty and not s_i15.empty:
        overlap = s_i25.index.intersection(s_i15.index)
        overlap = overlap[(s_i25.loc[overlap] > 0) & (s_i15.loc[overlap] > 0)]
        if len(overlap) > 0:
            scale = float((s_i25.loc[overlap] / s_i15.loc[overlap]).median())
            spliced = s_i25.combine_first(s_i15 * scale)
            return spliced.sort_index()
        return s_i25
    if not s_i25.empty:
        return s_i25
    return s_i15


def build_quarterly_panel() -> pd.DataFrame:
    """Asamblează toate seriile din data/raw într-un panou trimestrial curat (2005Q1–prezent)."""
    gdp_raw = pd.read_csv(RAW_DIR / "eurostat_namq_10_gdp.csv")
    a10_raw = pd.read_csv(RAW_DIR / "eurostat_namq_10_a10.csv")
    ulc_raw = pd.read_csv(RAW_DIR / "eurostat_namq_10_lp_ulc.csv")
    une_raw = pd.read_csv(RAW_DIR / "eurostat_une_rt_q.csv")
    hicp_raw = pd.read_csv(RAW_DIR / "eurostat_prc_hicp_midx.csv")
    hicp_minr_path = RAW_DIR / "eurostat_prc_hicp_minr.csv"
    if hicp_minr_path.exists():
        hicp_minr = pd.read_csv(hicp_minr_path).rename(columns={"coicop18": "coicop"})
        if "coicop" in hicp_minr.columns:
            hicp_minr["coicop"] = hicp_minr["coicop"].replace({"TOTAL": "CP00"})
        hicp_raw = pd.concat([hicp_raw, hicp_minr], ignore_index=True)
    inpp_raw = pd.read_csv(RAW_DIR / "eurostat_sts_inpp_m.csv")
    gov_raw = pd.read_csv(RAW_DIR / "eurostat_gov_10q_ggnfa.csv")
    debt_raw = pd.read_csv(RAW_DIR / "eurostat_gov_10q_ggdebt.csv")
    irt_st_raw = pd.read_csv(RAW_DIR / "eurostat_irt_st_q.csv")
    irt_lt_raw = pd.read_csv(RAW_DIR / "eurostat_irt_lt_mcby_m.csv")
    eff_raw = pd.read_csv(RAW_DIR / "eurostat_ert_eff_ic_q.csv")
    bop_raw = pd.read_csv(RAW_DIR / "eurostat_bop_c6_q.csv")

    clv_unit = _pick_first_available_unit(gdp_raw, ["CLV20_MNAC", "CLV15_MNAC", "CLV10_MNAC"])
    a10_clv_unit = _pick_first_available_unit(a10_raw, ["CLV20_MNAC", "CLV15_MNAC", "CLV10_MNAC"])
    ulc_unit = _pick_first_available_unit(ulc_raw, ["I20", "I15", "I10"])
    inpp_unit = _pick_first_available_unit(inpp_raw, ["I21", "I15"])
    eff_unit = _pick_first_available_unit(eff_raw, ["I20", "I15"])

    series_list: list[pd.Series] = []

    # 1. Sector Real — PIB nominal (NSA pentru aditivitate contabilă + SCA pentru analiză ciclică) & real (CLV SCA)
    for item, alias in [
        ("B1GQ", "gdp"),
        ("P31_S14_S15", "cons_priv"),
        ("P3_S13", "cons_gov"),
        ("P5G", "gfcf_tot_inv"),
        ("P51G", "gfcf"),
        ("P6", "exports"),
        ("P7", "imports"),
    ]:
        series_list.append(
            _extract_eurostat_series(
                gdp_raw, {"geo": "RO", "na_item": item, "s_adj": "NSA", "unit": "CP_MNAC"}, f"{alias}_nom_nsa_mln_ron"
            )
        )
        series_list.append(
            _extract_eurostat_series(
                gdp_raw, {"geo": "RO", "na_item": item, "s_adj": "SCA", "unit": clv_unit}, f"{alias}_real_sca_clv"
            )
        )
        series_list.append(
            _extract_eurostat_series(
                gdp_raw, {"geo": "RO", "na_item": item, "s_adj": "NSA", "unit": clv_unit}, f"{alias}_real_nsa_clv"
            )
        )

    # PIB Zona Euro (EA20) real SCA
    series_list.append(
        _extract_eurostat_series(
            gdp_raw, {"geo": "EA20", "na_item": "B1GQ", "s_adj": "SCA", "unit": clv_unit}, "gdp_ea20_real_sca_clv"
        )
    )

    # VAB pe ramuri (Total, Agricultură, Industrie, Construcții) pentru izolare PIB non-agricol
    for nace, alias in [("TOTAL", "gva_total"), ("A", "gva_agri"), ("B-E", "gva_ind"), ("F", "gva_constr")]:
        series_list.append(
            _extract_eurostat_series(
                a10_raw,
                {"geo": "RO", "na_item": "B1G", "nace_r2": nace, "s_adj": "SCA", "unit": a10_clv_unit},
                f"{alias}_real_sca_clv",
            )
        )
        series_list.append(
            _extract_eurostat_series(
                a10_raw,
                {"geo": "RO", "na_item": "B1G", "nace_r2": nace, "s_adj": "NSA", "unit": "CP_MNAC"},
                f"{alias}_nom_nsa_mln_ron",
            )
        )

    # Piața muncii: ULC și Șomaj BIM
    series_list.append(
        _extract_eurostat_series(
            ulc_raw, {"geo": "RO", "na_item": "NULC_PER", "s_adj": "SCA", "unit": ulc_unit}, "ulc_ro_idx"
        )
    )
    series_list.append(
        _extract_eurostat_series(
            une_raw, {"geo": "RO", "s_adj": "SA", "age": "Y15-74", "sex": "T", "unit": "PC_ACT"}, "unemp_ilo_sa_pct"
        )
    )

    # 2. Prețuri și Inflație (HICP lunar I25+I15 -> trimestrial medie, plus IPPI)
    for geo, g_tag in [("RO", "ro"), ("EA20", "ea20")]:
        for coicop, c_tag in [
            ("CP00", "all"),
            ("TOT_X_NRG_FOOD", "core"),
            ("FOOD", "food"),
            ("NRG", "energy"),
            ("SERV", "services"),
            ("IGD", "goods"),
        ]:
            s_m = _splice_hicp_monthly(hicp_raw, geo, coicop)
            if not s_m.empty:
                q_idx = _to_q_period(pd.Series(s_m.index, index=s_m.index))
                s = pd.Series(s_m.values, index=q_idx).groupby(level=0).mean().sort_index()
                s.name = f"hicp_{g_tag}_{c_tag}_idx"
                series_list.append(s)

    inpp_sub = inpp_raw[(inpp_raw["geo"] == "RO") & (inpp_raw["unit"] == inpp_unit)].copy()
    if not inpp_sub.empty:
        inpp_sub["q_time"] = _to_q_period(inpp_sub["time"])
        s_inpp = inpp_sub.groupby("q_time")["value"].mean()
        s_inpp.name = "ippi_ro_idx"
        series_list.append(s_inpp)

    # 3. Sector Fiscal SEC 2010 (mil. RON și % PIB)
    for na_item, alias in [
        ("TR", "gov_rev"),
        ("TE", "gov_exp"),
        ("B9", "gov_bal"),
        ("D41PAY", "gov_interest"),
        ("D1PAY", "gov_comp_emp"),
        ("D62PAY", "gov_soc_ben"),
        ("P51G", "gov_inv"),
        ("D2REC", "gov_tax_prod_vat"),
        ("D5REC", "gov_tax_inc_wealth"),
        ("D61REC", "gov_soc_contrib"),
    ]:
        series_list.append(
            _extract_eurostat_series(
                gov_raw, {"geo": "RO", "sector": "S13", "s_adj": "NSA", "na_item": na_item, "unit": "MIO_NAC"}, f"{alias}_mln_ron"
            )
        )
        series_list.append(
            _extract_eurostat_series(
                gov_raw, {"geo": "RO", "sector": "S13", "s_adj": "NSA", "na_item": na_item, "unit": "PC_GDP"}, f"{alias}_pct_gdp"
            )
        )

    series_list.append(
        _extract_eurostat_series(
            debt_raw, {"geo": "RO", "sector": "S13", "na_item": "GD", "unit": "MIO_NAC"}, "gov_debt_mln_ron"
        )
    )
    series_list.append(
        _extract_eurostat_series(
            debt_raw, {"geo": "RO", "sector": "S13", "na_item": "GD", "unit": "PC_GDP"}, "gov_debt_pct_gdp"
        )
    )

    # 4. Piețe Financiare & Curs Efectiv (preferăm irt_st_m agregat trimestrial pentru acoperire completă RO 2005–2026)
    irt_st_m_path = RAW_DIR / "eurostat_irt_st_m.csv"
    if irt_st_m_path.exists():
        irt_m_raw = pd.read_csv(irt_st_m_path)
        irt_m_raw["q_time"] = _to_q_period(irt_m_raw["time"])
        for geo, int_rt, alias in [
            ("RO", "IRT_M3", "robor_3m_pct"),
            ("RO", "IRT_DTD", "robor_on_pct"),
            ("EA", "IRT_M3", "euribor_3m_pct"),
        ]:
            sub = irt_m_raw[(irt_m_raw["geo"] == geo) & (irt_m_raw["int_rt"] == int_rt)]
            if not sub.empty:
                s = sub.groupby("q_time")["value"].mean()
                s.name = alias
                series_list.append(s)
    else:
        series_list.append(
            _extract_eurostat_series(irt_st_raw, {"geo": "RO", "int_rt": "IRT_M3"}, "robor_3m_pct")
        )
        series_list.append(
            _extract_eurostat_series(irt_st_raw, {"geo": "EA", "int_rt": "IRT_M3"}, "euribor_3m_pct")
        )

    irt_lt_raw["q_time"] = _to_q_period(irt_lt_raw["time"])
    for geo, alias in [("RO", "romgb_10y_pct"), ("DE", "bund_10y_pct")]:
        sub = irt_lt_raw[(irt_lt_raw["geo"] == geo) & (irt_lt_raw["int_rt"] == "MCBY")]
        if not sub.empty:
            s = sub.groupby("q_time")["value"].mean()
            s.name = alias
            series_list.append(s)

    for exch_rt, alias in [
        ("NEER_EA20", "neer_ea20_idx"),
        ("REER_EA20_CPI", "reer_ea20_cpi_idx"),
        ("REER_EA20_ULCT", "reer_ea20_ulc_idx"),
        ("NEER_IC42", "neer_ic42_idx"),
        ("REER_IC42_CPI", "reer_ic42_cpi_idx"),
    ]:
        series_list.append(
            _extract_eurostat_series(eff_raw, {"geo": "RO", "exch_rt": exch_rt, "unit": eff_unit}, alias)
        )

    # 5. Sector Extern BPM6 (strict sector10 == 'S1', mil. EUR)
    for bop_item, alias in [
        ("CA", "bop_ca"),
        ("G", "bop_goods"),
        ("S", "bop_services"),
        ("IN1", "bop_prim_inc"),
        ("IN2", "bop_sec_inc"),
        ("KA", "bop_ka"),
    ]:
        series_list.append(
            _extract_eurostat_series(
                bop_raw,
                {"geo": "RO", "sector10": "S1", "sectpart": "S1", "stk_flow": "BAL", "bop_item": bop_item},
                f"{alias}_mln_eur",
            )
        )

    # 5b. Poziția Investițională Internațională (IIP) & Rezerve BNR (bop_iip6_q)
    iip_path = RAW_DIR / "eurostat_bop_iip6_q.csv"
    if iip_path.exists():
        iip_raw = pd.read_csv(iip_path)
        fa_assets = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "A_LE", "bop_item": "FA"}, "iip_assets_mln_eur"
        )
        fa_d_a = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "A_LE", "bop_item": "FA__D__F"}, "_tmp_da"
        )
        fa_p_a = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "A_LE", "bop_item": "FA__P__F"}, "_tmp_pa"
        )
        fa_o_a = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "A_LE", "bop_item": "FA__O__F"}, "_tmp_oa"
        )
        res_est = (fa_assets - (fa_d_a + fa_p_a + fa_o_a)).rename("reserves_mln_eur")
        iip_liab = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "L_LE", "bop_item": "FA"}, "iip_liab_mln_eur"
        )
        iip_net = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "N_LE", "bop_item": "FA"}, "iip_net_mln_eur"
        )
        iip_portf_l = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "L_LE", "bop_item": "FA__P__F"}, "iip_portf_liab_mln_eur"
        )
        iip_other_l = _extract_eurostat_series(
            iip_raw, {"geo": "RO", "sector10": "S1", "stk_flow": "L_LE", "bop_item": "FA__O__F"}, "iip_other_liab_mln_eur"
        )
        series_list.extend([fa_assets, iip_liab, iip_net, res_est, iip_portf_l, iip_other_l])

    # 5c. Ponderea datoriei publice în valută (gov_10dd_dcur anual -> interpolat/extrapolat pe Q)
    dcur_path = RAW_DIR / "eurostat_gov_10dd_dcur.csv"
    if dcur_path.exists():
        dcur_raw = pd.read_csv(dcur_path)
        sub_for = dcur_raw[(dcur_raw["geo"] == "RO") & (dcur_raw["unit"] == "MIO_NAC") & (dcur_raw["currency"] == "FOR")]
        sub_nac = dcur_raw[(dcur_raw["geo"] == "RO") & (dcur_raw["unit"] == "MIO_NAC") & (dcur_raw["currency"] == "NAC")]
        if not sub_for.empty and not sub_nac.empty:
            s_for = sub_for.set_index("time")["value"]
            s_nac = sub_nac.set_index("time")["value"]
            fx_share_a = (s_for / (s_for + s_nac)) * 100.0
            # Mapăm valoarea anuală pe Q4 al fiecărui an și interpolăm liniar trimestrial
            fx_q = pd.Series(
                fx_share_a.values,
                index=pd.PeriodIndex([f"{int(y)}Q4" for y in fx_share_a.index], freq="Q"),
                name="gov_debt_fx_share_pct",
            )
            series_list.append(fx_q)

    # 6. Serii BCE (curs EUR/RON avg & EoP, EUR/USD, rata depozit BCE)
    series_list.append(_load_ecb_monthly_to_quarterly("ecb_eur_ron_avg_m.csv", "eur_ron_avg", agg="mean"))
    series_list.append(_load_ecb_monthly_to_quarterly("ecb_eur_ron_eop_m.csv", "eur_ron_eop", agg="last"))
    series_list.append(_load_ecb_monthly_to_quarterly("ecb_eur_usd_avg_m.csv", "eur_usd_avg", agg="mean"))
    series_list.append(_load_ecb_monthly_to_quarterly("ecb_ecb_dfr_d.csv", "ecb_dfr_pct", agg="last"))

    # Asamblare DataFrame unitar de la 2005-Q1
    panel = pd.concat(series_list, axis=1).sort_index()
    panel = panel[panel.index >= pd.Period(START_Q, freq="Q")].copy()

    # Interpolare / propagare pentru ponderea datoriei FX (raportată anual în gov_10dd_dcur)
    if "gov_debt_fx_share_pct" in panel.columns:
        panel["gov_debt_fx_share_pct"] = panel["gov_debt_fx_share_pct"].interpolate(method="linear").ffill().bfill()

    # Ingestie opțională a seriilor manuale BNR & MFP dacă au fost completate în data/manual/
    manual_dir = PROJECT_ROOT / "data" / "manual"
    for fname in ("bnr_manual_series.csv", "mfp_manual_series.csv"):
        mpath = manual_dir / fname
        if mpath.exists():
            mdf = pd.read_csv(mpath)
            if not mdf.empty and "period" in mdf.columns:
                mdf["q"] = _to_q_period(mdf["period"])
                mdf = mdf.drop(columns=["period"]).groupby("q").last()
                for col in mdf.columns:
                    vals = pd.to_numeric(mdf[col], errors="coerce").dropna()
                    if not vals.empty:
                        if col not in panel.columns:
                            panel[col] = np.nan
                        panel.loc[panel.index.intersection(vals.index), col] = vals.loc[panel.index.intersection(vals.index)]

    # Indicatori derivați cheie pentru FPP & QPM
    panel["usd_ron_avg"] = panel["eur_ron_avg"] / panel["eur_usd_avg"]
    panel["gdp_non_agri_real_sca_clv"] = panel["gva_total_real_sca_clv"] - panel["gva_agri_real_sca_clv"]
    panel["gdp_non_agri_nom_nsa_mln_ron"] = panel["gva_total_nom_nsa_mln_ron"] - panel["gva_agri_nom_nsa_mln_ron"]
    panel["gdp_nom_mln_eur"] = panel["gdp_nom_nsa_mln_ron"] / panel["eur_ron_avg"]
    panel["gdp_deflator_idx"] = (panel["gdp_nom_nsa_mln_ron"] / panel["gdp_real_nsa_clv"]) * 100.0

    # Rate de creștere y/y (%) și q/q anualizate (%)
    panel["gdp_real_yoy_pct"] = panel["gdp_real_sca_clv"].pct_change(4, fill_method=None) * 100.0
    panel["gdp_real_qoq_ann_pct"] = ((panel["gdp_real_sca_clv"] / panel["gdp_real_sca_clv"].shift(1)) ** 4 - 1.0) * 100.0
    panel["gdp_non_agri_yoy_pct"] = panel["gdp_non_agri_real_sca_clv"].pct_change(4, fill_method=None) * 100.0
    panel["gdp_ea20_yoy_pct"] = panel["gdp_ea20_real_sca_clv"].pct_change(4, fill_method=None) * 100.0
    panel["gdp_deflator_yoy_pct"] = panel["gdp_deflator_idx"].pct_change(4, fill_method=None) * 100.0

    panel["hicp_ro_all_yoy_pct"] = panel["hicp_ro_all_idx"].pct_change(4, fill_method=None) * 100.0
    panel["hicp_ro_core_yoy_pct"] = panel["hicp_ro_core_idx"].pct_change(4, fill_method=None) * 100.0
    panel["hicp_ea20_all_yoy_pct"] = panel["hicp_ea20_all_idx"].pct_change(4, fill_method=None) * 100.0
    panel["ippi_ro_yoy_pct"] = panel["ippi_ro_idx"].pct_change(4, fill_method=None) * 100.0
    panel["ulc_ro_yoy_pct"] = panel["ulc_ro_idx"].pct_change(4, fill_method=None) * 100.0

    # Fiscal & Extern
    panel["gov_primary_bal_mln_ron"] = panel["gov_bal_mln_ron"] + panel["gov_interest_mln_ron"]
    panel["gov_primary_bal_pct_gdp"] = panel["gov_bal_pct_gdp"] + panel["gov_interest_pct_gdp"]
    panel["bop_ca_pct_gdp"] = (panel["bop_ca_mln_eur"] / panel["gdp_nom_mln_eur"]) * 100.0
    panel["bop_ka_pct_gdp"] = (panel["bop_ka_mln_eur"] / panel["gdp_nom_mln_eur"]) * 100.0

    # Spread suveran și dobândă reală ex-post
    panel["sovereign_spread_bps"] = (panel["romgb_10y_pct"] - panel["bund_10y_pct"]) * 100.0
    panel["robor_real_expost_pct"] = panel["robor_3m_pct"] - panel["hicp_ro_all_yoy_pct"]
    panel["eur_ron_yoy_pct"] = panel["eur_ron_avg"].pct_change(4, fill_method=None) * 100.0

    panel.index.name = "quarter"
    return panel


def build_annual_panel(q_panel: pd.DataFrame) -> pd.DataFrame:
    """Agregă panoul trimestrial la frecvență anuală (fluxuri=sumă, stocuri=Q4, indici/rate=medie)."""
    df = q_panel.copy()
    df["year"] = df.index.year

    # Doar anii compleți cu 4 trimestre pentru fluxurile de PIB
    q_counts = df.groupby("year")["gdp_nom_nsa_mln_ron"].count()
    full_years = q_counts[q_counts == 4].index

    stock_cols = [
        "gov_debt_mln_ron",
        "gov_debt_pct_gdp",
        "gov_debt_fx_share_pct",
        "eur_ron_eop",
        "ecb_dfr_pct",
        "reserves_mln_eur",
        "iip_assets_mln_eur",
        "iip_liab_mln_eur",
        "iip_net_mln_eur",
        "iip_portf_liab_mln_eur",
        "iip_other_liab_mln_eur",
        "m3_mln_ron",
        "nfa_mln_ron",
        "dc_gov_mln_ron",
        "dc_priv_mln_ron",
        "oin_mln_ron",
    ]
    stock_set = set(stock_cols)
    flow_cols = [
        c for c in df.columns
        if (c.endswith("_mln_ron") or c.endswith("_mln_eur") or c.endswith("_clv")) and c not in stock_set
    ]
    rate_idx_cols = [
        c for c in df.columns
        if c not in flow_cols and c not in stock_set and c != "year"
    ]

    ann_parts = []
    if flow_cols:
        ann_flows = df[df["year"].isin(full_years)].groupby("year")[flow_cols].sum(min_count=4)
        ann_parts.append(ann_flows)
    existing_stocks = [c for c in stock_cols if c in df.columns]
    if existing_stocks:
        # Pentru stocuri luăm ultimul trimestru disponibil din fiecare an (de obicei Q4)
        ann_stocks = df.groupby("year")[existing_stocks].last()
        ann_parts.append(ann_stocks)
    if rate_idx_cols:
        ann_rates = df.groupby("year")[rate_idx_cols].mean()
        ann_parts.append(ann_rates)

    ann = pd.concat(ann_parts, axis=1).sort_index()

    # Recalculăm ratele anuale exacte din agregate anuale (nu media ratelor trimestriale!)
    ann["gdp_nom_mln_eur"] = ann["gdp_nom_nsa_mln_ron"] / ann["eur_ron_avg"]
    ann["gdp_real_yoy_pct"] = ann["gdp_real_sca_clv"].pct_change(1, fill_method=None) * 100.0
    ann["gdp_non_agri_yoy_pct"] = ann["gdp_non_agri_real_sca_clv"].pct_change(1, fill_method=None) * 100.0
    ann["gdp_ea20_yoy_pct"] = ann["gdp_ea20_real_sca_clv"].pct_change(1, fill_method=None) * 100.0
    ann["gdp_deflator_idx"] = (ann["gdp_nom_nsa_mln_ron"] / ann["gdp_real_nsa_clv"]) * 100.0
    ann["gdp_deflator_yoy_pct"] = ann["gdp_deflator_idx"].pct_change(1, fill_method=None) * 100.0

    ann["hicp_ro_all_yoy_pct"] = ann["hicp_ro_all_idx"].pct_change(1, fill_method=None) * 100.0
    ann["hicp_ro_core_yoy_pct"] = ann["hicp_ro_core_idx"].pct_change(1, fill_method=None) * 100.0
    ann["hicp_ea20_all_yoy_pct"] = ann["hicp_ea20_all_idx"].pct_change(1, fill_method=None) * 100.0

    # Rapoarte fiscale și externe anuale exacte (% PIB nominal anual)
    for item in ["gov_rev", "gov_exp", "gov_bal", "gov_interest", "gov_inv", "gov_primary_bal"]:
        if f"{item}_mln_ron" in ann.columns:
            ann[f"{item}_pct_gdp"] = (ann[f"{item}_mln_ron"] / ann["gdp_nom_nsa_mln_ron"]) * 100.0

    ann["gov_debt_pct_gdp"] = (ann["gov_debt_mln_ron"] / ann["gdp_nom_nsa_mln_ron"]) * 100.0
    ann["bop_ca_pct_gdp"] = (ann["bop_ca_mln_eur"] / ann["gdp_nom_mln_eur"]) * 100.0
    ann["bop_ka_pct_gdp"] = (ann["bop_ka_mln_eur"] / ann["gdp_nom_mln_eur"]) * 100.0

    # Descompunere istorică simplificată a datoriei publice (efect r-g vs sold primar vs rezidual/FX+SFA)
    ann["debt_change_pp"] = ann["gov_debt_pct_gdp"].diff()
    ann["i_eff_implied_pct"] = (ann["gov_interest_mln_ron"] / ann["gov_debt_mln_ron"].shift(1)) * 100.0
    g_nom = ann["gdp_nom_nsa_mln_ron"].pct_change(1, fill_method=None)
    ann["snowball_rg_pp"] = (
        ((ann["i_eff_implied_pct"] / 100.0) - g_nom) / (1.0 + g_nom)
    ) * ann["gov_debt_pct_gdp"].shift(1)
    ann["sfa_fx_residual_pp"] = ann["debt_change_pp"] - (ann["snowball_rg_pp"] - ann["gov_primary_bal_pct_gdp"])

    ann.index.name = "year"
    return ann


def compute_zero_checks(q_panel: pd.DataFrame, ann_panel: pd.DataFrame) -> pd.DataFrame:
    """Calculează matricea verificărilor contabile istorice (Zero-Checks)."""
    checks = []

    # ZC1: PIB pe utilizări (NSA prețuri curente)
    gdp_sum = (
        q_panel["cons_priv_nom_nsa_mln_ron"]
        + q_panel["cons_gov_nom_nsa_mln_ron"]
        + q_panel["gfcf_tot_inv_nom_nsa_mln_ron"]
        + q_panel["exports_nom_nsa_mln_ron"]
        - q_panel["imports_nom_nsa_mln_ron"]
    )
    zc_gdp = (q_panel["gdp_nom_nsa_mln_ron"] - gdp_sum).dropna()
    checks.append({
        "check_id": "ZC_GDP_EXP_Q",
        "description": "PIB Utilizări NSA = C_p + C_g + FBCF_tot + X - M (mil. RON)",
        "observations": int(len(zc_gdp)),
        "max_abs_error": float(zc_gdp.abs().max()) if not zc_gdp.empty else np.nan,
        "mean_abs_error": float(zc_gdp.abs().mean()) if not zc_gdp.empty else np.nan,
        "tolerance": 1.0,
        "status": "PASS" if not zc_gdp.empty and zc_gdp.abs().max() < 1.0 else "FAIL",
    })

    # ZC2: Sold bugetar SEC 2010 = Venituri - Cheltuieli
    zc_fis = (q_panel["gov_bal_mln_ron"] - (q_panel["gov_rev_mln_ron"] - q_panel["gov_exp_mln_ron"])).dropna()
    checks.append({
        "check_id": "ZC_FISCAL_B9_Q",
        "description": "Sold Bugetar SEC 2010 (B9) = Venituri (TR) - Cheltuieli (TE) (mil. RON)",
        "observations": int(len(zc_fis)),
        "max_abs_error": float(zc_fis.abs().max()) if not zc_fis.empty else np.nan,
        "mean_abs_error": float(zc_fis.abs().mean()) if not zc_fis.empty else np.nan,
        "tolerance": 1.0,
        "status": "PASS" if not zc_fis.empty and zc_fis.abs().max() < 1.0 else "FAIL",
    })

    # ZC3: Cont Curent BPM6 = Bunuri + Servicii + Venituri Primare + Venituri Secundare
    ca_sum = (
        q_panel["bop_goods_mln_eur"]
        + q_panel["bop_services_mln_eur"]
        + q_panel["bop_prim_inc_mln_eur"]
        + q_panel["bop_sec_inc_mln_eur"]
    )
    zc_bop = (q_panel["bop_ca_mln_eur"] - ca_sum).dropna()
    checks.append({
        "check_id": "ZC_BOP_CA_Q",
        "description": "Cont Curent BPM6 (CA) = Bunuri + Servicii + Ven. Primare + Ven. Secundare (mil. EUR)",
        "observations": int(len(zc_bop)),
        "max_abs_error": float(zc_bop.abs().max()) if not zc_bop.empty else np.nan,
        "mean_abs_error": float(zc_bop.abs().mean()) if not zc_bop.empty else np.nan,
        "tolerance": 2.0,
        "status": "PASS" if not zc_bop.empty and zc_bop.abs().max() < 2.0 else "FAIL",
    })

    # ZC4: Coerența agregării temporale trimestrial -> anual (Fluxuri)
    q_tmp = q_panel[["gdp_nom_nsa_mln_ron", "gov_bal_mln_ron"]].copy()
    q_tmp["year"] = q_tmp.index.year
    q_ann_sum = q_tmp.groupby("year").sum()
    common_years = ann_panel.index.intersection(q_ann_sum.index)
    zc_agg = (ann_panel.loc[common_years, "gdp_nom_nsa_mln_ron"] - q_ann_sum.loc[common_years, "gdp_nom_nsa_mln_ron"]).dropna()
    checks.append({
        "check_id": "ZC_TIME_AGG_FLOW",
        "description": "Coerență agregare anuală PIB nominal (Suma T1..T4 = Valoare Anuală)",
        "observations": int(len(zc_agg)),
        "max_abs_error": float(zc_agg.abs().max()) if not zc_agg.empty else np.nan,
        "mean_abs_error": float(zc_agg.abs().mean()) if not zc_agg.empty else np.nan,
        "tolerance": 1e-6,
        "status": "PASS" if not zc_agg.empty and zc_agg.abs().max() < 1e-6 else "FAIL",
    })

    return pd.DataFrame(checks)


def run_build() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Rulează procesarea completă și salvează fișierele în data/processed/."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    q_panel = build_quarterly_panel()
    ann_panel = build_annual_panel(q_panel)
    zc_df = compute_zero_checks(q_panel, ann_panel)

    # Export CSV și Parquet (cu index string pentru compatibilitate largă)
    q_out = q_panel.copy()
    q_out.index = q_out.index.astype(str)
    q_out.to_csv(PROCESSED_DIR / "ro_macro_quarterly.csv")
    q_out.to_parquet(PROCESSED_DIR / "ro_macro_quarterly.parquet")

    a_out = ann_panel.copy()
    a_out.to_csv(PROCESSED_DIR / "ro_macro_annual.csv")
    a_out.to_parquet(PROCESSED_DIR / "ro_macro_annual.parquet")

    zc_df.to_csv(PROCESSED_DIR / "zero_checks_historical.csv", index=False)

    print(f"Panou trimestrial salvat: {q_out.shape} ({q_out.index.min()}..{q_out.index.max()})")
    print(f"Panou anual salvat:       {a_out.shape} ({a_out.index.min()}..{a_out.index.max()})")
    print("\n=== Verificări Zero-Check ===")
    print(zc_df.to_string(index=False))
    return q_out, a_out, zc_df


if __name__ == "__main__":
    run_build()
