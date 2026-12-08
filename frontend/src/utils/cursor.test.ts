import { describe, expect, it } from "vitest";
import { decodeCursor, encodeCursor } from "./cursor";

describe("cursor utils", () => {
  it("kodiert und dekodiert cursor", () => {
    const encoded = encodeCursor("2026-02-09T12:00:00+00:00", "row1");
    const decoded = decodeCursor(encoded);

    expect(decoded.createdAt).toBe("2026-02-09T12:00:00+00:00");
    expect(decoded.rowId).toBe("row1");
  });

  it("weist ungültige cursor zurück", () => {
    expect(() => decodeCursor("***")).toThrow("Cursor ungültig");
  });
});
