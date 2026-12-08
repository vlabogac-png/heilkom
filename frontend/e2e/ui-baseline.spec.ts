import { expect, test, type Page } from "@playwright/test";

const toBase64Url = (value: string): string =>
  Buffer.from(value, "utf-8").toString("base64url");

const mintToken = (payload: Record<string, unknown>): string => {
  const header = toBase64Url(JSON.stringify({ alg: "none", typ: "JWT" }));
  const claims = toBase64Url(JSON.stringify(payload));
  return `${header}.${claims}.x`;
};

const mockAuthConfig = async (page: Page) => {
  await page.route("**/v1/auth/config", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          issuer: "https://keycloak.local/realms/heilkom",
          clientId: "heilkom-frontend",
          audience: "heilkom-api",
          scopes: "openid profile email",
          redirectUri: "http://127.0.0.1:4173/auth/callback",
          logoutRedirectUri: "http://127.0.0.1:4173/login",
          provider: "keycloak",
          devTokenLogin: true,
        },
      }),
    });
  });
};

const mockEmptyChat = async (page: Page) => {
  await page.route("**/v1/ws/session", async (route) => {
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: "ws_unavailable" }),
    });
  });

  await page.route("**/v1/conversations**", async (route) => {
    if (route.request().method() !== "GET") {
      await route.fallback();
      return;
    }
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({ data: { items: [] } }),
    });
  });
};

const mockPatients = async (page: Page) => {
  await page.route("**/v1/invitations**", async (route) => {
    if (route.request().method() !== "GET") {
      await route.fallback();
      return;
    }
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: [
          {
            id: "inv-baseline-1",
            tenantId: "tenantA",
            patientEmail: "patient@example.org",
            patientDisplayName: "Max Mustermann",
            firstName: "Max",
            lastName: "Mustermann",
            birthDate: "1991-03-21",
            status: "OPEN",
            createdAt: "2026-02-09T10:00:00+00:00",
            createdBy: "hpA",
            expiresAt: "2026-02-16T10:00:00+00:00",
            revokedAt: null,
            inviteUrl: "http://127.0.0.1:4173/register#t=token",
            mailSent: true,
            deliveryStatus: "SENT",
          },
        ],
      }),
    });
  });
};

const mockFilledChat = async (page: Page) => {
  await page.route("**/v1/ws/session", async (route) => {
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: "ws_unavailable" }),
    });
  });

  await page.route("**/v1/conversations**", async (route) => {
    if (route.request().method() !== "GET") {
      await route.fallback();
      return;
    }
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          items: [
            {
              id: "conv-smoke-1",
              tenantId: "tenantA",
              patientId: "thomas_mueller",
              classification: "RECORD_RELEVANT",
              lastMessageAt: "2026-02-09T17:09:00+00:00",
              lastMessagePreview: "hallo",
              unreadCount: 1,
              legalHold: false,
            },
            {
              id: "conv-smoke-2",
              tenantId: "tenantA",
              patientId: "maria_schneider",
              classification: "UNCLASSIFIED",
              lastMessageAt: "2026-02-09T17:02:00+00:00",
              lastMessagePreview: "Laborwerte sind unterwegs",
              unreadCount: 2,
              legalHold: false,
            },
            {
              id: "conv-smoke-3",
              tenantId: "tenantA",
              patientId: "anna_weber",
              classification: "NON_RECORD",
              lastMessageAt: "2026-02-09T16:58:00+00:00",
              lastMessagePreview: null,
              unreadCount: 0,
              legalHold: false,
            },
          ],
        },
      }),
    });
  });

  await page.route("**/v1/conversations/conv-smoke-1/messages**", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            id: "msg-new",
            conversationId: "conv-smoke-1",
            createdAt: "2026-02-09T17:10:00+00:00",
          },
        }),
      });
      return;
    }

    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          items: [
            {
              id: "msg-1",
              conversationId: "conv-smoke-1",
              senderId: "hpA",
              body: "Ihre Werte sind da, alles im grünen Bereich.",
              createdAt: "2026-02-09T17:02:00+00:00",
              promotedToRecord: false,
              messageType: "TEXT",
              readBy: ["hpA", "thomas_mueller"],
            },
            {
              id: "msg-2",
              conversationId: "conv-smoke-1",
              senderId: "thomas_mueller",
              body: "hallo",
              createdAt: "2026-02-09T17:09:00+00:00",
              promotedToRecord: false,
              messageType: "TEXT",
              readBy: ["hpA", "thomas_mueller"],
            },
          ],
        },
      }),
    });
  });

  await page.route("**/v1/conversations/conv-smoke-1", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          id: "conv-smoke-1",
          tenantId: "tenantA",
          patientId: "thomas_mueller",
          classification: "RECORD_RELEVANT",
          classificationReason: "Behandlungsdokumentation",
          classifiedAt: "2026-02-09T16:00:00+00:00",
          classifiedBy: "hpA",
          retentionUntil: "2036-02-09T16:00:00+00:00",
          legalHold: false,
          legalHoldReason: null,
          legalHoldSetBy: null,
          createdAt: "2026-02-09T15:30:00+00:00",
          lastMessageAt: "2026-02-09T17:09:00+00:00",
        },
      }),
    });
  });
};

const loginThroughDevToken = async (page: Page) => {
  const token = mintToken({
    tid: "tenantA",
    sub: "hpA",
    role: "PRACTITIONER",
    purpose: "treatment",
    exp: 4102444800,
  });

  await page.goto("/login-token");
  await page.getByLabel("JWT Token").fill(token);
  await page.getByRole("button", { name: "Sitzung starten" }).click();
  await expect(page).toHaveURL(/\/app\/chat/);
};

test.describe("UI-Baseline", () => {
  test.skip(process.env.CI === "true" || process.platform !== "darwin", "Lokale Baseline-Abnahme auf macOS.");

  test("Login", async ({ page }) => {
    await mockAuthConfig(page);
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "HeilKom Login" })).toBeVisible();
    await expect(page).toHaveScreenshot("ui-login.png", { fullPage: true, animations: "disabled" });
  });

  test("Chat Empty State (Desktop)", async ({ page }) => {
    await mockAuthConfig(page);
    await mockEmptyChat(page);
    await loginThroughDevToken(page);
    await expect(page.getByText("Noch keine Konversationen")).toBeVisible();
    await expect(page).toHaveScreenshot("ui-chat-empty-desktop.png", { fullPage: true, animations: "disabled" });
  });

  test("Chat gefüllt (Desktop)", async ({ page }) => {
    await mockAuthConfig(page);
    await mockFilledChat(page);
    await loginThroughDevToken(page);
    await expect(page.getByRole("button", { name: /Thomas Mueller/i })).toBeVisible();
    await expect(page).toHaveScreenshot("ui-chat-filled-desktop.png", { fullPage: true, animations: "disabled" });
  });

  test("Mobile Liste/Chat Switch", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockAuthConfig(page);
    await mockFilledChat(page);
    await loginThroughDevToken(page);

    await expect(page.getByLabel("Zurück zur Liste")).toBeVisible();
    await expect(page).toHaveScreenshot("ui-mobile-chat.png", { fullPage: true, animations: "disabled" });

    await page.getByLabel("Zurück zur Liste").click();
    await expect(page.getByRole("button", { name: /Thomas Mueller/i })).toBeVisible();
    await expect(page).toHaveScreenshot("ui-mobile-list.png", { fullPage: true, animations: "disabled" });
  });

  test("Settings (Desktop)", async ({ page }) => {
    await mockAuthConfig(page);
    await mockEmptyChat(page);
    await loginThroughDevToken(page);
    await page.getByRole("button", { name: "Einstellungen öffnen" }).click();
    await expect(page).toHaveURL(/\/app\/settings/);
    await expect(page).toHaveScreenshot("ui-settings-desktop.png", {
      fullPage: false,
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });
  });

  test("Patients (Desktop)", async ({ page }) => {
    await mockAuthConfig(page);
    await mockEmptyChat(page);
    await mockPatients(page);
    await loginThroughDevToken(page);
    await page.getByRole("button", { name: "Einstellungen öffnen" }).click();
    await expect(page).toHaveURL(/\/app\/settings/);
    await page.getByRole("link", { name: "Patienten" }).click();
    await expect(page).toHaveURL(/\/app\/patients/);
    await expect(page.getByText("Max Mustermann")).toBeVisible();
    await expect(page).toHaveScreenshot("ui-patients-desktop.png", { fullPage: false, animations: "disabled" });
  });
});
