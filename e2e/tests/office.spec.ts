import { expect, test, type Page } from "@playwright/test";

import { api, newAgent, unique, waitForOffice, watchErrors } from "./helpers";

/** A tap on a character. The canvas is scrolled into view first and measured right then: typing
 *  into an agent's card scrolls the page when many agents (from earlier tests) fill the roster. */
async function tapCharacter(page: Page, at: { x: number; y: number }) {
  const canvas = page.locator("[data-testid=pixel-office] canvas");
  await canvas.scrollIntoViewIfNeeded();
  const box = (await canvas.boundingBox())!;
  await page.mouse.click(box.x + at.x, box.y + at.y);
}

test("pixel office: real agents, status after reload, inspector, pause freezes, the Orchestrator's helpers join and work", async ({ page, request }) => {
  const errors = watchErrors(page);
  const agent = await newAgent(request, { name: unique("Office") });
  await page.goto("/office/agents");
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.state === "idle");

  const card = page.locator(`li[data-agent-id="${agent.id}"]`);
  await card.getByPlaceholder("Дайте задачу…").fill("Office test [[mock:sleep:12]]");
  await card.getByRole("button", { name: "Запустить" }).click();
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.pose === "type", 20_000);
  await page.reload();
  await waitForOffice(page, (s) => ["working", "reviewing", "idle"].includes(s.find((a) => a.id === agent.id)?.status ?? ""));
  // done: it rests in the lounge — on a sofa, or standing by when earlier tests' agents took all
  // eight seats (sim.ts gives a spare tile to whoever has no place)
  const resting = await waitForOffice(
    page,
    (s) => {
      const me = s.find((a) => a.id === agent.id);
      return me?.state === "done" && (me.pose === "sit" || me.pose === "stand");
    },
    40_000,
  );

  const me = resting.find((a) => a.id === agent.id)!;
  await tapCharacter(page, me);
  const inspector = page.getByRole("complementary", { name: `Агент ${agent.name}` });
  await expect(inspector).toBeVisible();
  await page.getByRole("button", { name: "Закрыть" }).click();

  // long enough to walk to a desk from the far end of the office (3 tiles a second) and be paused there
  await card.getByPlaceholder("Дайте задачу…").fill("Pause test [[mock:sleep:20]]");
  await card.getByRole("button", { name: "Запустить" }).click();
  // at its desk: a tap on the character opens its panel (a tap in the roster opens its settings)
  const typing = await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.pose === "type", 20_000);
  const atDesk = typing.find((a) => a.id === agent.id)!;
  await tapCharacter(page, atDesk);
  await inspector.getByRole("button", { name: "Пауза" }).click();
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.state === "paused");
  await inspector.getByRole("button", { name: "Продолжить" }).click();
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.status === "idle", 60_000);

  // Parts of a plan are done by agents of this office (here: two new helpers it creates).
  await api(request, "POST", "/runs", { title: "Office crew", description: "[[mock:plan:2]] [[mock:spread]] [[mock:slowparts]]" });
  const helpers = async () =>
    (await api<{ id: string; name: string }[]>(request, "GET", "/agents")).filter((a) => /^Helper \d$/.test(a.name)).map((a) => a.id);
  await expect.poll(async () => (await helpers()).length, { timeout: 30_000 }).toBeGreaterThanOrEqual(2);
  const ids = await helpers();
  await waitForOffice(page, (s) => s.filter((a) => ids.includes(a.id) && a.status === "working").length >= 2, 40_000);
  await waitForOffice(page, (s) => s.filter((a) => a.status !== "idle").length === 0, 90_000);
  expect(errors).toEqual([]);
});

test("agent from a template rests in the office until it gets a task", async ({ page, request }) => {
  const errors = watchErrors(page);
  await page.goto("/office/agents");
  await page.getByTestId("add-agent").click();
  await page.getByTestId("template-translator").click();
  const inspector = page.getByRole("complementary", { name: /Агент Переводчик/ });
  await expect(inspector).toBeVisible();
  const agents = (await (await request.get("/api/v1/agents")).json()) as { id: string; name: string; created_at: string }[];
  const agent = agents.filter((a) => a.name.startsWith("Переводчик")).sort((a, b) => b.created_at.localeCompare(a.created_at))[0]!;
  // no task: it strolls around the office until it gets one
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.state === "idle");
  const tasks = (await (await request.get(`/api/v1/tasks?agent_id=${agent.id}&status=all`)).json()) as { items: unknown[] };
  expect(tasks.items).toEqual([]);

  const form = inspector.getByTestId("give-task");
  await form.getByRole("textbox").fill("Переведи: доброе утро [[mock:sleep:12]]");
  await form.getByRole("button", { name: "Дать задачу" }).click();
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.pose === "type", 20_000);
  await waitForOffice(page, (s) => s.find((a) => a.id === agent.id)?.status === "idle", 60_000);
  expect(errors).toEqual([]);
});
