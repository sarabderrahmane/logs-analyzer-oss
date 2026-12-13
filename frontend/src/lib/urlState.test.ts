import { describe, expect, it } from "vitest";

import {
  decodeShareIdFromHash,
  decodeStateFromHash,
  encodeShareHash,
  encodeStateToHash,
} from "./urlState";
import { emptyQueryState, addCondition } from "./queryBuilder/types";

describe("share hash (phase 5.7)", () => {
  it("round-trips a share id", () => {
    const hash = encodeShareHash("Ab3dEf9hIjk");
    expect(hash).toBe("#s=Ab3dEf9hIjk");
    expect(decodeShareIdFromHash(hash)).toBe("Ab3dEf9hIjk");
    expect(decodeShareIdFromHash("s=Ab3dEf9hIjk")).toBe("Ab3dEf9hIjk");
  });

  it("rejects non-share hashes and malformed ids", () => {
    expect(decodeShareIdFromHash("#q=xyz")).toBeNull();
    expect(decodeShareIdFromHash("")).toBeNull();
    expect(decodeShareIdFromHash(null)).toBeNull();
    expect(decodeShareIdFromHash("#s=")).toBeNull();
    expect(decodeShareIdFromHash("#s=tiny")).toBeNull(); // < 8 chars
    expect(decodeShareIdFromHash("#s=has space injection")).toBeNull();
  });

  it("legacy #q= decode ignores #s= hashes", () => {
    expect(decodeStateFromHash("#s=Ab3dEf9hIjk")).toBeNull();
  });
});

describe("urlState (T-F-33)", () => {
  it("round-trips an empty QueryState", () => {
    const state = emptyQueryState();
    const hash = encodeStateToHash(state);
    expect(hash).toMatch(/^#q=.+/);
    const decoded = decodeStateFromHash(hash);
    expect(decoded).not.toBeNull();
    expect(decoded?.groups.length).toBe(state.groups.length);
  });

  it("round-trips a populated QueryState", () => {
    let state = emptyQueryState();
    state = addCondition(state, state.groups[0].id);
    state = addCondition(state, state.groups[0].id);
    const hash = encodeStateToHash(state);
    const decoded = decodeStateFromHash(hash);
    expect(decoded?.groups[0].conditions.length).toBe(2);
  });

  it("returns empty string for null/undefined input", () => {
    expect(encodeStateToHash(null)).toBe("");
    expect(encodeStateToHash(undefined)).toBe("");
  });

  it("returns null for empty / malformed hash", () => {
    expect(decodeStateFromHash("")).toBeNull();
    expect(decodeStateFromHash(null)).toBeNull();
    expect(decodeStateFromHash("#q=GARBAGE!!!")).toBeNull();
  });

  it("accepts hash with or without # prefix", () => {
    const state = emptyQueryState();
    const hash = encodeStateToHash(state);
    const withoutHash = hash.slice(1); // "q=..."
    expect(decodeStateFromHash(hash)).not.toBeNull();
    expect(decodeStateFromHash(withoutHash)).not.toBeNull();
  });

  it("ignores arbitrary JSON without `groups` field", () => {
    // Compress a non-QueryState JSON
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const fakeState = { foo: "bar" } as any;
    const hash = encodeStateToHash(fakeState);
    expect(decodeStateFromHash(hash)).toBeNull();
  });
});
