import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "./client";

describe("apiClient path encoding", () => {
  // Give the mock the same call shape as `fetch(input, init?)` so `mock.calls[0][0]` is type-safe.
  const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => ({
    ok: true,
    status: 200,
    json: async () => ({ data: {} })
  }));

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);
    fetchMock.mockClear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("encodes conversationId in getConversation", async () => {
    await apiClient.getConversation("token", "a/b");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/v1/conversations/a%2Fb");
  });

  it("encodes messageId in promoteToRecord", async () => {
    await apiClient.promoteToRecord("token", "m/1");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/v1/messages/m%2F1/promote-to-record");
  });
});
