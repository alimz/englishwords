import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Progress, Unit, User, Word } from "../src/api/client";
import { createQueryClient, forgetSession } from "../src/app/queries";
import { routes } from "../src/app/router";
import { setTheme } from "../src/app/theme";

const learner: User = {
  id: 8,
  fullname: "Dana Learner",
  email: "dana@example.com",
};
const word: Word = {
  id: 10,
  word_en: "lantern",
  word_fa: "فانوس",
  pron: "/ˈlæntərn/",
  dsc_en: "A portable light.",
  exam_en: "She carried a lantern.",
  exam_fa: "او فانوسی به دست داشت.",
  book_id: 1,
  unit_id: 2,
  magnet: { id: 15, status_id: 1, exposures: 0, selected: true },
};
const unit: Unit = {
  book_id: 1,
  unit_id: 2,
  word_count: 1,
  selected_count: 0,
  selected: false,
  learned_count: 0,
};
const progress: Progress = {
  total: 1,
  statuses: { initial: 1, not_learned: 0, review: 0, learned: 0 },
  units: [{ ...unit, selected: true, selected_count: 1 }],
  recent: [],
  history_count: 0,
};
const studyId = "bdcfaf26-d9a4-4a2f-8011-b955939eb83e";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function page<T>(items: T[], total = items.length, size = 12, pageNumber = 1) {
  return { items, total, page: pageNumber, size };
}

type MockServer = (
  request: Request,
  path: string,
  search: URLSearchParams,
) => Response | undefined | Promise<Response | undefined>;

function mockServer(handler: MockServer, user: User | null = learner) {
  const mock = vi.fn(async (request: Request) => {
    const { pathname, searchParams } = new URL(request.url);
    const path = pathname.replace(/^\/api\/v1/u, "");
    const response = await handler(request, path, searchParams);
    if (response) return response;
    if (path === "/auth/me")
      return user ? json(user) : json({ detail: "Sign in required" }, 401);
    if (path === "/progress") return json(progress);
    if (path === "/books")
      return json([{ id: 1, word_count: 1, unit_count: 1, selected_words: 0 }]);
    if (path === "/books/1/units") return json([unit]);
    return json({ detail: "Unexpected test request" }, 500);
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

function renderRoute(path: string) {
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const user = userEvent.setup();
  const view = render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { ...view, router, client, user };
}

beforeEach(() => setTheme("system"));

describe("authentication", () => {
  it("redirects anonymous visitors away from protected routes", async () => {
    mockServer(() => undefined, null);
    const { router } = renderRoute("/progress");
    expect(
      await screen.findByRole("heading", { name: "Log in" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/login");
    expect(
      screen.queryByRole("navigation", { name: "Main navigation" }),
    ).not.toBeInTheDocument();
  });

  it("restores a session and preserves the location after a reload", async () => {
    const fetch = mockServer(() => undefined);
    const { router } = renderRoute("/progress");
    expect(
      await screen.findByRole("heading", { name: "Progress" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/progress");
    expect(
      fetch.mock.calls.some(([request]) =>
        new URL(request.url).pathname.endsWith("/auth/me"),
      ),
    ).toBe(true);
  });

  it("logs in with credentials and reports an invalid login", async () => {
    let count = 0;
    mockServer(async (request, path) => {
      if (path !== "/auth/login") return;
      expect(request.credentials).toBe("same-origin");
      expect(await request.json()).toEqual({
        email: learner.email,
        password: "typed password",
      });
      return ++count === 1
        ? json({ detail: "Incorrect email or password" }, 401)
        : json(learner);
    }, null);
    const { user, router } = renderRoute("/login");
    await user.type(await screen.findByLabelText("Email"), learner.email);
    await user.type(screen.getByLabelText("Password"), "typed password");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Incorrect email or password",
    );
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(
      await screen.findByRole("heading", { name: "Welcome, Dana" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/");
  });

  it("validates registration confirmation before sending credentials", async () => {
    const fetch = mockServer(async (request, path) => {
      if (path !== "/auth/register") return;
      expect(await request.json()).toEqual({
        fullname: learner.fullname,
        email: learner.email,
        password: "a long new password",
      });
      return json(learner, 201);
    }, null);
    const { user } = renderRoute("/register");
    await user.type(
      await screen.findByLabelText("Full name"),
      learner.fullname,
    );
    await user.type(screen.getByLabelText("Email"), learner.email);
    await user.type(
      screen.getByLabelText("Password", { exact: true }),
      "a long new password",
    );
    await user.type(
      screen.getByLabelText("Confirm password"),
      "not the same password",
    );
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Passwords do not match.")).toBeVisible();
    expect(
      fetch.mock.calls.every(([request]) => request.method === "GET"),
    ).toBe(true);
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(
      screen.getByLabelText("Confirm password"),
      "a long new password",
    );
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(
      await screen.findByRole("heading", { name: "Welcome, Dana" }),
    ).toBeVisible();
  });

  it("logs out through the API and removes cached user data", async () => {
    document.cookie = "ew_csrf=logout-test; Path=/";
    mockServer((request, path) => {
      if (path !== "/auth/logout") return;
      expect(request.method).toBe("POST");
      expect(request.headers.get("X-CSRF-Token")).toBe("logout-test");
      return new Response(null, { status: 204 });
    });
    const { user, client, router } = renderRoute("/settings");
    const profile = await screen.findByRole("region", { name: "Profile" });
    client.setQueryData(["history", 15], [{ id: 1 }]);
    await user.click(within(profile).getByRole("button", { name: "Log out" }));
    expect(
      await screen.findByRole("heading", { name: "Log in" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/login");
    expect(client.getQueriesData({ queryKey: ["history"] })).toHaveLength(0);
  });

  it("clears user queries when a protected API response signals session expiry", async () => {
    mockServer((_, path) =>
      path === "/progress"
        ? json({ detail: "Sign in required" }, 401)
        : undefined,
    );
    const { client, router } = renderRoute("/progress");
    const forget = () => forgetSession(client);
    window.addEventListener("englishwords:session-expired", forget);
    try {
      expect(
        await screen.findByRole("heading", { name: "Log in" }),
      ).toBeVisible();
      expect(router.state.location.pathname).toBe("/login");
      expect(client.getQueriesData({ queryKey: ["progress"] })).toHaveLength(0);
    } finally {
      window.removeEventListener("englishwords:session-expired", forget);
    }
  });
});

describe("vocabulary and units", () => {
  it("selects and deselects a unit using the CSRF cookie", async () => {
    document.cookie = "ew_csrf=csrf-test; Path=/";
    let selected = false;
    mockServer((request, path) => {
      if (path === "/books/1/units")
        return json([{ ...unit, selected, selected_count: Number(selected) }]);
      if (path !== "/units/1/2/selection") return;
      expect(request.headers.get("X-CSRF-Token")).toBe("csrf-test");
      expect(["PUT", "DELETE"]).toContain(request.method);
      selected = request.method === "PUT";
      return json({ ...unit, selected, selected_count: Number(selected) });
    });
    const { user } = renderRoute("/books/1");
    await user.click(
      await screen.findByRole("button", { name: "Select unit 2" }),
    );
    expect(await screen.findByText("Unit 2 selected.")).toBeVisible();
    const deselect = await screen.findByRole("button", {
      name: "Deselect unit 2",
    });
    await user.click(deselect);
    expect(
      await screen.findByRole("button", { name: "Select unit 2" }),
    ).toBeVisible();
    expect(await screen.findByText("Unit 2 deselected.")).toBeVisible();
  });

  it("handles vocabulary loading, empty search and a retryable failure", async () => {
    let failure = false;
    let pending = true;
    let resolveList: (() => void) | undefined;
    const ready = new Promise<void>((resolve) => {
      resolveList = resolve;
    });
    mockServer(async (_, path, search) => {
      if (path !== "/magnets") return;
      if (pending) await ready;
      if (failure) return json({ detail: "Catalog unavailable" }, 503);
      return json(search.get("q") ? page([]) : page([word]));
    });
    const { user } = renderRoute("/vocabulary");
    expect(
      await screen.findByRole("status", { name: "Loading vocabulary" }),
    ).toBeVisible();
    pending = false;
    resolveList?.();
    expect(await screen.findByRole("link", { name: "lantern" })).toBeVisible();
    const search = screen.getByRole("searchbox");
    await user.type(search, "missing");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(
      await screen.findByRole("heading", {
        name: "No words match these filters",
      }),
    ).toBeVisible();
    failure = true;
    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "فانوس");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Catalog unavailable",
    );
    failure = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", {
        name: "No words match these filters",
      }),
    ).toBeVisible();
  });

  it("keeps pagination in the URL and sends the selected page to the API", async () => {
    mockServer((_, path, search) => {
      if (path !== "/magnets") return;
      return search.get("page") === "2"
        ? json(page([{ ...word, id: 11, word_en: "meadow" }], 13, 12, 2))
        : json(page([word], 13));
    });
    const { user, router } = renderRoute("/vocabulary");
    expect(await screen.findByRole("link", { name: "lantern" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("link", { name: "meadow" })).toBeVisible();
    expect(screen.getByText("Page 2 of 2")).toBeVisible();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    expect(router.state.location.search).toBe("?page=2");
  });

  it("displays bilingual examples, renders provider text safely and edits status without exposure", async () => {
    let status = 1;
    const fakeAudio = vi.fn(function Audio() {
      return { play: vi.fn().mockResolvedValue(undefined), pause: vi.fn() };
    });
    vi.stubGlobal("Audio", fakeAudio);
    const fetch = mockServer(async (request, path) => {
      if (path === "/words/10")
        return json({ ...word, magnet: { ...word.magnet, status_id: status } });
      if (path === "/words/10/dictionary")
        return json({
          available: true,
          synonyms: ["lamp", "<strong>provider text</strong>"],
        });
      if (path === "/magnets/15/history")
        return json(page([{ id: 1, status_id: status, timestamp: null }]));
      if (path !== "/magnets/15/status") return;
      expect(await request.json()).toEqual({ status_id: 4 });
      status = 4;
      return json({ ...word.magnet, status_id: status });
    });
    const { user } = renderRoute("/vocabulary/10");
    const title = await screen.findByRole("heading", { name: "lantern" });
    expect(title).toHaveAttribute("dir", "ltr");
    expect(screen.getByText("فانوس", { exact: true })).toHaveAttribute(
      "lang",
      "fa",
    );
    expect(screen.getByText("او فانوسی به دست داشت.")).toHaveAttribute(
      "dir",
      "rtl",
    );
    expect(screen.getByText("She carried a lantern.")).toHaveAttribute(
      "lang",
      "en",
    );
    expect(
      await screen.findByText("<strong>provider text</strong>"),
    ).toHaveProperty("tagName", "LI");
    expect(await screen.findByText("Date unavailable")).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Play pronunciation" }),
    );
    expect(
      await screen.findByRole("button", { name: "Stop pronunciation" }),
    ).toBeVisible();
    expect(fakeAudio).toHaveBeenCalledWith("/api/v1/words/10/audio");
    await user.click(screen.getByRole("button", { name: "Learned" }));
    expect(await screen.findByText("Status saved as learned.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Learned" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(
      fetch.mock.calls.every(
        ([request]) => !request.url.endsWith("/exposures"),
      ),
    ).toBe(true);
  });
});

describe("study and preferences", () => {
  it("records one intentional reveal, reuses the event on reload, and completes the session", async () => {
    const eventIds: string[] = [];
    let status = 1;
    const fetch = mockServer(async (request, path) => {
      if (path === `/learning/sessions/${studyId}/queue`)
        return json(
          page([{ ...word, magnet: { ...word.magnet, status_id: status } }]),
        );
      if (path === "/magnets/15/exposures") {
        const { event_id } = await request.json();
        eventIds.push(event_id);
        return json({ ...word.magnet, exposures: 1 });
      }
      if (path === "/magnets/15/status") {
        status = 3;
        return json({ ...word.magnet, status_id: status });
      }
    });
    const path = `/study/${studyId}`;
    const first = renderRoute(path);
    expect(
      await screen.findByRole("button", { name: "Reveal word" }),
    ).toBeVisible();
    expect(
      screen.queryByText("فانوس", { exact: true }),
    ).not.toBeInTheDocument();
    expect(eventIds).toHaveLength(0);
    await first.user.dblClick(
      screen.getByRole("button", { name: "Reveal word" }),
    );
    expect(await screen.findByText("فانوس", { exact: true })).toBeVisible();
    expect(eventIds).toHaveLength(1);
    first.unmount();

    const second = renderRoute(path);
    expect(
      await screen.findByRole("button", { name: "Reveal word" }),
    ).toBeVisible();
    await second.user.keyboard("r");
    expect(await screen.findByText("فانوس", { exact: true })).toBeVisible();
    expect(eventIds).toHaveLength(2);
    expect(eventIds[0]).toBe(eventIds[1]);
    expect(eventIds[0]).toMatch(/^[a-f0-9-]{36}$/u);
    await second.user.click(screen.getByRole("button", { name: "Review" }));
    const finish = await screen.findByRole("button", {
      name: "Finish session",
    });
    expect(finish).toHaveFocus();
    expect(eventIds).toHaveLength(2);
    expect(
      fetch.mock.calls.filter(([request]) => request.url.endsWith("/status")),
    ).toHaveLength(1);
    await second.user.keyboard("n");
    expect(
      await screen.findByRole("heading", { name: "Session complete" }),
    ).toBeVisible();
  });

  it("stores theme and edits profile using the authenticated API", async () => {
    mockServer(async (request, path) => {
      if (path !== "/users/me") return;
      expect(request.method).toBe("PATCH");
      expect(await request.json()).toEqual({ fullname: "Dana Revised" });
      return json({ ...learner, fullname: "Dana Revised" });
    });
    const { user, client } = renderRoute("/settings");
    const appearance = await screen.findByRole("group", { name: "Appearance" });
    await user.click(within(appearance).getByRole("radio", { name: "Dark" }));
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
    expect(localStorage.getItem("englishwords.theme")).toBe("dark");
    await user.click(within(appearance).getByRole("radio", { name: "Light" }));
    expect(document.documentElement).toHaveAttribute("data-theme", "light");
    const name = screen.getByLabelText("Full name");
    await user.clear(name);
    await user.type(name, "Dana Revised");
    await user.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("Profile saved.")).toBeVisible();
    await waitFor(() =>
      expect(client.getQueryData(["session"])).toMatchObject({
        fullname: "Dana Revised",
      }),
    );
    act(() => setTheme("system"));
    expect(
      within(appearance).getByRole("radio", { name: "System" }),
    ).toBeChecked();
  });
});
