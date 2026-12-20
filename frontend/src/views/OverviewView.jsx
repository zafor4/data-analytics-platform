import React, { useEffect, useState } from "react";
import { Download, FileText, Loader2 } from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import PlotlyChart from "../components/PlotlyChart";

const fmtMoney = (n) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(
    Number(n || 0)
  );

export default function OverviewView({ bootstrap, filters, overviewData, llmConfig, onOpenLlmModal }) {
  const [insightLoading, setInsightLoading] = useState(null);
  const [elapsedSec, setElapsedSec] = useState("0.0");
  const [insightReport, setInsightReport] = useState(null);
  const [insightError, setInsightError] = useState(null);
  const [exportingFmt, setExportingFmt] = useState(null);

  useEffect(() => {
    if (!insightLoading) return;
    const t0 = Date.now();
    const timer = setInterval(() => setElapsedSec(((Date.now() - t0) / 1000).toFixed(1)), 100);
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
        filename: `${insightReport.preset_key}_briefing`,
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
      {/* Unified Connected KPI Strip */}
      <div className="metric-strip">
        <div className="metric-cell">
          <span className="metric-label">Orders</span>
          <span className="metric-value">{kpis.orders.toLocaleString()}</span>
          <span className="metric-note">{kpis.countries} countries</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">Gross revenue</span>
          <span className="metric-value">{fmtMoney(kpis.total_sales)}</span>
          <span className="metric-note">USD total sales</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">Net profit</span>
          <span className="metric-value" style={{ color: kpis.total_profit >= 0 ? "#15803d" : "#b91c1c" }}>
            {fmtMoney(kpis.total_profit)}
          </span>
          <span className="metric-note">After discounts &amp; freight</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">Profit margin</span>
          <span className="metric-value">{kpis.margin_pct.toFixed(2)}%</span>
          <span className="metric-note">Weighted net / sales</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">Average discount</span>
          <span className="metric-value">{kpis.avg_discount_pct.toFixed(1)}%</span>
          <span className="metric-note">Query: {overviewData?.elapsed_ms ?? 0} ms</span>
        </div>
      </div>

      {/* Asymmetric Main Row */}
      <div className="grid-asymmetric">
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Monthly revenue &amp; margin</h2>
              <p className="panel-sub">Order volume revenue (bars) against net profit margin % (line)</p>
            </div>
            <span className="tag mono">{overviewData?.elapsed_ms ?? 0} ms</span>
          </div>
          <PlotlyChart figure={overviewData?.preview_chart} height={350} />
        </section>

        <section className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 16 }}>
          <div>
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Category breakdown</h2>
                <p className="panel-sub">Active slice totals by product line</p>
              </div>
            </div>

            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th style={{ textAlign: "right" }}>Orders</th>
                    <th style={{ textAlign: "right" }}>Sales</th>
                    <th style={{ textAlign: "right" }}>Profit</th>
                    <th style={{ textAlign: "right" }}>Margin</th>
                  </tr>
                </thead>
                <tbody>
                  {(overviewData?.category_summary || []).map((row) => (
                    <tr key={row.product_category}>
                      <td>
                        <strong>{row.product_category}</strong>
                      </td>
                      <td className="num" style={{ textAlign: "right" }}>
                        {Number(row.orders).toLocaleString()}
                      </td>
                      <td className="num" style={{ textAlign: "right" }}>
                        {fmtMoney(row.sales)}
                      </td>
                      <td
                        className="num"
                        style={{
                          textAlign: "right",
                          color: Number(row.profit) >= 0 ? "#15803d" : "#b91c1c",
                          fontWeight: 500,
                        }}
                      >
                        {fmtMoney(row.profit)}
                      </td>
                      <td className="num" style={{ textAlign: "right" }}>
                        {Number(row.margin_pct).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 600 }}>Written briefings</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                  Generate a narrative summary for the current filter view
                </div>
              </div>
              {!llmConfig.api_key && llmConfig.provider !== "ollama" && (
                <button type="button" className="btn btn-sm" onClick={onOpenLlmModal}>
                  Connect model
                </button>
              )}
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={!!insightLoading}
                onClick={() => runPreset("overview")}
              >
                Executive overview
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!insightLoading}
                onClick={() => runPreset("trend_comparison")}
              >
                Trends &amp; regions
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!insightLoading}
                onClick={() => runPreset("anomaly_outlier")}
              >
                Outliers &amp; losses
              </button>
            </div>
          </div>
        </section>
      </div>

      {/* Generated Briefing Output */}
      {insightLoading && (
        <div className="status-run">
          <Loader2 size={15} className="spin" />
          <span>
            Drafting briefing ({insightLoading.replace("_", " ")}) · <strong className="mono">{elapsedSec}s</strong>
          </span>
        </div>
      )}

      {insightError && (
        <div className="notice notice-error">
          <span>{insightError}</span>
        </div>
      )}

      {insightReport && !insightLoading && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">{insightReport.title}</h2>
              <p className="panel-sub">
                Generated in <span className="mono">{insightReport.elapsed_seconds}s</span> via{" "}
                <span className="mono">{insightReport.model}</span>
              </p>
            </div>
            <div style={{ display: "flex", gap: 7 }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!exportingFmt}
                onClick={() => handleExportInsight("pdf")}
              >
                {exportingFmt === "pdf" ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
                PDF
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!exportingFmt}
                onClick={() => handleExportInsight("docx")}
              >
                {exportingFmt === "docx" ? <Loader2 size={12} className="spin" /> : <FileText size={12} />}
                Word
              </button>
            </div>
          </div>

          {insightReport.truncated && (
            <div className="notice notice-warn" style={{ marginBottom: 10 }}>
              <span>Response stopped at token limit (finish_reason=length).</span>
            </div>
          )}

          <MarkdownView content={insightReport.markdown_narrative} />

          <details className="disclosure">
            <summary>Supporting aggregation tables ({insightReport.supporting_tables.length})</summary>
            <div className="disclosure-body">
              {insightReport.supporting_tables.map((tbl) => (
                <div key={tbl.name} style={{ marginBottom: 14 }}>
                  <div style={{ fontWeight: 600, fontSize: 12.5, marginBottom: 6 }}>{tbl.name}</div>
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
                              <td key={c} className="num">
                                {String(r[c] ?? "")}
                              </td>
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
        </section>
      )}

      {/* Data Quality & Schema Audit */}
      {rawQ && cleanQ && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Data health &amp; ingestion audit</h2>
              <p className="panel-sub">
                Raw vs. cleaned validation checks, IQR outlier flags, and PII anonymization (customer names removed)
              </p>
            </div>
            <span className="tag tag-green">{cleanQ.completeness_score_pct}% complete</span>
          </div>

          <div className="metric-strip" style={{ marginBottom: 14 }}>
            <div className="metric-cell">
              <span className="metric-label">Completeness</span>
              <span className="metric-value" style={{ fontSize: 19 }}>
                {cleanQ.completeness_score_pct}%
              </span>
              <span className="metric-note">Raw: {rawQ.completeness_score_pct}%</span>
            </div>
            <div className="metric-cell">
              <span className="metric-label">Missing cells resolved</span>
              <span className="metric-value" style={{ fontSize: 19 }}>
                {(rawQ.total_missing_cells - cleanQ.total_missing_cells).toLocaleString()}
              </span>
              <span className="metric-note">{cleanQ.total_missing_cells} remaining</span>
            </div>
            <div className="metric-cell">
              <span className="metric-label">Duplicate rows</span>
              <span className="metric-value" style={{ fontSize: 19 }}>
                {cleanQ.duplicate_rows}
              </span>
              <span className="metric-note">Raw: {rawQ.duplicate_rows}</span>
            </div>
            <div className="metric-cell">
              <span className="metric-label">IQR outlier cells</span>
              <span className="metric-value" style={{ fontSize: 19 }}>
                {cleanQ.total_iqr_outlier_cells.toLocaleString()}
              </span>
              <span className="metric-note">Preserved &amp; flagged</span>
            </div>
            <div className="metric-cell">
              <span className="metric-label">Memory footprint</span>
              <span className="metric-value" style={{ fontSize: 19 }}>
                {bootstrap.memory_mb} MB
              </span>
              <span className="metric-note">{cleanQ.column_count} typed columns</span>
            </div>
          </div>

          <ul style={{ margin: "0 0 12px", paddingLeft: 18, fontSize: 12.8, color: "var(--ink-secondary)" }}>
            {cleanQ.cleaning_steps_applied.map((step, i) => (
              <li key={i} style={{ marginBottom: 3 }}>
                {step}
              </li>
            ))}
          </ul>

          <div className="grid-2">
            <details className="disclosure">
              <summary>Column profile ({cleanQ.column_count} fields)</summary>
              <div className="disclosure-body">
                <div className="table-wrap" style={{ maxHeight: 280 }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Column</th>
                        <th>Type</th>
                        <th style={{ textAlign: "right" }}>Missing</th>
                        <th style={{ textAlign: "right" }}>Unique</th>
                        <th style={{ textAlign: "right" }}>IQR outliers</th>
                        <th style={{ textAlign: "right" }}>Median</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cleanQ.column_stats.map((col) => (
                        <tr key={col.column}>
                          <td className="mono">{col.column}</td>
                          <td style={{ color: "var(--ink-muted)" }}>{col.dtype}</td>
                          <td className="num" style={{ textAlign: "right" }}>
                            {col.missing_pct}%
                          </td>
                          <td className="num" style={{ textAlign: "right" }}>
                            {Number(col.unique_count).toLocaleString()}
                          </td>
                          <td className="num" style={{ textAlign: "right" }}>
                            {Number(col.outlier_count_iqr).toLocaleString()}
                          </td>
                          <td className="num" style={{ textAlign: "right" }}>
                            {col.median ?? "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </details>

            <details className="disclosure">
              <summary>Dataset schema JSON</summary>
              <div className="disclosure-body">
                <pre className="code-block" style={{ maxHeight: 280 }}>
                  {JSON.stringify(bootstrap.schema, null, 2)}
                </pre>
              </div>
            </details>
          </div>
        </section>
      )}
    </>
  );
}
