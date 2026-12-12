import { describe, expect, it } from "vitest";
import { parseAnswer, parseInline } from "./answer";
import { formatTime } from "./format";
import { createSseParser } from "./sse";

describe("parseInline", () => {
  it("splits text, bold and citation markers", () => {
    expect(parseInline("Budget is **$180k** [c12].")).toEqual([
      { kind: "text", text: "Budget is ", bold: false },
      { kind: "text", text: "$180k", bold: true },
      { kind: "text", text: " ", bold: false },
      { kind: "cite", id: "c12" },
      { kind: "text", text: ".", bold: false },
    ]);
  });

  it("expands grouped markers and leaves other brackets alone", () => {
    const parts = parseInline("Agreed [c3, c7] [see notes]");
    expect(parts.filter((p) => p.kind === "cite")).toEqual([
      { kind: "cite", id: "c3" },
      { kind: "cite", id: "c7" },
    ]);
    expect(parts[parts.length - 1]).toEqual({ kind: "text", text: " [see notes]", bold: false });
  });
});

describe("parseAnswer", () => {
  it("groups paragraphs and lists", () => {
    const blocks = parseAnswer("Two decisions:\n\n- SMS only [c1]\n- English only [c2]\n\n1. First\n2. Second\n\nDone.");
    expect(blocks.map((b) => b.kind)).toEqual(["paragraph", "list", "list", "paragraph"]);
    expect(blocks[1]).toMatchObject({ kind: "list", ordered: false });
    expect(blocks[2]).toMatchObject({ kind: "list", ordered: true });
    expect(blocks[1].kind === "list" && blocks[1].items.length).toBe(2);
  });

  it("returns nothing for an empty answer", () => {
    expect(parseAnswer("")).toEqual([]);
  });
});

describe("createSseParser", () => {
  it("handles events split across chunks and several events in one chunk", () => {
    const parse = createSseParser<{ type: string; text?: string }>();
    expect(parse('data: {"type":"token","te')).toEqual([]);
    expect(parse('xt":"Hi"}\n\ndata: {"type":"reset"}\n\ndata: {"type"')).toEqual([
      { type: "token", text: "Hi" },
      { type: "reset" },
    ]);
    expect(parse(':"done"}\n\n')).toEqual([{ type: "done" }]);
  });
});

describe("formatTime", () => {
  it("shows hours only when needed", () => {
    expect(formatTime(75)).toBe("01:15");
    expect(formatTime(3675)).toBe("01:01:15");
  });
});
