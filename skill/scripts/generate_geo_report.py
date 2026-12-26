#!/usr/bin/env python3
"""
Draw the AI Search Report Card as a PDF.

    python3 generate_geo_report.py report-card-input.json [output.pdf]

The input is made by build_report_payload.py from a checked audit record, and carries
a stamp that says so. Anything else is refused, and so is an input that was changed
afterwards or no longer matches the record beside it.

Pages: cover, summary, score, problems found, AI platforms, AI crawlers, how it was made.
"""

import json
import math
import os
import re
import sys

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak,
    PageTemplate, Paragraph, Spacer, Table, TableStyle
)

import geo_data

PRODUCT = "AI Search Report Card"
MAKER = "Sonoris AI"
# A web address to print after the maker's name, such as "example.com". Empty prints none.
MAKER_ADDRESS = ""
CREDIT = "%s by %s%s" % (PRODUCT, MAKER, " \u00b7 " + MAKER_ADDRESS if MAKER_ADDRESS else "")

INK       = HexColor("#141414")
TEAL      = HexColor("#00C9B8")
RULE      = HexColor("#E0DBD3")
RED       = HexColor("#D63A3A")
AMBER     = HexColor("#C47B1A")
GREEN     = HexColor("#1A9E6B")
MUTED     = HexColor("#7A7268")
WHITE     = white
LIGHT_BG  = HexColor("#f5f3ef")
MED_BG    = HexColor("#ebe7e0")

W, H = letter  # 612 x 792 pts

def score_color(s):
    if s >= 80: return GREEN
    if s >= 60: return TEAL
    if s >= 40: return AMBER
    return RED

def score_label(s):
    if s >= 80: return "Excellent"
    if s >= 60: return "Good"
    if s >= 40: return "Below Average"
    return "Critical"

# ════════════════════════════════════════════════════════════════
# CUSTOM FLOWABLES
# ════════════════════════════════════════════════════════════════


class ScoreArc(Flowable):
    """Donut-arc score gauge — large, centered."""
    def __init__(self, score, size=160):
        Flowable.__init__(self)
        self.score = score
        self.size = size
        self.width = size
        self.height = size

    def draw(self):
        c = self.canv
        cx, cy = self.size / 2, self.size / 2
        r_outer = self.size / 2 - 4
        r_inner = r_outer - 18
        color = score_color(self.score)

        # Background track
        c.setStrokeColor(RULE)
        c.setLineWidth(18)
        c.arc(cx - r_outer + 9, cy - r_outer + 9, cx + r_outer - 9, cy + r_outer - 9, 135, 270)

        # Score arc. A zero sweep has nothing to draw, and ReportLab divides by
        # the extent, so a score of 0 skips the arc and keeps the two end caps.
        sweep = (self.score / 100) * 270
        c.setStrokeColor(color)
        c.setLineWidth(18)
        if sweep:
            c.arc(cx - r_outer + 9, cy - r_outer + 9, cx + r_outer - 9, cy + r_outer - 9, 135, sweep)

        # Cap circles at arc ends
        c.setFillColor(color)
        # Start cap at 135 degrees
        start_angle = math.radians(135)
        r_mid = (r_outer + r_inner) / 2
        sx = cx + r_mid * math.cos(start_angle)
        sy = cy + r_mid * math.sin(start_angle)
        c.circle(sx, sy, 9, fill=1, stroke=0)

        # End cap
        end_angle = math.radians(135 + sweep)
        ex = cx + r_mid * math.cos(end_angle)
        ey = cy + r_mid * math.sin(end_angle)
        c.circle(ex, ey, 9, fill=1, stroke=0)

        # Score number
        c.setFont("Helvetica-Bold", 42)
        c.setFillColor(INK)
        c.drawCentredString(cx, cy + 6, str(self.score))

        # /100 label
        c.setFont("Helvetica", 13)
        c.setFillColor(MUTED)
        c.drawCentredString(cx, cy - 16, "/ 100")


class HorizontalBar(Flowable):
    """Single horizontal progress bar with label and score."""
    def __init__(self, label, score, bar_width=320, bar_height=20, label_width=130):
        Flowable.__init__(self)
        self.label = label
        self.score = score
        self.bar_width = bar_width
        self.bar_height = bar_height
        self.label_width = label_width
        self.width = label_width + bar_width + 60
        self.height = bar_height + 6

    def _fit_label(self, c, text, max_w, base_size=10, min_size=6.5):
        """Fit the label inside the gutter WITHOUT moving the bar.

        Shrink the type first, then ellipsize. The bar origin stays pinned to
        label_width so every row starts at the same x — rows must stay visually
        comparable, so the label yields, never the data mark. Without this, a
        long label overflows the gutter and is painted over by the bar.
        """
        size = base_size
        while size > min_size and c.stringWidth(text, "Helvetica", size) > max_w:
            size -= 0.25
        if c.stringWidth(text, "Helvetica", size) <= max_w:
            return text, size
        ell = "…"
        t = text
        while t and c.stringWidth(t + ell, "Helvetica", size) > max_w:
            t = t[:-1]
        return (t + ell if t else ""), size

    def draw(self):
        c = self.canv
        y = 3

        # Label — fitted to the gutter, leaving 4pt of air before the bar
        label, label_size = self._fit_label(c, self.label, max(0, self.label_width - 4))
        c.setFont("Helvetica", label_size)
        c.setFillColor(INK)
        c.drawString(0, y + 4, label)

        # Background bar
        bx = self.label_width
        c.setFillColor(MED_BG)
        c.roundRect(bx, y, self.bar_width, self.bar_height, 4, fill=1, stroke=0)

        # Score bar
        fill_w = max(4, (self.score / 100) * self.bar_width)
        c.setFillColor(score_color(self.score))
        c.roundRect(bx, y, fill_w, self.bar_height, 4, fill=1, stroke=0)

        # Score text
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(INK)
        c.drawString(bx + self.bar_width + 10, y + 4, f"{self.score}")


class TealRule(Flowable):
    """Teal accent rule line."""
    def __init__(self, width=500, thickness=2):
        Flowable.__init__(self)
        self.width = width
        self.rule_thickness = thickness
        self.height = thickness + 4

    def draw(self):
        c = self.canv
        c.setStrokeColor(TEAL)
        c.setLineWidth(self.rule_thickness)
        c.line(0, 2, self.width, 2)


def cover_page(canvas, doc):
    """Dark cover page background."""
    canvas.saveState()
    canvas.setFillColor(INK)
    canvas.rect(0, 0, W, H, fill=1, stroke=0)

    canvas.setFont("Helvetica-Bold", 13)
    canvas.setFillColor(HexColor("#F2EFE9"))
    canvas.drawString(60, H - 78, MAKER)

    # Giant ghost score in background
    canvas.setFont("Helvetica-Bold", 320)
    canvas.setFillColor(HexColor("#1f1f1f"))
    canvas.drawRightString(W - 20, H * 0.35, str(doc.geo_score))

    canvas.setStrokeColor(HexColor("#2a2a2a"))
    canvas.setLineWidth(0.5)
    canvas.line(60, 80, W - 60, 80)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(HexColor("#8a8a8a"))
    canvas.drawString(60, 58, CREDIT)
    canvas.drawRightString(W - 60, 58, doc.audit_date)
    canvas.restoreState()


def content_page(canvas, doc):
    """Header/footer for content pages."""
    canvas.saveState()
    canvas.setStrokeColor(TEAL)
    canvas.setLineWidth(2)
    canvas.line(50, H - 36, W - 50, H - 36)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(50, H - 30, PRODUCT.upper())
    canvas.drawRightString(W - 50, H - 30, _clip(canvas, doc.brand_name.upper(), 330, 7.5))

    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(50, 42, W - 50, 42)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(50, 28, CREDIT)
    canvas.drawCentredString(W / 2, 28, f"Page {doc.page}")
    canvas.drawRightString(W - 50, 28, doc.audit_date)
    canvas.restoreState()


def _clip(canvas, text, width, size):
    """A long business name ends in an ellipsis instead of running into the title."""
    if canvas.stringWidth(text, "Helvetica", size) <= width:
        return text
    while text and canvas.stringWidth(text + "...", "Helvetica", size) > width:
        text = text[:-1]
    return text + "..."


def build_styles():
    s = {}

    s['cover_eyebrow'] = ParagraphStyle(
        'cover_eyebrow', fontName='Helvetica', fontSize=10,
        textColor=TEAL, spaceAfter=20, leading=12,
        tracking=3,
    )
    s['cover_title'] = ParagraphStyle(
        'cover_title', fontName='Helvetica-Bold', fontSize=44,
        textColor=WHITE, spaceAfter=12, leading=48,
    )
    s['cover_client'] = ParagraphStyle(
        'cover_client', fontName='Helvetica', fontSize=12,
        textColor=HexColor("#666666"), spaceAfter=40,
    )
    # NOTE: `tracking` is inert here — ReportLab's Paragraph ignores it (the cover eyebrow
    # fakes letterspacing with &nbsp; for exactly this reason). Not faking it on this label;
    # the spacing fix is the leading/spaceAfter below.
    s['cover_score_label'] = ParagraphStyle(
        'cover_score_label', fontName='Helvetica-Bold', fontSize=10,
        textColor=TEAL, leading=12, spaceAfter=8,
    )
    s['cover_score_sub'] = ParagraphStyle(
        'cover_score_sub', fontName='Helvetica', fontSize=12,
        textColor=HexColor("#9A9A9A"), leading=16, spaceAfter=0,
    )
    s['section_num'] = ParagraphStyle(
        'section_num', fontName='Helvetica', fontSize=9,
        textColor=TEAL, spaceAfter=4,
    )
    s['section_title'] = ParagraphStyle(
        'section_title', fontName='Helvetica-Bold', fontSize=22,
        textColor=INK, spaceAfter=8, leading=26,
    )
    s['subsection'] = ParagraphStyle(
        'subsection', fontName='Helvetica-Bold', fontSize=14,
        textColor=INK, spaceBefore=16, spaceAfter=6, leading=18,
    )
    s['body'] = ParagraphStyle(
        'body', fontName='Helvetica', fontSize=10,
        textColor=INK, spaceAfter=6, leading=15,
        alignment=TA_JUSTIFY,
    )
    s['body_light'] = ParagraphStyle(
        'body_light', fontName='Helvetica', fontSize=10,
        textColor=MUTED, spaceAfter=6, leading=15,
    )
    s['finding_title'] = ParagraphStyle(
        'finding_title', fontName='Helvetica-Bold', fontSize=10.5,
        textColor=INK, spaceAfter=2, leading=14,
    )
    s['finding_desc'] = ParagraphStyle(
        # 10/14 to match action_item and the front-half body copy. A smaller size
        # here would make every page from Key Findings onward a half-point smaller
        # than the pages before it — a step visible mid-document.
        'finding_desc', fontName='Helvetica', fontSize=10,
        textColor=INK, spaceAfter=4, leading=14,
        leftIndent=0,
    )
    s['finding_note'] = ParagraphStyle(
        'finding_note', fontName='Helvetica', fontSize=8.5,
        textColor=MUTED, spaceAfter=3, leading=11.5,
    )
    return s


_BARE_AMPERSAND = re.compile(r"&(?!(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#[xX][0-9A-Fa-f]+);)")


def _name_markup(text):
    """Make a plain name or web address safe inside marked-up text.

    ReportLab reads "&" as the start of a code, so "R&D Labs" would print as
    "R&D; Labs". An "&" that already starts a finished code (such as &amp;) is
    left alone.
    """
    return _BARE_AMPERSAND.sub("&amp;", str(text))


def generate_report(data, output_path):
    """Draw `data`, the input made by build_report_payload.py, to a PDF at `output_path`."""
    brand_name, url, date = data["brand_name"], data["url"], data["date"]
    geo_score, scores, platforms = data["geo_score"], data["scores"], data["platforms"]
    crawler_access, findings = data["crawler_access"], data["findings"]
    display_date = geo_data.long_date(date)

    # The method page states a weighted average, so the headline score has to be one.
    if geo_score != geo_data.weighted_total(scores):
        raise ValueError("the overall score %s is not the weighted average of the six scores (%d)"
                         % (geo_score, geo_data.weighted_total(scores)))

    doc = BaseDocTemplate(
        output_path,
        pagesize=letter,
        topMargin=55,
        bottomMargin=65,
        leftMargin=60,
        rightMargin=60,
        title="%s: %s" % (PRODUCT, brand_name),
        author=MAKER,
    )
    doc.geo_score = geo_score
    doc.brand_name = brand_name
    doc.audit_date = display_date

    frame_cover = Frame(60, 80, W - 120, H - 160, id='cover')
    frame_content = Frame(60, 65, W - 120, H - 120, id='content')

    doc.addPageTemplates([
        PageTemplate(id='Cover', frames=frame_cover, onPage=cover_page),
        PageTemplate(id='Content', frames=frame_content, onPage=content_page),
    ])

    st = build_styles()
    el = []  # elements

    usable_width = W - 120  # 492 pts

    # ─────────────────────────────────────────────────────────
    # COVER PAGE
    # ─────────────────────────────────────────────────────────
    el.append(Spacer(1, 60))
    # &nbsp; keeps the gap between the words: ReportLab joins ordinary spaces into one.
    el.append(Paragraph(
        "W E B S I T E &nbsp;&nbsp;&nbsp;&nbsp; A U D I T",
        st['cover_eyebrow']))
    el.append(Paragraph(
        "AI Search<br/><font color='#00C9B8'>Report Card</font>",
        st['cover_title']
    ))
    brand_text_color = "#EEE9DF"  # cream
    brand_accent_color = "#C79977"  # gold
    el.append(Paragraph(
        f"<font color='{brand_text_color}'><b>{_name_markup(brand_name)}</b></font>"
        f"  <font color='{brand_accent_color}'>·</font>  "
        f"<font color='{brand_accent_color}'>{_name_markup(url)}</font>",
        st['cover_client']
    ))

    el.append(Spacer(1, 20))

    # Score block on cover
    # SPACING. leading exceeds fontSize and each line carries real space after it;
    # with leading equal to the 72pt size and no space after, the numeral, label and
    # band sentence crowd together with no room for descenders.
    #
    # The "/ 100" sits INSIDE the numeral's own paragraph so it sits on the score's
    # own line instead of dangling on the line below it.
    cover_score_style = ParagraphStyle(
        'cover_score_big', fontName='Helvetica-Bold', fontSize=72,
        textColor=score_color(geo_score), spaceAfter=12, leading=78,
    )
    el.append(Paragraph(
        f"{geo_score}<font size=22 color='#6A6A6A'>&nbsp;/&nbsp;100</font>",
        cover_score_style))
    el.append(Paragraph("GEO SCORE", st['cover_score_label']))
    el.append(Paragraph(f"{score_label(geo_score)} — {'Significant AI Visibility Gaps' if geo_score < 50 else 'Moderate AI Visibility' if geo_score < 70 else 'Strong AI Visibility'}", st['cover_score_sub']))

    el.append(NextPageTemplate('Content'))
    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 01 — EXECUTIVE SUMMARY
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("01", st['section_num']))
    el.append(Paragraph("Executive Summary", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    el.append(Paragraph(data["executive_summary"], st['body']))
    el.append(Spacer(1, 12))

    # Key stats row
    stat_data = [
        [
            Paragraph(f"<font size='28' color='{score_color(geo_score).hexval()}'><b>{geo_score}</b></font><br/><font size='8' color='#7A7268'>/ 100  GEO Score</font>", ParagraphStyle('stat', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=18)),
            Paragraph(f"<font size='28' color='#D63A3A'><b>{len([f for f in findings if f.get('severity') == 'critical'])}</b></font><br/><font size='8' color='#7A7268'>Critical Issues</font>", ParagraphStyle('stat2', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=18)),
            Paragraph(f"<font size='28' color='#C47B1A'><b>{len([f for f in findings if f.get('severity') == 'high'])}</b></font><br/><font size='8' color='#7A7268'>Warnings</font>", ParagraphStyle('stat3', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=18)),
            Paragraph(f"<font size='28' color='#00C9B8'><b>{len([f for f in findings if f.get('severity') in ('medium', 'low')])}</b></font><br/><font size='8' color='#7A7268'>Other Issues</font>", ParagraphStyle('stat4', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=18)),
        ]
    ]
    stat_table = Table(stat_data, colWidths=[usable_width / 4] * 4)
    stat_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), LIGHT_BG),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 22),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 16),
        ('LINEAFTER', (0, 0), (-2, -1), 0.5, RULE),
        ('ROUNDEDCORNERS', [6, 6, 6, 6]),
    ]))
    el.append(stat_table)
    el.append(Spacer(1, 8))

    # The titles alone, worst first. Page 03 holds the detail.
    stand_out = [f for f in findings if f["severity"] in ("critical", "high", "medium")][:6]
    if stand_out:
        el.append(Paragraph("What Stands Out", st['subsection']))
        for finding in stand_out:
            _, color = _SEVERITIES[finding["severity"]]
            el.append(Paragraph(
                f"<font color='{color.hexval()}'>\u25cf</font>&nbsp;&nbsp;{finding['title']}",
                ParagraphStyle('stand_out', fontName='Helvetica', fontSize=10.5, textColor=INK,
                               leading=15, spaceAfter=6, leftIndent=14, firstLineIndent=-14)))

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 02 — OVERALL GEO SCORE
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("02", st['section_num']))
    el.append(Paragraph("Overall GEO Score", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 16))

    gauge = ScoreArc(geo_score, size=180)
    gauge_table = Table([[gauge]], colWidths=[usable_width])
    gauge_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    el.append(gauge_table)

    el.append(Spacer(1, 6))
    el.append(Paragraph(
        f"<font color='{score_color(geo_score).hexval()}'><b>{score_label(geo_score)}</b></font>",
        ParagraphStyle('score_center', alignment=TA_CENTER, fontName='Helvetica-Bold', fontSize=14, textColor=INK, spaceAfter=4)
    ))
    el.append(Paragraph(
        f"A score of {geo_score}/100 places {_name_markup(brand_name)} in the <b>{score_label(geo_score)}</b> range. "
        f"{data['score_statement']}",
        ParagraphStyle('score_desc', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, textColor=MUTED, spaceAfter=16, leading=14)
    ))

    # Score scale reference
    scale_data = [
        [
            Paragraph("<font color='#D63A3A'><b>0-39</b></font><br/><font size='7'>Critical</font>", ParagraphStyle('s1', alignment=TA_CENTER, fontSize=9, leading=12)),
            Paragraph("<font color='#C47B1A'><b>40-59</b></font><br/><font size='7'>Below Avg</font>", ParagraphStyle('s2', alignment=TA_CENTER, fontSize=9, leading=12)),
            Paragraph("<font color='#00C9B8'><b>60-79</b></font><br/><font size='7'>Good</font>", ParagraphStyle('s3', alignment=TA_CENTER, fontSize=9, leading=12)),
            Paragraph("<font color='#1A9E6B'><b>80-100</b></font><br/><font size='7'>Excellent</font>", ParagraphStyle('s4', alignment=TA_CENTER, fontSize=9, leading=12)),
        ]
    ]
    scale_table = Table(scale_data, colWidths=[usable_width / 4] * 4)
    scale_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), HexColor("#fde8e8")),
        ('BACKGROUND', (1, 0), (1, 0), HexColor("#fef3e0")),
        ('BACKGROUND', (2, 0), (2, 0), HexColor("#e0f7f5")),
        ('BACKGROUND', (3, 0), (3, 0), HexColor("#dff5e9")),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
    ]))
    el.append(scale_table)
    el.append(Spacer(1, 20))

    # Category scores
    el.append(Paragraph("Category Breakdown", st['subsection']))
    el.append(Spacer(1, 6))

    category_map = {
        geo_data.CATEGORY_NAMES["ai_citability"]: ("ai_citability", scores.get("ai_citability", 0)),
        geo_data.CATEGORY_NAMES["schema"]: ("schema", scores.get("schema", 0)),
        geo_data.CATEGORY_NAMES["brand_authority"]: ("brand_authority", scores.get("brand_authority", 0)),
        geo_data.CATEGORY_NAMES["technical"]: ("technical", scores.get("technical", 0)),
        geo_data.CATEGORY_NAMES["content_eeat"]: ("content_eeat", scores.get("content_eeat", 0)),
        geo_data.CATEGORY_NAMES["platform_optimization"]: ("platform_optimization", scores.get("platform_optimization", 0)),
    }

    for label, (_, sc) in category_map.items():
        el.append(HorizontalBar(label, sc, bar_width=300, label_width=140))
        el.append(Spacer(1, 4))

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 03 — PROBLEMS FOUND
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("03", st['section_num']))
    el.append(Paragraph("Problems Found", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    problems = [f for f in findings if f["severity"] != "pass"]
    passes = [f for f in findings if f["severity"] == "pass"]
    if not problems:
        el.append(Paragraph("No problems were found in what was checked.", st['body']))
    for finding in problems:
        el.append(KeepTogether(_finding_block(finding, st)))
    if passes:
        # The heading stays with the first of them.
        heading = [Paragraph("What Is Working", st['subsection']), Spacer(1, 4)]
        el.append(KeepTogether(heading + _finding_block(passes[0], st)))
        for finding in passes[1:]:
            el.append(KeepTogether(_finding_block(finding, st)))

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 04 — AI PLATFORM READINESS
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("04", st['section_num']))
    el.append(Paragraph("AI Platform Readiness", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 8))

    el.append(Paragraph(
        data["platforms_statement"],
        st['body_light']
    ))
    el.append(Spacer(1, 12))

    for pname, pscore in platforms.items():
        el.append(HorizontalBar(pname, pscore, bar_width=280, label_width=150))
        el.append(Spacer(1, 6))

    el.append(Spacer(1, 16))

    # Platform table
    pt_header = [
        Paragraph("<b>AI Platform</b>", ParagraphStyle('pth', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
        Paragraph("<b>Score</b>", ParagraphStyle('pth2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE, alignment=TA_CENTER)),
        Paragraph("<b>Status</b>", ParagraphStyle('pth3', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
    ]
    pt_data = [pt_header]
    for pname, pscore in platforms.items():
        sc = score_color(pscore)
        pt_data.append([
            Paragraph(pname, ParagraphStyle('ptc', fontName='Helvetica', fontSize=9, textColor=INK)),
            Paragraph(f"<font color='{sc.hexval()}'><b>{pscore}/100</b></font>", ParagraphStyle('ptc2', fontName='Helvetica-Bold', fontSize=9, alignment=TA_CENTER)),
            Paragraph(f"<font color='{sc.hexval()}'>{score_label(pscore)}</font>", ParagraphStyle('ptc3', fontName='Helvetica', fontSize=9)),
        ])

    pt = Table(pt_data, colWidths=[180, 80, usable_width - 260])
    pt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), INK),
        ('BACKGROUND', (0, 1), (-1, -1), WHITE),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ('GRID', (0, 0), (-1, -1), 0.5, RULE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
    ]))
    el.append(pt)

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 05 — AI CRAWLER ACCESS
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("05", st['section_num']))
    el.append(Paragraph("AI Crawler Access Status", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 8))

    el.append(Paragraph(
        data["crawlers_statement"],
        st['body_light']
    ))
    el.append(Spacer(1, 10))

    if crawler_access:
        cr_header = [
            Paragraph("<b>Crawler</b>", ParagraphStyle('crh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
            Paragraph("<b>Platform</b>", ParagraphStyle('crh2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
            Paragraph("<b>Status</b>", ParagraphStyle('crh3', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE, alignment=TA_CENTER)),
            Paragraph("<b>Evidence</b>", ParagraphStyle('crh4', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
        ]
        cr_data = [cr_header]

        status_colors = {"Allowed": GREEN, "Partly blocked": AMBER, "Blocked": RED}
        for cname, cinfo in crawler_access.items():
            status_color = status_colors.get(cinfo["status"], MUTED)
            cr_data.append([
                Paragraph(cname, ParagraphStyle('crc', fontName='Helvetica-Bold', fontSize=9, textColor=INK)),
                Paragraph(cinfo["platform"], ParagraphStyle('crc2', fontName='Helvetica', fontSize=9, textColor=INK, leading=11)),
                Paragraph(f"<font color='{status_color.hexval()}'><b>{cinfo['status']}</b></font>", ParagraphStyle('crc3', fontName='Helvetica-Bold', fontSize=9, alignment=TA_CENTER)),
                Paragraph(cinfo["evidence"], ParagraphStyle('crc4', fontName='Helvetica', fontSize=8.5, textColor=MUTED, leading=11)),
            ])

        cr = Table(cr_data, colWidths=[130, 140, 100, usable_width - 370])
        cr.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), INK),
            ('BACKGROUND', (0, 1), (-1, -1), WHITE),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
            ('GRID', (0, 0), (-1, -1), 0.5, RULE),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        el.append(cr)

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # APPENDIX — METHODOLOGY
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("06", st['section_num']))
    el.append(Paragraph("How This Was Made", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    # generate_report() has already checked that the score is this weighted average.
    el.append(Paragraph(
        f"This GEO audit was conducted on {display_date} analyzing <b>{_name_markup(url)}</b>. "
        "The analysis evaluated the website across six dimensions, "
        f"{data['method_statement']}: "
        + ", ".join("%s (%d%%)" % (geo_data.CATEGORY_NAMES[key], weight)
                    for key, weight in geo_data.CATEGORY_WEIGHTS.items())
        + ". The overall GEO score is the weighted average of those six.",
        st['body']
    ))
    el.append(Spacer(1, 8))

    el.append(Paragraph(
        "<b>Platforms assessed:</b> Google AI Overviews, ChatGPT Web Search, Perplexity AI, "
        "Google Gemini, Bing Copilot",
        st['body']
    ))
    el.append(Paragraph(
        "<b>Scope:</b> " + data["scope_statement"],
        st['body']
    ))
    el.append(Paragraph("<b>Evidence:</b> " + data["evidence_statement"], st['body']))

    el.append(Spacer(1, 20))

    # Glossary

    glossary_data = [
        [Paragraph("<b>Term</b>", ParagraphStyle('gh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
         Paragraph("<b>Definition</b>", ParagraphStyle('gh2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))],
        ["GEO", "Generative Engine Optimization — how well AI search tools can find, read and cite a website"],
        ["AIO", "AI Overviews — Google's AI-generated answer boxes in search results"],
        ["E-E-A-T", "Experience, Expertise, Authoritativeness, Trustworthiness"],
        ["JSON-LD", "JavaScript Object Notation for Linked Data — the usual format for structured data"],
        ["llms.txt", "Proposed standard file for guiding AI systems about site content"],
        ["sameAs", "Schema.org property linking an entity to its profiles on other platforms"],
        ["CWV", "Core Web Vitals — Google's page experience metrics (LCP, INP, CLS)"],
    ]

    # Convert plain strings to Paragraphs for wrapping
    for i in range(1, len(glossary_data)):
        glossary_data[i] = [
            Paragraph(f"<b>{glossary_data[i][0]}</b>", ParagraphStyle('gc1', fontName='Helvetica-Bold', fontSize=9, textColor=INK)),
            Paragraph(glossary_data[i][1], ParagraphStyle('gc2', fontName='Helvetica', fontSize=9, textColor=INK, leading=12)),
        ]

    gt = Table(glossary_data, colWidths=[80, usable_width - 80])
    gt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), INK),
        ('BACKGROUND', (0, 1), (-1, -1), WHITE),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ('GRID', (0, 0), (-1, -1), 0.5, RULE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    # The heading and the table stay together, so no page ends up with a line or two.
    el.append(KeepTogether([Paragraph("Glossary", st['subsection']), Spacer(1, 6), gt]))

    # ─────────────────────────────────────────────────────────
    # BUILD
    # ─────────────────────────────────────────────────────────
    doc.build(el)
    return output_path


_SEVERITIES = {
    "critical": ("CRITICAL", RED), "high": ("WARNING", AMBER), "medium": ("NOTE", TEAL),
    "low": ("MINOR", MUTED), "pass": ("PASS", GREEN),
}


def _finding_block(finding, st):
    """One finding: how serious it is, how it is known, what it is and why it matters."""
    label, color = _SEVERITIES[finding["severity"]]
    return [
        Paragraph(
            f"<font color='{color.hexval()}'>\u25cf</font>&nbsp;&nbsp;"
            f"<font color='{color.hexval()}'><b>{label}</b></font>"
            f"<font color='{MUTED.hexval()}' size='8'>&nbsp;&nbsp;\u00b7&nbsp;&nbsp;"
            f"{finding['evidence_label']}</font>",
            ParagraphStyle('sev_line', fontName='Helvetica', fontSize=9, textColor=color,
                           spaceAfter=2, leading=12)),
        Paragraph(finding["title"], st['finding_title']),
        Paragraph(finding["description"], st['finding_desc']),
        Paragraph("<b>Why it matters:</b> " + finding["why_it_matters"], st['finding_note']),
        Paragraph("<b>Evidence:</b> " + finding["evidence"], st['finding_note']),
        Spacer(1, 11),
    ]


DEBUG_ENV_VAR = "REPORT_CARD_DEBUG"


def _one_line(exc):
    """`Type: message` on a single line, for an ERROR line."""
    text = " ".join(str(exc).split())
    return "%s: %s" % (type(exc).__name__, text) if text else type(exc).__name__


def _file_state(path):
    try:
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _remove_partial_output(path, before):
    """Delete `path` if this run created or changed it (a half-written PDF)."""
    after = _file_state(path)
    if after is not None and after != before:
        try:
            os.remove(path)
        except OSError:
            pass


def main(argv):
    debug = os.environ.get(DEBUG_ENV_VAR, "").strip() not in ("", "0")
    if not argv:
        print("Usage: python3 generate_geo_report.py report-card-input.json [output.pdf]")
        return 1
    input_path = argv[0]
    output_file = argv[1] if len(argv) > 1 else "AI-Search-Report-Card.pdf"
    try:
        with open(input_path, encoding="utf-8") as f:
            data = json.load(f)
    except ValueError as e:   # json.JSONDecodeError is a ValueError
        print(f"ERROR: the input is not valid JSON: {e}. No report was made.", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"ERROR: could not read {input_path}: {_one_line(e)}. No report was made.",
              file=sys.stderr)
        return 2
    problem = geo_data.payload_problem(data, os.path.dirname(os.path.abspath(input_path)))
    if problem:
        print(f"ERROR: {input_path} was not used: {problem} No report was made.", file=sys.stderr)
        return 2

    before = _file_state(output_file)
    try:
        result = generate_report(data, output_file)
    except Exception as e:
        _remove_partial_output(output_file, before)
        if debug:
            raise
        print(f"ERROR: the report could not be drawn ({_one_line(e)}). No report was made. "
              f"Set {DEBUG_ENV_VAR}=1 and run it again to see the full error.", file=sys.stderr)
        return 2
    print(f"Report generated: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
