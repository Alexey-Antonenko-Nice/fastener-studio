/** Pure parsing and discrete-index helpers for catalogue sliders. */

export function resolveDimensionInput(raw, items, kind = "dimension") {
  let text = String(raw ?? "").trim().replace(/\s+/g, "");
  if (!text) return null;
  if (kind === "thread" && text.toLowerCase() === "full") {
    return items.find((item) => item.value === "full") ?? null;
  }
  if (kind === "diameter") text = text.replace(/^[Mm]/, "");
  text = text.replace(",", ".");
  if (!/^\d+(?:\.\d{0,3})?$/.test(text)) return null;
  const number = Number(text);
  if (!Number.isFinite(number) || number < 0) return null;
  return items.find((item) => item.numeric === number) ?? null;
}

export function sliderIndexForValue(items, value) {
  const index = items.findIndex((item) => item.value === String(value));
  return index >= 0 ? index : 0;
}

export function valueForSliderIndex(items, index) {
  return items[index]?.value ?? null;
}

export function formatMetricDiameter(value) {
  const text = String(value ?? "").trim();
  if (!/^\d+(?:\.\d+)?$/.test(text)) return text;
  const compact = text.includes(".")
    ? text.replace(/0+$/, "").replace(/\.$/, "")
    : text;
  return `M${compact}`;
}

