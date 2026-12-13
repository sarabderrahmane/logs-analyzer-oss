/**
 * Phase 6.1 (Data Explorer) — inversion params ↔ QueryState.
 */
import { describe, expect, it } from "vitest";

import {
  paramsToQueryState,
  queryStateToParams,
  type BackendParams,
} from "./types";

describe("paramsToQueryState", () => {
  it("reconstruit un groupe AND de conditions depuis les params", () => {
    const state = paramsToQueryState({
      section: "produit",
      status_min: 200,
      status_max: 299,
      host: "shop.example.com",
      indexable: "true",
      metric_filter: "marge>=50",
    });
    expect(state.groups).toHaveLength(1);
    const fields = state.groups[0].conditions.map((c) => c.field);
    expect(fields).toEqual(
      expect.arrayContaining([
        "section",
        "status",
        "host",
        "indexable",
        "metric",
      ]),
    );
  });

  it("status_min == status_max → eq ; deux bornes → between", () => {
    const eq = paramsToQueryState({ status_min: 404, status_max: 404 });
    expect(eq.groups[0].conditions[0]).toMatchObject({
      field: "status",
      operator: "eq",
      value: 404,
    });
    const between = paramsToQueryState({ status_min: 200, status_max: 299 });
    expect(between.groups[0].conditions[0]).toMatchObject({
      field: "status",
      operator: "between",
      value: [200, 299],
    });
  });

  it("url_glob %x% → contains ; url_glob brut → eq", () => {
    expect(
      paramsToQueryState({ url_glob: "%blog%" }).groups[0].conditions[0],
    ).toMatchObject({ field: "url", operator: "contains", value: "blog" });
    expect(
      paramsToQueryState({ url_glob: "/produit/" }).groups[0].conditions[0],
    ).toMatchObject({ field: "url", operator: "eq", value: "/produit/" });
  });

  it("section avec virgule → in [...]", () => {
    expect(
      paramsToQueryState({ section: "blog,produit" }).groups[0].conditions[0],
    ).toMatchObject({ field: "section", operator: "in", value: ["blog", "produit"] });
  });
});

describe("round-trip params → QueryState → params", () => {
  const cases: BackendParams[] = [
    { section: "produit" },
    { section: "blog,produit" },
    { status_min: 200, status_max: 299 },
    { status_min: 404, status_max: 404 },
    { status_min: 500 },
    { status_max: 399 },
    { url_glob: "%blog%" },
    { url_glob: "/produit/" },
    { url_regex: "^/(a|b)$" },
    { template: "pdp" },
    { template_glob: "%cat%" },
    { template_regex: "^prod" },
    { bot_family: "googlebot" },
    { host: "shop.example.com" },
    { indexable: "true" },
    { indexable: "false" },
    { metric_filter: "marge>=50" },
    {
      section: "produit",
      status_min: 200,
      status_max: 299,
      host: "shop.example.com",
      indexable: "true",
      metric_filter: "marge>=50",
    },
  ];

  it.each(cases)("préserve %o", (params) => {
    const back = queryStateToParams(
      paramsToQueryState(params as Record<string, string | number>),
    );
    // On ne compare que les clés d'entrée (le sérialiseur peut ajouter
    // page/per_page par défaut, ici absents car état neuf).
    for (const [key, value] of Object.entries(params)) {
      expect(back[key]).toBe(value);
    }
  });
});
