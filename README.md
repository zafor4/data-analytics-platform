# AI-Powered Data Analytics & Visualization Platform

**Course:** Deep Learning | Masters in CSE (Capstone Project)  
**Dataset:** Global E-Commerce Sales (**D1** — Kaggle Global Superstore, 51,290 orders, 147 countries)  
**Stack:** Python 3.12 · **Flask + React 18 (Vite)** · DuckDB + PyArrow + Parquet · Custom `httpx` LLM Engine · Plotly.js · scikit-learn · ReportLab + python-docx

---

## Key Capabilities (Tasks A–D)

- **Task A — In-Memory Data Layer & Query Engine (`src/data/`):**
  - Snappy-compressed Parquet persistence loaded into an in-memory **DuckDB + PyArrow** engine (zero external DB server), with automatic lazy Parquet view switching above 1,000,000 rows.
  - Typed `@dataclass` / JSON schema extractor (`src/data/schema.py`) feeding Task B prompts.
  - Parameterized `QueryEngine` (`src/data/query_engine.py`) with **Direct Aggregation** (`count`, `sum`, `mean`, `min`, `max`) and **Filtered Query** modes logging sub-50ms execution times.
  - Automated **Data Quality Profiler & Cleaner** (`src/data/profiler.py`) reporting missing %, duplicates, IQR outliers, and before/after quality metrics in the UI.
- **Task B — Custom LLM & Natural Language Query Engine (`src/llm/` — built 100% from scratch):**
  - Schema-aware prompt engineering with explicit domain **synonym mapping** (`src/llm/prompts.py`).
  - **3-Phase Text-to-Code Pipeline** (`src/llm/pipeline.py`): Code Generation → AST-Audited Sandboxed Execution (+ single automatic error-correction retry) → Markdown Analysis + 1-sentence Chart Caption.
  - Hardened **AST + Restricted Builtins Sandbox** (`src/llm/sandbox.py`) blocking imports, file I/O, `os`/`sys`, dunder escapes, and network calls, wrapped in a 5-second timeout guard.
  - **3 Curated Preset Insights** (`src/llm/insights.py`), **5-Turn Sliding-Window Memory** with Reset button (`src/llm/memory.py`), and response validation catching empty responses, `finish_reason=length` truncations, and timeouts (`src/llm/client.py`).
- **Task C — Custom Flask + React Dashboard, Auto-Viz & Export Suite (`server.py`, `frontend/`, `src/viz/`):**
  - Bespoke 4-section responsive **React 18 + Flask** SPA (`>=1280px`) with dark navigation rail, top status header, AI Model Configuration modal, and a persistent **Global Filter Bar** synchronized across all visualizations without page reloads.
  - **8 Distinct Interactive Plotly.js Charts**: Dual-Axis Time Series, Geographic Choropleth, Correlation/Pivot Heatmap, Violin/Box/Histogram Distribution, Sunburst/Sankey Hierarchy, Year-Animated Bubble Chart, OLS Regression Scatter with 95% CI, and Grouped/Stacked Drill-Down Bar Chart.
  - **AI Auto-Chart Selector** with instant user override (`auto`, `bar`, `line`, `scatter`, `table`) and 1-sentence LLM caption.
  - True one-click **PDF** (`reportlab`), **Word `.docx`** (`python-docx`), and individual chart **PNG/SVG** exports embedding dataset metadata, active filters, narrative, tables, and high-DPI chart images.
- **Task D — Advanced Features (`src/advanced/`):**
  - **D3 — Anomaly Detection Studio:** Isolation Forest (ML), Z-Score, and IQR detectors with interactive anomaly highlighting and LLM business explanations.
  - **D4 — Multi-Turn ReAct Reasoning Agent:** Custom `Thought -> Action -> Observation` loop with 4 tools (`inspect_schema`, `query_data`, `detect_anomalies`, `visualize_result`) and a collapsible Reasoning Chain Debug Panel.

---

## Quickstart Setup

### 1. Create Virtual Environment & Install Pinned Dependencies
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
cp .env.example .env
```
You can also configure or switch providers live inside the app via **Sidebar → LLM Provider Settings**.

### 3. Dataset Setup (Authentic Kaggle Global Superstore — 51,290 Rows)
To download and normalize the authentic 51,290-row **Global Superstore (D1)** dataset (with PII customer names removed):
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

*(Optional: to rebuild the React frontend after editing `frontend/src/`, run `cd frontend && npm install && npm run build`.)*

---

## Verification, Tests & Benchmarks

```bash
# Run full unit & security sandbox test suite (Tasks A, B, C, D)
pytest -v

# Run Task A4 performance & memory benchmark (<500ms SLA proof)
python benchmarks/perf_benchmark.py

# Run Task B5 / Milestone M3 10-question live LLM evaluation
python benchmarks/llm_benchmark.py
```

---

## Sandbox Security Rationale (Section 7.2)

LLM-generated pandas code is never executed with unrestricted `exec()`. Before compilation, `src/llm/sandbox.py` performs a static `ast.walk()` audit that rejects all `Import`/`ImportFrom` statements, `ClassDef`/`With`/`Global`/`Nonlocal` blocks, dunder attributes (`__*__`), forbidden identifiers (`open`, `os`, `sys`, `subprocess`, `socket`, `eval`, `exec`, `__import__`, `getattr`, etc.), and pandas/numpy file or network I/O methods (`read_*`, `to_*`, `eval`, `query`). Execution runs in a minimal `SAFE_BUILTINS` namespace against a deep copy of `df` inside a 5-second timeout-guarded worker thread.
