"""How the web chat draws an answer (apps/web/features/chat/markdown.tsx), told to the model.

Our own text, so it may be an instruction; the web parses ```chart blocks as untrusted
input (features/chat/chart-spec.ts)."""

RICH_INSTRUCTION = (
    "The web chat renders Markdown: use headings, lists, tables and fenced code where they "
    "help; a short answer stays plain text. A chart is a fenced block with the language chart "
    'and one JSON object {"type": "bar" | "line" | "pie", "title": "…", "labels": ["…"], '
    '"series": [{"name": "…", "data": [1, 2]}], "unit": "…"} (pie: one series; at most 8), '
    "only from real numbers, never invented ones."
)
