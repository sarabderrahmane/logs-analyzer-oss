/**
 * Phase 6.1 — Tests lib/segments (clés de périmètre vs présentation).
 */
import { describe, expect, it } from "vitest";

import type { QueryState } from "@/lib/queryBuilder/types";

import {
  SEGMENT_SCOPE_KEYS,
  queryStateToSegmentScope,
  segmentParamSummary,
  segmentParamsFromSearch,
  segmentScopeParams,
} from "./segments";

function stateWith(
  conditions: {
    field: string;
    operator: string;
    value: string | number | string[] | [number, number];
  }[],
): QueryState {
  return {
    groups: [
      {
        id: "g1",
        combinator: "and",
        conditions: conditions.map((c, i) => ({
          id: `c${i}`,
          field: c.field as never,
          operator: c.operator as never,
          value: c.value as never,
        })),
      },
    ],
    sort: [],
  };
}

describe("segmentScopeParams", () => {
  it("garde les clés de périmètre et retire tri/pagination", () => {
    expect(
      segmentScopeParams({
        section: "blog",
        status_min: 200,
        sort: "hits:desc",
        page: 3,
        per_page: 50,
      }),
    ).toEqual({ section: "blog", status_min: 200 });
  });

  it("host est une clé de périmètre", () => {
    expect(SEGMENT_SCOPE_KEYS).toContain("host");
    expect(segmentScopeParams({ host: "shop.example.com" })).toEqual({
      host: "shop.example.com",
    });
  });

  it("ignore les valeurs vides", () => {
    expect(segmentScopeParams({ section: "", template: "pdp" })).toEqual({
      template: "pdp",
    });
  });
});

describe("queryStateToSegmentScope (Data Explorer)", () => {
  it("projette un QueryState visuel sur les clés de périmètre", () => {
    const state = stateWith([
      { field: "section", operator: "eq", value: "produit" },
      { field: "status", operator: "between", value: [200, 299] },
      { field: "host", operator: "eq", value: "shop.example.com" },
      { field: "indexable", operator: "eq", value: "true" },
    ]);
    expect(queryStateToSegmentScope(state)).toEqual({
      section: "produit",
      status_min: 200,
      status_max: 299,
      host: "shop.example.com",
      indexable: "true",
    });
  });

  it("écarte les dimensions sans équivalent backend (depth/ttfb/hits)", () => {
    const state = stateWith([
      { field: "depth", operator: "gte", value: 3 },
      { field: "ttfb", operator: "lte", value: 500 },
      { field: "url", operator: "contains", value: "blog" },
    ]);
    expect(queryStateToSegmentScope(state)).toEqual({ url_glob: "%blog%" });
  });

  it("indexable « indifférent » (valeur vide) n'est pas sérialisé", () => {
    const state = stateWith([
      { field: "indexable", operator: "eq", value: "" },
      { field: "template", operator: "eq", value: "pdp" },
    ]);
    expect(queryStateToSegmentScope(state)).toEqual({ template: "pdp" });
  });

  it("QueryState vide → aucun périmètre", () => {
    expect(queryStateToSegmentScope(stateWith([]))).toEqual({});
  });
});

describe("segmentParamsFromSearch", () => {
  it("extrait host depuis l'URL", () => {
    expect(
      segmentParamsFromSearch({ host: "www.example.com", other: "x" }),
    ).toEqual({ host: "www.example.com" });
  });
});

describe("segmentParamSummary", () => {
  it("inclut le host dans le résumé", () => {
    expect(
      segmentParamSummary({ section: "blog", host: "shop.example.com" }),
    ).toBe("section blog - host shop.example.com");
  });

  it("inclut le metric_filter dans le résumé", () => {
    expect(segmentParamSummary({ metric_filter: "marge>=50" })).toBe(
      "marge>=50",
    );
  });
});

describe("metric_filter (phase 6.2)", () => {
  it("est une clé de périmètre persistable", () => {
    expect(SEGMENT_SCOPE_KEYS).toContain("metric_filter");
    expect(segmentScopeParams({ metric_filter: "marge>=50", page: 2 })).toEqual(
      { metric_filter: "marge>=50" },
    );
  });

  it("se propage depuis l'URL vers les appels API", () => {
    expect(segmentParamsFromSearch({ metric_filter: "marge>=50" })).toEqual({
      metric_filter: "marge>=50",
    });
  });
});
