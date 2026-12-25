# Assignment evidence and presentation guide

[Report](capstone_report.pdf) · [Scope](scope.pdf) · [Presentation](presentation.pdf) · [Repository](https://github.com/zafor4/data-analytics-platform)

## Evidence by criterion

| Criterion | Evidence and verification | Status |
|---|---|---|
| A1 | [22-field schema](schema.json), raw and cleaned profiles in Data quality | Verified on D1 |
| A2 | `src/data/query_engine.py` and five examples in `tests/test_data_layer.py` | Verified |
| A3 | Date normalization, deduplication, imputation, IQR flags and full-data quality card | Verified |
| A4 | [20 runs](performance.json) on the real 51,290 lines and a forced lazy-view test | Passed locally |
| B1 | Ten phrase checks and real market vs region test. Report page 6 shows the mappings | Verified |
| B2 | Generation, allowlist, separate process, timeout, retry and Markdown. Code in `src/llm/` | Automated tests passed. Live demonstration pending |
| B3 | Overview, comparison and anomaly tables in `src/llm/insights.py` | Model narratives pending |
| B4 | Five-turn deque and reset. Benchmark questions 9 and 10 share a session | Live follow-up pending |
| B5 | Empty, truncated, malformed and timeout responses tested. Report page 7 contains ten independent references | Live ratings pending |
| C1 | Overview, Explore, Ask data, Monitoring, Data quality. Browser checks cover 1280px and phone widths | Verified locally |
| C2 | [Eight actual panels](figures/) reproduced in report pages 8–11 | Verified |
| C3 | Auto-chart and override tests, model caption contract | Live caption quality pending |
| C4 | PDF, DOCX, PNG, SVG integration tests and historical filter check | Verified locally |
| D3 | Isolation Forest, Z-score and IQR. Select any severity page for an explanation | Live explanation pending |
| D4 | Four tools and collapsible debug trace. Scripted agent tests run in isolation | Live tool selection pending |
| M1–M6 | Scope, schema, report draft, presentation and deployment entry point | Team to confirm registration, dataset approval, hosted URL, live evaluation, review and submission |

## Fifteen-minute walkthrough

| Time | Demonstration |
|---|---|
| 0–2 min | Show the business problem and D1 source. Explain why an order may appear in more than one category. |
| 2–4 min | Open Data quality, inspect a field and show one timed aggregation. Explain what the benchmark excludes. |
| 4–6 min | Filter by region, compare sales and profit, inspect the map and drill into Furniture. Reset filters. |
| 6–9 min | Ask “Which product category has the lowest total profit?” Then ask “For that category, show the five regions with the lowest total profit.” Compare with the reference in the report. Show the generated code, timing and caption. |
| 9–11 min | Switch the chart type, export the answer and inspect its metadata. Generate a trend briefing and verify one value against the supporting table. |
| 11–13 min | Compare IQR with Isolation Forest. Explain a page of flags. Ask the agent to inspect Furniture and chart sub-category profitability. Open the tool trace. |
| 13–15 min | Present the live benchmark results, limitations and next steps. Every member should explain their own implementation decisions. |

## Five-minute Q&A preparation

- **Why DuckDB?** Parameter binding, typed Arrow input and a lazy path for larger files. Pandas completed the comparison faster on this dataset. The two timing paths include different sorting and formatting work.
- **Why does the margin differ across views?** Aggregate margin weights by revenue. A line-level distribution weights each line equally.
- **Does a flag indicate fraud?** The classifier ranks unusual lines. Compare with category baselines, freight and discounts before drawing conclusions.
- **What reaches a provider?** Schema samples, recent context, prompt text and limited result previews. The host executes generated code in a time-limited process. Explain the allowlist and why process separation alone does not guarantee isolation.
- **How is accuracy assessed?** Inspect the ten reference tables and independently check the model's numerical claims, ranking order and business interpretation. Precision and coverage score matching rows.

## Submission checks

1. Confirm the three students, approvals and date. All team members should review the AI-assistance disclosure and understand the code they submit.
2. Configure the chosen model outside version control. Run the live benchmark and keep its full responses private for review. Never substitute test doubles in the demonstration.
3. Deploy the reviewed commit to an authorized host, test the actual URL from another browser, and update `docs/submission.json`.
4. Rebuild the report and presentation with `python docs/build_report.py`. Check the PDF, the hosted demo and the repository from the assessor's perspective before submitting.
