import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Brain,
  Download,
  FileText,
  Loader2,
  Radar,
  Send,
  Sparkles,
  Wrench,
} from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import PlotlyChart from "../components/PlotlyChart";

const REACT_DEMOS = [
  "Find which product category has the lowest profit margin, inspect its anomalies using detect_anomalies, and visualize sub-category profitability.",
  "Compare revenue growth across regions from 2011 to 2014, identify the fastest growing market, and chart the trend.",
  "Investigate whether high-discount orders in EMEA or Southeast Asia are driving severe losses and visualize the worst sub-categories.",
];

/**
 * Task D3 (ML/Statistical Anomaly Detection) & Task D4 (Custom Multi-Turn ReAct Workbench).
 */
export default function AdvancedLabView({ filters, llmConfig, sessionId, onOpenLlmModal }) {
  const [subTab, setSubTab] = useState("d3");

  // D3 State
  const [method, setMethod] = useState("isolation_forest");
  const [contamination, setContamination] = useState(0.02);
  const [zThreshold, setZThreshold] = useState(3.0);
  const [topN, setTopN] = useState(5);
  const [anomData, setAnomData] = useState(null);
  const [anomLoading, setAnomLoading] = useState(true);
  const [explaining, setExplaining] = useState(false);
  const [explainElapsed, setExplainElapsed] = useState("0.0");
  const [explanation, setExplanation] = useState(null);
  const [anomError, setAnomError] = useState(null);

  // D4 State
  const [reactQuestion, setReactQuestion] = useState("");
  const [maxSteps, setMaxSteps] = useState(5);
  const [reactRunning, setReactRunning] = useState(false);
  const [reactElapsed, setReactElapsed] = useState("0.0");
  const [reactResult, setReactResult] = useState(null);
  const [reactError, setReactError] = useState(null);

  const filtersKey = JSON.stringify(filters);

  useEffect(() => {
    let active = true;
    setAnomLoading(true);
    setAnomError(null);
    api
      .detectAnomalies({ filters, method, contamination, zThreshold })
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
  }, [filtersKey, method, contamination, zThreshold]);

  useEffect(() => {
    if (!explaining) return;
    const t0 = Date.now();
    const timer = setInterval(() => setExplainElapsed(((Date.now() - t0) / 1000).toFixed(1)), 100);
    return () => clearInterval(timer);
  }, [explaining]);

  useEffect(() => {
    if (!reactRunning) return;
    const t0 = Date.now();
    const timer = setInterval(() => setReactElapsed(((Date.now() - t0) / 1000).toFixed(1)), 100);
    return () => clearInterval(timer);
  }, [reactRunning]);

  const handleExplainAnomalies = async () => {
    setAnomError(null);
    setExplaining(true);
    setExplainElapsed("0.0");
    try {
      const res = await api.explainAnomalies({
        filters,
        method,
        contamination,
        zThreshold,
        topN,
        llm: llmConfig,
      });
      setExplanation(res);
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
      title: `ML Anomaly Detection Report (${method})`,
      narrativeMarkdown: explanation.markdown_narrative,
      filters,
      charts: anomData.scatter_figure ? [{ caption: "Sales vs. Profit Anomaly Map", figure: anomData.scatter_figure }] : [],
      resultRows: (anomData.anomalies || []).slice(0, 15),
      llmLabel: `${llmConfig.provider} / ${llmConfig.model}`,
      filename: "anomaly_detection_report",
    });
  };

  const runReact = async (qOverride) => {
    const q = (qOverride ?? reactQuestion).trim();
    if (!q || reactRunning) return;
    setReactQuestion(q);
    setReactError(null);
    setReactRunning(true);
    setReactElapsed("0.0");
    try {
      const res = await api.assistantQuery({
        question: q,
        mode: "react",
        sessionId: `${sessionId}-lab`,
        filters,
        llm: llmConfig,
        maxSteps,
      });
      setReactResult(res);
    } catch (err) {
      setReactError(err.message);
    } finally {
      setReactRunning(false);
    }
  };

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div className="segmented" style={{ padding: 4 }}>
          <button type="button" className={subTab === "d3" ? "active" : ""} onClick={() => setSubTab("d3")}>
            <Radar size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
            D3: ML Anomaly Detection Studio
          </button>
          <button type="button" className={subTab === "d4" ? "active" : ""} onClick={() => setSubTab("d4")}>
            <Brain size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
            D4: Multi-Turn ReAct Reasoning Lab
          </button>
        </div>

        {!llmConfig.api_key && llmConfig.provider !== "ollama" && (
          <button type="button" className="btn btn-sm" onClick={onOpenLlmModal}>
            <Sparkles size={13} /> Configure AI Key for Explanations & ReAct
          </button>
        )}
      </div>

      {subTab === "d3" && (
        <>
          {/* Controls */}
          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">ML & Statistical Anomaly Detection (Task D3)</h3>
                <p className="card-subtitle">
                  Flags abnormal high-loss, extreme-discount, or bulk orders using Isolation Forest, Z-Score, or IQR
                </p>
              </div>
              <div className="segmented">
                {[
                  ["isolation_forest", "Isolation Forest (ML)"],
                  ["zscore", "Z-Score"],
                  ["iqr", "2.0×IQR"],
                ].map(([k, lbl]) => (
                  <button key={k} type="button" className={method === k ? "active" : ""} onClick={() => setMethod(k)}>
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid-3" style={{ alignItems: "center" }}>
              <div className="form-field">
                <label>Isolation Forest Contamination: {(contamination * 100).toFixed(1)}%</label>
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
                <label>Z-Score Threshold: {zThreshold.toFixed(2)}σ</label>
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
                <label>Top Anomalies for AI Explanation: {topN}</label>
                <input
                  type="range"
                  min={3}
                  max={10}
                  step={1}
                  value={topN}
                  onChange={(e) => setTopN(Number(e.target.value))}
                />
              </div>
            </div>
          </div>

          {/* KPI Strip */}
          {anomData && (
            <div className="kpi-grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
              <div className="kpi-card">
                <div className="kpi-top">Rows Scanned</div>
                <div className="kpi-value">{anomData.total_rows.toLocaleString()}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-top">Flagged Anomalies</div>
                <div className="kpi-value" style={{ color: "#dc2626" }}>
                  {anomData.anomaly_count.toLocaleString()}
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-top">Anomaly Rate</div>
                <div className="kpi-value">{anomData.anomaly_pct}%</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-top">Detection Latency</div>
                <div className="kpi-value">{anomData.elapsed_ms} ms</div>
              </div>
            </div>
          )}

          {/* Charts */}
          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Anomaly Map: Sales vs. Profit</h3>
                {anomData?.scatter_figure && (
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() =>
                        api.downloadChart({ figure: anomData.scatter_figure, format: "png", filename: "anomaly_map" })
                      }
                    >
                      PNG
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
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
                  <Loader2 size={18} className="spin" /> Running anomaly detector...
                </div>
              ) : (
                <PlotlyChart figure={anomData?.scatter_figure} height={420} />
              )}
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Flagged Anomalies by Business Driver</h3>
              </div>
              {anomLoading ? (
                <div className="loading-box">
                  <Loader2 size={18} className="spin" /> Analyzing drivers...
                </div>
              ) : (
                <PlotlyChart figure={anomData?.drivers_figure} height={420} />
              )}
            </div>
          </div>

          {/* LLM Explanation Box */}
          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">AI Business Anomaly Explanation</h3>
                <p className="card-subtitle">
                  Sends the top {topN} highest-severity flagged orders and category baselines to the LLM for business root-cause diagnosis
                </p>
              </div>
              <button
                type="button"
                className="btn btn-primary"
                disabled={explaining || anomLoading}
                onClick={handleExplainAnomalies}
              >
                {explaining ? <Loader2 size={15} className="spin" /> : <Sparkles size={15} />}
                Explain Top {topN} Anomalies with AI
              </button>
            </div>

            {explaining && (
              <div className="thinking-banner" style={{ marginBottom: 12 }}>
                <Loader2 size={18} className="spin" />
                <span>
                  Synthesizing business explanations — <strong>{explainElapsed}s</strong> elapsed
                </span>
              </div>
            )}

            {anomError && (
              <div className="alert alert-error" style={{ marginBottom: 12 }}>
                <AlertCircle size={16} />
                <span>{anomError}</span>
              </div>
            )}

            {explanation && !explaining && (
              <div style={{ padding: 16, borderRadius: 12, border: "1px solid #cbd5e1", background: "#fafcff", marginBottom: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                  <span className="pill pill-green">
                    Generated in {explanation.elapsed_seconds}s · {explanation.model}
                  </span>
                  <div style={{ display: "flex", gap: 8 }}>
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

            <h4 style={{ margin: "12px 0 8px", fontSize: 14 }}>Top Flagged Anomalous Orders</h4>
            <div className="table-wrap" style={{ maxHeight: 340 }}>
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
                        <td key={c}>
                          {c === "anomaly_driver" ? (
                            <span className="pill pill-red">{String(row[c])}</span>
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
          </div>
        </>
      )}

      {subTab === "d4" && (
        <>
          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Custom ReAct Agent Architecture (4 Domain Tools — Built From Scratch)</h3>
                <p className="card-subtitle">
                  Iterative Thought → Action → Observation loop deciding dynamically whether to inspect schema, query data, detect anomalies, or visualize
                </p>
              </div>
            </div>

            <div className="kpi-grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))", marginBottom: 16 }}>
              {[
                ["inspect_schema", "Checks exact column types, ranges & distinct values"],
                ["query_data", "Executes AST-audited sandboxed pandas analytics code"],
                ["detect_anomalies", "Runs Isolation Forest ML detector on requested slices"],
                ["visualize_result", "Configures an interactive Plotly chart for the answer"],
              ].map(([tool, desc]) => (
                <div key={tool} className="kpi-card" style={{ background: "#f8fafc" }}>
                  <div style={{ fontWeight: 700, fontSize: 13, color: "#1e3a8a", display: "flex", gap: 6, alignItems: "center" }}>
                    <Wrench size={14} /> <code>{tool}</code>
                  </div>
                  <div style={{ fontSize: 12, color: "#475569", marginTop: 4 }}>{desc}</div>
                </div>
              ))}
            </div>

            <div className="prompt-chips" style={{ marginBottom: 14 }}>
              {REACT_DEMOS.map((demo, i) => (
                <button
                  key={i}
                  type="button"
                  className="prompt-chip"
                  disabled={reactRunning}
                  onClick={() => runReact(demo)}
                >
                  Multi-Step Demo #{i + 1}: {demo.slice(0, 62)}...
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                runReact();
              }}
              style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}
            >
              <input
                type="text"
                className="chat-input"
                value={reactQuestion}
                onChange={(e) => setReactQuestion(e.target.value)}
                placeholder="Ask a multi-step analytical question requiring multiple tool calls..."
                disabled={reactRunning}
              />
              <select
                value={maxSteps}
                onChange={(e) => setMaxSteps(Number(e.target.value))}
                style={{ padding: "11px 12px", borderRadius: 10, border: "1px solid #cbd5e1", fontSize: 13 }}
              >
                {[3, 4, 5, 6].map((n) => (
                  <option key={n} value={n}>
                    Max {n} steps
                  </option>
                ))}
              </select>
              <button type="submit" className="btn btn-primary" style={{ padding: "12px 18px" }} disabled={reactRunning || !reactQuestion.trim()}>
                {reactRunning ? <Loader2 size={15} className="spin" /> : <Send size={15} />}
                Run ReAct Agent
              </button>
            </form>
          </div>

          {reactRunning && (
            <div className="thinking-banner">
              <Loader2 size={18} className="spin" />
              <span>
                Executing multi-turn ReAct tool loop — <strong>{reactElapsed}s</strong> elapsed
              </span>
            </div>
          )}

          {reactError && (
            <div className="alert alert-error">
              <AlertCircle size={16} />
              <span>{reactError}</span>
            </div>
          )}

          {reactResult && !reactRunning && (
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">
                    Final Synthesis ({reactResult.react_steps?.length || 0} steps · {reactResult.total_elapsed_s}s)
                  </h3>
                  <p className="card-subtitle">{reactResult.question}</p>
                </div>
              </div>

              <MarkdownView content={reactResult.answer_markdown} />

              {reactResult.chart_figure && (
                <div style={{ marginTop: 16 }}>
                  <PlotlyChart figure={reactResult.chart_figure} height={380} />
                  {reactResult.caption && <div className="chart-caption">{reactResult.caption}</div>}
                </div>
              )}

              <details className="accordion" open>
                <summary>Collapsible Reasoning Chain Debug Panel ({reactResult.react_steps?.length || 0} steps)</summary>
                <div className="accordion-body">
                  {(reactResult.react_steps || []).map((step) => (
                    <div key={step.step_number} className="react-step">
                      <div className="react-step-head">
                        <span>Step {step.step_number}</span>
                        <span className="pill pill-blue">{step.action}</span>
                        <span className="pill">{step.elapsed_seconds}s</span>
                      </div>
                      {step.thought && (
                        <div style={{ fontSize: 12.5, marginBottom: 6 }}>
                          <strong>Thought:</strong> {step.thought}
                        </div>
                      )}
                      {step.action_input && <pre className="code-block">{step.action_input}</pre>}
                      <div style={{ fontSize: 12.3, color: "#334155", marginTop: 6 }}>
                        <strong>Observation:</strong>
                        <MarkdownView content={step.observation} />
                      </div>
                    </div>
                  ))}
                </div>
              </details>
            </div>
          )}
        </>
      )}
    </>
  );
}
