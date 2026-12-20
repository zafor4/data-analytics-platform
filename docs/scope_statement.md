# Milestone 1 — Project Scope Statement

**Project Title:** AI-Powered Data Analytics & Visualization Platform  
**Course:** Deep Learning | Masters in CSE  
**Selected Dataset:** D1 — Global E-Commerce Sales (Kaggle Global Superstore, 51,290 rows, 18 raw / 23 cleaned columns, 2011–2014, 147 countries; PII `Customer Name` removed)  
**Team Members:** _[Fill in 2–3 Student Names & IDs]_  
**GitHub Repository:** _[Insert GitHub URL]_  

---

## 1. Problem Statement & Motivation
Business analysts frequently need rapid ad-hoc insights across multi-dimensional transactional datasets, yet translating domain questions into bug-free SQL/pandas pipelines and publication-grade visuals remains time-consuming. This capstone designs and deploys an end-to-end **AI-Powered Data Analytics & Visualization Platform** built completely from scratch (without pre-built dashboard templates or chatbot frameworks), enabling natural-language querying, sandboxed code execution, automated executive storytelling, interactive exploration, and one-click PDF/Word reporting.

## 2. Dataset Choice & Justification (D1: Global E-Commerce Sales)
The Global E-Commerce Sales dataset captures international orders across 5 regions, 30 countries, 3 product categories, 15 sub-categories, 3 customer segments, and 4 shipping modes with financial KPIs (`sales`, `quantity`, `discount`, `profit`, `shipping_cost`, `profit_margin_pct`). It satisfies every analytical dimension required by Tasks A–D: multi-year seasonality (time series & animations), country-level geography (choropleths), category hierarchies (sunburst/Sankey), discount-to-margin correlations (OLS regression + 95% CI), and severe discount/bulk outliers (IQR profiling & Isolation Forest anomaly detection).

## 3. Technical Architecture & Scope Summary
- **Task A (Data Layer):** Snappy Parquet + PyArrow + in-memory DuckDB engine (`<500ms` filtered aggregation SLA, automatic lazy Parquet view above 1M rows), typed JSON schema inspector, and IQR data quality profiler + cleaning pipeline.
- **Task B (Custom LLM Engine):** Provider-agnostic `httpx` client (OpenAI / Anthropic / OpenAI-compatible / Ollama), schema- and synonym-aware prompt builder, 3-phase NL-to-Code pipeline with an AST-validated restricted execution sandbox + single auto-retry, 3 preset Markdown insights, 5-turn sliding-window memory, and response validation (`empty`, `finish_reason=length`, timeouts).
- **Task C (Dashboard & Export):** Custom **Flask + React 18 + Plotly.js** responsive web application (`>=1280px`, single-command `python server.py`) with a persistent global filter bar, 8 distinct interactive visualizations, heuristic AI auto-chart selector with instant override and 1-sentence LLM captions, and one-click PDF (`reportlab`), Word (`.docx`), PNG, and SVG exports.
- **Task D (Advanced Features — Selected Pair):**
  1. **D3 — Anomaly Detection:** Multivariate Isolation Forest + Z-Score/IQR detectors highlighting anomalous transactions visually with LLM-authored business explanations.
  2. **D4 — Multi-Turn Reasoning (ReAct Agent):** Custom `Thought -> Action -> Observation` loop with 4 domain tools (`inspect_schema`, `query_data`, `detect_anomalies`, `visualize_result`) and a collapsible debug panel.

## 4. Planned Milestone Schedule & Team Division
- **M1 (Week 2):** Dataset approval, scope statement, repository scaffold.
- **M2 (Week 4):** Task A backend, schema JSON, data quality card, `<500ms` benchmark, 5 query tests.
- **M3 (Week 7):** Task B custom LLM pipeline, security sandbox tests, 10-question benchmark evaluation.
- **M4 (Week 10):** Tasks C & D integrated and publicly deployed with live demo URL.
- **M5–M6 (Weeks 12–13):** 20-page PDF report, 15-minute live presentation, and 5-minute Q&A defense.
