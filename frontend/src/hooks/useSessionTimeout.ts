import { useEffect, useMemo, useState } from "react";

const STORAGE_PREFIX = "heilkom.session-timeout.v1";

export const SESSION_TIMEOUT_OPTIONS = [0, 15, 30, 60] as const;

const normalizeMinutes = (value: unknown): number => {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return 15;
  }
  const rounded = Math.round(parsed);
  return SESSION_TIMEOUT_OPTIONS.includes(rounded as (typeof SESSION_TIMEOUT_OPTIONS)[number]) ? rounded : 15;
};

const readStored = (storageKey: string): number => {
  if (typeof window === "undefined") {
    return 15;
  }
  try {
    const raw = window.localStorage.getItem(`${STORAGE_PREFIX}:${storageKey}`);
    return normalizeMinutes(raw);
  } catch {
    return 15;
  }
};

const writeStored = (storageKey: string, minutes: number): void => {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(`${STORAGE_PREFIX}:${storageKey}`, String(minutes));
  } catch {
    // Ignore storage errors (e.g., Safari private mode).
  }
};

export const useSessionTimeout = (storageKey: string) => {
  const [timeoutMinutes, setTimeoutMinutes] = useState<number>(() => readStored(storageKey));

  useEffect(() => {
    setTimeoutMinutes(readStored(storageKey));
  }, [storageKey]);

  useEffect(() => {
    writeStored(storageKey, timeoutMinutes);
  }, [storageKey, timeoutMinutes]);

  return useMemo(
    () => ({
      timeoutMinutes,
      timeoutMs: timeoutMinutes > 0 ? timeoutMinutes * 60 * 1000 : 0,
      setTimeoutMinutes: (next: number) => {
        setTimeoutMinutes(normalizeMinutes(next));
      },
    }),
    [timeoutMinutes]
  );
};
