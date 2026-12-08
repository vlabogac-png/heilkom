import type { AuthSession } from "./types/domain";

export type UiPermission =
  | "chat:view"
  | "chat:send"
  | "conversation:classify"
  | "record:promote"
  | "legalhold:manage"
  | "compliance:view"
  | "retention:run"
  | "dsar:view"
  | "invitations:manage";

export const hasPermission = (session: AuthSession, permission: UiPermission): boolean => {
  const { role, purpose } = session;
  const overrideSetting = import.meta.env.VITE_PRACTITIONER_PURPOSE_OVERRIDE;
  const practitionerAdminOverride =
    role === "PRACTITIONER" &&
    (overrideSetting === "true" || (overrideSetting === undefined && import.meta.env.DEV));

  // Keep the historic MVP override in local dev only; production must follow purpose checks.
  if (practitionerAdminOverride) {
    return true;
  }

  switch (permission) {
    case "chat:view":
      return true;
    case "chat:send":
      return role === "PRACTITIONER" || role === "PATIENT" || role === "PRACTICE_ADMIN";
    case "conversation:classify":
      return (role === "PRACTITIONER" || role === "PRACTICE_ADMIN") && (purpose === "treatment" || purpose === "compliance");
    case "record:promote":
      return (role === "PRACTITIONER" || role === "PRACTICE_ADMIN") && purpose === "treatment";
    case "legalhold:manage":
      return (role === "PRACTICE_ADMIN" || role === "DPO_AUDITOR") && purpose === "compliance";
    case "compliance:view":
      return (role === "PRACTICE_ADMIN" || role === "DPO_AUDITOR") && purpose === "compliance";
    case "retention:run":
      return (role === "PRACTICE_ADMIN" || role === "DPO_AUDITOR") && purpose === "compliance";
    case "dsar:view":
      return (role === "PRACTICE_ADMIN" || role === "DPO_AUDITOR") && (purpose === "compliance" || purpose === "dsar");
    case "invitations:manage":
      return (role === "PRACTITIONER" || role === "PRACTICE_ADMIN") && (purpose === "treatment" || purpose === "compliance");
    default:
      return false;
  }
};
