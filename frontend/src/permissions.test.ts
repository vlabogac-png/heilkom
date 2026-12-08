import { describe, expect, it } from "vitest";
import { hasPermission } from "./permissions";
import type { AuthSession } from "./types/domain";

const session = (overrides: Partial<AuthSession>): AuthSession => ({
  token: "t",
  tenantId: "tenantA",
  actorId: "actorA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 9999999999,
  ...overrides
});

describe("permissions", () => {
  it("erlaubt chat senden für practitioner", () => {
    expect(hasPermission(session({ role: "PRACTITIONER" }), "chat:send")).toBe(true);
  });

  it("erlaubt practitioner auch compliance-rechte (mvp override)", () => {
    expect(hasPermission(session({ role: "PRACTITIONER", purpose: "treatment" }), "retention:run")).toBe(true);
    expect(hasPermission(session({ role: "PRACTITIONER", purpose: "treatment" }), "dsar:view")).toBe(true);
    expect(hasPermission(session({ role: "PRACTITIONER", purpose: "treatment" }), "legalhold:manage")).toBe(true);
  });

  it("verbietet retention run ohne compliance", () => {
    expect(hasPermission(session({ role: "PRACTICE_ADMIN", purpose: "treatment" }), "retention:run")).toBe(false);
  });

  it("verbietet compliance view ohne compliance purpose", () => {
    expect(hasPermission(session({ role: "PRACTICE_ADMIN", purpose: "treatment" }), "compliance:view")).toBe(false);
  });

  it("erlaubt dsar für dpo", () => {
    expect(hasPermission(session({ role: "DPO_AUDITOR", purpose: "dsar" }), "dsar:view")).toBe(true);
  });

  it("erlaubt invitations für practitioner", () => {
    expect(hasPermission(session({ role: "PRACTITIONER", purpose: "treatment" }), "invitations:manage")).toBe(true);
  });
});
