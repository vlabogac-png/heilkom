import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ContactList } from "./ContactList";
import type { ConversationSummary } from "../../types/domain";

const conversations: ConversationSummary[] = [
  {
    id: "conv-1",
    tenantId: "tenantA",
    patientId: "patient-e2e",
    patientDisplayName: "Patient E2E",
    classification: "UNCLASSIFIED",
    lastMessageAt: "2026-02-10T10:10:00+00:00",
    lastMessagePreview: "Neue Nachricht vom Patienten",
    unreadCount: 3,
    legalHold: false,
  },
  {
    id: "conv-2",
    tenantId: "tenantA",
    patientId: "patient-e2e",
    patientDisplayName: "Patient E2E",
    classification: "NON_RECORD",
    lastMessageAt: "2026-02-10T09:10:00+00:00",
    lastMessagePreview: null,
    unreadCount: 0,
    legalHold: false,
  },
];

describe("ContactList", () => {
  it("zeigt Duplikat-Suffixe und unread badge", () => {
    render(
      <div className="h-[640px] w-[360px]">
        <ContactList
          conversations={conversations}
          selectedId="conv-1"
          onSelect={() => {}}
          actorId="hpA"
          wsStatus="connected"
        />
      </div>
    );

    expect(screen.getByText("Patient E2E #1")).toBeVisible();
    expect(screen.getByText("Patient E2E #2")).toBeVisible();
    expect(screen.getByText("Neue Nachricht vom Patienten")).toBeVisible();
    expect(screen.getByLabelText("3 ungelesene Nachrichten")).toBeVisible();
  });

  it("selektiert Konversation und markiert aktive Zeile", async () => {
    const onSelect = vi.fn();
    render(
      <div className="h-[640px] w-[360px]">
        <ContactList
          conversations={conversations}
          selectedId="conv-1"
          onSelect={onSelect}
          actorId="hpA"
          wsStatus="connected"
        />
      </div>
    );

    const first = screen.getByRole("button", { name: /Konversation mit Patient E2E #1/i });
    const second = screen.getByRole("button", { name: /Konversation mit Patient E2E #2/i });

    expect(first).toHaveAttribute("aria-selected", "true");
    expect(second).toHaveAttribute("aria-selected", "false");

    await userEvent.click(second);
    expect(onSelect).toHaveBeenCalledWith("conv-2");
  });
});
