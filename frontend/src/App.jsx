import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  BarChart2,
  LayoutGrid,
  Loader2,
  MessageSquare,
  SlidersHorizontal,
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
    label: "Overview",
    title: "Revenue Overview",
    meta: "Global Superstore · 2011–2014",
    icon: LayoutGrid,
  },
  {
    id: "explore",
    label: "Charts",
    title: "Visual Exploration",
    meta: "Interactive breakdown across geography, margin, and product hierarchy",
    icon: BarChart2,
    count: "8",
  },
  {
    id: "assistant",
    label: "Ask Data",
    title: "Ask Data",
    meta: "Natural-language queries, auto-charts, and exportable memos",
    icon: MessageSquare,
  },
  {
    id: "advanced",
    label: "Monitoring",
    title: "Anomalies & Multi-Step Agent",
    meta: "Outlier detection and tool-assisted root-cause investigation",
    icon: Activity,
  },
];

function getOrCreateSessionId() {
  let sid = sessionStorage.getItem("meridian_session_id");
  if (!sid) {
    sid = `sess-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
    sessionStorage.setItem("meridian_session_id", sid);
  }
  return sid;
}

function MeridianMark() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M2.5 12.5V3.5L8 8.5L13.5 3.5V12.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState(() => sessionStorage.getItem("meridian_tab") || "overview");
  const [bootstrap, setBootstrap] = useState(null);
  const [bootError, setBootError] = useState(null);
  const [filters, setFilters] = useState(null);
  const [overviewData, setOverviewData] = useState(null);
  const [llmModalOpen, setLlmModalOpen] = useState(false);

  const [llmConfig, setLlmConfig] = useState(() => {
    try {
      const saved = sessionStorage.getItem("meridian_llm_config");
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

  const sessionId = useMemo(() => getOrCreateSessionId(), []);
  const [assistantHistory, setAssistantHistory] = useState([]);
  const [memoryTurns, setMemoryTurns] = useState(0);

  useEffect(() => {
    sessionStorage.setItem("meridian_tab", activeTab);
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
          const savedFlt = sessionStorage.getItem("meridian_filters");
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
    sessionStorage.setItem("meridian_filters", JSON.stringify(filters));
    api
      .overview(filters)
      .then(setOverviewData)
      .catch(() => {});
  }, [filters]);

  const handleSaveLlm = (nextCfg) => {
    setLlmConfig(nextCfg);
    sessionStorage.setItem("meridian_llm_config", JSON.stringify(nextCfg));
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
      <div style={{ padding: 40, maxWidth: 560, margin: "40px auto" }}>
        <div className="notice notice-error">
          <span>Unable to reach local analytics server: {bootError}</span>
        </div>
      </div>
    );
  }

  if (!bootstrap || !filters) {
    return (
      <div className="loading-box" style={{ height: "100vh" }}>
        <Loader2 size={18} className="spin" />
        <span>Loading dataset...</span>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="nav-rail">
        <div className="brand">
          <div className="brand-mark">
            <MeridianMark />
          </div>
          <div>
            <div className="brand-title">Meridian</div>
            <div className="brand-sub">Commerce Analytics</div>
          </div>
        </div>

        <div className="nav-group-title">Workspace</div>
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
                <Icon size={15} strokeWidth={1.9} />
                <span>{item.label}</span>
                {item.count && <span className="nav-count">{item.count}</span>}
              </button>
            );
          })}
        </nav>

        <div className="rail-footer">
          <div className="source-meta">
            <strong>Global Superstore</strong>
            <span className="mono">{bootstrap.total_rows.toLocaleString()}</span> rows ·{" "}
            <span className="mono">{bootstrap.total_columns}</span> cols
            <br />
            DuckDB in-memory · <span className="mono">{bootstrap.memory_mb} MB</span>
          </div>

          <button type="button" className="nav-item" onClick={() => setLlmModalOpen(true)}>
            <SlidersHorizontal size={14} />
            <span>Model settings</span>
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-title-row">
            <h1>{activeNav.title}</h1>
            <span className="topbar-meta">{activeNav.meta}</span>
          </div>

          <div className="topbar-right">
            <span className="slice-readout">
              <strong>{(overviewData?.row_count ?? bootstrap.total_rows).toLocaleString()}</strong> of{" "}
              {bootstrap.total_rows.toLocaleString()} orders
              {overviewData?.elapsed_ms !== undefined ? ` · ${overviewData.elapsed_ms} ms` : ""}
            </span>

            <button type="button" className="model-trigger" onClick={() => setLlmModalOpen(true)}>
              <span className={`dot ${aiReady ? "dot-live" : "dot-off"}`} />
              <span className="mono" style={{ fontSize: 12 }}>
                {aiReady ? llmConfig.model : "Connect model"}
              </span>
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
