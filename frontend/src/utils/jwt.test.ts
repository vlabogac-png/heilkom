import { describe, expect, it } from "vitest";
import { parseAuthSession } from "./jwt";

const mintToken = (payload: Record<string, unknown>): string => {
  const header = btoa(JSON.stringify({ alg: "none", typ: "JWT" })).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const body = btoa(JSON.stringify(payload)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `${header}.${body}.x`;
};

describe("parseAuthSession", () => {
  it("liest gültige Claims", () => {
    const token = mintToken({
      tid: "tenantA",
      sub: "hpA",
      role: "PRACTITIONER",
      purpose: "treatment",
      exp: 4102444800
    });

    const session = parseAuthSession(token, 1700000000);
    expect(session.tenantId).toBe("tenantA");
    expect(session.actorId).toBe("hpA");
  });

  it("lehnt abgelaufene Tokens ab", () => {
    const token = mintToken({
      tid: "tenantA",
      sub: "hpA",
      role: "PRACTITIONER",
      purpose: "treatment",
      exp: 1700000000
    });

    expect(() => parseAuthSession(token, 1700000000)).toThrow("Token ist abgelaufen");
  });
});
