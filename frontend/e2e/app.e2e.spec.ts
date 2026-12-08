import { expect, test, type Page } from "@playwright/test";

const toBase64Url = (value: string): string =>
  Buffer.from(value, "utf-8").toString("base64url");

const mintToken = (payload: Record<string, unknown>): string => {
  const header = toBase64Url(JSON.stringify({ alg: "none", typ: "JWT" }));
  const claims = toBase64Url(JSON.stringify(payload));
  return `${header}.${claims}.x`;
};

const routeChatApi = async (page: Page) => {
  await page.route("**/v1/ws/session", async (route) => {
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: "ws_unavailable" })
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
              id: "conv-e2e-1",
              tenantId: "tenantA",
              patientId: "patient1",
              classification: "UNCLASSIFIED",
              lastMessageAt: "2026-02-09T12:00:00+00:00",
              lastMessagePreview: "Hallo",
              unreadCount: 1,
              legalHold: false
            }
          ]
        }
      })
    });
  });

  await page.route("**/v1/conversations/conv-e2e-1/messages**", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            id: "msg-e2e-1",
            conversationId: "conv-e2e-1",
            createdAt: "2026-02-09T12:00:00+00:00"
          }
        })
      });
      return;
    }
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          items: [
            {
              id: "msg-existing-1",
              conversationId: "conv-e2e-1",
              senderId: "patient1",
              body: "Hallo",
              createdAt: "2026-02-09T11:59:00+00:00",
              promotedToRecord: false,
              messageType: "TEXT",
              readBy: []
            }
          ]
        }
      })
    });
  });

  await page.route("**/v1/conversations/conv-e2e-1/classify", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          id: "conv-e2e-1",
          tenantId: "tenantA",
          patientId: "patient1",
          classification: "NON_RECORD",
          classificationReason: "E2E",
          classifiedAt: "2026-02-09T12:00:00+00:00",
          classifiedBy: "hpA",
          retentionUntil: "2029-02-08T12:00:00+00:00",
          legalHold: false,
          legalHoldReason: null,
          legalHoldSetBy: null,
          createdAt: "2026-02-09T12:00:00+00:00",
          lastMessageAt: "2026-02-09T12:00:00+00:00"
        }
      })
    });
  });

  await page.route("**/v1/conversations/conv-e2e-1/legal-hold", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          legalHold: true,
        },
      }),
    });
  });

  await page.route("**/v1/conversations/conv-e2e-1", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          id: "conv-e2e-1",
          tenantId: "tenantA",
          patientId: "patient1",
          classification: "UNCLASSIFIED",
          classificationReason: null,
          classifiedAt: null,
          classifiedBy: null,
          retentionUntil: null,
          legalHold: false,
          legalHoldReason: null,
          legalHoldSetBy: null,
          createdAt: "2026-02-09T12:00:00+00:00",
          lastMessageAt: "2026-02-09T12:00:00+00:00"
        }
      })
    });
  });
};

test("Token login führt zu Chat, Nachricht senden und Klassifizierung", async ({ page }) => {
  await routeChatApi(page);

  const token = mintToken({
    tid: "tenantA",
    sub: "hpA",
    role: "PRACTITIONER",
    purpose: "treatment",
    exp: 4102444800
  });

  await page.goto("/login-token");
  await page.getByLabel("JWT Token").fill(token);
  await page.getByRole("button", { name: "Sitzung starten" }).click();

  await expect(page).toHaveURL(/\/app\/chat/);
  const firstConversation = page.getByRole("button", { name: /Konversation mit/i }).first();
  await expect(firstConversation).toBeVisible();
  await expect(page.getByLabel("Nachricht eingeben")).toBeVisible();
  await expect(page.getByLabel("1 ungelesene Nachrichten")).toBeVisible();

  await page.getByLabel("Nachricht eingeben").fill("Neue E2E Nachricht");
  const sendRequest = page.waitForRequest(
    (request) =>
      request.url().includes("/v1/conversations/conv-e2e-1/messages") &&
      request.method() === "POST"
  );
  await page.getByLabel("Nachricht senden").click();
  await sendRequest;

  await page.getByLabel("Chat-Aktionen").click();
  await page.getByRole("menuitem", { name: /Klassifizieren/i }).click();
  await page.getByRole("button", { name: /Nicht behandlungsrelevant/i }).click();
  await page.getByPlaceholder("Begründung eingeben…").fill("E2E");
  const classifyRequest = page.waitForRequest(
    (request) =>
      request.url().includes("/v1/conversations/conv-e2e-1/classify") &&
      request.method() === "POST"
  );
  await page.getByRole("button", { name: "Klassifizieren" }).click();
  await classifyRequest;
});

test("Mobile Stacked View: zurück zur Liste und erneut öffnen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await routeChatApi(page);

  const token = mintToken({
    tid: "tenantA",
    sub: "hpA",
    role: "PRACTITIONER",
    purpose: "treatment",
    exp: 4102444800
  });

  await page.goto("/login-token");
  await page.getByLabel("JWT Token").fill(token);
  await page.getByRole("button", { name: "Sitzung starten" }).click();

  await expect(page).toHaveURL(/\/app\/chat/);
  await page.waitForTimeout(300);
  const backButton = page.getByLabel("Zurück zur Liste");
  const firstConversation = page.getByRole("button", { name: /Konversation mit/i }).first();
  if (!(await backButton.isVisible().catch(() => false))) {
    await expect(firstConversation).toBeVisible();
    await firstConversation.click();
  }
  await expect(backButton).toBeVisible();

  await backButton.click();
  await expect(firstConversation).toBeVisible();

  await firstConversation.click();
  await expect(page.getByLabel("Nachricht eingeben")).toBeVisible();
});

test("Settings Basis: öffnen und zurück zum Chat", async ({ page }) => {
  await routeChatApi(page);

  const token = mintToken({
    tid: "tenantA",
    sub: "hpA",
    role: "PRACTITIONER",
    purpose: "treatment",
    exp: 4102444800
  });

  await page.goto("/login-token");
  await page.getByLabel("JWT Token").fill(token);
  await page.getByRole("button", { name: "Sitzung starten" }).click();

  await expect(page).toHaveURL(/\/app\/chat/);
  await page.getByRole("button", { name: "Einstellungen öffnen" }).click();
  await expect(page).toHaveURL(/\/app\/settings/);
  await expect(page.getByRole("heading", { name: "Einstellungen" })).toBeVisible();

  await page.getByRole("button", { name: "Zurück zum Chat" }).click();
  await expect(page).toHaveURL(/\/app\/chat/);
});

test("Abgelaufenes Token wird blockiert", async ({ page }) => {
  const expired = mintToken({
    tid: "tenantA",
    sub: "hpA",
    role: "PRACTITIONER",
    purpose: "treatment",
    exp: 1000
  });

  await page.goto("/login-token");
  await page.getByLabel("JWT Token").fill(expired);
  await expect(page.getByText("Token ist abgelaufen")).toBeVisible();
});

test("Legal Hold erfordert Begründung im Dialog", async ({ page }) => {
  await routeChatApi(page);

  const token = mintToken({
    tid: "tenantA",
    sub: "adminA",
    role: "PRACTICE_ADMIN",
    purpose: "compliance",
    exp: 4102444800,
  });

  await page.goto("/login-token");
  await page.getByLabel("JWT Token").fill(token);
  await page.getByRole("button", { name: "Sitzung starten" }).click();
  await expect(page).toHaveURL(/\/app\/chat/);

  await page.getByLabel("Chat-Aktionen").click();
  await page.getByRole("menuitem", { name: "Legal Hold setzen" }).click();
  await expect(page.getByText("Legal Hold aktivieren")).toBeVisible();
  await page.getByLabel("Begründung für Legal Hold").fill("Aufbewahrung erforderlich");

  const request = page.waitForRequest(
    (next) => next.url().includes("/legal-hold") && next.method() === "POST"
  );
  await page.getByRole("button", { name: "Legal Hold setzen" }).click();
  await request;
});

test("Mobile Bottom-Nav wechselt zwischen Einstellungen und Patienten", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await routeChatApi(page);
  await page.route("**/v1/invitations**", async (route) => {
    if (route.request().method() !== "GET") {
      await route.fallback();
      return;
    }
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({ data: [] }),
    });
  });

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

  await page.getByRole("button", { name: /Einstellungen/ }).first().click();
  await expect(page).toHaveURL(/\/app\/settings/);

  await page.getByRole("link", { name: "Patienten" }).click();
  await expect(page).toHaveURL(/\/app\/patients/);
  await expect(page.getByRole("heading", { name: "Patienten-Einladungen" })).toBeVisible();
});
