"""Orchestrator Faza 5: generează Dashboard HTML, sursa HTML pentru Raportul PDF și Prezentarea PPTX."""

from __future__ import annotations

from src.reports.build_final_pdf_report import PDF_OUT_PATH, build_report_html
from src.reports.build_html_dashboard import build_html_dashboard
from src.reports.build_pptx_presentation import build_pptx_presentation
from src.reports.build_research_paper import PAPER_PDF_OUT, build_research_paper_html
from src.reports.pdf_renderer import render_html_to_pdf


def run_phase5(compile_pdf: bool = True) -> None:
    """Generează toate artefactele Fazei 5 în outputs/ (inclusiv PDF-urile cu Chrome Headless)."""
    dash_path = build_html_dashboard()
    html_pdf_src = build_report_html()
    paper_html_src = build_research_paper_html()
    pptx_path = build_pptx_presentation()

    print("=== FAZA 5 — LIVRABILE GENERATE ===")
    print(f"1. Dashboard HTML offline : {dash_path} ({dash_path.stat().st_size / 1e6:.2f} MB)")
    print(f"2. Sursă HTML Raport PDF  : {html_pdf_src} ({html_pdf_src.stat().st_size / 1e6:.2f} MB)")
    print(f"3. Sursă HTML Research    : {paper_html_src} ({paper_html_src.stat().st_size / 1e6:.2f} MB)")
    print(f"4. Prezentare PPTX (12 sl): {pptx_path} ({pptx_path.stat().st_size / 1e6:.2f} MB)")
    if compile_pdf:
        pdf_exec = render_html_to_pdf(html_pdf_src, PDF_OUT_PATH)
        pdf_paper = render_html_to_pdf(paper_html_src, PAPER_PDF_OUT)
        print(f"5. Raport Executiv PDF    : {pdf_exec} ({pdf_exec.stat().st_size / 1e6:.2f} MB)")
        print(f"6. Research Paper PDF     : {pdf_paper} ({pdf_paper.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    run_phase5()
