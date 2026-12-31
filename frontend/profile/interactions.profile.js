// Uses the page like a visitor and records, for each action, the time until the screen shows the
// result, the long tasks (over 50 ms, the page is frozen) and a CPU profile from Chrome.
// scripts/frontend_profile_report.py turns the file into a report.
import { writeFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const OUTPUT = process.env.PROFILE_OUT || "interaction-profile.json";

// two frames: React has rendered and the browser has painted
const painted = (page) =>
  page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));

test("profile the main interactions", async ({ page }) => {
  await page.addInitScript(() => {
    window.__longTasks = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) window.__longTasks.push(entry.duration);
    }).observe({ type: "longtask" });
  });

  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Profiler.enable");
  await cdp.send("Profiler.setSamplingInterval", { interval: 200 }); // microseconds

  const interactions = [];
  async function measure(name, action) {
    await page.evaluate(() => {
      window.__longTasks = [];
    });
    await cdp.send("Profiler.start");
    const start = Date.now();
    await action();
    await painted(page);
    const ms = Date.now() - start;
    const { profile } = await cdp.send("Profiler.stop");
    const longTasks = await page.evaluate(() => window.__longTasks);
    interactions.push({ name, ms, longTasks, cpu: profile });
  }

  const cards = page.locator('[data-testid="feed-item"]');
  // polled at every frame: Playwright's own retries would add up to a second to the timing
  const atLeast = (count) =>
    page.waitForFunction(
      (n) => document.querySelectorAll('[data-testid="feed-item"]').length >= n,
      count,
      { polling: "raf" },
    );

  await measure("Open the home page", async () => {
    await page.goto("/");
    await atLeast(20);
  });
  await measure("Scroll to the next 20 movies", async () => {
    await page.getByTestId("feed-loader").scrollIntoViewIfNeeded();
    await atLeast(40);
  });
  await measure("Search a title (includes the 300 ms debounce)", async () => {
    const answer = page.waitForResponse((r) => r.url().includes("title=love"));
    await page.getByRole("textbox", { name: "Search title" }).fill("love");
    await (await answer).finished();
  });
  await measure("Switch to the list view", async () => {
    await page.getByRole("button", { name: "List view" }).click();
  });
  await measure("Open the statistics page", async () => {
    await page.getByRole("link", { name: "Movies Statistics" }).click();
    await page.locator(".recharts-surface").first().waitFor({ timeout: 20000 });
  });
  await measure("Add vote_average to the chart", async () => {
    await page.getByRole("button", { name: "⭐ Display vote_average" }).click();
  });

  expect(interactions).toHaveLength(6);
  writeFileSync(OUTPUT, JSON.stringify({ interactions }));
});
