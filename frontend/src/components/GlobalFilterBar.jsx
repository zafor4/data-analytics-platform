import React, { useEffect, useRef, useState } from "react";
import { CalendarDays, ChevronDown, ListFilter, RotateCcw, X } from "lucide-react";

const fields = { markets: "Market", regions: "Region", categories: "Category", segments: "Segment", ship_modes: "Ship mode" };

export function defaults(options) {
  return {
    year_min: options.min_year, year_max: options.max_year,
    ...Object.fromEntries(Object.keys(fields).map(k => [k, options[k] || []])),
  };
}

export function restoreFilters(options) {
  const initial = defaults(options);
  try {
    const saved = JSON.parse(sessionStorage.getItem("meridian_filters"));
    if (saved && saved.year_min >= initial.year_min && saved.year_max <= initial.year_max &&
      saved.year_min <= saved.year_max && Object.keys(fields).every(k =>
        Array.isArray(saved[k]) && saved[k].every(value => initial[k].includes(value)))) return saved;
  } catch { /* Ignore invalid saved filters. */ }
  return initial;
}

export default function GlobalFilterBar({ options, filters, onChange, onReset }) {
  const [panel, setPanel] = useState(null);
  const [draft, setDraft] = useState(filters);
  const dialog = useRef(null);
  const years = Array.from({length: options.max_year - options.min_year + 1}, (_, i) => options.min_year + i);
  const active = Object.keys(fields).filter(k => filters[k].length !== options[k]?.length);
  const custom = filters.year_min !== options.min_year || filters.year_max !== options.max_year;
  useEffect(() => {
    if (panel) dialog.current.showModal();
  }, [panel]);
  function open(key) {
    setDraft(filters);
    setPanel(key);
  }
  function select(key, values) { setDraft(prev => ({...prev, [key]: values})); }
  return <div className="filter-bar">
    {(active.length > 0 || custom) && <button type="button" className="icon-btn" title="Reset filters" aria-label="Reset filters" onClick={onReset}><RotateCcw size={16}/></button>}
    <button className="btn" onClick={() => open("Period")}><CalendarDays size={15}/>
      {filters.year_min === filters.year_max ? filters.year_min : filters.year_min + " – " + filters.year_max}<ChevronDown size={14}/>
    </button>
    <button className={"btn" + (active.length ? " selected" : "")} onClick={() => open("Filters")}>
      <ListFilter size={16}/> Filters{active.length > 0 && " (" + active.length + ")"}
    </button>
    <dialog ref={dialog} aria-labelledby="filter-title" onClose={() => setPanel(null)}
        onClick={e => { if (e.target === dialog.current) dialog.current.close(); }}>
      <form onSubmit={e => { e.preventDefault(); dialog.current.close(); onChange(draft); }}>
        <div className="modal-header"><strong id="filter-title">{panel}</strong>
          <button type="button" className="icon-btn" aria-label="Close filters" onClick={() => dialog.current.close()}><X size={18}/></button>
        </div>
        <div className="modal-body">
          <div className="year-fields">
            {["year_min", "year_max"].map((key, i) => <label className="form-field" key={key}>
              {i ? "End year" : "Start year"}
              <select value={draft[key]} onChange={e => {
                const year = Number(e.target.value);
                setDraft({...draft, year_min: i ? Math.min(year, draft.year_min) : year,
                  year_max: i ? year : Math.max(year, draft.year_max)});
              }}>{years.map(y => <option key={y}>{y}</option>)}</select>
            </label>)}
          </div>
          {panel === "Filters" && Object.entries(fields).map(([key, label]) => options[key]?.length > 0 &&
            <fieldset key={key}><legend>{label}</legend>
              <button type="button" className="text-action" onClick={() => select(key, draft[key].length === options[key].length ? [] : options[key])}>
                {draft[key].length === options[key].length ? "Clear" : "Select all"}
              </button>
              <div className="choices">{options[key].map(item => <label key={item}>
                <input type="checkbox" checked={draft[key].includes(item)}
                  onChange={e => select(key, e.target.checked ? [...draft[key], item] : draft[key].filter(v => v !== item))}/>
                {item}
              </label>)}</div>
            </fieldset>)}
        </div>
        <div className="modal-footer"><button type="button" className="btn" onClick={() => setDraft(panel === "Filters" ? defaults(options) :
          {...draft, year_min: options.min_year, year_max: options.max_year})}>Reset</button>
          <button className="btn btn-primary" type="submit">Apply filters</button>
        </div>
      </form>
    </dialog>
  </div>;
}
