"use client";

import { useTheme } from "next-themes";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type ReactNode } from "react";

/**
 * A ```mermaid block drawn as a diagram. mermaid (v13: no DOM needed to lay out, no `<style>`
 * in its SVG) is loaded only when the first diagram is drawn. Model output is untrusted:
 * `securityLevel: "strict"` (no click handlers; v13 draws no HTML in labels without an
 * extension), and the SVG is parsed in an inert document and cleaned before it reaches the page. A text mermaid cannot draw shows the
 * code with a note — never a broken box.
 *
 * CSP: our `style-src` has no 'unsafe-inline', so the `style` attributes in the SVG (the root
 * declares its colour variables there) would be refused when parsed. They are renamed in the
 * text and set again through CSSOM (`el.style.cssText`), which CSP does not govern.
 */

type Mermaid = (typeof import("mermaid"))["default"];
let loading: Promise<Mermaid> | null = null;
let seq = 0;

function loadMermaid(): Promise<Mermaid> {
  loading ??= import("mermaid").then((m) => m.default);
  return loading;
}

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** Colours from the app's own tokens (globals.css), read at draw time: light and dark. */
function themeVariables(dark: boolean) {
  const sky = token("--sky");
  const fg = token("--foreground");
  const card = token("--card");
  const muted = token("--muted");
  const line = token("--muted-foreground");
  const palette = dark
    ? ["#5f9cf3", "#e76624", "#00a888", "#d28e05", "#a77bf3", "#e2588d"]
    : ["#257de0", "#f47230", "#00b894", "#f2a600", "#8b5cf6", "#d9467a"];
  return {
    darkMode: dark,
    fontFamily: getComputedStyle(document.body).fontFamily || "sans-serif",
    fontSize: "14px",
    background: card,
    primaryColor: dark ? "#1e2b40" : "#e8f0fc",
    primaryBorderColor: sky,
    primaryTextColor: fg,
    secondaryColor: muted,
    tertiaryColor: muted,
    mainBkg: dark ? "#1e2b40" : "#e8f0fc",
    nodeBorder: sky,
    nodeTextColor: fg,
    textColor: fg,
    lineColor: line,
    edgeLabelBackground: card,
    ...Object.fromEntries(palette.map((c, i) => [`pie${i + 1}`, c])),
    pieStrokeColor: card,
    pieOuterStrokeColor: card,
    pieOpacity: "1",
    xyChart: { plotColorPalette: palette.join(", "), backgroundColor: "transparent" },
  };
}

const ALLOWED_HREF = /^#/;
const MIN_WIDTH = 420;
const STYLE = "data-mermaid-style";

/** The SVG text as page nodes: parsed inert, scripts/foreign content/handlers/links dropped,
 *  `style` attributes moved to CSSOM (see above). Null when it is not one SVG. */
function toNode(svg: string, available: number): SVGSVGElement | null {
  // Renamed before parsing: Chrome's DOMParser document inherits the page's CSP and would
  // refuse the attribute already there.
  const doc = new DOMParser().parseFromString(svg.replace(/\sstyle="/g, ` ${STYLE}="`), "image/svg+xml");
  const root = doc.documentElement;
  if (root.nodeName !== "svg" || doc.querySelector("parsererror")) return null;
  root.querySelectorAll("script, foreignObject, iframe, object, embed, style").forEach((el) => el.remove());
  for (const el of [root, ...root.querySelectorAll("*")]) {
    for (const attr of [...el.attributes]) {
      const name = attr.name.toLowerCase();
      if (name.startsWith("on") || name === "style") el.removeAttribute(attr.name);
      else if ((name === "href" || name === "xlink:href") && !ALLOWED_HREF.test(attr.value)) el.removeAttribute(attr.name);
    }
  }
  const node = document.importNode(root, true) as unknown as SVGSVGElement;
  for (const el of [node, ...node.querySelectorAll(`[${STYLE}]`)] as SVGElement[]) {
    const style = el.getAttribute(STYLE);
    if (style === null) continue;
    el.removeAttribute(STYLE);
    el.style.cssText = style;
  }
  // Laid out for the column, it fits it. One that could not be (a wide sequence, a pie's
  // legend aside) shrinks too, but a graph not below a readable size: it scrolls (a phone).
  const width = node.viewBox.baseVal?.width;
  if (width && width > available * 1.5 && !node.classList.contains("mermaid-pie"))
    node.style.minWidth = `${Math.min(width, MIN_WIDTH)}px`;
  return node;
}

type State = { code: string; theme: string; node: SVGSVGElement } | { code: string; theme: string; failed: true };

export function MermaidBlock({ code, fallback }: { code: string; fallback: ReactNode }) {
  const t = useTranslations("chat.widgets");
  const { resolvedTheme } = useTheme();
  const theme = resolvedTheme === "dark" ? "dark" : "light";
  const [state, setState] = useState<State | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const wrap = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    // Laid out for the column it is drawn in (a phone: flows may turn top-down); the frame's
    // padding is 2 × 12 px.
    const width = Math.max(260, Math.min(900, (wrap.current?.clientWidth ?? 640) - 24));
    void (async () => {
      try {
        const mermaid = await loadMermaid();
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: "strict",
          theme: "base",
          themeVariables: themeVariables(theme === "dark"),
          xyChart: { width, height: Math.round(Math.min(400, Math.max(260, width * 0.65))) },
        });
        const { svg } = await mermaid.render(`mermaid-${++seq}`, code, { availableWidth: width });
        const node = toNode(svg, width);
        if (live) setState(node ? { code, theme, node } : { code, theme, failed: true });
      } catch {
        if (live) setState({ code, theme, failed: true });
      }
    })();
    return () => {
      live = false;
    };
  }, [code, theme]);

  const current = state && state.code === code ? state : null;
  useEffect(() => {
    if (current && "node" in current) box.current?.replaceChildren(current.node);
  }, [current]);

  // The old drawing stays while a new theme is drawn; the code shows until the first one.
  return (
    <div ref={wrap}>
      {current && "failed" in current ? (
        <div data-testid="mermaid-failed">
          {fallback}
          <p className="mt-1 text-xs text-muted-foreground">{t("diagramFailed")}</p>
        </div>
      ) : current ? (
        <div ref={box} className="mermaid-block" data-testid="mermaid-diagram" role="figure" />
      ) : (
        fallback
      )}
    </div>
  );
}
