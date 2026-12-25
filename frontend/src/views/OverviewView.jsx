import useWorkspaceState from "../useWorkspaceState";
import React, { useEffect, useState } from "react";
import { Download, FileText, Loader2, ChevronRight, Sparkles, ChartSpline, ScanSearch } from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import { SalesTrend, CategoryShare, Performance, money } from "../components/SalesCharts";

const presets = [
  ["overview", "Executive summary", FileText],
  ["trend_comparison", "Regional trends", ChartSpline],
  ["anomaly_outlier", "Outliers and losses", ScanSearch],
];

export default function OverviewView({ filters, overviewData, llmConfig, onOpenLlmModal }) {
  const [insightLoading, setInsightLoading] = useState(null);
  const [elapsedSec, setElapsedSec] = useState("0.0");
  const scope = JSON.stringify(filters);
  const [savedReport, setInsightReport] = useWorkspaceState("briefing", null);
  const insightReport = savedReport?.scope === scope ? savedReport : null;
  const [insightError, setInsightError] = useState(null);
  const [exportingFmt, setExportingFmt] = useState(null);

  useEffect(() => {
    if (!insightLoading) return;
    const t0 = Date.now();
    const timer = setInterval(() => setElapsedSec(((Date.now() - t0) / 1000).toFixed(1)), 100);
    return () => clearInterval(timer);
  }, [insightLoading]);

  const runPreset = async (presetKey) => {
    if (!llmConfig.is_configured) return onOpenLlmModal();
    setInsightError(null);
    setInsightLoading(presetKey);
    setElapsedSec("0.0");
    try {
      const res = await api.presetInsight(presetKey, filters, llmConfig);
      setInsightReport({...res, scope, provider: llmConfig.provider});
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
        llmLabel: `${insightReport.provider} / ${insightReport.model}`,
        filename: `${insightReport.preset_key}_briefing`,
      });
    } catch (err) {
      setInsightError(err.message);
    } finally {
      setExportingFmt(null);
    }
  };

  const [group, setGroup] = useWorkspaceState("group", "Region");
  const regions = group === "Region";
  const rows = regions ? overviewData.regions : overviewData.category_summary;
  const [showAll, setShowAll] = useWorkspaceState("showAll", false);
  return <>
    <Performance data={overviewData}/>
    <div className="dashboard-grid">
      <SalesTrend monthly={overviewData.monthly}/>
      <CategoryShare rows={overviewData.category_summary}/>
      <section className="panel breakdown">
        <div className="panel-header"><h2>Sales breakdown</h2>
          <div className="segmented">
            {["Region", "Category"].map(name => <button key={name} className={group === name ? "active" : ""}
              onClick={() => setGroup(name)}>{name}</button>)}
          </div>
        </div>
        <div className="table-wrap">
          <table className="data-table"><thead><tr>
            <th>{group}</th><th>Orders</th><th>Revenue</th><th>Profit</th><th>Margin</th>
          </tr></thead><tbody>
            {rows.slice(0,showAll ? undefined : 5).map(row => {
              const name = regions ? row.region : row.product_category;
              return <tr key={name}>
                <td>{name}</td><td>{row.orders.toLocaleString()}</td><td>{money(row.sales)}</td>
                <td>{money(row.profit)}</td><td><span className={row.margin_pct < 0 ? "negative" : "positive"}>{row.margin_pct.toFixed(1)}%</span></td>
              </tr>;
            })}
          </tbody></table>
        </div>
        {rows.length > 5 && <button className="text-action" onClick={() => setShowAll(!showAll)}>{showAll ? "Show less" : "View all regions"}</button>}
      </section>
      <section className="panel briefings">
        <svg className="waves" viewBox="0 0 230 120" aria-hidden="true">
          {Array.from({ length: 22 }, (_, i) =>
            <path key={i} fill="none" stroke="currentColor" strokeWidth=".9"
              d={"M0 " + (104+i) + " Q85 " + (112-i*3) + " 125 " + (62+i) + " T245 " + (-20+i*5)}/>)}
        </svg>
        <h2><Sparkles size={19}/> AI briefings</h2>
        <p>Generate a report for the selected sales data.</p>
        {presets.map(([key, name, Icon]) => <button className="preset" key={key}
          disabled={!!insightLoading} onClick={() => runPreset(key)}>
          {insightLoading === key ? <Loader2 size={16} className="spin"/> : <Icon size={16}/>}
          {name}<ChevronRight size={15}/>
        </button>)}
      </section>
    </div>
    <div className="data-note">{overviewData.row_count.toLocaleString()} order lines · {overviewData.kpis.countries} countries · {overviewData.kpis.avg_discount_pct}% average discount · {overviewData.elapsed_ms} ms query</div>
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

  </>;
}

export function QualityView({ bootstrap }) {
  const rawQ = bootstrap.raw_quality;
  const cleanQ = bootstrap.clean_quality;
  return <>
    <div className="panel"><h2>{bootstrap.dataset_name}</h2><p>{bootstrap.schema.business_context}</p>
      <div className="data-note">Full dataset · {bootstrap.total_rows.toLocaleString()} rows · {bootstrap.storage_mode} · {bootstrap.load_time_ms} ms load time</div>
    </div>
      {rawQ && cleanQ && (
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Data health &amp; ingestion audit</h2>
              <p className="panel-sub">
                Raw and cleaned data across all years and regions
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
    </>;
}
