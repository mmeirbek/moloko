"use client";

import { useMessagePartText } from "@assistant-ui/react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";

import { ChessBoardBlock } from "@/features/chess/board-block";
import { boardBlock } from "@/features/chess/chess-logic";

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
export function MarkdownBody({ text }: { text: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow">
              {children}
            </a>
          ),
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
  return <MarkdownBody text={text} />;
}
