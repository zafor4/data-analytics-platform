import React, { useState } from "react";
import { Loader2, X } from "lucide-react";
import { api } from "../api";

const PROVIDERS = {
  openai: {
    label: "OpenAI",
    model: "gpt-4o-mini",
    base_url: "https://api.openai.com/v1",
    needsKey: true,
  },
  anthropic: {
    label: "Anthropic Claude",
    model: "claude-3-5-haiku-latest",
    base_url: "https://api.anthropic.com/v1",
    needsKey: true,
  },
  openai_compatible: {
    label: "OpenAI-Compatible (Groq, OpenRouter, Gemini, LM Studio)",
    model: "openai/gpt-oss-120b",
    base_url: "https://api.groq.com/openai/v1",
    needsKey: true,
  },
  ollama: {
    label: "Ollama (Local)",
    model: "qwen2.5-coder:7b",
    base_url: "http://localhost:11434",
    needsKey: false,
  },
};

export default function LLMSettingsModal({ open, llmConfig, onSave, onClose, defaults }) {
  const [draft, setDraft] = useState(llmConfig);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);

  const dialog = React.useRef(null);
  React.useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);



  const meta = PROVIDERS[draft.provider] || PROVIDERS.openai;
  const hasServerKey = draft.provider === defaults.provider && defaults.is_configured &&
    draft.base_url === defaults.base_url;

  const handleProviderChange = (provider) => {
    const def = PROVIDERS[provider];
    setTestResult(null);
    setDraft({
      ...draft,
      provider,
      model: provider === defaults.provider ? defaults.model : def.model,
      base_url: provider === defaults.provider ? defaults.base_url : def.base_url,
      api_key: "",
    });
  };

  React.useEffect(() => setTestResult(null), [draft]);

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testLlm(draft);
      setTestResult({
        ok: true,
        message: `Connected to ${res.model} (${res.elapsed_seconds}s response).`,
      });
    } catch (err) {
      setTestResult({ ok: false, message: err.message });
    } finally {
      setTesting(false);
    }
  };

  return (
    <dialog ref={dialog} aria-label="Model settings" onCancel={onClose} onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <strong style={{ fontSize: 15 }}>Language Model Connection</strong>
          <button type="button" aria-label="Close settings" className="btn btn-sm btn-quiet" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="modal-body">
          <div className="form-field">
            <label htmlFor="config-provider-8">Provider</label>
            <select id="config-provider-8" value={draft.provider} onChange={(e) => handleProviderChange(e.target.value)}>
              {Object.entries(PROVIDERS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v.label}
                </option>
              ))}
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="config-model-16">Model identifier</label>
            <input id="config-model-16"
              type="text"
              className="mono"
              value={draft.model}
              onChange={(e) => setDraft({ ...draft, model: e.target.value })}
            />
          </div>

          <div className="form-field">
            <label htmlFor="config-api-12">API base URL</label>
            <input id="config-api-12"
              type="text"
              className="mono"
              value={draft.base_url}
              onChange={(e) => setDraft({ ...draft, base_url: e.target.value })}
            />
          </div>

          {meta.needsKey && (
            <div className="form-field">
              <label htmlFor="config-api-38">API key (kept in memory until refresh)</label>
            <input id="config-api-38"
                type="password"
                value={draft.api_key}
                onChange={(e) => setDraft({ ...draft, api_key: e.target.value })}
                placeholder={hasServerKey ? "Leave blank to use the server key" : "Enter your provider API key"}
              />
            </div>
          )}

          <div className="form-field">
            <label htmlFor="config-request-25">Request timeout (seconds)</label>
            <input id="config-request-25"
              type="number"
              min={10}
              max={120}
              value={draft.timeout_seconds}
              onChange={(e) => setDraft({ ...draft, timeout_seconds: Number(e.target.value) })}
            />
          </div>

          {testResult && (
            <div className={`notice ${testResult.ok ? "notice-ok" : "notice-error"}`}>
              <span>{testResult.message}</span>
            </div>
          )}
        </div>

        <div className="modal-footer">
          <button type="button" className="btn" onClick={handleTest} disabled={testing}>
            {testing && <Loader2 size={13} className="spin" />}
            Test connection
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!draft.model.trim() || !draft.base_url.trim() || draft.timeout_seconds < 10 || draft.timeout_seconds > 120}
            onClick={() => {
              onSave({...draft, is_configured: Boolean(draft.api_key || draft.provider === "ollama" || hasServerKey)});
              onClose();
            }}
          >
            Save
          </button>
        </div>
      </div>
    </dialog>
  );
}
