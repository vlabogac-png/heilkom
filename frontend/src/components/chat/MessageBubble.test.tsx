import { MemoryRouter } from "react-router-dom";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../auth/AuthContext";
import type { AuthSession, MessageItem } from "../../types/domain";
import { MessageBubble } from "./MessageBubble";

const session: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "hpA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 9999999999,
};

describe("MessageBubble encrypted attachments", () => {
  it("uses encrypted attachment opener instead of direct fetch", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const openEncrypted = vi.fn(async () => true);

    const message: MessageItem = {
      id: "msg1",
      conversationId: "conv1",
      senderId: "hpA",
      body: "",
      createdAt: "2026-02-09T12:00:00+00:00",
      promotedToRecord: false,
      messageType: "TEXT",
      readBy: [],
      attachments: [
        {
          id: "att1",
          filename: "befund.pdf",
          mimeType: "application/pdf",
          sizeBytes: 1234,
          createdAt: "2026-02-09T12:00:00+00:00",
          encrypted: true,
          encryptedMetadata: '{"encrypted":true,"payload":"abc"}',
        },
      ],
    };

    render(
      <AuthProvider initialSession={session}>
        <MemoryRouter>
          <MessageBubble
            message={message}
            isOwn
            canPromote={false}
            onOpenEncryptedAttachment={openEncrypted}
          />
        </MemoryRouter>
      </AuthProvider>
    );

    await userEvent.click(screen.getByRole("button", { name: /anhang öffnen: befund.pdf/i }));

    expect(openEncrypted).toHaveBeenCalledWith("conv1", expect.objectContaining({ id: "att1" }));
    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });
});
