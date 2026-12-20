import React, { useEffect, useMemo, useState } from "react";
import {
  BarChart3,
  Bot,
  Database,
  FlaskConical,
  LayoutDashboard,
  Loader2,
  Settings2,
  Sparkles,
} from "lucide-react";
import { api } from "./api";
import GlobalFilterBar from "./components/GlobalFilterBar";
import LLMSettingsModal from "./components/LLMSettingsModal";
import AdvancedLabView from "./views/AdvancedLabView";
import AssistantView from "./views/AssistantView";
import ExploreView from "./views/ExploreView";
import OverviewView from "./views/OverviewView";

const NAV_ITEMS = [
  {
    id: "overview",
    label: "Overview & Quality",
    title: "Executive Overview & Data Quality",
    subtitle: "Live KPIs, raw-vs-cleaned profiling, JSON schema, and automated executive AI briefings",
    icon: LayoutDashboard,
  },
  {
    id: "explore",
    label: "Visual Exploration",
    title: "Interactive Visual Exploration Suite",
    subtitle: "8 distinct Plotly visualizations synchronized to your global filters with PNG & SVG export",
    icon: BarChart3,
    badge: "8",
  },
  {
    id: "assistant",
    label: "AI Assistant",
    title: "Natural Language Analytics Assistant",
    subtitle: "Schema-aware code generation, AST sandbox, 5-turn memory, auto-visualizations & PDF/Word export",
    icon: Bot,
    badge: "AI",
  },
  {
    id: "advanced",
    label: "Advanced Lab",
    title: "Advanced Analytics Lab (Task D)",
    subtitle: "D3 Isolation Forest Anomaly Detection & D4 Custom Multi-Turn ReAct Reasoning Agent",
    icon: FlaskConical,
    badge: "D3/D4",
  },
];

function getOrCreateSessionId() {
  let sid = sessionStorage.getItem("insightai_session_id");
  if (!sid) {
    sid = `sess-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
    sessionStorage.setItem("insightai_session_id", sid);
  }
  return sid;
}

export default function App() {
  const [activeTab, setActiveTab] = useState(() => sessionStorage.getItem("insightai_tab") || "overview");
  const [bootstrap, setBootstrap] = useState(null);
  const [bootError, setBootError] = useState(null);
  const [filters, setFilters] = useState(null);
  const [overviewData, setOverviewData] = useState(null);
  const [llmModalOpen, setLlmModalOpen] = useState(false);

  const [llmConfig, setLlmConfig] = useState(() => {
    try {
      const saved = sessionStorage.getItem("insightai_llm_config");
      if (saved) return JSON.parse(saved);
    } catch {
      // Ignore storage error
    }
    return {
      provider: "openai",
      model: "gpt-4o-mini",
      base_url: "https://api.openai.com/v1",
      api_key: "",
      timeout_seconds: 45,
    };
  });

  // Persistent session state for AI assistant across tab switches (Task C1)
  const sessionId = useMemo(() => getOrCreateSessionId(), []);
  const [assistantHistory, setAssistantHistory] = useState([]);
  const [memoryTurns, setMemoryTurns] = useState(0);

  useEffect(() => {
    sessionStorage.setItem("insightai_tab", activeTab);
  }, [activeTab]);

  useEffect(() => {
    api
      .bootstrap()
      .then((data) => {
        setBootstrap(data);
        const opts = data.filter_options;
        const defaultFilters = {
          year_min: opts.min_year,
          year_max: opts.max_year,
          markets: [...(opts.markets || [])],
          regions: [...opts.regions],
          categories: [...opts.categories],
          segments: [...opts.segments],
          ship_modes: [...opts.ship_modes],
        };
        try {
          const savedFlt = sessionStorage.getItem("insightai_filters");
          setFilters(savedFlt ? JSON.parse(savedFlt) : defaultFilters);
        } catch {
          setFilters(defaultFilters);
        }
        if (data.default_llm?.is_configured && !llmConfig.api_key) {
          setLlmConfig((prev) => ({
            ...prev,
            provider: data.default_llm.provider,
            model: data.default_llm.model,
            base_url: data.default_llm.base_url,
          }));
        }
      })
      .catch((err) => setBootError(err.message));
  }, []);

  useEffect(() => {
    if (!filters) return;
    sessionStorage.setItem("insightai_filters", JSON.stringify(filters));
    api
      .overview(filters)
      .then(setOverviewData)
      .catch(() => {});
  }, [filters]);

  const handleSaveLlm = (nextCfg) => {
    setLlmConfig(nextCfg);
    sessionStorage.setItem("insightai_llm_config", JSON.stringify(nextCfg));
  };

  const handleResetFilters = () => {
    if (!bootstrap) return;
    const opts = bootstrap.filter_options;
    setFilters({
      year_min: opts.min_year,
      year_max: opts.max_year,
      markets: [...(opts.markets || [])],
      regions: [...opts.regions],
      categories: [...opts.categories],
      segments: [...opts.segments],
      ship_modes: [...opts.ship_modes],
    });
  };

  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0];
  const aiReady =
    llmConfig.provider === "ollama" ||
    Boolean(llmConfig.api_key) ||
    Boolean(bootstrap?.default_llm?.is_configured);

  if (bootError) {
    return (
      <div style={{ padding: 40, maxWidth: 640, margin: "40px auto" }}>
        <div className="alert alert-error">
          <strong>Failed to connect to Analytics Backend:</strong> {bootError}
        </div>
      </div>
    );
  }

  if (!bootstrap || !filters) {
    return (
      <div className="loading-box" style={{ height: "100vh", flexDirection: "column" }}>
        <Loader2 size={28} className="spin" color="#2563eb" />
        <div style={{ fontWeight: 600, color: "#0f172a" }}>Loading DuckDB + PyArrow Analytics Engine...</div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      {/* Left Dark Navigation Rail */}
      <aside className="nav-rail">
        <div className="brand">
          <div className="brand-icon">
            <Sparkles size={20} />
          </div>
          <div>
            <div className="brand-title">InsightAI</div>
            <div className="brand-sub">Analytics & Visualization</div>
          </div>
        </div>

        <div className="nav-section-label">Workspace</div>
        <nav className="nav-list">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${activeTab === item.id ? "active" : ""}`}
                onClick={() => setActiveTab(item.id)}
              >
                <Icon size={17} />
                <span>{item.label}</span>
                {item.badge && <span className="nav-badge">{item.badge}</span>}
              </button>
            );
          })}
        </nav>

        <div className="rail-footer">
          <div className="dataset-pill">
            <div className="dataset-pill-title">
              <Database size={13} color="#38bdf8" />
              Global Superstore (D1)
            </div>
            <div className="dataset-pill-meta">
              {bootstrap.total_rows.toLocaleString()} orders · {bootstrap.total_columns} cols
              <br />
              DuckDB + PyArrow ({bootstrap.load_time_ms}ms)
            </div>
          </div>

          <button
            type="button"
            className="nav-item"
            style={{ background: "rgba(37, 99, 235, 0.16)", color: "#e0f2fe" }}
            onClick={() => setLlmModalOpen(true)}
          >
            <Settings2 size={16} />
            <span>AI Model Settings</span>
          </button>
        </div>
      </aside>

      {/* Right Main Area */}
      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <h1>{activeNav.title}</h1>
            <p>{activeNav.subtitle}</p>
          </div>

          <div className="topbar-right">
            <div className="status-chip">
              <Database size={13} color="#2563eb" />
              <span>
                <strong>{(overviewData?.row_count ?? bootstrap.total_rows).toLocaleString()}</strong> /{" "}
                {bootstrap.total_rows.toLocaleString()} orders
              </span>
            </div>

            <button
              type="button"
              className={`status-chip ${aiReady ? "live" : "warn"}`}
              style={{ cursor: "pointer" }}
              onClick={() => setLlmModalOpen(true)}
            >
              <span className="status-dot" />
              <span>{aiReady ? `AI: ${llmConfig.model}` : "Configure AI Key"}</span>
            </button>
          </div>
        </header>

        <GlobalFilterBar
          options={bootstrap.filter_options}
          filters={filters}
          onChange={setFilters}
          onReset={handleResetFilters}
        />

        <main className="workspace">
          {activeTab === "overview" && (
            <OverviewView
              bootstrap={bootstrap}
              filters={filters}
              overviewData={overviewData}
              llmConfig={llmConfig}
              onOpenLlmModal={() => setLlmModalOpen(true)}
            />
          )}

          {activeTab === "explore" && (
            <ExploreView filters={filters} filterOptions={bootstrap.filter_options} />
          )}

          {activeTab === "assistant" && (
            <AssistantView
              filters={filters}
              llmConfig={llmConfig}
              sessionId={sessionId}
              history={assistantHistory}
              setHistory={setAssistantHistory}
              memoryTurns={memoryTurns}
              setMemoryTurns={setMemoryTurns}
              onOpenLlmModal={() => setLlmModalOpen(true)}
            />
          )}

          {activeTab === "advanced" && (
            <AdvancedLabView
              filters={filters}
              llmConfig={llmConfig}
              sessionId={sessionId}
              onOpenLlmModal={() => setLlmModalOpen(true)}
            />
          )}
        </main>
      </div>

      <LLMSettingsModal
        open={llmModalOpen}
        llmConfig={llmConfig}
        onSave={handleSaveLlm}
        onClose={() => setLlmModalOpen(false)}
      />
    </div>
  );
}
