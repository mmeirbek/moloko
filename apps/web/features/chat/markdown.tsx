"use client";

import { useMessagePartText } from "@assistant-ui/react";
import { createContext, useContext, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";

import { ChessBoardBlock } from "@/features/chess/board-block";
import { boardBlock } from "@/features/chess/chess-logic";

import { remarkCitations } from "./citations";

/** The sources an answer may cite as [n], and what tapping one does (#47). */
export interface Citations {
  known: ReadonlySet<number>;
  onCite: (n: number) => void;
  label: (n: number) => string;
}

/** Set by the answer around its text; none = [n] stays text. */
export const CitationContext = createContext<Citations | null>(null);

interface HastNode {
  type?: string;
  tagName?: string;
  value?: string;
  properties?: { className?: unknown };
  children?: HastNode[];
}

function textOf(node: HastNode | undefined): string {
  if (!node) return "";
  if (node.type === "text") return node.value ?? "";
  return (node.children ?? []).map(textOf).join("");
}

/** A ```fen / ```pgn code block → what to draw, or null (a normal code block). */
function chessIn(pre: HastNode | undefined) {
  const code = pre?.children?.find((c) => c.type === "element" && c.tagName === "code");
  const classes: unknown[] = Array.isArray(code?.properties?.className) ? code.properties.className : [];
  const language = classes.includes("language-fen") ? "fen" : classes.includes("language-pgn") ? "pgn" : null;
  return language ? boardBlock(language, textOf(code)) : null;
}

/**
 * Model output rendered as Markdown. Raw HTML in the output is NOT rendered
 * (react-markdown escapes it by default), so a model cannot inject markup. A ```fen or ```pgn
 * block is drawn as a chess board when chess.js accepts it, otherwise shown as code.
 */
export function MarkdownBody({ text, citations }: { text: string; citations?: Citations | null }) {
  const known = citations?.known;
  const remarkPlugins = useMemo(() => (known && known.size > 0 ? [remarkGfm, remarkCitations(known)] : [remarkGfm]), [known]);
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        rehypePlugins={[rehypeHighlight]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow">
              {children}
            </a>
          ),
          // Only remarkCitations makes a <sup data-cite>: model output cannot (raw HTML is not rendered).
          sup: ({ node, children, ...props }) => {
            const n = Number((node?.properties as { dataCite?: unknown } | undefined)?.dataCite);
            if (!citations || !Number.isInteger(n) || !citations.known.has(n)) return <sup {...props}>{children}</sup>;
            return (
              <sup>
                <button
                  type="button"
                  className="relative hit-area mx-px inline-block px-0.5 font-mono text-[0.7rem] leading-normal text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
                  aria-label={citations.label(n)}
                  onClick={() => citations.onCite(n)}
                  data-cite={n}
                >
                  [{n}]
                </button>
              </sup>
            );
          },
          pre: ({ node, children, ...props }) => {
            const block = chessIn(node as HastNode | undefined);
            return block ? <ChessBoardBlock block={block} /> : <pre {...props}>{children}</pre>;
          },
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

export function MarkdownText() {
  const { text } = useMessagePartText();
  return <MarkdownBody text={text} citations={useContext(CitationContext)} />;
}
