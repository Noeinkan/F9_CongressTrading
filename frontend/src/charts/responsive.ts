/**
 * Small-screen tweaks applied to every ECharts option just before it renders.
 *
 * ECharts lays out axis labels without checking whether they collide, so on a
 * 390px phone "$25M$20M$15M…" runs together. Two fixes, both generic so the
 * chart builders stay unaware of the screen size:
 *  - every axis hides labels that would overlap (all widths: it only ever
 *    removes a label that could not be read anyway);
 *  - on phones, value axes aim for 3 gaps instead of ~5, so fewer, wider ticks.
 * Plus, on phones, a legend scrolls on one line instead of wrapping (below).
 */

type Option = Record<string, unknown>;
type Axis = Record<string, unknown>;

function adaptAxis(axis: Axis, phone: boolean): Axis {
  const axisLabel = { hideOverlap: true, ...(axis.axisLabel as Axis | undefined) };
  const out: Axis = { ...axis, axisLabel };
  if (phone && axis.type === "value" && axis.splitNumber === undefined) out.splitNumber = 3;
  return out;
}

function adaptAxes(value: unknown, phone: boolean): unknown {
  if (Array.isArray(value)) return value.map((a) => adaptAxis(a as Axis, phone));
  if (value && typeof value === "object") return adaptAxis(value as Axis, phone);
  return value;
}

export function adaptOptionForScreen(option: Option, phone: boolean): Option {
  const out: Option = { ...option };
  for (const key of ["xAxis", "yAxis"] as const) {
    if (key in option) out[key] = adaptAxes(option[key], phone);
  }
  // A legend that wraps to a second line on a phone lands on top of the axis
  // labels, because each builder sized its grid for one line. Scroll mode keeps
  // it on one line with arrows instead.
  const legend = option.legend as Option | undefined;
  if (phone && legend && typeof legend === "object" && !Array.isArray(legend) && !legend.type) {
    out.legend = { ...legend, type: "scroll" };
  }
  return out;
}
