import { useSyncExternalStore } from "react";

export const themeOptions = ["light", "dark", "system"] as const;
export type Theme = (typeof themeOptions)[number];

const preferenceKey = "englishwords.theme";
const appearance =
  typeof window !== "undefined"
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : undefined;
let preference: Theme = "system";

function savedPreference(): Theme {
  try {
    const saved = localStorage.getItem(preferenceKey);
    return themeOptions.find((option) => option === saved) ?? "system";
  } catch {
    return preference;
  }
}

function applyTheme() {
  const resolved =
    preference === "system"
      ? appearance?.matches
        ? "dark"
        : "light"
      : preference;
  document.documentElement.dataset.theme = resolved;
}

export function initializeTheme() {
  preference = savedPreference();
  applyTheme();
  appearance?.addEventListener("change", applyTheme);
}

export function setTheme(theme: Theme) {
  preference = theme;
  try {
    localStorage.setItem(preferenceKey, theme);
  } catch {
    // The preference still applies for this page when browser storage is disabled.
  }
  applyTheme();
  window.dispatchEvent(new Event("englishwords:theme"));
}

function subscribe(listener: () => void) {
  function sync() {
    preference = savedPreference();
    applyTheme();
    listener();
  }
  window.addEventListener("englishwords:theme", listener);
  window.addEventListener("storage", sync);
  return () => {
    window.removeEventListener("englishwords:theme", listener);
    window.removeEventListener("storage", sync);
  };
}

export function useTheme() {
  return useSyncExternalStore(subscribe, () => preference);
}
