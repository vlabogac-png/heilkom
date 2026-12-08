import { useEffect, useMemo, useState } from "react";

export type ThemeMode = "light" | "dark" | "system";

const STORAGE_PREFIX = "heilkom.theme.v1";

const readStoredMode = (storageKey: string): ThemeMode => {
  if (typeof window === "undefined") {
    return "system";
  }
  try {
    const raw = window.localStorage.getItem(`${STORAGE_PREFIX}:${storageKey}`);
    return raw === "light" || raw === "dark" || raw === "system" ? raw : "system";
  } catch {
    return "system";
  }
};

const writeStoredMode = (storageKey: string, mode: ThemeMode): void => {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(`${STORAGE_PREFIX}:${storageKey}`, mode);
  } catch {
    // Ignore storage errors (e.g., Safari private mode).
  }
};

const isSystemDark = (): boolean =>
  typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;

const applyMode = (mode: ThemeMode): void => {
  if (typeof document === "undefined") {
    return;
  }
  const dark = mode === "dark" || (mode === "system" && isSystemDark());
  document.documentElement.classList.toggle("dark", dark);
};

export const useThemeMode = (storageKey: string) => {
  const [mode, setMode] = useState<ThemeMode>(() => readStoredMode(storageKey));

  useEffect(() => {
    setMode(readStoredMode(storageKey));
  }, [storageKey]);

  useEffect(() => {
    applyMode(mode);
    writeStoredMode(storageKey, mode);

    if (mode !== "system" || typeof window === "undefined") {
      return;
    }
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => applyMode("system");
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [storageKey, mode]);

  return useMemo(
    () => ({
      mode,
      setMode: (next: ThemeMode) => {
        setMode(next);
      },
    }),
    [mode]
  );
};
