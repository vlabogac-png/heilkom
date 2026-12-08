import type { AuthSession, Purpose, Role } from "../types/domain";

const ROLE_SET = new Set<Role>(["PRACTITIONER", "PATIENT", "PRACTICE_ADMIN", "DPO_AUDITOR"]);
const PURPOSE_SET = new Set<Purpose>(["treatment", "compliance", "dsar"]);

const decodeSegment = (segment: string): string => {
  const normalized = segment.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized.padEnd(normalized.length + ((4 - (normalized.length % 4)) % 4), "=");
  return atob(padded);
};

type Claims = {
  tid?: string;
  aid?: string;
  sub?: string;
  name?: string;
  display_name?: string;
  auth_method?: string;
  sid?: string;
  role?: string;
  purpose?: string;
  exp?: number;
};

export const parseAuthSession = (token: string, nowEpochSeconds = Math.floor(Date.now() / 1000)): AuthSession => {
  const segments = token.split(".");
  if (segments.length !== 3 || !segments[1]) {
    throw new Error("Token-Format ungültig");
  }
  const payloadSegment = segments[1];

  let claims: Claims;
  try {
    claims = JSON.parse(decodeSegment(payloadSegment)) as Claims;
  } catch {
    throw new Error("Token konnte nicht gelesen werden");
  }

  const tenantId = claims.tid;
  const actorId = claims.aid ?? claims.sub;
  const role = claims.role;
  const purpose = claims.purpose;
  const exp = claims.exp;
  const displayNameClaim =
    typeof claims.display_name === "string" && claims.display_name.trim()
      ? claims.display_name.trim()
      : typeof claims.name === "string"
        ? claims.name.trim()
        : "";
  const authMethod = typeof claims.auth_method === "string" ? claims.auth_method.trim().toLowerCase() : "";
  const sessionId = typeof claims.sid === "string" ? claims.sid.trim() : "";

  if (!tenantId || !actorId || !role || !purpose || typeof exp !== "number") {
    throw new Error("Token-Claims unvollständig");
  }
  if (!ROLE_SET.has(role as Role)) {
    throw new Error("Unbekannte Rolle im Token");
  }
  if (!PURPOSE_SET.has(purpose as Purpose)) {
    throw new Error("Unbekannter Zweck im Token");
  }
  if (nowEpochSeconds >= exp) {
    throw new Error("Token ist abgelaufen");
  }

  return {
    token,
    tenantId,
    actorId,
    ...(displayNameClaim ? { displayName: displayNameClaim } : {}),
    ...(authMethod === "local" || authMethod === "oidc" ? { authMethod } : {}),
    ...(sessionId ? { sessionId } : {}),
    role: role as Role,
    purpose: purpose as Purpose,
    exp
  };
};
