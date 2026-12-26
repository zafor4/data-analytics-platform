"""Build the one-page scope and section 6 report from local D1 evidence."""
import json
import sys
from statistics import median
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from benchmarks.llm_benchmark import QUESTIONS, RESULT_FILE, references
from src.advanced.anomaly import detect_anomalies
from src.config import RAW_CSV_PATH
from src.data.loader import build_data_backend
from src.llm.prompts import identify_referenced_columns

INK, MUTED, ACCENT, WASH, TEAL = "#19213D", "#4E6078", "#5745DA", "#F2F3FC", "#037468"
W, H = A4
WIDTH = W - 88


class Book:
    """A4 layout with fixed section breaks and overflow guards."""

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

    def table(self, rows, widths, size=9, height=22):
        assert sum(widths) <= WIDTH+1
        for i, row in enumerate(rows):
            self.y -= height
            assert self.y > 44, (self.number, row)
            self.pdf.setFillColor(HexColor(INK if not i else WASH if i%2 else "#FAFBFE"))
            self.pdf.rect(44, self.y, sum(widths), height, stroke=0, fill=1)
            x = 44
            for width, value in zip(widths, row):
                face = "Helvetica-Bold" if not i else "Helvetica"
                value = str(value)
                length = self.pdf.stringWidth(value, face, size)
                fit = min(size, size*(width-12)/max(1,length))
                assert fit >= 6.8, (self.number, value, fit)
                self.text(x+6, self.y+(height-size)/2+1, value, fit, "#FFFFFF" if not i else INK, face)
                x += width
        self.y -= 15

    def picture(self, stem, height):
        self.y -= height
        assert self.y >= 43
        self.pdf.drawImage(str(HERE / "figures" / (stem + ".png")), 44, self.y, WIDTH,
                           height, preserveAspectRatio=True, anchor="c", mask="auto")
        self.y -= 8

    def save(self):
        assert self.number <= 20
        self.pdf.save()


def build(be):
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
    pending = local or not all([live, info["team"], info["submission_date"], info["demo_url"]])
    ref = references(df)
    sales, profit = df.sales.sum(), df.profit.sum()
    base = (f"Global Superstore contains {len(df):,} order lines from {df.order_id.nunique():,} orders "
            f"in {df.country.nunique()} countries over 2011-2014. Sales total USD {sales:,.0f}, "
            f"with USD {profit:,.0f} in profit and an overall margin of {100*profit/sales:.2f}%.")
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

    b = Book("capstone_report.pdf", "Capstone report draft" if pending else "Capstone report")
    b.page("01   /   AI-powered analytics and visualization", "Meridian   /   Commerce analytics")
    b.body("D1    GLOBAL E-COMMERCE SALES     /     2011-2014", 12, ACCENT, "Helvetica-Bold")
    b.picture("overview", 341)
    b.head("Deep Learning   /   Masters in CSE")
    for member in info["team"] or [team]:
        b.body(member, 11, INK, gap=4)
    b.body("Repository   " + info["repository"])
    b.body(("Local demo   " if local else "Deployed demo   ") + (info["demo_url"] or "Pending a verified deployment URL"))
    b.body("Submission date   " + (info["submission_date"] or "Pending team confirmation"))
    if pending:
        b.body("Working draft. " + ("Hosted access remains to be verified. " if local else "") +
               ("Live evaluation is complete." if live else "Live evaluation remains outstanding."), 10, TEAL)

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
    b.page("02   /   Abstract     +     03   /   Introduction", "Revenue, margin and discount exposure")
    b.head("Abstract")
    b.body("Meridian connects a retail dataset to a natural-language query engine and interactive dashboard. "
           "DuckDB filters the data, pandas computes results and a model supplies explanations. "
           f"The selected model is {model}. {result_line} Across {perf['iterations']} filtered aggregations, the slowest query "
           f"took {perf['duck_max']:.2f} ms. Discount and line margin have a Pearson correlation of "
           f"{df.discount.corr(df.profit_margin_pct):.2f}. This association motivates a closer look at product mix. "
           "Isolation Forest and a four-tool agent support that investigation.")
    b.head("Business question")
    b.body("A region can lead revenue while deep discounts erode its profit. A manager needs to move from a "
           "global total to the affected products and individual transactions, then retain the exact filters behind a finding.")
    b.body(base)
    b.head("Category economics")
    cats = df.groupby("product_category", observed=True)[["sales","profit"]].sum().sort_values("sales",ascending=False)
    b.table([["Category","Sales (USD)","Profit (USD)","Margin"]] +
            [[k,f"{r.sales:,.0f}",f"{r.profit:,.0f}",f"{100*r.profit/r.sales:.2f}%"] for k,r in cats.iterrows()],
            [155,125,120,107])
    weak = (cats.profit/cats.sales).idxmin()
    b.body(f"{weak} has the lowest aggregate margin. Review that category by sub-category and discount band before "
           "changing policy. A large sale can hide a loss when the discount is unusually deep.")
    b.head("Counting rule")
    b.body("Each line belongs to one product category. Orders can contain several categories. "
           "Distinct order counts by category can therefore sum to more than the global count. "
           "Aggregate margin uses total profit divided by total sales. A mean of line margins weights each line equally.")

    b.page("04   /   System architecture", "From source records to a decision")
    nodes = [
        ("01   Source", "Superstore CSV  /  restricted columns and replacement IDs"),
        ("02   Preparation", "Profile, clean, derive features and cache Snappy Parquet"),
        ("03   Query", "PyArrow and DuckDB  /  filtered DataFrame and schema"),
        ("04   Analysis", "Direct summaries, anomaly detectors or model-generated code"),
        ("05   Execution", "AST checks and child process  /  result and model interpretation"),
        ("06   Delivery", "Flask JSON  /  React and Plotly  /  PDF, DOCX, PNG and SVG")]
    for i,(key,detail) in enumerate(nodes):
        y = b.y - 38
        b.pdf.setFillColor(HexColor(WASH))
        b.pdf.roundRect(44,y,WIDTH,38,6,stroke=0,fill=1)
        b.text(55,y+15,key,10,ACCENT,"Helvetica-Bold")
        b.text(165,y+15,detail,9.8)
        if i != len(nodes)-1:
            b.pdf.setStrokeColor(HexColor(ACCENT))
            b.pdf.lines([(101,y,101,y-13),(97,y-9,101,y-13),(105,y-9,101,y-13)])
        b.y -= 52
    b.head("Why Flask and React")
    b.body("Flask exposes the same Python data and visualization functions through small HTTP endpoints. React keeps "
           "the controls responsive while requests run. A compiled Vite bundle lets a single server serve both the "
           "interface and API. The alternative Streamlit entry point reuses the Python modules.")
    b.head("What crosses the model boundary")
    b.body("The model sees schema samples, the question and recent context. It receives a preview of computed rows "
           "for interpretation. The ordinary dashboard, chart controls and overview export work without a model. "
           "Analysis runs on a filtered slice. Profiling describes the full input.")
    b.head("Request lifecycle")
    b.body("GET /api/bootstrap supplies dimensions and quality statistics. POST /api/overview applies filters. "
           "POST /api/assistant/query selects the pipeline or agent. The report request carries the original filters, "
           "model label and chart for that answer.")

    b.page("05   /   Task A", "Data preparation and storage trade-offs")
    b.head("From input to analytical table")
    b.body("The importer retains approved fields, omits names and postal codes, and replaces order and customer IDs "
           "with grouping codes. Repeated IDs stay linked within the import. This reduces direct identification risk. "
           "Transaction combinations may still be distinctive.")
    for step in be.clean_quality.cleaning_steps_applied:
        b.body(step.replace("`",""),9.5,gap=6)
    b.head("Measured storage and performance")
    b.table([["Representation","Disk (KiB)","Read (ms)","Memory (MiB)"],
             ["Normalized CSV",f"{perf['csv_kb']:,.1f}",f"{perf['csv_ms']:.2f}",f"{perf['raw_mb']:.2f}"],
             ["Parquet to pandas",f"{perf['parquet_kb']:,.1f}",f"{perf['parquet_ms']:.2f}",f"{perf['clean_mb']:.2f}"],
             ["Arrow buffer","-","-",f"{perf['arrow_mb']:.2f}"]],[166,107,104,130])
    b.body("The benchmark filters the full table to 2012-2014, Consumer or Corporate segments and discounts up to "
           "35%. It groups by region and category and returns count, sum, mean, min and max sales.")
    b.body(f"In {perf['iterations']} repetitions DuckDB averaged {perf['duck_avg']:.2f} ms and peaked at "
           f"{perf['duck_max']:.2f} ms against a 500 ms target. The pandas comparison averaged {perf['pandas_avg']:.2f} ms. "
           "It omits SQL sorting and rounding. The storage advantage is clearer than the query speed advantage here.")
    b.body("Read times exclude cleaning. Memory figures describe individual representations. Cold start also creates "
           "a pandas frame and profiles the data. Above one million rows DuckDB scans Parquet lazily, while preparation "
           "still uses pandas. Large imports would need a streaming preparation stage.")

    b.page("05   /   Task A", "Schema and data quality")
    b.body("The following profile describes the cleaned table. The companion schema.json includes samples, descriptions, "
           "ranges, logical types and null percentages for every field.")
    b.table([["Field","Type","Distinct","Nulls","IQR cells"]] + [
        [s.column,s.dtype,s.unique_count,s.missing_count,s.outlier_count_iqr] for s in be.clean_quality.column_stats
    ],[160,115,80,65,87],9,20)
    b.body(f"The raw table contained {be.raw_quality.total_missing_cells:,} empty cells and "
           f"{be.raw_quality.duplicate_rows:,} duplicate rows. The cleaned table has "
           f"{be.clean_quality.completeness_score_pct}% completeness. Financial IQR flags preserve "
           f"{int(df.is_outlier.sum()):,} unusual rows for inspection. A row can contribute multiple outlier cells.")
    b.body("A direct aggregation groups without filters. A filtered aggregation binds category and range values "
           "before grouping. Identifiers must match schema columns. A lock keeps each execution and fetch together "
           "when chart requests share a connection.")

    b.page("06   /   Task B", "How a question becomes a query")
    b.head("Provider and prompt design")
    b.body(f"We selected {model}. Groq provides hosted inference within a free quota and avoids a large "
           "local model download. The custom httpx client handles timeouts, truncation and bounded waits "
           "for rate limits. The trade-offs are provider latency and sending limited data previews off-device.")
    b.body("The prompt includes column types, representative values, business definitions and aliases. "
           "Exact schema names take precedence when market and region are both present. The question receives "
           "a deterministic column hint. These examples show the matcher output on the active schema.")
    prompts = ["Revenue by country", "Total earnings by region", "Monthly turnover", "Freight by shipping method",
               "Volume by segment", "Annual profit", "Discount by product category", "Margin by subcategory",
               "Delivery lead time by nation", "Sales in each market"]
    b.table([["Question phrase","Matched fields"]] + [
        [q,", ".join(identify_referenced_columns(q, be.schema))] for q in prompts
    ],[210,297],9,20)
    b.head("Code contract and execution")
    b.body("For the question 'Which region leads revenue?', a valid illustrative expression is")
    b.body("result = df.groupby('region', observed=True)['sales'].sum().nlargest(1).reset_index()",9,ACCENT,"Courier")
    b.body("The model must assign result. AST checks reject imports, forbidden names, private attributes and "
           "unapproved methods. The worker receives a separate table, restricted builtins, pandas and NumPy. "
           "A five-second deadline terminates the child. Approved library operations still run with host privileges.")
    b.body("One correction attempt receives the failed code and error. The formatting step sees a preview of up to "
           "25 rows and requests Markdown plus a one-sentence caption. The interface exposes generated code, "
           "timings, corrections and truncation warnings.")

    b.page("06   /   Task B", "Ten-question evaluation")
    b.body("Each row has an independently computed pandas target. Accuracy measures the percentage of returned rows "
           "matching the target. Completeness measures the percentage of target rows recovered. Values tolerate "
           "0.01 absolute error. Each expected row can only match once.")
    scores = [["ID","Question focus","First reference row","Accuracy","Coverage","Format"]]
    topics = ["Revenue leader","Category sales","EU top five","Annual profit","Bottom five","Mean freight",
              "Segment units","Discount vs profit","Weakest category","Follow-up regions"]
    for i, target in enumerate(ref):
        first = target.iloc[0]
        answer = (str(target.iat[0,0])+"  /  " if len(first)>1 else "") + f"{first.iloc[-1]:,.2f}"
        grade = live["questions"][i] if live else None
        scores.append([i+1,topics[i],answer] + ([str(grade["accuracy"])+"%",str(grade["completeness"])+"%",
                       "Yes" if grade["format"] else "No"] if grade else ["Pending"]*3))
    b.table(scores,[26,113,173,66,69,60],8.7,22)
    b.body("Format requires an untruncated Markdown answer and model caption. Row scoring does not validate "
           "narrative reasoning or sort order. Review the retained answers against the source tables. " +
           ("Live responses were collected with " + model + "." if live else
            "No live provider was configured for this draft. Reference values are computed independently of inference."),10)
    b.head("Questions used for evaluation")
    for i,q in enumerate(QUESTIONS):
        b.body(f"{i+1}.  {q}",9.3,gap=5)
    b.body("Each prompt specifies output column names. Only Q10 keeps previous context. Its reference filters "
           "to the category identified in Q9. A deque retains five exchanges and session reset empties it.",9.5)
    if live:
        b.body(f"{result_line} Median time was {median(latency):.1f} s, ranging from {min(latency):.2f} "
               f"to {max(latency):.2f} s including provider waits. Questions requiring code correction: {retries}.",10,INK)

    pairs = [
        ("When and where revenue accumulates",
         ("dual_axis","Monthly sales and margin","Bars use USD and the line uses a separate percentage scale. Compare seasonal peaks without equating the two axes."),
         ("choropleth","Country distribution","Country shading encodes total sales. Switch to profit to investigate whether high revenue also brings high returns.")),
        ("Relationships and variation",
         ("heatmap","Correlation matrix","A fixed scale from -1 to 1 shows direction and strength. Discount and line margin have a strong negative association."),
         ("distribution","Margin distribution","Violin widths show density. The central 98% view keeps the bulk visible. Monitoring retains extreme losses.")),
        ("Hierarchy and movement",
         ("hierarchy","Regional hierarchy","Sector size encodes sales. The color scale reveals clusters of loss inside high-revenue groups. Select a branch to zoom."),
         ("animated","Annual country performance","The slider fixes the axes across years. Color identifies region and bubble area represents distinct orders.")),
        ("Pricing and product mix",
         ("regression","Discount and margin","The line summarizes an OLS fit on a seeded sample. The 95% band estimates the mean response. The relationship is observational."),
         ("bar_drilldown","Regional breakdown","Aligned bars support category comparisons. Selecting one category reveals sub-categories and stacking emphasizes totals."))]
    for j,(title,first,second) in enumerate(pairs):
        b.page("07   /   Task C",title)
        for n,(stem,label,caption) in enumerate([first,second]):
            b.picture(stem,252)
            b.body(f"Figure {2*j+n+1}    {label}",11,ACCENT,"Helvetica-Bold",4)
            b.body(caption,10,gap=14)

    b.page("08   /   Task D", "Moving from an outlier to a question")
    det = detect_anomalies(df)
    b.head("D3   /   Order-line anomaly detection")
    b.body("Isolation Forest uses 150 trees and six standardized features covering sales, profit, discount, quantity, "
           "shipping cost and margin. Each filter change recomputes the baseline. Severity rescales scores within "
           "that slice. Comparisons of scores across slices are unreliable.")
    b.table([["Detector","Setting","Flagged lines","Share"]] + [
        [name,setting,f"{r.anomaly_count:,}",f"{r.anomaly_pct:.2f}%"] for name,setting,r in [
            ("Isolation Forest","2% contamination",det),("Z-score","3 standard deviations",detect_anomalies(df,"zscore")),
            ("IQR","2 times IQR",detect_anomalies(df,"iqr"))]],[136,163,115,93])
    b.body("Preprocessing uses a separate 1.5 times IQR flag. Monitoring uses a wider fence. Business driver labels "
           "are rule-based hypotheses. A user can request an explanation of each page against category baselines.")
    b.head("Highest-scoring lines in the full dataset")
    b.table([["Order code","Category","Sales","Profit","Discount"]] + [
        [r.order_id,r.product_category,f"{r.sales:,.2f}",f"{r.profit:,.2f}",f"{r.discount:.0%}"]
        for r in det.anomalies_df.head(4).itertuples()],[105,134,94,90,84])
    b.head("D4   /   Tool-assisted analysis")
    b.body("A bounded ReAct loop selects inspect_schema, query_data, detect_anomalies or visualize_result. "
           "Each step feeds a tool observation into the next model call. The debug panel records tool inputs, "
           "observations and elapsed time. The final answer should cite only observed values.")
    b.body("During the D1 live check, the agent called query_data and visualize_result, then named Furniture "
           f"as the lowest-profit category at USD {ref[8].iloc[0,1]:,.2f}. All three category totals matched. "
           "A separate explanation included both requested order codes. Proposed causes still require investigation.")
    b.body("Automatic chart choice favors lines for dates, bars for categories, scatter for numeric pairs and tables for "
           "wide results. The user can override it and export an answer with its original filters and chart.")

    b.page("09   /   Evaluation     +     10   /   Future work", "Evidence and remaining uncertainty")
    b.head("Verified locally")
    b.body("The local run passed 63 Python tests, six browser tests and eight live workflow checks. The tests cover "
           "timeouts, correction, provider protocols, exports and both advanced features. Browser tests exercise "
           "navigation, charts, filters, the anomaly ledger, failed questions and report metadata. " + result_line)
    b.body("The first live run exposed two spurious index columns and unsupported percentage claims. We removed "
           "unnamed row numbers, kept grouping labels, restricted the formatting prompt and reran all ten questions "
           "with the same scoring rules. On a separate 2014 question the three profits matched, but the model "
           "named the column total_profit instead of profit. Check labels before reusing a table.")
    b.head("Limits on interpretation")
    b.body("A 2% contamination setting influences the flagged count. Without labeled fraud cases it cannot establish "
           "precision. Discount and profit share a financial relationship. Promotions may target particular countries or products. "
           "Comparisons should control for those differences before recommending a discount ceiling.")
    b.body("The current deployment uses process-local conversation memory. Restarting a server clears model context. "
           "The chart renderer may simplify a figure when Kaleido is unavailable. The geography panel can require "
           "map geometry from Plotly. Model cost, latency and phrasing sensitivity depend on the configured endpoint.")
    b.head("Four improvements")
    for goal in [
        "Move inference execution into disposable, network-disabled containers with file and memory limits before expanding access.",
        "Stream CSV preparation in batches and measure peak memory on a million-row input to quantify the remaining pandas cost.",
        "Add reviewer labels for anomalies. Estimate precision at several contamination levels before selecting operational thresholds.",
        "Repeat the ten prompts across models and paraphrases. Pair row-level scores with a human review of unsupported claims."
    ]:
        b.body(goal,10.5,INK)
    b.head("AI assistance disclosure")
    b.body("OpenAI Codex assisted with code review, implementation, debugging, UI changes, automated testing, "
           "benchmark design and preparation of this report. Team members must review the generated material, verify the "
           "evidence and be able to explain the submitted code independently.")

    b.page("11   /   Conclusion     +     12   /   References", "What the evidence supports")
    b.body(base,12,INK)
    b.body(f"The lowest total profit belongs to {ref[8].iloc[0,0]}. In that category, "
           f"{ref[9].iloc[0,0]} has the lowest regional profit at USD {ref[9].iloc[0,1]:,.2f}. "
           "Start a review there by separating heavily discounted lines from low-discount lines and comparing freight costs.")
    b.body("The local data layer meets the measured latency target. The dashboard connects transaction-level evidence "
           "to visual analysis and downloadable reports. " + result_line + " The team must verify hosted access and "
           "demonstrate the system on fresh questions.")
    b.head("Sources and reproducibility")
    for label,url in [
        ("Course assignment, sections 3-8","Capstone_Project_Assignment_AI_Analytics.pdf"),
        ("Source dataset, public Global Superstore CSV mirror","https://github.com/sa-diq/Global_superstore_analytics/blob/main/Global_Superstore2.csv"),
        ("Project source and test suite",info["repository"]),
        ("Groq inference and service limits","https://console.groq.com/docs/reasoning  |  https://console.groq.com/docs/rate-limits"),
        ("Storage and SQL interfaces","https://duckdb.org/docs/stable/clients/python/overview  |  https://arrow.apache.org/docs/python/"),
        ("Interactive charts and statistical modeling","https://plotly.com/python/  |  https://www.statsmodels.org/"),
        ("Isolation Forest implementation","https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html"),
        ("ReAct, Yao et al., ICLR 2023","https://arxiv.org/abs/2210.03629"),
        ("Project measurements","docs/performance.json, docs/schema.json, benchmarks/llm_benchmark.py, frontend/capture-report.mjs")
    ]:
        b.body(label,10,INK,"Helvetica-Bold",2)
        b.body(url,9,TEAL,"Helvetica",10)
    b.save()
    from presentation import presentation
    presentation(HERE, info, df, perf, live, det)
    print("Report pages", b.number, "Scope pages", scope.number, "Live results", bool(live))


if __name__ == "__main__":
    backend = build_data_backend()
    try:
        build(backend)
    finally:
        backend.close()
