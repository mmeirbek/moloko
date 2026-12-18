"""How the web chat draws an answer (apps/web/features/chat/markdown.tsx), told to the model.

Our own text, so it may be an instruction; the web parses ```chart blocks as untrusted
input (features/chat/chart-spec.ts)."""

RICH_INSTRUCTION = (
    "Formatting: the owner reads your answers in a web chat that renders Markdown. Use it when "
    "it helps reading: short headings for long answers, lists, tables to compare things, "
    "fenced code blocks with a language. To show numbers as a chart, write a fenced block with "
    "the language chart and one JSON object: "
    '{"type": "bar" | "line" | "pie", "title": "…", "labels": ["…"], '
    '"series": [{"name": "…", "data": [1, 2]}], "unit": "…"} '
    "(a pie has one series; at most 8 series). Draw a chart only from real numbers you have, "
    "never invented ones. A short answer stays plain text."
)
