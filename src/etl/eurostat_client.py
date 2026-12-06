"""Client pentru Eurostat Statistics API v1.0 (format JSON-stat 2.0)."""

from __future__ import annotations

import itertools
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pandas as pd
import requests

EUROSTAT_BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"


def build_eurostat_query_url(dataset_code: str, params: dict[str, Any] | None = None) -> str:
    """Construiește URL-ul REST Eurostat suportând liste de filtre pe aceeași cheie."""
    base = f"{EUROSTAT_BASE_URL}/{dataset_code}"
    if not params:
        return base
    query_pairs: list[tuple[str, str]] = []
    for key, val in params.items():
        if isinstance(val, (list, tuple)):
            for item in val:
                query_pairs.append((key, str(item)))
        elif val is not None:
            query_pairs.append((key, str(val)))
    return f"{base}?{urlencode(query_pairs)}" if query_pairs else base


def parse_jsonstat_to_df(payload: dict[str, Any]) -> pd.DataFrame:
    """Decodifică un payload JSON-stat 2.0 într-un DataFrame tidy."""
    dim_ids: list[str] = payload.get("id", [])
    sizes: list[int] = payload.get("size", [])
    dimensions: dict[str, Any] = payload.get("dimension", {})
    raw_values = payload.get("value", {})

    if not dim_ids or not sizes:
        return pd.DataFrame()

    ordered_codes_per_dim: list[list[str]] = []
    for dim_id in dim_ids:
        cat = dimensions[dim_id]["category"]
        index_obj = cat["index"]
        if isinstance(index_obj, dict):
            codes = [k for k, _ in sorted(index_obj.items(), key=lambda kv: kv[1])]
        elif isinstance(index_obj, list):
            codes = list(index_obj)
        else:
            raise ValueError(f"Format necunoscut pentru category.index la dimensiunea '{dim_id}'")
        ordered_codes_per_dim.append(codes)

    if isinstance(raw_values, dict):
        items_iter = ((int(k), v) for k, v in raw_values.items() if v is not None)
    elif isinstance(raw_values, list):
        items_iter = ((idx, v) for idx, v in enumerate(raw_values) if v is not None)
    else:
        return pd.DataFrame()

    # Calculăm stride-urile pentru decodificare O(len(dim_ids)) per observație
    strides: list[int] = []
    running = 1
    for sz in reversed(sizes):
        strides.append(running)
        running *= sz
    strides.reverse()

    rows: list[dict[str, Any]] = []
    for flat_idx, val in items_iter:
        row: dict[str, Any] = {}
        rem = flat_idx
        for d_idx, dim_id in enumerate(dim_ids):
            coord = rem // strides[d_idx]
            rem = rem % strides[d_idx]
            row[dim_id] = ordered_codes_per_dim[d_idx][coord]
        row["value"] = float(val)
        rows.append(row)

    df = pd.DataFrame(rows)
    if not df.empty and "time" in df.columns:
        df = df.sort_values(by=[c for c in dim_ids if c != "time"] + ["time"]).reset_index(drop=True)
    return df


def fetch_eurostat_dataset(
    dataset_code: str,
    params: dict[str, Any] | None = None,
    raw_dir: Path | None = None,
    alias: str | None = None,
    timeout: int = 60,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Descarcă un dataset Eurostat, îl parsează și îl salvează în data/raw."""
    url = build_eurostat_query_url(dataset_code, params)
    last_error: str | None = None
    payload: dict[str, Any] | None = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, timeout=timeout, headers={"Accept": "application/json"})
            if resp.status_code == 200:
                payload = resp.json()
                break
            last_error = f"HTTP {resp.status_code}: {resp.text[:300]}"
            # Erorile 400/404 de filtru nu se rezolvă prin retry
            if resp.status_code in (400, 404):
                break
        except requests.RequestException as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < max_retries:
            time.sleep(1.5 * attempt)

    if payload is None:
        return {
            "status": "error",
            "dataset": dataset_code,
            "url": url,
            "error": last_error or "Unknown error",
            "rows": 0,
        }

    df = parse_jsonstat_to_df(payload)
    tag = alias or dataset_code

    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        json_path = raw_dir / f"eurostat_{tag}.json"
        csv_path = raw_dir / f"eurostat_{tag}.csv"
        json_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        df.to_csv(csv_path, index=False)

    min_time = str(df["time"].min()) if not df.empty and "time" in df.columns else None
    max_time = str(df["time"].max()) if not df.empty and "time" in df.columns else None

    return {
        "status": "ok" if not df.empty else "empty",
        "dataset": dataset_code,
        "url": url,
        "rows": int(len(df)),
        "min_time": min_time,
        "max_time": max_time,
        "columns": list(df.columns),
    }


def summarize_dataset_dimensions(dataset_code: str, filter_hint: dict[str, Any] | None = None) -> dict[str, list[str]]:
    """Funcție de diagnostic: returnează dimensiunile și primele 15 coduri per dimensiune."""
    url = build_eurostat_query_url(dataset_code, filter_hint)
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    out: dict[str, list[str]] = {}
    for dim_id in payload.get("id", []):
        idx = payload["dimension"][dim_id]["category"]["index"]
        codes = list(idx.keys()) if isinstance(idx, dict) else list(idx)
        out[dim_id] = codes[:20]
    return out
