import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, Filter, RotateCcw } from "lucide-react";

function MultiSelectFilter({ label, options, selected, onChange }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  useEffect(() => {
    const onDocClick = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const isFiltered = selected.length < options.length;
  const summaryText =
    selected.length === options.length
      ? "All"
      : selected.length === 0
      ? "None"
      : selected.length === 1
      ? selected[0]
      : `${selected.length} selected`;

  const toggleItem = (item) => {
    if (selected.includes(item)) {
      onChange(selected.filter((v) => v !== item));
    } else {
      onChange([...selected, item]);
    }
  };

  return (
    <div className="filter-group" ref={wrapRef}>
      <button
        type="button"
        className={`filter-btn ${isFiltered ? "active" : ""}`}
        onClick={() => setOpen((o) => !o)}
      >
        <span>
          {label}: <strong>{summaryText}</strong>
        </span>
        <ChevronDown size={14} />
      </button>

      {open && (
        <div className="filter-popover">
          <div className="filter-popover-actions">
            <button type="button" onClick={() => onChange([...options])}>
              Select All
            </button>
            <button type="button" onClick={() => onChange([])}>
              Clear
            </button>
          </div>
          {options.map((opt) => (
            <label key={opt} className="filter-option">
              <input
                type="checkbox"
                checked={selected.includes(opt)}
                onChange={() => toggleItem(opt)}
              />
              <span>{opt}</span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Task C1 — Persistent Global Filter Bar synchronized across all views and visualizations.
 */
export default function GlobalFilterBar({ options, filters, onChange, onReset }) {
  if (!options) return null;

  const years = [];
  for (let y = options.min_year; y <= options.max_year; y++) {
    years.push(y);
  }

  const hasActiveFilter =
    filters.year_min !== options.min_year ||
    filters.year_max !== options.max_year ||
    (options.markets?.length > 0 && filters.markets.length < options.markets.length) ||
    filters.regions.length < options.regions.length ||
    filters.categories.length < options.categories.length ||
    filters.segments.length < options.segments.length ||
    filters.ship_modes.length < options.ship_modes.length;

  return (
    <div className="filter-bar">
      <div className="filter-label">
        <Filter size={14} />
        <span>Global Filters</span>
      </div>

      <div className="year-select-wrap">
        <span>Years:</span>
        <select
          value={filters.year_min}
          onChange={(e) => {
            const val = Number(e.target.value);
            onChange({ ...filters, year_min: val, year_max: Math.max(val, filters.year_max) });
          }}
        >
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
        <span>–</span>
        <select
          value={filters.year_max}
          onChange={(e) => {
            const val = Number(e.target.value);
            onChange({ ...filters, year_max: val, year_min: Math.min(val, filters.year_min) });
          }}
        >
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>

      {options.markets?.length > 0 && (
        <MultiSelectFilter
          label="Market"
          options={options.markets}
          selected={filters.markets}
          onChange={(markets) => onChange({ ...filters, markets })}
        />
      )}

      <MultiSelectFilter
        label="Region"
        options={options.regions}
        selected={filters.regions}
        onChange={(regions) => onChange({ ...filters, regions })}
      />

      <MultiSelectFilter
        label="Category"
        options={options.categories}
        selected={filters.categories}
        onChange={(categories) => onChange({ ...filters, categories })}
      />

      <MultiSelectFilter
        label="Segment"
        options={options.segments}
        selected={filters.segments}
        onChange={(segments) => onChange({ ...filters, segments })}
      />

      <MultiSelectFilter
        label="Ship Mode"
        options={options.ship_modes}
        selected={filters.ship_modes}
        onChange={(ship_modes) => onChange({ ...filters, ship_modes })}
      />

      {hasActiveFilter && (
        <button type="button" className="btn btn-sm btn-ghost" onClick={onReset}>
          <RotateCcw size={13} />
          Reset All
        </button>
      )}
    </div>
  );
}
