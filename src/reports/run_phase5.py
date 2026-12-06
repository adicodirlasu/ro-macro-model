"""Orchestrator Faza 5: generează Dashboard HTML, sursa HTML pentru Raportul PDF și Prezentarea PPTX."""

from __future__ import annotations

from src.reports.build_final_pdf_report import PDF_OUT_PATH, build_report_html
from src.reports.build_html_dashboard import build_html_dashboard
from src.reports.build_pptx_presentation import build_pptx_presentation


def run_phase5() -> None:
    """Generează toate artefactele Fazei 5 în outputs/."""
    dash_path = build_html_dashboard()
    html_pdf_src = build_report_html()
    pptx_path = build_pptx_presentation()

    print("=== FAZA 5 — LIVRABILE GENERATE ===")
    print(f"1. Dashboard HTML offline : {dash_path} ({dash_path.stat().st_size / 1e6:.2f} MB)")
    print(f"2. Sursă HTML Raport PDF  : {html_pdf_src} ({html_pdf_src.stat().st_size / 1e6:.2f} MB)")
    print(f"3. Prezentare PPTX (12 sl): {pptx_path} ({pptx_path.stat().st_size / 1e6:.2f} MB)")
    print("Pentru compilarea finală PDF cu Chrome Headless rulați:")
    print(
        f'"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" '
        f'--headless=new --disable-gpu --no-sandbox --user-data-dir=/tmp/chrome-pdf-profile '
        f'--no-pdf-header-footer --print-to-pdf="{PDF_OUT_PATH}" "file://{html_pdf_src}"'
    )


if __name__ == "__main__":
    run_phase5()
