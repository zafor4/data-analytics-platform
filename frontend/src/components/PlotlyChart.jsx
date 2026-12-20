import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

/**
 * Responsive React wrapper around Plotly.js supporting smooth updates,
 * animation frames, and automatic container resizing.
 */
export default function PlotlyChart({ figure, height = 430 }) {
  const containerRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !figure) return;

    const layout = {
      ...(figure.layout || {}),
      autosize: true,
      height,
    };

    const config = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
    };

    Plotly.react(el, figure.data || [], layout, config).then(() => {
      if (figure.frames && figure.frames.length > 0) {
        Plotly.addFrames(el, figure.frames);
      }
    });

    const observer = new ResizeObserver(() => {
      if (el) {
        Plotly.Plots.resize(el);
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [figure, height]);

  useEffect(() => {
    return () => {
      if (containerRef.current) {
        Plotly.purge(containerRef.current);
      }
    };
  }, []);

  if (!figure) {
    return (
      <div className="loading-box" style={{ height }}>
        No data matches the active filters.
      </div>
    );
  }

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
