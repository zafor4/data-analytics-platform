import useWorkspaceState from "../useWorkspaceState";
import React, { useEffect, useState } from "react";
import { ArrowUpRight, ChartNoAxesCombined, CornerDownLeft, Download, FileText, Globe2, Layers, Loader2, Package, RotateCcw, Sparkles } from "lucide-react";
import { api } from "../api";
import MarkdownView from "../components/MarkdownView";
import PlotlyChart from "../components/PlotlyChart";

const STARTER_QUESTIONS = [
  [Globe2, "Regional sales", "Which region leads in revenue, and what is its profit margin?"],
  [ChartNoAxesCombined, "Yearly trends", "Show total revenue and profit by year."],
  [Package, "Product mix", "Rank the top eight sub-categories by profit and show their average discount."],
  [Layers, "Customer segments", "Compare units sold and total sales across customer segments."],
];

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
  const [mode, setMode] = useWorkspaceState("mode", "pipeline");
  const [question, setQuestion] = useWorkspaceState("question", "");
  const [running, setRunning] = useState(false);
  const [elapsedSec, setElapsedSec] = useState("0.0");
  const [error, setError] = useState(null);
  const [exportKey, setExportKey] = useState(null);

  useEffect(() => {
    if (!running) return;
    const t0 = Date.now();
    const timer = setInterval(() => setElapsedSec(((Date.now() - t0) / 1000).toFixed(1)), 100);
    return () => clearInterval(timer);
  }, [running]);

  const askQuestion = async (qText) => {
    const clean = (qText ?? question).trim();
    if (!clean || running) return;
    if (!llmConfig.is_configured) { setQuestion(clean); onOpenLlmModal(); return; }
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
          filters,
          modelLabel: [llmConfig.provider, llmConfig.model].join(" / "),
          id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
          overrideType: "auto",
        },
        ...prev,
      ]);
    } catch (err) {
      setQuestion(clean);
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const handleReset = async () => {
    try {
      await api.resetSession(sessionId);
    } catch (err) {
      setError(err.message);
      return;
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
        title: target.question.slice(0, 72),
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
        title: "Analytical Memo",
        question: entry.question,
        narrativeMarkdown: entry.answer_markdown,
        filters: entry.filters,
        charts: entry.chart_figure ? [{ caption: entry.caption, figure: entry.chart_figure }] : [],
        resultRows: entry.result_rows || [],
        llmLabel: entry.modelLabel,
        filename: "analytical_memo",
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
        filename: "query_chart",
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setExportKey(null);
    }
  };

  const needsConfig = !llmConfig.is_configured;

  return (
    <div className="reading-column">
      {needsConfig && (
        <div className="notice notice-warn">
          <span>No language model key configured. Connect OpenAI, Claude, Groq, or local Ollama to run queries.</span>
          <button type="button" className="btn btn-sm btn-primary" onClick={onOpenLlmModal}>
            Connect model
          </button>
        </div>
      )}

      {/* Document-Style Composer */}
      <form
        className="composer-box"
        onSubmit={(e) => {
          e.preventDefault();
          askQuestion();
        }}
      >
        <div className="query-context">
          <Sparkles size={16} aria-hidden="true"/>
          <strong>{mode === "react" ? "Multi-step analysis" : "Data question"}</strong>
          <span>{filters.year_min} – {filters.year_max} · Current filters</span>
        </div>
        <textarea
          aria-label="Analytics question"
          className="composer-textarea"
          rows={2}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              askQuestion();
            }
          }}
          placeholder="Which product categories earn the most profit?"
          disabled={running}
        />

        <div className="composer-footer">
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <div className="segmented">
              <button
                type="button"
                className={mode === "pipeline" ? "active" : ""}
                aria-pressed={mode === "pipeline"}
                disabled={running}
                onClick={() => setMode("pipeline")}
              >
                Direct query
              </button>
              <button
                type="button"
                className={mode === "react" ? "active" : ""}
                aria-pressed={mode === "react"}
                disabled={running}
                onClick={() => setMode("react")}
              >
                Multi-step agent
              </button>
            </div>

            <span className="mono" style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>
              Context {memoryTurns}/5
            </span>

            {history.length > 0 && (
              <button type="button" className="btn btn-sm btn-quiet" disabled={running} onClick={handleReset}>
                <RotateCcw size={12} /> Clear session
              </button>
            )}
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-sm"
            disabled={running || !question.trim()}
            style={{ padding: "6px 14px" }}
          >
            {running ? <Loader2 size={13} className="spin" /> : <CornerDownLeft size={13} />}
            Run query
          </button>
        </div>
      </form>
      <div className="query-hint">
        <span>{mode === "react" ? "The agent can inspect fields, query sales, flag anomalies and make a chart." :
          "Ask a question or follow up on one of your last five answers."}</span>
        <span>Enter to run · Shift + Enter for a new line</span>
      </div>

      {/* Starter Questions (only prominent before first query, compact otherwise) */}
      {history.length === 0 && !running && (
        <div>
          <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-muted)", marginBottom: 8 }}>
            Select a question to run it
          </div>
          <div className="starter-grid">
            {STARTER_QUESTIONS.map(([Icon, label, q]) => (
              <button
                key={q}
                type="button"
                className="starter-item"
                disabled={running}
                onClick={() => askQuestion(q)}
              >
                <strong><Icon size={17} aria-hidden="true"/>{label}<ArrowUpRight size={15} aria-hidden="true"/></strong>
                <span>{q}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {running && (
        <div className="status-run" role="status">
          <Loader2 size={15} className="spin" />
          <span>
            {mode === "react" ? "Running multi-step agent..." : "Generating query & analyzing results..."} ·{" "}
            <strong className="mono">{elapsedSec}s</strong>
          </span>
        </div>
      )}

      {error && (
        <div className="notice notice-error" role="alert">
          <span>{error}</span>
        </div>
      )}

      {/* Analytical Memo Stream */}
      {history.map((entry, idx) => (
        <article key={entry.id} className="memo-card">
          <div style={{ marginBottom: 14 }}>
            <h2 className="memo-question">{entry.question}</h2>
            <div className="memo-meta">
              <span className="tag">{entry.mode === "react" ? "Multi-step agent" : "Direct query"}</span>
              <span className="mono">{entry.total_elapsed_s}s</span>
              {entry.retried && entry.success && <span className="tag tag-teal">Auto-corrected on retry</span>}
              {entry.identified_columns?.length > 0 && (
                <span>
                  Fields: <span className="mono">{entry.identified_columns.join(", ")}</span>
                </span>
              )}
            </div>
          </div>

          {entry.truncated_warning && (
            <div className="notice notice-warn" style={{ marginBottom: 12 }}>
              <span>Output reached the token limit (finish_reason=length).</span>
            </div>
          )}

          {entry.success === false ? (
            <div className="notice notice-error" role="alert">
              <span>{entry.error_message || "The model could not finish this analysis."}</span>
              <button type="button" className="btn btn-sm" disabled={running} onClick={() => {
                setQuestion(entry.question);
                setMode(entry.mode);
                document.querySelector(".composer-textarea")?.focus();
              }}>Edit question</button>
            </div>
          ) : <MarkdownView content={entry.answer_markdown} />}

          {/* Result Visualization + Manual Override */}
          {entry.success !== false && entry.result_rows?.length > 0 && (
            <div style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid var(--border)" }}>
              <div className="panel-header" style={{ marginBottom: 10 }}>
                <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                  Auto-selected <strong style={{ color: "var(--ink)" }}>{entry.recommended_chart_type}</strong> ·{" "}
                  {entry.chart_reason}
                </span>

                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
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
                        className="btn btn-sm btn-quiet"
                        disabled={!!exportKey}
                        onClick={() => handleChartDownload(entry, "png")}
                      >
                        PNG
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm btn-quiet"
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
                <PlotlyChart figure={entry.chart_figure} height={370} />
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
                      {entry.result_rows.map((row, ri) => (
                        <tr key={ri}>
                          {entry.result_columns.map((c) => (
                            <td key={c} className="num">
                              {String(row[c] ?? "")}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {entry.caption && <div className="chart-caption">{entry.caption}</div>}

              {entry.chart_figure && (
                <details className="disclosure">
                  <summary>Result table ({entry.result_rows.length} rows)</summary>
                  <div className="disclosure-body">
                    <div className="table-wrap" style={{ maxHeight: 260 }}>
                      <table className="data-table">
                        <thead>
                          <tr>
                            {entry.result_columns.map((c) => (
                              <th key={c}>{c}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {entry.result_rows.map((row, ri) => (
                            <tr key={ri}>
                              {entry.result_columns.map((c) => (
                                <td key={c} className="num">
                                  {String(row[c] ?? "")}
                                </td>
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

          {entry.generated_code && (
            <details className="disclosure">
              <summary>Executed pandas code &amp; phase timing</summary>
              <div className="disclosure-body">
                {entry.retried && entry.initial_error && (
                  <div className="notice" style={{ marginBottom: 8 }}>
                    <span>Initial error: {entry.initial_error}</span>
                  </div>
                )}
                <pre className="code-block">{entry.generated_code}</pre>
                {entry.phase_timings_s && (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
                    {Object.entries(entry.phase_timings_s).map(([k, v]) => (
                      <span key={k} className="tag mono">
                        {k}: {v}s
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </details>
          )}

          {entry.react_steps?.length > 0 && (
            <details className="disclosure" open={idx === 0}>
              <summary>Reasoning trace ({entry.react_steps.length} steps)</summary>
              <div className="disclosure-body">
                {entry.react_steps.map((step) => (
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
          )}

          {entry.success !== false && <div className="memo-footer">
            <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>
              {entry.filters.year_min} – {entry.filters.year_max} · {entry.modelLabel} · Original filters included
            </span>
            <div style={{ display: "flex", gap: 7 }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!exportKey}
                onClick={() => handleReportDownload(entry, "pdf")}
              >
                {exportKey === `${entry.id}-pdf` ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
                Export PDF
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!!exportKey}
                onClick={() => handleReportDownload(entry, "docx")}
              >
                {exportKey === `${entry.id}-docx` ? <Loader2 size={12} className="spin" /> : <FileText size={12} />}
                Export Word
              </button>
            </div>
          </div>}
        </article>
      ))}
    </div>
  );
}
