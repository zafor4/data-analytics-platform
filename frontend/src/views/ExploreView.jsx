import React, { useEffect, useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { api } from "../api";
import PlotlyChart from "../components/PlotlyChart";

function ChartCard({ chartId, title, subtitle, filters, options = {}, controls = null, height = 420 }) {
  const [figure, setFigure] = useState(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(null);
  const optionsKey = JSON.stringify(options);
  const filtersKey = JSON.stringify(filters);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .chart(chartId, filters, options)
      .then((res) => {
        if (active) setFigure(res.figure);
      })
      .catch(() => {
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
    } finally {
      setExporting(null);
    }
  };

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h3 className="card-title">{title}</h3>
          {subtitle && <p className="card-subtitle">{subtitle}</p>}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          {controls}
          <button
            type="button"
            className="btn btn-sm"
            disabled={loading || !!exporting || !figure}
            onClick={() => handleDownload("png")}
            title="Download high-DPI PNG"
          >
            {exporting === "png" ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
            PNG
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={loading || !!exporting || !figure}
            onClick={() => handleDownload("svg")}
            title="Download vector SVG"
          >
            {exporting === "svg" ? <Loader2 size={12} className="spin" /> : <Download size={12} />}
            SVG
          </button>
        </div>
      </div>

      {loading ? (
        <div className="loading-box" style={{ height }}>
          <Loader2 size={18} className="spin" />
          <span>Rendering visualization...</span>
        </div>
      ) : (
        <PlotlyChart figure={figure} height={height} />
      )}
    </div>
  );
}

/**
 * Task C2 — Complete 8-Chart Interactive Plotly Visualization Suite.
 */
export default function ExploreView({ filters, filterOptions }) {
  const [geoMetric, setGeoMetric] = useState("sales");
  const [hmMode, setHmMode] = useState("correlation");
  const [distMetric, setDistMetric] = useState("profit_margin_pct");
  const [distKind, setDistKind] = useState("violin");
  const [flowMode, setFlowMode] = useState("sunburst");
  const [drillCat, setDrillCat] = useState("All Categories");
  const [barMode, setBarMode] = useState("group");

  const categoryChoices = ["All Categories", ...(filterOptions?.categories || [])];

  return (
    <>
      <div className="grid-2">
        {/* 1. Dual-Axis Time Series */}
        <ChartCard
          chartId="dual_axis"
          title="1. Dual-Axis Time Series"
          subtitle="Monthly gross sales (bars) paired with net profit margin % (line)"
          filters={filters}
        />

        {/* 2. Geographic Choropleth */}
        <ChartCard
          chartId="choropleth"
          title="2. Global Geographic Choropleth"
          subtitle="Country-level performance across 147 markets"
          filters={filters}
          options={{ metric: geoMetric }}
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

        {/* 3. Heatmap / Correlation Matrix */}
        <ChartCard
          chartId="heatmap"
          title="3. Correlation & Regional Margin Heatmap"
          subtitle="Toggle between Pearson correlation matrix and Region × Category margin"
          filters={filters}
          options={{ mode: hmMode }}
          controls={
            <div className="segmented">
              <button
                type="button"
                className={hmMode === "correlation" ? "active" : ""}
                onClick={() => setHmMode("correlation")}
              >
                Correlation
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

        {/* 4. Distribution Plot */}
        <ChartCard
          chartId="distribution"
          title="4. Category Distribution Analysis"
          subtitle="Inspect spread, skewness, and quartiles across product lines"
          filters={filters}
          options={{ metric: distMetric, plot_kind: distKind }}
          controls={
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <select
                value={distMetric}
                onChange={(e) => setDistMetric(e.target.value)}
                style={{ padding: "4px 8px", borderRadius: 7, border: "1px solid #cbd5e1", fontSize: 12 }}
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

        {/* 5. Sunburst / Sankey */}
        <ChartCard
          chartId="hierarchy"
          title="5. Revenue Hierarchy & Flow Diagram"
          subtitle="Interactive breakdown by Region/Category/Sub-Category or Segment flow"
          filters={filters}
          options={{ mode: flowMode }}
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

        {/* 6. Scatter with OLS Regression & 95% CI */}
        <ChartCard
          chartId="regression"
          title="6. Discount vs. Margin OLS Regression (95% CI)"
          subtitle="Quantifies promotional discount erosion on order profitability"
          filters={filters}
        />

        {/* 7. Animated Time Evolution Chart */}
        <ChartCard
          chartId="animated"
          title="7. Animated Country Evolution (Time Slider)"
          subtitle="Press Play or drag the year slider to inspect multi-year trajectories"
          filters={filters}
          height={450}
        />

        {/* 8. Grouped / Stacked Bar with Drill-Down */}
        <ChartCard
          chartId="bar_drilldown"
          title="8. Regional Category Bar Chart with Drill-Down"
          subtitle="Select a specific category to drill down into sub-category performance"
          filters={filters}
          options={{ drill_category: drillCat, barmode: barMode }}
          height={450}
          controls={
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <select
                value={drillCat}
                onChange={(e) => setDrillCat(e.target.value)}
                style={{ padding: "4px 8px", borderRadius: 7, border: "1px solid #cbd5e1", fontSize: 12 }}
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
                  Group
                </button>
                <button
                  type="button"
                  className={barMode === "stack" ? "active" : ""}
                  onClick={() => setBarMode("stack")}
                >
                  Stack
                </button>
              </div>
            </div>
          }
        />
      </div>
    </>
  );
}
