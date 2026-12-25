import useWorkspaceState from "../useWorkspaceState";
import React, { useId, useMemo, useState } from "react";
import { Banknote, ChartNoAxesCombined, Percent, ShoppingBag } from "lucide-react";
import PlotlyChart from "./PlotlyChart";

export const money = n => n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const compact = n => "$" + n.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 2 });
const purple = "#6254e8", teal = "#10ad99";
const colors = [purple, teal, "#ffa956", "#438beb", "#e06599", "#9f80fb"];

function Sparkline({ values }) {
  const id = useId();
  const min = Math.min(...values);
  const range = Math.max(...values) - min || 1;
  const points = values.map((v, i) => [100 * i / (values.length - 1), 35 - (v - min) * 31 / range]);
  const path = points.reduce((path, [x,y], i) => {
    if (!i) return "M0 " + y;
    const [prev, last] = points[i-1];
    const middle = (prev+x)/2;
    return path + " C" + [middle,last,middle,y,x,y].join(" ");
  }, "");
  return <svg viewBox="0 0 100 44" preserveAspectRatio="none" aria-hidden="true" className="spark">
    <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
      <stop stopColor="currentColor" stopOpacity=".22"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/>
    </linearGradient></defs>
    <path d={path + " V44 H0Z"} fill={"url(#" + id + ")"}/>
    <path d={path} stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" vectorEffect="non-scaling-stroke"/>
  </svg>;
}

export function Performance({ data }) {
  const { kpis, monthly } = data;
  const stats = [
    ["Total revenue", money(kpis.total_sales), "sales", Banknote, purple],
    ["Net profit", money(kpis.total_profit), "profit", ChartNoAxesCombined, teal],
    ["Orders", kpis.orders.toLocaleString("en-US"), "orders", ShoppingBag, "#4287ed"],
    ["Profit margin", kpis.margin_pct.toFixed(2) + "%", "margin_pct", Percent, "#ed9237"],
  ];
  return <section className="stats" aria-label="Sales metrics">
    {stats.map(([label, value, key, Icon, tone]) => {
      const series = monthly.slice(-12).map(m => m[key]);
      const [prev, last] = series.slice(-2);
      const change = key === "margin_pct" ? last - prev : 100 * (last - prev) / Math.abs(prev);
      const consecutive = monthly.length >= 2 &&
        (Date.parse(monthly.at(-1).order_month) - Date.parse(monthly.at(-2).order_month)) <= 31*86400000;
      return <article className="stat panel" key={key} style={{"--tone": tone}}>
        <div className="stat-label"><i><Icon size={17}/></i>{label}</div>
        <strong>{value}</strong>
        {series.length > 1 && <Sparkline values={series}/>}
        <div className="delta">
          {Number.isFinite(change) && consecutive ?
            <><b className={change < 0 ? "down" : ""}>{change < 0 ? "↘" : "↗"} {Math.abs(change).toFixed(1)}{key === "margin_pct" ? " pp" : "%"}</b>
              {new Date(monthly.at(-1).order_month + "-01T12:00:00").toLocaleDateString("en-US", {month:"short", year:"2-digit"})} vs prior month</> :
            "Monthly comparison unavailable"}
        </div>
      </article>;
    })}
  </section>;
}

export function SalesTrend({ monthly }) {
  const [period, setPeriod] = useWorkspaceState("period", "Monthly");
  const figure = useMemo(() => {
    const groups = new Map();
    monthly.forEach(({order_month, sales, profit}) => {
      const [year, month] = order_month.split("-");
      const label = period === "Yearly" ? year : period === "Quarterly" ?
        "Q" + Math.ceil(Number(month)/3) + " " + year : order_month;
      if (!groups.has(label)) groups.set(label, { sales: 0, profit: 0 });
      groups.get(label).sales += sales;
      groups.get(label).profit += profit;
    });
    const dates = Array.from(groups.keys());
    const values = Array.from(groups.values());
    const ticks = dates.filter((_, i) => i % Math.ceil(dates.length / 5) === 0);
    const trace = (name, key, color, fillcolor) => ({
      name, type: "scatter", mode: dates.length <= 8 ? "lines+markers" : "lines",
      line: { color, width: 2.6, shape: "spline", smoothing: .55 },
      x: dates, y: values.map(row => row[key]), fill: "tozeroy", fillcolor,
      hovertemplate: name + "  $%{y:,.0f}<extra></extra>",
    });
    return {
      data: [trace("Revenue", "sales", purple, "rgba(98,84,232,.10)"),
             trace("Profit", "profit", teal, "rgba(16,173,153,.10)")],
      layout: {
        margin: {t: 10, b: 36, l: 58, r: 26}, showlegend: false, hovermode: "x unified",
        font: { family: "Inter Variable, sans-serif", size: 11, color: "#748098" },
        xaxis: { type: "category", showgrid: false, tickvals: ticks, tickangle: 0,
          ticktext: ticks.map(t => period === "Monthly" ?
            new Date(t + "-01T12:00:00").toLocaleDateString("en-US",{month:"short",year:"2-digit"}) : t) },
        yaxis: { gridcolor: "#e6eaf2", griddash: "dot", tickprefix: "$", tickformat: "~s",
          rangemode: "tozero", zerolinecolor: "#e5e9f2", nticks: 6, automargin: true },
      },
    };
  }, [monthly, period]);
  return <section className="panel trend">
    <div className="panel-header">
      <h2>Revenue &amp; profit</h2>
      <select aria-label="Trend interval" className="select-compact" value={period} onChange={e => setPeriod(e.target.value)}>
        {["Monthly", "Quarterly", "Yearly"].map(p => <option key={p}>{p}</option>)}
      </select>
    </div>
    <div className="legend"><span><i style={{background:purple}}/>Revenue</span><span><i style={{background:teal}}/>Profit</span></div>
    <PlotlyChart figure={figure} height={246}/>
  </section>;
}

export function CategoryShare({ rows }) {
  const [focus, setFocus] = useState(null);
  const total = rows.reduce((sum, r) => sum + r.sales, 0);
  let offset = 0;
  return <section className="panel category-share">
    <h2>Revenue by category</h2>
    <div className="donut">
      <svg viewBox="0 0 200 200" role="img" aria-label="Share of revenue">
        <circle cx="100" cy="100" r="84" fill="none" stroke="#eff0fa" strokeWidth="25"/>
        {rows.map((row, i) => {
          const size = total ? row.sales / total * 100 : 0;
          const start = offset;
          offset += size;
          return <circle key={row.product_category} cx="100" cy="100" r="84" pathLength="100"
            stroke={colors[i % colors.length]} strokeWidth={focus === row ? 29 : 25}
            strokeDasharray={Math.max(0, size - (size === 100 ? 0 : .55)) + " 100"}
            strokeDashoffset={-start} fill="none" transform="rotate(-90 100 100)"
            onMouseEnter={() => setFocus(row)} onMouseLeave={() => setFocus(null)}/>;
        })}
      </svg>
      <div><small>{focus?.product_category || "Total revenue"}</small><strong>{compact(focus?.sales ?? total)}</strong></div>
    </div>
    {rows.map((row,i) => <button type="button" key={row.product_category} className="category-row"
      onFocus={() => setFocus(row)} onBlur={() => setFocus(null)}
      onMouseEnter={() => setFocus(row)} onMouseLeave={() => setFocus(null)}>
      <i style={{background:colors[i % colors.length]}}/>{row.product_category}
      <strong>{money(row.sales)}</strong><span>{total ? (100 * row.sales / total).toFixed(1) : 0}%</span>
    </button>)}
  </section>;
}
