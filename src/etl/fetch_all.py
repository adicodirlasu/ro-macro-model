"""Orchestrator ETL: descarcă toate seriile Eurostat și BCE din catalogul YAML."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.etl.ecb_client import fetch_ecb_series
from src.etl.eurostat_client import fetch_eurostat_dataset


def run_fetch_all(fail_on_error: bool = False) -> dict[str, Any]:
    """Descarcă toate dataseturile configurate în config/series_catalog.yaml."""
    catalog_path = PROJECT_ROOT / "config" / "series_catalog.yaml"
    raw_dir = PROJECT_ROOT / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    catalog = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))

    manifest: dict[str, Any] = {
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "eurostat": {},
        "ecb": {},
    }
    failed_items: list[str] = []
    ok_count = 0

    print("=== [1/2] Descărcare dataseturi Eurostat ===")
    for ds_code, ds_cfg in catalog["eurostat"]["datasets"].items():
        params = ds_cfg.get("params", {})
        print(f"  -> {ds_code}: {ds_cfg.get('description', '')}")
        res = fetch_eurostat_dataset(dataset_code=ds_code, params=params, raw_dir=raw_dir, alias=ds_code)
        manifest["eurostat"][ds_code] = res
        print(
            f"     status={res['status']} | rows={res['rows']} "
            f"| interval={res.get('min_time')}..{res.get('max_time')}"
        )
        if res["status"] == "error":
            print(f"     EROARE: {res['error']}")
            failed_items.append(f"eurostat:{ds_code}")
        else:
            ok_count += 1

    print("\n=== [2/2] Descărcare serii BCE (ECB Data Portal) ===")
    start_period = catalog["ecb"].get("start_period", "2005-01")
    for alias, s_cfg in catalog["ecb"]["series"].items():
        print(f"  -> {alias} ({s_cfg['flow']}/{s_cfg['key']})")
        res = fetch_ecb_series(
            flow=s_cfg["flow"],
            key=s_cfg["key"],
            alias=alias,
            start_period=start_period,
            raw_dir=raw_dir,
        )
        manifest["ecb"][alias] = res
        print(
            f"     status={res['status']} | rows={res['rows']} "
            f"| interval={res.get('min_time')}..{res.get('max_time')}"
        )
        if res["status"] == "error":
            print(f"     EROARE: {res['error']}")
            failed_items.append(f"ecb:{alias}")
        else:
            ok_count += 1

    manifest["summary"] = {
        "ok": ok_count,
        "errors": len(failed_items),
        "failed_items": failed_items,
    }

    manifest_path = raw_dir / "_fetch_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nManifest salvat în: {manifest_path}")
    if fail_on_error and failed_items:
        raise RuntimeError(f"Descărcare ETL eșuată pentru: {', '.join(failed_items)}")
    return manifest


if __name__ == "__main__":
    run_fetch_all()
