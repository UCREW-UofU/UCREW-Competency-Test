import { h } from "./dom.js";

const NS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

/**
 * Stepped "load profile" sparkline: each test is a level held until the next one.
 * series: [{pct}] oldest first. Single point renders as a flat marker.
 */
export function stepLine(series, { width = 120, height = 32 } = {}) {
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, width, height, role: "img", class: "step-line" });
  const label = series.length
    ? `Accuracy by test: ${series.map((s) => s.pct + "%").join(", ")}`
    : "No tests yet";
  root.append(Object.assign(svg("title"), { textContent: label }));
  if (!series.length) {
    root.append(svg("line", { x1: 2, x2: width - 2, y1: height / 2, y2: height / 2, class: "step-empty" }));
    return root;
  }
  const pad = 3;
  const y = (p) => pad + (1 - p / 100) * (height - pad * 2);
  const stepW = (width - pad * 2) / series.length;
  let d = "";
  series.forEach((s, i) => {
    const x0 = pad + i * stepW;
    const x1 = x0 + stepW;
    d += `${i === 0 ? "M" : "L"}${x0.toFixed(1)},${y(s.pct).toFixed(1)} L${x1.toFixed(1)},${y(s.pct).toFixed(1)} `;
  });
  root.append(svg("path", { d: d.trim(), class: "step-path", fill: "none" }));
  const last = series[series.length - 1];
  root.append(svg("circle", { cx: width - pad, cy: y(last.pct).toFixed(1), r: 2.6, class: "step-dot" }));
  return root;
}

/** Horizontal bar with threshold ticks. */
export function meter(percent, thresholds, levelName) {
  return h(
    "div",
    { class: `meter meter-${levelName}`, role: "img", "aria-label": `${percent}%` },
    h("div", { class: "meter-fill", style: `width:${Math.max(percent, 1)}%` }),
    h("span", { class: "meter-tick", style: `left:${thresholds.developing}%` }),
    h("span", { class: "meter-tick", style: `left:${thresholds.strong}%` }),
  );
}
