---
name: test-moloko-app
description: Start a throwaway moloko stack (offline mock models, its own ports and volumes) and walk a user-visible change in a real browser on desktop and phone width, with screenshots. Use before handing back any change the owner can see.
---

# Test moloko in a real browser

Never use the owner's live install (`~/moloko`) or its database. This stack is separate: compose
project `moloko-e2e`, port 18080 (`E2E_PORT` to change), its own volumes, the offline mock provider
(no keys, no cost).

1. **Start it and keep it running.** From your worktree:
   `KEEP=1 infrastructure/scripts/e2e.sh tests/<the spec closest to your change>.spec.ts`
   (`NO_BUILD=1` reuses images when only tests changed). On a Mac with colima, pass the Docker
   group: `DOCKER_GID=$(colima ssh -- stat -c %g /var/run/docker.sock) …`. The script prints
   `Stack kept: http://127.0.0.1:18080 (env: <file>)` — keep that env path.
2. **Log in** as `owner` / `e2e owner password 123`.
3. **Walk the flow as the owner would.** Use Playwright (`e2e/` has it installed) or the browser
   tools you have. Check, at 1280×800 and at 390×844 (phone):
   - the change does what was asked, and the way back out works (undo, cancel, close);
   - the state survives a page reload;
   - nothing overlaps, overflows or jumps; text is readable; the page is usable with a thumb;
   - Russian and English (switch in Settings) both fit.
   Take a screenshot of each step you checked; fix anything rough and walk it again.
4. **Write a scenario** in `e2e/tests/` only when the flow can break again and a unit test cannot
   catch it (see `docs/internals/testing.md`).
5. **Tear down what you started, by project name only:**
   `docker compose -p moloko-e2e --env-file <env file> down -v --remove-orphans`
   `docker volume rm moloko_e2e_workspaces moloko_e2e_files`
   Never remove containers or volumes by pattern: the owner's real stack may share this Docker host.

In your final message say which screens and widths you checked and attach or list the screenshots.
