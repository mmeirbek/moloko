import { expect, test } from "@playwright/test";

import { api, unique, watchErrors } from "./helpers";

// The whole video path on the real render service: script → render (ffmpeg in its container)
// → the MP4 plays on the page. A silent draft with gradient scenes: no voice, no stock keys.
test("video: a silent draft renders to an MP4 the page plays", async ({ page, request }) => {
  const errors = watchErrors(page);
  const project = await api<{ id: string }>(request, "POST", "/videos/projects", { title: unique("Знакомство") });
  await api(request, "PATCH", `/videos/projects/${project.id}`, {
    hook: "Знакомься: moloko",
    voice_mode: "none",
    scenes: [
      { say: "Это moloko, твой помощник дома.", on_screen: "Знакомься: moloko" },
      { say: "Он помнит тебя и пишет первым.", on_screen: "Он помнит" },
      { say: "А агенты делают работу в фоне.", on_screen: "Агенты работают" },
    ],
  });

  await page.goto(`/videos/${project.id}`);
  await page.getByTestId("start-render").click();
  await expect(page.getByTestId("render-progress")).toBeVisible();
  const player = page.getByTestId("video-player");
  await expect(player).toBeVisible({ timeout: 150_000 });
  await expect(page.getByTestId("render-failed")).toHaveCount(0);

  // The file is a real MP4 of the expected length, served to the owner.
  const src = await player.getAttribute("src");
  expect(src).toBeTruthy();
  const media = await request.get(src!);
  expect(media.ok()).toBeTruthy();
  expect(media.headers()["content-type"]).toContain("video/mp4");
  expect((await media.body()).byteLength).toBeGreaterThan(20_000);
  const duration = await player.evaluate(
    (v: HTMLVideoElement) =>
      new Promise<number>((resolve) =>
        v.readyState >= 1 ? resolve(v.duration) : v.addEventListener("loadedmetadata", () => resolve(v.duration)),
      ),
  );
  expect(duration).toBeGreaterThan(3);
  expect(errors).toEqual([]);
});
