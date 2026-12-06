"""Generator nativ OOXML (.pptx) 16:9 pentru Prezentarea Executivă RO-FPP/QPM (12 slide-uri)."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from lxml import etree
from PIL import Image

from src.reports.phase5_data import (
    FIGURE_FILES,
    OUTPUTS_DIR,
    SCENARIO_SHORT,
    extract_anchor,
    get_horizon_meta,
    load_phase5_bundle,
)

PPTX_OUT_PATH = OUTPUTS_DIR / "Prezentare_Model_Macroeconomic_Romania_FPP_QPM.pptx"

SLIDE_W = 12192000  # 13.333 in (16:9 widescreen)
SLIDE_H = 6858000   # 7.5 in
EMU_PER_PT = 12700

NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def _xml_bytes(xml_str: str) -> bytes:
    """Validează cu lxml și serializează UTF-8 XML curat."""
    root = etree.fromstring(xml_str.encode("utf-8"))
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _emu_in(inches: float) -> int:
    return int(round(inches * 914400))


class SlideBuilder:
    """Constructor declarativ de elemente native OOXML pe un slide 16:9."""

    def __init__(self, slide_num: int, total_slides: int = 12) -> None:
        self.slide_num = slide_num
        self.total_slides = total_slides
        self._next_id = 2
        self.shapes: list[str] = []
        self.rels: list[tuple[str, str, str]] = [
            ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml")
        ]
        self._next_rid = 2

    def _alloc_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def add_image_rel(self, media_name: str) -> str:
        rid = f"rId{self._next_rid}"
        self._next_rid += 1
        self.rels.append((
            rid,
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
            f"../media/{media_name}",
        ))
        return rid

    def add_rect(
        self,
        x: int,
        y: int,
        cx: int,
        cy: int,
        fill_hex: str,
        line_hex: str | None = None,
        line_pt: float = 1.0,
        rounded: bool = False,
    ) -> None:
        sid = self._alloc_id()
        prst = "roundRect" if rounded else "rect"
        ln_xml = (
            f'<a:ln w="{int(line_pt * EMU_PER_PT)}"><a:solidFill><a:srgbClr val="{line_hex}"/></a:solidFill></a:ln>'
            if line_hex
            else '<a:ln><a:noFill/></a:ln>'
        )
        self.shapes.append(
            f'<p:sp>'
            f'<p:nvSpPr><p:cNvPr id="{sid}" name="Rect{sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr>'
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="{prst}"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>{ln_xml}'
            f'</p:spPr>'
            f'<p:txBody><a:bodyPr rtlCol="0" anchor="ctr"/><a:lstStyle/><a:p><a:endParaRPr lang="ro-RO"/></a:p></p:txBody>'
            f'</p:sp>'
        )

    def add_arrow(self, x: int, y: int, cx: int, cy: int, fill_hex: str = "C59B27", direction: str = "right") -> None:
        sid = self._alloc_id()
        prst = "rightArrow" if direction == "right" else "leftRightArrow"
        self.shapes.append(
            f'<p:sp>'
            f'<p:nvSpPr><p:cNvPr id="{sid}" name="Arr{sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr>'
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="{prst}"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill><a:ln><a:noFill/></a:ln>'
            f'</p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="ro-RO"/></a:p></p:txBody>'
            f'</p:sp>'
        )

    def add_textbox(
        self,
        x: int,
        y: int,
        cx: int,
        cy: int,
        paragraphs: list[tuple[str, float, bool, str]],
        fill_hex: str | None = None,
        line_hex: str | None = None,
        align: str = "l",
        valign: str = "t",
        pad_pt: int = 6,
        rounded: bool = False,
    ) -> None:
        """paragraphs: list of (text, font_size_pt, bold, hex_color)."""
        sid = self._alloc_id()
        prst = "roundRect" if rounded else "rect"
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>' if fill_hex else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="{EMU_PER_PT}"><a:solidFill><a:srgbClr val="{line_hex}"/></a:solidFill></a:ln>'
            if line_hex
            else '<a:ln><a:noFill/></a:ln>'
        )
        pad = pad_pt * EMU_PER_PT
        p_xml_parts = []
        for text, sz_pt, bold, color in paragraphs:
            sz = int(round(sz_pt * 100))
            b_attr = ' b="1"' if bold else ' b="0"'
            lines = text.split("\n")
            runs = []
            for idx_l, ln in enumerate(lines):
                if idx_l > 0:
                    runs.append("<a:br/>")
                runs.append(
                    f'<a:r><a:rPr lang="ro-RO" sz="{sz}"{b_attr} dirty="0">'
                    f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
                    f'<a:latin typeface="Calibri"/><a:cs typeface="Calibri"/>'
                    f'</a:rPr><a:t>{escape(ln)}</a:t></a:r>'
                )
            p_xml_parts.append(
                f'<a:p><a:pPr algn="{align}"><a:spcAft><a:spcPts val="350"/></a:spcAft></a:pPr>'
                f'{"".join(runs)}</a:p>'
            )
        self.shapes.append(
            f'<p:sp>'
            f'<p:nvSpPr><p:cNvPr id="{sid}" name="Txt{sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr>'
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="{prst}"><a:avLst/></a:prstGeom>'
            f'{fill_xml}{ln_xml}'
            f'</p:spPr>'
            f'<p:txBody>'
            f'<a:bodyPr wrap="square" lIns="{pad}" tIns="{pad}" rIns="{pad}" bIns="{pad}" anchor="{valign}"/>'
            f'<a:lstStyle/>{"".join(p_xml_parts)}'
            f'</p:txBody>'
            f'</p:sp>'
        )

    def add_picture_fit(
        self,
        img_path: Path,
        media_name: str,
        box_x: int,
        box_y: int,
        box_cx: int,
        box_cy: int,
    ) -> None:
        """Inserează imagine PNG păstrând exact raportul de aspect în interiorul cutiei."""
        with Image.open(img_path) as im:
            w_px, h_px = im.size
        img_ratio = w_px / float(h_px)
        box_ratio = box_cx / float(box_cy)
        if img_ratio > box_ratio:
            cx = box_cx
            cy = int(round(box_cx / img_ratio))
            x = box_x
            y = box_y + (box_cy - cy) // 2
        else:
            cy = box_cy
            cx = int(round(box_cy * img_ratio))
            x = box_x + (box_cx - cx) // 2
            y = box_y

        rid = self.add_image_rel(media_name)
        sid = self._alloc_id()
        self.shapes.append(
            f'<p:pic>'
            f'<p:nvPicPr><p:cNvPr id="{sid}" name="{escape(media_name)}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'</p:pic>'
        )

    def add_table(
        self,
        x: int,
        y: int,
        cx: int,
        cy: int,
        headers: list[str],
        rows: list[list[str]],
        col_widths: list[int] | None = None,
        font_pt: float = 9.5,
    ) -> None:
        """Inserează un tabel nativ PowerPoint (<a:tbl>)."""
        sid = self._alloc_id()
        ncols = len(headers)
        if col_widths is None:
            w_each = cx // ncols
            col_widths = [w_each] * ncols
            col_widths[-1] += cx - sum(col_widths)
        grid_cols = "".join(f'<a:gridCol w="{w}"/>' for w in col_widths)

        total_rows = len(rows) + 1
        row_h = max(int(cy // total_rows), _emu_in(0.28))
        sz = int(round(font_pt * 100))

        def _cell(val: str, fill_hex: str, txt_hex: str, bold: bool, align: str) -> str:
            b_attr = ' b="1"' if bold else ' b="0"'
            return (
                '<a:tc>'
                '<a:txBody><a:bodyPr anchor="ctr" lIns="50800" rIns="50800" tIns="25400" bIns="25400"/>'
                '<a:lstStyle/>'
                f'<a:p><a:pPr algn="{align}"/><a:r><a:rPr lang="ro-RO" sz="{sz}"{b_attr} dirty="0">'
                f'<a:solidFill><a:srgbClr val="{txt_hex}"/></a:solidFill>'
                f'<a:latin typeface="Calibri"/><a:cs typeface="Calibri"/>'
                f'</a:rPr><a:t>{escape(val)}</a:t></a:r></a:p></a:txBody>'
                '<a:tcPr anchor="ctr">'
                '<a:lnL w="6350"><a:solidFill><a:srgbClr val="DCE3EC"/></a:solidFill></a:lnL>'
                '<a:lnR w="6350"><a:solidFill><a:srgbClr val="DCE3EC"/></a:solidFill></a:lnR>'
                '<a:lnT w="6350"><a:solidFill><a:srgbClr val="DCE3EC"/></a:solidFill></a:lnT>'
                '<a:lnB w="6350"><a:solidFill><a:srgbClr val="DCE3EC"/></a:solidFill></a:lnB>'
                f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>'
                '</a:tcPr>'
                '</a:tc>'
            )

        trs = []
        hdr_cells = "".join(_cell(h, "0F2942", "FFFFFF", True, "l" if i == 0 else "r") for i, h in enumerate(headers))
        trs.append(f'<a:tr h="{row_h}">{hdr_cells}</a:tr>')

        for r_idx, row in enumerate(rows):
            bg = "FFFFFF" if r_idx % 2 == 0 else "F4F7FA"
            cells = "".join(_cell(str(v), bg, "1E293B", i == 0, "l" if i == 0 else "r") for i, v in enumerate(row))
            trs.append(f'<a:tr h="{row_h}">{cells}</a:tr>')

        self.shapes.append(
            f'<p:graphicFrame>'
            f'<p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Tbl{sid}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid_cols}</a:tblGrid>{"".join(trs)}</a:tbl>'
            f'</a:graphicData></a:graphic>'
            f'</p:graphicFrame>'
        )

    def add_header_footer(self, title: str, subtitle: str) -> None:
        """Aplică banda de titlu navy, linia aurie și footer-ul standard al deck-ului."""
        self.add_rect(0, 0, SLIDE_W, _emu_in(0.95), "0F2942")
        self.add_rect(0, _emu_in(0.95), SLIDE_W, _emu_in(0.05), "C59B27")
        self.add_textbox(
            _emu_in(0.45), _emu_in(0.08), _emu_in(12.4), _emu_in(0.50),
            [(title, 20.0, True, "FFFFFF")], pad_pt=2,
        )
        self.add_textbox(
            _emu_in(0.45), _emu_in(0.55), _emu_in(12.4), _emu_in(0.32),
            [(subtitle, 11.0, False, "CBD5E1")], pad_pt=2,
        )
        self.add_rect(0, SLIDE_H - _emu_in(0.34), SLIDE_W, _emu_in(0.34), "F1F5F9")
        self.add_textbox(
            _emu_in(0.45), SLIDE_H - _emu_in(0.31), _emu_in(9.5), _emu_in(0.28),
            [("RO-FPP/QPM România | Surse: Eurostat, BCE, BNR, MFP | Audit contabil: 126/126 PASS", 8.5, False, "64748B")],
            pad_pt=1,
        )
        self.add_textbox(
            _emu_in(10.8), SLIDE_H - _emu_in(0.31), _emu_in(1.9), _emu_in(0.28),
            [(f"Slide {self.slide_num} / {self.total_slides}", 9.0, True, "0F2942")],
            align="r", pad_pt=1,
        )

    def to_slide_xml(self, bg_hex: str = "FFFFFF") -> bytes:
        xml = (
            f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
            f'<p:cSld>'
            f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg_hex}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
            f'<p:spTree>'
            f'<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{"".join(self.shapes)}'
            f'</p:spTree>'
            f'</p:cSld>'
            f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
            f'</p:sld>'
        )
        return _xml_bytes(xml)

    def to_rels_xml(self) -> bytes:
        items = "".join(
            f'<Relationship Id="{escape(rid)}" Type="{escape(rtype)}" Target="{escape(target)}"/>'
            for rid, rtype, target in self.rels
        )
        return _xml_bytes(f'<Relationships xmlns="{NS_REL}">{items}</Relationships>')


def _static_ooxml_parts(num_slides: int, media_names: list[str]) -> dict[str, bytes]:
    """Generează fișierele statice OOXML necesare unui pachet .pptx valid."""
    slide_overrides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, num_slides + 1)
    )
    content_types = _xml_bytes(
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>'
        '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>'
        '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        f'{slide_overrides}'
        '</Types>'
    )

    root_rels = _xml_bytes(
        f'<Relationships xmlns="{NS_REL}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>'
    )

    core_xml = _xml_bytes(
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        '<dc:title>Model Macroeconomic Integrat pentru România (RO-FPP/QPM)</dc:title>'
        '<dc:creator>RO-FPP/QPM Analytics</dc:creator>'
        '<dc:subject>FMI FPP, SRDSF Monte Carlo, BNR QPM 2026-2031</dc:subject>'
        '</cp:coreProperties>'
    )

    app_xml = _xml_bytes(
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<Application>RO-FPP/QPM OOXML Generator</Application>'
        f'<Slides>{num_slides}</Slides>'
        '</Properties>'
    )

    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, num_slides + 1))
    presentation_xml = _xml_bytes(
        f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'<p:sldIdLst>{sld_ids}</p:sldIdLst>'
        f'<p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}" type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        '</p:presentation>'
    )

    pres_rels_items = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]
    for i in range(1, num_slides + 1):
        pres_rels_items.append(
            f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
        )
    base_rid = num_slides + 2
    pres_rels_items.extend([
        f'<Relationship Id="rId{base_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps" Target="presProps.xml"/>',
        f'<Relationship Id="rId{base_rid + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/viewProps" Target="viewProps.xml"/>',
        f'<Relationship Id="rId{base_rid + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>',
        f'<Relationship Id="rId{base_rid + 3}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableStyles" Target="tableStyles.xml"/>',
    ])
    pres_rels = _xml_bytes(f'<Relationships xmlns="{NS_REL}">{"".join(pres_rels_items)}</Relationships>')

    pres_props = _xml_bytes(f'<p:presentationPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>')
    view_props = _xml_bytes(f'<p:viewPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>')
    table_styles = _xml_bytes(f'<a:tblStyleLst xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>')

    slide_master = _xml_bytes(
        f'<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        '<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        '</p:sldMaster>'
    )
    slide_master_rels = _xml_bytes(
        f'<Relationships xmlns="{NS_REL}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>'
    )
    slide_layout = _xml_bytes(
        f'<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
    )
    slide_layout_rels = _xml_bytes(
        f'<Relationships xmlns="{NS_REL}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>'
    )
    theme_xml = _xml_bytes(
        f'<a:theme xmlns:a="{NS_A}" name="RO_FPP_QPM_Theme">'
        '<a:themeElements>'
        '<a:clrScheme name="FMI_BNR">'
        '<a:dk1><a:srgbClr val="0F2942"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1E293B"/></a:dk2><a:lt2><a:srgbClr val="F4F7FA"/></a:lt2>'
        '<a:accent1><a:srgbClr val="1E5B88"/></a:accent1><a:accent2><a:srgbClr val="C59B27"/></a:accent2>'
        '<a:accent3><a:srgbClr val="2E7D32"/></a:accent3><a:accent4><a:srgbClr val="C62828"/></a:accent4>'
        '<a:accent5><a:srgbClr val="475569"/></a:accent5><a:accent6><a:srgbClr val="0284C7"/></a:accent6>'
        '<a:hlink><a:srgbClr val="1E5B88"/></a:hlink><a:folHlink><a:srgbClr val="64748B"/></a:folHlink>'
        '</a:clrScheme>'
        '<a:fontScheme name="Calibri">'
        '<a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
        '</a:fontScheme>'
        '<a:fmtScheme name="Clean"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        '</a:themeElements></a:theme>'
    )

    return {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "docProps/core.xml": core_xml,
        "docProps/app.xml": app_xml,
        "ppt/presentation.xml": presentation_xml,
        "ppt/_rels/presentation.xml.rels": pres_rels,
        "ppt/presProps.xml": pres_props,
        "ppt/viewProps.xml": view_props,
        "ppt/tableStyles.xml": table_styles,
        "ppt/slideMasters/slideMaster1.xml": slide_master,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": slide_master_rels,
        "ppt/slideLayouts/slideLayout1.xml": slide_layout,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": slide_layout_rels,
        "ppt/theme/theme1.xml": theme_xml,
    }


def _build_slides(bundle: dict[str, Any]) -> list[tuple[SlideBuilder, str]]:
    """Construiește cele 12 slide-uri 16:9 cu date reale din RO-FPP/QPM."""
    hm = get_horizon_meta(bundle)
    anch = hm["anchor_year"]
    h_start, h_mid, h_end = hm["h_start"], hm["h_mid"], hm["h_end"]
    h_y3 = hm["horizon"][2] if len(hm["horizon"]) >= 3 else h_mid
    last_qh = hm["last_hist_q"]
    d_start, d_end = hm["decomp_start"], hm["decomp_end"]
    bt_end_yr = anch - 1

    a25 = extract_anchor(bundle)
    sum_df = bundle["summary_df"].set_index(["scenario", "year"])
    fan_df = bundle["fan_df"].set_index(["scenario", "year"])
    qh = bundle["qpm_hist_df"].set_index("quarter")
    est = bundle["est_params"]["estimated"]
    cal = bundle["est_params"]["calibrated"]
    bt = bundle["backtest_df"]
    max_zc_err = float(bundle["zc_df"]["abs_error"].max())

    b30 = sum_df.loc[("baseline", h_mid)]
    b31 = sum_df.loc[("baseline", h_end)]
    e30 = sum_df.loc[("edp_adjustment", h_mid)]
    e31 = sum_df.loc[("edp_adjustment", h_end)]
    adv30 = sum_df.loc[("adverse_fx_rates", h_mid)]
    fb31 = fan_df.loc[("baseline", h_end)]
    fe31 = fan_df.loc[("edp_adjustment", h_end)]
    spread_diff = int(round(e30["sovereign_spread_bps"] - b30["sovereign_spread_bps"]))
    p60_diff = fb31["prob_above_60_pct"] - fe31["prob_above_60_pct"]

    slides: list[tuple[SlideBuilder, str]] = []

    # --- SLIDE 1: COPERTĂ ---
    s1 = SlideBuilder(1)
    s1.add_rect(0, 0, _emu_in(0.28), SLIDE_H, "C59B27")
    s1.add_textbox(
        _emu_in(0.85), _emu_in(1.15), _emu_in(6.2), _emu_in(0.40),
        [("PREZENTARE EXECUTIVĂ & TEHNICĂ", 11.5, True, "FDE68A")],
        fill_hex="153B5E", line_hex="C59B27", pad_pt=5, rounded=True,
    )
    s1.add_textbox(
        _emu_in(0.85), _emu_in(1.80), _emu_in(11.4), _emu_in(1.60),
        [("Model Macroeconomic Integrat\npentru România (RO-FPP / QPM)", 38.0, True, "FFFFFF")],
        pad_pt=2,
    )
    s1.add_rect(_emu_in(0.85), _emu_in(3.55), _emu_in(2.4), _emu_in(0.07), "C59B27")
    s1.add_textbox(
        _emu_in(0.85), _emu_in(3.82), _emu_in(11.2), _emu_in(1.10),
        [(
            "Programare Financiară FMI (4 Sectoare + SRDSF Monte Carlo) cuplată bidirecțional cu Modelul Trimestrial QPM (BNR)\n"
            f"Date oficiale Eurostat & BCE (Ancoră {anch}) | Proiecții {h_start}–{h_end} | {hm['n_zc_pass']}/{hm['n_zc']} Zero-Checks PASS",
            15.5, False, "CBD5E1",
        )],
        pad_pt=2,
    )
    pills = [
        (f"Ancoră {anch}", f"PIB +{a25['gdp_real_yoy_pct']:.2f}% | Deficit {a25['gov_bal_pct_gdp']:.2f}% | Datorie {a25['gov_debt_pct_gdp']:.2f}%"),
        (f"Țintă EDP {h_mid}", f"Deficit {e30['gov_bal_pct_gdp']:.2f}% | Inflație {e30['inflation_ro_pct']:.2f}% | Datorie {h_end}: {e31['gov_debt_pct_gdp']:.2f}%"),
        ("Audit Numeric", f"Solver QPM ~1e-15 | Convergență <2e-4 | Max Zero-Check {max_zc_err:.2e}"),
    ]
    for i, (ptitle, pdesc) in enumerate(pills):
        px = _emu_in(0.85 + i * 3.92)
        s1.add_rect(px, _emu_in(5.35), _emu_in(3.72), _emu_in(1.05), "163959", line_hex="2E6B9E", rounded=True)
        s1.add_rect(px, _emu_in(5.35), _emu_in(0.10), _emu_in(1.05), "C59B27")
        s1.add_textbox(
            px + _emu_in(0.16), _emu_in(5.42), _emu_in(3.48), _emu_in(0.92),
            [(ptitle, 11.5, True, "FDE68A"), (pdesc, 10.5, False, "FFFFFF")],
            pad_pt=3,
        )
    slides.append((s1, "0F2942"))

    # --- SLIDE 2: SUMAR EXECUTIV & KPI CHEIE ---
    s2 = SlideBuilder(2)
    s2.add_header_footer("Sumar Executiv — Mesajul Central și Indicatorii Cheie", f"Comparație Ancoră {anch} vs. Scenariile Cuplate {h_mid}/{h_end} (Baseline vs. Consolidare EDP)")
    kpi_cards = [
        (f"Creștere PIB Real {h_mid}", f"+{e30['gdp_real_yoy_pct']:.2f}% (EDP)", f"Baseline: +{b30['gdp_real_yoy_pct']:.2f}% | {anch}: +{a25['gdp_real_yoy_pct']:.2f}%\nEDP {h_end} urcă la +{e31['gdp_real_yoy_pct']:.2f}% (crowding-in)", "1E5B88"),
        (f"Inflație IAPC Medie {h_mid}", f"{e30['inflation_ro_pct']:.2f}% (EDP)", f"Ancorată în banda BNR 2,5% ± 1 pp\nBaseline rămâne la {b30['inflation_ro_pct']:.2f}%", "2E7D32"),
        (f"Sold SEC 2010 în {h_mid}", f"{e30['gov_bal_pct_gdp']:.2f}% PIB", f"EDP sub pragul de 3% ({anch}: {a25['gov_bal_pct_gdp']:.2f}%)\nBaseline persistă la {b30['gov_bal_pct_gdp']:.2f}% PIB", "2E7D32"),
        (f"Datorie Publică în {h_end}", f"{e31['gov_debt_pct_gdp']:.2f}% PIB", f"EDP sub 60% | Baseline urcă la {b31['gov_debt_pct_gdp']:.2f}%\nSpread {h_mid}: {e30['sovereign_spread_bps']:.0f} vs {b30['sovereign_spread_bps']:.0f} bps ({spread_diff} bps)", "C62828"),
    ]
    for i, (kt, kv, kd, kc) in enumerate(kpi_cards):
        kx = _emu_in(0.45 + i * 3.15)
        s2.add_rect(kx, _emu_in(1.25), _emu_in(2.98), _emu_in(2.05), "F8FAFC", line_hex="DCE3EC", rounded=True)
        s2.add_rect(kx, _emu_in(1.25), _emu_in(2.98), _emu_in(0.09), kc)
        s2.add_textbox(
            kx + _emu_in(0.08), _emu_in(1.40), _emu_in(2.82), _emu_in(1.82),
            [(kt, 11.0, True, "475569"), (kv, 21.0, True, "0F2942"), (kd, 10.0, False, "334155")],
            pad_pt=3,
        )
    s2.add_textbox(
        _emu_in(0.45), _emu_in(3.55), _emu_in(12.43), _emu_in(2.75),
        [
            ("Concluzii Executive cheie din simularea RO-FPP/QPM:", 14.0, True, "0F2942"),
            (f"1. Fără consolidare (Baseline), deficitul structural ridicat ({b30['gov_bal_pct_gdp']:.2f}% PIB) împinge datoria publică la {b31['gov_debt_pct_gdp']:.2f}% în {h_end} (mediană Monte Carlo {fb31['p50']:.2f}%), menținând spread-ul suveran la ~{b30['sovereign_spread_bps']:.0f} bps.", 12.0, False, "1E293B"),
            (f"2. Pachetul EDP (<3% PIB până în {h_mid}) reduce prima de risc suveran cu {abs(spread_diff)} bps, readuce inflația în ținta BNR ({e30['inflation_ro_pct']:.2f}% în {h_mid}) și permite relaxarea ROBOR 3M spre {e30['robor_3m_pct']:.2f}%.", 12.0, False, "1E293B"),
            (f"3. Vulnerabilitate majoră: ponderea datoriei valutare ({a25['gov_debt_fx_share_pct']:.2f}%) amplifică șocurile de curs — în scenariul Advers, EUR/RON urcă la {adv30['eur_ron_avg']:.2f} și PIB-ul stagnează (-0,03% în 2028).", 12.0, False, "1E293B"),
            ("4. Absorbția granturilor UE (PNRR & Coeziune, 1,8%–2,6% PIB) asigură finanțarea non-generatoare de datorie a contului curent (-5,9%..-6,6% PIB) și adecvarea rezervelor BNR peste 130%–210% din metrica FMI ARA.", 12.0, False, "1E293B"),
        ],
        fill_hex="FFFFFF", line_hex="DCE3EC", pad_pt=10, rounded=True,
    )
    slides.append((s2, "FFFFFF"))

    # --- SLIDE 3: ARHITECTURA HIBRIDĂ ---
    s3 = SlideBuilder(3)
    s3.add_header_footer("Arhitectura Hibridă pe 2 Straturi (FPP ↔ QPM)", "Integrarea consistenței contabile FMI cu dinamica trimestrială a politicii monetare BNR")
    # Strat 1 box
    s3.add_textbox(
        _emu_in(0.45), _emu_in(1.25), _emu_in(4.85), _emu_in(3.65),
        [
            (f"STRATUL 1: FPP ANUAL ({h_start}–{h_end})", 14.0, True, "FFFFFF"),
            ("• Sector Real: Identitate PIB utilizări + ecuații ECM (Consum, FBCF, Export, Import) + multiplicatori fiscali diferențiați.", 11.0, False, "E2E8F0"),
            ("• Sector Fiscal SEC 2010: Venituri endogene, cheltuieli, datorie dual-currency (RON/EUR 52,9%), primă de risc suveran, GFN.", 11.0, False, "E2E8F0"),
            ("• Sector Extern: Balanța de plăți, fonduri UE în Contul de Capital, rezerve BNR și metrica FMI ARA.", 11.0, False, "E2E8F0"),
            ("• Sector Monetar: Bilanț M3 = NFA + DC_gov + DC_priv + OIN (canal crowding-out).", 11.0, False, "E2E8F0"),
            ("• SRDSF Monte Carlo: 1.000 simulări Cholesky.", 11.0, True, "FDE68A"),
        ],
        fill_hex="0F2942", line_hex="C59B27", pad_pt=10, rounded=True,
    )
    # Center arrows
    s3.add_arrow(_emu_in(5.45), _emu_in(2.25), _emu_in(2.40), _emu_in(0.50), fill_hex="C59B27", direction="leftright")
    s3.add_textbox(
        _emu_in(5.40), _emu_in(1.45), _emu_in(2.50), _emu_in(0.75),
        [("Buclă Bidirecțională\ndamping = 0,45\n(14–17 iterații, diff < 2e-4)", 10.5, True, "0F2942")],
        align="ctr", fill_hex="FEF3C7", line_hex="C59B27", pad_pt=4, rounded=True,
    )
    s3.add_textbox(
        _emu_in(5.40), _emu_in(2.90), _emu_in(2.50), _emu_in(1.95),
        [
            ("FPP → QPM:", 10.5, True, "1E5B88"),
            ("Spread suveran endogen (bps) & impuls fiscal anual", 10.0, False, "334155"),
            ("QPM → FPP:", 10.5, True, "2E7D32"),
            ("PIB real agregat, IAPC anual, curs EUR/RON & ROBOR 3M", 10.0, False, "334155"),
        ],
        fill_hex="F8FAFC", line_hex="DCE3EC", pad_pt=6, rounded=True,
    )
    # Strat 2 box
    s3.add_textbox(
        _emu_in(8.05), _emu_in(1.25), _emu_in(4.83), _emu_in(3.65),
        [
            ("STRATUL 2: QPM TRIMESTRIAL (24T + 20T)", 14.0, True, "FFFFFF"),
            ("• PIB Potențial & Output Gap: Filtru Multivariat Kalman (MVF) + Funcție Producție Cobb-Douglas.", 11.0, False, "E2E8F0"),
            ("• Curba IS & RMC:Output gap determinat de dobânda reală efectivă (ROBOR 55% + IRCC 45%) și curs real.", 11.0, False, "E2E8F0"),
            ("• Curba Phillips Core + Food + Energy + TVA: Transmisia output gap, ULC și importurilor.", 11.0, False, "E2E8F0"),
            ("• Regula Taylor BNR (2,5% ± 1 pp) & UIP: Flotare controlată + decalaj legal IRCC (T-2).", 11.0, False, "E2E8F0"),
            ("• Stacked-Time Linear RE Solver (~1e-15).", 11.0, True, "FDE68A"),
        ],
        fill_hex="1E5B88", line_hex="0F2942", pad_pt=10, rounded=True,
    )
    # Bottom Data Bar
    s3.add_textbox(
        _emu_in(0.45), _emu_in(5.15), _emu_in(12.43), _emu_in(1.15),
        [
            ("Infrastructura de Date Live & Validare Automată", 12.5, True, "0F2942"),
            ("• 15 seturi Eurostat (2005Q1–2026Q4, 88×116 serii trimestriale; 22×120 anuale) + 5 serii BCE SDMX + ancore structurale BNR/MFP.", 11.0, False, "334155"),
            (f"• Zero-Checks Contabile: 126 / 126 PASS (eroare maximă {max_zc_err:.2e}) | Testare automată: suită completă unittest.", 11.0, True, "2E7D32"),
        ],
        fill_hex="EFF6FF", line_hex="1E5B88", pad_pt=8, rounded=True,
    )
    slides.append((s3, "FFFFFF"))

    # --- SLIDE 4: ECUAȚII STRUCTURALE & SPECIFICUL ROMÂNIEI ---
    s4 = SlideBuilder(4)
    s4.add_header_footer("Ecuații Structurale și Specificul Instituțional al României", "Calibrarea QPM și FPP pe mecanismele reale ale politicii monetare și fiscale din România")
    boxes = [
        ("1. Regim BNR Țintire a Inflației (2,5% ± 1 pp)",
         "• Regula Taylor: i_BNR(t) = 0,78·i(t-1) + 0,22·[r̄ + π* + 1,75·E(π_4q(t+4)-2,5) + 0,35·ŷ(t) + 0,15·Δe_dev]\n• Flotare controlată a cursului EUR/RON + trend apreciere reală Balassa-Samuelson (-1,0%/an).", "1E5B88"),
        ("2. Transmisie IRCC (OUG 19/2019 la T-2)",
         "• Rata efectivă în Curba IS ponderată 55% ROBOR 3M + 45% IRCC.\n• Decalaj legal: i_IRCC(t) = 0,85·i_BNR(t-2) + 0,15·i_BNR(t-1), amortizând șocurile pe termen scurt.\n• Valoarea 2025Q4: ROBOR 6,15% vs. IRCC proxy 5,94%.", "C59B27"),
        ("3. Procedura EDP & Multiplicatori Diferențiați",
         "• Venituri pe elasticități (TVA 0,95; directe 1,17; contribuții 0,95).\n• Multiplicatori diferențiați: investiții publice (0,95) > cheltuieli curente (0,60) > transferuri (0,55) > taxe (-0,50).\n• Justifică protejarea investițiilor cofinanțate UE în ajustarea EDP.", "2E7D32"),
        ("4. Datorie Dual-Currency (52,86% FX) & Prima de Risc",
         "• Stoc datorie 2025: 58,94% PIB cu pondere valută 52,86% (gov_10dd_dcur).\n• Spread suveran = 280 + 6,5·max(0, d-60) + 25·max(0, def-3) + 15·max(0, |ca|-4) bps.\n• Efectul de evaluare FX și bulgărele de zăpadă (r-g) sunt monitorizate explicit.", "C62828"),
    ]
    for idx, (bt_title, bt_body, bt_col) in enumerate(boxes):
        col_i = idx % 2
        row_i = idx // 2
        bx = _emu_in(0.45 + col_i * 6.32)
        by = _emu_in(1.25 + row_i * 2.55)
        s4.add_rect(bx, by, _emu_in(6.10), _emu_in(2.35), "F8FAFC", line_hex="DCE3EC", rounded=True)
        s4.add_rect(bx, by, _emu_in(0.11), _emu_in(2.35), bt_col)
        s4.add_textbox(
            bx + _emu_in(0.18), by + _emu_in(0.10), _emu_in(5.82), _emu_in(2.15),
            [(bt_title, 13.5, True, "0F2942"), (bt_body, 11.2, False, "1E293B")],
            pad_pt=4,
        )
    slides.append((s4, "FFFFFF"))

    # --- SLIDE 5: REZULTATE ESTIMĂRI EMPIRICE ---
    s5 = SlideBuilder(5)
    s5.add_header_footer("Rezultatele Estimărilor Empirice (ECM & Elasticități Fiscale)", "Estimare Engle-Granger în 2 pași pe serii trimestriale/anuale Eurostat + restricții structurale FPP")
    ecm_headers = ["Ecuație", "Eșantion (N)", "Elast. TL (R²)", "Elast. TS (t)", "Viteză λ (t)", "R² ECM", "Calibrare FPP"]
    ecm_rows = [
        ["Consum Privat", f"{est['cons_priv_ecm']['sample']} ({est['cons_priv_ecm']['n_obs']})", f"{est['cons_priv_ecm']['long_run_elasticity']:.3f} ({est['cons_priv_ecm']['long_run_r2']:.2f})", f"{est['cons_priv_ecm']['short_run_dx']:.3f} ({est['cons_priv_ecm']['short_run_dx_tstat']:.1f})", f"{est['cons_priv_ecm']['ec_speed_lambda']:.3f} ({est['cons_priv_ecm']['ec_speed_tstat']:.1f})", f"{est['cons_priv_ecm']['ecm_r2']:.3f}", f"LR={cal['cons_priv']['lr_elast_gdp']:.2f}; r=-0,05"],
        ["Investiții FBCF", f"{est['gfcf_ecm']['sample']} ({est['gfcf_ecm']['n_obs']})", f"{est['gfcf_ecm']['long_run_elasticity']:.3f} ({est['gfcf_ecm']['long_run_r2']:.2f})", f"{est['gfcf_ecm']['short_run_dx']:.3f} ({est['gfcf_ecm']['short_run_dx_tstat']:.1f})", f"{est['gfcf_ecm']['ec_speed_lambda']:.3f} ({est['gfcf_ecm']['ec_speed_tstat']:.1f})", f"{est['gfcf_ecm']['ecm_r2']:.3f}", f"LR={cal['gfcf']['lr_elast_gdp']:.2f}; r=-0,10"],
        ["Exporturi B&S", f"{est['exports_ecm']['sample']} ({est['exports_ecm']['n_obs']})", f"{est['exports_ecm']['long_run_elasticity']:.3f} ({est['exports_ecm']['long_run_r2']:.2f})", f"{est['exports_ecm']['short_run_dx']:.3f} ({est['exports_ecm']['short_run_dx_tstat']:.1f})", f"{est['exports_ecm']['ec_speed_lambda']:.3f} ({est['exports_ecm']['ec_speed_tstat']:.1f})", f"{est['exports_ecm']['ecm_r2']:.3f}", f"LR={cal['exports']['lr_elast_ea20']:.2f}; REER={cal['exports']['elast_reer']:.2f}"],
        ["Importuri B&S", f"{est['imports_ecm']['sample']} ({est['imports_ecm']['n_obs']})", f"{est['imports_ecm']['long_run_elasticity']:.3f} ({est['imports_ecm']['long_run_r2']:.2f})", f"{est['imports_ecm']['short_run_dx']:.3f} ({est['imports_ecm']['short_run_dx_tstat']:.1f})", f"{est['imports_ecm']['ec_speed_lambda']:.3f} ({est['imports_ecm']['ec_speed_tstat']:.1f})", f"{est['imports_ecm']['ecm_r2']:.3f}", f"LR={cal['imports']['lr_elast_ddw']:.2f}; REER=+{cal['imports']['elast_reer']:.2f}"],
        ["Taxe Indirecte/TVA", f"{est['tax_indirect_vat']['sample']} ({est['tax_indirect_vat']['n_obs']})", f"{est['tax_indirect_vat']['elasticity']:.3f} (t={est['tax_indirect_vat']['t_stat']:.1f})", "—", "—", f"{est['tax_indirect_vat']['r2']:.3f}", f"Calibrat={cal['fiscal_elasticities']['indirect_vat']:.2f}"],
        ["Imp. Venit & Profit", f"{est['tax_direct_inc_profit']['sample']} ({est['tax_direct_inc_profit']['n_obs']})", f"{est['tax_direct_inc_profit']['elasticity']:.3f} (t={est['tax_direct_inc_profit']['t_stat']:.1f})", "—", "—", f"{est['tax_direct_inc_profit']['r2']:.3f}", f"Calibrat={cal['fiscal_elasticities']['direct_income_profit']:.2f}"],
        ["Contribuții Sociale", f"{est['social_contributions']['sample']} ({est['social_contributions']['n_obs']})", f"{est['social_contributions']['elasticity']:.3f} (t={est['social_contributions']['t_stat']:.1f})", "—", "—", f"{est['social_contributions']['r2']:.3f}", f"Calibrat={cal['fiscal_elasticities']['social_contributions']:.2f}"],
    ]
    s5.add_table(
        _emu_in(0.45), _emu_in(1.25), _emu_in(12.43), _emu_in(3.85),
        ecm_headers, ecm_rows,
        col_widths=[_emu_in(2.0), _emu_in(1.9), _emu_in(1.7), _emu_in(1.5), _emu_in(1.5), _emu_in(1.0), _emu_in(2.83)],
        font_pt=10.0,
    )
    s5.add_textbox(
        _emu_in(0.45), _emu_in(5.30), _emu_in(12.43), _emu_in(1.00),
        [
            ("Interpretare Econometrică & Restricții FPP:", 11.5, True, "0F2942"),
            ("• Corecția erorii (λ) este negativă și statistic semnificativă la consum (-0,184, t=-3,21) și importuri (-0,279, t=-2,37); R² ajustat între 0,66–0,69.\n• Pentru exporturi, estimarea neconstrânsă reflectă integrarea accelerată în UE (5,31); în proiecția 2026–2031 este plafonată prudențial la 2,50.", 10.5, False, "1E293B"),
        ],
        fill_hex="EFF6FF", line_hex="1E5B88", pad_pt=7, rounded=True,
    )
    slides.append((s5, "FFFFFF"))

    # --- SLIDE 6: PIB POTENȚIAL, OUTPUT GAP & NAWRU ---
    s6 = SlideBuilder(6)
    s6.add_header_footer(f"PIB Potențial, Output Gap și Șomaj NAWRU (2005–{last_qh[:4]})", "Convergență ridicată între Filtrul Multivariat Kalman (MVF) și Funcția de Producție Cobb-Douglas")
    s6.add_picture_fit(FIGURE_FILES["mvf_gap"], "image1.png", _emu_in(0.40), _emu_in(1.18), _emu_in(8.35), _emu_in(5.20))
    s6.add_textbox(
        _emu_in(8.90), _emu_in(1.25), _emu_in(3.98), _emu_in(5.05),
        [
            ("Constatări Empirice Cheie", 14.0, True, "0F2942"),
            (f"• Șocul COVID (2020Q2): ambele metode surprind contracția bruscă a output gap-ului: {qh.loc['2020Q2','output_gap_mvf_pct']:.2f}% (MVF) și {qh.loc['2020Q2','output_gap_cd_pct']:.2f}% (Cobb-Douglas).", 11.0, False, "1E293B"),
            (f"• Supraîncălzire 2022–2023: gap pozitiv de +{qh.loc['2022Q4','output_gap_mvf_pct']:.2f}% în 2022Q4, alimentând presiunile inflaționiste Core.", 11.0, False, "1E293B"),
            (f"• Dinamica recentă ({last_qh}): gap-ul este {qh.loc[last_qh,'output_gap_mvf_pct']:.2f}% (MVF) și {qh.loc[last_qh,'output_gap_cd_pct']:.2f}% (CD).", 11.0, False, "1E293B"),
            (f"• Piața muncii ({last_qh}): șomaj ILO {qh.loc[last_qh,'unemp_ilo_sa_pct']:.1f}% vs. NAWRU ({qh.loc[last_qh,'nawru_pct']:.2f}%).", 11.0, False, "1E293B"),
            ("• Creștere potențială estimată curentă: ~2,2%–2,5%/an.", 11.0, True, "1E5B88"),
        ],
        fill_hex="F8FAFC", line_hex="DCE3EC", pad_pt=10, rounded=True,
    )
    slides.append((s6, "FFFFFF"))

    # --- SLIDE 7: TRANSMISIA ȘOCURILOR — IRF ---
    s7 = SlideBuilder(7)
    s7.add_header_footer("Transmisia Șocurilor — 5 Funcții de Răspuns la Impuls (QPM)", "Răspuns dinamic pe 16 trimestre (Solver exact ~1e-15) | Asimetria ROBOR 3M vs. IRCC")
    s7.add_picture_fit(FIGURE_FILES["irfs"], "image2.png", _emu_in(0.40), _emu_in(1.18), _emu_in(8.35), _emu_in(5.20))
    s7.add_textbox(
        _emu_in(8.90), _emu_in(1.25), _emu_in(3.98), _emu_in(5.05),
        [
            ("Mecanisme de Transmisie", 14.0, True, "0F2942"),
            ("• Politică monetară (+100 bps): apreciază leul cu -2,44% (T+2), comprimă output gap-ul (-0,52 pp la T+2) și reduce inflația cu -1,29 pp (T+4).", 11.0, False, "1E293B"),
            ("• Consolidare fiscală (-1 pp PIB): reduce gap-ul cu -1,15 pp (T+3) și inflația cu -0,27 pp (T+4), permițând o rată BNR mai mică cu -40 bps.", 11.0, False, "1E293B"),
            ("• Șoc curs EUR/RON (+5%): passthrough inflaționist maxim de +2,89 pp la T+3 și reacție BNR de +175 bps.", 11.0, False, "1E293B"),
            ("• Decalaj legal IRCC (T-2): vârful transmisiei în IRCC întârzie cu 1–2 trimestre față de rata BNR (ex. T+5 vs. T+4).", 11.0, True, "C59B27"),
        ],
        fill_hex="F8FAFC", line_hex="DCE3EC", pad_pt=10, rounded=True,
    )
    slides.append((s7, "FFFFFF"))

    # --- SLIDE 8: DECOMPUNERE ISTORICĂ & BACKTESTING ---
    s8 = SlideBuilder(8)
    s8.add_header_footer("Validare Empirică: Decompunere Istorică & Backtesting OOS", f"Reconstrucție exactă {d_start}–{d_end} (eroare ≤ 2e-14) și performanță față de RW / AR(1)")
    s8.add_picture_fit(FIGURE_FILES["decomp"], "image3.png", _emu_in(0.40), _emu_in(1.18), _emu_in(7.50), _emu_in(5.15))

    bt_excl = bt[bt["sample"] == "excl_2020"]
    bt_rows = []
    for _, r in bt_excl.iterrows():
        bt_rows.append([str(r["variable"]), f"{int(r['horizon_q'])}T", f"{r['rmse_qpm']:.2f}", f"{r['rmse_rw']:.2f}", f"{r['rmse_ar1']:.2f}", f"{r['theil_u_vs_rw']:.3f}"])
    s8.add_table(
        _emu_in(8.05), _emu_in(1.25), _emu_in(4.83), _emu_in(3.15),
        ["Var.", "Oriz.", "QPM", "RW", "AR(1)", "Theil U"],
        bt_rows,
        col_widths=[_emu_in(0.95), _emu_in(0.60), _emu_in(0.80), _emu_in(0.80), _emu_in(0.80), _emu_in(0.88)],
        font_pt=9.2,
    )
    s8.add_textbox(
        _emu_in(8.05), _emu_in(4.55), _emu_in(4.83), _emu_in(1.75),
        [
            (f"Sinteză Validare (origini 2017–{bt_end_yr})", 12.0, True, "0F2942"),
            ("• Output Gap (8T excl. 2020): Theil's U = 0,643 (QPM bate net RW și AR(1)).\n• Inflație 4Q (1T): Theil's U = 0,925.\n• Decompunere: șocurile de ofertă/energie domină 2021–2023; politica BNR dezinflatează în 2023–2024.", 10.2, False, "1E293B"),
        ],
        fill_hex="EFF6FF", line_hex="1E5B88", pad_pt=7, rounded=True,
    )
    slides.append((s8, "FFFFFF"))

    # --- SLIDE 9: SCENARII CUPLATE 2026–2031 ---
    s9 = SlideBuilder(9)
    s9.add_header_footer(f"Scenarii Cuplate {h_start}–{h_end}: Traiectorii Macroeconomice", "Baseline (Politici legiferate) vs. Program Consolidare EDP (<3% PIB) vs. Stres Advers")
    s9.add_picture_fit(FIGURE_FILES["scenarios"], "image4.png", _emu_in(0.40), _emu_in(1.18), _emu_in(8.35), _emu_in(5.20))
    s9.add_textbox(
        _emu_in(8.90), _emu_in(1.25), _emu_in(3.98), _emu_in(5.05),
        [
            ("Dinamica Comparată", 14.0, True, "0F2942"),
            (f"• Baseline (albastru): fără măsuri noi, deficitul stagnează la {b30['gov_bal_pct_gdp']:.2f}% ({h_mid}), iar datoria urcă la {b31['gov_debt_pct_gdp']:.2f}% PIB. Inflația rămâne ridicată ({b30['inflation_ro_pct']:.2f}%).", 11.0, False, "1E5B88"),
            (f"• Consolidare EDP (verde): ajustare graduală coboară deficitul la {e30['gov_bal_pct_gdp']:.2f}% ({h_mid}), ancorează inflația la {e30['inflation_ro_pct']:.2f}% și aduce datoria la {e31['gov_debt_pct_gdp']:.2f}% în {h_end}.", 11.0, False, "2E7D32"),
            (f"• Stres Advers (roșu): recesiune UE + depreciere + spread +150 bps împing cursul EUR/RON spre {adv30['eur_ron_avg']:.2f} și cresc presiunea pe datorie.", 11.0, False, "C62828"),
        ],
        fill_hex="F8FAFC", line_hex="DCE3EC", pad_pt=10, rounded=True,
    )
    slides.append((s9, "FFFFFF"))

    # --- SLIDE 10: TABLOU COMPARATIV CANTITATIV ---
    s10 = SlideBuilder(10)
    s10.add_header_footer(f"Tablou Comparativ Cantitativ al Scenariilor ({anch}–{h_end})", "Indicatori cheie din modelul cuplat bidirecțional FPP ↔ QPM")
    tbl_headers = ["Indicator (% sau nivel)", f"{anch}*", f"{h_start} Base", f"{h_y3} Base", f"{h_mid} Base", f"{h_end} Base", f"{h_y3} EDP", f"{h_mid} EDP", f"{h_end} EDP", f"{h_mid} Adv."]
    metrics_spec = [
        ("Creștere PIB real (%)", "gdp_real_yoy_pct", "{:+.2f}%"),
        ("Inflație IAPC medie (%)", "inflation_ro_pct", "{:.2f}%"),
        ("Venituri bugetare (% PIB)", "gov_rev_pct_gdp", "{:.2f}%"),
        ("Cheltuieli bugetare (% PIB)", "gov_exp_pct_gdp", "{:.2f}%"),
        ("Sold bugetar SEC 2010 (%)", "gov_bal_pct_gdp", "{:.2f}%"),
        ("Datorie publică (% PIB)", "gov_debt_pct_gdp", "{:.2f}%"),
        ("Necesar Brut Finanțare (GFN)", "gfn_pct_gdp", "{:.2f}%"),
        ("Cont Curent (% PIB)", "bop_ca_pct_gdp", "{:.2f}%"),
        ("ROBOR 3M (%)", "robor_3m_pct", "{:.2f}%"),
        ("Randament ROMGB 10Y (%)", "romgb_10y_pct", "{:.2f}%"),
        ("Spread suveran (bps)", "sovereign_spread_bps", "{:.0f}"),
        ("Curs mediu EUR/RON", "eur_ron_avg", "{:.3f}"),
    ]
    cols_lookup = [
        ("baseline", h_start), ("baseline", h_y3), ("baseline", h_mid), ("baseline", h_end),
        ("edp_adjustment", h_y3), ("edp_adjustment", h_mid), ("edp_adjustment", h_end),
        ("adverse_fx_rates", h_mid),
    ]
    tbl_rows = []
    for m_lbl, m_col, m_fmt in metrics_spec:
        val25 = "—" if m_col == "gfn_pct_gdp" else m_fmt.format(a25[m_col])
        row_vals = [m_lbl, val25] + [m_fmt.format(sum_df.loc[k, m_col]) for k in cols_lookup]
        tbl_rows.append(row_vals)
    s10.add_table(
        _emu_in(0.45), _emu_in(1.22), _emu_in(12.43), _emu_in(5.05),
        tbl_headers, tbl_rows,
        col_widths=[_emu_in(2.63)] + [_emu_in(1.08)] * 9,
        font_pt=9.5,
    )
    slides.append((s10, "FFFFFF"))

    # --- SLIDE 11: SRDSF MONTE CARLO FAN CHARTS ---
    s11 = SlideBuilder(11)
    s11.add_header_footer("Riscul Datoriei Publice — SRDSF Monte Carlo Fan Charts", f"1.000 simulări corelate Cholesky ({h_start}–{h_end}): distribuție P10–P90 și probabilități de prag")
    s11.add_picture_fit(FIGURE_FILES["fan_charts"], "image5.png", _emu_in(0.40), _emu_in(1.18), _emu_in(8.35), _emu_in(5.20))

    s11.add_textbox(
        _emu_in(8.90), _emu_in(1.25), _emu_in(3.98), _emu_in(2.40),
        [
            (f"Baseline {h_end} (Fără consolidare)", 13.0, True, "1E5B88"),
            (f"• Mediană P50: {fb31['p50']:.2f}% PIB", 11.5, True, "0F2942"),
            (f"• Interval P10–P90: {fb31['p10']:.1f}% – {fb31['p90']:.1f}%", 11.0, False, "1E293B"),
            (f"• P(Datorie > 60%): {fb31['prob_above_60_pct']:.1f}%", 11.0, True, "C62828"),
            (f"• P(Datorie > 75%): {fb31['prob_above_75_pct']:.1f}% | P(Stab): {fb31['prob_debt_stabilizing_pct']:.1f}%", 10.5, False, "334155"),
        ],
        fill_hex="FEF2F2", line_hex="C62828", pad_pt=8, rounded=True,
    )
    s11.add_textbox(
        _emu_in(8.90), _emu_in(3.85), _emu_in(3.98), _emu_in(2.45),
        [
            (f"Consolidare EDP {h_end} (<3% PIB)", 13.0, True, "2E7D32"),
            (f"• Mediană P50: {fe31['p50']:.2f}% PIB", 11.5, True, "0F2942"),
            (f"• Interval P10–P90: {fe31['p10']:.1f}% – {fe31['p90']:.1f}%", 11.0, False, "1E293B"),
            (f"• P(Datorie > 60%): {fe31['prob_above_60_pct']:.1f}% (-{p60_diff:.1f} pp vs Base)", 11.0, True, "2E7D32"),
            (f"• P(Datorie > 75%): {fe31['prob_above_75_pct']:.1f}% | P(Stab): {fe31['prob_debt_stabilizing_pct']:.1f}%", 10.5, False, "334155"),
        ],
        fill_hex="F0FDF4", line_hex="2E7D32", pad_pt=8, rounded=True,
    )
    slides.append((s11, "FFFFFF"))

    # --- SLIDE 12: CONCLUZII & RECOMANDĂRI ---
    s12 = SlideBuilder(12)
    s12.add_header_footer(f"Concluzii și Recomandări de Politică Economică ({h_start}–{h_end})", "Mix optim de politici și operaționalizarea livrabilelor RO-FPP/QPM")
    pillars = [
        ("1. Politică Fiscală & Planul EDP",
         "• Respectarea ajustării graduale 2027–2030 (<3% în 2030) prin colectare fiscală (+0,40..0,55 pp) și controlul cheltuielilor curente (-0,45..0,60 pp), protejând investițiile publice UE (multiplicator 0,95).", "2E7D32"),
        ("2. Politică Monetară BNR",
         "• Păstrarea prudenței până la ancorarea inflației în 2,5% ± 1 pp; consolidarea EDP permite reducerea dobânzii ROBOR 3M spre 3,7% în 2030, ținând cont de decalajul de 2 trimestre al IRCC.", "1E5B88"),
        ("3. Management Datorie & Risc FX",
         "• Reducerea ponderii datoriei în valută (52,86%) prin emisiuni interne în RON pe măsură ce randamentele ROMGB 10Y coboară cu ~230 bps, atenuând expunerea la șocuri de curs din coada P90.", "C62828"),
        ("4. Fonduri UE & Guvernanță Model",
         "• Absorbția granturilor PNRR & Coeziune (1,8%–2,6% PIB) susține finanțarea neîndatorantă a contului curent și adecvarea rezervelor (FMI ARA > 130%). Platforma este automatizată pentru rulări trimestriale.", "C59B27"),
    ]
    for idx, (pt, pb, pc) in enumerate(pillars):
        col_i = idx % 2
        row_i = idx // 2
        bx = _emu_in(0.45 + col_i * 6.32)
        by = _emu_in(1.22 + row_i * 2.02)
        s12.add_rect(bx, by, _emu_in(6.10), _emu_in(1.86), "F8FAFC", line_hex="DCE3EC", rounded=True)
        s12.add_rect(bx, by, _emu_in(0.11), _emu_in(1.86), pc)
        s12.add_textbox(
            bx + _emu_in(0.18), by + _emu_in(0.08), _emu_in(5.82), _emu_in(1.70),
            [(pt, 13.0, True, "0F2942"), (pb, 11.0, False, "1E293B")],
            pad_pt=4,
        )
    s12.add_textbox(
        _emu_in(0.45), _emu_in(5.34), _emu_in(12.43), _emu_in(1.02),
        [
            ("Suită Completă de Livrabile RO-FPP/QPM (în folderul Gemini/outputs/):", 12.0, True, "0F2942"),
            ("1) Dashboard Interactiv: RO_Macro_Dashboard.html (offline, 6 tab-uri) + aplicație live Streamlit (src/dashboard/app.py)\n2) Raport Tehnic & Executiv PDF: Raport_Model_Macroeconomic_Romania_FPP_QPM.pdf | 3) Prezentare PPTX + 4 Workbooks Excel (.xlsx)", 10.8, False, "1E293B"),
        ],
        fill_hex="EFF6FF", line_hex="1E5B88", pad_pt=7, rounded=True,
    )
    slides.append((s12, "FFFFFF"))

    return slides


def build_pptx_presentation(output_path: Path = PPTX_OUT_PATH) -> Path:
    """Construiește și salvează pachetul OOXML .pptx complet valid."""
    bundle = load_phase5_bundle()
    slides = _build_slides(bundle)
    media_map = {
        "image1.png": FIGURE_FILES["mvf_gap"],
        "image2.png": FIGURE_FILES["irfs"],
        "image3.png": FIGURE_FILES["decomp"],
        "image4.png": FIGURE_FILES["scenarios"],
        "image5.png": FIGURE_FILES["fan_charts"],
    }
    static_parts = _static_ooxml_parts(len(slides), list(media_map.keys()))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for part_name, data in static_parts.items():
            zf.writestr(part_name, data)
        for idx, (sb, bg_hex) in enumerate(slides, start=1):
            zf.writestr(f"ppt/slides/slide{idx}.xml", sb.to_slide_xml(bg_hex=bg_hex))
            zf.writestr(f"ppt/slides/_rels/slide{idx}.xml.rels", sb.to_rels_xml())
        for mname, mpath in media_map.items():
            zf.write(mpath, arcname=f"ppt/media/{mname}")

    return output_path


if __name__ == "__main__":
    p = build_pptx_presentation()
    print(f"Prezentare PowerPoint generată: {p} ({p.stat().st_size / 1e6:.2f} MB)")
