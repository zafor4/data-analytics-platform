# AI-Powered Data Analytics & Visualization Platform

**Course:** Deep Learning | Masters in CSE (Capstone Project)  
**Dataset:** Global E-Commerce Sales (**D1** — Kaggle Global Superstore, 51,290 order lines, 25,035 distinct orders, 147 countries)

**Stack:** Python 3.12 · **Flask + React 18 (Vite)** · DuckDB + PyArrow + Parquet · Custom `httpx` LLM Engine · Plotly.js · scikit-learn · ReportLab + python-docx

---

[Assignment checklist and demo plan](docs/assessment.md) · [Report draft](docs/capstone_report.pdf) · [Presentation](docs/presentation.pdf) · [Scope](docs/scope.pdf)

## Key Capabilities (Tasks A–D)

- **Task A — In-Memory Data Layer & Query Engine (`src/data/`):**
  - Snappy-compressed Parquet persistence loaded into an in-memory **DuckDB + PyArrow** engine (zero external DB server), with automatic lazy Parquet view switching above 1,000,000 rows.
  - Typed `@dataclass` / JSON schema extractor (`src/data/schema.py`) feeding Task B prompts.
  - Parameterized `QueryEngine` (`src/data/query_engine.py`) with **Direct Aggregation** (`count`, `sum`, `mean`, `min`, `max`) and **Filtered Query** modes logging elapsed query time.
  - Automated **Data Quality Profiler & Cleaner** (`src/data/profiler.py`) reporting missing %, duplicates, IQR outliers, and before/after quality metrics in the UI.
- **Task B — Custom LLM & Natural Language Query Engine (`src/llm/` — built 100% from scratch):**
  - Schema-aware prompt engineering with explicit domain **synonym mapping** (`src/llm/prompts.py`).
  - **3-Phase Text-to-Code Pipeline** (`src/llm/pipeline.py`): Code Generation → AST-Audited Sandboxed Execution (+ single automatic error-correction retry) → Markdown Analysis + 1-sentence Chart Caption.
  - Generated pandas code is checked against AST restrictions and run with limited builtins in a separate process with a five-second deadline.
  - **3 Curated Preset Insights** (`src/llm/insights.py`), **5-Turn Sliding-Window Memory** with Reset button (`src/llm/memory.py`), and response validation catching empty responses, `finish_reason=length` truncations, and timeouts (`src/llm/client.py`).
- **Task C — Custom Flask + React Dashboard, Auto-Viz & Export Suite (`server.py`, `frontend/`, `src/viz/`):**
  - **Meridian** provides Overview, Explore, Ask data, Monitoring and Data quality. Filters persist in the browser tab. Data quality always describes the full dataset.
  - **8 Distinct Interactive Plotly.js Charts**: Dual-Axis Time Series, Geographic Choropleth, Correlation/Pivot Heatmap, Violin/Box/Histogram Distribution, Sunburst/Sankey Hierarchy, Year-Animated Bubble Chart, OLS Regression Scatter with 95% CI, and Grouped/Stacked Drill-Down Bar Chart.
  - **AI Auto-Chart Selector** with instant user override (`auto`, `bar`, `line`, `scatter`, `table`) and 1-sentence LLM caption.
  - True one-click **PDF** (`reportlab`), **Word `.docx`** (`python-docx`), and individual chart **PNG/SVG** exports embedding dataset metadata, active filters, narrative, tables, and high-DPI chart images.
- **Task D — Advanced Features (`src/advanced/`):**
  - **D3 — Anomaly Detection Studio:** Isolation Forest (ML), Z-Score, and IQR detectors with interactive anomaly highlighting and LLM business explanations.
  - **D4 — Multi-Turn ReAct Reasoning Agent:** Custom `Thought -> Action -> Observation` loop with 4 tools (`inspect_schema`, `query_data`, `detect_anomalies`, `visualize_result`) and a collapsible Reasoning Chain Debug Panel.

---

## Quickstart Setup

### 1. Create a Python 3.12 environment and install pinned dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Your LLM Provider
Copy `.env.example` to `.env` and set your preferred provider (`openai`, `anthropic`, `openai_compatible`, or local `ollama`):
```bash
cp -n .env.example .env
```
For [Groq's Free plan](https://console.groq.com/docs/rate-limits), create a key at [Groq Console](https://console.groq.com/keys). Set `LLM_PROVIDER=openai_compatible` in `.env`, keep the Groq endpoint and `openai/gpt-oss-120b` model from the example, and paste your private key after `OPENAI_COMPAT_API_KEY=`. Restart Flask after saving changes. Keep the key out of Git and screenshots.

Open **Model settings** and select **Test connection**. Leave the API key field blank to use the server key. You can also switch providers here for the current session. The command-line benchmark reads the server settings from the environment.

### 3. Choose a dataset

Starting the server without a CSV creates **Sample sales**, a deterministic 15,000-row dataset covering 2020–2024. To use the 2011–2014 Superstore data instead, run one of the commands below and restart Flask. The loader checks the CSV content before reusing Parquet. Keep the generated .source file next to the CSV so the app can identify its origin.
The assessment uses [Global Superstore D1](https://github.com/sa-diq/Global_superstore_analytics/blob/main/Global_Superstore2.csv). The importer omits customer names and postal codes, replaces source customer and order IDs with grouping codes, and removes the temporary download. The resulting table has 17 input fields and 22 cleaned fields. Run this before starting the demo.
```bash
python data/prepare_dataset.py --download-real
```
Or import a locally downloaded Kaggle CSV (`Global_Superstore2.csv`):
```bash
python data/prepare_dataset.py --input path/to/Global_Superstore2.csv --force
```

### 4. Single Run Command (Flask + Compiled React Web App)
```bash
python server.py
```
Then open **http://127.0.0.1:5000** in your browser.

*(Optional: to rebuild the React frontend after editing `frontend/src/`, run `cd frontend && npm ci && npm run build`.)*

---

## Verification, Tests & Benchmarks

```bash
# Run full unit & security sandbox test suite (Tasks A, B, C, D)
python -m pytest -v

# Run Task A4 performance & memory benchmark (<500ms SLA proof)
python benchmarks/perf_benchmark.py

# Run Task B5 / Milestone M3 10-question live LLM evaluation
python benchmarks/llm_benchmark.py

# Run live preset, anomaly, chart, reset and agent checks
python benchmarks/live_features.py
```

---

### Browser testing

Install Google Chrome. From the project root with the Python environment active, start the server in one terminal.

```bash
python server.py
```

In a second terminal, build and run the Playwright checks against that server.

```bash
cd frontend
npm ci
npm run build
DASHBOARD_URL=http://127.0.0.1:5000 npx playwright test
```

The browser checks cover the responsive layout, filters, charts, monitoring, downloads and a simulated assistant response. To verify a real Superstore file independently of the active dataset, run `python benchmarks/verify_superstore.py --input path/to/Global_Superstore2.csv` from the project root, or use `--download-real` for the public mirror.

### Understanding the metrics

Orders count unique order IDs within each group. An order with multiple categories can contribute to several groups. Overall margin divides total profit by total sales. Sparklines show up to twelve recent months, and the badges compare the latest available month with the preceding month. A margin change is expressed in percentage points. The overview export uses calculated metrics and requires no model.

### Python query interface

```python
from src.data.loader import build_data_backend
from src.data.query_engine import QueryEngine

backend = build_data_backend()
try:
    engine = QueryEngine(backend)
    all_regions = engine.direct_aggregation(["region"], "sales")
    subset = engine.filtered_query(
        ["region", "product_category"], "profit",
        categorical_filters={"customer_segment": ["Consumer"]},
        range_filters={"order_year": (2012, 2014)},
    )
    print(subset.df, subset.elapsed_ms)
    print(backend.schema.to_json())
finally:
    backend.close()
```

Both modes return a QueryResult with a DataFrame, SQL, mode, elapsed milliseconds, row count and active filters. The default outputs are count, sum, mean, min and max. The [D1 schema](docs/schema.json) includes field descriptions and representative values.

### Reproducing the assessment

Use the real D1 import and Python 3.12. Start the compiled dashboard with `PORT=5073 python server.py` on macOS or Linux for the local URL in the report. Rebuild the frontend before collecting fresh screenshots. From another terminal in the repository root with the virtual environment active, run these commands.

```bash
python benchmarks/perf_benchmark.py
node frontend/capture-report.mjs
python docs/build_report.py
```

Both live scripts send limited data previews to the configured provider and use its quota. Review rankings, numerical claims and captions in the ignored files `docs/live_results.json` and `docs/live_features.json`. Keep these files private. Rebuilding the report publishes only the question text, timing and scores in [evaluation.json](docs/evaluation.json). The builder checks the dataset and questions and falls back to those saved measurements when private responses are absent. Team and demo details are in `docs/submission.json`.

### Private assessment deployment

The [Render Blueprint](render.yaml) prepares a free Python web service with automatic deployment disabled. To publish later, connect the repository as a Blueprint and enter `OPENAI_COMPAT_API_KEY` and a unique `DEMO_PASSWORD` in the host's secret settings. Check resource usage during a full query and export before the demonstration. See [Render's Blueprint reference](https://render.com/docs/blueprint-spec) and [free service limits](https://render.com/docs/free).

The repository includes a Gunicorn entry point for an authenticated Linux host. Use Python 3.12 and a TLS-terminating reverse proxy. The host should offer an isolated, non-root environment with restricted outbound traffic and no unrelated secrets. The server runs generated code. Do not expose the Flask development server directly.

1. Build from a reviewed GitHub revision with `pip install -r requirements.txt && python data/prepare_dataset.py --download-real` on a clean build filesystem. Include the compiled `frontend/dist` and the prepared data files in the runtime environment. Avoid a second sample-data boot.
2. Set `DEMO_PASSWORD` and the chosen provider settings in the host's private environment, including its API key where applicable. Use the [Procfile](Procfile) start command with a platform-provided `PORT`. One worker keeps conversation memory together.
3. Verify `/api/health` reports 51,290 rows. Confirm the dashboard requires authentication. The username is `assessor`. Share credentials privately. This entry point pins inference to the server configuration.
4. Verify live queries and exports in a separate browser, then put the actual HTTPS URL into `docs/submission.json` and regenerate the PDFs.

### Local operation

The Flask API and compiled frontend share one origin. Vite proxies development requests to port 5000. Browser-entered model credentials stay in page memory until refresh. AI features send query context and data previews to the selected provider. Use trusted endpoints.

Generated code runs in a child Python process with AST checks, restricted builtins, a reduced environment and a wall-clock deadline. These controls do not provide operating-system isolation. Keep this development server local. The optional Streamlit interface remains available with `streamlit run app.py`.
