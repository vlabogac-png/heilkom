import { ApiClientError } from "../api/client";

type FriendlyErrorConfig = {
  fallback?: string;
  forbiddenMessage?: string;
  expiredMessage?: string;
  requestFailedMessage?: string;
};

const DEFAULT_FALLBACK = "Ein unerwarteter Fehler ist aufgetreten.";
const DEFAULT_FORBIDDEN = "Sie haben keine Berechtigung für diese Aktion.";
const DEFAULT_EXPIRED = "Die Sitzung ist abgelaufen. Bitte erneut anmelden.";
const DEFAULT_REQUEST_FAILED = "Die Verbindung zum Server ist fehlgeschlagen.";
const CODE_MESSAGE_OVERRIDES: Record<string, string> = {
  invalid_credentials: "E-Mail oder Passwort ist nicht korrekt.",
  invalid_code: "Der eingegebene Code ist ungültig oder abgelaufen.",
  email_change_not_allowed: "Die E-Mail-Adresse kann in diesem Schritt nicht geändert werden.",
  avatar_crop_missing_source: "Bild wird noch geladen. Bitte kurz warten und erneut versuchen.",
  avatar_crop_image_load_failed: "Bild konnte nicht verarbeitet werden. Bitte ein anderes Bild wählen.",
  avatar_crop_context_missing: "Bildverarbeitung ist derzeit nicht verfügbar.",
  avatar_crop_blob_failed: "Bild konnte nicht gespeichert werden. Bitte erneut versuchen.",
};

export type FriendlyError = {
  message: string;
  code?: string;
  status?: number;
};

export function toFriendlyError(
  error: unknown,
  config: FriendlyErrorConfig = {}
): FriendlyError {
  if (error instanceof ApiClientError) {
    const code = error.code || `http_${error.status}`;
    if (code === "request_failed") {
      return {
        message: config.requestFailedMessage ?? DEFAULT_REQUEST_FAILED,
        code,
        status: error.status,
      };
    }
    if (CODE_MESSAGE_OVERRIDES[code]) {
      return {
        message: CODE_MESSAGE_OVERRIDES[code],
        code,
        status: error.status,
      };
    }
    if (error.status === 401 || code === "token_expired") {
      return {
        message: config.expiredMessage ?? DEFAULT_EXPIRED,
        code,
        status: error.status,
      };
    }
    if (error.status === 403) {
      return {
        message: config.forbiddenMessage ?? DEFAULT_FORBIDDEN,
        code,
        status: error.status,
      };
    }
    return {
      message: config.fallback ?? DEFAULT_FALLBACK,
      code,
      status: error.status,
    };
  }

  if (error instanceof Error && error.message) {
    const code = error.message.trim();
    if (CODE_MESSAGE_OVERRIDES[code]) {
      return { message: CODE_MESSAGE_OVERRIDES[code], code };
    }
    return { message: error.message };
  }
  return { message: config.fallback ?? DEFAULT_FALLBACK };
}

export function formatUiError(error: FriendlyError): string {
  if (!error.code) {
    return error.message;
  }
  return `${error.message} (Code: ${error.code})`;
}
