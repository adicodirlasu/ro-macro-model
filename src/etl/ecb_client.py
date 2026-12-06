"""Client pentru ECB Data Portal REST API (SDMX CSV)."""

from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests

ECB_BASE_URL = "https://data-api.ecb.europa.eu/service/data"


def fetch_ecb_series(
    flow: str,
    key: str,
    alias: str,
    start_period: str = "2005-01",
    raw_dir: Path | None = None,
    timeout: int = 45,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Descarcă o serie SDMX-CSV din ECB Data Portal și o salvează în data/raw."""
    url = f"{ECB_BASE_URL}/{flow}/{key}?format=csvdata&startPeriod={start_period}&detail=dataonly"
    last_error: str | None = None
    csv_text: str | None = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, timeout=timeout, headers={"Accept": "text/csv"})
            if resp.status_code == 200 and resp.text.strip():
                csv_text = resp.text
                break
            last_error = f"HTTP {resp.status_code}: {resp.text[:300]}"
            if resp.status_code in (400, 404):
                break
        except requests.RequestException as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < max_retries:
            time.sleep(1.5 * attempt)

    if csv_text is None:
        return {
            "status": "error",
            "series": f"{flow}/{key}",
            "alias": alias,
            "url": url,
            "error": last_error or "Empty response",
            "rows": 0,
        }

    df = pd.read_csv(io.StringIO(csv_text))
    if "TIME_PERIOD" in df.columns and "OBS_VALUE" in df.columns:
        clean = df[["TIME_PERIOD", "OBS_VALUE"]].copy()
        clean.columns = ["time", "value"]
        clean["value"] = pd.to_numeric(clean["value"], errors="coerce")
        clean = clean.dropna(subset=["value"]).sort_values("time").reset_index(drop=True)
    else:
        clean = df

    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"ecb_{alias}.csv").write_text(clean.to_csv(index=False), encoding="utf-8")

    min_time = str(clean["time"].min()) if not clean.empty and "time" in clean.columns else None
    max_time = str(clean["time"].max()) if not clean.empty and "time" in clean.columns else None

    return {
        "status": "ok" if not clean.empty else "empty",
        "series": f"{flow}/{key}",
        "alias": alias,
        "url": url,
        "rows": int(len(clean)),
        "min_time": min_time,
        "max_time": max_time,
    }
