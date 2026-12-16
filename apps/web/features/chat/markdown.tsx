"use client";

import { useMessagePartText } from "@assistant-ui/react";
import { createContext, lazy, memo, Suspense, useContext, useEffect, useMemo, useState, type ComponentProps } from "react";
import ReactMarkdown, { type Components, type ExtraProps, type Options } from "react-markdown";
import remarkGfm from "remark-gfm";

import { remarkCitations } from "./citations";
import { webLink, workspacePicture } from "./markdown-image";
import { ZoomImage } from "./zoom-image";

// Loaded on first use: chess.js and react-chessboard only when an answer has a ```fen / ```pgn
// block, highlight.js only when it has a fenced code block.
type PluggableList = NonNullable<Options["rehypePlugins"]>;

const ChessCodeBlock = lazy(() => import("@/features/chess/board-block").then((m) => ({ default: m.ChessCodeBlock })));
let highlight: PluggableList | null = null;
let loadingHighlight: Promise<void> | null = null;
const NO_REHYPE: PluggableList = [];

/** rehype-highlight once the text has a fenced code block and the module has arrived. */
function useRehypePlugins(text: string): PluggableList {
  const wanted = text.includes("```") || text.includes("~~~");
  const [, loaded] = useState(0);
  useEffect(() => {
    if (!wanted || highlight) return;
    let live = true;
    loadingHighlight ??= import("rehype-highlight").then((m) => {
      highlight = [m.default];
    });
    void loadingHighlight.then(() => live && loaded((n) => n + 1));
    return () => {
      live = false;
    };
  }, [wanted]);
  return wanted && highlight ? highlight : NO_REHYPE;
}

/** The sources an answer may cite as [n], and what tapping one does (#47). */
export interface Citations {
  known: ReadonlySet<number>;
  onCite: (n: number) => void;
  label: (n: number) => string;
}

/** Set by the answer around its text; none = [n] stays text. */
export const CitationContext = createContext<Citations | null>(null);

/** The URL of a picture in the task's folder (set around an agent's answer); none = no
 *  workspace, so `![](path)` stays its alt text. */
export const WorkspacePictureContext = createContext<((path: string) => string) | null>(null);

function Img({ src, alt }: ComponentProps<"img"> & ExtraProps) {
  const pictureUrl = useContext(WorkspacePictureContext);
  const raw = typeof src === "string" ? src : undefined;
  const path = workspacePicture(raw);
  if (path && pictureUrl) return <ZoomImage src={pictureUrl(path)} alt={alt ?? ""} />;
  const link = webLink(raw);
  if (link)
    return (
      <a href={link} target="_blank" rel="noopener noreferrer nofollow">
        {alt || link}
      </a>
    );
  return <>{alt}</>;
}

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

/** A ```fen / ```pgn code block → its language and text, or null (a normal code block). */
function chessCode(pre: HastNode | undefined): { language: "fen" | "pgn"; code: string } | null {
  const code = pre?.children?.find((c) => c.type === "element" && c.tagName === "code");
  const classes: unknown[] = Array.isArray(code?.properties?.className) ? code.properties.className : [];
  const language = classes.includes("language-fen") ? "fen" : classes.includes("language-pgn") ? "pgn" : null;
  return language ? { language, code: textOf(code) } : null;
}

function Cite({ node, children, ...props }: ComponentProps<"sup"> & ExtraProps) {
  const citations = useContext(CitationContext);
  // Only remarkCitations makes a <sup data-cite>: model output cannot (raw HTML is not rendered).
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
}

function Pre({ node, children, ...props }: ComponentProps<"pre"> & ExtraProps) {
  const pre = <pre {...props}>{children}</pre>;
  const chess = chessCode(node as HastNode | undefined);
  if (!chess) return pre;
  return (
    <Suspense fallback={pre}>
      <ChessCodeBlock language={chess.language} code={chess.code} fallback={pre} />
    </Suspense>
  );
}

/** One object for every render: a new one would remount every block (and reset a board's move). */
const COMPONENTS: Components = {
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow">
      {children}
    </a>
  ),
  sup: Cite,
  pre: Pre,
  img: Img,
};

/**
 * Model output rendered as Markdown. Raw HTML in the output is NOT rendered
 * (react-markdown escapes it by default), so a model cannot inject markup. A ```fen or ```pgn
 * block is drawn as a chess board when chess.js accepts it, otherwise shown as code. [n] are
 * citations when a CitationContext around it knows them. Images: see markdown-image.ts.
 */
export const MarkdownBody = memo(function MarkdownBody({ text }: { text: string }) {
  const known = useContext(CitationContext)?.known;
  const remarkPlugins = useMemo(() => (known && known.size > 0 ? [remarkGfm, remarkCitations(known)] : [remarkGfm]), [known]);
  const rehypePlugins = useRehypePlugins(text);
  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={remarkPlugins} rehypePlugins={rehypePlugins} components={COMPONENTS}>
        {text}
      </ReactMarkdown>
    </div>
  );
});

export function MarkdownText() {
  const { text } = useMessagePartText();
  return <MarkdownBody text={text} />;
}
