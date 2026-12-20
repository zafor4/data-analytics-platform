import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Database,
  DollarSign,
  Download,
  FileText,
  Globe,
  Loader2,
  Percent,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import PlotlyChart from "../components/PlotlyChart";

const fmtMoney = (n) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(
    Number(n || 0)
  );

export default function OverviewView({ bootstrap, filters, overviewData, llmConfig, onOpenLlmModal }) {
  const [insightLoading, setInsightLoading] = useState(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [insightReport, setInsightReport] = useState(null);
  const [insightError, setInsightError] = useState(null);
  const [exportingFmt, setExportingFmt] = useState(null);

  useEffect(() => {
    if (!insightLoading) return;
    const t0 = Date.now();
    const timer = setInterval(() => {
      setElapsedSec(((Date.now() - t0) / 1000).toFixed(1));
    }, 100);
    return () => clearInterval(timer);
  }, [insightLoading]);

  const runPreset = async (presetKey) => {
    setInsightError(null);
    setInsightLoading(presetKey);
    setElapsedSec("0.0");
    try {
      const res = await api.presetInsight(presetKey, filters, llmConfig);
      setInsightReport(res);
    } catch (err) {
      setInsightError(err.message);
    } finally {
      setInsightLoading(null);
    }
  };

  const handleExportInsight = async (format) => {
    if (!insightReport) return;
    setExportingFmt(format);
    try {
      await api.downloadReport({
        format,
        title: insightReport.title,
        narrativeMarkdown: insightReport.markdown_narrative,
        filters,
        includeDefaultChart: true,
        llmLabel: `${llmConfig.provider} / ${llmConfig.model}`,
        filename: `${insightReport.preset_key}_executive_report`,
      });
    } catch (err) {
      setInsightError(err.message);
    } finally {
      setExportingFmt(null);
    }
  };

  const kpis = overviewData?.kpis || {
    orders: 0,
    total_sales: 0,
    total_profit: 0,
    margin_pct: 0,
    avg_discount_pct: 0,
    countries: 0,
  };
  const rawQ = bootstrap?.raw_quality;
  const cleanQ = bootstrap?.clean_quality;

  return (
    <>
      {/* KPI Strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-top">
            <span>Filtered Orders</span>
            <div className="kpi-icon">
              <ShoppingBag size={16} />
            </div>
          </div>
          <div className="kpi-value">{kpis.orders.toLocaleString()}</div>
          <div className="kpi-sub">
            Across <strong>{kpis.countries}</strong> countries
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>Total Revenue</span>
            <div className="kpi-icon">
              <DollarSign size={16} />
            </div>
          </div>
          <div className="kpi-value">{fmtMoney(kpis.total_sales)}</div>
          <div className="kpi-sub">Gross order sales (USD)</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>Total Net Profit</span>
            <div className="kpi-icon" style={{ background: "#ecfdf5", color: "#059669" }}>
              <TrendingUp size={16} />
            </div>
          </div>
          <div className="kpi-value">{fmtMoney(kpis.total_profit)}</div>
          <div className="kpi-sub">After discounts & shipping</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>Overall Margin</span>
            <div className="kpi-icon" style={{ background: "#f0f9ff", color: "#0284c7" }}>
              <Percent size={16} />
            </div>
          </div>
          <div className="kpi-value">{kpis.margin_pct.toFixed(2)}%</div>
          <div className="kpi-sub">Net profit / gross revenue</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>Average Discount</span>
            <div className="kpi-icon" style={{ background: "#fffbeb", color: "#d97706" }}>
              <Globe size={16} />
            </div>
          </div>
          <div className="kpi-value">{kpis.avg_discount_pct.toFixed(1)}%</div>
          <div className="kpi-sub">Query latency: {overviewData?.elapsed_ms ?? 0} ms</div>
        </div>
      </div>

      {/* Revenue Snapshot + Category Breakdown */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Monthly Revenue & Profit Margin Snapshot</h3>
              <p className="card-subtitle">Live aggregation from in-memory DuckDB + PyArrow backend</p>
            </div>
            <span className="pill pill-blue">{overviewData?.elapsed_ms ?? 0} ms</span>
          </div>
          <PlotlyChart figure={overviewData?.preview_chart} height={340} />
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Category Performance Summary</h3>
              <p className="card-subtitle">Live filtered breakdown across product categories</p>
            </div>
          </div>
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Orders</th>
                  <th>Sales</th>
                  <th>Profit</th>
                  <th>Avg Margin</th>
                  <th>Avg Discount</th>
                </tr>
              </thead>
              <tbody>
                {(overviewData?.category_summary || []).map((row) => (
                  <tr key={row.product_category}>
                    <td>
                      <strong>{row.product_category}</strong>
                    </td>
                    <td>{Number(row.orders).toLocaleString()}</td>
                    <td>{fmtMoney(row.sales)}</td>
                    <td style={{ color: Number(row.profit) >= 0 ? "#047857" : "#b91c1c", fontWeight: 600 }}>
                      {fmtMoney(row.profit)}
                    </td>
                    <td>{Number(row.margin_pct).toFixed(1)}%</td>
                    <td>{Number(row.avg_discount).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="alert alert-info">
            <ShieldCheck size={17} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong>PII Hygiene & Storage:</strong> Customer names were stripped on ingestion; dataset is cached in
              Snappy Parquet (<strong>{bootstrap?.memory_mb} MB</strong> in-memory footprint).
            </div>
          </div>
        </div>
      </div>

      {/* Task A3: Data Quality Summary Card */}
      {rawQ && cleanQ && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Database size={17} color="#1e3a8a" />
                Data Quality & Validation Summary Card (Task A3)
              </h3>
              <p className="card-subtitle">
                Automated profiling comparing raw ingestion vs. cleaned dataset with IQR outlier tracking
              </p>
            </div>
            <span className="pill pill-green">
              <CheckCircle2 size={12} /> {cleanQ.completeness_score_pct}% Clean Completeness
            </span>
          </div>

          <div className="kpi-grid" style={{ marginBottom: 14 }}>
            <div className="kpi-card" style={{ background: "#f8fafc" }}>
              <div className="kpi-top">
                <span>Completeness</span>
              </div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {cleanQ.completeness_score_pct}%
              </div>
              <div className="kpi-sub">Up from {rawQ.completeness_score_pct}% raw</div>
            </div>
            <div className="kpi-card" style={{ background: "#f8fafc" }}>
              <div className="kpi-top">
                <span>Missing Cells Resolved</span>
              </div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {(rawQ.total_missing_cells - cleanQ.total_missing_cells).toLocaleString()}
              </div>
              <div className="kpi-sub">{cleanQ.total_missing_cells} remaining nulls</div>
            </div>
            <div className="kpi-card" style={{ background: "#f8fafc" }}>
              <div className="kpi-top">
                <span>Duplicate Rows</span>
              </div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {cleanQ.duplicate_rows}
              </div>
              <div className="kpi-sub">Raw duplicates: {rawQ.duplicate_rows}</div>
            </div>
            <div className="kpi-card" style={{ background: "#f8fafc" }}>
              <div className="kpi-top">
                <span>IQR Outlier Cells</span>
              </div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {cleanQ.total_iqr_outlier_cells.toLocaleString()}
              </div>
              <div className="kpi-sub">Flagged in `is_outlier`</div>
            </div>
            <div className="kpi-card" style={{ background: "#f8fafc" }}>
              <div className="kpi-top">
                <span>Schema Dimensions</span>
              </div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {cleanQ.column_count} cols
              </div>
              <div className="kpi-sub">{cleanQ.row_count.toLocaleString()} cleaned rows</div>
            </div>
          </div>

          <div style={{ fontSize: 13, color: "#334155", marginBottom: 8 }}>
            <strong>Cleaning Steps Applied:</strong>
            <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
              {cleanQ.cleaning_steps_applied.map((step, i) => (
                <li key={i} style={{ marginBottom: 4 }}>
                  {step}
                </li>
              ))}
            </ul>
          </div>

          <div className="grid-2">
            <details className="accordion">
              <summary>Column-Level Profiling Table (Missing %, IQR Outliers, Quartiles)</summary>
              <div className="accordion-body">
                <div className="table-wrap" style={{ maxHeight: 300 }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Column</th>
                        <th>Dtype</th>
                        <th>Missing %</th>
                        <th>Unique</th>
                        <th>IQR Outliers</th>
                        <th>Mean</th>
                        <th>Median</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cleanQ.column_stats.map((col) => (
                        <tr key={col.column}>
                          <td>
                            <code>{col.column}</code>
                          </td>
                          <td>{col.dtype}</td>
                          <td>{col.missing_pct}%</td>
                          <td>{Number(col.unique_count).toLocaleString()}</td>
                          <td>{Number(col.outlier_count_iqr).toLocaleString()}</td>
                          <td>{col.mean ?? "—"}</td>
                          <td>{col.median ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </details>

            <details className="accordion">
              <summary>Structured Schema JSON Injected into LLM Prompts (Task A1)</summary>
              <div className="accordion-body">
                <pre className="code-block" style={{ maxHeight: 300 }}>
                  {JSON.stringify(bootstrap.schema, null, 2)}
                </pre>
              </div>
            </details>
          </div>
        </div>
      )}

      {/* Task B3: Preset Executive Insights */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <Sparkles size={17} color="#2563eb" />
              Automated AI Executive Insights (Task B3)
            </h3>
            <p className="card-subtitle">
              Computes deterministic DuckDB/pandas aggregations on your active slice and synthesizes formatted Markdown briefings
            </p>
          </div>
          {!llmConfig.api_key && llmConfig.provider !== "ollama" && (
            <button type="button" className="btn btn-sm" onClick={onOpenLlmModal}>
              Configure AI Key
            </button>
          )}
        </div>

        <div className="grid-3" style={{ marginBottom: 14 }}>
          <button
            type="button"
            className="btn btn-primary"
            style={{ padding: "12px 16px" }}
            disabled={!!insightLoading}
            onClick={() => runPreset("overview")}
          >
            <Activity size={16} />
            1. Dataset Overview Briefing
          </button>
          <button
            type="button"
            className="btn btn-primary"
            style={{ padding: "12px 16px" }}
            disabled={!!insightLoading}
            onClick={() => runPreset("trend_comparison")}
          >
            <TrendingUp size={16} />
            2. Trend & Comparison Analysis
          </button>
          <button
            type="button"
            className="btn btn-primary"
            style={{ padding: "12px 16px" }}
            disabled={!!insightLoading}
            onClick={() => runPreset("anomaly_outlier")}
          >
            <AlertCircle size={16} />
            3. Anomaly & Outlier Report
          </button>
        </div>

        {insightLoading && (
          <div className="thinking-banner">
            <Loader2 size={18} className="spin" />
            <span>
              Generating AI Executive Briefing ({insightLoading}) — <strong>{elapsedSec}s</strong> elapsed
            </span>
          </div>
        )}

        {insightError && (
          <div className="alert alert-error">
            <AlertCircle size={16} />
            <span>{insightError}</span>
          </div>
        )}

        {insightReport && !insightLoading && (
          <div
            style={{
              marginTop: 12,
              padding: 18,
              borderRadius: 12,
              border: "1px solid #cbd5e1",
              background: "#fafcff",
            }}
          >
            <div className="card-header">
              <div>
                <h4 style={{ margin: 0, fontSize: 16, color: "#1e3a8a" }}>{insightReport.title}</h4>
                <p className="card-subtitle">
                  Completed in {insightReport.elapsed_seconds}s · Model: <code>{insightReport.model}</code>
                </p>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={!!exportingFmt}
                  onClick={() => handleExportInsight("pdf")}
                >
                  {exportingFmt === "pdf" ? <Loader2 size={13} className="spin" /> : <Download size={13} />}
                  Export PDF
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={!!exportingFmt}
                  onClick={() => handleExportInsight("docx")}
                >
                  {exportingFmt === "docx" ? <Loader2 size={13} className="spin" /> : <FileText size={13} />}
                  Export Word
                </button>
              </div>
            </div>

            {insightReport.truncated && (
              <div className="alert alert-warn" style={{ marginBottom: 10 }}>
                Output hit max token limit (`finish_reason=length`).
              </div>
            )}

            <MarkdownView content={insightReport.markdown_narrative} />

            <details className="accordion">
              <summary>View Verified Supporting Aggregation Tables ({insightReport.supporting_tables.length})</summary>
              <div className="accordion-body">
                {insightReport.supporting_tables.map((tbl) => (
                  <div key={tbl.name} style={{ marginBottom: 14 }}>
                    <div style={{ fontWeight: 700, fontSize: 12.5, marginBottom: 6 }}>{tbl.name}</div>
                    <div className="table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            {tbl.columns.map((c) => (
                              <th key={c}>{c}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {tbl.rows.map((r, ri) => (
                            <tr key={ri}>
                              {tbl.columns.map((c) => (
                                <td key={c}>{String(r[c] ?? "")}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ))}
              </div>
            </details>
          </div>
        )}
      </div>
    </>
  );
}
