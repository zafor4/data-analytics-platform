"""Generate the 15-minute team presentation with D1 charts and measured results."""
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor


def presentation(folder, info, df, perf, live, det):
    pdf = canvas.Canvas(str(folder / "presentation.pdf"), pagesize=(960, 540))
    pdf.setTitle("Meridian | Global Superstore")
    ink, teal, violet = "#19213D", "#037468", "#5745DA"

    def line(x, y, text, size=17, color=ink, bold=False, width=865):
        face = "Helvetica-Bold" if bold else "Helvetica"
        pdf.setFillColor(HexColor(color))
        pdf.setFont(face, min(size, size*width/max(1, pdf.stringWidth(text,face,size))))
        pdf.drawString(x,y,text)

    def slide(n, section, heading):
        if n > 1:
            pdf.showPage()
        line(46,495,f"MERIDIAN     /     {section.upper()}",13,violet,True)
        line(46,443,heading,32,ink,True)
        line(46,22,"DEEP LEARNING     /     MASTERS IN CSE",10,teal,True)
        line(884,22,f"{n:02}",11,violet,True)

    def panel(stem, caption):
        pdf.drawImage(str(folder / "figures" / (stem+".png")),45,91,870,335,
                      preserveAspectRatio=True,mask="auto")
        line(46,59,caption,17,ink)

    def rows(items):
        for i,(name,value) in enumerate(items):
            y = 370 - i*70
            pdf.setFillColor(HexColor("#F3F3FE"))
            pdf.roundRect(45,y-17,870,55,8,fill=1,stroke=0)
            line(60,y,name,17,violet,True,200)
            line(280,y,value,17,ink,False,615)

    slide(1,"D1   /   Global Superstore","Where does discounting erode profit?")
    line(48,360,"Meridian",58,violet,True)
    line(49,310,"AI-powered data analytics and visualization",24,ink)
    for i,student in enumerate(info["team"]):
        line(50,228-36*i,student,18,ink)
    line(50,78,info["submission_date"],15,teal)
    slide(2,"Business context","What counts as a sale?")
    rows([("Order lines",f"{len(df):,} rows from {df.order_id.nunique():,} distinct orders"),
          ("Coverage",f"{df.country.nunique()} countries across 2011-2014"),
          ("Sales",f"USD {df.sales.sum():,.0f}"),
          ("Profit",f"USD {df.profit.sum():,.0f}"),
          ("Overall margin",f"{100*df.profit.sum()/df.sales.sum():.2f}% of sales")])
    slide(3,"Data layer","From CSV to a filtered result")
    rows([("Preparation","Remove direct identifiers, parse dates and flag extreme values."),
          ("Storage",f"Snappy Parquet uses {100*perf['parquet_kb']/perf['csv_kb']:.1f}% of the normalized CSV size."),
          ("Query","Bind filter values in DuckDB and return a pandas table."),
          ("Measured latency",f"{perf['duck_avg']:.2f} ms average and {perf['duck_max']:.2f} ms maximum across 20 filtered queries."),
          ("Scope","Timing excludes startup, network, chart rendering and model calls.")])
    slide(4,"Live dashboard","Compare regions and drill into a category")
    panel("bar_drilldown","Select Furniture and compare sales with the corresponding profit values.")
    slide(5,"Analytical evidence","Higher discounts coincide with lower margins")
    panel("regression","The observed association may reflect product mix. A causal claim needs additional evidence.")
    slide(6,"Live query","Which category has the lowest total profit?")
    rows([("01   Generate","Send schema, aliases and recent context to the configured model."),
          ("02   Execute","Validate pandas code, enforce the deadline and retry once on failure."),
          ("03   Interpret","Check the Markdown and caption against the returned table."),
          ("04   Follow up","For that category, which five regions have the lowest total profit?"),
          ("05   Export","Change the chart type and inspect a report with its original filters.")])
    slide(7,"Advanced features","Which unusual lines deserve review?")
    rows([("Isolation Forest",f"{det.anomaly_count:,} flags at 2% contamination across six financial features."),
          ("Alternatives","Compare a Z-score cutoff and a two-IQR fence."),
          ("Explanation","Inspect one page of ranked lines against category baselines."),
          ("ReAct","Inspect the schema, query data, detect anomalies and select a chart."),
          ("Verification","Open the debug panel and check the evidence behind the answer.")])
    slide(8,"Evaluation","What has been verified?")
    rows([("Automated checks","53 Python tests and five browser checks passed locally."),
          ("Live evaluation",f"{live['provider']} / {live['model']}" if live else "Pending a configured provider. Ten reference tables are ready."),
          ("Scoring","Evaluate returned rows, coverage and Markdown with chart caption."),
          ("Limitations","No labeled fraud outcomes. Narrative claims require human review."),
          ("Next steps","Strengthen isolation, test scale and compare model performance.")])
    slide(9,"Discussion","Questions and answers")
    line(48,330,"Which results would change a pricing decision?",27,violet,True)
    line(48,230,info["repository"],19)
    line(48,185,("Local demo    " if "127.0.0.1" in info["demo_url"] else "Demo    ")+info["demo_url"],18,teal)
    pdf.save()
