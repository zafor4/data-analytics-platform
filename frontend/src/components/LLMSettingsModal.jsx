import React, { useState } from "react";
import { CheckCircle2, Loader2, Sparkles, X, AlertCircle } from "lucide-react";
import { api } from "../api";

const PROVIDER_DEFAULTS = {
  openai: {
    label: "OpenAI API",
    model: "gpt-4o-mini",
    base_url: "https://api.openai.com/v1",
    needsKey: true,
  },
  anthropic: {
    label: "Anthropic Claude API",
    model: "claude-3-5-haiku-latest",
    base_url: "https://api.anthropic.com/v1",
    needsKey: true,
  },
  openai_compatible: {
    label: "OpenAI-Compatible (Groq / OpenRouter / Gemini / LM Studio)",
    model: "llama-3.3-70b-versatile",
    base_url: "https://api.groq.com/openai/v1",
    needsKey: true,
  },
  ollama: {
    label: "Local Ollama (No API Key Needed)",
    model: "qwen2.5-coder:7b",
    base_url: "http://localhost:11434",
    needsKey: false,
  },
};

export default function LLMSettingsModal({ open, llmConfig, onSave, onClose }) {
  const [draft, setDraft] = useState(llmConfig);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);

  if (!open) return null;

  const meta = PROVIDER_DEFAULTS[draft.provider] || PROVIDER_DEFAULTS.openai;

  const handleProviderChange = (provider) => {
    const def = PROVIDER_DEFAULTS[provider];
    setTestResult(null);
    setDraft({
      ...draft,
      provider,
      model: def.model,
      base_url: def.base_url,
      api_key: provider === "ollama" ? "ollama" : draft.api_key === "ollama" ? "" : draft.api_key,
    });
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testLlm(draft);
      setTestResult({
        ok: true,
        message: `Connected to ${res.provider} / ${res.model} in ${res.elapsed_seconds}s.`,
      });
    } catch (err) {
      setTestResult({ ok: false, message: err.message });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
            <Sparkles size={18} color="#2563eb" />
            <strong style={{ fontSize: 16 }}>AI Model Configuration (Task B)</strong>
          </div>
          <button type="button" className="btn btn-sm btn-ghost" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="modal-body">
          <div className="form-field">
            <label>LLM Provider</label>
            <select
              value={draft.provider}
              onChange={(e) => handleProviderChange(e.target.value)}
            >
              {Object.entries(PROVIDER_DEFAULTS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v.label}
                </option>
              ))}
            </select>
          </div>

          <div className="form-field">
            <label>Model Name</label>
            <input
              type="text"
              value={draft.model}
              onChange={(e) => setDraft({ ...draft, model: e.target.value })}
              placeholder="e.g., gpt-4o-mini"
            />
          </div>

          <div className="form-field">
            <label>Endpoint Base URL</label>
            <input
              type="text"
              value={draft.base_url}
              onChange={(e) => setDraft({ ...draft, base_url: e.target.value })}
            />
          </div>

          {meta.needsKey && (
            <div className="form-field">
              <label>API Key (kept in browser session only)</label>
              <input
                type="password"
                value={draft.api_key}
                onChange={(e) => setDraft({ ...draft, api_key: e.target.value })}
                placeholder="Paste your API key..."
              />
            </div>
          )}

          <div className="form-field">
            <label>Timeout (seconds)</label>
            <input
              type="number"
              min={10}
              max={120}
              value={draft.timeout_seconds}
              onChange={(e) => setDraft({ ...draft, timeout_seconds: Number(e.target.value) })}
            />
          </div>

          {testResult && (
            <div className={`alert ${testResult.ok ? "alert-success" : "alert-error"}`}>
              {testResult.ok ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
              <span>{testResult.message}</span>
            </div>
          )}
        </div>

        <div className="modal-footer">
          <button type="button" className="btn" onClick={handleTest} disabled={testing}>
            {testing ? <Loader2 size={14} className="spin" /> : null}
            Test Connection
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              onSave(draft);
              onClose();
            }}
          >
            Save Settings
          </button>
        </div>
      </div>
    </div>
  );
}
