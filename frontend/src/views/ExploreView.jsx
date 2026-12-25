import useWorkspaceState from "../useWorkspaceState";
import React, { useEffect, useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { api } from "../api";
import PlotlyChart from "../components/PlotlyChart";

function ChartPanel({ chartId, title, subtitle, filters, options = {}, controls = null, height = 410 }) {
  const [error, setError] = useState("");
  const [figure, setFigure] = useState(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(null);
  const optionsKey = JSON.stringify(options);
  const filtersKey = JSON.stringify(filters);

  useEffect(() => {
    let active = true;
    setError("");
    setLoading(true);
    api
      .chart(chartId, filters, options)
      .then((res) => {
        if (active) setFigure(res.figure);
      })
      .catch((err) => {
        if (active) setError(err.message);
        if (active) setFigure(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [chartId, filtersKey, optionsKey]);

  const handleDownload = async (format) => {
    setExporting(format);
    try {
      await api.downloadChart({
        chartId,
        filters,
        options,
        format,
        filename: `${chartId}_chart`,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(null);
    }
  };

  return (
    <section className="panel" data-chart={chartId}>
      <div className="panel-header">
        <div>
          <h2 className="panel-title">{title}</h2>
          {subtitle && <p className="panel-sub">{subtitle}</p>}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          {controls}
          <button
            type="button"
            className="btn btn-sm btn-quiet"
            disabled={loading || !!exporting || !figure}
            onClick={() => handleDownload("png")}
            title="Export PNG"
          >
            {exporting === "png" ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
            PNG
          </button>
          <button
            type="button"
            className="btn btn-sm btn-quiet"
            disabled={loading || !!exporting || !figure}
            onClick={() => handleDownload("svg")}
            title="Export SVG"
          >
            {exporting === "svg" ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
            SVG
          </button>
        </div>
      </div>

      {error && <div className="notice notice-error" role="alert">{error}</div>}
      {loading ? (
        <div className="loading-box" style={{ height }}>
          <Loader2 size={16} className="spin" />
          <span>Updating chart...</span>
        </div>
      ) : (
        <PlotlyChart figure={figure} height={height} />
      )}
    </section>
  );
}

export default function ExploreView({ filters, filterOptions }) {
  const [geoMetric, setGeoMetric] = useWorkspaceState("geoMetric", "sales");
  const [hmMode, setHmMode] = useWorkspaceState("hmMode", "correlation");
  const [distMetric, setDistMetric] = useWorkspaceState("distMetric", "profit_margin_pct");
  const [distKind, setDistKind] = useWorkspaceState("distKind", "violin");
  const [flowMode, setFlowMode] = useWorkspaceState("flowMode", "sunburst");
  const [drillCat, setDrillCat] = useWorkspaceState("drillCat", "All Categories");
  const [barMode, setBarMode] = useWorkspaceState("barMode", "group");

  const categoryChoices = ["All Categories", ...(filterOptions?.categories || [])];

  return (
    <>
      {/* Full-Width Hero Map */}
      <ChartPanel
        chartId="choropleth"
        title="Sales & profit by country"
        subtitle="Geographic distribution across active markets"
        filters={filters}
        options={{ metric: geoMetric }}
        height={450}
        controls={
          <div className="segmented">
            <button
              type="button"
              className={geoMetric === "sales" ? "active" : ""}
              onClick={() => setGeoMetric("sales")}
            >
              Sales
            </button>
            <button
              type="button"
              className={geoMetric === "profit" ? "active" : ""}
              onClick={() => setGeoMetric("profit")}
            >
              Profit
            </button>
          </div>
        }
      />

      {/* Asymmetric Pair: Dual-Axis Trend + Heatmap */}
      <div className="grid-asymmetric">
        <ChartPanel
          chartId="dual_axis"
          title="Revenue & profit margin over time"
          subtitle="Monthly gross sales paired with net margin %"
          filters={filters}
        />

        <ChartPanel
          chartId="heatmap"
          title="Metric correlations & regional margins"
          subtitle="Pearson correlation matrix or region × category margin"
          filters={filters}
          options={{ mode: hmMode }}
          controls={
            <div className="segmented">
              <button
                type="button"
                className={hmMode === "correlation" ? "active" : ""}
                onClick={() => setHmMode("correlation")}
              >
                Correlations
              </button>
              <button
                type="button"
                className={hmMode === "pivot" ? "active" : ""}
                onClick={() => setHmMode("pivot")}
              >
                Region × Cat
              </button>
            </div>
          }
        />
      </div>

      {/* Balanced Pair: Distribution + OLS Regression */}
      <div className="grid-2">
        <ChartPanel
          chartId="distribution"
          title="Distribution by product category"
          subtitle="Central 98% of order lines, grouped by category"
          filters={filters}
          options={{ metric: distMetric, plot_kind: distKind }}
          controls={
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <select
                className="select-compact"
                value={distMetric}
                onChange={(e) => setDistMetric(e.target.value)}
              >
                <option value="profit_margin_pct">Margin %</option>
                <option value="profit">Profit ($)</option>
                <option value="sales">Sales ($)</option>
                <option value="discount">Discount</option>
              </select>
              <div className="segmented">
                {["violin", "box", "histogram"].map((k) => (
                  <button
                    key={k}
                    type="button"
                    className={distKind === k ? "active" : ""}
                    onClick={() => setDistKind(k)}
                  >
                    {k[0].toUpperCase() + k.slice(1)}
                  </button>
                ))}
              </div>
            </div>
          }
        />

        <ChartPanel
          chartId="regression"
          title="Discount impact on profit margin"
          subtitle="OLS with a 95% confidence interval on up to 2,500 sampled lines"
          filters={filters}
        />
      </div>

      {/* Reverse Asymmetric Pair: Hierarchy + Drill-Down Bar */}
      <div className="grid-asymmetric-rev">
        <ChartPanel
          chartId="hierarchy"
          title="Revenue hierarchy & channel flow"
          subtitle="Region to sub-category mix or fulfillment flow"
          filters={filters}
          options={{ mode: flowMode }}
          height={440}
          controls={
            <div className="segmented">
              <button
                type="button"
                className={flowMode === "sunburst" ? "active" : ""}
                onClick={() => setFlowMode("sunburst")}
              >
                Sunburst
              </button>
              <button
                type="button"
                className={flowMode === "sankey" ? "active" : ""}
                onClick={() => setFlowMode("sankey")}
              >
                Sankey
              </button>
            </div>
          }
        />

        <ChartPanel
          chartId="bar_drilldown"
          title="Regional performance by category"
          subtitle="Choose a category to inspect individual sub-categories"
          filters={filters}
          options={{ drill_category: drillCat, barmode: barMode }}
          height={440}
          controls={
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <select
                className="select-compact"
                value={drillCat}
                onChange={(e) => setDrillCat(e.target.value)}
              >
                {categoryChoices.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <div className="segmented">
                <button
                  type="button"
                  className={barMode === "group" ? "active" : ""}
                  onClick={() => setBarMode("group")}
                >
                  Grouped
                </button>
                <button
                  type="button"
                  className={barMode === "stack" ? "active" : ""}
                  onClick={() => setBarMode("stack")}
                >
                  Stacked
                </button>
              </div>
            </div>
          }
        />
      </div>

      {/* Full-Width Animated Country Trajectory */}
      <ChartPanel
        chartId="animated"
        title="Country sales vs. profit trajectory"
        subtitle="Use the year slider below to play through annual shifts"
        filters={filters}
        height={460}
      />
    </>
  );
}
