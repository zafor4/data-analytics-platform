/**
 * Typed REST API client and binary download helpers for the Flask backend.
 */

async function requestJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (HTTP ${res.status})`);
  }
  return data;
}

function triggerBrowserDownload(blob, filename) {
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
}

export const api = {
  bootstrap: () => requestJson("/api/bootstrap"),

  overview: (filters) =>
    requestJson("/api/overview", {
      method: "POST",
      body: JSON.stringify({ filters }),
    }),

  chart: (chartId, filters, options = {}) =>
    requestJson(`/api/charts/${chartId}`, {
      method: "POST",
      body: JSON.stringify({ filters, options }),
    }),

  async downloadChart({ chartId, figure, filters, options = {}, format = "png", filename = "chart" }) {
    const res = await fetch("/api/charts/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chart_id: chartId,
        figure,
        filters,
        options,
        format,
        filename,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `Export failed (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    triggerBrowserDownload(blob, `${filename}.${format}`);
  },

  testLlm: (llm) =>
    requestJson("/api/llm/test", {
      method: "POST",
      body: JSON.stringify({ llm }),
    }),

  presetInsight: (preset, filters, llm) =>
    requestJson("/api/insights", {
      method: "POST",
      body: JSON.stringify({ preset, filters, llm }),
    }),

  assistantQuery: ({ question, mode, sessionId, filters, llm, maxSteps = 5 }) =>
    requestJson("/api/assistant/query", {
      method: "POST",
      body: JSON.stringify({
        question,
        mode,
        session_id: sessionId,
        filters,
        llm,
        max_steps: maxSteps,
      }),
    }),

  rechart: ({ rows, overrideType, title }) =>
    requestJson("/api/assistant/rechart", {
      method: "POST",
      body: JSON.stringify({ rows, override_type: overrideType, title }),
    }),

  resetSession: (sessionId) =>
    requestJson("/api/assistant/reset", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    }),

  detectAnomalies: ({ filters, method, contamination, zThreshold, topN, offset }) =>
    requestJson("/api/anomalies/detect", {
      method: "POST",
      body: JSON.stringify({
        filters,
        method,
        contamination,
        z_threshold: zThreshold,
        offset,
        top_n: topN,
      }),
    }),

  explainAnomalies: ({ filters, method, contamination, zThreshold, topN, offset, llm }) =>
    requestJson("/api/anomalies/explain", {
      method: "POST",
      body: JSON.stringify({
        filters,
        method,
        contamination,
        z_threshold: zThreshold,
        offset,
        top_n: topN,
        llm,
      }),
    }),

  async downloadReport({
    format = "pdf",
    title,
    question,
    narrativeMarkdown,
    filters,
    charts = [],
    resultRows = [],
    llmLabel,
    includeDefaultChart = false,
    filename = "ai_analytics_report",
  }) {
    const res = await fetch("/api/export/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        format,
        title,
        question,
        narrative_markdown: narrativeMarkdown,
        filters,
        charts,
        result_rows: resultRows,
        llm_label: llmLabel,
        include_default_chart: includeDefaultChart,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `Report export failed (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    triggerBrowserDownload(blob, `${filename}.${format}`);
  },
};
