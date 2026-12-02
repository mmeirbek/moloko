# Testing

Rules for writing tests and for asking for them in review.

## What to test

- Test behaviour that can break: permissions and approvals (`tools/runner.py`, route protection,
  CSRF), money (pricing, the monthly limit, paid-key switch), state machines and recovery
  (`agents/engine.py`, worker restarts), parsing untrusted input (provider streams, tool output, MCP,
  uploads), migrations, and the logic a bug fix changed.
- Leave out tests for what types already guarantee, copy text, constants, prompt wording, snapshots,
  "the mock was called", and props rendered to static markup. Prompt and model behaviour is checked
  by evals (`evals/`), not by string equality in unit tests.
- Extend before you add: when an existing test or table covers the behaviour, add a case there.
- Test at one layer: the lowest one that fails on `main`. Don't repeat the case in the API test, the
  service test and the web test.

## Bug fixes

- Logic, state, data and protocol bugs: first a test that fails on `main` for that reason, then the
  fix. The test must exercise the code path that *produced* the bad state; a test that hand-builds an
  impossible row only proves the repair code works.
- Purely visual bugs (spacing, colour, alignment): before/after screenshots instead of a test.

## Backend tests

- They run against real PostgreSQL and Valkey in throwaway containers
  (`infrastructure/scripts/test-api.sh [pytest args]`). Never point them at a real database.
- Models are the offline mock provider (`enable_mock_provider`); scripted orchestrator replies live in
  `app/orchestrator/mock_script.py`. A test never calls a paid provider.
- Settings come from `tests/conftest.py:make_settings(**overrides)`. Features that add model calls
  or prompt text (memory learning, the default persona) are off unless the test turns them on.

## Waiting for work

- Wait on the thing that marks the milestone: the event row, the task status, a returned future.
  Don't add `asyncio.sleep` to make a test pass, don't poll in a loop, don't raise a timeout. A test
  that needs a sleep to pass is wrong. (Some old tests still sleep; replace them when you touch them.)
- Flaky tests are fixed, not retried.

## Web tests

- `vitest` for logic next to its source (`*.test.ts`). Logic a component calls belongs in a plain
  module with a unit test, not in a rendered-component test.
- `e2e/` (Playwright, `infrastructure/scripts/e2e.sh`) for flows that need the real stack: login,
  chat streaming, approvals, reconnect. One flow per test, assertions only on what the flow is about.
