import { describe, expect, it } from "vitest";

import { MAX_SERIES, niceScale, OTHER, parseChart } from "./chart-spec";

describe("parseChart", () => {
  it("reads the full form", () => {
    const spec = parseChart('{"type":"line","title":"T","labels":["a","b"],"series":[{"name":"x","data":[1,2]}],"unit":"%"}');
    expect(spec).toEqual({ type: "line", title: "T", labels: ["a", "b"], series: [{ name: "x", data: [1, 2] }], unit: "%" });
  });

  it("reads the short forms and fills missing labels and values", () => {
    expect(parseChart('{"data":{"a":1,"b":"2"}}')).toMatchObject({ type: "bar", labels: ["a", "b"], series: [{ data: [1, 2] }] });
    const spec = parseChart('{"type":"bar","labels":["a"],"series":[{"name":"x","data":[1,2,3]},{"name":"y","data":[4]}]}');
    expect(spec?.labels).toEqual(["a", "2", "3"]);
    expect(spec?.series[1]?.data).toEqual([4, 0, 0]);
  });

  it("rejects what is not a chart, so the block stays code", () => {
    for (const bad of [
      "not json",
      "[1,2]",
      '{"type":"radar","data":[1]}',
      '{"type":"bar"}',
      '{"series":[{"data":[1,"x"]}]}',
      '{"series":[{"data":[]}]}',
      '{"type":"pie","data":[1,-2]}',
      '{"type":"pie","data":[0,0]}',
    ])
      expect(parseChart(bad), bad).toBeNull();
  });

  it("never cycles colours: extra series and slices fold into Other", () => {
    const series = Array.from({ length: 10 }, (_, i) => ({ name: `s${i}`, data: [1] }));
    const bar = parseChart(JSON.stringify({ type: "bar", labels: ["a"], series }));
    expect(bar?.series).toHaveLength(MAX_SERIES);
    expect(bar?.series.at(-1)).toEqual({ name: OTHER, data: [3] });

    const data = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`k${i}`, i + 1]));
    const pie = parseChart(JSON.stringify({ type: "pie", data }));
    expect(pie?.labels).toHaveLength(MAX_SERIES);
    expect(pie?.labels.at(-1)).toBe(OTHER);
    expect(pie?.series[0]?.data.reduce((a, b) => a + b, 0)).toBe(55);
  });
});

describe("niceScale", () => {
  it("starts at zero and ends on a round number", () => {
    expect(niceScale([3, 87])).toEqual({ min: 0, max: 100, step: 25 });
    expect(niceScale([-12, 30])).toMatchObject({ min: -20, max: 40 });
  });
});
