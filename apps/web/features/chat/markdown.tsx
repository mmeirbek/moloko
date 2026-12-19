"use client";

import { useMessagePartText } from "@assistant-ui/react";
import { useTranslations } from "next-intl";
import { createContext, lazy, memo, Suspense, useContext, useEffect, useMemo, useState, type ComponentProps } from "react";
import ReactMarkdown, { type Components, type ExtraProps, type Options } from "react-markdown";
import remarkGfm from "remark-gfm";

import { Check, Copy } from "@/components/icons";

import { ChartBlock } from "./chart-block";
import { parseChart } from "./chart-spec";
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

/** A fenced block's language (```python → "python") and its text; null when it is not one. */
function fencedCode(pre: HastNode | undefined): { language: string; code: string } | null {
  const code = pre?.children?.find((c) => c.type === "element" && c.tagName === "code");
  if (!code) return null;
  const classes: unknown[] = Array.isArray(code.properties?.className) ? code.properties.className : [];
  const language = classes.map(String).find((c) => c.startsWith("language-"))?.slice("language-".length) ?? "";
  return { language, code: textOf(code) };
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

function CopyCode({ code }: { code: string }) {
  const t = useTranslations("chat");
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="relative hit-area inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-[var(--code-fg)]/70 hover:text-[var(--code-fg)]"
      onClick={() => {
        void navigator.clipboard?.writeText(code).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
      data-testid="code-copy"
    >
      {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
      {copied ? t("copied") : t("copyCode")}
    </button>
  );
}

/** A code block as in ChatGPT: the language and a copy button above the code. A ```chart block
 *  is drawn as a chart, ```fen / ```pgn as a chess board, when their text is valid. */
function Pre({ node, children, ...props }: ComponentProps<"pre"> & ExtraProps) {
  const fenced = fencedCode(node as HastNode | undefined);
  const pre = (
    <div className="code-block overflow-hidden rounded-[10px] bg-[var(--code-bg)] ring-1 ring-(--glass-line)" data-testid="code-block">
      <div className="flex items-center justify-between gap-2 border-b border-white/10 py-1 pr-1.5 pl-3.5 font-mono text-[11px] text-[var(--code-fg)]/60 select-none">
        <span>{fenced?.language || "text"}</span>
        {fenced && <CopyCode code={fenced.code.replace(/\n$/, "")} />}
      </div>
      <pre {...props}>{children}</pre>
    </div>
  );
  if (fenced?.language === "chart") {
    const spec = parseChart(fenced.code);
    if (spec) return <ChartBlock spec={spec} />;
    return pre;
  }
  if (fenced?.language !== "fen" && fenced?.language !== "pgn") return pre;
  return (
    <Suspense fallback={pre}>
      <ChessCodeBlock language={fenced.language} code={fenced.code} fallback={pre} />
    </Suspense>
  );
}

/** A wide table scrolls sideways on its own (a phone), the text around it stays put. */
function Table({ children }: ComponentProps<"table"> & ExtraProps) {
  return (
    <div className="table-wrap" data-testid="md-table">
      <table>{children}</table>
    </div>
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
  table: Table,
  img: Img,
};

/**
 * Model output rendered as Markdown. Raw HTML in the output is NOT rendered
 * (react-markdown escapes it by default), so a model cannot inject markup. A ```chart block is
 * drawn as a chart (chart-spec.ts), a ```fen or ```pgn block as a chess board when chess.js
 * accepts it; otherwise they are shown as code. [n] are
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
