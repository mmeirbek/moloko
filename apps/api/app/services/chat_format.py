"""How the web chat draws an answer (apps/web/features/chat/markdown.tsx), told to the model.

Our own text, so it may be an instruction; the web treats every widget block as untrusted
input (features/chat/widgets.ts). Kept short: every prompt token costs a slow model time."""

RICH_INSTRUCTION = (
    "The web chat renders Markdown. Use headings, lists and tables where they help; a short "
    "answer stays plain text. Widgets, at most one per idea, only when they make it clearer:\n"
    "- Callout: a line > [!NOTE], > [!TIP], > [!WARNING] or > [!CAUTION], then > text.\n"
    "- Key numbers: a ```stats block, one `value | label` per line, 2-6 lines.\n"
    "- Processes, flows, timelines, mind maps, charts: a ```mermaid block (flowchart, "
    "sequenceDiagram, timeline, mindmap, xychart-beta for bar/line, pie). Quote node and axis "
    "labels, not a pie title; no click or style lines. Charts only from real numbers, never "
    "invented ones."
)
