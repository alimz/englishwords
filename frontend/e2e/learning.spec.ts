import { randomUUID } from "node:crypto";
import { expect, test, type Page, type TestInfo } from "@playwright/test";
import type { Word } from "../src/api/client";

const apiUrl = "/api/v1";
const password = "E2E sample passphrase 47";
const name = "Mina Rahimi";

function navigate(page: Page, link: string) {
  return page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("link", { name: link, exact: true })
    .click();
}

async function register(page: Page, email: string) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL("/");
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toBeVisible();
}

async function login(page: Page, email: string) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page).toHaveURL("/");
}

async function logout(page: Page) {
  await navigate(page, "Settings");
  await page
    .getByRole("main")
    .getByRole("button", { name: "Log out", exact: true })
    .click();
  await expect(page).toHaveURL("/login");
}

async function magnetFor(page: Page, wordId: number) {
  const response = await page.request.get(`${apiUrl}/words/${wordId}`);
  expect(response.ok()).toBe(true);
  const word = (await response.json()) as Word;
  if (!word.magnet) throw new Error(`The word ${wordId} should have a Magnet.`);
  return word.magnet;
}

async function screenshot(page: Page, info: TestInfo, file: string) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(
    overflow,
    "the page should fit the viewport without scrolling horizontally",
  ).toBe(false);
  if (process.env.E2E_SCREENSHOTS === "1") {
    await page.evaluate(async () => {
      await document.fonts.ready;
      window.scrollTo(0, 0);
    });
    await page.screenshot({
      path: info.outputPath(file),
      animations: "disabled",
      fullPage: info.project.name === "desktop",
      scale: "css",
    });
  }
}

test("register, study vocabulary, retain progress and isolate learning records", async ({
  page,
  browser,
}, info) => {
  const email = `e2e-${randomUUID()}@example.com`;
  await page.addInitScript(() => {
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = async function (this: HTMLMediaElement) {
      await play.call(this);
      document.documentElement.dataset.e2eAudioPlayed = "true";
    };
  });

  await register(page, email);
  expect(
    (await page.context().cookies()).find(({ name }) => name === "ew_session"),
  ).toMatchObject({
    httpOnly: true,
    sameSite: "Lax",
  });
  await logout(page);
  await page.goto("/vocabulary/1");
  await expect(page).toHaveURL("/login");
  await login(page, email);
  if (info.project.name === "desktop") {
    await page.reload();
    await expect(
      page.getByRole("navigation", { name: "Main navigation" }),
    ).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(
      page.getByRole("link", { name: "Skip to content" }),
    ).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("main")).toBeFocused();
  }

  await navigate(page, "Books & units");
  await expect(
    page.getByRole("heading", { name: "Books & units", exact: true }),
  ).toBeVisible();
  const books = page.getByRole("navigation", { name: "Books", exact: true });
  await books.getByRole("link", { name: /^Book 2/ }).click();
  await expect(
    page.getByRole("heading", { name: "Book 2 units" }),
  ).toBeVisible();
  await books.getByRole("link", { name: /^Book 1/ }).click();
  await page
    .getByRole("button", { name: "Select unit 1", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Deselect unit 1", exact: true }),
  ).toBeVisible();
  await expect(
    page.locator(".toast").getByText("Unit 1 selected.", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Dismiss notification" }).click();
  await navigate(page, "Overview");
  await expect(
    page.getByRole("heading", { name: "Selected units" }),
  ).toBeVisible();
  await screenshot(page, info, "overview-light.png");

  await navigate(page, "Vocabulary");
  await expect(
    page.getByRole("link", { name: "meadow", exact: true }),
  ).toBeVisible();
  await page.getByRole("searchbox").fill("lantern");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "meadow", exact: true }),
  ).toHaveCount(0);
  const loadSynonyms = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith("/words/1/dictionary"),
  );
  await page.getByRole("link", { name: "lantern", exact: true }).click();
  await expect(page).toHaveURL("/vocabulary/1");
  await expect(
    page.getByRole("heading", { name: "lantern", exact: true }),
  ).toBeVisible();
  const translation = page.getByText("فانوس", { exact: true });
  await expect(translation).toHaveAttribute("lang", "fa");
  await expect(translation).toHaveAttribute("dir", "rtl");
  await expect(
    page.getByText("A portable light with a protective cover."),
  ).toBeVisible();
  await expect(
    page.getByText("Mina carried a lantern along the garden path."),
  ).toBeVisible();
  await expect(
    page.getByText("مینا در مسیر باغ فانوسی به دست داشت."),
  ).toHaveAttribute("dir", "rtl");

  const before = await magnetFor(page, 1);
  expect((await loadSynonyms).ok()).toBe(true);
  await expect(page.getByText("lamp", { exact: true })).toBeVisible();

  const loadAudio = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith("/words/1/audio"),
  );
  await page.getByRole("button", { name: "Play pronunciation" }).click();
  const audio = await loadAudio;
  expect(audio.ok()).toBe(true);
  expect(audio.headers()["content-type"]).toMatch(/^audio\//);
  await expect(page.locator("html")).toHaveAttribute(
    "data-e2e-audio-played",
    "true",
  );
  await page.getByRole("button", { name: "Learned", exact: true }).click();
  await expect.poll(async () => (await magnetFor(page, 1)).status_id).toBe(4);
  expect((await magnetFor(page, 1)).exposures).toBe(before.exposures);
  await expect(
    page.getByRole("button", { name: "Learned", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Status saved as learned.")).toBeVisible();
  await page.getByRole("button", { name: "Dismiss notification" }).click();
  await screenshot(page, info, "vocabulary-light.png");

  await navigate(page, "Progress");
  await expect(
    page.getByRole("heading", { name: "Progress", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("1 of 2 selected words learned")).toBeVisible();
  const progress = await page.request.get(`${apiUrl}/progress`);
  expect(await progress.json()).toMatchObject({
    total: 2,
    statuses: { learned: 1 },
  });
  await page.reload();
  await expect(page).toHaveURL("/progress");
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toBeVisible();

  await navigate(page, "Study");
  await page
    .getByRole("button", { name: "Start session", exact: true })
    .click();
  await expect(page).toHaveURL(/\/study\/[\da-f-]+/);
  const studyId = new URL(page.url()).pathname.split("/").at(-1);
  await expect(page.getByRole("button", { name: "Reveal word" })).toBeVisible();
  const beforeStudy =
    (await magnetFor(page, 1)).exposures + (await magnetFor(page, 2)).exposures;
  const exposure = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/exposures"),
  );
  if (info.project.name === "desktop") {
    await page.keyboard.press("r");
  } else {
    await page.getByRole("button", { name: "Reveal word" }).click();
  }
  expect((await exposure).ok()).toBe(true);
  const review = page.waitForResponse(
    (response) =>
      response.request().method() === "PATCH" &&
      new URL(response.url()).pathname.endsWith("/status"),
  );
  await page.getByRole("button", { name: "Review", exact: true }).click();
  expect((await review).ok()).toBe(true);
  expect(
    (await magnetFor(page, 1)).exposures + (await magnetFor(page, 2)).exposures,
  ).toBe(beforeStudy + 1);

  const historyUrl = `${apiUrl}/magnets/${before.id}/history`;
  const historyBefore = await (await page.request.get(historyUrl)).json();
  expect(historyBefore.items).toEqual(
    expect.arrayContaining([expect.objectContaining({ status_id: 4 })]),
  );
  await navigate(page, "Books & units");
  await page
    .getByRole("button", { name: "Deselect unit 1", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Select unit 1", exact: true }),
  ).toBeVisible();
  expect(
    await (await page.request.get(`${apiUrl}/progress`)).json(),
  ).toMatchObject({ total: 0 });
  await page
    .getByRole("button", { name: "Select unit 1", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Deselect unit 1", exact: true }),
  ).toBeVisible();
  expect(await (await page.request.get(historyUrl)).json()).toEqual(
    historyBefore,
  );

  await navigate(page, "Settings");
  await page.getByRole("radio", { name: "Dark" }).check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.goto("/vocabulary/1");
  await expect(
    page.getByRole("heading", { name: "lantern", exact: true }),
  ).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await screenshot(page, info, "vocabulary-dark.png");
  await expect(
    page.getByRole("heading", { name: "Learning history" }),
  ).toBeVisible();

  await navigate(page, "Settings");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.getByRole("radio", { name: "System" }).check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  const origin = new URL(page.url()).origin;
  const other = await browser.newContext({ baseURL: origin });
  try {
    const registration = await other.request.post(`${apiUrl}/auth/register`, {
      headers: { Origin: origin },
      data: {
        email: `e2e-${randomUUID()}@example.com`,
        password,
        fullname: "Other Learner",
      },
    });
    expect(registration.status()).toBe(201);
    const csrf = (await other.cookies()).find(
      (cookie) => cookie.name === "ew_csrf",
    );
    expect(csrf).toBeDefined();
    const [otherHistory, otherStatus, otherQueue, otherWord] =
      await Promise.all([
        other.request.get(historyUrl),
        other.request.patch(`${apiUrl}/magnets/${before.id}/status`, {
          headers: { Origin: origin, "X-CSRF-Token": csrf?.value ?? "" },
          data: { status_id: 2 },
        }),
        other.request.get(`${apiUrl}/learning/sessions/${studyId}/queue`),
        other.request.get(`${apiUrl}/words/1`),
      ]);
    expect(otherHistory.status()).toBe(404);
    expect(otherStatus.status()).toBe(404);
    expect(otherQueue.status()).toBe(404);
    expect(await otherWord.json()).toMatchObject({ magnet: null });
    expect(await (await page.request.get(historyUrl)).json()).toEqual(
      historyBefore,
    );
  } finally {
    await other.close();
  }

  await logout(page);
  await page.goto("/progress");
  await expect(page).toHaveURL("/login");
  expect((await page.request.get(historyUrl)).status()).toBe(401);
});

test("the public proxy serves the API contract, readiness and static routes", async ({
  request,
}) => {
  const [live, ready, contract, route, missingAsset, oversizedRequest] =
    await Promise.all([
      request.get(`${apiUrl}/health/live`),
      request.get(`${apiUrl}/health/ready`),
      request.get(`${apiUrl}/openapi.json`),
      request.get("/vocabulary/1"),
      request.get("/assets/incorrect-build-hash.js"),
      request.post(`${apiUrl}/auth/register`, {
        data: { fullname: "a".repeat(34_000) },
      }),
    ]);
  expect(await live.json()).toEqual({ status: "ok" });
  expect(await ready.json()).toEqual({ status: "ok" });
  expect(await contract.json()).toMatchObject({
    openapi: expect.stringMatching(/^3\./),
  });
  expect(route.status()).toBe(200);
  expect(route.headers()["content-security-policy"]).toContain(
    "frame-ancestors 'none'",
  );
  expect(route.headers()["cache-control"]).toContain("no-cache");
  expect(missingAsset.status()).toBe(404);
  expect(oversizedRequest.status()).toBe(413);
  expect(oversizedRequest.headers()["content-type"]).toContain(
    "application/problem+json",
  );
  expect(await oversizedRequest.json()).toMatchObject({ status: 413 });
});
