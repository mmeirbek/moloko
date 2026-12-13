# moloko in your IDE

Two small scripts that connect coding agents to your own moloko. Both need a **personal access
token**: moloko → Integrations → IDE → "New token" (shown once).

## MCP server (`moloko_mcp.py`)

Tools for the coding agent: `moloko_context` (who you are), `moloko_search` (your memory, chats,
tasks), `moloko_remember` (only when you ask it to; refused while learning is off in moloko),
`moloko_ask`, `moloko_handoff` (start a background task for moloko's
agents), `moloko_tasks`.

```bash
# Claude Code
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script /path/to/moloko/apps/mcp/moloko_mcp.py

# check the connection
MOLOKO_URL=... MOLOKO_TOKEN=... uv run --script apps/mcp/moloko_mcp.py --check
```

Other clients (opencode, Cline, Kilo Code, Cursor): add a stdio MCP server with the command
`uv run --script /path/to/moloko_mcp.py` and the two environment variables.

## Session log hook (`claude_code_hook.py`)

At the end of every Claude Code session, moloko writes a short note — what was done, decisions,
what is left — into the project's memory, so the next session (and moloko's chat) remembers it.
Nothing is written (and no model is called) while learning is off in moloko. The notes show in
Settings → Memory marked «Из IDE», where you can undo or delete them.

```json
{"hooks": {"SessionEnd": [{"hooks": [{"type": "command",
  "command": "MOLOKO_URL=https://... MOLOKO_TOKEN=mlk_... uv run --script /path/to/moloko/apps/mcp/claude_code_hook.py"}]}]}}
```

Only the text of your messages and the agent's answers is sent (no tool output), at most the last
20 000 characters. The token can be revoked any time in moloko.
