"""Build the CSE638 group report and optional companion PDFs from D1 evidence."""
import argparse
import json
import sys
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from docs.report_layout import GroupReport
from benchmarks.llm_benchmark import QUESTIONS, RESULT_FILE, references
from src.advanced.anomaly import detect_anomalies
from src.config import RAW_CSV_PATH
from src.data.loader import build_data_backend
from src.llm.prompts import identify_referenced_columns

INK, MUTED, ACCENT, TEAL = "#19213D", "#4E6078", "#5745DA", "#037468"
W, H = A4
WIDTH = W - 88


class Book:
    """A4 layout for the companion scope statement."""

    def __init__(self, filename, label):
        self.pdf = canvas.Canvas(str(HERE / filename), pagesize=A4)
        self.pdf.setTitle("Meridian | " + label)
        self.label = label
        self.number = 0

    def text(self, x, y, value, size=10, color=INK, face="Helvetica"):
        self.pdf.setFillColor(HexColor(color))
        self.pdf.setFont(face, size)
        self.pdf.drawString(x, y, str(value))

    def page(self, section, heading):
        if self.number:
            self.pdf.showPage()
        self.number += 1
        p = self.pdf
        p.bookmarkPage(str(self.number))
        p.addOutlineEntry(heading, str(self.number))
        self.text(44, H-42, "MERIDIAN    /    " + section.upper(), 9, ACCENT, "Helvetica-Bold")
        self.text(44, H-83, heading, 23, INK, "Helvetica-Bold")
        self.text(44, 27, "DEEP LEARNING     /     MASTERS IN CSE                                      " + self.label.upper(), 8, MUTED)
        self.text(W-62, 27, f"{self.number:02}", 9, ACCENT, "Helvetica-Bold")
        self.y = H-106

    def body(self, value, size=10.8, color=MUTED, face="Helvetica", gap=12):
        style = ParagraphStyle("body", fontName=face, fontSize=size, leading=size*1.4, textColor=HexColor(color))
        item = Paragraph(escape(value), style)
        _, height = item.wrap(WIDTH, 720)
        self.y -= height
        assert self.y >= 43, (self.number, value[:50], self.y)
        item.drawOn(self.pdf, 44, self.y)
        self.y -= gap

    def head(self, title):
        self.body(title, 13, INK, "Helvetica-Bold", 6)

    def save(self):
        assert self.number <= 20
        self.pdf.save()


def build(be, report_only=False):
    df = be.df
    info = json.loads((HERE / "submission.json").read_text())
    perf = json.loads((HERE / "performance.json").read_text())
    summary = HERE / "evaluation.json"
    evidence = RESULT_FILE if RESULT_FILE.exists() else summary
    live = json.loads(evidence.read_text()) if evidence.exists() else None
    source = RAW_CSV_PATH.with_suffix(".source").read_text().strip()
    assert be.schema.dataset_name == "Superstore import" and perf["source"] == source
    if live:
        assert live["source"] == source and live["rows"] == len(df)
        assert [r["question"] for r in live["questions"]] == QUESTIONS
        if evidence == RESULT_FILE:
            # Share only the measurements. Keep prompts, generated code and data previews private.
            public = {key: live[key] for key in ("provider", "model", "rows", "source")}
            public["questions"] = [
                {key: row[key] for key in ("id", "question", "accuracy", "completeness", "format",
                                          "success", "seconds", "retried")}
                for row in live["questions"]]
            summary.write_text(json.dumps(public, indent=2) + "\n")
    (HERE / "schema.json").write_text(be.schema.to_json() + "\n")
    team = "  /  ".join(info["team"]) or "Pending team names and student IDs"
    local = info["demo_url"].startswith(("http://127.", "http://localhost"))
    ref = references(df)
    sales, profit = df.sales.sum(), df.profit.sum()
    base = (f"Global Superstore contains {len(df):,} order lines from {df.order_id.nunique():,} orders "
            f"in {df.country.nunique()} countries over 2011-2014. Sales total USD {sales:,.0f}, "
            f"with USD {profit:,.0f} in profit and an overall margin of {100*profit/sales:.2f}%.")
    if not report_only:
        scope = Book("scope.pdf", "Project scope")
        scope.page("Milestone 1", "Global e-commerce sales analytics")
        for member in info["team"] or [team]:
            scope.body(member, 10.5, ACCENT, gap=3)
        scope.body("Submission date   " + info["submission_date"], 10)
        scope.head("Problem and dataset selection")
        scope.body("Retail managers need to distinguish revenue growth from discount-driven losses. "
                   "D1 offers geography, time, product mix and fulfillment data to investigate both. " + base)
        scope.head("Analytical questions")
        scope.body("Which regions lead revenue? Where do large discounts coincide with negative margins? "
                   "Which unusual order lines merit a review of pricing or freight policy?")
        scope.head("Scope and design")
        scope.body("The custom Flask and React application uses a typed DuckDB and Arrow backend. "
                   "A direct HTTP model client turns questions into restricted pandas code and produces Markdown. "
                   "Eight interactive Plotly panels, three briefings and downloadable reports support review. "
                   "The two chosen extensions are D3 anomaly detection and D4 tool-assisted analysis.")
        scope.head("Acceptance checks and schedule")
        scope.body("Week 2 covers team registration and dataset approval. Week 4 covers the schema, five queries "
                   "and the 500 ms target. Week 7 covers ten live questions. Week 10 covers deployment. "
                   "Weeks 12 and 13 cover the report, live presentation and technical defense.")
        scope.head("Boundaries")
        scope.body("Source names, postal codes and original identifiers stay outside the analytical table. "
                   "The analyses describe associations. Causal attribution and automated pricing changes are out of scope.")
        scope.body(info["repository"], 10, TEAL)
        scope.save()

    b = GroupReport(info)
    model = ("GPT-OSS 120B on Groq" if live and live["model"] == "openai/gpt-oss-120b"
             else live["provider"]+" / "+live["model"] if live else "pending live evaluation")
    if live:
        measured = live["questions"]
        passed = sum(r["success"] and r["accuracy"] == 100 and r["completeness"] == 100
                     and r["format"] for r in measured)
        latency = [r["seconds"] for r in measured]
        retries = sum(r["retried"] for r in measured)
        result_line = f"{passed} of {len(measured)} live questions met all three scoring criteria."
    else:
        result_line = "Live scores are pending."

    b.page("Abstract and Introduction")
    b.heading("Abstract", True)
    b.body("Meridian helps a retail analyst trace a change in profit from a regional total to the order lines "
           "behind it. We built a Flask and React dashboard for Global Superstore and connected its filtered "
           f"data to {model}. The model writes pandas code, a restricted worker executes it, and the model "
           f"explains the computed result. {result_line} The slowest of {perf['iterations']} filtered aggregations "
           f"took {perf['duck_max']:.2f} ms. Furniture earned the least total profit of the three categories. "
           "Within Furniture, Southeast Asia recorded a loss. Anomaly scores and chart drill-downs help an "
           "analyst decide which transactions to inspect. The evaluation covers one dataset and a fixed set "
           "of prompts, so we retain the result table alongside each generated interpretation.")
    b.heading("1. Introduction", True)
    b.heading("1.1 Context and Research Motivation")
    b.body("Consider a pricing decision in a region with strong sales. A manager sees revenue growing and wants "
           "to extend a discount. Before doing so, the manager needs to know whether profit rose with sales, "
           "which categories drove the change and whether a few large orders account for most of the result. "
           "A single revenue chart cannot answer all three questions.")
    b.body("We chose Global Superstore for the CSE638 capstone because its transaction records link product, "
           "geography, shipping and financial measures [1, 2]. " + base)
    b.body("The distinction between a line and an order matters. One order can contain items from several "
           "categories. Meridian counts distinct order identifiers within each selection. Adding category-level "
           "order counts can therefore overstate the number of orders in the business.")
    b.heading("1.2 Core Project Objectives")
    b.bullet("Data quality and speed", "Profile each field, preserve unusual transactions and measure the time "
             "needed to filter and aggregate the complete dataset against a 500 ms target.")
    b.bullet("Natural language analysis", "Translate business vocabulary into schema fields, execute the resulting "
             "calculation and let a reader check the answer against the code and table.")
    b.bullet("Interactive visualization", "Keep filters consistent across eight chart types. Preserve the selection, "
             "narrative and figure when an analyst exports a finding.")
    b.bullet("Advanced analysis", "Rank unusual transactions and test whether an agent can select tools, "
             "calculate category profit and produce an appropriate visualization.")
    b.bullet("Empirical verification", "Compare generated results with independently computed answers, "
             "including a follow-up question that refers to the preceding result.")

    b.page("Dataset and Project Organization")
    b.heading("2. Dataset and Project Organization", True)
    b.heading("2.1 Repository Structure and Submission Artifacts")
    b.body("The project repository [3] separates data preparation, model calls, chart construction and the "
           "browser interface. This makes it possible to verify a calculation without running a language model. "
           "Table 1 identifies the source files used to reproduce the main results.")
    b.table([
        ["Component", "Location", "Role in the project"],
        ["Import", "data/prepare_dataset.py", "Normalizes the source CSV and replaces identifiers."],
        ["Data layer", "src/data/", "Profiles the data and runs filtered DuckDB queries."],
        ["Model integration", "src/llm/", "Builds prompts, checks code and formats the result."],
        ["Advanced features", "src/advanced/", "Scores unusual lines and runs the tool-using agent."],
        ["Visualization", "src/viz/", "Constructs Plotly charts and prepares reports."],
        ["Web application", "server.py and frontend/src/", "Connects Flask routes to React views and filters."],
        ["Verification", "benchmarks/ and tests/", "Checks timing, model outputs, tools and exports."],
        ["Evidence", "docs/", "Stores the schema, scores, figures and report."]],
        [106, 135, 245], "Source modules, verification scripts and submission artifacts.")
    b.heading("2.2 Dataset Selection and Analytical Scope")
    b.body("The D1 import spans seven markets and 13 regions. Sales, shipping cost and profit are in US dollars. "
           "Quantity counts units and discount is a fraction. We retain the original levels of geography so "
           "that a question about the EU market does not accidentally select a region named Europe.")
    cats = df.groupby("product_category", observed=True)[["sales", "profit"]].sum().sort_values("sales", ascending=False)
    b.table([["Product category", "Sales (USD)", "Profit (USD)", "Profit margin"]] +
            [[k, f"{r.sales:,.2f}", f"{r.profit:,.2f}", f"{100*r.profit/r.sales:.2f}%"] for k, r in cats.iterrows()],
            [148, 121, 116, 101], "Sales, profit and aggregate margin across the three product categories.")
    b.body("Furniture generated more revenue than Office Supplies but earned less profit. To compare categories "
           "fairly, we divide each category’s total profit by its total sales. An average of individual line "
           "margins would give a small purchase the same weight as a large one.")
    b.heading("2.3 Data Privacy and Scope")
    b.body("The importer omits customer names and postal codes. It replaces order and customer identifiers "
           "with grouping codes so repeated purchases remain linked within the import. Rare combinations of "
           "transaction attributes may still be distinctive. Private API keys and full model responses stay "
           "outside the repository.")

    b.page("Methodology and System Architecture")
    b.heading("3. Methodology and System Architecture", True)
    b.heading("3.1 Data Flow and Component Design")
    b.body("Meridian applies the selected dates and categories to a common analytical table. Figure 1 shows how "
           "the resulting data reach the dashboard and the model.")
    b.architecture()
    b.heading("3.2 Web Framework and User Session")
    b.body("We selected Flask because its routes can call the Python profiling, query and plotting functions "
           "directly. React keeps the filter controls and workspace visible while requests run. Flask serves "
           "the compiled React application and the JSON API from one origin, which simplifies demonstration.")
    b.body("The browser remembers the selected view and filters for the session. The server keeps the five "
           "most recent exchanges for each conversation. A reset removes that context. Every saved answer "
           "retains its original filters so a later dashboard change does not alter an earlier export.")
    b.heading("3.3 Model Access and Data Boundaries")
    b.body(f"We selected {model} because the hosted service fits the project’s free quota and avoids a large "
           "local model installation. A custom HTTP client sends the schema, representative values, question "
           "and recent context. It later supplies a limited preview for interpretation. Rate limits introduce "
           "variable delays [4]. Dashboard filters, charts and ordinary summary exports work independently.")

    b.page("Task A — Data Layer")
    b.heading("3.4 Task A — Data Preparation and Schema")
    b.body("The importer retains 17 source fields. The cleaning pipeline parses dates, checks duplicate rows, "
           "handles missing values and adds five derived fields for year, month, margin, delivery time and "
           "outlier status. The profile below describes the cleaned table. The full schema also records "
           "sample values, logical types and numerical ranges.")
    b.table([["Field", "Data type", "Distinct values", "Missing", "IQR outliers"]] + [
        [s.column, s.dtype, f"{s.unique_count:,}", s.missing_count, f"{s.outlier_count_iqr:,}"]
        for s in be.clean_quality.column_stats
    ], [140, 110, 92, 62, 82], "Cleaned Global Superstore schema. The last column counts flagged cells.", 9.6, 1.9)
    b.body(f"The normalized input contained {be.raw_quality.total_missing_cells:,} missing cells and "
           f"{be.raw_quality.duplicate_rows:,} duplicate rows. The cleaned table has "
           f"{be.clean_quality.completeness_score_pct:g}% completeness. A 1.5 × IQR rule marks "
           f"{int(df.is_outlier.sum()):,} lines with unusual sales, profit or discount values. "
           "A single line can trigger several flags. We retain those lines for review.")
    b.heading("3.5 Storage and Query Execution")
    b.body("The application caches the prepared data in Snappy Parquet and registers an Arrow table with "
           "DuckDB [5, 6]. It validates identifiers against the schema and binds range and category values "
           "as parameters. Each request returns a pandas table and its execution time. A lock keeps query "
           "execution and result retrieval together when concurrent requests share a connection.")
    b.body("Above one million rows the query layer can scan Parquet lazily. Initial profiling still builds "
           "a pandas frame, so the lazy query path alone cannot bound the memory used during import.")

    b.page("Task B — Language Model Integration")
    b.heading("3.6 Task B — Schema-Aware Language Model Integration")
    b.body("The code generation prompt provides column names, data types, descriptions and example values. "
           "The system checks the question for aliases and supplies the matching fields as a hint. For "
           "instance, earnings maps to profit and freight maps to shipping cost. An exact field such as "
           "market takes precedence over a broader synonym.")
    prompts = ["Revenue by country", "Total earnings by region", "Monthly turnover", "Freight by shipping method",
               "Volume by segment", "Annual profit", "Discount by product category", "Margin by subcategory",
               "Delivery lead time by nation", "Sales in each market"]
    b.table([["Natural language example", "Fields identified in the active schema"]] +
            [[q, ", ".join(identify_referenced_columns(q, be.schema))] for q in prompts],
            [206, 280], "Ten business phrases and the schema fields selected by the matcher.", 10, 3.5)
    b.heading("3.7 Code Generation, Execution and Interpretation")
    b.body("The first phase asks the model for pandas code that assigns a table to the variable <i>result</i>. "
           "The following example illustrates the calculation for the first benchmark question.")
    b.example(QUESTIONS[0], "totals = df.groupby('region', observed=True)['sales'].sum()\n"
              "result = totals.nlargest(1).reset_index()")
    b.body("<b>Execution.</b> A syntax tree check rejects imports, file and network calls, private attributes "
           "and unapproved methods. A child process receives the table, a restricted set of built-ins, pandas "
           "and NumPy. It has five seconds to finish. On failure the model receives the code and error for "
           "one correction. The worker still uses host privileges for permitted library operations.")
    b.body(f"<b>Interpretation.</b> The query returns {ref[0].iloc[0,0]} with USD {ref[0].iloc[0,1]:,.2f} in sales. "
           "The final prompt includes the question, executed code and up to 25 result rows. It requests a "
           "Markdown answer and one sentence for the chart caption. The user can inspect both the calculation "
           "and the data behind the answer.")
    b.heading("3.8 Preset Analyses and Reliability")
    b.body("Three presets generate an overview, a trend comparison and an outlier report. Each supplies computed "
           "tables to the model. The client rejects empty responses, detects truncated output and handles "
           "timeouts. It limits retries when the provider asks the application to wait.")

    b.page("Experimental Results and Verification")
    b.heading("4. Experimental Results, Test Evidence, and Verification", True)
    b.heading("4.1 Data Layer Performance")
    b.table([["Representation", "Disk (KiB)", "Read time (ms)", "Memory (MiB)"],
             ["Normalized CSV", f"{perf['csv_kb']:,.1f}", f"{perf['csv_ms']:.2f}", f"{perf['raw_mb']:.2f}"],
             ["Parquet to pandas", f"{perf['parquet_kb']:,.1f}", f"{perf['parquet_ms']:.2f}", f"{perf['clean_mb']:.2f}"],
             ["Arrow buffer", "—", "—", f"{perf['arrow_mb']:.2f}"]], [157, 95, 112, 122],
            "Storage and read measurements. Read times exclude cleaning.", 10, 3)
    b.body("We grouped 2012–2014 Consumer and Corporate sales by region and category for discounts up to 35%. "
           f"Across {perf['iterations']} runs, DuckDB averaged {perf['duck_avg']:.2f} ms and peaked at "
           f"{perf['duck_max']:.2f} ms against the 500 ms target. The pandas path averaged {perf['pandas_avg']:.2f} ms "
           "and omitted SQL sorting and rounding. The clearest benefit of Parquet here is its smaller file size.")
    b.heading("4.2 Live Model Evaluation")
    b.body("We computed independent reference tables for each question. Accuracy measures the proportion of "
           "returned rows that match. Coverage measures the proportion of reference rows recovered. Each "
           "reference row can match once, with an absolute numeric tolerance of 0.01. Format requires an "
           "untruncated Markdown answer with a model-generated caption.")
    scores = [["ID", "Question", "Accuracy", "Coverage", "Format", "Time (s)"]]
    for i, question in enumerate(QUESTIONS):
        grade = live["questions"][i] if live else None
        scores.append([i+1, question] + ([f"{grade['accuracy']:.1f}%", f"{grade['completeness']:.1f}%",
                       "Yes" if grade["format"] else "No", f"{grade['seconds']:.2f}"] if grade else ["—"]*4))
    b.table(scores, [26, 250, 57, 57, 46, 50], "Ten live questions scored against independently calculated results.", 9.4, 2.4)
    if live:
        b.body(f"<b>Results.</b> {result_line} The median time was {median(latency):.1f} seconds, including "
               f"provider waits. The system retried code generation on {retries} of the {len(measured)} questions. "
               "The prompts specified column names. We checked narrative claims separately.")
    b.body(f"<b>Follow-up.</b> Only Q9 and Q10 shared context. The first answer identified {ref[8].iloc[0,0]}. "
           f"The follow-up correctly restricted the calculation to that category and ranked {ref[9].iloc[0,0]} "
           f"lowest, with a loss of USD {abs(ref[9].iloc[0,1]):,.2f}.")

    pairs = [
        ("When and where revenue accumulates",
         ("dual_axis","Monthly sales and margin","Bars use USD and the line uses a separate percentage scale. Compare seasonal peaks without equating the two axes."),
         ("choropleth","Country distribution","Country shading encodes total sales. Switch to profit to investigate whether high revenue also brings high returns.")),
        ("Relationships and variation",
         ("heatmap","Correlation matrix","A fixed scale from -1 to 1 shows direction and strength. Discount and line margin have a strong negative association."),
         ("distribution","Margin distribution","Violin widths show density. The central 98% view keeps the bulk visible. Monitoring retains extreme losses.")),
        ("Hierarchy and movement",
         ("hierarchy","Regional hierarchy","Sector size encodes sales. The color scale reveals clusters of loss inside high-revenue groups. Select a branch to zoom."),
         ("animated","Annual country performance","The year slider keeps the axes fixed. Color identifies region and bubble area represents distinct orders.")),
        ("Pricing and product mix",
         ("regression","Discount and margin","The line summarizes an OLS fit on a seeded sample. The 95% band estimates the mean response. The relationship is observational."),
         ("bar_drilldown","Regional breakdown","Aligned bars support category comparisons. Selecting one category reveals sub-categories and stacking emphasizes totals."))]
    context = [
        (f"Annual profit rose from USD {ref[3].iloc[0,1]:,.2f} in 2011 to USD {ref[3].iloc[-1,1]:,.2f} in 2014. "
         "The monthly view shows the fluctuations behind that increase. To examine where sales were "
         "concentrated, the analyst can narrow the map to a market and a date range."),
        (f"The Pearson correlation between discount and line margin is {df.discount.corr(df.profit_margin_pct):.2f}. "
         f"The correlation with profit in dollars is weaker at {ref[7].iloc[0,0]:.2f}. "
         "A large order can still contribute substantial profit at a small percentage margin."),
        (f"In the EU market in 2013–2014, {ref[2].iloc[0,0]} led sales with USD {ref[2].iloc[0,1]:,.2f}. "
         "The hierarchy lets the analyst inspect product mix within a region. The year slider shows whether "
         "a country’s movement in revenue coincides with a change in profit."),
        (f"The {ref[4].iloc[0,0]} sub-category recorded a loss of USD {abs(ref[4].iloc[0,1]):,.2f}. "
         "The fitted line summarizes the overall association between discount and margin. Drilling into "
         "Furniture lets an analyst examine how much of the loss comes from a particular region."),
    ]
    for j, (title, first, second) in enumerate(pairs):
        b.page(title)
        prefix = "Task C — " if j == 0 else ""
        b.heading(f"4.{j+3} {prefix}{title}")
        b.body(context[j])
        for stem, label, caption in (first, second):
            b.picture(stem, 248, f"{label}. {caption}")

    b.page("Dashboard, AI Charts and Exports")
    b.heading("4.7 Dashboard Interaction, AI Charts and Exports")
    b.body("The five workspace views separate summary metrics, chart exploration, natural language queries, "
           "monitoring and data quality. Date, geographic, product and customer filters determine the analytical "
           "slice. The quality view describes the complete input, which lets users check the source independently.")
    b.picture("overview", 286, "Meridian sales overview. The selected date range governs the revenue trend, "
              "category breakdown and summary measures.")
    b.heading("4.8 Chart Selection and Export Verification")
    b.body("The application suggests a bar chart for categorical comparisons, a line for dates and a scatter "
           "plot for numeric pairs. Wide results can remain in a table. Plotly provides interactive labels and "
           "zoom controls [7]. The analyst can override the suggested display before exporting.")
    b.body("A browser check asked for 2014 profit by category. All three values matched an independent "
           "calculation to the cent. The generated column label was <i>total_profit</i>, although the question "
           "requested <i>profit</i>. We therefore checked the field meaning as well as the amounts.")
    by_year = df[df.order_year == 2014].groupby("product_category", observed=True).profit.sum().sort_values()
    b.table([["Product category", "2014 profit (USD)"]] +
            [[name, f"{amount:,.2f}"] for name, amount in by_year.items()], [260, 226],
            "Independent check of the three values displayed in the 2014 bar chart.", 10, 3)
    b.body("The downloaded PDF and Word reports included the model, year, product categories and chart. "
           "PNG and SVG files opened successfully.")

    b.page("Task D — Advanced Features")
    b.heading("4.9 Task D — Anomaly Detection and Tool-Assisted Analysis")
    b.heading("4.9.1 Detecting Unusual Order Lines")
    det = detect_anomalies(df)
    b.body("The Isolation Forest uses 150 trees and six standardized measures covering sales, profit, discount, "
           "quantity, shipping cost and margin [8]. A change of filters changes the comparison set. A high "
           "severity score within one selection may be ordinary within another.")
    b.table([["Detector", "Setting", "Flagged lines", "Share"]] + [
        [name, setting, f"{r.anomaly_count:,}", f"{r.anomaly_pct:.2f}%"] for name, setting, r in [
            ("Isolation Forest", "2% contamination", det), ("Z-score", "3 standard deviations", detect_anomalies(df, "zscore")),
            ("IQR", "2 × interquartile range", detect_anomalies(df, "iqr"))]], [130, 158, 108, 90],
            "Detection methods applied to the full dataset.")
    b.body("The monitoring view uses a wider IQR fence than the 1.5 × IQR preprocessing flag. The two counts "
           "serve different purposes. The first helps an analyst prioritize a smaller set for investigation, "
           "while the second records potentially unusual values during cleaning.")
    b.table([["Order code", "Category", "Sales (USD)", "Profit (USD)", "Discount"]] + [
        [r.order_id, r.product_category, f"{r.sales:,.2f}", f"{r.profit:,.2f}", f"{r.discount:.0%}"]
        for r in det.anomalies_df.head(4).itertuples()], [86, 135, 93, 95, 77],
        "Four highest-ranked Isolation Forest lines in the unfiltered dataset.")
    b.body("The live explanation identified both requested order codes. The first transaction combined high "
           "sales with positive profit, while the second recorded a loss. An analyst could check quantity "
           "pricing on the first invoice and discount authorization on the second. The anomalies alone do "
           "not establish a cause.")
    b.heading("4.9.2 Multi-Step Agent")
    b.body("The agent follows a bounded ReAct loop [9]. Its four tools inspect the schema, run a restricted "
           "calculation, detect anomalies and configure a visualization. Each tool returns an observation. "
           "The interface records the action, input, observation and elapsed time for inspection.")
    b.example("Calculate total profit by category. Return product_category and profit. Use visualize_result "
              "for a bar chart and name the least profitable category.",
              "query_data        Aggregate profit by product category\n"
              "visualize_result  Draw a bar chart for the three totals\n"
              f"final_answer      {ref[8].iloc[0,0]} earned the least profit (USD {ref[8].iloc[0,1]:,.2f}).")
    b.body("All three totals matched Table 2. The agent rejects incomplete instructions and flags attempts "
           "to answer before retrieving data.")

    b.page("Discussion and Evaluation")
    b.heading("5. Discussion", True)
    b.heading("5.1 Verification Against the Capstone Requirements")
    b.body("We tested calculations, browser interactions and live inference separately. Controlled responses "
           "reproduce timeouts. Live tests used the full D1 import.")
    b.table([
        ["Area", "Evidence collected", "Status"],
        ["A. Data layer", f"{len(df):,} lines, 22 fields and a maximum filtered query time of {perf['duck_max']:.2f} ms.", "Verified"],
        ["B. Model", result_line + " Q10 used the answer to Q9.", "Tested" if live else "Pending"],
        ["C. Dashboard", "Eight chart families, filters, chart overrides and PDF, Word, SVG and PNG exports.", "Verified locally"],
        ["D. Extensions", "Anomaly explanations and an agent-generated chart checked against source values.", "Verified locally"],
        ["Hosting", "Password-protected Gunicorn entry point and deployment settings prepared. " +
         ("The current address is available only on the local computer." if local else "Verify assessor access before submission."),
         "Local only" if local else "Review access"]],
        [98, 288, 100], "Evidence and outstanding work for the capstone deliverables.")
    b.body("The local run passed 63 Python tests, six browser tests and eight live workflow checks. "
           "Browser tests included a 1,280-pixel desktop and a 390-pixel phone layout. "
           f"The recorded {'local ' if local else ''}demo address is <font name='Courier' size='9'>{escape(info['demo_url'])}</font>.")
    b.heading("5.2 Challenges and Iterative Fixes")
    b.table([
        ["Observed problem", "Change and verification"],
        ["An extra index caused two correct rankings to fail column checks.",
         "Drop unnamed integer row numbers after sorting. Retain named group labels and rerun the unchanged scoring rules."],
        ["Some answers introduced unsupported percentages.",
         "Limit the formatting prompt to supplied figures. Recheck the narrative against the computed table."],
        ["The briefing confused the average line margin with aggregate margin.",
         "Calculate total profit divided by total sales before prompting. The overview now agrees with the dashboard."],
        ["A truncated explanation raised a server error.",
         "Return a recoverable warning, shorten each requested explanation and test incomplete responses."]],
        [191, 295], "Problems found during the live evaluation and the corresponding changes.", padding=3)
    b.heading("5.3 Limitations")
    b.body("The benchmark uses ten known questions and one dataset. Familiar phrases can perform better than "
           "new formulations. Provider limits can delay a response, and a server restart clears conversation "
           "history. The lack of labeled fraud outcomes also prevents us from estimating detector precision. "
           "Human review remains essential before changing a pricing policy.")

    b.page("Conclusion, Future Work and References")
    b.heading("6. Conclusion", True)
    b.body(f"Furniture produced USD {cats.loc['Furniture', 'sales']:,.2f} in sales but had the lowest profit "
           f"among the three categories. {ref[9].iloc[0,0]} recorded a loss of USD {abs(ref[9].iloc[0,1]):,.2f} "
           "on Furniture. The first investigation should compare discounted lines with similar orders at lower "
           "discounts, while controlling for freight and product mix. The observed association cannot establish "
           "how much of the loss a discount policy caused.")
    b.body("The measured data layer met its latency target. The live workflow connected questions to "
           "executable calculations, captions and exportable evidence. The separate browser example also "
           "showed why an analyst should inspect column labels and supporting values before reusing a result.")
    b.heading("Future Work")
    b.bullet("Execution isolation", "Run generated code in disposable containers with no network access and "
             "explicit memory and file limits to reduce the permissions available to a worker.")
    b.bullet("Large datasets", "Prepare CSV input in batches and measure peak memory on a million-row file "
             "to determine how much memory the initial pandas step requires.")
    b.bullet("Anomaly validation", "Collect analyst decisions on flagged lines and compare precision and "
             "coverage at several contamination settings.")
    b.bullet("Model evaluation", "Reserve unseen prompts, vary their wording and check narrative claims as "
             "well as row accuracy, ranking and formatting.")
    b.heading("AI Assistance Disclosure")
    b.body("The team used OpenAI Codex for code review, implementation, debugging, interface changes, "
           "automated testing, benchmark design and report preparation. Each member is responsible for "
           "reviewing the evidence and explaining the submitted code.")
    b.heading("References", True)
    for i, (title, url) in enumerate([
        ("Daffodil International University, <i>CSE638 Deep Learning Capstone Project Assignment</i>, sections 3–8.", ""),
        ("Global Superstore, <i>Global_Superstore2.csv</i>, public dataset mirror.",
         "https://github.com/sa-diq/Global_superstore_analytics/blob/main/Global_Superstore2.csv"),
        ("NeuralForge, <i>Meridian Data Analytics Platform</i>, source code and evaluation, 2026.", info["repository"]),
        ("Groq, <i>Reasoning Models and Rate Limits.</i>", "https://console.groq.com/docs/rate-limits"),
        ("DuckDB, <i>Python Client Overview.</i>", "https://duckdb.org/docs/stable/clients/python/overview"),
        ("Apache Arrow, <i>Python Documentation.</i>", "https://arrow.apache.org/docs/python/"),
        ("Plotly, <i>Python Graphing Library.</i>", "https://plotly.com/python/"),
        ("Scikit-learn, <i>IsolationForest.</i>", "https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html"),
        ("S. Yao et al., “ReAct: Synergizing Reasoning and Acting in Language Models,” <i>ICLR</i>, 2023.",
         "https://arxiv.org/abs/2210.03629"),
    ], 1):
        b.reference(i, title, url)
    b.save()
    print("Report pages", b.number, "Live results", bool(live))
    if not report_only:
        from docs.presentation import presentation
        presentation(HERE, info, df, perf, live, det)
        print("Scope pages", scope.number)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-only", action="store_true", help="Leave the presentation and scope PDFs unchanged.")
    args = parser.parse_args()
    backend = build_data_backend()
    try:
        build(backend, args.report_only)
    finally:
        backend.close()
