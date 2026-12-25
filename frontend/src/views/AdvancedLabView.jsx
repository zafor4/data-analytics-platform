import useWorkspaceState from "../useWorkspaceState";
import React, { useEffect, useState } from "react";
import { CornerDownLeft, Download, FileText, Loader2 } from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import PlotlyChart from "../components/PlotlyChart";

const AGENT_STARTERS = [
  "Find which product category has the lowest profit margin, inspect its anomalies using detect_anomalies, and visualize sub-category profitability.",
  "Compare revenue growth across regions for the selected years, identify the fastest-growing market, and chart the trend.",
  "Investigate whether high-discount orders in EMEA or Southeast Asia drive severe losses and visualize the worst sub-categories.",
];

export default function AdvancedLabView({ filters, llmConfig, sessionId, onOpenLlmModal }) {
  const [section, setSection] = useWorkspaceState("section", "anomalies");

  // Anomaly Detection state
  const [method, setMethod] = useWorkspaceState("method", "isolation_forest");
  const [contamination, setContamination] = useWorkspaceState("contamination", 0.02);
  const [zThreshold, setZThreshold] = useWorkspaceState("zThreshold", 3.0);
  const [topN, setTopN] = useWorkspaceState("topN", 5);
  const [anomData, setAnomData] = useState(null);
  const [anomLoading, setAnomLoading] = useState(true);
  const [explaining, setExplaining] = useState(false);
  const [explainElapsed, setExplainElapsed] = useState("0.0");
  const [explanation, setExplanation] = useWorkspaceState("explanation", null);
  const [anomError, setAnomError] = useState(null);

  // Multi-Step Agent state
  const [agentQuestion, setAgentQuestion] = useWorkspaceState("agentQuestion", "");
  const [maxSteps, setMaxSteps] = useWorkspaceState("maxSteps", 5);
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentElapsed, setAgentElapsed] = useState("0.0");
  const [savedAgent, setAgentResult] = useWorkspaceState("agentResult", null);
  const [agentError, setAgentError] = useState(null);

  const filtersKey = JSON.stringify(filters);
  const agentResult = savedAgent?.filtersKey === filtersKey ? savedAgent : null;
  const scope = JSON.stringify([filters, method, contamination, zThreshold, topN]);
  const [cursor, setCursor] = useWorkspaceState("anomalyCursor", null);
  const offset = cursor?.scope === scope ? cursor.offset : 0;
  const count = anomData?.anomaly_count ?? 0;
  const move = value => setCursor({scope, offset: value});

  useEffect(() => {
    let active = true;
    setAnomData(null);
    setAnomLoading(true);
    setAnomError(null);
    api
      .detectAnomalies({ filters, method, contamination, zThreshold, offset, topN })
      .then((res) => {
        if (active) setAnomData(res);
      })
      .catch((err) => {
        if (active) setAnomError(err.message);
      })
      .finally(() => {
        if (active) setAnomLoading(false);
      });
    return () => {
      active = false;
    };
  }, [filtersKey, method, contamination, zThreshold, offset, topN]);

  useEffect(() => {
    if (!explaining) return;
    const t0 = Date.now();
    const timer = setInterval(() => setExplainElapsed(((Date.now() - t0) / 1000).toFixed(1)), 100);
    return () => clearInterval(timer);
  }, [explaining]);

  useEffect(() => {
    if (!agentRunning) return;
    const t0 = Date.now();
    const timer = setInterval(() => setAgentElapsed(((Date.now() - t0) / 1000).toFixed(1)), 100);
    return () => clearInterval(timer);
  }, [agentRunning]);

  const handleExplainAnomalies = async () => {
    setAnomError(null);
    if (!llmConfig.is_configured) return onOpenLlmModal();
    setExplaining(true);
    setExplainElapsed("0.0");
    try {
      const res = await api.explainAnomalies({
        filters,
        method,
        contamination,
        zThreshold,
        topN, offset,
        llm: llmConfig,
      });
      setExplanation({...res, offset, scope, provider: llmConfig.provider});
    } catch (err) {
      setAnomError(err.message);
    } finally {
      setExplaining(false);
    }
  };

  const handleExportAnomalies = async (format) => {
    if (!explanation || !anomData) return;
    await api.downloadReport({
      format,
      title: `Anomaly Review (${method})`,
      narrativeMarkdown: explanation.markdown_narrative,
      filters,
      charts: anomData.scatter_figure ? [{ caption: "Sales vs. Profit Anomalies", figure: anomData.scatter_figure }] : [],
      resultRows: (anomData.anomalies || []).slice(0, 15),
      llmLabel: `${explanation.provider} / ${explanation.model}`,
      filename: "anomaly_review",
    }).catch(err => setAnomError(err.message));
  };

  const runAgent = async (qOverride) => {
    const q = (qOverride ?? agentQuestion).trim();
    if (!q || agentRunning) return;
    setAgentQuestion(q);
    if (!llmConfig.is_configured) return onOpenLlmModal();
    setAgentError(null);
    setAgentRunning(true);
    setAgentElapsed("0.0");
    try {
      const res = await api.assistantQuery({
        question: q,
        mode: "react",
        sessionId: `${sessionId}-agent`,
        filters,
        llm: llmConfig,
        maxSteps,
      });
      setAgentResult({...res, filtersKey});
    } catch (err) {
      setAgentError(err.message);
    } finally {
      setAgentRunning(false);
    }
  };

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
        <div className="segmented">
          <button
            type="button"
            className={section === "anomalies" ? "active" : ""}
            onClick={() => setSection("anomalies")}
          >
            Anomaly detection
          </button>
          <button
            type="button"
            className={section === "agent" ? "active" : ""}
            onClick={() => setSection("agent")}
          >
            Multi-step agent
          </button>
        </div>

        {!llmConfig.is_configured && (
          <button type="button" className="btn btn-sm" onClick={onOpenLlmModal}>
            Connect model
          </button>
        )}
      </div>

      {section === "anomalies" && (
        <>
          {anomData && (
            <div className="metric-strip cols-4">
              <div className="metric-cell">
                <span className="metric-label">Order lines scanned</span>
                <span className="metric-value">{anomData.total_rows.toLocaleString()}</span>
              </div>
              <div className="metric-cell">
                <span className="metric-label">Flagged anomalies</span>
                <span className="metric-value" style={{ color: "#b91c1c" }}>
                  {anomData.anomaly_count.toLocaleString()}
                </span>
              </div>
              <div className="metric-cell">
                <span className="metric-label">Flagged share</span>
                <span className="metric-value">{anomData.anomaly_pct}%</span>
              </div>
              <div className="metric-cell">
                <span className="metric-label">Scoring latency</span>
                <span className="metric-value">{anomData.elapsed_ms} ms</span>
              </div>
            </div>
          )}

          <section className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Detection sensitivity</h2>
                <p className="panel-sub">Switch algorithms or adjust sensitivity threshold on the active slice</p>
              </div>
              <div className="segmented">
                {[
                  ["isolation_forest", "Isolation Forest"],
                  ["zscore", "Z-Score"],
                  ["iqr", "2.0×IQR"],
                ].map(([k, lbl]) => (
                  <button key={k} type="button" className={method === k ? "active" : ""} onClick={() => setMethod(k)}>
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid-3">
              <div className="form-field">
                <label>Contamination rate: {(contamination * 100).toFixed(1)}%</label>
                <input
                  type="range"
                  min={0.005}
                  max={0.08}
                  step={0.005}
                  value={contamination}
                  disabled={method !== "isolation_forest"}
                  onChange={(e) => setContamination(Number(e.target.value))}
                />
              </div>
              <div className="form-field">
                <label>Z-score cutoff: {zThreshold.toFixed(2)}σ</label>
                <input
                  type="range"
                  min={2.0}
                  max={5.0}
                  step={0.25}
                  value={zThreshold}
                  disabled={method !== "zscore"}
                  onChange={(e) => setZThreshold(Number(e.target.value))}
                />
              </div>
              <div className="form-field">
                <label>Lines per page: {topN}</label>
                <input
                  type="range"
                  min={1}
                  max={10}
                  step={1}
                  value={topN}
                  onChange={(e) => setTopN(Number(e.target.value))}
                />
              </div>
            </div>
          </section>

          <div className="grid-asymmetric">
            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2 className="panel-title">Sales vs. profit outliers</h2>
                  <p className="panel-sub">Flagged orders highlighted in crimson</p>
                </div>
                {anomData?.scatter_figure && (
                  <div style={{ display: "flex", gap: 4 }}>
                    <button
                      type="button"
                      className="btn btn-sm btn-quiet"
                      onClick={() =>
                        api.downloadChart({ figure: anomData.scatter_figure, format: "png", filename: "anomaly_map" })
                      }
                    >
                      PNG
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-quiet"
                      onClick={() =>
                        api.downloadChart({ figure: anomData.scatter_figure, format: "svg", filename: "anomaly_map" })
                      }
                    >
                      SVG
                    </button>
                  </div>
                )}
              </div>
              {anomLoading ? (
                <div className="loading-box">
                  <Loader2 size={16} className="spin" /> Scoring orders...
                </div>
              ) : (
                <PlotlyChart figure={anomData?.scatter_figure} height={410} />
              )}
            </section>

            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2 className="panel-title">Primary anomaly drivers</h2>
                  <p className="panel-sub">Flagged lines by estimated driver</p>
                </div>
              </div>
              {anomLoading ? (
                <div className="loading-box">
                  <Loader2 size={16} className="spin" /> Categorizing...
                </div>
              ) : (
                <PlotlyChart figure={anomData?.drivers_figure} height={410} />
              )}
            </section>
          </div>

          <section className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Flagged order lines</h2>
                <p className="panel-sub">{count ? (offset + 1) + "–" + Math.min(offset + topN, count) + " of " + count + " · Highest severity first" : "No flagged lines"}</p>
              </div>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={!count || explaining || anomLoading}
                onClick={handleExplainAnomalies}
              >
                {explaining && <Loader2 size={12} className="spin" />}
                Explain this page
              </button>
            </div>

            <div className="anomaly-pages">
              <button className="btn btn-sm" disabled={!offset || anomLoading || explaining} onClick={() => move(offset-topN)}>Previous</button>
              <label>Page <input aria-label="Anomaly page" type="number" min="1" max={Math.max(1,Math.ceil(count/topN))}
                key={offset} defaultValue={1 + offset/topN} disabled={!count || explaining}
                onKeyDown={e => { if (e.key === "Enter") e.target.blur(); }}
                onBlur={e => {
                  const page = Number(e.target.value);
                  if (Number.isInteger(page) && page >= 1 && page <= Math.ceil(count/topN)) move((page-1)*topN);
                  else e.target.value = 1 + offset/topN;
                }}/></label>
              <button className="btn btn-sm" disabled={offset + topN >= count || anomLoading || explaining} onClick={() => move(offset+topN)}>Next</button>
            </div>
            {explaining && (
              <div className="status-run" style={{ marginBottom: 12 }}>
                <Loader2 size={15} className="spin" />
                <span>
                  Reviewing anomalies against category baselines · <strong className="mono">{explainElapsed}s</strong>
                </span>
              </div>
            )}

            {anomError && (
              <div className="notice notice-error" style={{ marginBottom: 12 }}>
                <span>{anomError}</span>
              </div>
            )}

            {anomData && explanation?.offset === offset && explanation.scope === scope && !explaining && (
              <div
                style={{
                  marginBottom: 16,
                  padding: 16,
                  borderRadius: 8,
                  border: "1px solid var(--border-strong)",
                  background: "var(--bg-rail)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                  <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                    Generated in <span className="mono">{explanation.elapsed_seconds}s</span> ·{" "}
                    <span className="mono">{explanation.model}</span>
                  </span>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button type="button" className="btn btn-sm" onClick={() => handleExportAnomalies("pdf")}>
                      <Download size={12} /> PDF
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => handleExportAnomalies("docx")}>
                      <FileText size={12} /> Word
                    </button>
                  </div>
                </div>
                <MarkdownView content={explanation.markdown_narrative} />
              </div>
            )}

            <div className="table-wrap" style={{ maxHeight: 360 }}>
              <table className="data-table">
                <thead>
                  <tr>
                    {(anomData?.columns || []).map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(anomData?.anomalies || []).slice(0, 40).map((row, ri) => (
                    <tr key={ri}>
                      {anomData.columns.map((c) => (
                        <td key={c} className="num">
                          {c === "anomaly_driver" ? (
                            <span className="tag tag-red">{String(row[c])}</span>
                          ) : (
                            String(row[c] ?? "")
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {section === "agent" && (
        <div className="reading-column">
          <div className="metric-strip cols-4">
            {[
              ["inspect_schema", "Column metadata & samples"],
              ["query_data", "Sandboxed pandas execution"],
              ["detect_anomalies", "Isolation Forest slice scan"],
              ["visualize_result", "Interactive chart builder"],
            ].map(([name, desc]) => (
              <div key={name} className="metric-cell">
                <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink)" }}>
                  {name}
                </span>
                <span className="metric-note">{desc}</span>
              </div>
            ))}
          </div>

          <form
            className="composer-box"
            onSubmit={(e) => {
              e.preventDefault();
              runAgent();
            }}
          >
            <textarea
              className="composer-textarea"
              rows={2}
              value={agentQuestion}
              onChange={(e) => setAgentQuestion(e.target.value)}
              placeholder="Give the agent a multi-step investigation (e.g., find the worst-margin category, scan its anomalies, and chart the sub-categories)..."
              disabled={agentRunning}
            />
            <div className="composer-footer">
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>Step budget</span>
                <select
                  className="select-compact"
                  value={maxSteps}
                  onChange={(e) => setMaxSteps(Number(e.target.value))}
                >
                  {[3, 4, 5, 6].map((n) => (
                    <option key={n} value={n}>
                      {n} steps
                    </option>
                  ))}
                </select>
              </div>
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={agentRunning || !agentQuestion.trim()}
                style={{ padding: "6px 14px" }}
              >
                {agentRunning ? <Loader2 size={13} className="spin" /> : <CornerDownLeft size={13} />}
                Run agent
              </button>
            </div>
          </form>

          {!agentResult && !agentRunning && (
            <div className="starter-grid">
              {AGENT_STARTERS.map((q, i) => (
                <button
                  key={i}
                  type="button"
                  className="starter-item"
                  disabled={agentRunning}
                  onClick={() => runAgent(q)}
                >
                  {q}
                </button>
              ))}
            </div>
          )}

          {agentRunning && (
            <div className="status-run">
              <Loader2 size={15} className="spin" />
              <span>
                Running tool loop · <strong className="mono">{agentElapsed}s</strong>
              </span>
            </div>
          )}

          {agentError && (
            <div className="notice notice-error">
              <span>{agentError}</span>
            </div>
          )}

          {agentResult && !agentRunning && (
            <article className="memo-card">
              <div style={{ marginBottom: 14 }}>
                <h2 className="memo-question">{agentResult.question}</h2>
                <div className="memo-meta">
                  <span className="tag tag-teal">{agentResult.react_steps?.length || 0} tool steps</span>
                  <span className="mono">{agentResult.total_elapsed_s}s</span>
                </div>
              </div>

              <MarkdownView content={agentResult.answer_markdown} />

              {agentResult.chart_figure && (
                <div style={{ marginTop: 16 }}>
                  <PlotlyChart figure={agentResult.chart_figure} height={380} />
                  {agentResult.caption && <div className="chart-caption">{agentResult.caption}</div>}
                </div>
              )}

              <details className="disclosure" open>
                <summary>Reasoning trace ({agentResult.react_steps?.length || 0} steps)</summary>
                <div className="disclosure-body">
                  {(agentResult.react_steps || []).map((step) => (
                    <div key={step.step_number} className="trace-step">
                      <div className="trace-step-head">
                        <span>Step {step.step_number}</span>
                        <span className="tag tag-teal mono">{step.action}</span>
                        <span className="mono" style={{ color: "var(--ink-muted)", fontWeight: 400 }}>
                          {step.elapsed_seconds}s
                        </span>
                      </div>
                      {step.thought && (
                        <div style={{ fontSize: 12.5, color: "var(--ink-secondary)", marginBottom: 5 }}>
                          {step.thought}
                        </div>
                      )}
                      {step.action_input && <pre className="code-block">{step.action_input}</pre>}
                      <div style={{ marginTop: 6 }}>
                        <MarkdownView content={step.observation} />
                      </div>
                    </div>
                  ))}
                </div>
              </details>
            </article>
          )}
        </div>
      )}
    </>
  );
}
