import { useEffect, useRef, useState } from "react";

type UseAutoLogoutOptions = {
  onLogout: () => void;
  timeoutMs?: number;
  warningMs?: number;
  enabled?: boolean;
};

const ACTIVITY_EVENTS = ["mousedown", "keydown", "scroll", "touchstart", "pointerdown"] as const;

export function useAutoLogout({
  onLogout,
  timeoutMs = 15 * 60 * 1000,
  warningMs = 60 * 1000,
  enabled = true,
}: UseAutoLogoutOptions) {
  const [warningActive, setWarningActive] = useState(false);
  const [secondsRemaining, setSecondsRemaining] = useState<number | null>(null);
  const warningTimerRef = useRef<number | null>(null);
  const logoutTimerRef = useRef<number | null>(null);
  const countdownIntervalRef = useRef<number | null>(null);

  const clearTimers = () => {
    if (warningTimerRef.current !== null) {
      window.clearTimeout(warningTimerRef.current);
      warningTimerRef.current = null;
    }
    if (logoutTimerRef.current !== null) {
      window.clearTimeout(logoutTimerRef.current);
      logoutTimerRef.current = null;
    }
    if (countdownIntervalRef.current !== null) {
      window.clearInterval(countdownIntervalRef.current);
      countdownIntervalRef.current = null;
    }
  };

  useEffect(() => {
    if (!enabled) {
      clearTimers();
      setWarningActive(false);
      setSecondsRemaining(null);
      return;
    }

    const safeWarningMs = Math.max(5_000, Math.min(warningMs, timeoutMs - 1_000));

    const startCountdown = () => {
      setWarningActive(true);
      const deadline = Date.now() + safeWarningMs;
      setSecondsRemaining(Math.max(1, Math.ceil(safeWarningMs / 1000)));
      if (countdownIntervalRef.current !== null) {
        window.clearInterval(countdownIntervalRef.current);
      }
      countdownIntervalRef.current = window.setInterval(() => {
        const delta = Math.max(0, deadline - Date.now());
        const seconds = Math.max(0, Math.ceil(delta / 1000));
        setSecondsRemaining(seconds);
      }, 250);
    };

    const arm = () => {
      clearTimers();
      setWarningActive(false);
      setSecondsRemaining(null);
      warningTimerRef.current = window.setTimeout(startCountdown, timeoutMs - safeWarningMs);
      logoutTimerRef.current = window.setTimeout(() => {
        clearTimers();
        onLogout();
      }, timeoutMs);
    };

    const handleActivity = () => {
      arm();
    };

    for (const eventName of ACTIVITY_EVENTS) {
      window.addEventListener(eventName, handleActivity, { passive: true });
    }
    arm();

    return () => {
      for (const eventName of ACTIVITY_EVENTS) {
        window.removeEventListener(eventName, handleActivity);
      }
      clearTimers();
      setWarningActive(false);
      setSecondsRemaining(null);
    };
  }, [enabled, onLogout, timeoutMs, warningMs]);

  return { warningActive, secondsRemaining };
}
