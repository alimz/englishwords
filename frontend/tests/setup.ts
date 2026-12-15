import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

const media = new EventTarget();
vi.stubGlobal("matchMedia", () =>
  Object.assign(media, {
    matches: false,
    media: "(prefers-color-scheme: dark)",
    onchange: null,
  }),
);

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  localStorage.clear();
  document.cookie = "ew_csrf=; Max-Age=0; Path=/";
  vi.unstubAllGlobals();
  vi.stubGlobal("matchMedia", () => media);
});
