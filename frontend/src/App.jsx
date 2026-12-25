import useWorkspaceState from "./useWorkspaceState";
import React, { useEffect, useState } from "react";
import {
  Activity, BarChart3, ChevronDown, Database, Download, LayoutDashboard, Loader2,
  MessageSquareText, PanelLeft, Settings2, ShieldCheck, Sparkles, X
} from "lucide-react";
import { api } from "./api";
import GlobalFilterBar, { defaults, restoreFilters } from "./components/GlobalFilterBar";
import LLMSettingsModal from "./components/LLMSettingsModal";
import AdvancedLabView from "./views/AdvancedLabView";
import AssistantView from "./views/AssistantView";
import ExploreView from "./views/ExploreView";
import OverviewView, { QualityView } from "./views/OverviewView";

const pages = {
  overview: ["Overview", "Sales overview", LayoutDashboard],
  explore: ["Explore", "Explore charts", BarChart3],
  assistant: ["Ask data", "Ask your data", MessageSquareText],
  advanced: ["Monitoring", "Anomaly monitoring", Activity],
  quality: ["Data quality", "Data quality", ShieldCheck],
};

function sessionId() {
  let id = sessionStorage.getItem("meridian_session_id");
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem("meridian_session_id", id);
  }
  return id;
}

function ExportMenu({ data, filters, dataset }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function download(format) {
    setBusy(true);
    setError("");
    try {
      const k = data.kpis;
      const money = n => n.toLocaleString("en-US", { style: "currency", currency: "USD" });
      await api.downloadReport({
        format, filters, title: "Sales overview",
        narrativeMarkdown: "### " + dataset + "\n" + k.orders.toLocaleString() +
          " orders across " + k.countries + " countries generated **" + money(k.total_sales) +
          "** in revenue and **" + money(k.total_profit) + "** in profit.\n- Profit margin " +
          k.margin_pct + "%\n- Average discount " + k.avg_discount_pct + "%",
        resultRows: data.category_summary, includeDefaultChart: true,
        llmLabel: "Calculated metrics", filename: "sales_overview",
      });
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <details className="menu export-menu" onBlur={e => {
    if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false;
  }}>
    <summary className="btn">{busy ? <Loader2 className="spin" size={16}/> : <Download size={16}/>} Export <ChevronDown size={14}/></summary>
    <div className="menu-body">
      {["pdf", "docx"].map(format => <button key={format} disabled={busy || !data?.row_count}
        onClick={() => download(format)}>{format === "pdf" ? "PDF report" : "Word report"}</button>)}
      {error && <span role="alert">{error}</span>}
    </div>
  </details>;
}

export default function App() {
  const [tab, setTab] = useState(() => {
    const saved = sessionStorage.getItem("meridian_tab");
    return Object.hasOwn(pages, saved) ? saved : "overview";
  });
  const [bootstrap, setBootstrap] = useState(null);
  const [filters, setFilters] = useState(null);
  const [overview, setOverview] = useState(null);
  const [error, setError] = useState("");
  const [settings, setSettings] = useState(false);
  const [llm, setLlm] = useState(null);
  const [history, setHistory] = useWorkspaceState("history", []);
  const [turns, setTurns] = useWorkspaceState("turns", 0);
  const [sid, setSid] = useState(sessionId);
  const [collapsed, setCollapsed] = useWorkspaceState("collapsed", false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    let active = true;
    sessionStorage.removeItem("meridian_llm_config");
    api.bootstrap().then(data => {
      if (!active) return;
      const dataset = JSON.stringify([data.dataset_name, data.total_rows, data.filter_options, data.schema.columns]);
      if (sessionStorage.getItem("meridian_dataset") !== dataset) {
        sessionStorage.setItem("meridian_dataset", dataset);
        sessionStorage.removeItem("meridian_filters");
        Object.keys(sessionStorage).filter(key => key.startsWith("meridian.ui.")).forEach(key => sessionStorage.removeItem(key));
        sessionStorage.removeItem("meridian_session_id");
        setSid(sessionId());
        setHistory([]);
        setTurns(0);
      }
      setBootstrap(data);
      setFilters(restoreFilters(data.filter_options));
      setLlm({ ...data.default_llm, api_key: "", timeout_seconds: 45 });
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!filters) return;
    let active = true;
    sessionStorage.setItem("meridian_filters", JSON.stringify(filters));
    setError("");
    api.overview(filters).then(data => {
      if (active) setOverview(data);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [filters]);

  function navigate(key) {
    sessionStorage.setItem("meridian_tab", key);
    setTab(key);
    setMobileOpen(false);
    window.scrollTo(0, 0);
  }
  function updateFilters(next) {
    setOverview(null);
    setFilters(next);
  }

  if (!bootstrap || !llm) return <div className="loading-box">{error ?
    <><span role="alert">{error}</span><button className="btn" onClick={() => location.reload()}>Retry</button></> :
    <><Loader2 size={20} className="spin"/> Loading workspace…</>}</div>;

  const options = bootstrap.filter_options;
  const openSettings = () => { setMobileOpen(false); setSettings(true); };
  const [label, title] = pages[tab];
  const shared = { filters, llmConfig: llm, sessionId: sid, onOpenLlmModal: openSettings };
  const reset = () => updateFilters(defaults(options));
  return <div className={"app-shell" + (collapsed ? " collapsed" : "") + (mobileOpen ? " mobile-open" : "")}
      onKeyDown={e => { if (e.key === "Escape") {
        setMobileOpen(false);
        document.querySelectorAll("details.menu[open]").forEach(el => el.open = false);
      } }}>
    {mobileOpen && <button className="scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)}/>}
    <aside className="nav-rail">
      <div className="brand">
        <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
          <rect width="34" height="34" rx="10" fill="#6054E7"/>
          <path d="M6 23 12 10h4l-6 13zm7 0 6-13h4l-6 13zm7 0 5-11 3 11z" fill="white"/>
        </svg>
        <strong>Meridian</strong>
        <button className="icon-btn mobile-close" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18}/></button>
      </div>
      <nav aria-label="Workspace">
        <div className="nav-group-title">Workspace</div>
        {Object.entries(pages).map(([key, [name, , Icon]]) => <React.Fragment key={key}>
          {key === "quality" && <div className="nav-group-title">Manage</div>}
          <button className="nav-item" aria-current={tab === key ? "page" : undefined} onClick={() => navigate(key)} title={name}>
            <Icon size={18}/><span>{name}</span>{key === "assistant" && <Sparkles className="ai-star" size={14}/>}
          </button>
        </React.Fragment>)}
        <button className="nav-item" title="Model settings" onClick={openSettings}><Settings2 size={18}/><span>Model settings</span></button>
      </nav>
      <div className="rail-footer">
        <button className="dataset" title="View data quality" onClick={() => navigate("quality")}>
          <Database size={17}/><span>{bootstrap.dataset_name}</span>
          <small>{bootstrap.total_rows.toLocaleString()} rows · {bootstrap.total_columns} fields</small>
        </button>
        <button className="model-status" onClick={openSettings} title="Configure model">
          <i className={llm.is_configured ? "ready" : ""}/><span>{llm.is_configured ? llm.model : "Connect AI model"}</span>
        </button>
      </div>
    </aside>
    <div className="main-area">
      <header className="topbar">
        <div className="crumb">
          <button className="icon-btn" aria-label="Toggle navigation" onClick={() => {
            if (window.matchMedia("(max-width: 800px)").matches) setMobileOpen(!mobileOpen);
            else setCollapsed(!collapsed);
          }}><PanelLeft size={18}/></button>
          <span>Workspace</span><b>/</b>{label}
        </div>
        <div className="topbar-right">
          {tab === "overview" && <ExportMenu data={overview} filters={filters} dataset={bootstrap.dataset_name}/>}
          {tab !== "assistant" && <button className="btn btn-primary" onClick={() => navigate("assistant")}><Sparkles size={15}/> Ask AI</button>}
        </div>
      </header>
      <main className="workspace">
        <div className="page-heading">
          <h1>{title}</h1>
          {tab !== "quality" && <GlobalFilterBar filters={filters} options={options} onChange={updateFilters} onReset={reset}/>}
        </div>
        {error && <div role="alert" className="notice notice-error">{error}<button className="btn" onClick={() => updateFilters({...filters})}>Retry</button></div>}
        {tab === "quality" ? <QualityView bootstrap={bootstrap}/> :
          !overview ? !error && <div className="loading-box"><Loader2 size={18} className="spin"/> Updating data…</div> :
          !overview.row_count ? <div className="empty panel"><h2>No matching sales</h2><p>Try a wider date range or clear your filters.</p><button className="btn btn-primary" onClick={reset}>Reset filters</button></div> :
          <>
            {tab === "overview" && <OverviewView {...shared} overviewData={overview} />}
            {tab === "explore" && <ExploreView filters={filters} filterOptions={options}/>}
            {tab === "assistant" && <AssistantView {...shared} history={history} setHistory={setHistory}
              memoryTurns={turns} setMemoryTurns={setTurns} />}
            {tab === "advanced" && <AdvancedLabView {...shared}/>}
          </>}
      </main>
    </div>
    {settings && <LLMSettingsModal open llmConfig={llm} onSave={setLlm} onClose={() => setSettings(false)} defaults={bootstrap.default_llm}/>}
  </div>;
}
