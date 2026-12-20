import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Bot,
  Code2,
  Download,
  FileText,
  History,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
  Wrench,
} from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import PlotlyChart from "../components/PlotlyChart";

const SAMPLE_PROMPTS = [
  "Which region has the highest total revenue and average margin?",
  "Show yearly turnover and earnings trends from 2011 to 2014.",
  "Compare top 8 sub-categories by net profit and average promo discount.",
  "Break down that top region by product category and show profit margin.",
  "Is there a correlation between discount and profit across orders?",
];

/**
 * Task B2/B4/B5 + Task C3/C4 + Task D4 — Conversational AI Analytics Assistant.
 */
export default function AssistantView({
  filters,
  llmConfig,
  sessionId,
  history,
  setHistory,
  memoryTurns,
  setMemoryTurns,
  onOpenLlmModal,
}) {
  const [mode, setMode] = useState("pipeline");
  const [question, setQuestion] = useState("");
  const [running, setRunning] = useState(false);
  const [elapsedSec, setElapsedSec] = useState("0.0");
  const [error, setError] = useState(null);
  const [exportKey, setExportKey] = useState(null);

  useEffect(() => {
    if (!running) return;
    const t0 = Date.now();
    const timer = setInterval(() => {
      setElapsedSec(((Date.now() - t0) / 1000).toFixed(1));
    }, 100);
    return () => clearInterval(timer);
  }, [running]);

  const askQuestion = async (qText) => {
    const clean = (qText ?? question).trim();
    if (!clean || running) return;
    setError(null);
    setRunning(true);
    setElapsedSec("0.0");
    setQuestion("");

    try {
      const res = await api.assistantQuery({
        question: clean,
        mode,
        sessionId,
        filters,
        llm: llmConfig,
      });
      setMemoryTurns(res.memory_turns ?? memoryTurns);
      setHistory((prev) => [
        {
          ...res,
          id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
          overrideType: "auto",
        },
        ...prev,
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const handleReset = async () => {
    try {
      await api.resetSession(sessionId);
    } catch {
      // Ignore network reset error
    }
    setMemoryTurns(0);
    setHistory([]);
    setError(null);
  };

  const handleOverrideChart = async (entryId, nextType) => {
    const target = history.find((h) => h.id === entryId);
    if (!target || !target.result_rows?.length) return;
    try {
      const res = await api.rechart({
        rows: target.result_rows,
        overrideType: nextType,
        title: `AI Chart: ${target.question.slice(0, 72)}`,
      });
      setHistory((prev) =>
        prev.map((item) =>
          item.id === entryId
            ? {
                ...item,
                overrideType: nextType,
                rendered_chart_type: res.rendered_chart_type,
                chart_figure: res.chart_figure,
              }
            : item
        )
      );
    } catch (err) {
      setError(err.message);
    }
  };

  const handleReportDownload = async (entry, format) => {
    const key = `${entry.id}-${format}`;
    setExportKey(key);
    try {
      await api.downloadReport({
        format,
        title: "AI Analytical Assistant Report",
        question: entry.question,
        narrativeMarkdown: entry.answer_markdown,
        filters,
        charts: entry.chart_figure ? [{ caption: entry.caption, figure: entry.chart_figure }] : [],
        resultRows: entry.result_rows || [],
        llmLabel: `${llmConfig.provider} / ${llmConfig.model}`,
        filename: `ai_query_report`,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setExportKey(null);
    }
  };

  const handleChartDownload = async (entry, format) => {
    if (!entry.chart_figure) return;
    const key = `${entry.id}-chart-${format}`;
    setExportKey(key);
    try {
      await api.downloadChart({
        figure: entry.chart_figure,
        format,
        filename: "ai_generated_chart",
      });
    } finally {
      setExportKey(null);
    }
  };

  const needsConfig = !llmConfig.api_key && llmConfig.provider !== "ollama";

  return (
    <>
      {/* Composer Card */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <Sparkles size={18} color="#2563eb" />
              Natural Language Analytics Assistant
            </h3>
            <p className="card-subtitle">
              Ask plain-English questions, inspect sandboxed generated code, override auto-selected charts, and export PDF/Word reports
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <div className="segmented">
              <button
                type="button"
                className={mode === "pipeline" ? "active" : ""}
                onClick={() => setMode("pipeline")}
              >
                3-Phase Pipeline (B2)
              </button>
              <button
                type="button"
                className={mode === "react" ? "active" : ""}
                onClick={() => setMode("react")}
              >
                ReAct Agent (D4)
              </button>
            </div>

            <span className="pill pill-blue">
              <History size={12} /> Memory: {memoryTurns} / 5 turns
            </span>

            <button type="button" className="btn btn-sm" onClick={handleReset}>
              <RotateCcw size={13} /> Reset Session
            </button>
          </div>
        </div>

        {needsConfig && (
          <div className="alert alert-warn" style={{ marginBottom: 14, justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <AlertCircle size={16} />
              <span>Connect an LLM API key (OpenAI, Anthropic, Groq, Gemini) or local Ollama to run live AI queries.</span>
            </div>
            <button type="button" className="btn btn-sm btn-primary" onClick={onOpenLlmModal}>
              Configure AI
            </button>
          </div>
        )}

        <form
          className="chat-input-bar"
          onSubmit={(e) => {
            e.preventDefault();
            askQuestion();
          }}
        >
          <input
            type="text"
            className="chat-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask anything about the filtered Global Superstore dataset (e.g., Which country has the highest profit margin?)"
            disabled={running}
          />
          <button type="submit" className="btn btn-primary" style={{ padding: "12px 20px" }} disabled={running || !question.trim()}>
            {running ? <Loader2 size={16} className="spin" /> : <Send size={15} />}
            Ask AI
          </button>
        </form>

        <div style={{ marginTop: 12 }}>
          <div style={{ fontSize: 11.5, fontWeight: 600, color: "#64748b", marginBottom: 7 }}>
            Quick Examples (supports synonyms like revenue, turnover, promo, market, plus follow-up questions):
          </div>
          <div className="prompt-chips">
            {SAMPLE_PROMPTS.map((p) => (
              <button
                key={p}
                type="button"
                className="prompt-chip"
                disabled={running}
                onClick={() => askQuestion(p)}
              >
                {p}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Live Elapsed-Time Indicator (Task B5) */}
      {running && (
        <div className="thinking-banner">
          <Loader2 size={19} className="spin" />
          <span>
            {mode === "react"
              ? "Running Multi-Turn ReAct Reasoning Agent..."
              : "Executing 3-Phase Schema-Aware NL Pipeline (Code Gen -> AST Sandbox -> Analysis)..."}{" "}
            — <strong>{elapsedSec}s</strong> elapsed
          </span>
        </div>
      )}

      {error && (
        <div className="alert alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* Conversation History */}
      {history.length === 0 && !running && (
        <div className="card" style={{ textAlign: "center", padding: "46px 24px", color: "#64748b" }}>
          <Bot size={36} color="#94a3b8" style={{ marginBottom: 10 }} />
          <div style={{ fontSize: 15, fontWeight: 700, color: "#0f172a", marginBottom: 6 }}>
            Ready for Natural Language Analytics
          </div>
          <p style={{ maxWidth: 560, margin: "0 auto", fontSize: 13 }}>
            Click any sample prompt above or type your own question. Your last 5 interactions are retained in memory
            so you can ask natural follow-ups like <em>"Break that down by category"</em>.
          </p>
        </div>
      )}

      {history.map((entry, idx) => (
        <div key={entry.id} className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <span className="pill pill-blue">{entry.mode === "react" ? "ReAct Agent" : "3-Phase Pipeline"}</span>
                {entry.question}
              </h3>
              <p className="card-subtitle">
                Completed in <strong>{entry.total_elapsed_s}s</strong>
                {entry.retried && " · Auto-retry recovered execution error"}
                {entry.identified_columns?.length > 0 && ` · Matched columns: ${entry.identified_columns.join(", ")}`}
              </p>
            </div>

            <div style={{ display: "flex", gap: 7, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!exportKey}
                onClick={() => handleReportDownload(entry, "pdf")}
              >
                {exportKey === `${entry.id}-pdf` ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
                PDF Report
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!exportKey}
                onClick={() => handleReportDownload(entry, "docx")}
              >
                {exportKey === `${entry.id}-docx` ? <Loader2 size={12} className="spin" /> : <FileText size={12} />}
                Word (.docx)
              </button>
            </div>
          </div>

          {entry.truncated_warning && (
            <div className="alert alert-warn" style={{ marginBottom: 12 }}>
              Response reached token limit (`finish_reason=length`). Consider narrowing your question.
            </div>
          )}

          <MarkdownView content={entry.answer_markdown} />

          {/* Task C3: Auto-Selected Interactive Chart + Override + 1-Sentence Caption */}
          {entry.result_rows?.length > 0 && (
            <div style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid #e2e8f0" }}>
              <div className="card-header" style={{ marginBottom: 10 }}>
                <div style={{ fontSize: 12.5, color: "#475569" }}>
                  <strong>AI Auto-Selection:</strong>{" "}
                  <span className="pill pill-green">{(entry.recommended_chart_type || "table").toUpperCase()}</span>{" "}
                  <span>{entry.chart_reason}</span>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <div className="segmented">
                    {["auto", "bar", "line", "scatter", "table"].map((ct) => (
                      <button
                        key={ct}
                        type="button"
                        className={(entry.overrideType || "auto") === ct ? "active" : ""}
                        onClick={() => handleOverrideChart(entry.id, ct)}
                      >
                        {ct[0].toUpperCase() + ct.slice(1)}
                      </button>
                    ))}
                  </div>

                  {entry.chart_figure && (
                    <>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={!!exportKey}
                        onClick={() => handleChartDownload(entry, "png")}
                      >
                        PNG
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={!!exportKey}
                        onClick={() => handleChartDownload(entry, "svg")}
                      >
                        SVG
                      </button>
                    </>
                  )}
                </div>
              </div>

              {entry.chart_figure ? (
                <PlotlyChart figure={entry.chart_figure} height={380} />
              ) : (
                <div className="table-wrap" style={{ maxHeight: 320 }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        {entry.result_columns.map((c) => (
                          <th key={c}>{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {entry.result_rows.slice(0, 30).map((row, ri) => (
                        <tr key={ri}>
                          {entry.result_columns.map((c) => (
                            <td key={c}>{String(row[c] ?? "")}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {entry.caption && <div className="chart-caption">AI Caption: {entry.caption}</div>}

              {entry.chart_figure && (
                <details className="accordion">
                  <summary>View Underlying Result Data Table ({entry.result_rows.length} rows)</summary>
                  <div className="accordion-body">
                    <div className="table-wrap" style={{ maxHeight: 280 }}>
                      <table className="data-table">
                        <thead>
                          <tr>
                            {entry.result_columns.map((c) => (
                              <th key={c}>{c}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {entry.result_rows.slice(0, 30).map((row, ri) => (
                            <tr key={ri}>
                              {entry.result_columns.map((c) => (
                                <td key={c}>{String(row[c] ?? "")}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </details>
              )}
            </div>
          )}

          {/* Code & Sandbox Audit Drawer (Task B2) */}
          {entry.generated_code && (
            <details className="accordion">
              <summary>
                <Code2 size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
                Generated Sandboxed Python/Pandas Code & Phase Timings
              </summary>
              <div className="accordion-body">
                {entry.retried && entry.initial_error && (
                  <div className="alert alert-info" style={{ marginBottom: 8 }}>
                    Initial error auto-corrected by single retry: <code>{entry.initial_error}</code>
                  </div>
                )}
                <pre className="code-block">{entry.generated_code}</pre>
                {entry.phase_timings_s && (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
                    {Object.entries(entry.phase_timings_s).map(([k, v]) => (
                      <span key={k} className="pill">
                        {k}: {v}s
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </details>
          )}

          {/* Collapsible ReAct Reasoning Chain Debug Panel (Task D4) */}
          {entry.react_steps?.length > 0 && (
            <details className="accordion" open={idx === 0}>
              <summary>
                <Wrench size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
                ReAct Reasoning Chain Debug Panel ({entry.react_steps.length} steps)
              </summary>
              <div className="accordion-body">
                {entry.react_steps.map((step) => (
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
          )}
        </div>
      ))}
    </>
  );
}
