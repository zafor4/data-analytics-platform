"""US Letter layout for the CSE638 group report, including its cover and figures."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

HERE = Path(__file__).resolve().parent
W, H = letter
LEFT = 63
WIDTH = W - 2 * LEFT


def register_fonts():
    """Use installed Times New Roman, with PDF Times as a portable fallback."""
    for folder in (Path("/System/Library/Fonts/Supplemental"), Path("C:/Windows/Fonts"),
                   Path("/usr/share/fonts/truetype/msttcorefonts")):
        for pattern, variants in (("Times New Roman", ["", " Bold", " Italic", " Bold Italic"]),
                                  ("times", ["", "bd", "i", "bi"])):
            paths = [folder / (pattern + v + ".ttf") for v in variants]
            if all(p.is_file() for p in paths):
                names = ("TNR", "TNRB", "TNRI", "TNRBI")
                for name, path in zip(names, paths):
                    pdfmetrics.registerFont(TTFont(name, str(path)))
                pdfmetrics.registerFontFamily("TNR", *names)
                return names[:3]
    return "Times-Roman", "Times-Bold", "Times-Italic"


ROMAN, BOLD, ITALIC = register_fonts()


def paragraph(markup, size=10.9, face=ROMAN, leading=15.5, align=TA_LEFT, **options):
    style = ParagraphStyle("report", fontName=face, fontSize=size, leading=leading,
                           alignment=align, textColor=HexColor("#000000"), **options)
    return Paragraph(markup, style)


class GroupReport:
    """Compose one checked page at a time. Only publish after every page fits."""

    def __init__(self, info):
        self.buffer = BytesIO()
        self.pdf = canvas.Canvas(self.buffer, pagesize=letter)
        self.pdf.setTitle("CSE638 — AI-Powered Data Analytics and Visualization Platform")
        self.pdf.setAuthor(", ".join(member.rsplit(None, 1)[0] for member in info["team"]))
        self.pdf.setSubject("Meridian | Global Superstore | Deep Learning capstone group report")
        self.number = 0
        self.figures = self.tables = 0
        self.page("Title Page")
        self.cover(info)

    def page(self, name):
        if self.number:
            self.pdf.showPage()
        self.number += 1
        self.pdf.bookmarkPage(str(self.number))
        self.pdf.addOutlineEntry(name, str(self.number))
        self.top = 59

    def put(self, flow, gap=7, width=WIDTH, inset=0):
        _, height = flow.wrap(width, H)
        self.top += height
        if self.top > H - 51:
            raise ValueError(f"Page {self.number} exceeds bottom margin by {self.top - H + 51:.1f} pt")
        flow.drawOn(self.pdf, LEFT + inset, H - self.top)
        self.top += gap

    def heading(self, title, major=False):
        if self.top > 59:
            self.top += 7 if major else 4
        self.put(paragraph(escape(title), 15.5 if major else 12, BOLD, 20 if major else 16),
                 gap=10 if major else 5)

    def body(self, text):
        self.put(paragraph(text, align=TA_JUSTIFY))

    def bullet(self, label, text):
        self.put(paragraph("<b>" + escape(label) + ".</b> " + text, align=TA_JUSTIFY,
                           leftIndent=18, bulletIndent=5, bulletFontName=ROMAN, bulletFontSize=11,
                           bulletText="•"), gap=4)

    def table(self, rows, widths, caption, size=10, padding=4):
        self.tables += 1
        self.top += 2
        widths = [WIDTH * w / sum(widths) for w in widths]
        cells = [[paragraph(escape(str(value)), size, BOLD if i == 0 else ROMAN, size * 1.26)
                  for value in row] for i, row in enumerate(rows)]
        self.put(Table(cells, colWidths=widths, style=TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.55, HexColor("#222222")),
            ("BACKGROUND", (0, 0), (-1, 0), HexColor("#d9e2f3")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), padding),
            ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
        ])), gap=5)
        self.put(paragraph(f"Table {self.tables}. {escape(caption)}", 9.6, ROMAN, 12, TA_CENTER), gap=9)

    def caption(self, text):
        self.figures += 1
        self.put(paragraph(f"Figure {self.figures}. {escape(text)}", 10.2, ITALIC, 13.6, TA_CENTER), gap=10)

    def picture(self, name, height, caption):
        image = ImageReader(str(HERE / "figures" / (name + ".png")))
        w, h = image.getSize()
        scale = min(WIDTH / w, height / h)
        self.top += h * scale
        self.pdf.drawImage(image, (W - w * scale) / 2, H - self.top, w * scale, h * scale, mask="auto")
        self.top += 5
        self.caption(caption)

    def example(self, prompt, code):
        start = self.top - 5
        self.put(paragraph("<b>Natural Language Prompt.</b> “" + escape(prompt) + "”", 10.8, ITALIC, 15,
                           leftIndent=10, rightIndent=9, backColor=HexColor("#f7f9fb"),
                           borderPadding=(5, 0, 5, 0)), gap=12)
        self.pdf.setStrokeColor(HexColor("#174bf5"))
        self.pdf.setLineWidth(1.8)
        self.pdf.line(LEFT, H - self.top + 7, LEFT, H - start)
        self.top += 6
        lines = escape(code).replace(" ", "&#160;").replace("\n", "<br/>")
        self.put(paragraph(lines, 8.7, "Courier", 11.7, backColor=HexColor("#f0f3f8"),
                           borderPadding=8), gap=17, inset=8, width=WIDTH-16)

    def reference(self, n, title, url=""):
        link = f' <a href="{escape(url)}"><font name="Courier" size="8.7">{escape(url)}</font></a>' if url else ""
        self.put(paragraph(f"[{n}]&#160; {title}{link}", 10.5, ROMAN, 14.5,
                           leftIndent=20, firstLineIndent=-20), gap=5)

    def cover(self, info):
        c = self.pdf
        c.drawImage(str(HERE / "diu.png"), 160, H-163, 292, 292*170/560, mask="auto")

        def center(top, parts, size):
            length = sum(c.stringWidth(value, face, point or size) for value, face, point in parts)
            assert length <= WIDTH
            x = (W - length) / 2
            for value, face, point in parts:
                c.setFont(face, point or size)
                c.drawString(x, H-top, value)
                dx = c.stringWidth(value, face, point or size)
                if value.startswith("https://"):
                    c.linkURL(value, (x, H-top-2, x+dx, H-top+size), relative=0, thickness=0)
                x += dx

        def field(top, title, value, size=12):
            center(top, [(title, BOLD, 0), (value, ROMAN, 0)], size)

        field(203.2, "Course Name: Deep Learning", "", 19)
        field(232.5, "Course Code: ", "CSE638", 13)
        field(257.2, "", "Capstone Project — Group Report", 13)
        field(301.5, "Topic: ", "Design, Implementation, and Evaluation of Meridian, an AI-Powered Data Analytics", 11.5)
        field(318.7, "", "and Visualization Platform for Global E-Commerce Sales", 11.5)
        center(344.2, [("Repository & Dataset: ", BOLD, 0), (info["repository"], "Courier", 9.2)], 11.5)
        field(362.2, "", "D1 — Global Superstore Sales, 2011–2014", 11.5)
        c.setFont(BOLD, 12.5)
        c.drawString(LEFT, H-408.7, "Group Information")
        field(431.2, "Group Name: ", info["group_name"])
        rows = [["#", "Student Name", "Student ID"]]
        rows += [[i, *person.rsplit(None, 1)] for i, person in enumerate(info["team"], 1)]
        self.top = 445
        self.put(Table(rows, colWidths=[58, 257, 171], rowHeights=28.25, style=TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), ROMAN), ("FONTNAME", (0, 0), (-1, 0), BOLD),
            ("FONTSIZE", (0, 0), (-1, -1), 11.5), ("LEADING", (0, 0), (-1, -1), 13),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), HexColor("#d9e2f3")),
            ("GRID", (0, 0), (-1, -1), 0.65, HexColor("#222222")),
        ])))
        field(self.top+33.5, "Submitted to: ", info["submitted_to"])
        date = datetime.strptime(info["submission_date"], "%d %B %Y")
        field(self.top+55.2, "Submission Date: ", date.strftime("%d.%m.%Y"))

    def architecture(self):
        """Draw an original vector diagram in the sample's three-column style."""
        c = self.pdf
        c.saveState()
        c.translate(LEFT, H-self.top)
        navy = "#192b4a"

        def label(x, y, text, size=9, color=navy, face="Helvetica-Bold"):
            c.setFillColor(HexColor(color))
            c.setFont(face, size)
            c.drawCentredString(x, -y, text)

        def box(x, y, w, h, fill, border):
            c.setFillColor(HexColor(fill))
            c.setStrokeColor(HexColor(border))
            c.roundRect(x, -y-h, w, h, 5, fill=1, stroke=1)

        def arrow(x, y, end):
            c.setStrokeColor(HexColor(navy))
            c.lines([(x,-y,x,-end), (x-2.5,4-end,x,-end), (x+2.5,4-end,x,-end)])

        c.setLineWidth(.85)
        label(243, 13, "CSE638  Meridian Analytics Architecture", 11)
        label(243, 26, "Global Superstore  /  Data preparation, analysis and reporting", 8, navy, "Helvetica")
        box(109, 37, 268, 25, "#eef2f7", navy)
        label(243, 53, "Source CSV and de-identification")
        arrow(243, 62, 77)
        box(80, 77, 326, 33, "#204ed9", "#204ed9")
        label(243, 90, "Flask, PyArrow and DuckDB", 9.5, "#ffffff")
        label(243, 102, "Parquet cache, schema and global filters", 8.3, "#ffffff", "Helvetica")
        c.setDash(3, 2)
        box(2, 126, 482, 126, "#f4f8ff", "#3777ff")
        c.setDash()
        c.setStrokeColor(HexColor(navy))
        c.line(83,  -137, 403, -137)
        c.line(243, -110, 243, -137)
        for i, (title, color, items) in enumerate([
            ("1. Data analysis", "#0084c4", ["Filtered aggregations", "Quality profiles", "Chart data and KPIs"]),
            ("2. Language model", "#7138dd", ["Schema and question", "Restricted pandas worker", "Groq interpretation"]),
            ("3. Advanced analysis", "#008862", ["Anomaly detection", "Multi-step agent", "Verified tool results"]),
        ]):
            x = 12 + 160*i
            arrow(x+71, 137, 148)
            box(x, 148, 142, 89, "#ffffff", color)
            box(x, 148, 142, 21, color, color)
            label(x+71, 162, title, 9, "#ffffff")
            for k, item in enumerate(items):
                label(x+71, 185+18*k, item, 8.6, navy, "Helvetica")
            c.setStrokeColor(HexColor(navy))
            c.line(x+71, -237, x+71, -261)
        c.line(83, -261, 403, -261)
        arrow(243, 261, 275)
        box(61, 275, 364, 32, "#bd5900", "#a14b00")
        label(243, 288, "React and Plotly dashboard", 9.5, "#ffffff")
        label(243, 300, "Interactive charts, Markdown answers, PDF, Word, PNG and SVG", 8.3, "#ffffff", "Helvetica")
        c.restoreState()
        self.top += 316
        self.caption("Meridian applies the same filters to dashboard queries, model requests and anomaly detection. The browser receives the resulting tables and figures.")

    def save(self):
        assert self.number <= 20
        self.pdf.save()
        (HERE / "capstone_report.pdf").write_bytes(self.buffer.getvalue())
