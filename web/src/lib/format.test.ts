import { describe, expect, it } from "vitest";
import { formatDuration, formatTimestamp, splitCitations } from "./format";

describe("formatTimestamp", () => {
  it.each([
    [0, "0:00"],
    [12, "0:12"],
    [754.4, "12:34"],
    [3725, "1:02:05"],
    [null, "0:00"],
  ])("%s -> %s", (input, out) => expect(formatTimestamp(input as number)).toBe(out));
});

describe("formatDuration", () => {
  it("rounds to minutes and adds hours", () => {
    expect(formatDuration(754)).toBe("13 min");
    expect(formatDuration(3725)).toBe("1 h 2 min");
    expect(formatDuration(null)).toBe("–");
  });
});

describe("splitCitations", () => {
  it("splits known citations and keeps unknown ones as text", () => {
    expect(splitCitations("A [1][2] b [9].", 2)).toEqual(["A ", { cite: 1 }, { cite: 2 }, " b [9]."]);
  });
  it("returns the whole text when there are no citations", () => {
    expect(splitCitations("No passage matches.", 0)).toEqual(["No passage matches."]);
  });
});
