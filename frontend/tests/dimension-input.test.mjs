import test from "node:test";
import assert from "node:assert/strict";

import {
  formatMetricDiameter,
  resolveDimensionInput,
  sliderIndexForValue,
  valueForSliderIndex,
} from "../dimension-input.js";

const diameters = ["4.0", "5.0", "6.0", "8.0", "10.0"].map((value) => ({
  value,
  numeric: Number(value),
  text: formatMetricDiameter(value),
  label: formatMetricDiameter(value),
}));
const threads = [
  { value: "full", numeric: null, text: "Full", label: "Full length" },
  { value: "specific:8.0", numeric: 8, text: "8.0", label: "8.0 mm" },
];

test("equivalent decimal and diameter forms resolve to authoritative values", () => {
  for (const input of ["8", "8.0", "8.00", "M8", "m8", " 8,0 "]) {
    assert.equal(resolveDimensionInput(input, diameters, "diameter")?.value, "8.0", input);
  }
  const pitches = [{ value: "1.25", numeric: 1.25, text: "1.25", label: "1.25 mm" }];
  assert.equal(resolveDimensionInput("1,25", pitches)?.value, "1.25");
});

test("unsupported and malformed input is rejected without rounding or snapping", () => {
  for (const input of ["9", "8.1", "-8", "", "abc", "Infinity", "8.0001", "M", "8mm"]) {
    assert.equal(resolveDimensionInput(input, diameters, "diameter"), null, input);
  }
});

test("thread Full is explicit and numeric partial values match exactly", () => {
  assert.equal(resolveDimensionInput("Full", threads, "thread")?.value, "full");
  assert.equal(resolveDimensionInput("full", threads, "thread")?.value, "full");
  assert.equal(resolveDimensionInput("8", threads, "thread")?.value, "specific:8.0");
  assert.equal(resolveDimensionInput("8.0", threads, "thread")?.value, "specific:8.0");
  assert.equal(resolveDimensionInput("Full", threads.slice(1), "thread"), null);
  assert.equal(resolveDimensionInput("7", threads, "thread"), null);
});

test("slider indexes are discrete and clamp to the available list", () => {
  assert.equal(sliderIndexForValue(diameters, "8.0"), 3);
  assert.equal(valueForSliderIndex(diameters, 3), "8.0");
  assert.equal(sliderIndexForValue(diameters, "7.0"), 0);
  assert.equal(valueForSliderIndex(diameters, 99), null);
  assert.equal(valueForSliderIndex([{ value: "6.0" }], 0), "6.0");
});


test("metric diameter display uses M notation without redundant zeros", () => {
  assert.equal(formatMetricDiameter("8.0"), "M8");
  assert.equal(formatMetricDiameter("10.0"), "M10");
  assert.equal(formatMetricDiameter("12.00"), "M12");
  assert.equal(formatMetricDiameter("2.5"), "M2.5");
  assert.equal(formatMetricDiameter("2.50"), "M2.5");
  assert.equal(formatMetricDiameter("2.05"), "M2.05");
  assert.equal(formatMetricDiameter("0.0"), "M0");
});

test("manual values resolve back to the formatted M label but preserve backend value", () => {
  for (const input of ["8", "8.0", "8,0", "M8", "m8"]) {
    const item = resolveDimensionInput(input, diameters, "diameter");
    assert.equal(item?.value, "8.0");
    assert.equal(item?.text, "M8");
    assert.equal(item?.label, "M8");
  }
  const fractional = [{ value: "2.5", numeric: 2.5, text: formatMetricDiameter("2.5") }];
  assert.equal(resolveDimensionInput("M2.5", fractional, "diameter")?.value, "2.5");
  assert.equal(resolveDimensionInput("2,5", fractional, "diameter")?.value, "2.5");
});
