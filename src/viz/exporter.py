"""Task C4 — Formatted PDF, Word (.docx), and PNG/SVG Chart Export Engine.

Generates publication-ready analytical reports containing all four mandatory elements:
1. Dataset metadata (name, active rows/columns, timestamp)
2. Applied global filters
3. AI-generated Markdown narrative (parsed into styled headings, bullets, and bold text)
4. Embedded high-DPI chart images (plus styled data preview tables)

Also provides one-click PNG and SVG export for individual Plotly charts via Kaleido.
"""

from __future__ import annotations

import io
import os
import re
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.config import CHART_PALETTE


def _render_plotly_via_matplotlib(
    fig: go.Figure,
    fmt: str = "png",
    width: int = 1000,
    height: int = 520,
    dpi: int = 150,
) -> bytes:
    """Fast, cross-platform static PNG/SVG renderer translating Plotly trace data via Matplotlib.

    Avoids Kaleido 0.2.1 Chromium pipe deadlocks on Windows while producing crisp
    high-DPI PNG and vector SVG outputs for PDF, DOCX, and standalone chart downloads.
    """
    mpl_fig, ax = plt.subplots(figsize=(width / 100.0, height / 100.0), dpi=dpi)
    mpl_fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    title_text = ""
    if fig.layout.title and fig.layout.title.text:
        title_text = str(fig.layout.title.text)
    x_label = str(fig.layout.xaxis.title.text) if (fig.layout.xaxis and fig.layout.xaxis.title and fig.layout.xaxis.title.text) else ""
    y_label = str(fig.layout.yaxis.title.text) if (fig.layout.yaxis and fig.layout.yaxis.title and fig.layout.yaxis.title.text) else ""

    ax2 = None
    plotted_any = False

    for idx, trace in enumerate(fig.data):
        t_type = getattr(trace, "type", "")
        color = CHART_PALETTE[idx % len(CHART_PALETTE)]
        name = getattr(trace, "name", None) or f"Series {idx + 1}"
        target_ax = ax
        if getattr(trace, "yaxis", None) == "y2":
            if ax2 is None:
                ax2 = ax.twinx()
                if fig.layout.yaxis2 and fig.layout.yaxis2.title and fig.layout.yaxis2.title.text:
                    ax2.set_ylabel(str(fig.layout.yaxis2.title.text), fontsize=10, color="#0F172A")
            target_ax = ax2

        if t_type == "bar":
            x_vals = list(trace.x) if trace.x is not None else []
            y_vals = list(trace.y) if trace.y is not None else []
            if getattr(trace, "orientation", "v") == "h":
                target_ax.barh([str(v) for v in y_vals], [float(v) for v in x_vals], color=color, alpha=0.85, label=name)
            else:
                x_pos = np.arange(len(x_vals))
                target_ax.bar(x_pos, [float(v) for v in y_vals], color=color, alpha=0.85, label=name)
                if len(x_vals) <= 24:
                    target_ax.set_xticks(x_pos)
                    target_ax.set_xticklabels([str(v)[:14] for v in x_vals], rotation=35, ha="right", fontsize=8)
                else:
                    step = max(len(x_vals) // 12, 1)
                    target_ax.set_xticks(x_pos[::step])
                    target_ax.set_xticklabels([str(x_vals[i])[:12] for i in range(0, len(x_vals), step)], rotation=35, ha="right", fontsize=8)
            plotted_any = True
        elif t_type in {"scatter", "scattergl"}:
            x_vals = list(trace.x) if trace.x is not None else []
            y_vals = list(trace.y) if trace.y is not None else []
            mode = str(getattr(trace, "mode", "markers") or "markers")
            if getattr(trace, "fill", None) == "toself":
                continue
            if "lines" in mode:
                if x_vals and isinstance(x_vals[0], str):
                    x_pos = np.arange(len(x_vals))
                    target_ax.plot(x_pos, [float(v) for v in y_vals], color=color, linewidth=2.0, marker="o", markersize=3, label=name)
                else:
                    target_ax.plot(x_vals, [float(v) for v in y_vals], color=color, linewidth=2.0, marker="o" if "markers" in mode else None, markersize=3, label=name)
            else:
                target_ax.scatter(x_vals, y_vals, color=color, alpha=0.55, s=18, label=name)
            plotted_any = True
        elif t_type == "heatmap":
            z = np.array(trace.z, dtype=float)
            im = ax.imshow(z, aspect="auto", cmap="RdBu_r")
            mpl_fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
            if trace.x is not None:
                ax.set_xticks(range(len(trace.x)))
                ax.set_xticklabels([str(v) for v in trace.x], rotation=35, ha="right", fontsize=8)
            if trace.y is not None:
                ax.set_yticks(range(len(trace.y)))
                ax.set_yticklabels([str(v) for v in trace.y], fontsize=8)
            plotted_any = True
        elif t_type == "choropleth":
            locs = list(trace.locations) if trace.locations is not None else []
            vals = [float(v) for v in (trace.z if trace.z is not None else [])]
            if locs and vals:
                top_pairs = sorted(zip(locs, vals), key=lambda kv: kv[1], reverse=True)[:15]
                ax.barh([p[0] for p in top_pairs][::-1], [p[1] for p in top_pairs][::-1], color=CHART_PALETTE[0], alpha=0.88)
                ax.set_xlabel("Metric Value (Top 15 Countries)")
                plotted_any = True
        elif t_type in {"box", "violin", "histogram"}:
            vals = [float(v) for v in (trace.y if trace.y is not None else (trace.x or [])) if pd.notna(v)]
            if vals:
                ax.hist(vals, bins=30, alpha=0.55, color=color, label=name)
                plotted_any = True
        elif t_type in {"sunburst", "sankey"}:
            labels = list(getattr(trace, "labels", None) or (trace.node.label if hasattr(trace, "node") and trace.node else []))
            values = list(getattr(trace, "values", None) or (trace.link.value if hasattr(trace, "link") and trace.link else []))
            if labels and values:
                n = min(len(labels), len(values), 12)
                ax.barh([str(l)[:22] for l in labels[:n]][::-1], [float(v) for v in values[:n]][::-1], color=CHART_PALETTE[1])
                plotted_any = True

    if not plotted_any:
        ax.text(0.5, 0.5, title_text or "Visualization Snapshot", ha="center", va="center", fontsize=12)

    ax.set_title(title_text, fontsize=12, fontweight="bold", color="#0F172A", pad=10)
    if x_label:
        ax.set_xlabel(x_label, fontsize=10, color="#0F172A")
    if y_label:
        ax.set_ylabel(y_label, fontsize=10, color="#0F172A")
    ax.grid(True, linestyle="--", alpha=0.35, color="#94A3B8")
    ax.spines["top"].set_visible(False)
    if ax2 is None:
        ax.spines["right"].set_visible(False)

    handles, labels = ax.get_legend_handles_labels()
    if ax2 is not None:
        h2, l2 = ax2.get_legend_handles_labels()
        handles, labels = handles + h2, labels + l2
    if handles and len(handles) <= 8:
        ax.legend(handles, labels, loc="upper right", fontsize=8, frameon=True, framealpha=0.85)

    mpl_fig.tight_layout()
    buf = io.BytesIO()
    mpl_fig.savefig(buf, format=fmt, dpi=dpi)
    plt.close(mpl_fig)
    return buf.getvalue()


def figure_to_png_bytes(fig: go.Figure, width: int = 1000, height: int = 520, scale: float = 2.0) -> bytes:
    """Render a Plotly figure to high-DPI PNG bytes (Kaleido on POSIX, Matplotlib on Windows/fallback)."""
    if sys.platform != "win32" and os.getenv("DISABLE_KALEIDO", "0") != "1":
        try:
            return fig.to_image(format="png", width=width, height=height, scale=scale)
        except Exception:
            pass
    return _render_plotly_via_matplotlib(fig, fmt="png", width=width, height=height, dpi=int(90 * scale))


def figure_to_svg_bytes(fig: go.Figure, width: int = 1000, height: int = 520) -> bytes:
    """Render a Plotly figure to crisp vector SVG bytes (Kaleido on POSIX, Matplotlib on Windows/fallback)."""
    if sys.platform != "win32" and os.getenv("DISABLE_KALEIDO", "0") != "1":
        try:
            return fig.to_image(format="svg", width=width, height=height)
        except Exception:
            pass
    return _render_plotly_via_matplotlib(fig, fmt="svg", width=width, height=height, dpi=100)


def _escape_rl(text: str) -> str:
    """Escape XML special characters for ReportLab Paragraph and preserve **bold**."""
    safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
    safe = re.sub(r"`(.+?)`", r"<font face='Courier'>\1</font>", safe)
    return safe


def _parse_markdown_lines(markdown_text: str) -> List[Tuple[str, str]]:
    """Parse lightweight Markdown into (kind, content) blocks for PDF & DOCX rendering."""
    blocks: List[Tuple[str, str]] = []
    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("### "):
            blocks.append(("h3", line[4:].strip()))
        elif line.startswith("## "):
            blocks.append(("h2", line[3:].strip()))
        elif line.startswith("# "):
            blocks.append(("h1", line[2:].strip()))
        elif line.startswith(("- ", "* ", "• ")):
            blocks.append(("bullet", line[2:].strip()))
        else:
            blocks.append(("p", line))
    return blocks


def export_report_pdf(
    title: str,
    narrative_markdown: str,
    dataset_metadata: Dict[str, Any],
    applied_filters: Dict[str, Any],
    chart_figures: Optional[List[Tuple[str, go.Figure]]] = None,
    result_df: Optional[pd.DataFrame] = None,
    question: Optional[str] = None,
) -> bytes:
    """Generate a formatted PDF analytical report containing metadata, filters, narrative, and charts."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#1E3A8A")
    slate = colors.HexColor("#475569")
    surface = colors.HexColor("#F1F5F9")

    title_style = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], textColor=navy, fontSize=18, leading=22, spaceAfter=6
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle", parent=styles["Normal"], textColor=slate, fontSize=9.5, spaceAfter=14
    )
    h2_style = ParagraphStyle(
        "SectionH2", parent=styles["Heading2"], textColor=navy, fontSize=13, spaceBefore=12, spaceAfter=6
    )
    h3_style = ParagraphStyle(
        "SectionH3", parent=styles["Heading3"], textColor=colors.HexColor("#0F172A"), fontSize=11, spaceBefore=8, spaceAfter=4
    )
    body_style = ParagraphStyle(
        "BodyTextCustom", parent=styles["Normal"], fontSize=9.5, leading=13.5, spaceAfter=5
    )
    bullet_style = ParagraphStyle(
        "BulletCustom", parent=body_style, leftIndent=14, bulletIndent=4, spaceAfter=4
    )

    story: List[Any] = [
        Paragraph(_escape_rl(title), title_style),
        Paragraph(
            f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | AI-Powered Data Analytics & Visualization Platform",
            subtitle_style,
        ),
    ]

    if question:
        story.append(Paragraph("Analytical Question", h2_style))
        story.append(Paragraph(_escape_rl(question), body_style))

    # 1. Dataset Metadata & Applied Filters Tables
    story.append(Paragraph("1. Dataset Metadata & Active Filters", h2_style))
    meta_rows = [["Attribute", "Value"]] + [
        [str(k), str(v)] for k, v in dataset_metadata.items()
    ]
    filter_rows = [["Active Filter", "Selection"]] + [
        [str(k), str(v)] for k, v in (applied_filters or {"Status": "No filters applied (Full dataset)"}).items()
    ]

    for tbl_data in (meta_rows, filter_rows):
        tbl = Table(tbl_data, colWidths=[2.1 * inch, 4.8 * inch])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, surface]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 8))

    # 2. AI-Generated Narrative
    story.append(Paragraph("2. AI-Generated Analytical Narrative", h2_style))
    for kind, content in _parse_markdown_lines(narrative_markdown):
        if kind in {"h1", "h2"}:
            story.append(Paragraph(_escape_rl(content), h2_style))
        elif kind == "h3":
            story.append(Paragraph(_escape_rl(content), h3_style))
        elif kind == "bullet":
            story.append(Paragraph(f"• {_escape_rl(content)}", bullet_style))
        else:
            story.append(Paragraph(_escape_rl(content), body_style))

    # 3. Embedded Charts
    if chart_figures:
        story.append(Paragraph("3. Visualizations", h2_style))
        for caption, fig in chart_figures:
            try:
                png_bytes = figure_to_png_bytes(fig, width=960, height=480, scale=2.0)
                img_stream = io.BytesIO(png_bytes)
                story.append(RLImage(img_stream, width=6.8 * inch, height=3.4 * inch))
                if caption:
                    story.append(Paragraph(f"<i>{_escape_rl(caption)}</i>", subtitle_style))
                story.append(Spacer(1, 6))
            except Exception as exc:
                story.append(Paragraph(f"[Chart rendering skipped: {_escape_rl(str(exc))}]", body_style))

    # 4. Supporting Query Table
    if result_df is not None and not result_df.empty:
        story.append(Paragraph("4. Supporting Query Data (Top 15 Rows)", h2_style))
        preview = result_df.head(15).copy()
        headers = [str(c) for c in preview.columns[:8]]
        rows = [headers] + [
            [str(val)[:28] for val in row[:8]] for row in preview.itertuples(index=False, name=None)
        ]
        col_w = (6.9 * inch) / max(len(headers), 1)
        data_tbl = Table(rows, colWidths=[col_w] * len(headers))
        data_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, surface]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(data_tbl)

    doc.build(story)
    return buf.getvalue()


def _add_styled_docx_table(doc: Document, headers: List[str], rows: List[List[str]]) -> None:
    """Insert a cleanly styled Word table with header shading."""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Light Grid Accent 1"

    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = str(h)
        for p in hdr_cells[i].paragraphs:
            for r in p.runs:
                r.bold = True

    for r_idx, row_vals in enumerate(rows, start=1):
        row_cells = table.rows[r_idx].cells
        for c_idx, val in enumerate(row_vals):
            row_cells[c_idx].text = str(val)


def _add_markdown_paragraph_docx(doc: Document, text: str, style: Optional[str] = None) -> None:
    """Add a paragraph to python-docx preserving **bold** spans cleanly."""
    p = doc.add_paragraph(style=style)
    tokens = re.split(r"(\*\*.*?\*\*)", text)
    for tok in tokens:
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            run = p.add_run(tok[2:-2])
            run.bold = True
        else:
            p.add_run(tok)


def export_report_docx(
    title: str,
    narrative_markdown: str,
    dataset_metadata: Dict[str, Any],
    applied_filters: Dict[str, Any],
    chart_figures: Optional[List[Tuple[str, go.Figure]]] = None,
    result_df: Optional[pd.DataFrame] = None,
    question: Optional[str] = None,
) -> bytes:
    """Generate a styled Microsoft Word (.docx) analytical report with tables and embedded charts."""
    doc = Document()

    # Title
    h = doc.add_heading(title, level=0)
    if h.runs:
        h.runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    meta_line = doc.add_paragraph(
        f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
        "AI-Powered Data Analytics & Visualization Platform"
    )
    if meta_line.runs:
        meta_line.runs[0].font.size = Pt(9.5)
        meta_line.runs[0].font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    if question:
        doc.add_heading("Analytical Question", level=1)
        doc.add_paragraph(question)

    # 1. Dataset Metadata & Filters
    doc.add_heading("1. Dataset Metadata & Applied Filters", level=1)
    _add_styled_docx_table(
        doc,
        headers=["Dataset Attribute", "Value"],
        rows=[[str(k), str(v)] for k, v in dataset_metadata.items()],
    )
    doc.add_paragraph("")
    filt_items = applied_filters or {"Status": "No filters applied (Full dataset)"}
    _add_styled_docx_table(
        doc,
        headers=["Active Filter", "Selection"],
        rows=[[str(k), str(v)] for k, v in filt_items.items()],
    )

    # 2. Narrative
    doc.add_heading("2. AI-Generated Analytical Narrative", level=1)
    for kind, content in _parse_markdown_lines(narrative_markdown):
        if kind == "h1":
            doc.add_heading(content, level=1)
        elif kind == "h2":
            doc.add_heading(content, level=2)
        elif kind == "h3":
            doc.add_heading(content, level=3)
        elif kind == "bullet":
            _add_markdown_paragraph_docx(doc, content, style="List Bullet")
        else:
            _add_markdown_paragraph_docx(doc, content)

    # 3. Charts
    if chart_figures:
        doc.add_heading("3. Visualizations", level=1)
        for caption, fig in chart_figures:
            try:
                png_bytes = figure_to_png_bytes(fig, width=960, height=480, scale=2.0)
                doc.add_picture(io.BytesIO(png_bytes), width=Inches(6.2))
                if caption:
                    cap_p = doc.add_paragraph()
                    cap_run = cap_p.add_run(caption)
                    cap_run.italic = True
                    cap_run.font.size = Pt(9.5)
            except Exception as exc:
                doc.add_paragraph(f"[Chart rendering skipped: {exc}]")

    # 4. Supporting Table
    if result_df is not None and not result_df.empty:
        doc.add_heading("4. Supporting Query Data (Top 15 Rows)", level=1)
        preview = result_df.head(15).copy()
        headers = [str(c) for c in preview.columns[:8]]
        rows = [[str(v)[:32] for v in row[:8]] for row in preview.itertuples(index=False, name=None)]
        _add_styled_docx_table(doc, headers=headers, rows=rows)

    out_buf = io.BytesIO()
    doc.save(out_buf)
    return out_buf.getvalue()
