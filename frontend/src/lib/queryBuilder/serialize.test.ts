import { describe, expect, it } from "vitest";

import {
  addCondition,
  addGroup,
  emptyQueryState,
  isValidRegex,
  operatorsForField,
  queryStateToParams,
  removeCondition,
  setSort,
  updateCondition,
} from "./types";
import {
  decodeQueryState,
  encodeQueryState,
  readFromSearchParams,
  writeToSearchParams,
} from "./serialize";

describe("queryBuilder/types — DSL helpers", () => {
  it("emptyQueryState provides one empty AND group", () => {
    const s = emptyQueryState();
    expect(s.groups).toHaveLength(1);
    expect(s.groups[0].combinator).toBe("and");
    expect(s.groups[0].conditions).toEqual([]);
  });

  it("operatorsForField returns relevant ops for url and status", () => {
    expect(operatorsForField("url")).toContain("contains");
    expect(operatorsForField("url")).toContain("regex");
    expect(operatorsForField("status")).toContain("between");
  });

  it("isValidRegex catches bad patterns", () => {
    expect(isValidRegex("^/blog/")).toBe(true);
    expect(isValidRegex("(unterminated")).toBe(false);
    expect(isValidRegex("")).toBe(true);
  });

  it("addCondition / updateCondition / removeCondition are immutable", () => {
    const s0 = emptyQueryState();
    const groupId = s0.groups[0].id;
    const s1 = addCondition(s0, groupId);
    expect(s1).not.toBe(s0);
    expect(s1.groups[0].conditions).toHaveLength(1);

    const condId = s1.groups[0].conditions[0].id;
    const s2 = updateCondition(s1, groupId, condId, {
      field: "status",
      operator: "eq",
      value: 200,
    });
    expect(s2.groups[0].conditions[0].value).toBe(200);
    expect(s1.groups[0].conditions[0].value).not.toBe(200);

    const s3 = removeCondition(s2, groupId, condId);
    expect(s3.groups[0].conditions).toHaveLength(0);
  });

  it("addGroup appends a new AND group", () => {
    const s0 = emptyQueryState();
    const s1 = addGroup(s0);
    expect(s1.groups).toHaveLength(2);
  });
});

describe("queryStateToParams — serialize to backend params", () => {
  it("serializes url contains -> url_glob with %x%", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "url",
      operator: "contains",
      value: "produit",
    });
    expect(queryStateToParams(s)).toEqual({ url_glob: "%produit%" });
  });

  it("serializes url regex -> url_regex", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "url",
      operator: "regex",
      value: "^/blog/.*",
    });
    expect(queryStateToParams(s).url_regex).toBe("^/blog/.*");
  });

  it("serializes url IN to escaped alternation regex", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "url",
      operator: "in",
      value: ["/a", "/b.c"],
    });
    const p = queryStateToParams(s);
    expect(p.url_regex).toMatch(/^\^\(/);
    expect(p.url_regex).toContain("/b\\.c");
  });

  it("serializes status between -> status_min/max", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "status",
      operator: "between",
      value: [400, 499],
    });
    expect(queryStateToParams(s)).toMatchObject({
      status_min: 400,
      status_max: 499,
    });
  });

  it("serializes bot eq -> bot_family", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "bot",
      operator: "eq",
      value: "googlebot",
    });
    expect(queryStateToParams(s).bot_family).toBe("googlebot");
  });

  it("emits sort=field:dir for first sort criterion", () => {
    let s = emptyQueryState();
    s = setSort(s, [{ field: "hits", direction: "desc" }]);
    expect(queryStateToParams(s).sort).toBe("hits:desc");
  });

  it("serializes template filters to backend params", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "template",
      operator: "contains",
      value: "PDP",
    });
    expect(queryStateToParams(s).template_glob).toBe("%PDP%");
  });

  it("ignores depth/ttfb/hits filters (non supportés backend V1)", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "depth",
      operator: "gte",
      value: 3,
    });
    expect(queryStateToParams(s)).toEqual({});
  });

  it("composed: 4 conditions roundtrip safely to params", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    s = addCondition(s, gid);
    s = addCondition(s, gid);
    s = addCondition(s, gid);
    const [c1, c2, c3, c4] = s.groups[0].conditions;
    s = updateCondition(s, gid, c1.id, {
      field: "url",
      operator: "contains",
      value: "fiche",
    });
    s = updateCondition(s, gid, c2.id, {
      field: "bot",
      operator: "eq",
      value: "googlebot",
    });
    s = updateCondition(s, gid, c3.id, {
      field: "status",
      operator: "gte",
      value: 500,
    });
    s = updateCondition(s, gid, c4.id, {
      field: "section",
      operator: "eq",
      value: "produit",
    });
    s = setSort(s, [{ field: "hits", direction: "desc" }]);
    const p = queryStateToParams(s);
    expect(p).toEqual({
      url_glob: "%fiche%",
      bot_family: "googlebot",
      status_min: 500,
      section: "produit",
      sort: "hits:desc",
    });
  });
});

describe("encodeQueryState / decodeQueryState round-trip", () => {
  it("roundtrips a non-trivial state", () => {
    let s = emptyQueryState();
    const gid = s.groups[0].id;
    s = addCondition(s, gid);
    const cid = s.groups[0].conditions[0].id;
    s = updateCondition(s, gid, cid, {
      field: "url",
      operator: "regex",
      value: "^/blog/[0-9]+$",
    });
    s = setSort(s, [{ field: "depth", direction: "asc" }]);

    const enc = encodeQueryState(s);
    expect(typeof enc).toBe("string");
    expect(enc.length).toBeGreaterThan(0);

    const dec = decodeQueryState(enc);
    expect(dec).not.toBeNull();
    expect(dec!.groups[0].conditions[0]).toMatchObject({
      field: "url",
      operator: "regex",
      value: "^/blog/[0-9]+$",
    });
    expect(dec!.sort).toEqual([{ field: "depth", direction: "asc" }]);
  });

  it("decodeQueryState returns null on malformed input", () => {
    expect(decodeQueryState("###not-base64###")).toBeNull();
    expect(decodeQueryState("")).toBeNull();
  });

  it("readFromSearchParams reads ?qb=...", () => {
    const s = emptyQueryState();
    const qs = writeToSearchParams(s);
    const params = new URLSearchParams(qs);
    const back = readFromSearchParams(params);
    expect(back).not.toBeNull();
    expect(back!.groups[0].combinator).toBe("and");
  });
});
