"""Renderer cross-platform HTML -> PDF folosind Google Chrome / Chromium Headless."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

CHROME_CANDIDATES: tuple[str, ...] = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "google-chrome-stable",
    "chromium-browser",
    "chromium",
)


def find_chrome_binary() -> Path:
    """Identifică binarul Chrome/Chromium instalat local sau în GitHub Actions."""
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin:
        p = Path(env_bin)
        if p.exists():
            return p
        resolved = shutil.which(env_bin)
        if resolved:
            return Path(resolved)

    for cand in CHROME_CANDIDATES:
        if cand.startswith("/"):
            p = Path(cand)
            if p.exists():
                return p
        else:
            resolved = shutil.which(cand)
            if resolved:
                return Path(resolved)

    raise FileNotFoundError(
        "Nu a fost găsit niciun binar Google Chrome/Chromium. "
        "Setați variabila de mediu CHROME_BIN sau instalați Google Chrome / chromium-browser."
    )


def render_html_to_pdf(html_path: Path, pdf_path: Path, timeout_sec: int = 120) -> Path:
    """Compilează un fișier HTML local într-un PDF A4 prin Chrome/Chromium Headless."""
    chrome_bin = find_chrome_binary()
    html_resolved = Path(html_path).resolve()
    pdf_resolved = Path(pdf_path).resolve()
    pdf_resolved.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="chrome-pdf-") as profile_dir:
        cmd = [
            str(chrome_bin),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            f"--user-data-dir={profile_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_resolved}",
            html_resolved.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
        if res.returncode != 0:
            raise RuntimeError(
                f"Chrome headless a eșuat ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}"
            )

    if not pdf_resolved.exists() or pdf_resolved.stat().st_size < 1024:
        raise RuntimeError(f"PDF generat invalid sau inexistent: {pdf_resolved}")
    raw_head = pdf_resolved.read_bytes()[:5]
    if raw_head != b"%PDF-":
        raise RuntimeError(f"Fișierul generat nu are antet PDF valid: {pdf_resolved}")
    return pdf_resolved
