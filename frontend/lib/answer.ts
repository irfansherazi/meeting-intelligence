/**
 * Turn a model answer into renderable blocks. The model writes light Markdown
 * (paragraphs, bullet or numbered lists, **bold**) with citation markers like
 * [c12] or [c3, c7]. Rendering it ourselves avoids pulling in a Markdown
 * library and, more importantly, never injects model output as HTML.
 */

export type Inline =
  | { kind: "text"; text: string; bold: boolean }
  | { kind: "cite"; id: string };

export type Block =
  | { kind: "paragraph"; content: Inline[] }
  | { kind: "list"; ordered: boolean; items: Inline[][] };

const MARKER = /\[(c\d+(?:\s*[,;]\s*c\d+)*)\]/g;
const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+(.*)$/;
const ORDERED = /^\s*\d+[.)]\s+/;

export function parseInline(text: string): Inline[] {
  const parts: Inline[] = [];
  const pushText = (value: string) => {
    value.split(/(\*\*[^*]+\*\*)/g).forEach((piece) => {
      if (!piece) return;
      const bold = piece.startsWith("**") && piece.endsWith("**") && piece.length > 4;
      parts.push({ kind: "text", text: bold ? piece.slice(2, -2) : piece, bold });
    });
  };
  let last = 0;
  for (const match of text.matchAll(MARKER)) {
    pushText(text.slice(last, match.index));
    match[1].split(/[,;]/).forEach((id) => parts.push({ kind: "cite", id: id.trim() }));
    last = match.index + match[0].length;
  }
  pushText(text.slice(last));
  return parts;
}

/** The answer as plain text, without markers or Markdown. Used for screen reader announcements. */
export function toPlainText(text: string): string {
  const inline = (parts: Inline[]) => parts.map((part) => (part.kind === "text" ? part.text : "")).join("");
  return parseAnswer(text)
    .flatMap((block) => (block.kind === "paragraph" ? [inline(block.content)] : block.items.map(inline)))
    .map((line) => line.replace(/\s+([.,;:!?])/g, "$1").trim())
    .filter(Boolean)
    .join("\n");
}

export function parseAnswer(text: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ kind: "paragraph", content: parseInline(paragraph.join(" ")) });
    paragraph = [];
  };
  for (const line of text.split("\n")) {
    const bullet = line.match(BULLET);
    if (bullet) {
      flush();
      const ordered = ORDERED.test(line);
      const previous = blocks[blocks.length - 1];
      if (previous?.kind === "list" && previous.ordered === ordered) {
        previous.items.push(parseInline(bullet[1]));
      } else {
        blocks.push({ kind: "list", ordered, items: [parseInline(bullet[1])] });
      }
    } else if (line.trim() === "") {
      flush();
    } else {
      paragraph.push(line.replace(/^#+\s*/, "").trim());
    }
  }
  flush();
  return blocks;
}
