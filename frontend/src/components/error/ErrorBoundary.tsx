import React from "react";

type ErrorBoundaryFallbackArgs = {
  errorId: string;
  error: Error;
  reset: () => void;
};

type ErrorBoundaryProps = {
  children: React.ReactNode;
  fallback: (args: ErrorBoundaryFallbackArgs) => React.ReactNode;
};

type ErrorBoundaryState = {
  error: Error | null;
  errorId: string | null;
};

const makeErrorId = (): string => {
  // Avoid leaking anything from the error into the ID.
  try {
    const maybeUuid = (globalThis as unknown as { crypto?: { randomUUID?: () => string } }).crypto?.randomUUID;
    if (typeof maybeUuid === "function") {
      return maybeUuid();
    }
  } catch {
    // ignore
  }
  return `err-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
};

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null, errorId: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error, errorId: makeErrorId() };
  }

  componentDidCatch(error: Error): void {
    // Do not emit stack traces or potentially sensitive data by default.
    if (import.meta.env.DEV) {
      console.error(`[HeilKom] UI crash (${this.state.errorId ?? "unknown"}): ${error.message}`);
    }
  }

  reset = (): void => {
    this.setState({ error: null, errorId: null });
  };

  render(): React.ReactNode {
    if (this.state.error && this.state.errorId) {
      return this.props.fallback({
        errorId: this.state.errorId,
        error: this.state.error,
        reset: this.reset,
      });
    }

    return this.props.children;
  }
}
